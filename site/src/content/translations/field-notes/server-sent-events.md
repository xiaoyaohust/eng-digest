---
title: "Server-Sent Events 的生产实践"
description: "从服务端的一次写入追踪到浏览器的解析器，看一条 text/event-stream 响应如何送达，再为代理缓冲、重连风暴、重放窗口和逐 token 输出做好规划。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/server-sent-events.zh-CN.png"
  alt: "一条 Server-Sent Events 流从源站经代理到达浏览器，事件 ID 用于断点续传"
  width: 1200
  height: 630
---

一位工程师启动构建后，把构建页面一直开着。构建机每打印一行日志，页面就该显示一行；构建结束时，页面要变成绿色或红色。构建运行期间，页面不需要向服务端回传任何东西。Server-Sent Events（SSE，服务端发送事件）正好对应这种形态：浏览器发出一次 HTTP 请求，服务端让响应保持打开，有事发生就往里写一小段文本记录。在笔记本上让响应一直开着很容易。到了生产环境，这条响应要穿过会缓冲的代理、会掐断空闲连接的负载均衡器、会限制每个站点连接数的浏览器，以及一次断开所有流的发布过程。本文沿着这条流逐层走一遍，说明依赖它之前要做哪些预算和决定。

## 一遍又一遍地问

HTTP 的模型是客户端提问、服务端回答。构建页面想要新的日志行，就得去问。最简单的做法是轮询：页面每两秒请求一次自己已有的最后一行之后的内容。

假设工作日里全公司同时开着 50,000 个构建页面。每两秒轮询一次，就是每秒 25,000 次请求，不管构建是在输出还是闲着。某一行在随机时刻打印出来，平均要等一秒才会被下一次轮询发现。如果每次轮询带着约 1 KB 的请求头和 Cookie，光请求头服务端每秒就要接收约 25 MB。间隔减半，平均等待减半，请求量翻倍。这些数字都是规划用的示例，假设随计算给出，下文所有估算都遵循这个约定。

小规模时轮询有实实在在的优点。每次请求都很短，任何一台服务器都能应答，缓存和日志都认识它，一次请求失败了，下一次轮询自然会补上。当新鲜度要求越来越严、观看者越来越多时，轮询就撑不住了，因为它的成本按“每个观看者每个间隔”支付，而不是按事件支付。

长轮询减少了空响应。服务端把每个请求挂住，直到有新的日志行或者等满一个超时（比如 30 秒）才回答，客户端随即再发下一个请求。安静的构建每 30 秒只花一次请求。每秒输出 20 行的繁忙构建会变成一连串完整的 HTTP 响应，每个响应之后跟一个新请求，客户端还必须带上游标，免得两次请求之间打印的行丢失。长轮询仍是请求响应协议，它把等待挪到了服务端，每条消息的开销依旧存在。

## 一个不会结束的响应

SSE 保留了请求响应模型，只是去掉了响应的结尾。浏览器发出一个普通的 GET，带上 `Accept: text/event-stream`。服务端返回 `200 OK` 和 `Content-Type: text/event-stream`，发完响应头后，想写多久就往响应体里写多久的事件。[WHATWG HTML 规范：Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

```http
GET /builds/8812/events HTTP/1.1
Host: ci.example
Accept: text/event-stream
Last-Event-ID: 8812:1041
```

```http
HTTP/1.1 200 OK
Content-Type: text/event-stream
Cache-Control: no-cache, no-transform
X-Accel-Buffering: no
```

响应体是按行组织的 UTF-8 文本。一行可以以回车加换行结尾，也可以只用换行或只用回车。每行由字段名、冒号、可选的空格和值组成。一个空行表示事件结束，浏览器随即分发它。格式一共定义了四个字段：

```text
retry: 5000
: heartbeat

id: 8812:1042
event: log
data: Compiling module storage (14 of 40)

id: 8812:1043
event: status
data: {"state":"failed",
data:  "step":"integration tests"}

```

`data` 把自己的值和一个换行符追加到缓冲区。空行到达时，浏览器去掉末尾那个换行符，交出缓冲区内容，所以最后一个事件里的两行 `data` 会合成一个中间带换行的字符串。缓冲区为空时什么也不分发。`event` 设置事件类型，监听器按这个名字订阅；没有它时类型是 `message`。`id` 设置最后事件 ID，浏览器会跨事件、跨连接保留这个值，直到服务端发来新的 ID。含有 NULL 字符的 ID 会被忽略。`retry` 以毫秒为单位设置重连等待时间，值不全是 ASCII 数字时被忽略。以冒号开头的行是注释，浏览器直接丢弃。字段名区分大小写，未知字段被忽略。

有两条解析规则在生产中很要紧。流若在某个事件中途、空行之前结束，这个不完整的事件会被丢弃。因此服务端在写入途中崩溃，也不会送出半个事件，空行就是交付的最小单位。第二条是这个格式只承载文本。二进制数据必须先编码，Base64 会让体积增加三分之一。

成帧开销很小。上面那个日志事件围绕一行 35 字节的文本，在字段名、ID 和换行上花了 33 字节。换成轮询响应，则要带上状态行、几百字节的响应头，再加同样的 35 字节。

<figure>
  <a href="/images/field-notes/server-sent-events/stream-format-zh.svg" title="查看原图"><img src="/images/field-notes/server-sent-events/stream-format-zh.svg" width="640" height="950" loading="lazy" decoding="async" alt="上半部分是三条时间线。短轮询每两秒发一次请求，多数响应为空。长轮询把每个请求挂到有事件或超时为止，客户端随后再次请求。SSE 只发一次 GET，服务端把事件写进同一个打开的响应。下半部分是一条事件流的字节：一行 retry、一行注释心跳，以及两个分别由 id、event、data 行组成的事件，各以空行结束，浏览器在空行处分发事件。" /></a>
  <figcaption>图 1　轮询每检查一次就付出一次请求。SSE 只付出一次请求，之后每个事件只多几字节的成帧开销。空行就是浏览器分发事件的时刻。</figcaption>
</figure>

## 浏览器如何连接与重连

浏览器端的 API 是 `EventSource`。它接收一个 URL 和唯一的选项 `withCredentials`，后者决定跨源请求是否携带 Cookie。

```js
const source = new EventSource("/builds/8812/events");
source.addEventListener("log", (event) => appendLine(event.data, event.lastEventId));
source.addEventListener("status", (event) => showStatus(JSON.parse(event.data)));
source.onerror = () => markReconnecting(source.readyState);
```

这个对象在三种状态之间切换：`CONNECTING`、`OPEN` 和 `CLOSED`。规范区分了两类失败。网络错误，包括服务端关闭响应，会让对象回到 `CONNECTING`。浏览器等待重连时间后重新发出请求，并在 `Last-Event-ID` 请求头里带上它见过的最后一个 ID。初始重连时间由浏览器决定，规范的描述是“大概几秒”。浏览器可以加入指数退避，但规范把这一点列为可选。状态码不是 `200`，或者类型不是 `text/event-stream` 的响应，会让连接失败，浏览器不再重试。规范点名用 `204 No Content` 告诉客户端停止重连。[WHATWG 处理模型](https://html.spec.whatwg.org/multipage/server-sent-events.html#sse-processing-model)

这些规则给了服务端三个控制点。它通过解读 `Last-Event-ID` 决定重连的客户端从哪里续传。它通过发送 `retry` 决定客户端等多久。它用 204 或任何非 200 状态码彻底结束重试。一个常见错误是在过载时返回 `503`，指望客户端退避。对 `EventSource` 来说，503 意味着放弃，页面会一直沉默，直到用户手动刷新。

这个 API 有硬性限制。它只能发 GET，不能带请求体。页面代码无法添加 `Authorization` 之类的请求头。它忽略注释，所以页面代码看不到心跳。这些限制决定了认证方式，也催生了近年的许多工具，后文会讲到。

服务端需要框架提供四件事：立刻发出响应头，把每个事件作为一个整体写出并刷新，察觉客户端已经离开，然后不再为这个客户端占用资源。下面是一个 Node.js 示意：

```js
app.get("/builds/:id/events", async (req, res) => {
  res.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
  });
  res.write(`retry: ${3000 + Math.floor(Math.random() * 27000)}\n\n`);
  const cursor = parseCursor(req.get("Last-Event-ID"));
  const subscription = buildLog.subscribe(req.params.id, cursor, (event) => {
    res.write(`id: ${event.id}\nevent: ${event.type}\ndata: ${event.json}\n\n`);
  });
  const heartbeat = setInterval(() => res.write(": heartbeat\n\n"), 15000);
  req.on("close", () => { clearInterval(heartbeat); subscription.close(); });
});
```

带随机抖动的 `retry` 是有意为之，重连风暴一节会再讲。订阅从客户端的游标开始，这样重连时能补发客户端错过的事件。关闭处理和写入路径同样重要。忘记取消订阅的服务端，每断开一个页面就泄漏一个监听器。

## 响应之下：HTTP/1.1、HTTP/2 与 HTTP/3

SSE 本身不定义传输方式。它只是一种响应体格式，由每一跳协商出的 HTTP 版本承载，而每个版本的成本都不一样。[HTTP 版本这篇札记](/field-notes/http-versions-https-and-tls/)详细讲了各版本的分帧。

在 HTTP/1.1 上，长度未知的响应要么用分块传输编码（chunked），每块带上自己的长度，要么靠关闭连接来标记结束。SSE 响应通常使用分块编码。块的边界和事件的边界没有关系，一块可能装着半个事件，也可能装着十个，浏览器的解析器两种情况都能处理。规范提醒，如果分块由一个不了解时效要求的层来做，可靠性会受影响，实际情况往往就是某一层要攒满一块才往外发。

HTTP/1.1 上更显眼的问题是连接数限制。浏览器对同一主机最多打开六个 HTTP/1.1 连接，一条 SSE 流只要页面开着就一直占住其中一个。MDN 说明这个限制由所有标签页共享，并提到 Chrome 和 Firefox 都把这个问题标记为“Won't fix”。在同一主机上打开六个构建页面，所有连接就都被流占满了。第七个标签页的普通 API 调用只能排队，直到某条流关闭。用户看到的是一个永远加载不完的页面，于是怀疑 API 出了问题。WHATWG 的文本建议用 shared worker 让多个页面共用一条连接，或者为每条流使用单独的主机名。[MDN EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource)

HTTP/2 让多条流跑在一条 TCP 连接上，从而去掉了这个限制。每个 SSE 响应成为一条流，用 DATA 帧承载。HTTP/2 不使用分块编码，HTTP/2 消息里出现 `Transfer-Encoding` 头会被视为格式错误。服务端通过 `SETTINGS_MAX_CONCURRENT_STREAMS` 声明并发流上限。RFC 9113 规定它初始不设上限，并建议不小于 100。MDN 给出的常见默认值是 100。这样六个构建标签页只占一条连接上约一百条流中的六条，API 调用照常进行。[RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html)

HTTP/2 在两个层面做流量控制。每条流和整条连接的初始窗口都是 65,535 字节。发送方最多只能发送窗口大小的 DATA，接收方消费数据后用 `WINDOW_UPDATE` 帧重新打开窗口。浏览器读取很积极，所以最后一跳上窗口很少卡住。窗口起作用的地方在代理和源站之间。如果代理把许多客户端的流复用到一条通往源站的 HTTP/2 连接上，而其中一个客户端不再读取，代理就不再为这条流授予窗口。按每个事件 400 字节算，65,535 字节的窗口大约放行 163 个事件，之后源站对这条流的写入就会阻塞。其他流能否继续，取决于连接级窗口还有没有余量，所以代理通常把连接级窗口配置得比任何单条流都大得多。

HTTP/2 底下仍是一条 TCP 字节流。一个报文段丢失后，TCP 会扣住其后的所有字节，直到重传到达，所以一个装着大块 API 响应的包丢了，排在后面的构建日志事件也要跟着等。基于 QUIC 的 HTTP/3 让每条流独立交付。RFC 9114 写明，一条流因丢包受阻不会妨碍其他流前进。QUIC 还允许客户端借助连接 ID 把连接迁移到新的网络路径上，手机切换网络时可以保住这条流，不必重连。这两点都有利于在丢包较多的移动网络上跑 SSE。它们并不能免去续传逻辑，因为笔记本休眠、服务发布，或者网络地址转换的重新绑定持续得比路径更久，流照样会断。[RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html) · [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html)

<figure>
  <a href="/images/field-notes/server-sent-events/connection-pools-zh.svg" title="查看原图"><img src="/images/field-notes/server-sent-events/connection-pools-zh.svg" width="640" height="940" loading="lazy" decoding="async" alt="三个面板。HTTP/1.1：到同一主机的六个连接全被六个标签页的 SSE 流占住，第七个页面的 API 请求在队列里等待。HTTP/2：一条 TCP 连接承载多条流，并发流上限约为 100，流级和连接级流量控制窗口初始都是 65,535 字节，并注明一个 TCP 段丢失会拖住所有流。HTTP/3：基于 UDP 的 QUIC 流，一条流丢包不会阻塞其他流，连接还能迁移到新的网络路径。" /></a>
  <figcaption>图 2　同一个 SSE 响应体在不同 HTTP 版本上的表现不同。HTTP/1.1 每条流耗掉一个稀缺的连接，HTTP/2 在流数和窗口限制下共用一条连接，HTTP/3 让每条流各自恢复丢包。</figcaption>
</figure>

浏览器到边缘、边缘到源站这两跳是分别协商的。内容分发网络（CDN）可以对浏览器用 HTTP/3，对源站用 HTTP/1.1。这时尽管用户享受到了多路复用，源站仍要为每条流维持一条 TCP 连接。做容量规划时，要逐跳计算连接数。

## 代理、压缩与空闲计时器

一条 SSE 流会穿过好几层为“会结束的响应”设计的基础设施。有三种行为会破坏它：缓冲、压缩和空闲超时。

NGINX 默认缓冲代理的响应（`proxy_buffering on`）。它收集上游字节，等缓冲区写满或响应结束才发给客户端。一串小事件可能在缓冲区里一待就是几分钟。NGINX 会遵从上游返回的 `X-Accel-Buffering: no` 响应头，对该响应关闭缓冲，也可以在 location 里设置 `proxy_buffering off`。其他代理和应用框架也各有输出缓冲。直接用 curl 连源站时流得很顺的响应，经过完整链路后可能变成一阵一阵地到达。[NGINX proxy 模块](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)

压缩通过另一种机制造成同样的症状。gzip 或 Brotli 编码器会攒够输入、能压得好时才输出一个块。一个 60 字节的事件送进编码器，什么也没出来。应用要么在每个事件之后刷新压缩器，而多数中间件对流式响应并不这样做，要么干脆不压缩这条流。`Cache-Control: no-transform` 请求中间节点不要改写响应体，`no-cache` 则让共享缓存不去存储一个永远不会完整的响应。SSE 上的压缩收益本来就常常有限，因为每个事件都很短，编码器在刷新之后才能利用重复内容。

第三个问题是空闲计时器。每一跳都会关闭沉默时间超过自身上限的连接。有的上限针对两次读取之间，有的针对整个响应。

<div class="table-scroll" role="region" aria-label="常见各跳的空闲与响应超时" tabindex="0">

| 一跳 | 文档中的默认值 | 对 SSE 流的影响 |
| --- | --- | --- |
| NGINX `proxy_read_timeout` | 两次从上游读取之间 60 秒 | 沉默一分钟的流会被代理关闭 |
| Envoy 路由超时 | 整个响应 15 秒 | 除非把路由超时设为 0，每条流都在 15 秒时结束 |
| Envoy `stream_idle_timeout` | 无活动 5 分钟 | 长时间安静会结束这条流 |
| AWS Application Load Balancer | 连接空闲超时 60 秒 | 沉默的连接会被负载均衡器关闭 |
| Cloudflare 代理读取超时 | 等待源站 125 秒 | 源站沉默后，边缘返回错误或关闭连接 |
| Heroku 路由器 | 首字节 30 秒，之后是滚动的 55 秒窗口 | 每个字节都会重置窗口，安静的流 55 秒后断开 |

</div>

来源：[NGINX](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout) · [Envoy 超时说明](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) · [AWS ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html) · [Cloudflare 524](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/) · [Heroku](https://devcenter.heroku.com/articles/request-timeout)

Envoy 的路由超时值得特别留意，它的默认值会在响应进行 15 秒后结束每一条流，不管有没有流量。Envoy 文档建议对流式路由把它设为 0，改用空闲超时。这张表也解释了心跳的由来。WHATWG 的文本建议大约每 15 秒发一行注释，防止老旧代理掐断连接。15 秒低于表中的每一项上限，包括 Heroku 的 55 秒，还为计时器的延迟留出了余量。

## 慢消费者与背压

事件在发出的路上要经过好几个队列。应用先把它放进用户态里每个连接自己的队列。一次 write 调用把字节拷进内核的套接字发送缓冲区。TCP 在接收方通告窗口和拥塞窗口允许的范围内把它们发出去。到了客户端，浏览器的网络栈读取字节，解析器再把事件分发给页面代码。

<figure>
  <a href="/images/field-notes/server-sent-events/buffering-path-zh.svg" title="查看原图"><img src="/images/field-notes/server-sent-events/buffering-path-zh.svg" width="640" height="980" loading="lazy" decoding="async" alt="一条纵向路径：从发布方经过网关为每个连接准备的有界队列、内核发送缓冲区、反向代理、CDN 边缘和浏览器解析器，最后到达页面代码。旁注标出各处陷阱：代理缓冲、要攒满一块才输出的压缩、空闲计时器，以及发送缓冲区满时返回 EAGAIN。底部的策略框说明队列到达上限时怎么办：合并可替换的快照，或者关闭这条流，让客户端从最后的事件 ID 续传。" /></a>
  <figcaption>图 3　从发布方到页面的每一跳都可能扣住字节。哪里在缓冲，哪里就出现延迟；快速的发布方遇上慢速的读取方，内存就会增长。</figcaption>
</figure>

服务大量流的网关使用非阻塞套接字，配合 Linux `epoll` 或 FreeBSD `kqueue` 这样的就绪通知 API。发送缓冲区满了，write 会返回 `EAGAIN`。网关把没写出去的字节留在自己的队列里，并登记在套接字可写时得到通知。Linux 上内核发送缓冲区默认从 16 KB 起步，可以随自动调优增长，所以慢客户端先占满内核内存，再占满应用内存。[Linux tcp(7)](https://man7.org/linux/man-pages/man7/tcp.7.html)

算一笔很短的账。一个繁忙的构建每秒产生 50 个 400 字节的事件，即每秒 20,000 字节。一个连着拥挤酒店网络的客户端每秒只能读走 5,000 字节。队列每秒增长 15,000 字节，64 KiB 的应用队列约 4.4 秒就会填满。没有上限的话，同一次事故里几千个这样的客户端就能耗尽网关内存。

每条流都需要按字节和按时长设定上限，并规定到达上限时怎么做。正确的策略取决于事件的含义。可替换的状态，比如构建的当前状态或进度百分比，可以合并，只让最新的值排队。有序的历史，比如日志行，不能抽稀。这种情况下网关关闭这条流。客户端带着最后的 ID 重连，按自己的速度从保留日志里重放，落后太多则收到快照。关闭一条慢流，是在保护同一台主机上的其他流。把每次强制关闭记成指标，就能看出是上限设得太紧，还是某个网络出了状况。

## 故障场景

大多数 SSE 事故来自三类情况：连接已经没了却看起来还在，客户端同时涌回来，游标指向已不再保留的数据。

### 半开连接

笔记本合上了盖子，或者家用路由器里的网络地址转换（NAT）设备丢掉了映射。没有任何数据包通知服务端。服务端写入下一个事件，TCP 重传却收不到确认，write 调用照样成功，发送缓冲区越积越满。Linux 默认在 15 次重传后放弃一条已建立的连接，tcp(7) 估计这大约是 13 到 30 分钟。在此之前，网关一直为一个永远不会回来的读者占着内存和订阅。

心跳能在服务端缩短这个窗口，因为每 15 秒写一次，TCP 会比沉默的连接更早发现路径已断。设置 `TCP_USER_TIMEOUT`，或者给未确认的数据加上应用层期限，还能进一步缩短。浏览器这一侧情况不同。`EventSource` 忽略注释，页面无从知道心跳是否还在到达。一条卡住却从不报错的连接，会让页面停在 `OPEN` 状态显示旧数据。需要客户端看门狗的应用，会把心跳作为具名事件发送，比如 `event: ping`，并让页面代码在两三个间隔内都没收到时主动重连。

### 重连风暴

一个网关池重启，200,000 条流同时断开。每个浏览器等待各自的重连时间后重试。如果这个时间处处都是同样的几秒，网关池会在三秒内每秒收到约 66,700 次连接尝试。每次尝试都可能涉及传输层安全协议（TLS）握手、会话或令牌校验、建立订阅和一次重放读取。若每个客户端要重放 40 个错过的 400 字节事件，这场风暴要从事件存储读出 3.2 GB，在这三秒里约为每秒 1.07 GB。

`retry` 字段让服务端能提前把负载摊开。给每个连接一个随机值，比如 3 到 30 秒之间，同样的 200,000 次重连在 30 秒内平均约每秒 6,700 次，重放约每秒 107 MB。由于这个值按流下发，服务端可以在负载高时调整它：重放存储饱和时，给新连接下发更长的值。基于 `fetch` 的客户端得自己实现带抖动、有上限的指数退避，因为没有任何东西会替它重试。网关上的准入控制在超出容量时尽早拒绝新流，能保护已经打开的流。对 `EventSource` 而言，拒绝的方式应当是断开连接，或者返回一个仍允许重试的响应，因为非 200 状态码会让客户端永久停止。

### 游标早于重放窗口

`Last-Event-ID` 的价值取决于它背后保存的历史。如果一个构建主题每秒产生 200 个事件，网关保留十分钟，就要保留 120,000 个事件，按每个 500 字节算约 60 MB。十一分钟后才重连的客户端，会带来一个服务端已经没有的 ID。从最早保留的事件开始重放，会悄无声息地跳过中间的缺口。服务端应当识别出这个 ID 早于窗口，并发送一个明确的重置，比如带着完整当前状态和新 ID 的 `event: snapshot`，之后再继续实时事件。

要做到这一点，ID 需要有结构。每个网关各自计数的简单计数器，在客户端重连到另一个网关时就失效了。如果 ID 编码了流和它在持久日志中的位置，比如 `8812:1043`，或者 Kafka 的分区加偏移量，任何地方都能解析它。如果日志有可能重建，就再加上一个纪元号（epoch），让旧日志的游标被识别为外来的，而不会被对到一个不相干的位置上。

### 重连前后的重复与缺口

重放正确时，跨越重连的投递语义是至少一次。服务端无法知道断开前最后写出的几个事件是否已经到达页面代码，所以它从客户端的最后 ID 开始重发，客户端可能会看到已经应用过的事件。页面代码应当为每条流记录最后应用的 ID，忽略更早的事件。相反的风险是重放和实时投递之间出现缺口。安全的顺序是先订阅实时事件，记下日志位置，重放到这个位置为止，再放出缓冲中位于它之后的实时事件。

### 计划内的发布

滚动发布直接杀掉进程，会让该进程上的所有流同时结束，每次发布都变成一场小型重连风暴。即将下线的网关应当停止接受新流，给每条现有流下发一个新的带抖动的 `retry`，然后在一个排空期内分批关闭这些流。客户端随后带着各自的最后 ID 重连到其他实例。排空过程必须落在编排系统给出的宽限期之内。Kubernetes 默认在 30 秒后杀掉正在终止的 Pod，对一个持有 100,000 条流的网关来说太短了。要么调大宽限期，要么缩短批次，并确保排空一开始，负载均衡器就不再把新流路由到这个实例。[Kubernetes Pod 终止](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)

### 凭据在流的中途过期

在连接时认证的流，寿命可能长过它的凭据。如果访问令牌有效期是 15 分钟，而页面开一整天，服务端应当在令牌过期时关闭这条流。客户端带着新凭据重连，服务端再为每个主题重新检查授权。在吊销之后还让流保持打开，等于把一条长期连接变成了一项长期权限。

## 从一台服务器到全球集群

### 单个进程

单个网关进程维护一张从构建 ID 到打开的流的映射表，并为每个构建保留一个最近事件的环形缓冲区。发布方直接调用网关，网关写给每个订阅者，重放就读环形缓冲区。这样一台机器能处理几千条流，所有东西都在一处。当一台主机容纳不下足够的连接，或者重启时不能丢失重放历史，这种方式就到头了。

### 多个网关

负载均衡器把新流分散到各个网关。客户端的流会一直留在接受它的那个网关上，下一次重连则可能落到任何地方。有两样东西必须搬出网关：事件来源和历史。发布方写入一个共享通道，每个网关订阅自己的客户端关心的主题。Redis Pub/Sub 这类单纯的发布订阅系统只投递实时消息，不保留历史，网关错过一条消息就再也找不回来。Redis Streams 或 Kafka 这样的保留日志会连同位置一起存下每个主题的事件。这样任何网关都能通过读日志来响应任何客户端的 `Last-Event-ID`。网关在关键意义上变成了无状态：丢掉一个网关只会丢掉连接，不会丢掉无法重建的东西。

<figure>
  <a href="/images/field-notes/server-sent-events/scale-out-zh.svg" title="查看原图"><img src="/images/field-notes/server-sent-events/scale-out-zh.svg" width="640" height="960" loading="lazy" decoding="async" alt="发布方把事件追加到按主题分区的保留日志。三个 SSE 网关各自订阅本地客户端关心的主题，并维护从主题到流的本地映射。浏览器通过负载均衡器连接。重连的浏览器带着 Last-Event-ID 被路由到任意网关：ID 在保留窗口内就从日志重放，早于窗口就发送快照重置。底部注明给每条流不同的 retry 值，可以把重连摊到 30 秒内。" /></a>
  <figcaption>图 4　网关持有连接和订阅表，保留日志保存历史。事件 ID 指向日志中的位置，所以任何网关都能为任何客户端续传。</figcaption>
</figure>

### 大型集群

主题和网关越来越多时，路由会成为瓶颈。网关应当在第一个本地客户端请求某个主题时订阅一次，然后在本地扇出给该主题下的每条流，这样日志只需给每个感兴趣的网关送一份，而不是给每个客户端各送一份。按主题对日志分区，主题内部保持有序，负载分散到各个分区。单个极热门的主题，比如故障期间的状态页，仍然需要专门的扇出方案：每个网关都收到同样的事件，成本落在本地写入上。这时要预算的是每个网关每秒的投递次数和出站字节数，连接数之外还有这两项。

重放历史也需要一个按集群规模来规划的存放处。5,000 个活跃构建，每个每秒 5 个事件，保留十分钟，每个事件 500 字节，保留数据约 7.5 GB。这放进共享日志里，比放进每个网关的内存里容易得多。

### 全球范围

在全球规模下，用户连到就近的区域或边缘节点，源站把每个事件向每个区域发布一次，由区域内的网关或边缘扇出层完成最后的投递。事件 ID 必须在每个区域都指向同一个位置，这通常意味着每个主题只有一个排序负责方，日志异步复制。区域故障切换之后，客户端的游标可能指向存活副本尚未收到的位置。服务端必须识别出这种情况，退回到快照，不能从错误的位置重放。存活的区域除了要承担新的稳态负载，还要为被迁移客户端的重连和重放准备容量。

## 为连接、心跳和重放做预算

<div class="table-scroll" role="region" aria-label="SSE 容量估算" tabindex="0">

| 预算项 | 示例计算 | 要测量什么 |
| --- | --- | --- |
| 每条流的内存 | 1,000,000 条流 × 30 KiB ≈ 28.6 GiB | 真实流量下的内核套接字内存、TLS 状态、解析器与队列缓冲 |
| 心跳流量 | 1,000,000 条流 ÷ 15 秒 ≈ 每秒 66,700 次心跳；线路上每次约 90 字节，约 6 MB/s | 含客户端确认包在内的每秒包数，以及网关上的计时器开销 |
| 重连风暴 | 3 秒内 200,000 条流 ≈ 每秒 66,700 次连接；摊到 30 秒 ≈ 每秒 6,700 次 | 每秒 TLS 握手、认证调用和重放读取次数 |
| 重放保留 | 每秒 200 个事件 × 600 秒 × 500 B = 一个热门主题 60 MB | 每个主题最早保留的 ID，以及落在窗口之外的续传占比 |
| 慢读者 | (20,000 − 5,000) B/s 约 4.4 秒填满 64 KiB | 每个网关的队列字节数、队列时长和强制关闭次数 |

</div>

心跳估算假设注释为 8 字节，HTTP/2 帧头 9 字节，TLS 记录开销约 22 字节，带时间戳选项的 TCP 与 IPv4 头共 52 字节。每项假设都会随协议和选项变化，所以要在实际部署的链路上测量。内存数字只是一个假设，应当用真实技术栈上的测试替换：先挂住空闲的流，再测缓冲区写满的繁忙流。集群规模要保证一个节点或可用区丢失后，剩下的机器能接住它的流，包括重连带来的突发。

## 生产环境里要看什么

光看连接数，很难判断用户是否在收到事件。要画出每个网关打开的流数和流的存活时长、每秒的连接尝试与成功次数，以及按原因分类的关闭：客户端离开、空闲超时、因慢读者强制关闭、排空或错误。跟踪连接后第一个事件要多久才到。对抽样事件测量从发布到写出的延迟，再用一个经过完整公网链路连接的小型合成客户端，测量从发布到页面代码的延迟，因为只有这样的客户端能看到代理缓冲。统计提供的重放次数、落在窗口之外的续传次数和发出的快照数。盯住每个网关的队列字节数和最老排队事件的等待时长。

缓冲代理表现为锯齿状的投递延迟：事件在缓冲区满或超时结束时成批到达。配错的路由超时表现为流的存活时长集中在某一个值，比如 15 秒或 60 秒。重连循环表现为每个活跃用户的连接尝试次数从每小时一次左右涨到每分钟好几次。连接 ID 应当放进抽样的日志和链路追踪，不要作为指标标签，数以百万计的标签值会压垮多数指标系统。

压测既要打开数量逼真的长连接，也要模拟事故：杀掉一个网关，暂停一批读者，悄悄切断一条路由而不关闭连接，然后测量投递何时恢复、有多少客户端需要快照。在这种规模上运行浏览器成本很高。Shopify 团队正因为这个原因，把一个 Java SSE 客户端打包成 JAR，放到多个区域的虚拟机上运行，详见下文。

## 生产系统如何使用 SSE

LinkedIn 在 2016 年 10 月介绍了它的即时消息投递。它用 SSE 承担服务端到客户端的方向，基于 Play 框架和 Akka actor 构建，每个持久连接对应一个 actor，并报告单台机器做到了数十万个连接。文章讨论了每个连接占用的文件描述符，并指出连接长时间保持打开时，负载均衡器上的临时端口可能耗尽。这个经验适用于任何 SSE 网关：规模过了某个点，它的上限就是操作系统和网络的上限，必须有意识地调高并测量，每个空闲连接在内存里的表示也要足够便宜。[LinkedIn 工程博客](https://engineering.linkedin.com/blog/2016/10/instant-messaging-at-linkedin--scaling-to-hundreds-of-thousands-)

Shopify 在 2022 年 11 月介绍了 2022 版的黑色星期五网络星期一（BFCM）实时地图。2021 版通过 WebSocket 把数据送到一个展示层，客户端再以至少 10 秒的间隔去轮询它。2022 年团队用 Go 写了一个 SSE 服务器，订阅由 Flink 流水线写入的 Kafka 主题，把事件推给浏览器，部署在 NGINX 之后，靠增加 Pod 扩容。文章称，数据进入 Kafka 后在毫秒级内到达客户端，从产生到端到端呈现在 21 秒以内。客户端用 JSON Web Token（JWT）认证，通过一个 `EventSource` polyfill 以 authorization 请求头发送，绕开了原生 API 不能自定义请求头的限制。更普遍的经验是，延迟很大一部分来自轮询这一步，而服务端推送的路径把它去掉了。[Shopify 工程博客](https://shopify.engineering/server-sent-events-data-streaming)

大语言模型（LLM）的 API 用 SSE 来逐 token 输出。Anthropic 的 Messages API 在请求设置 `"stream": true` 时通过 SSE 流式返回。每个事件都有具名类型，比如 `message_start`、`content_block_delta` 或 `message_stop`，流里可能夹带 `ping` 事件，过载这类错误也可能在已经返回 200 的流中以 `error` 事件出现。OpenAI 的 Responses API 通过 SSE 流式返回带类型的语义事件，比如 `response.output_text.delta` 和 `response.completed`。两者都用 POST 加 JSON 请求体发起，所以浏览器和服务端客户端都要从 `fetch` 的响应体里解析这条流。这种设计适合生成任务，因为一次请求产生一个分段到达的有序响应，而客户端和模型之间的每一层本来就是 HTTP。它也显出一项代价：状态行一旦发出，后续失败只能作为事件报告，客户端在收到完成事件之前，必须把部分输出视为暂定结果。[Anthropic 流式输出](https://platform.claude.com/docs/en/api/messages-streaming) · [OpenAI 流式输出](https://developers.openai.com/api/docs/guides/streaming-responses)

## 近几年的变化

SSE 的线路格式多年没有变化。变化的是它下面的传输层，以及它运行的地方。

传输变得更便宜了。HTTP/2 重新发布为 RFC 9113，HTTP/3 发布为 RFC 9114，两者都在 2022 年 6 月，底层是 2021 年 5 月发布的 QUIC（RFC 9000）。浏览器这一跳使用 HTTP/2 或 HTTP/3 后，六连接限制不再约束 SSE。这在浏览器这一跳上已是成熟做法，但要注意，到源站的那一跳常常仍是 HTTP/1.1。2020 年 1 月 Edge 79 加入 `EventSource` 后，主流浏览器的支持就齐全了；W3C 在 2021 年 1 月撤销了单独的 SSE 推荐标准，持续维护的文本是 WHATWG HTML 标准。[W3C 发布历史](https://www.w3.org/standards/history/eventsource)

用 `fetch` 发 POST 再流式读取，成了新 API 使用 SSE 的主要方式。微软的 `fetch-event-source` 这类库从 `ReadableStream` 中解析该格式，支持 POST 请求体、自定义请求头和由应用控制的重试。代价是重连和 `Last-Event-ID` 的处理改由库或应用负责。对 LLM API 来说，重试一次中断的生成通常意味着把整个请求再发一遍，既费时间又费钱，所以是否重试应当由应用决定。这种模式在 API 客户端上已经成熟，在需要续传的浏览器应用里还在定型。[`fetch-event-source`](https://github.com/Azure/fetch-event-source)

模型上下文协议（MCP）在规范层面体现了同样的转变。它的 `2024-11-05` 版本定义了一种基于 HTTP 和 SSE 的传输，使用两个端点：一条从服务端到客户端的长期 SSE 流，开头先发一个 `endpoint` 事件；另一个单独的 POST 地址用来接收客户端消息。`2025-03-26` 版本用 Streamable HTTP 取代了它。单个端点对每条客户端消息接受一次 POST，可以回一个 JSON 对象，也可以回一个 `text/event-stream` 响应。客户端也可以对这个端点发 GET，打开一条用于服务端主动消息的流。会话使用 `Mcp-Session-Id` 请求头，续传使用 SSE 事件 ID 和 `Last-Event-ID`。SSE 由此成为普通端点的一种可选响应方式，比强制保持一条长期流更适合负载均衡器和 Serverless 平台。这属于新兴做法，规范里仍保留着兼容旧传输的规则。[MCP 传输](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports)

Serverless 和边缘平台加入了流式响应。AWS Lambda 在 2023 年 4 月通过函数 URL 和 `InvokeWithResponseStream` API 支持了响应流式传输。按当前文档，单个响应最多可流式传输 200 MB（2025 年 7 月提高到这个值），前 6 MB 不限带宽，之后限速每秒 2 MB，Node.js 运行时原生支持。Cloudflare Workers 可以把 `ReadableStream` 作为响应体返回，返回之后继续往里写。这些平台让短时的 SSE 响应，比如一次模型回答或一个任务的进度，不需要专门的网关也能低成本提供。它们不太适合长期订阅流，因为执行时间、并发和计费仍然按每个打开的响应累计。[Lambda 响应流](https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html) · [Workers 流](https://developers.cloudflare.com/workers/runtime-apis/streams/)

扇出代理替应用持有客户端连接。Pushpin 是一个反向代理，它把 HTTP 流和长轮询连接保持打开，后端只需发送短 HTTP 请求来发布。Mercure 是建立在 SSE 之上的协议，发布方把更新发给一个中心节点（hub），由它负责 `Last-Event-ID` 的对账。它的规范是一份个人提交的 IETF 互联网草案，截至 2026 年 8 月为第 08 版，没有正式的 IETF 地位。Fastly 为 Pushpin 提供商业支持，而 Mercure 协议仍是可能变化的草案。[Pushpin](https://pushpin.org/docs/about/) · [Mercure 草案](https://datatracker.ietf.org/doc/draft-dunglas-mercure/)

<figure>
  <a href="/images/field-notes/server-sent-events/modern-shapes-zh.svg" title="查看原图"><img src="/images/field-notes/server-sent-events/modern-shapes-zh.svg" width="640" height="1000" loading="lazy" decoding="async" alt="三个上下排列的面板。浏览器 EventSource：只能 GET，靠 Cookie 认证，自动带 Last-Event-ID 重连，不能加自定义请求头，用于看板和通知。fetch 加 ReadableStream 的 POST：带 JSON 请求体和 Authorization 头，由客户端解析事件并决定是否重试，用于 LLM 逐 token 输出和 MCP Streamable HTTP。边缘扇出：源站只向中心节点或代理发布一次，由它在靠近用户处持有大量客户端流，用于通过 Pushpin、Fastly Fanout 或 Mercure 中心节点广播更新。" /></a>
  <figcaption>图 5　当下常见的三种 SSE 用法。线路格式完全相同，区别在于谁打开流、谁负责续传、谁持有连接。</figcaption>
</figure>

这些变化都没有改变基本原则。一条流仍然需要续传点、对每个客户端内存的限制、低于沿途每个计时器的空闲流量，以及应对所有人同时重连的预案。变的只是每一部分由谁来实现。

## 与其他方案对比

<div class="table-scroll" role="region" aria-label="服务端推送方案对比" tabindex="0">

| 方案 | 方向与分帧 | 恢复方式 | 适用场景 | 主要成本 |
| --- | --- | --- | --- | --- |
| 短轮询 | 客户端定时询问，每次是完整响应 | 下一次轮询拿到当前状态 | 新鲜度要求宽松、观看者少 | 请求数随观看者数 × 频率增长 |
| 长轮询 | 服务端挂住每个请求，直到有数据或超时 | 客户端每次请求都带游标 | 事件稀少、普通 HTTP 技术栈 | 每批数据都要一次完整的响应和请求 |
| Server-Sent Events | 服务端到客户端，一个响应里的 UTF-8 文本事件 | 浏览器带 `Last-Event-ID` 重连，服务端必须重放 | 信息流、看板、进度、逐 token 输出 | 只能传文本，`EventSource` 只能 GET，代理会缓冲 |
| WebSocket | 双向，在升级后的连接上传输文本或二进制帧 | 由应用定义 | 双向都频繁通信 | 穿过代理要走单独的协议路径，恢复逻辑要自己写 |
| gRPC 服务端流 | 一条 HTTP/2 流上的带类型消息 | 由应用定义，每次调用有截止时间 | 共享 schema 的服务间流 | 浏览器使用需要 `gRPC-Web` 或代理 |
| WebTransport | 一个 HTTP/3 会话里的多条流和数据报 | 由应用定义 | 混合的可靠性需求 | 2026 年仍在成熟中 |

</div>

[WebSocket 这篇札记](/field-notes/websocket/)详细讨论了双向的情况。在 SSE 和 WebSocket 之间，决定因素通常是客户端流量的形态。如果客户端只是偶尔发命令，SSE 加普通请求能让两条路径都留在标准 HTTP 上，沿用现有的认证、日志和限流。如果客户端发消息很频繁，比如协同编辑器里的光标位置，一条双向通道能省去每条消息一次请求。官方 `gRPC-Web` 客户端支持一元调用和服务端流式调用，所以浏览器里使用 gRPC 得到的流，在形态上和 SSE 相近。[`gRPC-Web` 流式支持](https://github.com/grpc/grpc-web#streaming-support) · [W3C WebTransport](https://www.w3.org/TR/webtransport/)

## 权衡

当更新主要从服务端流向客户端、团队希望流穿过现有的 HTTP 代理、认证和观测体系、文本载荷可以接受时，SSE 更合适。如果几秒的陈旧可以接受、观看者不多，轮询往往更简单，因为它在任何地方都不需要长期状态。当客户端发送频繁，或者二进制分帧很重要时，WebSocket 更合适。

在 SSE 内部，还有几组相互制约的选择。重放窗口越长，存储成本越高，退回快照的次数越少。心跳间隔越短，越早发现失效的对端，代价是每条空闲流都要多发包。合并能保护内存，但会丢掉中间值。每条流的队列越大，越能容忍短暂的慢速，也越容易让少数坏客户端多占内存。发布时直接关闭流能让上线更快，每次却都会引发一波重连。每一项设置都应当出自明确的新鲜度和完整性目标。

## 常见误解

“SSE 是单向的，所以客户端什么也发不了。”客户端用普通 HTTP 请求发送。设计上要回答的是如何把一个命令和它引发的事件对应起来，幂等键和事件 ID 可以解决。

“`EventSource` 会自动重连，所以投递是可靠的。”重连恢复的是连接。客户端离开期间发布的事件，只有在服务端解读 `Last-Event-ID` 并保有可重放的历史时才会到达。

“注释心跳能告诉浏览器流还活着。”浏览器在页面代码看到之前就丢弃了注释。注释心跳的作用是让中间节点和服务端的 TCP 状态保持准确。客户端看门狗需要具名事件。

“HTTP/2 消除了连接数限制。”它消除的是浏览器对单个主机的六连接限制。流数上限、流量控制窗口，以及边缘之后的 HTTP/1.1 跳依然存在。

“开启压缩总能节省带宽。”对一串小事件来说，等待攒满一块的编码器会拖慢投递，而每个事件都刷新一次又会失去大部分压缩收益。

“返回 503 能让客户端退避。”对 `EventSource` 来说，它会让重连彻底停止。要让客户端慢下来，就用 `retry`，非 200 状态码留给确实希望客户端放弃的情况。

## 设计经验法则

先确定新鲜度目标和完整性目标。如果几秒的陈旧可以接受，观看者又少，轮询可能是更好的选择，用户规模增长后再重新评估这个结论。

给每个重要事件一个指向持久日志位置的 ID，并在第一天就设计好快照路径。对于漏掉更新也无妨的实时信息，比如在线观看人数，这条规则的意义不大，可以不做重放。

每 15 秒发一次心跳，低于链路上最短的空闲计时器，并通过实际测量部署后的链路来确认这些计时器，因为它的配置可能和文档里的默认值不同。这条建议的前提是链路上有代理，没有中间节点的私有网络可以用更长的间隔。

为每个连接的 `retry` 加上随机抖动，并分批排空网关。如果重放存储吃不下重连负载，这两条规则都帮不上忙，所以要按风暴来规划重放存储的容量。

按字节和时长限制每条流的队列，并根据事件含义选择合并还是强制重连。只有当强制关闭在指标里可见时，这个上限才起作用。

浏览器这一跳优先使用 HTTP/2 或 HTTP/3。如果部署中的 CDN 或负载均衡器到源站用的是 HTTP/1.1，这一条就帮不上忙，那一跳仍要为每条流预算一个连接。

## 资深与 Staff 工程师如何思考

刚接触的工程师往往会问怎样打开流、怎样发事件。这部分一个下午就能写完。更有经验的工程师从客户端必须看到什么出发，倒推回来。

他们会问状态放在哪里。连接是可丢弃的，属于网关。事件历史属于一个保留日志，每个主题有一个负责方。当前状态属于一个能生成快照的存储。如果设计把历史放在网关内存里，一次发布就会变成一次数据丢失。

他们会问扩容单位是什么。连接数决定内存和文件描述符。每秒投递次数决定 CPU 和出站流量。每秒重连次数决定 TLS、认证和重放的负载。这几项各按自己的方式增长，网关的数量应当由故障时最先耗尽的那一项决定，不能按稳态来算。

他们会问部分故障时会发生什么。一个丢了日志订阅却仍保持连接的网关，比直接崩溃的网关更糟，因为客户端会继续收到心跳，此外什么也收不到。健康检查应当覆盖事件路径，网关在上游订阅失败时应当关闭自己的流。

他们会问一次变更的影响范围。一次打开了缓冲的代理升级，或者一条沿用 Envoy 默认超时的新路由，可能弄坏每一条流，而普通请求一个也不受影响。通过公网链路运行的合成流式检查，能赶在用户之前发现这类问题。

他们还会问这条流是否必要。如果用户只看页面十秒钟，一个普通响应加一个刷新按钮也许就够了。只有当用户长时间盯着页面、并且需要在几秒内看到变化时，推送通道才值得它带来的运维成本。

## 一个心智模型

把一条 SSE 流看作一个日志上的游标，只不过它恰好经由 HTTP 送达。由此引出三个问题。游标指向哪里，任何一台服务器能否接着它续传？从发布方到页面之间的字节会经历什么，包括沿途的每个缓冲区和计时器？所有游标在同一时刻试图续传时会发生什么？

## 读完之后

这个格式有意保持简单：按行组织的文本、四个字段、用空行分发。工程上的功夫都在它周围。一条流要在生产中可用，它的 ID 必须指向保留日志，空闲流量要低于沿途的每个计时器，每个客户端的队列要有上限和处理策略，重连要被摊开，并由专门预留的容量来承接。HTTP/2 和 HTTP/3 让传输更便宜，`fetch` 让客户端更灵活，LLM API 让 SSE 成了流式返回单个响应的常见方式。这些都免不了要回答同一个问题：客户端离开一阵之后回来，应该看到什么。

## 延伸阅读

- [WHATWG HTML 规范：Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html) 定义了流格式、解析规则，以及浏览器究竟何时重连、何时放弃。
- [MDN EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource) 记录了浏览器 API，以及 HTTP/1.1 下的六连接限制。
- [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html) 讲解了 HTTP/2 的流、流数上限，以及约束多路复用流的流量控制窗口。
- [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html) 描述了 QUIC 的流和连接迁移，它们改变了流在丢包和网络切换时的存活方式。
- [Envoy 超时说明](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) 列出了最常意外结束长响应的路由超时、空闲超时和流超时。
- [NGINX proxy 模块](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) 解释了代理流时的响应缓冲、`X-Accel-Buffering` 和读取超时。
- [LinkedIn 即时消息](https://engineering.linkedin.com/blog/2016/10/instant-messaging-at-linkedin--scaling-to-hundreds-of-thousands-) 展示了用每连接一个 actor 的方式，让单台机器承载数十万个 SSE 连接。
- [Shopify BFCM 实时地图](https://shopify.engineering/server-sent-events-data-streaming) 完整记录了用基于 Kafka 的 SSE 服务器取代 WebSocket 加轮询的过程，包括压测方法。
- [MCP 传输（2025 年 3 月版本）](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports) 展示了把 SSE 作为单个 HTTP 端点的可选响应方式，并支持可续传的事件 ID。
- [Anthropic Messages 流式输出](https://platform.claude.com/docs/en/api/messages-streaming) 给出了逐 token 输出的具体事件结构，包括流中的 ping 和错误事件。
