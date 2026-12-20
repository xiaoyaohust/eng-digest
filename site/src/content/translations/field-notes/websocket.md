---
title: "WebSocket 的生产实践"
description: "从打开握手追踪到消息送达，估算消息扇出、慢客户端和大规模重连的成本。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/websocket.zh-CN.png"
  alt: "从客户端经 WebSocket 网关到事件流的链路"
  width: 1200
  height: 630
---

仓库里开着一块库存看板。拣货员扫走最后一件商品，所有正在查看这件商品的屏幕都要更新。一秒后，其中一块屏幕改为订阅另一条货道。WebSocket 让服务端沿同一条打开的连接发送前一条更新，客户端也能沿它发出后一条请求。连接一直打开，系统就要维护连接状态和发送队列，并在链路断开时恢复。

## 从一次 HTTP 请求开始

最简单的看板每五秒查询一次库存。如果用户能接受几秒的延迟，这样就够了。每次请求都有截止时间，可以用常规 HTTP 工具观测，连续两次请求也能由不同进程处理。复用 HTTP 连接可以省去传输层建连。条件请求可以缩小数据未变化时的响应，请求频率仍然相同。

假设有 100,000 块看板，每五秒轮询一次。轮询均匀分布时，即使一整夜没有库存变化，服务也会每秒收到 20,000 次请求。如果更新在轮询间隔内随机出现，平均要等 2.5 秒才会被发现，之后还要算网络与处理时间。把间隔缩短到一秒，基线就会升到每秒 100,000 次请求。文中各项估算都是规划用的示例，假设随计算给出。

长轮询会让每个请求等到有更新或到达截止时间。更新少时，客户端发出的请求也少。更新频繁时，每收到一个响应或一批数据，客户端都要再发一个请求，需要用游标弥补两次请求之间的空档。服务端仍要挂起请求，超时后集中重试也会造成突发流量。服务端发送事件（SSE）则保持常规 HTTP 响应体打开，持续向客户端传输文本记录。客户端可以另发普通 HTTP 请求修改订阅。这种组合适合上行指令较少的看板。

## 打开 WebSocket

在经典的 HTTP/1.1 链路上，客户端先建立传输控制协议（TCP）连接。如果用的是 `wss://`，还要协商传输层安全协议（TLS）。随后客户端发出 HTTP 请求，要求把这条连接切换为 WebSocket。下面是 TLS 保护下的 HTTP 文本。[RFC 6455 打开握手](https://www.rfc-editor.org/rfc/rfc6455.html#section-4)

```http
GET /stock/live HTTP/1.1
Host: warehouse.example
Upgrade: websocket
Connection: Upgrade
Origin: https://warehouse.example
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Version: 13
Sec-WebSocket-Protocol: stock.v1
```

```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
Sec-WebSocket-Protocol: stock.v1
```

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  sequence:
    width: 84
    height: 34
    actorMargin: 48
    diagramMarginX: 8
    messageMargin: 26
    mirrorActors: false
---
sequenceDiagram
    accTitle: 通过 HTTP/1.1 打开 WebSocket
    accDescr: 客户端与网关建立安全连接，交换升级请求和响应，随后双向发送 WebSocket 消息。
    participant C as 客户端
    participant G as 网关
    C->>G: 建立 TCP 和 TLS
    C->>G: GET 请求升级
    G-->>C: 101 + Accept
    C->>G: 订阅
    G-->>C: 库存更新
```

</div>

上面的键值来自 RFC 示例。每次握手时，客户端生成一个新的 16 字节随机值，发送它的 Base64 编码。服务端把 RFC 指定的常量拼在这段编码字符串后，用 SHA-1 计算散列，再对结果做 Base64 编码，放入 `Sec-WebSocket-Accept`。客户端核验结果，确认对端理解这次升级请求。TLS 提供对端身份认证和传输保护。应用另外认证会话，并对每条订阅请求或指令做授权检查。浏览器可能自动携带 Cookie 等凭证。接受基于 Cookie 的会话前，要确认浏览器的 `Origin` 在预期范围内。用 `Origin` 判断浏览器请求的来源，用凭证确认身份。[RFC 6455 服务端握手](https://www.rfc-editor.org/rfc/rfc6455.html#section-4.2.2) · [WHATWG 打开握手](https://websockets.spec.whatwg.org/#opening-handshake)

服务端可以从客户端的提议中选定子协议 `stock.v1`，用它定义订阅、更新等消息的含义。扩展另行协商，会改变帧格式或负载处理方式。收到 `101` 后，双方在这条连接上使用 WebSocket。经反向代理时，代理到后端可以用另一条连接。HTTP/1.1 的 `Upgrade` 和 `Connection` 只在当前这一跳生效。NGINX 文档说明了如何在代理升级请求时显式转发这些首部。[NGINX WebSocket 代理](https://nginx.org/en/docs/http/websocket.html)

## 线上传输的一帧

TCP 按顺序向接收方交付字节。一次套接字读取可能只拿到半帧，也可能拿到好几帧。解析器先读两个字节，再按需读取扩展长度和掩码键，最后按声明的长度读取负载。第一个字节包含结束分片位（`FIN`）、三个扩展保留位（`RSV`）以及四位操作码。第二个字节包含掩码位和七位长度字段。字段值不超过 125 时直接表示长度。值为 126 或 127 时，接下来的 2 或 8 个字节才是无符号大端长度，8 字节形式的最高位必须为零。发送方使用能表示该长度的最短编码。[RFC 6455 帧格式](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.2)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: WebSocket 帧字段的传输顺序
    accDescr: 前两个字节之后，依次是可选的扩展长度、客户端帧携带的四字节掩码键，以及负载。
    A["字节 1 · 8 位<br/>FIN 1 · RSV 3 · 操作码 4"]
    B["字节 2 · 8 位<br/>MASK 1 · 长度 7"]
    C["扩展长度<br/>0、2 或 8 字节"]
    D["客户端掩码键<br/>MASK = 1 时为 4 字节"]
    E["负载<br/>按声明长度读取"]
    A --> B --> C --> D --> E
```

</div>

客户端每一帧都要掩码，控制帧也一样。客户端每次选择一个新的、不可预测的四字节键。负载的第 `i` 个字节与键的第 `i mod 4` 个字节做异或。接收方执行同样的运算恢复原始字节。服务端发送的帧不加掩码。掩码让浏览器代码无法指定中间设备在线上看到的确切字节。掩码键就在帧里，因此它不提供保密性。没有扩展时，20 字节客户端负载占用 26 字节的 WebSocket 帧，服务端发送同样的负载占用 22 字节。两者都还要另算 TLS 和传输开销。[RFC 6455 掩码](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.3) · [中间设备相关考量](https://www.rfc-editor.org/rfc/rfc6455.html#section-10.3)

文本消息以操作码 `0x1` 起始，组装完成后必须是合法的 UTF-8。二进制消息以 `0x2` 起始。如果 `FIN` 为零，后续分片使用操作码 `0x0`，直到某个分片把 `FIN` 设为一。一个 UTF-8 字符可以跨两个分片。基础 WebSocket 协议不允许不同消息的数据分片交错，但控制帧可以插在分片之间。关闭帧 Close（`0x8`）、探测帧 Ping（`0x9`）和回复帧 Pong（`0xA`）的 `FIN` 都为一，负载不能超过 125 字节。对端收到 Ping 后用相同负载回复 Pong，已经收到 Close 时除外。Close 可以带状态码和 UTF-8 格式的原因。接收方如果还没发过 Close，就要回复 Close。双方交换 Close 后，由服务端关闭底层 TCP 连接。[RFC 6455 分片与控制帧](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.4)

把大消息拆成分片后，发送方可以在消息发完前把 Ping 插入分片之间。这些帧仍共用一条有序字节流。如果 TCP 前面的字节丢失，后面的 Ping 要等缺口补齐，这叫队头阻塞。浏览器的 JavaScript WebSocket API 把协议层的 Ping 和 Pong 留给浏览器自己处理。看板可以在应用层交换消息，检查自己的事件链路是否有响应。[WHATWG Ping 和 Pong](https://websockets.spec.whatwg.org/#ping-and-pong-frames)

2015 年标准化的 `permessage-deflate` 扩展会在分帧前压缩消息。首帧用 `RSV1` 表明消息经过压缩。跨消息保留压缩上下文可以减少重复内容的开销，代价是每条连接的两个方向都可能占用额外内存。双方可以协商是否重置上下文，也可以限制压缩窗口。启用前，用有代表性的负载和活跃连接测量 CPU 与内存。限制解压后的消息大小，并单独评估同时包含秘密数据和不可信内容的流量能否启用压缩。[RFC 7692](https://www.rfc-editor.org/rfc/rfc7692.html)

## 从单网关扩到多个网关

单机可以维护一张从商品 ID 到订阅套接字的本地映射。库存服务提交变更后，网关找到订阅方，把编码好的消息放入各自的发送队列。单机的套接字数量或写出能力到顶时，把新连接分配给不同网关。一条连接从建立到关闭都留在接收它的网关上。其他网关也需要拿到自己的客户端关注的变更。

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: 库存事件扇出到多个网关
    accDescr: 已提交的库存变更进入事件日志和订阅路由。两个网关各自维护本地套接字映射，分别向自己的客户端投递。
    S["库存服务"] --> L["已提交事件日志"]
    L --> R["订阅路由"]
    R --> A["网关 A<br/>套接字映射"]
    R --> B["网关 B<br/>套接字映射"]
    A --> C["客户端"]
    B --> D["客户端"]
```

</div>

通过发布订阅层（Pub/Sub）按主题分发变更。网关在第一个本地客户端需要某个主题时向上游订阅，最后一个订阅方离开后取消订阅。路由器可以根据这些订阅关系，只向每个有需要的网关发一份，再由各网关在本地扇出。节点和流量都少时，把事件广播到所有网关更简单。按订阅路由会减少无用的跨主机流量，但网关挂掉后要清理订阅状态，订阅变更期间的消息缺口也需要能够恢复。

如果客户端必须补回漏掉的变更，就按商品或分区把事件写入持久化的有序数据源。事务发件箱（outbox）可以在同一事务中提交库存更新与待发送的事件。发布可以重试，因此同一次更新可能在投递链路上出现多次。为每条更新分配稳定的标识，并为每条有序流提供游标。订阅时，带序列号的原子快照能给客户端一个明确的起点。服务端必须在重放和实时投递的交接处防止漏发。一种做法是先订阅实时事件，再记录日志的最新位置。在固定预算内暂存实时事件，重放到记录的位置，然后依序发送暂存中超过该位置的事件。游标过期或队列溢出时，从更新的快照开始。

这条连接负责投递。TCP 确认只表示对端传输层收到了数据，本地写入成功甚至可能只意味着字节进了缓冲区。如果库存指令已经生效，而客户端收到结果前连接就断了，客户端要处理结果未知的情况。重试时沿用同一个幂等键，并在记录变更时一并保存它，这样指令处理方能返回已记录的结果。接收更新时，记录最后应用的游标并忽略重复事件。重连或者更换网关后，仍按这些规则处理。

## 为安静和繁忙的连接分别估算

早期的 [C10K 问题](https://www.kegel.com/c10k.html)关注如何同时服务一万个客户端，迫使工程师重新考虑给每条连接独占执行资源的成本。连接数到了百万，也就是有时所说的 C1M，单条连接哪怕只占一点资源，加起来也可能耗尽整台机器。TCP 套接字占用文件描述符和内核状态，流量到来时还要为收发队列分配内存。用户态保留 TLS 状态、解析缓冲区、订阅信息和待写数据。链路上的反向代理和网络地址转换（NAT）设备也可能保留状态。一个监听器能用同一本地端口服务多个客户端，因为已建立的 TCP 连接由两端的地址和端口区分。代理连接上游时可用的端口范围和 NAT 映射需要单独检查。

Linux 的 `epoll` 和 FreeBSD 的 `kqueue` 能通知少量事件循环，让它们处理就绪的套接字。在常见的非阻塞、边沿触发 `epoll` 用法中，读取方持续读出可用字节，直到套接字返回 `EAGAIN`。写入方保留尚未写完的数据，在套接字可写时继续，队列清空后停止关注写事件。事件循环也要公平地分配处理时间，避免一个繁忙的套接字或同步任务拖住其他连接的读操作和定时器。[Linux epoll 手册](https://man7.org/linux/man-pages/man7/epoll.7.html) · [FreeBSD kqueue](https://people.freebsd.org/~jlemon/papers/kqueue_freenix.pdf)

<div class="table-scroll" role="region" aria-label="连接资源估算" tabindex="0">

| 预算 | 估算示例 | 测量项 |
| --- | --- | --- |
| 套接字内存 | 100 万条连接 × 24 KiB ≈ 22.9 GiB | 用 TLS 和贴近实际的流量测量内核与进程新增的内存。缓冲区上限与实际分配量有差别。 |
| 心跳流量 | 100 万条连接 × 120 字节 ÷ 30 秒 = 4 MB/s | 假设每次往返在某一跳观测到 120 字节。分别统计各跳的包数、定时器工作量和流量。 |
| 热门主题扇出 | 每秒 20 次更新 × 50,000 个订阅方 × 200 字节 = 200 MB/s | 这是净负载的出口速率，还要另算分帧、加密和网络开销。既统计入口事件，也统计投递次数。 |
| 慢客户端队列 | 每秒 (40 − 10) 条消息 × 250 字节 = 7.5 kB/s | 速率保持不变时，60 kB 的空负载队列会在 8 秒内填满。跟踪字节数和等待时长。 |

</div>

这些是示例负载。先用安静套接字测出基线，再测试缓冲区填满、持续建连断连和协商压缩时的开销，这些在空闲测试中看不到。Linux 可以在配置限额内调整 TCP 接收缓冲区。用负载下测得的内存来设置准入限制，并留出一台节点失效所需的余量。[Linux TCP 套接字行为](https://man7.org/linux/man-pages/man7/tcp.7.html)

## 慢客户端与断开的链路

出站链路上有多级队列。应用先把消息放入网关队列，写操作再把字节送往内核发送缓冲区。网络与接收端协议栈随后把数据交给客户端，客户端应用还要继续处理。TCP 接收窗口很小或变成零时，各级缓冲区填满后，发送方的写入就会变慢。浏览器也可能正常从网络读取数据，但 JavaScript 来不及处理。属性 `bufferedAmount` 统计的是浏览器自己待发送的应用数据字节数。如果发送方需要知道接收端应用处理到了哪里，可以用显式配额或确认消息。[WHATWG WebSockets API](https://websockets.spec.whatwg.org/#the-websocket-interface)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: 发送队列与慢客户端处理
    accDescr: 事件先进入有上限的网关队列，再进入套接字发送缓冲区。若超过字节数或等待时间上限，可合并可替代更新，需要逐条恢复的更新则在重连后重放。
    E["进入的事件"] --> Q["有上限的发送队列"]
    Q --> B["套接字缓冲区"]
    B --> C["客户端"]
    Q --> L["字节数或等待上限"]
    L --> P["合并快照<br/>或续接重放"]
```

</div>

为每个套接字限制待发送数据的字节数和等待时间。如果新库存快照可以替代旧快照，待发送队列里只留最新值。如果客户端必须拿到每条有序增量，溢出时停止这条连接上的投递，由客户端从最后应用的游标处重放。连接的入站消息也可能超限。限制帧和消息的大小、解压工作量和指令速率。按连接和租户设限，避免一个繁忙的主题占满整台机器的队列。

进程崩溃后，传输连接可能很快中断。电脑休眠或网络路径故障时，连接也可能仍然显示为打开，直到有流量或定时器到期才暴露问题。核对各跳的空闲超时，设置留有余量的心跳间隔，并把各连接的定时器错开。NGINX 文档给出的 WebSocket 代理默认上游读取超时是 60 秒。Pong 说明对端协议栈作出了回应。如果业务需要确认库存事件也在处理，就跟踪应用层确认或进度标记。[NGINX 超时行为](https://nginx.org/en/docs/http/websocket.html) · [RFC 6455 Ping 和 Pong](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.5.2)

## 重连与部署

如果 300,000 个客户端在五秒内回来，重试前平均每秒就要打开 60,000 条连接。把首次尝试均匀分散到 60 秒内，平均值会降到 5,000。首次尝试用随机延时，后续失败用带抖动、设上限的指数退避。平均值掩盖峰值，因此要估算完整的恢复负载。建连可能涉及 TLS、身份认证、重建订阅和重放。为各阶段预留容量并限制并发工作量。客户端即使刚完成握手，也应保留原来的退避状态，等会话进入可用且稳定的状态再重置。[RFC 6455 异常关闭后的恢复](https://www.rfc-editor.org/rfc/rfc6455.html#section-7.2.3)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: 携带投递游标重连
    accDescr: 链路断开或网关下线后，客户端带抖动退避，重新建连并认证，然后重放保留的事件或获取新快照。
    F["链路断开或网关下线"] --> J["带抖动的退避"]
    J --> A["建连与认证"]
    A --> R["从游标重放<br/>或获取快照"]
    R --> L["继续实时投递"]
```

</div>

计划部署时，先停止向准备退役的网关分配新连接，再关闭现有连接。在限定的下线窗口内保留进程和它的路由。发送 Close 告知客户端连接即将关闭，分批释放连接，让客户端在健康节点上续接。协调进程退出期限、负载均衡器行为和编排器的宽限期。Kubernetes 会将终止中的端点标记为未就绪，此时已打开的套接字仍需要应用与整个流量路径处理。滚动部署期间，保持新旧消息格式和恢复游标兼容，直到旧连接退出。[Kubernetes Pod 终止流程](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)

## 按先耗尽的资源扩容

网关的连接数饱和时，增加网关，并按可用容量分配新会话。长会话可能让老实例一直满载，新实例却几乎空闲。按计划下线一部分网关或错开会话的结束时间，可以重新分配负载。事件路由饱和时，按决定顺序的键切分，让每条流都有归属。增加分区能分散相互独立的主题。单个热门主题仍要安排扇出，例如每个区域只接收一份事件，再在区域内分发，同时保留源头确定的顺序。

扩到全球时，让客户端就近接入，再明确每条流在哪个区域写入和排序。就近的网关可以把指令转给流的归属区域，多一跳网络延迟，换来集中确定的更新顺序。故障后，异步副本只能重放到已复制的位置。要明确哪些已经确认的更新可能在切换后缺失。恢复游标应包含流标识和位置，新区域无法从该位置重放时就用快照。确保归属变更后，原写入方无法继续发布权威更新。为幸存区域预留重连与重放的容量，也要估算流量转移后的稳定负载。

## 观测建连、投递和恢复

记录建连尝试数、成功数、建连延迟、每个网关的连接数和连接存续时长。按握手阶段拆分失败，按关闭码或传输错误拆分断开原因。关注事件循环延迟、文件描述符用量、内存、队列字节数和等待最久的一条消息。连接数正常时也可能已有积压。对一部分客户端采样，从事件提交开始量到收到应用层确认，并监控游标重放次数、过期数量和快照回退次数。把连接标识放入采样日志或链路追踪，避免拿它当指标维度。

压测除了覆盖正常吞吐量，还要模拟故障发生的方式。在客户端订阅热门主题时移除一个网关。暂停一组客户端的读取。切断路由且不发送 Close。测量投递何时恢复、多少客户端要回退到快照，再对照网络、内存和 CPU 预算。生产准入上限要考虑节点故障和反复建连的成本。

## 生产系统如何分工

Slack 在 2023 年公开的架构中，把连接与订阅状态放在分布各地的网关。频道服务用一致性哈希划分频道的归属。频道服务将事件交给有订阅的网关，网关完成本地分发。Slack 还描述了如何把故障区域的网关流量逐步移到另一区域。这样，客户端接入和频道归属可以分别扩展，代价是多了一跳路由，两边都要维护状态。要同时监控频道到网关和客户端到网关的链路。[Slack 工程团队](https://slack.engineering/real-time-messaging/)

Discord 在 2017 年的 Elixir 文章中写到，每个 WebSocket 会话有一个进程，每个群组（Discord 称为 guild）也有负责它的进程。大群组让跨主机扇出的成本上升，Discord 按目标节点把投递分组，再把工作分摊到各目标节点。2023 年的文章又介绍了用单独的发送进程负责跨主机扇出，把这部分工作移出群组进程。跨主机的重复发送减少后，边缘节点的工作量仍随在线接收者数量增长。只测空闲连接会漏掉这一块。[Discord 2017 年文章](https://discord.com/blog/how-discord-scaled-elixir-to-5-000-000-concurrent-users) · [Discord 2023 年后续文章](https://discord.com/blog/maxjourney-pushing-discords-limits-with-a-million-plus-online-users-in-a-single-server)

托管服务可以代管传输状态。Amazon API Gateway 从 2018 年起提供 WebSocket API，文档列出的默认限额包括每个账号在每个区域每秒 500 次新建连接、10 分钟空闲超时以及两小时最长连接时长。后端投递时要考虑连接更新频率和已经失效的连接 ID。Cloudflare 在 2023 年推出了 Durable Objects 的休眠 API 测试版。对象空闲时，平台可以把它移出内存，同时保留它已接受的 WebSocket 连接。收到事件后可以重建对象，从连接附件恢复套接字关联数据，再按需重建其他状态。两种模式都把套接字运维交给平台。要持久保存哪些内容、如何授权投递以及怎样补回缺失的消息，仍由应用决定。[AWS 发布公告](https://aws.amazon.com/blogs/compute/announcing-websocket-apis-in-amazon-api-gateway/) · [AWS 限额](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-execution-service-websocket-limits-table.html) · [Cloudflare 发布记录](https://developers.cloudflare.com/workers/platform/changelog/#2023-05-26) · [Cloudflare 休眠文档](https://developers.cloudflare.com/durable-objects/best-practices/websockets/)

## HTTP/2、HTTP/3 与 WebTransport

2018 年的 RFC 8441 把 WebSocket 放进一条 HTTP/2 流。服务端先声明支持扩展 CONNECT。客户端用 `:method = CONNECT` 和 `:protocol = websocket` 打开一条流。成功的 2xx 响应建立隧道，之后在流数据中传输 WebSocket 帧。协议伪首部取代 HTTP/1.1 的 `Sec-WebSocket-Key` 和 `Sec-WebSocket-Accept` 交换。其他 HTTP/2 流可以共用此连接，丢包仍可能在共用的 TCP 字节流上同时阻塞它们。[RFC 8441](https://www.rfc-editor.org/rfc/rfc8441.html)

2022 年的 RFC 9220 规定了 HTTP/3 上对应的机制。QUIC 在每条流内按顺序交付数据。一条流丢包时，它可能要等待，另一条已收到所需字节的流可以继续，但仍受连接级流控与拥塞约束。每个 WebSocket 仍然只用一条有序流。同一个 WebSocket 上的多种逻辑消息共用这一顺序，缺失字节时都要等。某个代理支持 HTTP/3，无法据此判断链路各跳能否协商 WebSocket。沿实际部署路径测试，并记录协商出的协议。Envoy 文档说明，在配置过的中间跳可以把 HTTP/1.1 Upgrade 转换成扩展 CONNECT。[RFC 9220](https://www.rfc-editor.org/rfc/rfc9220.html) · [QUIC 流](https://www.rfc-editor.org/rfc/rfc9000.html#section-2) · [Envoy 升级机制](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/http/upgrades.html)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: WebSocket 的承载方式与 WebTransport
    accDescr: HTTP/1.1 Upgrade 占用整条连接，HTTP/2 和 HTTP/3 的扩展 CONNECT 为每个 WebSocket 使用一条流，WebTransport 则提供多条流和数据报。
    A["HTTP/1.1 Upgrade<br/>一条连接"]
    B["HTTP/2 扩展 CONNECT<br/>一条 HTTP/2 流"]
    C["HTTP/3 扩展 CONNECT<br/>一条 QUIC 流"]
    D["HTTP/3 上的 WebTransport<br/>多条流和数据报"]
    A --> B --> C -.-> D
```

</div>

HTTP/3 上的 WebTransport 可以在一个会话里使用多条可靠的单向流与双向流，还能发送不可靠的数据报。变化快的预览可以走数据报并容忍丢失，库存修正则可以走可靠流。应用负责界定流内的消息边界，也要决定如何处理不同流之间的顺序。2026 年，万维网联盟（W3C）发布了浏览器 API 的候选推荐快照，HTTP/3 线协议绑定仍是互联网工程任务组（IETF）的草案。对于同一会话内需要多种投递方式的应用，这是仍在发展的选项。采用前要核验浏览器及网络的覆盖范围。[W3C WebTransport](https://www.w3.org/TR/webtransport/) · [IETF HTTP/3 绑定草案](https://datatracker.ietf.org/doc/draft-ietf-webtrans-http3/)

## 选择合适的投递方式

<div class="table-scroll" role="region" aria-label="投递方式对比" tabindex="0">

| 方式 | 持续打开的部分 | 投递与恢复 | 适用场景 |
| --- | --- | --- | --- |
| HTTP 轮询 | 各次请求响应彼此独立，可以复用传输连接 | 下次请求获取最新快照，数据新鲜度取决于轮询间隔。 | 变更少，能容忍读到旧值 |
| 长轮询 | HTTP 请求挂起，直到有更新或超时 | 带游标再次请求，补上请求之间的缺口。收到响应后本次轮询结束。 | 事件频率低，要尽快投递且希望用普通 HTTP 处理器 |
| 服务端发送事件 | 一条 HTTP 响应向客户端持续传送文本事件 | 浏览器在有事件 ID 时携带 `Last-Event-ID` 重连，服务端负责重放。 | 以服务端向浏览器推送为主 |
| WebSocket | 一条全双工的有序消息通道 | 文本或二进制帧，跨会话恢复由应用定义。 | 浏览器或原生客户端频繁双向通信 |
| gRPC 流式调用 | 一次远程过程调用通常占用一条 HTTP/2 流 | 消息有类型，调用可设截止时间，每个方向内有序。应用负责定义如何续接。 | 共享消息结构、使用原生客户端的服务间通信 |
| WebTransport | 一个会话包含多条流和数据报 | 每条流可靠且有序，数据报尽力交付。应用选择投递和恢复方式。 | 对不同消息有不同可靠性要求的交互式通信 |

</div>

SSE 的事件 ID 告诉服务端该从哪里开始重放，前提是事件源保留了所需数据。原生 gRPC 客户端支持双向流。官方 gRPC-Web 客户端提供一元调用和服务端流式调用，所以要确认浏览器端实际支持的调用模式。应用能提供怎样的投递保证，需要在选择传输协议之外单独决定。[HTML EventSource](https://html.spec.whatwg.org/dev/server-sent-events.html) · [gRPC 调用模型](https://grpc.io/docs/what-is-grpc/core-concepts/) · [gRPC-Web 流式支持](https://github.com/grpc/grpc-web#streaming-support)

## 先约定投递行为，再估算连接数

从一条更新最长能等多久、漏掉后有什么后果入手。规模小时，普通 HTTP 轮询可以满足宽松的数据新鲜度要求。流式投递能满足更短的时限，前提是队列和接收端能跟上。若流里只有提示数据失效的通知，后续刷新能够修复状态时，可以丢掉这类通知。需要保留变更的事件流则需要保留数据源、提供游标，并明确客户端最长可以离线多久。

有三种假设容易让容量或正确性设计出错。增加网关可以多接连接，但热门发布方或下游接口仍可能限制投递能力。订阅路由卡住时，心跳仍可能成功。服务端调用发送成功时，客户端界面也可能没看到那条消息。用客户端实际收到的结果定义投递和恢复目标，并在故障切换时验证，因为写入、重放和重连这时会争抢资源。

架构评审时，明确每条在线连接由谁持有、每条流由谁确定顺序、历史数据由谁保存。估算最热门的主题，以及会让最多客户端离线的节点或区域失效时的容量需求。约定客户端如何表明自己读到了哪里、这个位置能重放多久，以及位置过期后会收到什么状态。审查事件路径时，也审查指令路径。如果变更可以已经提交而客户端还不知道结果，就定义重试如何找到第一次的结果。

在线网关持有套接字和有上限的队列。持久化数据源保存客户端回来后仍须看到的内容。升级握手打开客户端到网关的路径，恢复约定告诉客户端路径断开后怎样找回状态。流量最忙的时候，以及部署打断连接的时候，两部分都要能工作。

## 延伸阅读

- [RFC 6455](https://www.rfc-editor.org/rfc/rfc6455.html) 规定了握手、帧的位布局、掩码规则和关闭流程。
- [RFC 7692](https://www.rfc-editor.org/rfc/rfc7692.html) 解释了如何协商压缩、保留上下文和限制窗口。
- [WHATWG WebSockets 标准](https://websockets.spec.whatwg.org/) 定义了浏览器 API，包括发送缓冲与关闭行为。
- [Linux epoll 手册](https://man7.org/linux/man-pages/man7/epoll.7.html) 解释了就绪通知、边沿触发和非阻塞读取。
- [RFC 8441](https://www.rfc-editor.org/rfc/rfc8441.html) 规定如何把一条 HTTP/2 流变成 WebSocket 隧道。
- [RFC 9220](https://www.rfc-editor.org/rfc/rfc9220.html) 说明同一机制怎样映射到 HTTP/3 的流与关闭操作。
- [WebTransport over HTTP/3 草案](https://datatracker.ietf.org/doc/draft-ietf-webtrans-http3/) 描述了仍在演进的会话、流和数据报之间的关系。
- [Slack 消息架构](https://slack.engineering/real-time-messaging/) 展示了跨地域网关、频道归属和故障区域下线。
- [Discord 的 Elixir 扇出](https://discord.com/blog/how-discord-scaled-elixir-to-5-000-000-concurrent-users) 描述了怎样按目标节点合并跨主机投递。
- [Cloudflare WebSocket 休眠文档](https://developers.cloudflare.com/durable-objects/best-practices/websockets/) 说明了对象移出内存后哪些连接状态可以保留，以及如何恢复。
