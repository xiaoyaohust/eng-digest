---
title: "浏览器与移动 App：系统中的客户端"
description: "从一次点击讲到一次写入提交，依次经过浏览器的进程与缓存、手机的无线电、被挂起的应用，以及必须长期兼容旧版本的后端。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/browsers-and-mobile-apps.zh-CN.png"
  alt: "一次点击先经过界面、本地存储和网络栈，然后才到达服务器"
  width: 1200
  height: 630
---

一家快递公司给司机配了手机 App，给调度员配了网页控制台。司机站在地下车库里，点了一下“已送达”。手机的蜂窝无线电正在休眠，唤醒大约要四分之一秒。请求刚发出去，信号断了。司机锁屏走开，几秒之后操作系统把应用挂起。办公室里，调度员的浏览器标签页仍然显示这一站没有完成，因为它读的是路线的缓存副本。

这个系统里的服务器可能全都健康，两个人看到的事实却不一样。结果取决于一段运行在别人设备上的代码。公司并不拥有这些设备，看不见中间的网络，调度权也在 Apple、Google 和浏览器厂商手里。架构图往往把这段代码画成一个写着“客户端”的方框，再引出一根箭头。本文要打开这个方框。

## 只负责显示的客户端

司机 App 的第一版可以很小。点击发出请求，屏幕显示加载动画，响应回来后换成新数据。所有状态都在数据库里，客户端手上的东西全都可以重新获取，因此很容易推理。早期的网页应用天然就是这样，每次点击都会加载一个由服务器渲染好的完整页面。

在办公室 Wi-Fi 上，服务器只有 10 ms 远，这个设计没有问题。随着它依赖的假设逐个失效，它也逐渐撑不住。往返时间（RTT）是 80 ms 时，一个界面要做四次前后依赖的调用，光等网络就至少要 320 ms。链路丢包时，有些调用永远等不到回应，应用也没有记下司机想做什么。请求还没结束进程就被杀掉，用户的意图随之消失。服务器改了一个字段名，所有已安装的旧版应用会同时出错。

每一项修补都会把一部分状态或决策搬到设备上。缓存省掉一次往返，也带来过期数据。把待发送的写入存进队列，可以熬过断网，也带来重复和冲突。本地渲染掩盖了延迟，也多出一份事实副本。几轮修补之后，客户端就成了服务器部分数据的一个副本。它有自己的存储和调度器，还有一条经常断开的链路。后文都按这个视角来看待它。

## 一次点击引发了什么

触摸或点击以操作系统事件的形式到来，排进界面所属线程的队列。浏览器把它叫作主线程，iOS 和 Android 也是这样。这个线程运行事件处理函数，更新应用状态，计算布局，准备下一帧。这些工作一次只能做一件。

节奏由屏幕决定。60 Hz 的屏幕每 16.7 ms 要一帧，120 Hz 的屏幕每 8.3 ms 要一帧。浏览器或界面框架自己也要占用一部分时间，留给应用代码的不足一整帧。一个处理函数占住主线程 100 ms，在 60 Hz 下会错过 6 帧，在 120 Hz 下会错过 12 帧，这期间到来的点击也只能排在后面。[Android 的渲染指南](https://developer.android.com/topic/performance/issues/render)给出了同样的帧预算，并把超过 700 ms 的帧算作冻结帧。Android 应用如果五秒没有响应输入，系统会报告[应用无响应（ANR）](https://developer.android.com/topic/performance/issues/anr)。

发送请求并不占用主线程。处理函数把请求的描述交给在别处运行的网络组件，线程就可以继续工作。代价在响应回来时出现。字节要解密、解压、解析，再变成对象，与现有状态比对，最后画出来。解析的开销常常出人意料。假设一部中端手机解析 JavaScript 对象表示法（JSON）的速度是每秒 50 MB，一份 2 MB 的响应要花 40 ms。如果这件事发生在主线程上，就超过了 60 Hz 下的两帧。原生应用可以在后台线程解析。网页可以用 worker，不过结果通常还要复制回来。

网络时间和帧时间相差一个数量级，把两者放在一起算，就能解释大多数界面上的决定。取 80 ms 的 RTT 和 40 ms 的服务端处理时间。再假设手机的无线电正在休眠，唤醒需要 260 ms，这个数字来自后文引用的测量。一次冷请求还要完成域名系统（DNS）查询、传输控制协议（TCP）建连、传输层安全协议（TLS）1.3 握手，以及请求本身。假设每一步各花一次往返。

```math
\begin{gathered}
T_{\text{cold}} = 260 + 80 + 80 + 80 + (80 + 40) = 620\ \text{ms} \\
T_{\text{warm}} = 80 + 40 = 120\ \text{ms}
\end{gathered}
```

在 60 Hz 下，冷请求大约跨越 37 帧，热请求大约跨越 7 帧。两者都放不进一帧，所以无论怎样优化服务器，一次往返都不会有手指直接触发的感觉。界面要在下一帧回应点击，就只能依靠本地状态。随后网络再来确认或纠正用户已经看到的内容。[网络延迟到底来自哪里](/zh/field-notes/where-network-latency-comes-from/)详细拆解了网络这一段。

## 浏览器内部

现代浏览器就像一台机器上的小型分布式系统。Chrome 和 Edge 都基于 Chromium，它把工作分给权限不同的多个进程。浏览器进程管理标签页、地址栏和权限，也决定页面在哪里加载。网络服务负责 DNS、套接字、TLS、Cookie 和 HTTP 缓存。渲染进程运行页面代码，把它变成绘图指令。GPU 进程完成栅格化并把结果显示出来。[Chrome 官方的浏览器内部导览](https://developer.chrome.com/blog/inside-browser-part1)展示了这些进程怎样配合。

这样拆分是为了安全和故障隔离。渲染进程执行的是陌生人的代码，因此运行在沙箱里，需要文件或网络时必须向其他进程申请。站点隔离更进一步，把一个渲染进程锁定到一个站点。即使页面被攻破，或者通过处理器侧信道读到了内存，拿到的也只有自己站点的数据。Chrome 2018 年在桌面端启用这项机制时，Google 报告真实负载下[总内存大约增加 10% 到 13%](https://security.googleblog.com/2018/07/mitigating-spectre-with-site-isolation.html)。手机的内存更紧张。根据 [Chromium 的进程模型文档](https://chromium.googlesource.com/chromium/src/+/main/docs/process_model_and_site_isolation.md)，Android 版 Chrome 只在内存约 2 GB 以上的设备上隔离部分站点，Android WebView 则不支持多个渲染进程。

### 从输入地址到页面出现

调度员打开控制台时，浏览器进程向网络服务请求文档。网络服务先看有没有 service worker 和缓存的响应，没有就复用已有连接或新建连接。响应的头几个字节到达后，浏览器判断它是 HTML，选定一个渲染进程，把数据流交过去。从这时起，网络还在传输，渲染进程已经开始解析。

解析产出文档对象模型（DOM），也就是由元素组成的树。样式表产出另一棵规则树，叫 CSS 对象模型（CSSOM）。浏览器把两者结合起来计算样式，在布局阶段算出每个盒子的位置，在绘制阶段记录绘图命令，再把各个图层合成一帧。合成器有自己的线程，所以主线程繁忙时，滚动和部分动画仍然流畅。

首次绘制要等两类依赖。文档头部的样式表加载完之前，浏览器不会显示内容，因为没有样式就画出来，片刻之后又得全部重画。没有 `async` 或 `defer` 的普通脚本也会让解析器停下，因为脚本可能修改文档。脚本还可能读取计算后的样式，所以又要等前面的样式表。为了追回一部分时间，浏览器会运行第二个轻量解析器，叫预加载扫描器。它在原始 HTML 里提前往后读，先请求主解析器还没走到的图片、脚本和样式表。[预加载扫描器指南](https://web.dev/articles/preload-scanner)列出了它看不见的内容，包括脚本插入的图片和 CSS 里引用的背景图。如果整个页面都用 JavaScript 生成，扫描器就什么资源也发现不了。

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/request-to-render-zh.svg" title="查看原图"><img src="/images/field-notes/browsers-and-mobile-apps/request-to-render-zh.svg" width="640" height="1010" loading="lazy" decoding="async" alt="页面加载从浏览器进程出发，经过 service worker 和 HTTP 缓存，再到带连接池的网络服务，然后跨越网络。返回的字节流进渲染进程，解析器和预加载扫描器并行工作。样式表和普通脚本会阻塞从 DOM 与 CSSOM 到布局和绘制的路径。合成在独立线程上进行，最后由 GPU 进程输出这一帧。" /></a>
  <figcaption>图 1. 一次页面加载要跨越多个进程。琥珀色标出的样式表和普通脚本，以及繁忙的主线程，都可能让已经下载好的内容迟迟不能显示。</figcaption>
</figure>

### 优先级决定头几次往返传什么

页面在头几千字节里就可能发现几十个资源，此时连接的速度还没有提上来。浏览器根据类型和位置给每个资源分配优先级。在 Chrome 里，头部的样式表从最高级开始，图片通常从低优先级开始，布局之后如果发现它在视口内，才会提高。等到那时，最重要的图片可能已经白等了一整轮布局。页面可以用 `fetchpriority` 属性在标记里直接说明重要程度。[Fetch Priority 文档](https://web.dev/articles/fetch-priority)

这个提示还要在传输途中保留下来。HTTP/2 和 HTTP/3 在一条连接上传送许多响应，怎样交错由服务器决定。HTTP/2 最初的优先级树很复杂，各家实现也参差不齐，现行规范已经弃用。[RFC 9218](https://www.rfc-editor.org/rfc/rfc9218.html) 用两个值取代了它：一个是 0 到 7 的紧急程度，另一个标志说明响应能不能边收边用。如果服务器或内容分发网络（CDN）忽略这些值，连接就可能被图片占满，样式表只能等着，浏览器对此无能为力。

## 网络在浏览器这一侧的样子

页面代码调用 `fetch`，看不到任何套接字。复用连接、新建连接还是让请求排队，都由浏览器决定。这些规则左右着性能，又很容易被忽略，因为等待发生在任何服务器能记录日志之前。

### 连接上限、域名分片与连接合并

在实践中，一条 HTTP/1.1 连接同一时间只能承载一次请求和响应，浏览器于是同时打开多条。Chromium 的源码设定了[每个主机 6 条连接，每个连接池的软上限是 256 条](https://chromium.googlesource.com/chromium/src/+/main/net/socket/client_socket_pool_manager.cc)。假设页面需要 30 个小文件，每个 80 ms。每次 6 个，要走五轮，共 400 ms。如果 30 个请求在一条 HTTP/2 连接上多路复用，它们可以一起发出，总时间只比一次往返加传输时间多一点。

这个上限催生了一种变通办法，叫域名分片。网站把资源分散到 `img1`、`img2` 这样的域名下，每个域名各得 6 条连接。到了 HTTP/2，这种做法反而成了负担。每多一个域名，就可能多一次 DNS 查询和握手，而且优先级无法跨连接生效。HTTP/2 允许连接合并，只要证书覆盖另一个主机名，客户端就可以用同一条连接访问它。浏览器通常还要求两个域名解析到同一个地址。服务器如果无法在这条连接上处理某个请求，会返回 `421 Misdirected Request`。[RFC 9113，连接复用](https://www.rfc-editor.org/rfc/rfc9113.html#section-9.1.1)

HTTP/3 运行在 QUIC 之上，QUIC 是建立在用户数据报协议（UDP）上的传输协议。它把传输层建连和 TLS 握手合并成一次往返，丢了一个包也不会拖住不相关的流。以前连接过的客户端可以在第一批数据包里就带上数据，这叫 0-RTT。攻击者截获后可以重放这些数据，所以它适合安全的读取。服务器不愿冒险时，可以返回 [`425 Too Early`](https://www.rfc-editor.org/rfc/rfc8470.html)。浏览器通常通过响应头或 DNS 记录得知服务器支持 HTTP/3，因此首次访问可能仍走 HTTP/2。[HTTP 如何工作：从 HTTP/1.1 到 HTTP/3](/zh/field-notes/http-versions-https-and-tls/)讲解了这些协议，[连接池的生产实践](/zh/field-notes/connection-pools/)讲解了一般意义上的连接池。

### 只有浏览器才付的那次往返

浏览器会用同一个用户的凭证运行来自许多网站的代码，因此必须执行同源策略。来自 `console.example` 的脚本不能读取 `api.example` 的响应，除非 API 通过跨源资源共享（CORS）放行。旧式 HTML 表单发不出的请求，例如带 `Authorization` 头或 JSON 请求体的请求，浏览器会先发送一个 `OPTIONS` 请求，称为预检，得到许可后才继续。

RTT 是 80 ms 时，每次没有缓存的预检都会让实际请求晚出发 80 ms。服务器可以用 `Access-Control-Max-Age` 让浏览器记住答案。没有这个头时，默认只记五秒。Chromium 的上限是两小时，Firefox 是 24 小时。[MDN 对 Access-Control-Max-Age 的说明](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Max-Age) 许可按 URL 保存，如果 API 把标识符放在路径里，每个标识符都要重新预检。让 API 与页面同源，就能省掉这次交互。原生应用没有同源策略，也从不发送预检，所以移动端和网页端的工程师访问同一个接口，测出的延迟可能不同。

CORS 保护的是用户，防的是其他网站。对于无视它的程序，它不能给服务器任何保护，`curl` 发请求时根本不会先问。

## 缓存与本地存储

最快的请求是没有离开设备的请求。浏览器有好几个地方可以直接给出答案，各自对新鲜度的理解也不同。刚用过的资源可能来自渲染进程的内存。Service worker 是网站安装在页面和网络之间的一段脚本，可以从它自己控制的缓存里返回结果。磁盘上的 HTTP 缓存遵循服务器发来的响应头。CDN 排在所有这些之后。

下面是快递 API 的三个响应，可以看出服务器单靠响应头就能表达多少意思：

```http
GET /assets/app.4f9c1d.js
Cache-Control: public, max-age=31536000, immutable

GET /api/routes/today
Cache-Control: private, no-cache
ETag: "route-8812-v41"

GET /api/depots
Cache-Control: public, max-age=60, stale-while-revalidate=600
```

脚本的文件名里带有内容哈希，新构建会得到新的 URL，旧文件可以放心缓存一年。路线数据可以存下来，`no-cache` 要求浏览器每次复用之前先向服务器确认。浏览器把 `ETag` 带回去，如果路线没有变化，只需要一个没有响应体的 `304` 小响应。这样节省了带宽，往返仍然要付。站点列表在 60 秒内是新鲜的。之后的 600 秒里，浏览器可以立即显示旧副本，同时在后台刷新。用户马上得到答案，内容最多可能是 11 分钟前的。[RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) 定义了缓存规则，[RFC 5861](https://www.rfc-editor.org/rfc/rfc5861.html) 定义了使用旧副本的扩展。

没有任何缓存头的响应仍然可能被存下来。HTTP 规范允许缓存自行估计有效期，通常依据资源上次修改距今多久。每个响应都应该明确写出策略，绝不能存储的响应也不例外。

缓存还按隐私边界划分。如果两个网站从同一个 CDN 加载同一个库，共享缓存会让其中一个网站测出用户是否访问过另一个。现在的浏览器除了 URL，还会用顶层站点作为缓存键的一部分。Chrome 在 2020 年的 86 版本做出这项改动时，测得[缓存未命中率上升约 3.6%，来自网络的字节增加约 4%](https://developer.chrome.com/blog/http-cache-partitioning)。因此，从公共 CDN 加载常用库，新访客已经不能沾其他网站的光，用上现成的缓存。

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="客户端各存储层对比">

| 存储层 | 适合存什么 | 数据怎样消失 |
| --- | --- | --- |
| 页面或应用进程的内存 | 当前界面用到的已解码对象和图片。读取远低于 1 ms。 | 页面关闭、进程终止或内存紧张。要假设它随时会消失。 |
| 磁盘上的 HTTP 缓存 | 服务器能用响应头描述新鲜度的响应。 | 过期、重新验证失败、为腾空间被淘汰，或用户清除数据。 |
| Service worker 的 Cache API | 网站希望离线提供的完整响应。 | 由网站自己的代码删除。它不会自动让条目过期。 |
| IndexedDB，或原生应用里的 SQLite | 结构化记录、同步游标和排队的写入。 | 应用代码删除，浏览器里可能被淘汰，原生应用卸载时清除。 |
| `localStorage` | 少量简单设置。它是同步接口，会阻塞主线程。 | 应用代码删除或被淘汰。凭证和队列不要放在这里。 |
| Cookie | 服务器每次请求都要读取的会话标识。 | 由 `Max-Age`、`Expires` 或浏览器自身的限制决定。 |

</div>

浏览器存储是借来的。默认情况下它只提供尽力而为的保证，磁盘紧张时，浏览器会先淘汰最久没有使用的源的数据。[MDN 对存储配额与淘汰的说明](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria) 如果用户[使用 Safari 满七天都没有与某个网站互动](https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/)，Safari 还会删除该网站由脚本写入的存储。调度员休假回来，可能面对一个空数据库。只存在于浏览器存储里的写入都有期限，而这个期限不由网站控制。

### Service worker 是另一套发布流程

Service worker 能让网页离线可用，也让网站完全掌控缓存。它同时带来了第二套发布流程。浏览器把新 worker 装在旧 worker 旁边，默认要等所有使用旧版的标签页都关闭，才会换上新版。从不关闭控制台的调度员，可能还在运行上个月的 worker，由它给今天的页面提供上个月的资源。

启动 worker 也要时间。Google 的文档给出的启动时间是[桌面端约 50 ms，移动端约 250 ms](https://web.dev/blog/navigation-preload)，慢设备上更久。`navigationPreload` 功能可以在 worker 启动的同时发出页面请求。从 2024 年的 Chrome 123 开始，网站还可以[声明哪些路径绕过 worker](https://developer.chrome.com/blog/service-worker-static-routing)。上线 service worker 时，要同时备好并测试过移除它的办法。有缺陷的 worker 会在服务器修好之后，继续提供坏掉的页面。

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/cache-and-outbox-zh.svg" title="查看原图"><img src="/images/field-notes/browsers-and-mobile-apps/cache-and-outbox-zh.svg" width="640" height="1000" loading="lazy" decoding="async" alt="读取依次经过内存、service worker 缓存或本地数据库、磁盘上的 HTTP 缓存，最后才到网络。每一级耗时更长，也各有自己的新鲜度规则。写入走另一条路径。一个本地事务同时更新可见记录，并在发件箱里加入一个操作。有连接时，发件箱带着幂等键发送操作。服务器可能接受，可能拒绝并引起回滚，也可能没有答复，这时会用同一个键延迟重试。" /></a>
  <figcaption>图 2. 读取时寻找最近的可用副本。写入先记在设备上，等服务器给出明确答复才离开发件箱。图中的耗时是典型量级。</figcaption>
</figure>

## 换成原生应用之后

原生应用访问同样的服务器，遵守的规则却不同。它可以自己选择网络库，可以把数据存进系统不会悄悄清理的文件，还可以请操作系统以后再运行某段代码。作为交换，它失去了浏览器的更新方式，操作系统也可以随时让它停下。

网络栈是应用设计的一部分。在 iOS 上，`URLSession` 管理连接、缓存和 HTTP 版本，从 iOS 15 起支持 HTTP/3。它默认[每个会话对每个主机最多建立 6 条 HTTP/1.1 连接](https://developer.apple.com/documentation/foundation/urlsessionconfiguration/httpmaximumconnectionsperhost)。在 Android 上，许多应用使用 OkHttp。它的连接池默认保留[最多 5 条空闲连接，时间为 5 分钟](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/ConnectionPool.kt)，它的[协议列表](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/Protocol.kt)注明自身没有实现 HTTP/3。Cronet 是打包成库的 Chromium 网络栈，提供[基于 QUIC 的 HTTP/3](https://developer.android.com/develop/connectivity/cronet)。无论用哪一个，连接池都属于某个客户端对象。如果应用每次请求都新建客户端，每次都要重新付出 DNS、TCP 和 TLS 的代价，还可能留下空闲的套接字。每个进程共用一个客户端，就能同时解决这两个问题。

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="浏览器与移动 App 作为系统客户端的对比">

| 方面 | 浏览器 | 移动 App |
| --- | --- | --- |
| 网络栈 | 由浏览器决定。Chromium 对每个主机开 6 条 HTTP/1.1 连接，服务器支持时使用 HTTP/2 和 HTTP/3。 | 由应用选择。iOS 用 `URLSession`，Android 用 OkHttp 或 Cronet。上限、超时和协议支持都可以配置。 |
| 跨源规则 | 受同源策略约束。向其他源发送 JSON 或带授权的调用，需要预检。 | 没有同源策略，也没有预检。谁能调用，完全由服务器决定。 |
| HTTP 缓存 | 默认开启，按顶层站点分区。 | iOS 有共享的 `URLCache`。OkHttp 要等应用提供缓存，才会缓存响应。 |
| 持久化本地数据 | IndexedDB 和 Cache API，受配额和淘汰约束。Safari 在使用满七天且没有互动时清除。 | 应用沙箱里的 SQLite 和文件，保留到卸载或用户手动清除。 |
| 后台执行 | Chrome 标签页隐藏五分钟后，计时器可能降到每分钟检查一次。页面可能被冻结或丢弃。 | iOS 在应用离开屏幕后很快将其挂起。Android 在 Doze 下推迟工作，也会杀掉缓存进程。 |
| 发布与回滚 | 下次加载页面就得到新代码。打开的标签页和 service worker 可能落后好几天。 | 要经过商店审核、分阶段发布和用户选择。装出去的版本收不回来。 |
| 机密信息 | `HttpOnly` Cookie 让脚本读不到会话。脚本能读到的地方，都不适合存放长期令牌。 | Keychain 或 Android Keystore，许多设备上有硬件保护。 |
| 客户端身份 | 任何程序都能冒充浏览器。 | App Attest 和 Play Integrity 可以提供有关应用和设备的证据。 |
| 现场数据 | 性能 API 和 Core Web Vitals。脚本加载前就失败的页面不会上报。 | 商店指标、崩溃报告和自定义遥测。报告可能晚几个小时才到。 |

</div>

WebView 把浏览器引擎嵌进应用，两列的规则都适用。里面的页面受浏览器规则和淘汰机制约束，外面的壳受商店发布和应用挂起约束。采用它的团队要同时为两套限制做准备。

## 会休眠的无线电与会变化的地址

手机的蜂窝无线电大部分时间处于低功耗状态。要发送数据，它必须先与网络交换控制消息，进入已连接状态。最后一个数据包之后，它还会继续保持几秒连接，以防后面还有流量。这套状态机叫无线资源控制（RRC），这段等待叫尾部时间。

两项研究给出了具体数字。2012 年对美国一个 4G 网络的测量显示，[建立连接需要 260 ms，尾部时间为 11.6 秒](https://www-users.cse.umn.edu/~fengqian/paper/lte_mobisys12.pdf)，尾部期间手机功率约为 1.06 W。2021 年对美国商用 5G 的研究，在所测网络上得到[约 10 秒的尾部时间](https://www-users.cse.umn.edu/~fengqian/paper/5g_sigcomm21.pdf)。其中一家运营商的 5G 独立组网还使用了名为 `RRC_INACTIVE` 的中间状态，既省电，又能更快恢复服务。这些定时器由运营商配置，数值因网络而异。

尾部时间让零碎而频繁的请求变得昂贵。按 2012 年的数字，每个孤立的请求无论携带多少字节，都要付出约 12 J 的尾部能量。应用每分钟轮询一次，一个小时就要付 60 次，约占一块 15 Wh 电池的 1.4%，这块电池的总能量是 54,000 J。

```math
\begin{gathered}
E_{\text{tail}} = 1.06\ \text{W} \times 11.6\ \text{s} \approx 12.3\ \text{J} \\
\frac{60 \times 12.3\ \text{J}}{54{,}000\ \text{J}} \approx 1.4\%
\end{gathered}
```

同样的工作如果每小时合并成四批，尾部能量约为 49 J。绝对数字属于 2012 年的硬件，规律依然成立。[Android 的指南](https://developer.android.com/develop/connectivity/network-ops/network-access-optimization)也出于同样的原因，建议批量处理和预取。无线电已经醒着时，多发一个请求几乎不增加能耗，所以低优先级的遥测数据最好紧跟在用户主动发起的请求之后发送。

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/radio-and-lifecycle-zh.svg" title="查看原图"><img src="/images/field-notes/browsers-and-mobile-apps/radio-and-lifecycle-zh.svg" width="640" height="1010" loading="lazy" decoding="async" alt="上：一段约 16 秒的功率曲线。无线电用约 260 ms 唤醒，短暂传输之后，在 11.6 秒的尾部时间里保持高功率。中：手机从 Wi-Fi 切到蜂窝网络。TCP 连接绑定在旧地址上，因此失效，新连接要重新握手。QUIC 连接验证新路径后，以同一个连接 ID 继续。下：应用从前台进入后台，再被挂起和终止。只存在普通内存里的请求会丢失，后台传输和存进发件箱的条目会保留。" /></a>
  <figcaption>图 3. 一次移动端请求背后有三个时钟：无线电的尾部时间、当前网络路径的存续时间，以及应用离开屏幕后操作系统给的时间。无线电数值来自 2012 年的 LTE 研究。</figcaption>
</figure>

### 请求进行到一半时切换网络

TCP 连接由两端的地址和端口标识。司机离开站点，手机从 Wi-Fi 切到蜂窝网络，地址随之改变，从新地址发出的数据包不属于旧连接。操作系统可能立即报错，应用也可能在一条已经不存在的路径上一直等到超时。不管哪种情况，应用都要新建连接、重新握手，途中的请求结果未知。

QUIC 用数据包里携带的 ID 标识连接。客户端换了地址之后，服务器向新地址发出质询，客户端作答，原来的流就能继续。[RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html#section-9) 规定了条件。握手得到确认之前不能迁移。服务器可以禁用迁移。旧的估计值在新路径上不再适用，拥塞控制要从头开始，所以大文件下载会先变慢再恢复。负载均衡器也要按连接 ID 路由，因为原本用来做哈希的地址已经变了。在 Android 上，连接迁移是[由应用设置的选项](https://developer.android.com/reference/android/net/http/ConnectionMigrationOptions.Builder)，平台另有默认值，依赖它之前要在真机上测试。

多路径 TCP 走的是另一条路，让一条连接同时使用多条网络路径。iOS 通过 `URLSession` 提供这项能力，其中的切换模式用于在 Wi-Fi 和蜂窝网络之间移动，[服务器也必须支持](https://developer.apple.com/documentation/foundation/improving-network-reliability-using-multipath-tcp)。

操作系统给出的在线标志，描述的只是网络接口。酒店里需要登录页面的 Wi-Fi，车库里只剩一格的信号，都可能算作已连接。可以把它当作“可以再试一次”的提示，服务到底能不能访问，要看实际请求的结果。iOS 提供 `waitsForConnectivity`，让新请求等到有可用路径再出发。它[只管连接建立之前的阶段](https://developer.apple.com/documentation/foundation/urlsessionconfiguration/waitsforconnectivity)，连接建立之后再断开，仍然会返回错误。

## 操作系统可以终止你的请求

在服务器上，发起请求的进程通常能活到读完答复。在手机上，这个假设一天会落空好几次。

iOS 应用进入后台时，它的委托方法有[五秒时间收尾并返回](https://developer.apple.com/documentation/uikit/extending-your-app-s-background-execution-time)，之后不久应用就被挂起。挂起的应用保留内存，但不再运行任何代码。它可以申请额外时间来完成关键任务。定期刷新的时机由系统选择，每次[最多 30 秒](https://developer.apple.com/documentation/backgroundtasks/choosing-background-strategies-for-your-app)。大文件传输应该交给后台 `URLSession`，应用挂起期间由[另一个系统进程执行](https://developer.apple.com/documentation/foundation/downloading-files-in-the-background)。2025 年发布的 iOS 26 增加了 [`BGContinuedProcessingTask`](https://developer.apple.com/documentation/backgroundtasks/bgcontinuedprocessingtask)，用于由用户发起、可以查看进度也可以取消的长任务。

Android 按重要性给进程排序，[需要内存时会杀掉缓存进程](https://developer.android.com/guide/components/activities/process-lifecycle)。设备没有充电、静止不动且屏幕关闭时，[Doze](https://developer.android.com/training/monitoring-device-state/doze-standby) 会切断网络访问，把任务推迟到维护窗口，而窗口的间隔会越来越长。`WorkManager` 把任务存下来，进程被杀或设备重启之后任务仍在。它的[最短重复间隔是 15 分钟](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work)，实际时间由系统决定。面向 Android 15 及以上版本的应用，数据同步类前台服务[每 24 小时最多运行 6 小时](https://developer.android.com/about/versions/15/behavior-changes-15)。两个平台多年来的方向一致。后台执行需要说明用途，时间也有限。

浏览器的做法类似。Chrome 每秒检查一次隐藏页面的计时器，满足一定条件时，[页面隐藏五分钟后降为每分钟一次](https://developer.chrome.com/blog/timer-throttling-in-chrome-88)。页面还可能[被冻结或丢弃](https://developer.chrome.com/docs/web-platform/page-lifecycle-api)，事先没有最后一个事件通知。应该在页面变为隐藏时保存状态，因为卸载事件可能永远不会触发。如果请求要比页面活得更久，可以用带 `keepalive` 的 `fetch`，请求体上限为 [64 KiB](https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#keepalive)。

这些规则可以归结为一项实用的检查。对每个操作，想清楚如果进程在下一行代码就消失，还会留下什么。如果只剩内存里的一个回调，这个操作就丢了。

## 经得起坏网络的写入

回到车库里的司机。这次点击要立即得到反馈，要在进程消失后仍然有效，从客户的角度看还必须恰好生效一次。常见的设计结合了三种机制：乐观更新、存在本地的队列（称为发件箱），以及幂等键。

```ts
async function markDelivered(stopId: string) {
  const op = {
    id: crypto.randomUUID(),
    stopId,
    type: "delivered",
    baseVersion: await db.stops.version(stopId),
  };
  await db.transaction(async (tx) => {
    await tx.outbox.put({ ...op, attempts: 0, nextAttemptAt: 0 });
    await tx.stops.setPending(stopId, "delivered");
  });
  scheduler.requestDrain();
}

async function drain() {
  for (const op of await db.outbox.dueInOrder(Date.now())) {
    const result = await send(op, { "Idempotency-Key": op.id });
    if (result.kind === "accepted") {
      await db.settle(op, result.stop);
    } else if (result.kind === "rejected") {
      await db.rollBack(op, result.reason);
    } else {
      const cap = Math.min(300_000, 1_000 * 2 ** op.attempts);
      await db.outbox.defer(op.id, Date.now() + Math.random() * cap);
      return; // later edits stay behind this one
    }
  }
}
```

关键在本地事务。可见的变化和排队的操作一起提交，所以屏幕上不会出现一次应用已经忘记发送的送达。界面从本地数据库读取数据，在服务器答复之前，应该把这一站标为待确认。司机如果看到一个普通的对勾，会以为办公室也看到了。[Android 的离线优先指南](https://developer.android.com/topic/architecture/data-layer/offline-first)采用同样的结构，以本地数据库作为界面的事实来源。

操作的标识在用户点击时就生成，早于第一次发送。每次重试都带着同一个标识，应用重启之后也一样。如果服务器已经提交了送达，只是响应丢了，第二次尝试会找到保存的结果并原样返回。如果标识在 `send` 里面生成，每次重试都会变成一次新的送达。`Idempotency-Key` 这个头在支付 API 中很常见。截至 2026 年 11 月，它在 [IETF 的标准化](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)仍处于草案阶段。服务器保存键的时间，必须长于客户端可能离线的时间。如果只保存 24 小时，一部在抽屉里放了一个周末的手机就会出问题。

同一时间只能有一个发送流程在运行，每个操作有三种结局。如果服务器接受，就用服务端记录替换本地的推测。如果拒绝，就回滚改动并告诉司机原因，因为司机可能已经离开大楼。如果没有答复，就稍后再试。传输库也可能不打招呼就重试。例如 OkHttp [默认会从失效的池化连接中恢复](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/OkHttpClient.kt)。幂等键同样能防住这类重试。

### 冲突怎么处理由产品决定

司机离线期间，调度员可能已经把这一站改派给别人。服务器可以通过 `baseVersion` 字段发现，司机依据的是旧副本。接下来怎么做，取决于数据的含义。送达是现实世界里发生过的事，即使这一站已经移到别的路线，也应该记录下来。两个人同时修改一段备注，可能需要合并，或者请人来选。通知设置之类的数据，保留最后一次写入通常可以接受。最后写入获胜依赖时间比较，而设备时钟可能差上几分钟，所以排序要用版本号或服务端时间戳。

### 几百万个客户端可能同时行动

单部手机上的重试看起来无害，放到整个用户群体里就成了一种负载模式。假设有 200 万个应用与网关保持连接，网关重启了。如果它们都在一秒内重连，接替的网关每秒要面对 200 万次握手。把重连随机分散到五分钟里，平均值就降到每秒约 6,700 次。

```math
\frac{2{,}000{,}000}{300\ \text{s}} \approx 6{,}667\ \text{s}^{-1}
```

让所有人同时打开应用的推送、整点触发的计时器、某个城市恢复的移动网络，都会引发同样的突发流量。每个定时计划都要加入随机量，遵守 `Retry-After`，并限制尝试次数。服务器上的错误重试策略几分钟就能改好。写进应用里的策略，只要还有人在用那个版本就一直存在，所以应该让服务器能够远程调整间隔。[重试机制的生产实践](/zh/field-notes/retries/)讲解了退避和重试预算，[超时机制的生产实践](/zh/field-notes/timeouts/)讲解了怎样为每次尝试设定时限。

## 让本地副本跟上变化

客户端一旦持有数据，就要有办法得知变化。一条路线只有 40 站，重新拉取全部内容是合理的起点。调度员盯着 20,000 个包裹时，这样做就会把带宽浪费在没有变化的行上。

增量同步只请求某个位置之后的变化。服务器返回变更的记录、被删除记录的标识，以及供下次调用使用的不透明游标：

```json
{"changes":[{"stop":"S-204","version":7,"status":"delivered"}],"deleted":["S-198"],"next":"c_90418","more":false}
```

有三个细节决定它能否正常工作。删除必须明确发送，因为“没有返回”和“没有变化”看起来一样。客户端必须在一个事务里同时保存变更和新游标，否则在两者之间崩溃就会丢失更新。服务器不可能永久保存变更历史，所以需要一种响应，表示游标太旧，客户端必须重新下载快照。游标还能让分页保持稳定。如果按页码翻页，顶部插入一行，后面每一页都会错位，造成重复或遗漏。

问题的另一半是时机。通知变化的通道可以和获取变化的调用分开，这样分开之后，系统更容易运维。通知丢了，代价只是晚一点，因为下次同步总会发现变化。

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="向客户端传递更新的通道对比">

| 通道 | 客户端付出的代价 | 适用场景 |
| --- | --- | --- |
| 每隔 N 秒轮询 | 每个间隔一次请求，在蜂窝网络上每次还有一段无线电尾部时间。平均延迟是间隔的一半。 | 数据晚一分钟也可以，或界面只打开很短时间。 |
| 长轮询 | 同一时间挂着一个请求，每次答复后重新发起。 | 只能使用普通 HTTP 的环境。 |
| 服务器发送事件（SSE） | 一个保持打开的响应，浏览器会自动重连。数据从服务器流向客户端。 | 实时看板、信息流和逐步生成的文本。 |
| WebSocket | 一条带心跳的长连接，可能让无线电一直醒着。应用要自己处理重连和漏掉的消息。 | 应用可见时，双向频繁通信。 |
| APNs 或 FCM 推送 | 整台设备共用一条连接，由操作系统管理。投递是尽力而为的。 | 给应用已被挂起的手机发送提醒和提示。 |

</div>

挂起的应用无法让自己的套接字继续工作，所以移动平台为所有应用维护一条共享的推送连接。Apple 说明 Apple 推送通知服务（APNs）是[尽力而为的](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns)，并建议静默后台通知每小时[不要超过两三条](https://developer.apple.com/documentation/usernotifications/pushing-background-updates-to-your-app)。Firebase 云消息传递（FCM）可能[在设备处于 Doze 时推迟普通优先级的消息](https://firebase.google.com/docs/cloud-messaging/android-message-priority)。应该把推送当作“该同步了”的信号，数据本身仍放在需要认证的 API 后面。典型的应用在可见时使用 WebSocket 或 SSE，挂起时依靠推送，每次回到前台都做一次增量同步。[Long Polling](/zh/field-notes/long-polling/)、[Server-Sent Events](/zh/field-notes/server-sent-events/)和 [WebSocket](/zh/field-notes/websocket/) 各有专文。

## 与后端的边界画在哪里

后端服务通常按业务领域划分，界面则按一个人在某一刻需要什么来划分。司机的单站界面要显示包裹、客户、投递说明、照片和消息，它们可能各来自不同的服务。

如果应用要分三个前后依赖的阶段调用七个服务，RTT 是 80 ms，光网络就要 240 ms。如果每次调用独立地有 99% 的概率成功，而且七个缺一不可，界面完整显示的概率只有约 93%。聚合接口只跨公网走一趟，用时 80 ms，三个阶段都在数据中心内部完成，每段可能只要 2 ms。它还可以返回部分结果，并注明缺了哪一块。消息服务宕机时，界面仍然能显示地址。

载荷大小也有类似的规律。一个 50 站的列表，每条完整记录 12 KB，合计 600 KB，在 2 Mbit/s 的链路上要传 2.4 秒。如果列表界面每站只需要 400 字节，响应就是 20 KB，只要 0.08 秒。取得太多浪费传输时间，取得太少增加往返次数。

面向前端的后端（BFF）模式为每类客户端配一个专属的服务端组件，由开发该客户端的团队负责。SoundCloud 的工程师[在 2015 年介绍了它](https://philcalcado.com/2015/09/18/the_back_end_for_front_end_pattern_bff.html)，[Sam Newman 的文章](https://samnewman.io/patterns/architectural/bff/)讨论了它的主要代价，也就是各个 BFF 之间的重复逻辑。BFF 应该只做展示和聚合。业务规则一旦搬进去，两个客户端就可能执行不同的规则。

GraphQL 让客户端点名要哪些字段，由服务器负责解析。Facebook 在 2012 年为原生应用开发了它，并[在 2015 年报告](https://engineering.fb.com/2015/09/14/core-infra/graphql-a-data-query-language/)，它每秒处理数百万个请求，来自将近 1,000 个已发布的应用版本。它适合在一个相互关联的数据模型上构建许多界面。相应地，服务器要限制查询成本，把查找合并成批，而且除非使用预存查询，否则用不上 `GET` 基于 URL 的缓存。如果公司只有一个应用、四个界面，几个聚合接口就能完成同样的工作，机制也更少。

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/client-boundary-zh.svg" title="查看原图"><img src="/images/field-notes/browsers-and-mobile-apps/client-boundary-zh.svg" width="640" height="1020" loading="lazy" decoding="async" alt="上：应用跨公网分三个前后依赖的阶段直接调用七个服务。网络耗时 240 ms，七次全部成功的概率是 93.2%。中：网页、应用 2.0、应用 1.5 和应用 1.2 调用两个 BFF，由它们在数据中心内部分头调用服务，客户端只付出一次 80 ms 的往返。下：这条边界用只增不改的字段、幂等键、由服务器设定的重试延迟和最低支持版本来处理版本差异。" /></a>
  <figcaption>图 4. 聚合后端把前后依赖的调用移到快速网络上，也给旧版应用一份稳定的契约。代价是多出一个需要有人运维的服务。</figcaption>
</figure>

### 发布过的每个版本都还是客户端

网站在下次加载页面时就能换上新代码。移动端的版本要先通过商店审核，再等每台设备安装。Apple 的分阶段发布在七天里依次覆盖[开启自动更新的用户中的 1%、2%、5%、10%、20%、50% 和 100%](https://developer.apple.com/help/app-store-connect/update-your-app/release-a-version-update-in-phases/)。发布可以暂停，已经装到手机上的版本则留在那里。Google Play 支持[按百分比分阶段发布，也支持中止](https://support.google.com/googleplay/android-developer/answer/6346149)。两家商店都不能把设备退回到上一个构建，所以修复一次糟糕发布的办法是再发布一次。

旧版本会长期存在。如果应用有 1,000 万次安装，其中 3% 的版本已经超过一年，一次破坏性的 API 改动就会影响 30 万人。因此服务端契约只能靠增加来演进。可以添加可选字段，保持已有字段的含义，不再启用已经退役的名字。客户端必须忽略不认识的字段，遇到未知的枚举值也要有明确的处理方式。如果应用一见到新的配送状态就崩溃，一次例行的服务端部署就会变成事故。

功能开关和远程配置可以拿回一部分控制权。新代码先以关闭状态发布，对一小部分用户打开，错误增多时由服务器关掉。开关服务不能成为启动的前提，所以要缓存最近一次的值，并在安装包里带上安全的默认值。还要预留一种机制。启动时检查最低支持版本，服务器就能要求非常旧的应用升级。Android 为此提供了[立即更新流程](https://developer.android.com/guide/playcore/in-app-updates)。第一个版本就要做进去，因为已经装出去的版本没办法再加。

网页也有同样的问题，只是程度较轻。周一打开的标签页，到周五运行的还是周一的代码。部署之后，它可能去请求一个已经不存在的脚本分块。旧资源的保留时间，至少要和标签页保持打开的时间一样长。每次 API 调用都带上构建版本，服务器就能通知客户端刷新。

## 信任止于服务器

发到设备上的一切，设备的主人都可以读取和修改。他们可以反编译应用，在控制台里改 JavaScript，也可以换个账号重放请求。客户端校验改善的是体验。凡是保护数据或资金的检查，服务器都必须重做一遍，嵌在应用里的机密也应该视为公开。

对网页来说，核心问题是一段恶意脚本在页面上运行时，攻击者能拿走什么。`localStorage` 里的令牌可以被复制走，在任何地方使用。标记为 `HttpOnly` 的会话 Cookie 读不到，不过页面打开期间，脚本仍然可以发送请求。浏览器会自动附带 Cookie，所以基于 Cookie 的会话要用 `SameSite` 防范跨站请求伪造，敏感操作还要再校验令牌。2026 年 8 月，IETF 发布了 [RFC 10017](https://www.rfc-editor.org/rfc/rfc10017.html)，这是浏览器应用使用 OAuth 的最佳当前实践。对于商业应用和敏感应用，它强烈推荐由后端持有 OAuth 令牌、浏览器只持有 Cookie 的架构。这个后端也叫 BFF，同一个服务可以同时承担两种角色。

原生应用有更好的存储。Keychain 和 Android Keystore 让其他应用接触不到凭证，[Android Keystore 还可以把密钥保存在从不向外释放密钥的硬件里](https://developer.android.com/privacy-and-security/keystore)。应用自身进程里的恶意代码仍然可以请求签名。[App Attest](https://developer.apple.com/documentation/devicecheck/establishing-your-app-s-integrity) 和 [Play Integrity](https://developer.android.com/google/play/integrity/overview) 可以向服务器提供证据，说明请求来自正版应用。结果应该作为风险判断的一项输入，因为有些正常设备也给不出这种证据。

证书固定存在争议。它让应用只接受指定的密钥，即使设备信任某张证书，也无法用它拦截流量。但证书一变，所有已安装的应用也可能同时断开。Android 的文档[不推荐使用](https://developer.android.com/privacy-and-security/security-ssl)，Apple 也表示[多数情况下没有必要](https://developer.apple.com/news/?id=g9ejcf8y)。如果出于监管要求必须固定，应该固定证书颁发机构的密钥，加入备用密钥，并设置失效日期。

## 会出什么问题

客户端故障很难从服务器一侧看到，因为许多故障在请求到达之前就已经结束。下表列出发布之前值得专门测试的情形。

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="客户端故障场景">

| 故障 | 表现 | 怎样控制影响 |
| --- | --- | --- |
| 提交之后响应丢失 | 应用显示错误，服务器却已写入。再点一次就产生重复。 | 点击时生成操作 ID，存在设备上，由服务器识别。 |
| 请求途中进程被杀 | 用户的操作凭空消失，哪里都没有报错。 | 发送之前先写入发件箱。在每一步杀掉应用来测试。 |
| 网络已连接但不可用 | 请求一直挂着，加载动画停不下来。 | 给每个请求设截止时间，显示缓存内容和明确的离线状态。 |
| 大批客户端同时醒来 | 故障恢复、推送或整点之后出现流量尖峰。 | 所有计时器加抖动，遵守 `Retry-After`，在边缘丢弃过量负载。 |
| 缓存比部署活得更久 | 旧 HTML 请求已删除的脚本，或旧 service worker 提供旧页面。 | 文件名带哈希，HTML 用 `no-cache`，保留旧资源，备好移除 worker 的办法。 |
| 多个调用同时遇到会话过期 | 十个并行请求都收到 `401`，发起十次令牌刷新。令牌会轮换时，大多数会失败。 | 共用一次刷新，其他请求等待结果。 |
| 发件箱里有坏条目 | 一个无效操作挡住后面所有操作。 | 识别永久性拒绝，把它移到一边，并展示给用户。 |
| 设备时钟错误 | 有效的证书和令牌看起来已过期，编辑顺序出错。 | 排序和过期判断使用服务端时间，客户端估算偏差。 |
| 升级时改动表结构 | 应用启动时迁移本地数据库，随即崩溃。 | 从每个受支持的版本测试迁移，并能从服务器重建数据。 |
| 存储被淘汰 | 再次访问的用户面对空数据库，队列也不见了。 | 把浏览器数据当作可以重建的，排队的写入尽早发送。 |

</div>

启动时崩溃是其中最严重的一项。应用还没读到远程配置就出错，开关也救不了，用户只看到一个打不开的图标。启动代码要尽量少，配置要尽早获取，还可以考虑安全模式，在连续两次启动失败后跳过可选功能。

## 设计怎样随规模变化

小产品可以用服务端渲染的网站或简单的应用，加上一个 API、正确的 HTTP 缓存头和一个共用的网络客户端。读取都走服务器，写入失败就显示重试按钮。这个阶段最值得投入的，是以后很难补上的东西：操作的稳定标识、宽容的解析、每个请求都带的版本头，以及最低版本检查。

成长中的产品要应对多样性。界面更多，服务更多，旧版本也更多。到了这个阶段，聚合接口或 BFF 开始物有所值，功能开关、分阶段发布和现场测量也一样。如果用户反复查看同样的数据，或者在信号差的地方工作，本地存储就有帮助。一年只打开两次的应用，从离线同步里得不到多少好处。

大型产品的两侧都是集群。客户端行为本身就是负载来源，所以轮询间隔、重试上限和预取规则都成了由服务器控制、有人负责的设置。把刷新间隔缩短一秒，可能需要做一次容量评审。改动 API 之前，要有数据说明哪些版本还在调用每个字段。移动团队把应用拆成模块，并守住共同的启动预算，因为每个团队都想先初始化自己的库。

到了全球规模，中位用户的网络和工程团队的网络不一样。在 RTT 为 300 ms 的地区使用低价手机，可能才是常态。团队的应对办法是在靠近用户的地方终结连接，提供更小的图片和代码包，并在慢设备上测试。区域故障也会波及客户端。如果应用缓存了解析出的地址或某个区域的主机名，DNS 切走很久之后，它可能还在呼叫已经故障的区域。[生产环境中的 DNS 解析、缓存与故障](/zh/field-notes/dns-resolution-caching-and-failure/)解释了这些延迟。

## 运维别人设备上的代码

服务器看板显示 99.99% 的成功率时，用户可能正盯着空白页面。从未到达的请求不会出现在服务器日志里。测量必须从设备上开始，这种做法叫真实用户监控（RUM）。

网页的常用基线是 Core Web Vitals。最大内容绘制（LCP）衡量主要内容何时出现，应该不超过 2.5 秒。交互到下一次绘制（INP）衡量从交互到下一帧的延迟，应该不超过 200 ms。累积布局偏移（CLS）衡量意外的移动，应该不超过 0.1。每项都按[页面访问的第 75 百分位评估，移动端和桌面端分开](https://web.dev/articles/vitals)。INP [在 2024 年 3 月取代了首次输入延迟（FID）](https://web.dev/blog/inp-cwv-launch)，因为旧指标只看第一次交互，也不计算处理交互所花的时间。2025 年 12 月发布的 Safari 26.2 [加入了对 LCP 和 INP 测量的支持](https://web.dev/blog/lcp-and-inp-are-now-baseline-newly-available)。在那之前，网站拿不到来自 iPhone 的这类数据。因此开始纳入这些数据之后，即使网站没有任何改动，趋势线也可能移动。

Google Play 根据[用户感知的崩溃率和无响应率](https://developer.android.com/topic/performance/vitals)评判应用。如果每天有超过 1.09% 的用户遇到崩溃，或超过 0.47% 的用户遇到无响应，应用在商店里的曝光可能会下降。除此之外，还要记录冷启动时间、由缓存提供内容的界面占比、发件箱长度和最旧条目的年龄、同步游标的年龄，以及活跃版本的数量。

归因需要客户端的分段数据。对每个请求，记录排队、DNS、建连、首字节、下载和解析各花了多久，再加上协议、网络类型、是否复用连接和应用版本。在设备上生成的跟踪 ID 可以把这条记录与服务端的 span 关联起来。如果一次 900 ms 的请求里服务器只占 40 ms，继续优化数据库对用户没有帮助。OpenTelemetry 可以端到端传递这份上下文。它的浏览器 SDK [在 2026 年 5 月首次发布](https://opensource.datadoghq.com/otel-news/2026/05/)，项目文档仍把[浏览器埋点标为实验性](https://opentelemetry.io/docs/languages/js/getting-started/browser/)。要为数据格式的变化留出余地。

客户端遥测存在幸存者偏差。如果 2% 的页面在监控脚本启动之前就加载失败，这些用户不会贡献任何数据，最糟的日子里平均值反而更好看。网站变快之后，数据甚至可能显得更慢，因为网络差的用户开始留得足够久，进入了统计。应该比较边缘节点的页面请求数和收到的上报数，并盯住两者的差距。移动端的上报还有延迟。崩溃往往要到下次启动才上传，所以新版本在最初几个小时里可能看起来很健康。

抽样和隐私限制了能收集的内容。上传之前去掉 URL 里的查询参数和标识符，对高频事件抽样，并让上报搭上其他流量的便车，避免监控本身让无线电一直醒着。

## 大规模部署给出的证据

Uber 在 2019 年介绍了怎样在乘客端和司机端应用里用早期版本的 QUIC 取代 TCP。它在移动网络上的测量发现，最慢的重传要花将近 30 秒。公司把 Cronet 放在现有的 OkHttp 接口之下，应用代码不用改，Cronet 加载失败时仍使用 OkHttp。它报告 [HTTPS 流量的尾部延迟降低了 10% 到 30%](https://www.uber.com/us/en/blog/employing-quic-protocol/)。值得借鉴的是那道接缝。网络栈外面有一层稳定的接口，公司才能在生产环境里比较两种传输协议，并随时退回。

Facebook 在 2020 年报告，QUIC 承载了它超过 75% 的互联网流量，与 HTTP/2 相比，应用用户的[请求错误减少 6%，尾部延迟降低 20%](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/)。这两份报告的公司都有大量经过恶劣网络的移动流量，也有人手来调优传输层。

Delivery Hero [在 2026 年 10 月分享的经验](https://www.devclass.com/devops/2026/10/31/http/3-is-faster-with-some-work-and-help-from-cloudflare/5306786)展示了另一面。HTTP/3 让握手延迟降低 51%，首页响应时间降低 17%。但 Cronet 的初始化在第 90 百分位上大约要 800 ms，抵消了启动阶段的大部分收益，直到团队把这项工作与其他任务并行。部分丢包严重的地区反而变慢，团队认为原因在服务端的拥塞控制算法。协议升级还包括它的库的启动开销、服务端的拥塞控制，以及在屏蔽 UDP 的网络上退回的办法。全面启用之前，先按地区测量。

Slack 发现桌面客户端启动时会为每个频道请求一次历史消息。团队增加了一个接口，一次返回所有频道的未读数，消息历史则等到需要时再加载。加载时间[整体降低 10%，最大的测试团队降低 65%](https://slack.engineering/making-slack-faster-by-being-lazy/)。改善来自改变客户端索取的内容。

## 近期进展

过去几年出现了一些掩盖延迟的新工具，平台对客户端行为的限制也更严格。它们的成熟程度各不相同。

**成熟的做法。** 用户离开页面时，浏览器可以把整个页面留在内存里，返回时立即恢复。这叫往返缓存，简称 bfcache。Chrome 的数据显示，[移动端每五次页面访问、桌面端每十次，就有一次](https://web.dev/articles/bfcache)是后退或前进。带有 `Cache-Control: no-store` 的页面过去被排除在外，单是这条规则就让移动端约 17% 的这类访问用不上缓存。Chrome [在 2025 年 3 月到 4 月放宽了规则](https://developer.chrome.com/docs/web-platform/bfcache-ccns)，适用于它判断为安全的页面。页面隐藏时关闭连接，并避免使用 `unload` 处理函数，页面就能保持资格。

**正在兴起的做法。** Speculation Rules API 让页面告诉浏览器，在用户点开之前先获取或完整渲染哪些链接。Shopify 在 2025 年 6 月为其店铺启用了保守的形式，用户按下链接时就开始获取。它测得[桌面端平均快 130 ms，移动端平均快 180 ms](https://performance.shopify.com/blogs/blog/speculation-rules-at-shopify)。Cloudflare 报告[预取成功时 LCP 降低 45%](https://blog.cloudflare.com/introducing-speed-brain/)，这个数字只统计猜对的访问。猜错会耗费带宽和服务端资源，提前渲染页面还可能为一次从未发生的访问运行统计代码。浏览器支持[仍然有限](https://developer.mozilla.org/en-US/docs/Web/API/Speculation_Rules_API)，主要是基于 Chromium 的浏览器，所以只宜作为增强手段。

**结果不一的做法。** Early Hints 是 HTTP 状态码 103，服务器还在准备页面时，就可以先告诉浏览器哪些资源最关键。在 Cloudflare 2022 年的实验室测试里，桌面端 LCP [在中位数上改善约 6%，在第 75 百分位上改善约 16%](https://blog.cloudflare.com/early-hints-performance/)。Shopify 2025 年的现场数据显示，桌面端略有改善，[移动端反而变差](https://performance.shopify.com/blogs/blog/early-hints-at-shopify)，预加载四个或更多资源时最明显。两项研究的页面、设备和方法都不同，结论可以同时成立。预加载是把稀缺的带宽押在一次猜测上。应该自己做实验，从一两个资源开始。

**新的安全默认值。** 设备绑定会话凭证（DBSC）把登录与设备硬件里的密钥绑定，被盗的 Cookie 在别处很快就会失效。Google 宣布[在 2026 年 4 月随 Windows 版 Chrome 146 公开提供](https://blog.google/security/protecting-cookies-with-device-bound-session-credentials/)。服务器要增加注册和刷新接口，其他客户端继续使用普通 Cookie。

**仍有争论的做法。** 本地优先软件以设备上的副本为主，在后台同步。这个想法由 [Ink & Switch 在 2019 年系统提出](https://www.inkandswitch.com/essay/local-first/)，严格的形式要求数据能比开发应用的公司活得更久。最常被引用的生产系统要更集中。一篇[对 Linear、Figma 和 Asana 同步引擎的分析](https://stack.convex.dev/object-sync-engine)发现，三者都把权威副本放在服务器上。同步引擎能让日常交互立即响应，也把授权、表结构迁移和部分复制搬进了一个很少有团队运维过的层。它适合那些用户会在有限的一组数据上工作几个小时的应用。

在设备上运行语言模型也有类似的规律。它省掉一次往返，也让输入留在本地。目前的硬件门槛很高。Chrome 内置的基础模型[需要桌面电脑、22 GB 可用存储，以及 4 GB 以上显存或 16 GB 内存](https://developer.chrome.com/docs/ai/get-started)。使用它的应用要准备服务端的后备方案，也就意味着两条路径都要运维。

这些进展改变的是实现上的选择，底层约束依然存在。光穿过海洋仍然需要时间，后台执行仍然要由别人批准，客户端的说法仍然要由服务器核实。

## 取舍

如果覆盖面、即时更新和链接比深入使用设备能力更重要，网页应用更合适。如果用户每天都用、需要离线工作，或需要可靠的后台传输和通知，原生应用额外的发布成本就值得付出。许多产品两者都要，值得共享的是 API 契约和服务器上的规则。界面代码要不要共享是另一个决定，有它自己的代价。

服务端渲染把内容放进第一个响应，适合读一次就走的页面。客户端渲染适合长时间使用的场景，应用外壳只加载一次，之后只有数据变化。两者并用会多出水合这一步，也就是让 JavaScript 接管已经可见的 HTML。水合期间，页面看起来已经就绪，却可能不理会点击，INP 会把这一点记录下来。

乐观更新用确定性换速度。它适合几乎总能成功、又容易撤销的操作，例如把消息标为已读。对于付款或航班的最后一个座位，应该如实显示等待状态，等服务器答复。

客户端每变厚一步，都是用一致性和运维工作换取延迟和可用性。缓存的读取可能过期。离线的写入可能冲突。本地数据库需要迁移。预取换来的速度，花的是别人的流量。每一步都应该在测出的问题足以支持它时再迈出。

## 常见误解

**“API 很快，所以应用很快。”** 服务器的 40 ms 可能只是一次 900 ms 交互里的一小段，其余是无线电唤醒、握手、请求排队、解析和渲染。

**“用了 HTTPS，接口又没公开，API 就是私密的。”** 任何人都能查看自己设备上的流量。TLS 防的是客户端和服务器之间的人，而用户就在其中一端。

**“`no-cache` 的响应不会被存储。”** 它可以被存储，只是每次复用前必须验证。禁止存储的指令是 `no-store`。

**“HTTP/3 会让所有应用变快。”** 它在握手、丢包和网络切换时帮助最大。在稳定的热连接上差别可能很小，配置不当还可能更慢。

**“请求超时了，就等于没有发生。”** 超时描述的是客户端的等待。服务器可能已经提交了写入。

**“下个版本再修就行。”** 有些用户永远不会安装下个版本。要按当前版本会运行好几年来做准备。

## 经验法则及其局限

每次点击都要在 100 ms 内依据本地状态给出反应。这条说的是反馈，文字仍然要如实说明服务器确认了什么。

每个进程共用一个网络客户端，尽可能只用一个源。如果大文件下载会挤占交互请求，分开使用客户端就有道理。

争取每个界面只用一次往返。如果界面把较慢的部分单独流式传来，可以打破这条规则，而且感觉更快。

写入离开设备之前，先给它一个标识。读取和天然幂等的更新可以不用。

移动应用里的每个计时器、重试和预取，都要有服务器可控的开关或参数。数量要少到能够测试。

批量处理优先于轮询，应用挂起时改用推送。正在看实时地图的人仍然需要一条数据流。

在慢手机和真实蜂窝网络上测试，并在中途杀掉应用。模拟限速测不出无线电唤醒、网络切换和发热降频。

## 有经验的工程师怎样看待它

刚接触这个领域的工程师通常从请求入手，考虑怎样让它成功。资深工程师会看请求周围的各种状态，包括待确认、未知、过期和被拒绝，确保每种状态都有可见的形式和出口。Staff 工程师看的是整个用户群体和时间。需要弄清的事实是有多少版本在运行，服务宕机时它们会做什么，一个错误会在外面留多久。

设计评审可以沿着一份简短的清单进行。找出每份状态存在哪里，以哪个副本为准。确认设备离线时用户看到什么，进程被杀之后留下什么。说明能够回滚的最小单位，以及无法回滚时会影响哪些人。估算所有客户端同时重连的流量。弄清哪些行为不用发版就能改变。最后说明，如果一种故障不产生任何请求，团队要怎样得知。

他们也会考虑这些机制到底需不需要。同步引擎、每个平台一个 BFF、service worker，都意味着要多运维一些软件。如果用户的网络可靠，数据也不多，正确的缓存头加上良好的加载状态可能就够了。优先选择团队能够解释、也能够测试其故障方式的设计。

## 运行环境是借来的副本

可以把浏览器标签页或移动应用想象成一个副本，它的运行环境是借来的。称它为副本，是因为它保存的数据可能过期，接受的写入可能冲突，还要通过不可靠的链路追赶进度。说运行环境是借来的，是因为它什么时候运行、能用多久网络、存储什么时候消失，都由操作系统或浏览器决定。写出它的团队不能重启它，不能登录进去，也不能命令它升级。

由此可以得出四项检查。清楚哪一份数据是权威副本。使用网络之前，先在设备上记下用户的意图。假设进程可能在任何一行代码之后停止。假设发布过的每个版本明天都会来调用服务器。

车库里的司机现在有了更好的系统。点击在下一帧更新屏幕，送达记录带着自己的标识存进本地数据库。信号恢复后，手机会把它发出去，中途关闭过应用也没有关系。调度员的控制台收到提示，取回变化，把这一站显示为已送达。服务器只记录了一次。

## 延伸阅读

- [Inside look at modern web browser](https://developer.chrome.com/blog/inside-browser-part1) 用四篇图文介绍 Chrome 的进程、页面加载、渲染和输入处理。
- [Chromium process model and site isolation](https://chromium.googlesource.com/chromium/src/+/main/docs/process_model_and_site_isolation.md) 说明每个平台适用哪些保护，包括手机上较弱的那些。
- [HTTP Caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) 是新鲜度、验证和各项 `Cache-Control` 指令含义的权威依据。
- [QUIC, RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html) 定义连接 ID、路径验证，以及连接迁移的确切条件。
- [A Close Examination of Performance and Power Characteristics of 4G LTE Networks](https://www-users.cse.umn.edu/~fengqian/paper/lte_mobisys12.pdf) 测量了无线电状态和尾部能耗，它的方法解释了批量处理为什么有效。
- [A Variegated Look at 5G in the Wild](https://www-users.cse.umn.edu/~fengqian/paper/5g_sigcomm21.pdf) 在商用 5G 网络上做了同类测量。
- [Choosing background strategies for your app](https://developer.apple.com/documentation/backgroundtasks/choosing-background-strategies-for-your-app) 概括了应用离开屏幕后 iOS 允许做什么。
- [Build an offline first app](https://developer.android.com/topic/architecture/data-layer/offline-first) 讲解 Android 上的本地事实来源、排队写入和冲突处理。
- [OAuth 2.0 for Browser-Based Applications, RFC 10017](https://www.rfc-editor.org/rfc/rfc10017.html) 针对具体攻击比较了几种浏览器令牌架构。
- [Pattern: Backends For Frontends](https://samnewman.io/patterns/architectural/bff/) 讨论归属、重复，以及通用 API 在什么时候就够用。
- [Web Vitals](https://web.dev/articles/vitals) 定义了评判页面体验的现场指标和阈值。
- [Local-first software](https://www.inkandswitch.com/essay/local-first/) 给出最初的论证，也坦率说明了尚未解决的问题。

<style>
  .prose .client-table > table { min-width: 0; }
  .prose .client-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  @media (max-width: 600px) {
    .prose .client-table > table { table-layout: fixed; }
    .prose .client-table :is(th, td) { padding: 8px 6px; }
    .prose .client-table th:first-child { width: 24%; }
  }
</style>
