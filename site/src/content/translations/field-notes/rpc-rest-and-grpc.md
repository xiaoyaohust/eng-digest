---
title: "RPC、REST 与 gRPC 的生产实践"
description: "跟着同一次跨网络的调用，分别把它看作过程、资源和 HTTP/2 流上的帧，再为未知的结果、不断缩小的截止时间、粘住的连接和比作者活得更久的契约做好规划。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/rpc-rest-and-grpc.zh-CN.png"
  alt: "结账服务调用物流服务，这次调用分别表现为过程、资源和以状态尾部结束的 HTTP/2 流"
  width: 1200
  height: 630
---

结账服务需要物流提供两样东西：一个是订单的配送报价，另一个是稍后打印的运单标签，承运商会为它收费。两个功能都在同一个程序里时，各是一次函数调用。物流变成独立的服务之后，同样的两行代码就要依赖网络、另一台机器，以及一份关于字节的约定。团队写这份约定时会遇到 RPC、REST 和 gRPC 三个名字，它们描述的是约定的不同层面。RPC 是组织一次调用的方式。REST 是一组约束，规定客户端和服务端怎样交换资源的表述，日常的 HTTP API 大多借用了其中一部分。gRPC 是一套具体的 RPC 系统，有自己的线路协议、模式语言，以及关于时间和状态的规则。本文带着报价和标签依次走过这三者，看看哪里会失败，最后给出一个办法，让你一次为一个边界做选择。

## 不再是本地的调用

在一个进程里，`buyLabel(order)` 与调用方的约定很简单：要么返回一个值，要么抛出异常。如果进程中途死掉，调用方也一起死掉，不会有幸存的代码去猜发生了什么。参数已经在内存里，调用只花几纳秒，两边的代码是一起编译的。

把 `buyLabel` 搬到另一台机器上，这些保证就一条条消失了。参数必须变成字节，再变回对象，对面用的可能还是另一种语言。往返要花时间，编译器消除不了。如果同一可用区内两台机器之间往返一次要 0.5 毫秒，一个循环依次获取 200 个报价，光等待就要 100 毫秒，而本地版本只要大约一微秒。两边在不同的日子部署，对“订单”是什么可能有不同的理解。这些输入和下文计算中的其他输入一样，都是规划用的假设，应当换成你自己的测量值。

最难的变化与失败有关。一边可以停下，另一边继续运行，而幸存的一边分不清对方是机器崩溃、链路断开，还是只是慢。Waldo、Wyant、Wollrath 和 Kendall 于 1994 年在 Sun 提出了这个论点：本地失败要么是整体的，要么能被操作系统之类的机制发现；在分布式系统里，没有一个公共的角色能说清是哪个部件失败了。他们的结论是，部分失败必须在接口中体现出来。[A Note on Distributed Computing](https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf)

### 一个错误背后的三种结果

假设结账服务请求购买一张标签，在时限内没有收到回答。请求可能在路上丢了，这时标签不存在。物流服务可能做到一半崩溃了。也可能标签已经买好，承运商已经计费，丢的只是回答。三种情况下，结账服务看到的都是同一个超时。

<div class="table-scroll" role="region" aria-label="不同失败之后调用方知道什么" tabindex="0">

| 调用方看到什么 | 可能发生了什么 | 接下来怎样做是安全的 |
| --- | --- | --- |
| 连接被拒绝 | 请求从未发出 | 再发一次，可以换一台服务端 |
| HTTP/2 `REFUSED_STREAM`，或流编号大于 `GOAWAY` 中给出的最后一条流 | 服务端没有处理它 | 再发一次 |
| 应用程序写出的错误状态 | 服务端已经做出决定 | 按该状态的含义处理 |
| 请求发出后连接被重置 | 没有执行、执行了一部分，或已经完成 | 只有重复执行无害时才重发 |
| 超时 | 没有执行、仍在执行，或已经完成 | 只有重复执行无害时才重发 |

</div>

因为有最后两行，这个话题就不只是选择数据格式。假设一个服务每秒购买 50 张标签，其中 0.1% 的调用没有等到回答，那么每天有 4,320 次结果不明的调用。如果其中一半其实已经成功，而每个调用方都直接再试一次，公司每天就会为 2,160 张重复的标签付钱。JSON、protobuf 和 HTTP/2 都消除不了这些重复，只能由接口来解决。

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/call-outcomes-zh.svg" title="查看原图"><img src="/images/field-notes/rpc-rest-and-grpc/call-outcomes-zh.svg" width="640" height="980" loading="lazy" decoding="async" alt="上部：同一进程内的本地调用要么返回一个值，要么抛出异常。中部：远程调用从调用方经客户端存根、网络和服务端存根到达过程，结果按原路返回。下部：调用可能中断的三个位置。请求丢失时标签没有买，服务端中途崩溃时状态只完成一部分，回答丢失时标签已经买了。三种情况下调用方看到的超时相同。" /></a>
  <figcaption>图 1　存根可以隐藏字节和网络，却隐藏不了一次超时背后有三种可能的经过。</figcaption>
</figure>

## 一个路径加一段 JSON

最直接的远程版本是一个 HTTP 端点。结账服务用 POST 发送一段 JSON，物流服务用另一段 JSON 回答。

```http
POST /buyLabel HTTP/1.1
Host: shipping.internal
Content-Type: application/json

{"order_id":1042,"service":"ground"}
```

作为第一版设计，这很合理。任何语言都能发出它，人可以用 `curl` 重放，日志也读得懂。如果两个服务属于同一个团队，每秒几十个请求，两边各只有一个版本，那么除了它再加上客户端的一个时限，可能永远不需要更多东西。

### 约定从哪里开始吃力

吃力的地方有好几处，通常出现在不同的时候。

契约存在于人的记忆和处理函数的代码里。一位开发者把 `service` 改名为 `service_level`，物流服务的测试全部通过，结账服务在生产环境中坏掉。第三个团队用另一种语言写客户端，只能猜哪些字段可以省略。

在网络看来，每个操作都一样。报价是读取，标签是购买，两者都是发往某个路径的 POST。缓存没法保存报价，代理也不知道哪个请求可以安全地重发。

时间不在约定之内。结账服务在 800 毫秒后放弃，物流服务还在继续计算一个没有人会读的答案。如果物流又调用了两个服务，它们同样不知道这 800 毫秒。

有些交互装不进一个请求加一个响应。包裹追踪会连续几天产生更新，仓库的扫描枪会上传成千上万条读数。

最后，每个团队都要手写同样的客户端代码：URL、编码、重试、错误映射和指标。这些副本会渐渐变得不一样。

HTTP API 更多地使用 HTTP 已经定义好的东西，修复其中一部分问题。RPC 系统从模式生成代码，修复另一组与之重叠的问题。两个家族对“请求是什么”有不同的出发点。

## 三个名词，三个层面

<div class="table-scroll" role="region" aria-label="RPC、REST、日常 HTTP API 与 gRPC 各自定义了什么" tabindex="0">

| 名词 | 它指的是什么 | 它规定了什么 | 它留下什么没有规定 |
| --- | --- | --- | --- |
| RPC | 一种交互形态：调用一个有名字的过程，等待结果 | 过程名、参数、结果或错误 | 线路格式、传输、模式语言、失败规则 |
| REST | 一种架构风格 | 资源、统一接口、自描述消息、超媒体、无状态请求、明确的可缓存性 | 协议和媒体类型，通常落在 HTTP 上 |
| 日常的 HTTP API | 一种做法 | HTTP 方法、路径、状态码，通常还有 JSON 和 OpenAPI 文件 | 命名、错误、版本、截止时间、流 |
| gRPC | 一套 RPC 系统 | HTTP/2 上的帧、消息前缀、状态码、截止时间、四种调用，通常配合 protobuf | 负载均衡策略、重试策略、方法的含义 |

</div>

“REST 与 gRPC 对比”这种说法，是在拿一种风格和一个实现作比较。在服务边界上更有用的比较，是围绕资源构建的 HTTP API 与围绕方法构建的 RPC API，而 gRPC 是后者中文档最完整的例子。还有其他 RPC 系统，使用别的格式。前面那种向单个路径 POST 一段 JSON 的做法，也是 RPC。

### RPC

James White 在 1976 年 1 月的 RFC 707 中描述了这个想法。他提出把远程资源建模成过程，这样应用程序员就不必为每个服务学一套新协议。他在同一篇文章里也给出了提醒：“本地过程调用很便宜，远程过程调用并不便宜。” [RFC 707](https://www.rfc-editor.org/rfc/rfc707.html)

1984 年，Birrell 和 Nelson 描述了 Xerox PARC 的一套可用系统，它的结构今天仍然认得出来。程序员写一个接口模块，列出过程的名字和类型。生成器读取它，产出两个存根（stub）。客户端存根看起来就像那个过程，它把参数打包成数据包，交给运行时。服务端存根解包，再发起一次普通的本地调用。为了上线路而打包数据，这一步叫编组（marshaling）。调用标识把每个结果对应到它的调用，也让服务端认出重传的数据包，不会把过程再执行一遍。生成器读取的那份模式，今天叫接口定义语言（IDL）。[Implementing Remote Procedure Calls](https://web.eecs.umich.edu/~mosharaf/Readings/RPC.pdf)

论文对调用方能得出什么结论说得很精确。如果调用返回了，过程恰好执行了一次。如果调用报告失败，过程执行了一次或根本没有执行，而且“不会告诉用户是哪一种”。这个保证通常叫至多一次（at most once）。它在服务端还记得调用标识时成立。如果服务端重启后忘记了，或者调用方带着新标识发起新的调用，这层保护就结束了。

作者还有意不给调用设时限，因为本地调用没有时限，而他们希望两者用起来相似。后来的系统推翻了这个选择。在 gRPC 里，截止时间是协议中的一个字段，官方指南要求客户端每次都设置。

### REST

Roy Fielding 在 2000 年的博士论文中描述了 REST，把它作为 Web 背后的架构风格。客户端与资源打交道，资源用 URI 命名。客户端接收和发送资源的表述，例如一张 HTML 页面或一份 JSON 文档。所有资源共用一个接口，所以一个对物流一无所知的组件，也能看懂这条消息是读取、可以保存一分钟、用的是什么格式。请求是无状态的，也就是每个请求都带着服务端理解它所需的内容。响应里带有链接和表单，告诉客户端下一步能做什么。[Fielding，第 5 章](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm)

论文也写明了代价。统一接口会“降低效率，因为信息以标准化的形式传输，而没有采用贴合应用需要的专用形式”。得到好处的是两端之间的一切。Fielding 还解释了 HTTP 与 RPC 的区别：请求通过通用接口指向资源，中间设备理解这个接口的语义，几乎能做到和源站一样好。[Fielding，第 6 章](https://ics.uci.edu/~fielding/pubs/dissertation/evaluation.htm)

### 教科书里的 REST 与现场运行的 API

大多数自称 REST 的生产 API 使用资源路径、HTTP 方法、状态码和 JSON，通常并不让超媒体驱动客户端。客户端的开发者阅读文档或 OpenAPI 文件，在代码里拼出 URL。Fielding 在 2008 年反对这样使用这个词，他写道，不由超文本驱动的 API “不能称为 REST API”。[REST APIs must be hypertext driven](https://roy.gbiv.com/untangled/2008/rest-apis-must-be-hypertext-driven)

两种立场都有用处。当客户端无法和服务端同步更新时，链接很合适，所以去年的浏览器能打开今天早上才设计的网站。如果应用为每个操作都编译了固定的界面，在运行时发现操作带来的好处就少一些，一组有文档的路径足以胜任。本文后面用“HTTP API”指常见的做法，用“REST”指那种风格。HTTP API 没有超媒体，也能完整地使用缓存、条件请求和安全重试，因为这些能力来自 HTTP 本身。

## 从头到尾看一次资源请求

在资源式的设计里，报价有自己的名字。结账服务请求它当前的表述：

```http
GET /v1/orders/1042/quote HTTP/1.1
Host: shipping.example
Accept: application/json
If-None-Match: "q-77"
```

从未听说过物流的软件也能读懂其中每一部分。`GET` 被定义为安全的方法，客户端没有要求改变状态，任何组件都可以重发它。路径指出目标。`Accept` 说明客户端能读哪些格式。`If-None-Match` 带着客户端手里那份副本的实体标签（entity tag）。如果报价没有变，服务端会直接说明，不再发送一遍：

```http
HTTP/1.1 304 Not Modified
ETag: "q-77"
Cache-Control: private, max-age=30
```

`Cache-Control` 告诉各级缓存谁可以保存响应、保存多久。这个报价只属于一位顾客，所以只有客户端自己可以复用。承运商的服务等级列表对所有人都一样，在那里效果很大。如果列表有 40 KB，客户端每秒读取 5,000 次，源站每秒要发送 200 MB。把它标为 `public, max-age=60`，放在 30 个边缘缓存后面，每个缓存每分钟刷新一次，源站大约每两秒才回答一个请求。客户端代码一行都没有改，因为含义就在消息里。[RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html)

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/http-exchange-zh.svg" title="查看原图"><img src="/images/field-notes/rpc-rest-and-grpc/http-exchange-zh.svg" width="640" height="985" loading="lazy" decoding="async" alt="上部：一个 HTTP 请求拆成方法、目标、可接受的格式和验证器，每一项都标出中间设备能从中知道什么。中部：对公开列表的 GET 经过共享缓存，仍然新鲜时由缓存用副本回答，过期时带着实体标签询问源站并收到 304。下部：购买标签的 POST 带着幂等键。第一次的回答丢失，客户端用同一个键重发请求，服务端返回保存的结果，没有再买第二张标签。" /></a>
  <figcaption>图 2　方法、验证器和新鲜度规则对沿途每一跳都可见。购买还需要一个字段，只有源站理解它。</figcaption>
</figure>

### 重复一个请求

RFC 9110 这样定义幂等的方法：多个相同请求的预期效果与一个请求相同。`PUT`、`DELETE` 和各个安全的方法符合这个定义，`POST` 不符合。规范随后分配了责任：客户端不应自动重试使用非幂等方法的请求，除非它知道重复是无害的，而代理则绝对不可以这样做。[RFC 9110，幂等方法](https://www.rfc-editor.org/rfc/rfc9110.html#name-idempotent-methods)

所以购买标签需要应用自己出力。一种选择是让客户端来取名字，例如 `PUT /v1/labels/lbl-7f3a`，这样重复的请求指向同一张标签。另一种是在请求头里放一个键：

```http
POST /v1/labels HTTP/1.1
Host: shipping.example
Content-Type: application/json
Idempotency-Key: "7f3a2c9e-51d0"

{"order_id":1042,"service":"ground"}
```

服务端把键和结果一起记录下来，与购买记录放在同一个事务里。键再次出现时，返回记录的结果。难点大多在细节里。键必须和请求体一起比对，这样客户端的缺陷就不会把旧键贴到新订单上。两份副本同时到达时，需要唯一约束或锁，否则两边都会发现没有记录。保留时间必须超过最长的重试。服务端调用外部承运商时，承运商也需要一个键，因为本地事务管不到在别处发生的购买。

Stripe 的 API 文档给出了这些规则的一个版本。在它的第一版 API 中，请求开始执行后，Stripe 保存首个请求的状态码和响应体，之后再用同一个键就返回同样的回答，包括 `500` 错误。同一个键配上不同的参数会被拒绝，键在至少 24 小时之后可能被清除。[Stripe 幂等请求](https://docs.stripe.com/api/idempotent_requests)

这个键做的事和 1984 年的调用标识一样。区别在于由谁创建，以及记住多久。

### 描述 API

OpenAPI 文档列出 HTTP API 的路径、方法、参数和模式，工具可以据此生成客户端、服务端接口和文档。IDL 给 RPC 带来的东西，HTTP API 由此也能得到大部分。契约有多强，取决于围绕它的流程。从处理函数代码里提取的文档，描述的是服务端今天做了什么。先经过评审、再由构建检查的文档，描述的是服务端被允许做什么。[OpenAPI 3.2.0](https://spec.openapis.org/oas/v3.2.0.html)

## 从头到尾看一次 gRPC 调用

在 gRPC 里，契约先行。物流团队用 protobuf 写出服务定义：

```proto
syntax = "proto3";
package shipping.v1;

service Shipping {
  rpc GetQuote(GetQuoteRequest) returns (Quote) {
    option idempotency_level = NO_SIDE_EFFECTS;
  }
  rpc BuyLabel(BuyLabelRequest) returns (Label);
  rpc WatchParcel(WatchParcelRequest) returns (stream ParcelEvent);
}

message GetQuoteRequest {
  int64 order_id = 1;
  string destination = 2;
  int32 weight_grams = 3;
  bool express = 4;
}
```

编译器和它的插件为每种语言生成消息类、客户端存根和服务端接口。结账服务带着时限调用存根：

```go
ctx, cancel := context.WithTimeout(ctx, 800*time.Millisecond)
defer cancel()
quote, err := shipping.GetQuote(ctx, &pb.GetQuoteRequest{
	OrderId: 1042, Destination: "Oakland", WeightGrams: 1200, Express: true,
})
```

这一行看起来像本地调用，多出来的两部分说明它并非如此。`ctx` 带着截止时间和取消的手段，`err` 可能意味着结果未知。

### 消息在字节层面的样子

protobuf 消息是一串字段。每个字段以标签开头，标签是一个小整数，按 `(field_number << 3) | wire_type` 计算，后面跟着值。整数使用变长编码，每个字节用 7 位存放数据。上面的请求变成 17 个字节：

```text
08 92 08                        field 1, varint: 1042
12 07 4f 61 6b 6c 61 6e 64      field 2, 7 bytes: "Oakland"
18 b0 09                        field 3, varint: 1200
20 01                           field 4, varint: true
```

同样的值用紧凑的 JSON 表示需要 76 个字节，差别主要来自名字。JSON 在每条消息里都发送 `"weight_grams"`，protobuf 只发送数字 3，依靠双方共享模式。一个有四个编号字段的回答（`order_id` 为 1042，`carrier` 为 "ACME"，`price_cents` 为 1899，`eta_days` 为 2）情况类似，14 字节对 66 字节。每秒 20,000 次调用时，两份载荷合计每秒节省约 2.2 MB，这在繁忙的内部路径上有意义，在安静的路径上则看不出来。

比例取决于内容。如果目的地是一个 1,000 字符的字符串，protobuf 需要 1,011 字节，JSON 需要 1,069 字节，因为文本在两者里都是文本。解析的开销往往比大小更重要，而它随语言、库和消息的形状变化，所以要用自己的数据测量。这些大小来自对本文消息的实际编码，用任何 protobuf 库都可以重现。[Protobuf 编码](https://protobuf.dev/programming-guides/encoding/)

### 帧、消息与尾部

gRPC 运行时把一次调用映射到一条 HTTP/2 流。客户端用一个 HEADERS 帧打开这条流：

```text
HEADERS   :method = POST
          :path = /shipping.v1.Shipping/GetQuote
          te = trailers
          content-type = application/grpc+proto
          grpc-timeout = 800m
DATA      00 00 00 00 11 [17 bytes of protobuf]     END_STREAM
```

每次调用都是 `POST`，路径由服务名和方法名组成。DATA 帧携带消息，消息前面有 5 个字节的前缀：1 个字节是压缩标志，4 个字节是长度。之所以需要前缀，是因为 DATA 帧的边界没有含义。一条大消息可以跨越许多帧，一个帧也可以装下几条小消息，接收方要有自己的办法找到每条消息的结尾。[gRPC over HTTP/2](https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md)

服务端在同一条流上回答：

```text
HEADERS   :status = 200
          content-type = application/grpc+proto
DATA      00 00 00 00 0e [14 bytes of protobuf]
HEADERS   grpc-status = 0                           END_STREAM
```

最后这一组头部在响应体之后到达，叫作尾部（trailer）。HTTP 状态必须在响应体的第一个字节之前发出。一条流可能已经送出 900 个包裹事件，然后才丢失数据库连接，可它早就宣布了 `200`。尾部让服务端有地方报告这次调用最终的结局。立即失败的调用可以把所有内容放进单个 HEADERS 帧，规范称之为 Trailers-Only。

`grpc-status` 是一个整数，取自 17 个固定的代码。`OK` 是 0，`INVALID_ARGUMENT` 是 3，`DEADLINE_EXCEEDED` 是 4，`UNAVAILABLE` 是 14。即使调用失败，HTTP 状态也仍是 `200`，其他 HTTP 状态码通常来自中间某个不懂 gRPC 的设备。客户端收到这种没有 `grpc-status` 的响应时，按一张公开的表来转换：`502`、`503`、`504` 和 `429` 变成 `UNAVAILABLE`，`404` 变成 `UNIMPLEMENTED`。[gRPC 状态码](https://github.com/grpc/grpc/blob/master/doc/statuscodes.md) · [HTTP 到 gRPC 的映射](https://github.com/grpc/grpc/blob/master/doc/http-grpc-status-mapping.md)

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/grpc-on-http2-zh.svg" title="查看原图"><img src="/images/field-notes/rpc-rest-and-grpc/grpc-on-http2-zh.svg" width="640" height="1005" loading="lazy" decoding="async" alt="上部：一次调用对应一条 HTTP/2 流。客户端发送带路径和超时的 HEADERS，再发送 DATA，其中是 5 字节前缀和 17 字节消息。服务端发送状态为 200 的 HEADERS、装有回答的 DATA，以及最后一个带 grpc-status 0 的 HEADERS 帧。中部：DATA 帧计入 65,535 字节的流控窗口，HEADERS 帧不计入。左下：三个客户端各用一条连接经过四层均衡器，只能到达十台服务端中的三台。右下：为每次调用选择服务端的均衡器能用上全部十台。" /></a>
  <figcaption>图 3　一次调用就是一条流，它的实际状态最后才到。许多调用共用一条连接，因此均衡了连接并不等于均衡了调用。</figcaption>
</figure>

### 四种调用形态

一条流在每个方向上都能承载任意数量的带前缀消息，所以 gRPC 用同一种帧结构定义了四种调用。

<div class="table-scroll" role="region" aria-label="gRPC 的四种调用类型" tabindex="0">

| 类型 | 客户端发送的消息 | 服务端发送的消息 | 物流中的例子 | 需要尽早想清楚的问题 |
| --- | --- | --- | --- | --- |
| 一元调用 | 一条 | 一条 | 获取报价 | 重复执行是否安全？ |
| 服务端流 | 一条 | 多条 | 关注一个包裹 | 断开之后客户端从哪里继续？ |
| 客户端流 | 多条 | 一条 | 上传扫描枪读数 | 中途断开时，哪些读数已经保存？ |
| 双向流 | 多条 | 多条 | 与分拣机器人的实时会话 | 谁可以停止，两个方向之间的顺序怎样定义？ |

</div>

同一条流内的消息保持顺序。流会一直留在它开始的那台服务端上，部署或连接断开都会让它结束。gRPC 不会重放已经送出过消息的流，所以长时间的流需要游标和日志，做法与[长轮询札记](/field-notes/long-polling/)针对另一种传输的描述相同。gRPC 的性能指南建议，只有当流对应用自身的逻辑有帮助时才使用，因为流开始之后无法重新均衡，调试也更难。[gRPC 性能](https://grpc.io/docs/guides/performance/)

### 流控与流数量上限

HTTP/2 用额度来保护慢的接收方。每条流和每条连接起初都有 65,535 字节的窗口。发送方在 DATA 帧上消耗窗口，接收方读走数据后归还额度。HEADERS 帧不计入。客户端读取包裹事件很慢时，窗口会耗尽，服务端的写入开始等待。这正是设计的目的，前提是服务端代码等待时没有占着锁或数据库游标。[RFC 9113，流控](https://www.rfc-editor.org/rfc/rfc9113.html#name-flow-control)

同一个窗口也限制了远距离传输的速度。在途数据为 65,535 字节、往返 40 毫秒时，不管链路多快，一条流每秒最多传输约 1.6 MB。各个实现会调大窗口，或在运行中自动调整，所以在跨区域传输大消息之前，先检查你用的那一种。

一条连接同时打开的流数也有上限。RFC 9113 建议至少允许 100 条。按利特尔法则，100 个位置、每次调用 20 毫秒，一条连接每秒可以完成 5,000 次调用。如果缓慢的依赖把调用拖到 200 毫秒，上限就降到 500，多出来的调用在发送之前先在客户端里排队。这种等待期间，服务端的仪表盘看不出异常，所以要在客户端测量。

## 截止时间、取消与重试

超时说的是等多久。截止时间是一个时间点，过了它，答案就没有价值了。gRPC 用 `grpc-timeout` 头部发送剩余时间，服务端再调用别的服务时，可以把剩下的部分传下去。Go 和 Java 的库默认传播截止时间，C++ 需要手动开启。客户端没有给出截止时间，服务端就会认为时间是无限的。[gRPC 截止时间](https://grpc.io/docs/guides/deadlines/)

给报价一个 800 毫秒的预算，从第一个服务开始计算：

- 结账服务自身花 50 毫秒，带着 750 毫秒调用物流。
- 物流服务花 120 毫秒，带着 630 毫秒调用计价。
- 计价服务花 80 毫秒，带着 550 毫秒调用承运商适配器。

如果适配器每一百次调用中最慢的那一次要 600 毫秒，那么每一百个报价里至少有一个会超出预算，适配器内部的任何设置都改变不了这一点。要么压缩它上游的工作，要么让产品接受更长的等待，或者接受缺少这家承运商的答案。在有人动手调超时之前，值得先在纸上算一遍。

发送时长而非钟面时间，意味着各台机器不需要同步时钟。代价很小：请求在线路上花的时间没有扣除，所以每一跳的截止时间都比调用方的稍晚一点。

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/deadline-budget-zh.svg" title="查看原图"><img src="/images/field-notes/rpc-rest-and-grpc/deadline-budget-zh.svg" width="640" height="985" loading="lazy" decoding="async" alt="上部：800 毫秒的预算在三次调用中逐步缩小。结账用掉 50，传下 750；物流用掉 120，传下 630；计价用掉 80，把 550 传给承运商适配器。中部：预算用完时，取消信号沿调用链向下传递。检查信号的处理函数会停下，忽略信号的处理函数继续为已经离开的调用方工作。下部：三层各尝试三次，一个请求在最后一个服务上变成 27 次调用；如果只有紧邻故障的那一层重试，则是 3 次。" /></a>
  <figcaption>图 4　预算只会缩小。处理函数愿意听取信号时，取消能省下工作。多层重试则会让工作成倍增加。</figcaption>
</figure>

### 取消只是一个请求

截止时间一过，客户端报告 `DEADLINE_EXCEEDED`，服务端上的调用被取消。库没有办法让你的处理函数停下来。官方文档写明，应用程序有责任结束自己启动的工作，办法是检查调用是否已被取消，并把这个信号传给数据库和其他调用。忽略信号的处理函数会继续占用处理器时间和连接，而读者已经走了。过载时，这些工作会挤掉仍有机会成功的请求。[gRPC 取消](https://grpc.io/docs/guides/cancellation/)

取消也不会撤销任何事情。`DEADLINE_EXCEEDED` 的说明提醒，即使操作已经成功完成，也可能返回这个错误。客户端显示了错误页面之后，标签仍可能存在。下一步应当用幂等键查询这张标签，或者带着同一个键再调用一次。

HTTP API 遇到的是同样的问题，共同的惯例却更少。HTTP/2 客户端可以重置一条流，HTTP/1.1 客户端可以关闭连接，多数服务端框架会报告这两种事件。最接近的标准字段是 RFC 7240 中的 `wait` 偏好，它提示客户端预计等待多久，但没有说怎样把余量传下去。想在 HTTP 服务之间使用截止时间的组织要自己定义头部，并要求每一跳都遵守。[RFC 7240](https://www.rfc-editor.org/rfc/rfc7240.html#section-4.3)

### 重试会成倍增加

故障短暂而且局限在一处时，重试有用。如果原因是过载，重试就是在给正在失败的东西加负载。这种效应随深度累积。三层服务各自最多尝试三次，一个请求在最底层就可能变成 27 次调用。Amazon Builders' Library 的一篇文章举了五层、每层尝试三次的例子，数据库的负载会增加到 243 倍。[超时、重试与带抖动的退避](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)

gRPC 的重试设计包含几条有用的限制。重试策略按方法配置，并指明哪些状态码可以重试。截止时间覆盖全部尝试。延迟按指数增长，并带有随机变化。每个服务端名称有一个令牌计数，失败远多于成功时暂停重试。服务端还可以发送 `grpc-retry-pushback-ms`，推迟或禁止下一次尝试。响应头一旦到达，调用就算已提交，库不会再重试。没有配置策略时，库只重发那些它确知没有任何服务端应用见过的调用。[gRPC 重试设计](https://github.com/grpc/proposal/blob/master/A6-client-retries.md)

选择哪些状态码，等于对方法的性质做出声明。`UNAVAILABLE` 通常表示请求没有执行，而状态码文档仍然提醒，重试非幂等操作并不总是安全。`DEADLINE_EXCEEDED` 几乎没有说明执行情况。gRPC 没有内建的去重机制，它的协议文档写明，除非另有定义，不能假定调用是幂等的。因此 `BuyLabelRequest` 需要一个键字段，正如 HTTP 版本需要一个头部。

不管用什么协议，都要选定一层来重试，通常是离故障最近、又知道重复是否安全的那一层，并给它一个预算，例如正常流量的 10%。

## 连接与负载均衡

HTTP/1.1 连接一次只承载一个交互，所以繁忙的客户端会打开好几条连接，并且经常更换。把连接分配给服务端的均衡器，对这种流量能分得相当均匀。这类均衡叫四层均衡，因为它看见的是 TCP 连接，看不见里面的请求。

HTTP/2 把许多调用放在一条连接上，gRPC 还会让这条连接一直开着。设想三个结账实例和十个物流实例，中间是一个四层均衡器。三条连接最多到达三台服务端，另外七台什么也收不到。再加五台服务端也没有变化，因为没有哪个客户端有理由重连。空闲的连接和繁忙的连接一样，牢牢粘在原来的服务端上，下一次突发流量还是去同一个地方。Kubernetes 博客在 2018 年描述过这种现象，那个服务只有一个 pod 在干活。这种行为来自 HTTP/2 的工作方式，任何风格的 HTTP/2 API 都会遇到。[Kubernetes 上的 gRPC 负载均衡](https://kubernetes.io/blog/2018/11/07/grpc-load-balancing-on-kubernetes-without-tears/)

常见的补救办法有三种。

七层代理终结 HTTP/2，看见每次调用，并为它选一台服务端。客户端保持简单。代理增加了一跳，自身也成了需要规划容量和运维的系统。

客户端可以自己均衡。它通过名字解析得到所有服务端地址，与每台保持一条连接，逐次调用做选择。在 gRPC 里，这由策略决定。默认的 `pick_first` 只用一个地址，不做均衡，`round_robin` 则在所有地址之间轮转。采用这种方法时，地址列表必须保持最新，连接数则是客户端数乘以服务端数：300 个客户端和 100 台服务端就是 30,000 条。控制平面可以通过 xDS 协议下发地址和策略，gRPC 客户端能直接读取。[gRPC 负载均衡](https://github.com/grpc/grpc/blob/master/doc/load-balancing.md)

服务端可以限制连接的寿命。设置 `MAX_CONNECTION_AGE` 之后，它会发送 `GOAWAY`，等已打开的调用完成，客户端再经过均衡器重新连接。gRPC 的设计文档专门为四层均衡器提供了这个选项，并加入 10% 的随机变化。有 600 条连接、上限为 5 分钟时，均衡器每秒大约看到两次重连。分布会慢慢变得均匀，而超过宽限期的流会被切断。[gRPC 服务端连接管理](https://github.com/grpc/proposal/blob/master/A9-server-side-conn-mgt.md)

保活 PING 回答的是另一个问题：对端是否还在。它不会分散负载，发送过于频繁的客户端还会被断开。[Keep-Alive 札记](/field-notes/keep-alive-reuse-probes-and-timeouts/)介绍了 PING 间隔、空闲计时器、gRPC 健康检查和排空，本文不再重复。

## 修改契约

分开部署的两个服务，总会有一段时间运行着不同的版本。契约必须经得起新客户端配旧服务端，也经得起旧客户端配新服务端。

protobuf 靠字段编号做到这一点。读取方遇到不认识的编号就跳过，因为标签说明了值有多长。读取方缺少某个字段时使用默认值。因此在二进制格式里新增字段是安全的，改名则完全不影响字节。

危险的改动是复用编号。假设团队删除了 `int32 weight_grams = 3`，后来又添加了 `int32 insured_cents = 3`。旧客户端发送字节 `18 b0 09`，意思是 1,200 克。新服务端把同样的字节读成 1,200 美分的保价金额。两者都是合法的整数，所以没有解析错误，也没有日志，只有数据库里错误的数字。protobuf 文档列出的后果包括数据损坏和个人信息泄露，并把解析错误称为最好的情况。删除字段时应当始终留下一行 `reserved`，让编译器拒绝复用。[Protobuf 字段编号](https://protobuf.dev/programming-guides/proto3/#consequences)

<div class="table-scroll" role="region" aria-label="模式改动对二进制 protobuf、JSON 和生成代码的影响" tabindex="0">

| 改动 | protobuf 二进制 | 带字段名的 JSON | 生成的代码 |
| --- | --- | --- | --- |
| 新增可选字段 | 旧读取方跳过它 | 读取方忽略未知名字时安全 | 可以编译 |
| 字段改名，编号不变 | 线路上没有变化 | 读取旧名字的一方出错 | 重新生成后调用方出错 |
| 删除字段并保留编号 | 读取方看到默认值 | 要求该字段的读取方出错 | 重新生成后调用方出错 |
| 复用编号表示新含义 | 读错，没有报错 | 不适用，字段由名字标识 | 可以编译 |
| `int32` 改为 `string` | 旧读取方无法读取 | 严格的读取方出错 | 重新生成后调用方出错 |
| 模式不变而含义改变，例如克改成盎司 | 读错，没有报错 | 读错，没有报错 | 可以编译 |

</div>

JSON 的特点正好相反。名字随数据一起传输，一个值不太会被当成别的东西来读，而改名会立刻让读取方出错。把 protobuf 消息以 JSON 形式对外提供的 API，两套约束都要承担。protobuf 自己的 JSON 格式把字段名放上线路，默认不支持未知字段，并把 `int64` 写成字符串，因为许多 JSON 解析器用双精度浮点数保存数字，超过 2⁵³ 就会丢失精度。[ProtoJSON](https://protobuf.dev/programming-guides/json/)

机械的部分可以交给工具检查。`buf breaking` 把模式与较早的版本比较，按选定的级别让构建失败，级别从生成的源代码一直到只看线路格式。OpenAPI 文档也有类似的比较工具。表格最后一行是所有工具都管不到的，它需要一个新的字段名和一位评审者。[Buf 破坏性变更检测](https://buf.build/docs/breaking/)

公开的 HTTP API 通常为无法兼容的改动增加版本。GitHub 用日期命名版本，放在 `X-GitHub-Api-Version` 头部里，新版本出现后，旧版本至少再支持 24 个月。编号不如承诺重要：总得有人把旧行为再运行两年。[GitHub API 版本](https://docs.github.com/en/rest/about-the-rest-api/api-versions)

## 其他值得演练的故障

### 路径上有设备不懂尾部

RFC 9110 指出中间设备可能丢弃尾部，并建议服务端不要把接收方必需的内容放在那里。gRPC 依赖自己的尾部，所以路径上每个代理都必须保留它。只要有一个没有保留，客户端就会收到完整的响应体而没有状态，只好为已经成功的工作报告错误。请求头 `te: trailers` 就是为了暴露这样的代理。

Cloudflare 在 2020 年加入 gRPC 支持时遇到了这个问题。它的内部代理使用 HTTP/1.1，对尾部的支持有限。团队在边缘把每次调用转换成 `grpc-web` 格式，这种格式把尾部移进响应体，然后让它通过已有的处理流程，在联系源站之前再转换回来。这件事说明，要用一次发送数据之后才失败的调用来测试整条路径，包括由别人运维的那些部分。[Road to gRPC](https://blog.cloudflare.com/road-to-grpc/)

### 满屏 200 的仪表盘

只统计 HTTP 状态码的负载均衡器会报告完美的一天，而每次调用返回的都是 `grpc-status: 13`。健康检查和告警有同样的盲区。要从客户端、服务端或能解析 gRPC 的代理采集 gRPC 状态。HTTP API 也会给自己制造这个问题，只要在 `200` 的响应体里放一个错误对象。

### 中途停下的流

一条追踪流在 1,000 个事件中的第 900 个之后断开。客户端手里有 900 个有效事件和一个错误。如果服务端已经完成，状态就会到达，所以没有状态就说明列表不完整。手写的 HTTP 流需要一个作用相同的结束标记，否则读取方可能把截断的响应体当成一个较短的完整结果。两种设计里，客户端都应当从最后处理过的事件继续。

### 超出上限的消息

Go 服务端默认拒绝超过 4 MB 的消息。一个列出全部标签的响应在测试中没有问题，到了某个大客户超过上限的那天就会失败。提高上限只是把故障转移到内存，因为消息在编码和解码时通常要整个放在内存里。可以分页，可以用流，也可以把大对象放进对象存储，只返回引用。[`grpc-go` 服务端默认值](https://github.com/grpc/grpc-go/blob/master/server.go)

### 自我喂养的过载

缓慢的数据库拉高了物流服务的延迟。客户端超时并重试，被放弃的处理函数继续运行，连接上的流用完了，调用在客户端里排队，直到截止时间快到。服务端随后收到的都是来不及完成的请求。如果剩余时间比通常的处理时间还短，就尽早拒绝。队列要短。在内存或线程耗尽之前，返回 `UNAVAILABLE` 或 `503`，并附上等待时间。Google SRE 一书中关于级联故障的章节，把截止时间传播和重试预算作为同一套防线的组成部分来讲。[应对级联故障](https://sre.google/sre-book/addressing-cascading-failures/)

## 从一个服务到全球机群

只有几个服务时，协议的选择对性能影响很小。一种统一的 HTTP 端点风格、一个带超时的客户端库、一条写操作的幂等规则，就能满足大部分需要。在这个规模上，IDL 的主要好处是减少团队之间的误解。

有几十个服务、好几种语言时，手写客户端成了昂贵的部分。生成的代码、统一的截止时间和共享的指标，从这时开始收回搭建成本。构建系统要发布模式，还得有人负责修改模式的规则。

有几百个服务时，连接的行为和负载不均成为主要矛盾。团队会采用网格或客户端均衡，优先选择同一可用区的服务端，并按调用方限制并发。截止时间和重试的集中默认值，比任何单个服务的设置都重要，因为一层的重试会成为另一层的负载。

跨区域时，光速决定了预算。跨越大洋的调用每次往返要 70 毫秒或更久，三次依次进行的调用在做任何工作之前就用掉 200 多毫秒。补救办法是让接口提供更少、更大的操作：一个请求取回一个订单的全部报价。这条建议对资源式 API 和 RPC API 同样适用。到了这个规模，公开的边缘和内部网络通常使用不同的契约，由网关连接起来。

## 生产环境中要看什么

<div class="table-scroll" role="region" aria-label="远程调用需要监控的信号" tabindex="0">

| 信号 | 为什么重要 | 在哪里读取 |
| --- | --- | --- |
| 每秒调用数和每秒尝试数，按方法划分 | 尝试数除以调用数，能看出重试放大 | 客户端。gRPC 中是 `grpc.client.attempt.started` 和调用直方图 |
| 按方法和调用方划分的状态 | 只看 HTTP 状态会漏掉 gRPC 失败 | 客户端和服务端，再加上边缘，因为有些错误服务端看不到 |
| 错过截止时间的调用占比 | 预算不再够用的早期迹象 | 客户端，与服务端耗时对比 |
| 客户端耗时减去服务端耗时 | 网络、等待空闲的流，以及建立连接 | 两端，用追踪关联 |
| 取消之后才完成的工作 | 花在已离开的调用方身上的容量 | 服务端 |
| 消息大小的 p99 和最大值 | 逐渐接近上限，解析变慢 | 两端 |
| 每台服务端的调用数和连接数 | 粘住的连接表现为少数几台过热的服务端 | 服务端 |
| 被流控阻塞的时间 | 读取方太慢或窗口太小 | 发送方 |
| 命中幂等记录的请求 | 实际被吸收的重复请求 | 服务端 |
| 发现和豁免的破坏性变更 | 契约的健康状况 | 构建系统 |

</div>

表中 gRPC 的指标名来自它的 OpenTelemetry 指标，这套指标把应用看到的一次调用与它下面的多次尝试分开。HTTP 客户端也值得照搬这种区分。[gRPC OpenTelemetry 指标](https://grpc.io/docs/guides/opentelemetry-metrics/)

调试的差别比监控更大。任何人都可以用 `curl` 重放一个 HTTP 请求并读懂回答。gRPC 调用需要带着模式的工具，例如 `grpcurl`，它可以从开启了反射（reflection）的服务端获取模式。要决定生产环境是否开放反射，并在第一次事故之前准备好发起测试调用的书面方法。

## 各家组织怎样组合使用

Dropbox 在 2019 年介绍了迁移到 gRPC 的过程。它之前的框架已经在 HTTP/1.1 上传输 protobuf，所以收获更多来自统一的行为，编码的贡献较小。Courier 是它在 gRPC 之上的一层，提供服务身份、追踪和截止时间。服务定义中必须写明截止时间，文章说这修复了一整类一整类的可靠性问题。这个上下文还延伸到 RPC 之外：它的 SQL 代理从查询的注释里读取截止时间，并终止超时的查询。代价是一次漫长的迁移，每个服务都要同时运行两套栈。普遍的经验是，让每次调用都遵守一致的时间规则，比更快的编码器更有价值。[Courier](https://dropbox.tech/infrastructure/courier-dropbox-migration-to-grpc)

LinkedIn 的例子说明，编码和接口风格是两个独立的决定。2023 年它介绍说，在已有的 REST 框架 Rest.li 之下加入了 protobuf 编码，这个框架承载着 50,000 多个端点。每台主机的吞吐量平均提高了 6.25%（响应）和 1.77%（请求），载荷较大的服务延迟最多下降 60%。资源模型保持不变。2024 年，它的工程师介绍了进一步迁移到 gRPC 的计划，动因是流、截止时间，以及对 Java 之外语言的支持。他们通过生成的桥接层让两种协议并行，这样没有团队需要停工。这些平均值有助于校正预期：紧凑的格式在载荷大的地方帮助最大。[Rest.li 中的 Protobuf](https://www.linkedin.com/blog/engineering/infrastructure/linkedin-integrates-protocol-buffers-with-rest-li-for-improved-m) · [LinkedIn 在 QCon London](https://www.infoq.com/news/2024/04/qcon-london-grpc-linkedin)

Google 的公开 API 指南围绕资源设计方法，再用两种方式对外提供。每个 RPC 都带有注解，写明 HTTP 方法和路径，由代理把 JSON 请求转换成 gRPC 调用。接口必须同时适合两者，所以双向流需要为只用普通 HTTP 的客户端另外提供一个方法。一份定义服务两类用户，代价是多一份需要测试的映射。[AIP 127](https://google.aip.dev/127)

GitHub 的 REST API 展示了 HTTP 语义在边缘带来的回报。客户端发送手里的实体标签，经过授权的请求如果得到 `304`，就不计入主要的速率限额。提供方省下了工作，客户端省下了额度，任何 HTTP 库都能参与。[GitHub API 最佳实践](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)

这些都是公司自己的叙述，收益来自各自特定的起点。它们能支持一种规律，但预测不了你的数字。

## 近年的进展

<div class="table-scroll" role="region" aria-label="近年的进展及其成熟度" tabindex="0">

| 进展 | 时间 | 成熟度 | 它改变了什么 |
| --- | --- | --- | --- |
| Envoy 与 `grpc-gateway` 的 JSON 转码 | `grpc-gateway` 始于 2015 年 | 成熟 | 一份模式，两种客户端风格 |
| 在构建中检查模式兼容性 | Buf 在 2022 年发布 1.0 | 成熟 | 在发布前发现机械性的破坏 |
| Connect 协议 | 2024 年进入 CNCF 沙箱 | 新兴 | 不需要尾部的一元 RPC，可以用 `curl` 调用 |
| HTTP/3 上的 gRPC | 设计于 2021 年合并，2025 年在边缘试用 | 新兴 | 丢包和网络切换的影响变小 |
| HTTP QUERY 方法 | RFC 10008，2026 年 6 月 | 新标准 | 带请求体、安全且可重复的读取 |
| `Idempotency-Key` 头部 | 互联网草案，2026 年 11 月 | 做法成熟，标准未完成 | 让常用的头部有共同的含义 |
| 从浏览器发起双向流 | Connect 的 WebSocket 选项，2026 年 12 月 | 实验性 | 填补 `fetch` 留下的空缺 |

</div>

### 浏览器仍是另一类客户端

浏览器代码无法产生 gRPC 协议，因为没有哪个浏览器 API 能对 HTTP/2 的帧和尾部提供足够的控制。gRPC 博客在 2019 年解释过这一点，各种适配协议至今仍因此存在。`grpc-web` 把尾部移进响应体，由 Envoy 这样的代理或支持它的服务端来转换。官方客户端支持一元调用和服务端流，它的流式计划写明，不打算通过 `fetch` 支持客户端流。Chrome 的文档说明了底层的限制：流式请求体是半双工的，请求发送完之前拿不到响应。[浏览器中的 gRPC](https://grpc.io/blog/state-of-grpc-web/) · [Web 上 gRPC 的流式计划](https://github.com/grpc/grpc-web/blob/master/doc/streaming-roadmap.md) · [Chrome 流式请求](https://developer.chrome.com/docs/capabilities/web-apis/fetch-streaming-requests)

Connect 走了另一条路。一元调用就是一个普通的 POST，请求体是 protobuf 或 JSON，返回普通的 HTTP 状态，没有尾部。标记为没有副作用的方法可以用 GET，浏览器和边缘缓存因此能派上用场。它的库还能用同一组处理函数支持 gRPC 和 `grpc-web`。这个项目在 2024 年进入 CNCF 沙箱。2026 年 12 月，它的 Go 库 2.2.0 版加入了可选的 WebSocket 模式，用于 `fetch` 承载不了的流形态，所以这项功能还没有经过多少生产时间的检验。我找到了 Connect 的规范和发布说明，没有找到关于大规模部署的独立研究，请用自己的流量来评估。[Connect 协议](https://connectrpc.com/docs/protocol/) · [CNCF 上的 Connect](https://www.cncf.io/projects/connect-rpc/) · [`connect-go` 发布记录](https://github.com/connectrpc/connect-go/releases)

### HTTP/3 上的 gRPC

HTTP/3 运行在 QUIC 之上，丢失一个数据包只会延误它所承载的那些流。相应的 gRPC 设计文档在 2021 年合并，列出的实现是 `grpc-dotnet`。消息格式没有变化。在 gRPConf 2025 上，Cloudflare 介绍说它的网络可以通过一个需要主动开启的开关接受 HTTP/3 上的 gRPC，在一次小规模实验室测试中握手更快，并展示了与 Uber 合作试用的结果。同一场演讲也提到，QUIC 达到同样的吞吐量可能需要更多处理器时间。收益更可能出现在移动网络和丢包较多的网络上。在很少丢包的数据中心内部，HTTP/2 仍是文档中的默认选择。我没有找到官方声明说所有语言的 gRPC 都有同等支持。[gRPC over HTTP/3 设计](https://github.com/grpc/proposal/blob/master/G2-http3-protocol.md) · [Cloudflare 在 gRPConf 2025](https://hosted-files.sched.co/grpcconf2025/85/Bringing%20HTTP_3%20to%20gRPC%20at%20Cloudflare%20scale.pdf)

### HTTP 有了带请求体的安全方法

复杂的读取在 HTTP 里一直很别扭。URL 里放不下的过滤条件只能用 `POST` 发送，这样所有中间设备都看不出它是读取。2026 年 6 月发布的 RFC 10008 定义了 `QUERY`：一种安全且幂等的方法，由请求体描述查询，并规定了怎样缓存响应。通用客户端可以在失败后重发它。依赖它之前，请逐一确认缓存、网关和框架是否支持。[RFC 10008](https://www.rfc-editor.org/rfc/rfc10008.html)

`Idempotency-Key` 头部在同一个组织里推进得慢一些。2026 年 11 月的草案建议，同一个键配上不同的请求体时返回 `422`，首个请求仍在执行时返回 `409`。这些规则现在就是可靠的做法，草案本身仍可能改动。[幂等键草案](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)

这些进展让两个家族越来越像。RPC 系统有了可缓存的 GET 调用和普通的 HTTP 错误，HTTP API 有了更强的模式和可重复的复杂读取。未知的结果、不断缩小的截止时间、含义改变的代价，都没有因此改变。

## 为一个边界做选择

一个组织不需要唯一的答案。每个边界都有自己的客户端、网络和负责人。

<div class="table-scroll" role="region" aria-label="通用 RPC、常见 HTTP API 与 gRPC 在不同约束下的行为" tabindex="0">

| 约束 | 通用 RPC | 常见的 HTTP 或 REST API | gRPC |
| --- | --- | --- | --- |
| 缓存 | 取决于系统。调用很少告诉缓存什么可以保存 | GET 响应带有新鲜度和验证器，浏览器、代理和边缘缓存都能理解 | 每次调用都是 POST，标准 HTTP 缓存不会复用响应。缓存由应用自己做 |
| 浏览器 | 需要浏览器能发送的协议 | 原生支持，遵循普通的跨源规则 | 需要 `grpc-web`、Connect 或转码。客户端流和双向流受限 |
| 流 | 有的系统提供，有的只有一个回答 | 响应流和 Server-Sent Events。双向流量通常改用 WebSocket | 四种调用类型，单条流带流控 |
| 契约演化 | 由它的 IDL 决定，没有 IDL 时靠惯例 | 线路上是名字。强制执行 OpenAPI 时有帮助 | 线路上是编号。新增安全，复用编号会无声地读错 |
| 负载均衡 | 跟随底层传输 | HTTP/1.1 上按连接均衡即可。HTTP/2 上需要按请求均衡 | 需要在代理或客户端按调用均衡，或限制连接寿命 |
| 调试 | 需要该系统自己的工具 | `curl`、浏览器工具和可读的日志 | 需要模式和 `grpcurl` 之类的工具 |
| 部分失败 | 从精确的规则到一个光秃秃的异常都有 | 方法语义说明哪些可以重复。截止时间靠本地惯例 | 截止时间、取消和状态都在协议里。去重留给应用 |

</div>

当你控制不了客户端时，HTTP API 适合这个边界。合作方、浏览器、脚本和将来的用户都能发送 GET，缓存可以替你回答。它也适合读取多、修改少的数据，以及网关、安全过滤和日志已经能理解 HTTP 的团队。

当两端属于同一个组织、调用频繁而短小、涉及好几种语言，或者交互本身是流时，带 IDL 的 RPC 系统适合这个边界。gRPC 是常见的候选，因为截止时间、状态码和生成的客户端是成套提供的。它需要全程支持 HTTP/2 的路径、按调用的均衡，以及能分发模式的构建系统。如果缺少这些，最初几个月就会花在补齐它们上。

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/boundary-choice-zh.svg" title="查看原图"><img src="/images/field-notes/rpc-rest-and-grpc/boundary-choice-zh.svg" width="640" height="965" loading="lazy" decoding="async" alt="上部：四个相互竞争的目标，分别是由共享缓存和浏览器回答、双向的流、严格的模式与生成的客户端，以及人能用 curl 发起的调用。圆点表示 HTTP API、Connect 和 gRPC 对每个目标的支持程度。下部：一种典型布局。浏览器和合作方通过 HTTP API 到达网关，网关转换为内部服务之间的 gRPC，缓慢的任务经由队列离开。说明文字建议为每个边界单独选定第一目标。" /></a>
  <figcaption>图 5　四个目标在同一个边界上竞争。有了网关，公开的边缘和内部网络可以给它们排出不同的次序。</figcaption>
</figure>

常见的安排是两者都用。公开的一侧是围绕资源设计的 HTTP API。网关检查身份并做转换，内部服务使用 gRPC。Envoy 可以根据模式中的注解完成转换，`grpc-gateway` 则生成一个做同样事情的代理。转换处会有接缝。Envoy 把服务端流表示成一个 JSON 数组，错误详情需要映射，而且只要有人修改内部消息，公开的契约就会跟着改变。一旦有了外部客户端，就要把公开的消息和内部的消息分开。[Envoy JSON 转码器](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/grpc_json_transcoder_filter)

调用本身也可能是错误的形态。如果调用方不需要答案就能继续，队列可以解除两个服务的共同命运，并把未知的结果变成一条会再次投递的消息。如果浏览器只是接收更新，[Server-Sent Events](/field-notes/server-sent-events/) 不需要模式编译器。如果双方不停地对话，[WebSocket 札记](/field-notes/websocket/)介绍了那种通道，以及它留给你处理的消息格式和恢复问题。

## 权衡

统一接口用专用性换来广泛的适用面。任何缓存或代理都能参与，而那些看起来不像读取或替换资源的操作，必须想办法表达成资源。“取消这张标签并退款”要么变成一个记录取消的新资源，要么变成旧资源上的自定义动作。两种都可行，也都需要惯例。

模式用自由换来提早发现错误。本来会在生产环境中暴露的错误，在构建时就暴露了。相应地，每次改动都要经过编译器、生成代码的发布和一位负责人。对同一个仓库里的两个服务，这是额外负担；对五种语言的四十个客户端，它比其他办法便宜。

二进制编码用可读性换来更小的体积和更低的解析开销。数字字段多的小消息收益大，长字符串收益小，如果大部分延迟花在数据库查询上，收益接近于零。一次调用耗时 40 毫秒，其中编码占 0.3 毫秒，那么把编码完全去掉也省不到 1%。

多路复用用共同命运换来更少的连接。一条连接节省了握手和内存，也把许多调用集中到一台服务端、一个拥塞窗口和一次丢包上。[HTTP 版本札记](/field-notes/http-versions-https-and-tls/)解释了最后这种影响。

尾延迟更多来自这些选择，协议叫什么名字影响不大。粘住的连接造成的过热服务端、等待空闲流的调用、超时之后的重试，每一项给 p99 增加的时间都远远超过两种编码之间的差别。

## 常见误解

“REST 就是 HTTP 上的 JSON。” REST 是一种有具体约束的风格，JSON 只是可能的表述之一。一个 API 可以使用 JSON 和 HTTP，形态上仍是 RPC，而这常常是合理的设计。

“gRPC 快是因为它是二进制的。” 紧凑的消息有帮助。连接复用、多路复用和生成的解析器也有贡献，而且 HTTP API 同样可以使用 HTTP/2 和 protobuf，LinkedIn 就是这样做的。先测量时间花在哪里。

“RPC 让远程调用和本地调用一样。” 语法可以一样。延迟、版本不一致和未知的结果仍然存在，最早的 RPC 论文就这样说过。

“超时意味着失败了。” 超时意味着调用方不再等待。标签可能已经买了。

“PUT 总是可以安全重试。” 单独看，重复一次 PUT 是无害的。如果中间有另一个客户端写入过，迟到的重复请求会覆盖更新的值。带实体标签的 `If-Match` 条件可以防止这种情况。

“protobuf 模式总是向后兼容。” 这种格式让兼容的改动变得容易。复用的编号和改变的含义能通过所有解析器。

“gRPC 自带负载均衡，所以不用管。” 机制是自带的。默认策略把每次调用都发往同一个地址。

## 设计经验

给每次远程调用一个截止时间，并从用户能等多久来推算。例外是本来就要一直打开的流，它需要的是发现对端停滞的规则。

为每个方法确定它是安全的、幂等的，还是两者都不是，并写进契约。给第三类方法配上来自客户端的键。重复了也无害的方法可以省掉键。

只在一层重试，要有预算，并且只针对你列明的方法和错误。

优先选择对应用户任务的操作，其次才是对应数据表一行的操作。跨网络的十次小调用很少能胜过一次大调用。也要留意相反的错误，也就是一个响应不断膨胀，为所有人装下所有东西。

为每个删除的 protobuf 字段保留编号和名字。在第二个客户端出现之前就把兼容性检查放进构建，因为事后补上这条规则要花更长时间。

用实际的路径测试。让一次失败的调用、一条长时间的流和一条大消息，穿过生产流量经过的每个代理。

从团队已经在运维的协议开始。引入新协议，应当是为了解决一个你能用数字或事故描述的问题。

## 高级和 Staff 工程师怎样思考

刚接触这个话题的工程师会比较语法和基准测试图表。有了经验之后，注意力会转向两个负责方在几年之间会发生什么。

他们会问状态在哪里。如果一次调用会创建某样东西，就要有一个服务持有记录，由它决定这件事是否发生过。这份记录加上客户端的键，让调用可以恢复。没有这种记录的设计，在超时之后给不出正确的答案。

他们会问失败边界在哪里。同步调用把两个服务的可用性绑在一起。如果结账需要四个可用性各为 99.9% 的服务，而且它们独立失败，结账最多只能达到约 99.6%。其中一些调用可以改成可选的、缓存的或异步的，这种改动通常比换一个协议更有帮助。

他们会问契约由谁拥有。许多团队共用的接口，需要一个能拒绝改动的人、一个发布模式的地方，以及旧版本的退役日期。工具创造不出这种权限。

他们会问浏览器现在或将来是不是客户端。这个答案同时影响认证、流、缓存和调试，等接口定型之后才发现，代价很高。

他们会问扩容单位和影响范围。调用在长连接上多路复用时，单位是一台服务端加上附着在它上面的一组客户端。它失败时，所有这些调用会一起失败、一起重连，所以重连需要随机延迟。

他们还会问迁移是否值得。Dropbox 和 LinkedIn 为了不停工，长时间同时运行两种协议。收益应当能覆盖那段时间。给现有的 HTTP 服务加上截止时间和幂等键，可能用少得多的力气就得到大部分可靠性，而且无论最后怎么选，这一步都值得先做。

## 一个心智模型

把一次远程调用想成一封请人办事的信，由一家有时会在来回任一方向上丢信的邮局寄送。RPC 规定信里写的是一个动作。REST 规定信里写的是一件东西，并使用一小组每个分拣处都看得懂的动词。gRPC 提供印好的表格、带有效期的邮票，以及附在最后的回执。

有四个问题对它们都适用。没有回音时，调用方知道什么？还剩多少时间，还有谁知道？中间有谁必须理解这条消息？哪些改动一方可以自己做，不必询问另一方？

## 可以带走的内容

RPC、REST 和 gRPC 回答的是不同层面的问题，所以一个系统可以采用资源式设计，在服务之间使用 RPC，并在任意一种之下使用 protobuf。网络给每次远程调用增加了成功和失败之外的第三种结果，只有幂等的操作或被记住的键才能化解它。HTTP 语义让路径上的陌生设备也能缓存、重新验证和重发读取。gRPC 把截止时间、状态、流和生成的代码装进一个包里，相应地要求路径保留尾部、按调用均衡，并谨慎对待字段编号。选择属于每个边界自己，起点是客户端是谁，以及答案始终没有到达时必须发生什么。

## 延伸阅读

- [Implementing Remote Procedure Calls](https://dl.acm.org/doi/10.1145/2080.357392)，Birrell 与 Nelson，1984 年，用一套可运行的系统解释了存根、绑定和调用标识，并准确说明了失败的调用意味着什么。
- [A Note on Distributed Computing](https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf)，Waldo 等人，1994 年，论证部分失败无法隐藏在本地接口之后。
- [RFC 707](https://www.rfc-editor.org/rfc/rfc707.html) 展示了 1976 年把过程调用模型用于网络的提议，并且已经列出它的局限。
- [Architectural Styles and the Design of Network-based Software Architectures](https://ics.uci.edu/~fielding/pubs/dissertation/top.htm) 是 Fielding 的博士论文，第 5 章和第 6 章定义了 REST，并说明它与 RPC 的区别。
- [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) 定义了 HTTP API 所依赖的方法、状态码、验证器和重试规则。
- [gRPC over HTTP/2](https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md) 是线路规范，篇幅很短，可以对照抓包一口气读完。
- [gRPC 重试设计](https://github.com/grpc/proposal/blob/master/A6-client-retries.md) 逐一分析了什么时候可以重发调用，包括已提交的调用、对冲请求和服务端推回。
- [Protobuf 语言指南](https://protobuf.dev/programming-guides/proto3/) 列出了哪些模式改动在线路上安全，哪些会损坏数据。
- [超时、重试与带抖动的退避](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) 给出了选择时限的实用方法，并说明重试怎样逐层成倍增加。
- [Courier](https://dropbox.tech/infrastructure/courier-dropbox-migration-to-grpc) 记录了一家公司在 gRPC 周围补充了什么，以及怎样在不停工的情况下迁移。
- [Connect 协议](https://connectrpc.com/docs/protocol/) 是一个易读的例子，展示怎样设计 RPC 才能适应普通的 HTTP 工具和浏览器。
- [RFC 10008](https://www.rfc-editor.org/rfc/rfc10008.html) 定义了 QUERY 方法，并用一张表把它与 GET 和 POST 作比较。
