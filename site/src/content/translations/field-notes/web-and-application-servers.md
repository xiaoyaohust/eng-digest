---
title: "Web 服务器与应用服务器的生产实践"
description: "从监听套接字一路跟到应用工作进程，理解缓冲、调度、上游连接和停机过程怎样影响生产容量。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/web-and-application-servers.zh-CN.png"
  alt: "Web 服务器为慢客户端缓冲数据，再把动态请求交给应用工作进程"
  width: 1200
  height: 630
---

一个照片服务接收上传，并在数据库中创建记录。应用校验元数据并写入记录只需 20 毫秒。手机网络较差时，请求体要花 3 秒才能传完。如果同步工作单元在请求到达后立即读取公网套接字，这次上传就可能独占一个工作槽 3.02 秒。工作单元在这段时间里几乎一直休眠，却腾不出手处理下一个请求。

假设 2,000 个客户端同时到达，并持续以这个速度上传。32 个同步进程会占满 32 个工作槽，饱和后每秒完成约 11 次上传。换成 200 个阻塞线程，200 个槽位同样会占满，每秒完成约 66 次。其他客户端只能在某处排队，或者遇到失败。即便这 20 毫秒全花在 CPU 上，每秒完成 66 次请求也只相当于业务逻辑占用约 1.32 个核。在一台 32 核的机器上，这约占 CPU 总容量的 4.1%，还没算协议处理和运行时的开销。CPU 利用率看起来很低，服务的工作槽却已经用完了。

Web 服务器可以用这 3 秒维护套接字并缓冲字节，等请求体收齐，再通过更快的本地或内网连接交给应用服务器。应用工作槽只需承担短暂的传输和业务处理时间。这样，连接占用多久和业务执行多久可以分别设定预算。设计得当的嵌入式服务器也能在同一部署内实现这种隔离。

## 一个监听端口可以承担两种职责

开发服务器可以在一个端口上提供 HTML 文件，也可以把上传请求交给处理函数。`python -m http.server` 展示了文件服务这一部分。Flask 开发服务器或一个简单的 Express 进程还可以挂载业务路由。只有一位开发者、请求体很小时，本地传输很快，改代码时重启也能接受。Python 标准库把这个文件服务器定位为开发工具，只提供基本的安全检查。[Python HTTP 服务器文档](https://docs.python.org/3/library/http.server.html)。

公网监听端口要处理传输层安全协议（TLS）、迟迟收不齐的请求头或请求体、读取缓慢的客户端和大量空闲套接字。如果静态下载与动态业务共用一组紧缺的工作单元，下载也要等业务请求腾出位置。单个执行线程可能用满一个核，其他核却仍然空闲。进程崩溃会同时丢掉连接和进程内的应用状态，重启唯一的监听进程也会中断在线流量。用于生产的嵌入式服务器可以用有界 I/O、多工作单元或多副本、连接排空和运行时限制来应对这些问题。前置代理则可以给两种职责各自划定故障范围和扩容单位。

## 一次请求怎样穿过两层

**Web 服务器**用超文本传输协议（HTTP）与客户端或边缘代理通信。它接受传输层连接，在负责这一环时终止 TLS，解析请求头，再选择虚拟主机，让多个域名共用一个监听端口。它可以为静态响应设置缓存头，也可以压缩符合条件的响应体。作为**反向代理**时，它代表另一台服务器接收请求，并通过自己的连接转发。转发这一跳有独立的协议、连接池和超时。

**应用服务器**接过请求，把请求分发给应用代码，并管理语言运行时及其工作单元或任务。上传处理函数检查权限，校验元数据，再借一条数据库连接写入记录。执行并发、资源清理和进程内存属于运行时的职责。需要在工作进程替换后保留的状态应落到持久存储。有些运行时自带 HTTP 监听能力，一个二进制文件就能承担两种职责。

<figure>
  <a href="/images/field-notes/web-and-application-servers/request-path-zh.svg"><img src="/images/field-notes/web-and-application-servers/request-path-zh.svg" width="640" height="652" loading="lazy" alt="慢速移动上传先在 Web 服务器收齐，再占用应用工作单元。静态文件走独立的 sendfile 路径。" /></a>
  <figcaption>图 1. Web 服务器持有公网连接。动态请求在缓冲后通过独立连接转发，符合条件的静态文件可以绕过应用执行。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Web 服务器与应用服务器的职责" tabindex="0">

| 边界 | Web 服务器或反向代理 | 应用服务器 |
| --- | --- | --- |
| 持有的资源 | 客户端套接字、TLS 状态、HTTP 流、有上限的缓冲区 | 工作槽或任务、请求状态、借出的下游连接 |
| 路由对象 | 虚拟主机、URL 前缀、静态文件或上游服务 | 处理函数、业务鉴权、数据访问 |
| 饱和位置 | 文件描述符、握手消耗的 CPU、内存、临时存储、网络 | 运行时 CPU、事件循环延迟、工作并发数、数据库连接池 |
| 可以拒绝的工作 | 超大请求体、读取超时、超限的连接或流 | 超过执行或依赖容量的请求，仍能作答时返回 503 |

</div>

负载均衡器选择健康副本。API 网关落实调用方身份、配额等策略。内容分发网络（CDN）可以直接返回缓存副本，省去访问源站。一个二进制文件可以同时承担几种角色。图 1 所画的边界始终在公网 I/O 交给业务执行的地方，具体部署位置可以变化。同栏文章分别讨论[客户端行为](/zh/field-notes/browsers-and-mobile-apps/)、[负载均衡](/zh/field-notes/load-balancers/)、[API 网关](/zh/field-notes/api-gateways/)和 [CDN](/zh/field-notes/content-delivery-networks/)。

## HTTP 到达工作单元之前

HTTP 跑在传输控制协议（TCP）上时，内核先完成[三次握手](/zh/field-notes/tcp-three-way-handshake/)。在 Linux 上，握手还没完成的连接请求占用 SYN 队列。这个队列平时受 `tcp_max_syn_backlog` 限制。队列承压时，SYN cookie 可以省去为每次尝试保存的常规状态。握手完成的连接在 accept 队列里等候。传给 `listen()` 的 backlog 限制队列长度，同时受 `net.core.somaxconn` 约束。工作单元调用 `accept()` 后，内核从队列中取出连接，返回一个指向新套接字的文件描述符。监听套接字继续保持打开。每个已接收的套接字都要占用进程的描述符额度，可以用 `ulimit -n` 查看上限。出站连接、打开的文件和日志管道也占同一份额度。[Linux listen 手册](https://man7.org/linux/man-pages/man2/listen.2.html)。

accept 队列满时，客户端可能遇到建连延迟、重试或连接错误，具体表现取决于网络栈和配置。连接得先走到有 HTTP 组件能作答的阶段，才可能收到 503。调大 backlog 可以多容纳一小段突发流量，持续接收连接的速率仍由处理能力决定。在 Linux 上，监听队列溢出计数、每秒接受的连接数以及描述符用量，有助于区分这些问题和应用队列饱和。

多个工作单元等待同一个监听套接字时，一条连接把它们全部唤醒会浪费调度和加锁成本，这就是惊群。Linux 的 `EPOLLEXCLUSIVE` 可以减少多个 epoll 实例监听同一套接字时的重复唤醒。启用 `SO_REUSEPORT` 后，工作单元可以各自使用绑定到相同地址和端口的监听套接字，由内核分配新连接。队列也随套接字分开。一个工作单元卡住时，它的队列里可能积着连接，其他工作单元却还有空间。[Linux 就绪事件注册](https://man7.org/linux/man-pages/man2/epoll_ctl.2.html)和[套接字选项](https://man7.org/linux/man-pages/man7/socket.7.html)。

静态文件可以走更短的数据路径。常规的 `read()` 加 `write()` 会把字节从页缓存复制到用户态缓冲区，再复制回内核的套接字发送路径。两个调用各进出内核一次，合计四次特权级切换。调度器切换执行任务是另一回事。没有缓存的文件还可能触发存储 I/O，最后仍要由网卡发出字节。Linux 的 `sendfile()` 在描述符间传输，省去这两次经过用户态缓冲区的复制。普通用户态 TLS 或即时压缩通常要求进程读取明文。内核 TLS（kTLS）可在用户态完成握手后，把支持的 TLS 记录处理移入内核，在兼容的配置下保留文件到套接字的路径。冷文件仍可能卡住工作单元，因此要关注页缓存和磁盘延迟。[Linux sendfile 手册](https://man7.org/linux/man-pages/man2/sendfile.2.html)和[内核 TLS 文档](https://docs.kernel.org/networking/tls.html)。

## 一万个连接怎样等待

Dan Kegel 的 C10K 笔记记录了工程师在 1999 年面对的问题。10,000 个已连接的客户端，很可能在同一时刻大多都在等待。为每条连接分配由内核调度的进程或线程，等待的成本就随套接字数量增长。使用就绪通知后，调度开销主要发生在有事可做的连接上。[C10K 问题](https://www.kegel.com/c10k.html)。

在**进程模型**中，父进程准备好子进程，忙碌的子进程每次处理一条连接。Apache 的 prefork 多处理模块（MPM）采用这种设计，每个子进程有独立地址空间。预先派生子进程可以省去逐连接创建进程的开销。共享的可执行页和写时复制能节省内存，各子进程的私有堆和活跃栈仍会增长。子进程崩溃通常只会丢掉自己手上的工作。如果成千上万个进程同时进入可运行状态，调度器的负担就会增加。

在**阻塞线程模型**中，线程共享地址空间，还可以共用进程到下游的连接。等待 I/O 的线程依然占用自己的栈和工作槽。流量同时唤醒大量线程时，调度、共享锁和缓存争用的开销可能超过处理函数本身。Apache worker MPM 在每个子进程中使用线程池。Apache event MPM 采用混合设计，把空闲的持久连接以及符合条件的发送工作交给监听线程，线程池继续处理请求。[Apache prefork](https://httpd.apache.org/docs/current/en/mod/prefork.html)、[worker](https://httpd.apache.org/docs/current/en/mod/worker.html)和 [event](https://httpd.apache.org/docs/current/en/mod/event.html)。

在**就绪事件循环**中，工作单元把非阻塞套接字注册到 Linux 的 `epoll` 或 FreeBSD 等系统的 `kqueue`。它向内核查询哪些描述符已就绪，读写当前可处理的字节，并保留解析状态和响应状态，供下一次继续。使用边缘触发的 epoll 时，通常要把描述符上的可用数据读写到返回 `EAGAIN`，或者自己记录尚未处理完的就绪任务，避免剩余数据等不到新通知。只有还有输出待发送时，才应监听可写事件。NGINX 把这项工作分给多个工作进程。Envoy 的工作线程各有事件循环，Node.js 的轮询循环则由 libuv 提供。一次 200 毫秒的同步计算会推迟同一循环上所有套接字的处理，包括健康检查。[Linux epoll](https://man7.org/linux/man-pages/man7/epoll.7.html)、[FreeBSD kqueue](https://man.freebsd.org/cgi/man.cgi?query=kqueue&sektion=2)、[NGINX 架构](https://blog.nginx.org/blog/inside-nginx-how-we-designed-for-performance-scale)、[Envoy 线程模型](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/intro/threading_model)和 [libuv 设计](https://docs.libuv.org/en/v1.x/design.html)。

**M:N 运行时**把许多逻辑任务调度到较少的操作系统线程上。Go 的 goroutine 在等待可轮询的套接字时可以挂起，套接字就绪后，网络轮询器会让它重新进入可运行状态。Java 虚拟线程在支持的阻塞 I/O 上可以挂起并释放承载它的平台线程。虚拟线程在 2023 年成为 Java 21 的正式功能。2025 年的 Java 24 消除了在 `synchronized` 内阻塞通常会造成的载体线程占用。某些原生调用中的阻塞仍可占住载体线程。Go 也有调度和垃圾回收开销，大量分配任务可能让这些成本出现在尾延迟中。[Go 网络轮询器](https://go.dev/src/runtime/netpoll.go)、[JEP 444](https://openjdk.org/jeps/444)和 [JEP 491](https://openjdk.org/jeps/491)。

Tokio 可以在单线程或线程池上调度 Rust future，取决于运行时配置。异步操作尚未就绪时，future 会让出执行权。Python 的 `asyncio` 通常在一个线程的事件循环中协作调度任务，等待可异步执行的 I/O 时才有机会让其他任务继续。同步库调用仍然会占住循环。默认配置下，CPython 的全局解释器锁（GIL）还限制同一进程内 Python 字节码的并行执行。可以用线程执行器隔离阻塞 I/O，计算任务则可能需要进程或另一种执行环境。两种卸载都需要给队列设上限。[Tokio 运行时](https://docs.rs/tokio/latest/tokio/runtime/index.html)、[Python asyncio 指南](https://docs.python.org/3/library/asyncio-dev.html)和 [CPython 全局解释器锁](https://docs.python.org/3/glossary.html#term-global-interpreter-lock)。

<figure>
  <a href="/images/field-notes/web-and-application-servers/concurrency-zh.svg"><img src="/images/field-notes/web-and-application-servers/concurrency-zh.svg" width="640" height="732" loading="lazy" alt="TCP 接收后调度 10,000 条连接的四种方式，比较各自的内存估算和阻塞单位。" /></a>
  <figcaption>图 2. 四种模型都要为套接字和协议状态付出资源成本，等待和执行由不同类型的工作单元承担。</figcaption>
</figure>

下表按二进制单位估算 10,000 条已建立连接的内存。假设每条套接字都需要 4 KiB 用户态连接状态。表里还列出各模型的额外开销，未计入内核套接字缓冲区、TLS 缓冲区、请求体缓冲区和已加载的应用数据。在实际测量中，这些开销可能占大头。线程栈预留的是虚拟地址空间，实际占用物理内存取决于使用情况。

<div class="table-scroll" role="region" aria-label="一万条连接的并发模型" tabindex="0">

| 模型 | 10,000 条套接字的估算开销 | 等待与执行相互影响的方式 |
| --- | --- | --- |
| 独立进程 | 39 MiB 连接状态，另加 9.77 GiB，每个子进程按 1 MiB 私有常驻内存估算 | 睡眠期间占用进程槽。唤醒时可能多出一个可运行的内核调度任务。 |
| 独立阻塞线程 | 39 MiB，另加 4.88 GiB 虚拟栈预留，每线程按 512 KiB 估算 | 睡眠期间占用线程槽。上限为 200 的池无法同时处理 10,000 条阻塞连接。 |
| 事件循环 | 39 MiB，另加少量固定的循环线程栈，例如 8 个循环 | 就绪事件可以成批返回。阻塞代码拖慢同一循环上的所有套接字。 |
| 运行时任务 | 39 MiB，若每条连接还持有 8 KiB 任务状态，则另加 78 MiB | 等待的任务可以释放载体线程。可运行队列太长或遇到阻塞代码时，工作仍可能停滞。 |

</div>

这些模型都没有固定的每请求上下文切换次数。切换取决于任务让出执行权或阻塞的频率、哪些套接字同时就绪，以及有多少核可用。大量空闲连接适合交给就绪循环或轻量任务。如果每个请求都需要 20 毫秒 CPU 时间，8 个完全可用的核在不计开销时最多每秒处理约 400 个请求。增加 goroutine、线程和套接字，可能只会增加等待这些核的工作量。即使运行时可以调度数千任务，仍可用池或信号量保护 4 核的配额，或者只有 30 条连接的数据库。

## 从启动程序到调用处理函数

通用网关接口（CGI）允许 Web 服务器委托可执行程序生成动态内容。传统 CGI 服务器为每个请求启动一个进程，把元数据放在环境变量里，通过标准输入传入请求体，再从标准输出读取响应。这样便于选择语言，也自然获得进程隔离。对短小的处理函数来说，每次启动解释器和重建状态就可能占掉大部分时间。FastCGI 定义了带帧边界的记录，让常驻程序可以处理多个请求。SCGI 和小写的 `uwsgi` 协议也定义了怎样把请求数据发给独立的监听进程，各自使用不同的线路格式。[CGI 规范](https://www.rfc-editor.org/rfc/rfc3875.html)、[FastCGI 规范](https://fastcgi-archives.github.io/FastCGI_Specification.html)、[SCGI 规范](https://python.ca/scgi/protocol.txt)和 [uwsgi 协议](https://uwsgi-docs.readthedocs.io/en/latest/Protocol.html)。

语言接口把部分交接工作搬到进程内。Python 的 Web 服务器网关接口（WSGI）传入请求环境和响应回调，应用返回可迭代的响应体字节。异步服务器网关接口（ASGI）提供一个 scope，外加用于接收和发送的异步可调用对象。Uvicorn 之类的服务器可以把请求体分片、断开连接和 WebSocket 消息表示为事件。Ruby 的 Rack 定义了返回状态、响应头和响应体的可调用对象。Jakarta Servlet 定义了容器生命周期和请求、响应对象。它可以运行在 Tomcat 上，后者的现代连接器把连接数和处理请求的线程数分别限制。Netty 是更底层的 Java 网络框架，围绕通道、处理管道和事件循环组织工作。[WSGI](https://peps.python.org/pep-3333/)、[ASGI](https://asgi.readthedocs.io/en/latest/specs/main.html)、[Rack](https://rack.github.io/rack/3.2/SPEC_rdoc.html)、[Servlet](https://jakarta.ee/specifications/servlet/6.1/jakarta-servlet-spec-6.1)、[Tomcat 连接器](https://tomcat.apache.org/tomcat-11.0-doc/config/http.html)和 [Netty 通道与管道](https://netty.io/4.1/api/io/netty/channel/ChannelPipeline.html)。

现在，代理与应用之间可以用持久 TCP 连接传输 HTTP/1.1，也可以用较少的连接承载多个 HTTP/2 流，或者在本机的 Unix 域套接字上跑 HTTP。Unix 套接字是传输方式，应用仍需与代理约定消息格式。Go 的 `net/http` 可以在监听端口的同一个二进制文件内调用处理函数。Rust 的 Hyper 可以在 Tokio 提供的传输层上处理 HTTP，再在同一进程里调用服务。两者都可以放在代理后面，由代理独立选择面向客户端的协议。[HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112.html)、[HTTP/2](https://www.rfc-editor.org/rfc/rfc9113.html)、[Go net/http](https://pkg.go.dev/net/http)和 [Hyper 服务端指南](https://hyper.rs/guides/1/server/hello-world/)。

代理知道直接对端的套接字地址。后面的应用看到的对端是代理。公网入口应删除或替换客户端提供的转发头，再添加经过核实的信息。应用只应接受受信任代理发来的 `Forwarded` 或 `X-Forwarded-For`，并明确哪些代理跳点可信。防火墙或经过认证的传输可以把上游监听端口限制为只接受这些代理的连接。客户端随意填入的地址不能影响限流、审计或访问权限判断。[Forwarded HTTP 扩展](https://www.rfc-editor.org/rfc/rfc7239)和 [Gunicorn 部署指南](https://gunicorn.org/deploy/)。

## 用缓冲空间换取独立的处理节奏

代理可以先缓冲完整的请求体，再发送给上游。照片慢慢上传时，慢网占的是代理连接和缓冲空间。空闲的上游可以很快接收已经完整的请求体。响应缓冲的方向相反。代理一边向客户端发送，一边预读应用的输出。只要输出已经进入有上限的代理缓冲区或临时文件，应用就可以完成这次工作。缓冲满了，代理会把压力传回写入方，或按配置中止传输。NGINX 可以分别控制请求和响应缓冲。[NGINX 代理模块](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)。

缓冲占用的存储可观。2,000 个并发上传如果各在内存里暂存 256 KiB，光这些数据就占 500 MiB，还没算连接状态。如果每个上传最多可达 8 MiB，这一批请求就可能需要约 15.6 GiB 的临时文件空间。单请求和总量都应设定预算。为请求头设置大小限制和读取期限。除了空闲读取计时器，还要给请求体设置大小上限及总耗时预算。否则，客户端在每次空闲超时前零星送来几个字节，就可能把工作槽占得远超预期。文件系统配额和独立的临时存储可以防止溢写挤掉日志或其他服务的空间。

流式路由改变了应用接收和送出字节的时机。对于[服务器发送事件](/zh/field-notes/server-sent-events/)（SSE）和大语言模型生成的 token，代理应该及时转发应用已经刷出的响应片段。也要检查同一路径上的压缩配置和 CDN 缓冲。大文件断点续传可以把数据流送到有上限的存储，也可以在授予范围受限的上传权限后直传对象存储。大文件下载可以走 CDN 或静态文件路径。WebSocket 隧道则双向传递实时帧。在流式路由上，慢消费者可能长期占住一条流和相应的应用状态。应限制待发送字节，并执行取消或明确的断开策略。SSE 流开着时，应避免一直借用同一条数据库连接。[Uvicorn 流量控制](https://uvicorn.dev/server-behavior/)。

## 池中的连接可能在借出时关闭

HTTP/1.1 持久连接让代理可以复用上游连接，节省建连成本。上游也要支持持久连接。Gunicorn 的 `sync` 工作进程没有这项支持，会在每个响应后关闭连接。请求间隔里，空闲连接留在池中。假设代理池的空闲超时是 60 秒，应用却在空闲 5 秒后关闭套接字。到第 5 秒时，应用开始关闭连接，代理可能还没看到关闭通知，就把新请求分给了它。代理的本地写入可能先显示成功，随后收到连接重置，也可能在读到响应头之前遇到文件结束。如果代理无法通过一次安全的重试取得响应，可能返回 502 Bad Gateway。代理已经看到对端关闭的连接应从池中移除。[NGINX 上游连接池设置](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#keepalive_timeout)和 [Gunicorn 持久连接设置](https://gunicorn.org/reference/settings/#keepalive)。

<figure>
  <a href="/images/field-notes/web-and-application-servers/upstream-zh.svg"><img src="/images/field-notes/web-and-application-servers/upstream-zh.svg" width="640" height="772" loading="lazy" alt="缓冲响应能提前释放工作单元，流式透传保持两侧连接。上游第 5 秒关闭时，仍在 60 秒复用窗口内的代理可能碰巧借出连接。" /></a>
  <figcaption>图 3. 缓冲决定字节何时经过代理。空闲连接复用还有另一种竞态，新请求和上游关闭可能同时发生。</figcaption>
</figure>

让代理在沿途最短的对端空闲超时之前就回收连接，并留出余量。空闲超时与连接最大寿命应分开配置。崩溃或滚动替换时，对端仍然可能突然消失。记录上游地址、连接是否复用（如果可查）、空闲时长以及是否已经收到响应头。错误集中在空闲约 5 秒时，就是一条排查线索。如果写入已完成但响应丢失，重试可能重复执行。应用需要持久化操作键之类的幂等保证，或者由代理确认这项操作来不及执行。HTTP/2 还提供 `GOAWAY` 排空信号和流数量限制。[连接池](/zh/field-notes/connection-pools/)、[超时](/zh/field-notes/timeouts/)和[重试](/zh/field-notes/retries/)几篇文章展开了这些策略。

## 在队列拖垮尾延迟前限制准入

应用服务器可能同时设有连接上限、已解析请求的队列、工作单元或任务上限，以及各项下游依赖的独立连接池。进程可以很快接收套接字，工作单元却仍然在等数据库连接。全局上限保护整个进程。为依赖或路由设置独立上限，可以避免某类工作耗完其他路由的槽位。慢速导出占满自己的池时，在预算内拒绝新的导出请求，并为轻量的状态查询保留容量。

利特尔法则把稳定系统中的平均在途工作量表示为平均吞吐量乘以工作停留在所选边界内的平均时间。如果应用每秒处理 500 个请求，平均执行时间为 20 毫秒，就平均有约 10 个请求正在执行。如果吞吐不变，平均排队时间升到 180 毫秒，另外还会有约 90 个请求在等。实际执行的依然只有最前面的 10 个。到达率持续超过完成率时，队列就没有稳定的平均长度，会持续增长，直到触发上限、超时或崩溃。利特尔法则给的是平均值，要为尾延迟留多少余量，仍要看突发测试和服务时间分布。

可以在开始昂贵工作前用信号量限制执行并发，留一段短而有界的队列承接突发请求。当排队已经耗掉太多请求时间预算时，只要还能作答就返回 503，并把取消传给下游调用。按调用方配额拒绝时返回 429。内核过载可能让客户端连状态码也收不到。背压指消费者满载后，让生产者减速或停下来。缺少上限和饱和时的处理方式，过量工作就会转移到内存、隐蔽的队列或重试里。

## 替换工作进程时排空已接收请求

主进程可以持有监听套接字并管理工作进程。收到 `HUP` 并成功重载时，NGINX 启动使用新配置的工作进程，通知旧的一组停止接收新连接并完成手上的工作。Gunicorn 的主进程也负责监管应用工作进程。Puma 的集群模式可以管理多个进程，每个进程运行一个线程池。Gunicorn 的 `max_requests` 可以在处理一定数量的请求后回收工作进程，`max_requests_jitter` 可以把重启时间错开。调查内存为何持续增长期间，定期回收可以限制影响。发布期间需要给预热、新旧工作进程并存，以及新建依赖连接池留出容量。[NGINX 进程控制](https://nginx.org/en/docs/control.html)、[Gunicorn 设置](https://gunicorn.org/reference/settings/)和 [Puma 架构](https://puma.io/puma/)。

替换 Pod 还要等路由更新。删除 Kubernetes Pod 时，宽限期立即开始，kubelet 会在发出停止信号之前执行配置的 `preStop` 钩子。停止信号通常是 `SIGTERM`。与此同时，控制面把端点标记为终止中，并把常规就绪状态置为 false。路由器和代理会异步获知变化，已有连接还可能传来请求。可以通过按实测配置的 `preStop` 等待时间或协调步骤，让应用在处理最后一批请求的同时等路由更新。收到停止信号后，停止接收新工作，排空已经接收的请求，关闭空闲的持久连接，并按各自协议排空流。宽限期用尽时，尚未退出的进程可能被强制终止。[Kubernetes Pod 终止流程](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)和[容器生命周期钩子](https://kubernetes.io/docs/concepts/containers/container-lifecycle-hooks/)。

<figure>
  <a href="/images/field-notes/web-and-application-servers/drain-zh.svg"><img src="/images/field-notes/web-and-application-servers/drain-zh.svg" width="640" height="772" loading="lazy" alt="NGINX 重载时新旧工作进程短暂并存。Kubernetes 的路由更新与 preStop 钩子并行，随后发送 SIGTERM 并在限时内排空。" /></a>
  <figcaption>图 4. 本机重载可以沿用监听套接字。Pod 替换时，路由更新走独立的时间线，也必须纳入停止预算。</figcaption>
</figure>

假设总预算为 30 秒，按观测给路由更新留 5 秒，给在途请求留 20 秒，再为清理和波动保留 5 秒。具体数值应在实际调用路径上测量。如果一条流能持续几小时，就提供重连与续传能力，或单独安排这类流的排空策略。应用排空期间，代理或 sidecar 要能继续往外发送响应。代理若转发给已经退出的进程，可能返回 502。应用如果仍然可达，却没能在代理的截止时间前作答，则可能返回 504。

## 找出哪项资源已经无法继续处理

**读写缓慢。** 对比客户端上传或下载耗时与上游请求耗时。入口还在一点点接收请求体时，Gunicorn 的同步工作池可能已经占满。如果路由直接从慢速流读取，线程型应用也可能耗尽请求线程。Puma 内置请求缓冲，因此要先确认读取发生在哪里，缓冲从哪里被绕过，再判断是不是请求线程卡住。对常规路由采用有上限的缓冲，然后分别测试大文件上传和 SSE。对比生产端和客户端的片段间隔，可以发现流式响应是否被意外缓冲。改变缓冲区大小之前，先跟踪占用量和临时磁盘用量。[Gunicorn 部署指南](https://gunicorn.org/deploy/)和 [Puma 架构](https://puma.io/puma/)。

**事件循环得不到执行机会。** 健康检查与普通流量同时卡住时，查看循环延迟和 CPU 采样。在 ASGI 中调用同步数据库驱动，或在 Node.js 循环上解析巨大的 JSON、同步运行密码学计算，都会推迟其他套接字的回调。交给其他执行单元的计算和阻塞 I/O 同样需要并发上限。调高连接上限无法让卡住的循环恢复。[Node.js 事件循环指南](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop)。

**慢依赖占满连接池。** 如果等连接的时间上涨而查询时间持平，先排查长事务或调用者过多，再考虑加线程。某个远程依赖变慢时，可以用独立的并发额度限制它，并让调用在剩余期限内结束。按路由记录获准执行、正在排队及被拒绝的请求数。存活检查可以独立判断进程是否仍在运行，就绪状态则应反映实例能否安全接收流量。

**静态文件挤占动态请求。** 如果结账写入和大图下载用同一批工作单元，图片会消耗带宽，并可能长时间占用响应缓冲区和工作单元。文件名包含内容指纹的对象可以从 CDN 或静态路径提供，并设定缓存策略。按对象类型监控源站流出的字节数和缓存未命中数。如果每次未命中仍打到应用，压力可能只是推迟到下一次发布或缓存到期。

让各边界的观测使用同一个请求标识。监听端记录 accept 溢出和描述符用量，入口记录上传和向客户端发送的耗时，代理记录连接上游及等到响应头的耗时，应用记录排队、执行和借用下游连接的耗时。按出错阶段区分 502 和 504。发布期间按工作进程批次或 Pod 聚合错误，观察是否碰到排空期限。[网络延迟到底来自哪里](/zh/field-notes/where-network-latency-comes-from/)讨论了这些队列之外的传输成本。

## 同样的职责可以落在不同的部署位置

小型内部服务可以把嵌入式 HTTP 服务和业务处理函数编译到同一个二进制文件中。依然要限制请求大小、执行并发，并及时停机。公网服务可以发展成一组副本，在入口做 TLS 和连接管理，把静态字节放到对象存储支撑的 CDN 上，应用副本按执行并发配置容量。规模再大一些，可以按地区、路由或租户设独立额度，防止一群慢客户端花光所有地区的执行预算。计算容量时要给副本故障和发布期间的重叠留空间。全球边缘入口可以终止面向公网的 HTTP/3，再用较简单的协议转发给区域应用服务器。

Kubernetes Ingress 或 Gateway 可以为多个服务提供统一的证书及路由策略。代理 sidecar 是与应用同住一个 Pod 的辅助容器，可以补充工作负载身份、服务间加密和本地遥测。它也带来另一套连接、缓冲区、超时策略和停机时序。控制应放在它所保护的资源附近。公网请求头在公网监听端限制，应用并发在运行时附近限制，每多一跳都要衡量实际运维成本。Envoy 的事件循环展示了与处理函数分开的传输职责。Caddy 展示了另一种选择，由 HTTP 服务器自行管理证书和 HTTPS。[Kubernetes Gateway API](https://kubernetes.io/docs/concepts/services-networking/gateway/)、[sidecar](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/)、[Envoy 线程模型](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/intro/threading_model)和 [Caddy 自动 HTTPS](https://caddyserver.com/docs/automatic-https)。

## 2020 年代初以来的变化

**边缘代理中的连接共享与内存安全。** 2022 年，Cloudflare 介绍了如何改用 Pingora 转发源站流量。此前每个进程有独立连接池，复用机会被切散。用 Rust 实现的 Pingora 采用多线程架构，可以跨线程共享连接。Cloudflare 在这次对比中报告，所有客户合计每秒新建的源站连接约为原先的三分之一。项目在 2024 年开源。安全 Rust 可以排除若干类内存错误，连接复用的变化则来自连接池的共享方式和归属策略。其他系统的收益取决于流量组成和连接池设计。[Cloudflare 的生产实践](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/)和[开源公告](https://blog.cloudflare.com/pingora-open-source/)。

**公网入口使用 HTTP/3。** 2022 年标准化的 HTTP/3 把 HTTP 映射到基于用户数据报协议（UDP）的 QUIC 上。QUIC 把传输层和 TLS 建连合并，并在同一连接上承载各自有序的流。丢包可以拖延丢失字节的那条流，其他流的已到达数据仍可交付。共享的拥塞控制依旧可能拖慢整条连接。手机切换网络时，连接迁移可以减少重连。部署需要 UDP 可达，也需要能回退到 HTTP/2 或 HTTP/1.1。监控要能区分 QUIC 建连、丢包与应用饱和。边缘入口收到哪种协议，都不改变应用的执行上限。[HTTP/3 规范](https://www.rfc-editor.org/rfc/rfc9114.html)和 [QUIC 规范](https://www.rfc-editor.org/rfc/rfc9000.html)。

**Linux 上基于完成通知的 I/O。** 有了 `io_uring`，进程可以向共享环形队列提交操作，再从完成环中取结果。批量提交可以减少系统调用，改变服务器处理文件和网络 I/O 的方式。应拿实际工作负载，与调优后的就绪事件循环比较。内核版本、开放的操作类型、取消行为、缓冲区生命周期以及部署环境的沙箱策略都会影响结果。服务器可以有选择地把它用于部分数据路径。[Linux io_uring 手册](https://man7.org/linux/man-pages/man7/io_uring.7.html)。

**托管运行时与边缘隔离实例。** 平台可以接管监听、准入和运行环境生命周期，再为每个请求调用函数。已经预热的环境可以复用，冷调用可能需要初始化运行时及应用。Cloudflare Workers 使用 V8 isolate，即共用运行时中的独立执行上下文，因此创建一个 isolate 的成本可以低于启动完整运行时。启动耗时只是端到端延迟的一部分，也没有通用的毫秒预算。WebAssembly 运行时可以围绕可移植模块划定边界，并由宿主明确授予能力。具体要核查平台对开放流、原生库、内存和实例回收的约束。长连接、大量内存状态和定制原生依赖可能更适合常驻服务。[Workers 执行模型](https://developers.cloudflare.com/workers/reference/how-workers-works/)、[Lambda 运行时生命周期](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtime-environment.html)和 [Wasmtime 宿主边界](https://docs.wasmtime.dev/security.html)。

## 分别估算连接容量和执行容量

做容量评估时，可以从请求暂用的资源入手。对客户端套接字，估算能开多少条，以及每条连接可以占用内存、描述符和缓冲区多久。对应用工作槽，估算可运行的工作和等待依赖的工作。对数据库连接，估算借出时长和哪些路由会共享。为每项资源设定期限，并选择可观测的饱和指标。如果能及时执行这些限制，且故障和重启满足服务要求，三个预算可以由同一个进程管理。

在加独立代理或另一层运行时之前，先验证需要隔离的故障。慢速上传时照常发正常请求，让一个下游依赖变慢，再试着在有流保持打开时滚动替换一个副本。观察哪条队列在增长，哪类工作失去了槽位。当故障被限制在为它设定的预算里，请求链路上的其他工作还能继续处理，这条边界就发挥了作用。

## 延伸阅读

- [C10K 问题](https://www.kegel.com/c10k.html)。原始笔记把并发客户端与描述符限制、就绪通知、磁盘 I/O 联系起来。
- [Linux listen 手册](https://man7.org/linux/man-pages/man2/listen.2.html)。它区分了握手已经完成和仍未完成的 TCP 连接队列。
- [Linux epoll 手册](https://man7.org/linux/man-pages/man7/epoll.7.html)。示例解释了怎样注册就绪事件，以及为什么边缘触发的消费者要读写至 `EAGAIN`。
- [Apache event MPM](https://httpd.apache.org/docs/current/en/mod/event.html)。它说明哪些套接字可以交出请求线程，哪些工作仍需要占用线程。
- [NGINX 代理模块](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)。文档列出请求缓冲和响应缓冲各自的参数和限制。
- [Gunicorn 部署指南](https://gunicorn.org/deploy/)。它把工作进程类型与慢客户端、流式传输及代理信任配置联系起来。
- [ASGI 规范](https://asgi.readthedocs.io/en/latest/specs/main.html)。这套接口直观展示了连接的 scope 与单个事件的区别。
- [JEP 491](https://openjdk.org/jeps/491)。它解释了 Java 24 如何减少虚拟线程占用载体线程的情况，以及哪些情况仍然存在。
- [Kubernetes Pod 终止流程](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)。流程展示了端点状态更新与容器终止怎样重叠。
- [Cloudflare 的 Pingora 生产实践](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/)。这个案例把共享连接池与实际观测到的源站连接变化联系起来。
- [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html)。它定义了 HTTP/3 的流，并描述 UDP 路径不可用时如何回退。
- [Linux io_uring 手册](https://man7.org/linux/man-pages/man7/io_uring.7.html)。提交和完成示例展示了批处理在哪些地方改变 I/O 路径。
