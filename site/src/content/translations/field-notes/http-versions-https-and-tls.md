---
title: "HTTP 如何工作 从 HTTP/1.1 到 HTTP/3"
description: "用同一个库存请求理解 HTTP 消息、TLS 1.3 握手、TCP 和 QUIC，分析建连、丢包和故障如何影响各段链路。"
lang: zh-CN
socialTitle: "HTTP、HTTPS 与 TLS"
socialDescription: "看同一个请求如何经 HTTP/1.1、HTTP/2 和 HTTP/3 送达。"
draft: false
---

网上商店通过同一条连接发送一张大商品图和一条很小的库存响应。服务器先查完了库存，浏览器却还在转圈。如果用的是 HTTP/1.1，库存响应可能在排队，等前一个响应发完。如果用的是 HTTP/2，一个丢失的 TCP 报文段可能会拖住两个响应。如果用的是 HTTP/3，只要库存响应的数据已经到齐，连接也还有能力传送它，浏览器就可以先收到库存结果，图片流则继续等待补齐缺失的字节。

三个版本可以使用相同的库存接口地址、请求方法和响应内容。差别在于消息怎样分帧、链路怎样加密，以及不同请求共享哪些资源。搞清楚这些区别，就能判断升级协议可以省掉哪段等待，哪些耗时需要到别处解决。

## 一次 HTTP 请求表达什么

超文本传输协议（HTTP）定义了客户端与服务器交互的共同语言。请求方法说明想执行什么操作，目标指明要操作哪个资源，请求首部可以带上可接受的数据格式或缓存条件。响应通过状态码报告结果，也可以在响应体中带上资源的表示。网关转发请求时可以理解这些信息。每个请求都能独立表达意图，应用仍可以维护登录会话、购物车等状态。[RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-1.3)

下面是用 HTTP/1.1 的文本格式查询商品 42 的库存。

```http
GET /inventory/42 HTTP/1.1
Host: shop.example
Accept: application/json
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 18

{"available":true}
```

如果发送时末尾没有换行，这个响应体是 18 字节。同样的交换用 HTTP/2 或 HTTP/3 表达时，会使用 `:method`、`:path`、`:authority` 和 `:status` 等字段。发送方把这些字段编码到帧中，响应体另用数据帧传输。中间代理可以在这些格式之间转换，同时保留请求和响应的含义。[HTTP/2 消息格式](https://www.rfc-editor.org/rfc/rfc9113.html#section-8)、[HTTP/3 消息格式](https://www.rfc-editor.org/rfc/rfc9114.html#section-4)

```mermaid
flowchart TB
    H["同一个 HTTP 请求"]
    H --> A["HTTP/1.1"]
    H --> B["HTTP/2"]
    H --> C["HTTP/3"]
    A --> D["TCP 承载 TLS"]
    B --> D
    C --> E["UDP 承载 QUIC"]
    E --- F["QUIC 集成 TLS 1.3"]
```

*图 1。同一个请求可以用三种方式到达 HTTPS 源站，每一代 HTTP 都有自己的线上编码格式。*

## HTTP/1.1 逐个处理交换的代价

一个简单的客户端可以建立连接、发送请求、读完响应，然后关闭连接。这种做法容易管理资源，但每次请求都得等连接建好。对 HTTPS 服务来说，新连接还会重复做密码学计算。HTTP/1.1 通常保持连接打开，供后续请求复用。复用的前提是双方都知道上一条消息在哪里结束。消息体长度已知时，可以用合法的 `Content-Length` 标明长度。长度起初未知时，可以用分块编码。如果响应只能靠关闭连接来标明结束，这条连接也就无法复用了。[RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-6)

简单的连接池可以把一条连接借给一次尚未完成的请求和响应。HTTP/1.1 也定义了流水线，允许客户端在前一个响应到达之前继续发送请求，但服务器仍需按请求顺序发回响应。第一个响应慢，后面的处理程序即使已经完成，也要等它发完。多开几条连接可以让并发请求分开排队，代价是更多握手、套接字、缓冲区，以及独立的拥塞控制状态。对并发量适中的简单源站，复用几条连接就可能够用。[RFC 9112 关于持久连接和流水线的规定](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.3)

如果客户端放弃读取一条 HTTP/1.1 响应，应按客户端库的规则读完剩余字节或关闭连接，再决定是否复用。否则，下一次解析器准备读取状态行的位置，可能还留着上次响应体的字节。这个例子也说明，代理和源站必须对消息边界采用兼容的解析规则。连接池和空闲超时可参见[连接复用、探测与超时](/field-notes/keep-alive-reuse-probes-and-timeouts/)。

## HTTPS 与 TLS 1.3 握手

安全超文本传输协议（HTTPS）保护通信端点之间的 HTTP 流量。传输层安全协议（TLS）负责加密、检测篡改，通常还让客户端验证服务器身份。使用双向 TLS 时，也可以要求客户端出示证书。浏览器仍然可以通过有效的加密连接访问一个它无权使用的接口。应用是否允许操作，需要服务单独判断。代理终止 TLS 时，可以读取 HTTP 消息，也可以再与源站建立一条独立的加密连接。每个终止点都划出一条信任边界。[HTTPS 的定义](https://www.rfc-editor.org/rfc/rfc9110.html#section-4.2.2)、[TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html)

一次典型的完整握手运行在传输控制协议（TCP）之上。客户端发出 `ClientHello`，带上支持的参数和一份临时密钥的公开值。服务器名称指示（SNI）帮助选择虚拟主机和证书。应用层协议协商（ALPN）让双方选出 `h2` 或 `http/1.1` 等应用协议。服务器用 `ServerHello` 返回自己的公开值。至此，双方各自用临时私钥和对方的公开值，算出用于握手的密钥。[TLS 1.3 握手](https://www.rfc-editor.org/rfc/rfc8446.html#section-2)、[ALPN](https://www.rfc-editor.org/rfc/rfc7301.html)

随后，服务器加密发送其余握手消息。这几条消息可以连续发送，中间无须等客户端回应。客户端凭本地信任库核验证书链，也会核对证书是否与请求的服务器名称匹配。服务器用证书私钥对握手记录签名，通过 `CertificateVerify` 证明它持有该私钥。`Finished` 用握手派生出的秘密校验握手记录。客户端验证这些消息后，先发出自己的 `Finished`，随后才发送第一个普通请求。证书私钥用于认证过程中的签名，应用数据由为这条连接派生出的对称密钥保护。[RFC 8446 的认证消息](https://www.rfc-editor.org/rfc/rfc8446.html#section-4.4)

```mermaid
sequenceDiagram
    participant C as 客户端
    participant S as 服务器
    Note over C,S: TCP 连接已建立
    C->>S: ClientHello 和密钥公开值
    S->>C: ServerHello 和密钥公开值
    S->>C: 加密扩展、证书、签名证明、Finished
    Note over C: 验证服务器身份与握手记录
    C->>S: Finished，随后发送加密 HTTP 请求
    S-->>C: 加密 HTTP 响应
```

*图 2。一次带服务器认证的完整 TLS 1.3 握手。来自服务器的两个箭头通常属于同一轮连续发送。*

后续新建连接时，客户端可以用会话票据及上次连接派生出的共享秘密恢复会话。会话恢复和早期数据是两个选项。启用零往返（0-RTT）早期数据后，客户端第一轮就可以发出一些应用数据。服务器可以拒收这些数据，TLS 本身也无法为它们提供与普通应用数据相同的防重放保护。哪些请求可以提前发，应由应用明确规定。没有实质副作用的库存查询可能满足条件，创建订单则应等握手完成。HTTP 定义了 `425 Too Early`，服务器可以用它延后处理，等客户端退出早期数据阶段后再重发。[TLS 重放问题](https://www.rfc-editor.org/rfc/rfc8446.html#section-8)、[RFC 8470](https://www.rfc-editor.org/rfc/rfc8470.html)

## HTTP/2 在一条 TCP 连接上交错传输

HTTP/2 把消息拆成二进制帧，用流来标识一次交换。多个流的帧可以在同一条连接上交替发送。浏览器可以在图片响应 A 传输期间接收库存响应 B。首部压缩使用 HPACK，它可以用索引表示常见字段，也能记住之前发送过的字段。编码器和解码器在连接内维护配对的压缩状态。接收方分别在单流和连接两个层次上授予数据流控额度，前者限制单次交换可以继续发送多少数据，后者限制整条连接可在共享窗口内发送多少数据。[HTTP/2 流与流控](https://www.rfc-editor.org/rfc/rfc9113.html#section-5)、[HPACK](https://www.rfc-editor.org/rfc/rfc7541.html)

TCP 向应用交付的是一条有序字节流。假如装着 A 的部分字节的报文段丢了，后到的 B 可能已经在接收端的 TCP 缓冲区里。TCP 要等缺口补齐，才能把后面的字节交给 HTTP/2。HTTP/2 解除了 HTTP/1.1 流水线对响应顺序的限制。这里仍然需要等待，是因为两个响应共用一条要求按序交付的传输层字节流。这叫传输层队头阻塞。[HTTP/2 的设计](https://www.rfc-editor.org/rfc/rfc9113.html#section-1)

即使网络稳定，并发流也有限额。假设对端允许 100 条并发流，而且都在使用，新请求就要等一个空位，或等另一条连接。连接池可以开几条 HTTP/2 连接，以减少排队并限制单个套接字故障波及的请求数。与此同时，系统要维护更多连接状态，各条连接的拥塞控制也会分别争用链路资源。应按实际并发量比较池内等待、建连与关闭的频率，以及故障影响。[HTTP/2 并发流限制](https://www.rfc-editor.org/rfc/rfc9113.html#section-5.1.2)

## HTTP/3 在传输层提供独立的流

HTTP/3 运行在 QUIC 之上。QUIC 通过用户数据报协议（UDP）发送数据，通过记录包编号做确认和丢包检测。需要补发流数据时，QUIC 会用新的包编号发送，数据在流中的原有偏移量保持不变。每条流有自己的字节偏移量。接收方等 A 补齐时，可以先交付 B 已经连续到达的字节。一个 QUIC 数据包也可承载多条流的数据，丢包仍可能同时影响包里的几条流。整条连接还有共享的流控和拥塞预算。流量控制保护接收方的缓冲区，拥塞控制限制发送方给链路带来的负担。丢包可能降低连接上所有流的发送能力。[QUIC 传输规范](https://www.rfc-editor.org/rfc/rfc9000.html)、[QUIC 丢包恢复](https://www.rfc-editor.org/rfc/rfc9002.html)、[HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html)

```mermaid
flowchart TB
    subgraph T["HTTP/2 经 TCP"]
        T1["A 的部分字节丢失"] --> T2["共享有序字节流"]
        T2 --> T3["A 和后到的 B 字节一起等"]
    end
    subgraph Q["HTTP/3 经 QUIC"]
        Q1["A 的部分字节丢失"] --> Q2["流 A 等待"]
        Q3["B 的字节到达"] --> Q4["流 B 可以继续"]
    end
```

*图 3。同一次丢包对库存响应 B 的影响不同。图中的 QUIC 数据包只承载了 A 的字节。*

HTTP/3 用 QPACK 压缩首部。请求流可能先到，而它引用的新词条还在编码器流上。即使请求流的字节到齐了，解码首部也得等词条。编码器可以直接发送字段值，或引用已确认到达的词条，以避免这项依赖。协议也限制了最多有多少条流可以因此被阻塞。压缩节省了字节，同时可能增加等待。[RFC 9204 关于流阻塞的规定](https://www.rfc-editor.org/rfc/rfc9204.html#section-2.1.2)

QUIC 把 TLS 1.3 握手并入建连过程。它用 TLS 完成认证和密钥协商，再用派生的密钥保护 QUIC 数据包。连接标识符帮助端点在客户端地址或端口变化后认出原来的连接，比如手机从无线局域网切换到蜂窝网络。必要时，端点会验证新路径，并根据新路径的传输能力调整发送。迁移要求对端仍保有连接状态，新路径也确实可达。对代理集群来说，还要能把数据包交给持有该连接状态的端点。[QUIC 中的 TLS](https://www.rfc-editor.org/rfc/rfc9001.html)、[QUIC 连接迁移](https://www.rfc-editor.org/rfc/rfc9000.html#section-9)

## 建连能省下多少时间

假设一次网络往返（RTT）需要 80 毫秒，客户端已知道地址，会话未恢复，网络没有丢包，服务器可以立即响应。从客户端第一次发包开始计时。下表假设客户端已经知道一个可用的 HTTP/3 端点，忽略域名解析、调度和服务端处理时间。

<div class="table-scroll" role="region" aria-label="不同 HTTPS 连接的建连耗时示例" tabindex="0">

| 连接 | 第一个请求大约何时能发出 | 响应首字节大约何时到达 |
| --- | --- | --- |
| 新建 TCP，再进行 TLS 1.3 握手 | 2 次往返，160 毫秒 | 3 次往返，240 毫秒 |
| 新建 QUIC，集成 TLS 1.3 握手 | 1 次往返，80 毫秒 | 2 次往返，160 毫秒 |
| 连接已建好，可以使用 | 立即 | 1 次往返，80 毫秒 |

</div>

TCP 先建立传输状态，TLS 再花一次往返，然后才能发出第一个普通请求。QUIC 可以一起做完两件事。连接已建好时，两者都可直接发送请求，之后仍可能因丢包或调度而表现不同。QUIC Retry、服务器要求更换密钥公开值、丢包或等待回退路径，都可能增加耗时。服务器向尚未验证的客户端地址发送的数据量，还受到三倍接收字节数的限制。如果证书消息较大，握手耗时就可能受这项预算影响。[QUIC 地址验证](https://www.rfc-editor.org/rfc/rfc9000.html#section-8)、[TLS HelloRetryRequest](https://www.rfc-editor.org/rfc/rfc8446.html#section-4.1.4)

## 公网边缘和源站可以选不同的协议

只有受控客户端的小服务，可以从 HTTPS 和少量 HTTP/1.1 连接开始。流量增大后，公网边缘可以承担客户端建连，直接返回缓存命中的响应。代理需要并发访问繁忙源站时，可以考虑在回源链路上使用 HTTP/2。用户到公网边缘是否启用 HTTP/3 是另一个选择，这一段更容易遇到移动网络切换、丢包和网络兼容问题。在全球部署中，缩短用户到区域边缘的往返时间，可能比更换一段内部链路的协议更有效。应在产生延迟的那一段测量和比较。

```mermaid
flowchart LR
    C["浏览器"] -->|"HTTP/3 经 QUIC"| E["边缘代理"]
    E -->|"未命中，经 HTTP/2 回源"| O["源站"]
    E -->|"命中缓存"| K["边缘缓存"]
```

*图 4。边缘代理终止 TLS 的示例。缓存命中时由边缘返回，回源时另用一条连接，并单独选择协议。*

Amazon CloudFront 把这两段放在不同的配置里。运营方可以给访问者提供 HTTP/3。自定义源站和虚拟私有云源站默认使用 HTTP/1.1。满足条件的 HTTPS 源站可以协商 HTTP/2，源站不支持时，CloudFront 可以用 HTTP/1.1。这样可以改善较慢的用户接入链路，源站则按自己的条件升级。[CloudFront 访问者设置](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesGeneral.html)、[CloudFront 源站设置](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesOrigin.html)

估算容量时，连接和进行中的请求都要算。假设流量稳定在每秒 12,000 个请求，每条连接平均完成 120 个请求。忽略建连失败，每秒大约需要新建 100 条连接。连接平均存活 60 秒，就约有 6,000 条活跃连接。如果在同一个统计边界内，已经接纳的请求平均停留 100 毫秒，那么同时进行的请求约有 1,200 个。这两笔算的都是稳定系统中的利特尔定律。套接字还有余量时，系统仍可能用满流槽位、缓冲区或工作线程，也可能在上游队列排满。[TCP 的连接成本](/field-notes/tcp-connection-costs/)一文有更完整的预算示例。

## 故障与恢复

<div class="table-scroll" role="region" aria-label="HTTP 故障场景和处理方法" tabindex="0">

| 表现 | 可能的故障 | 处理方法 |
| --- | --- | --- |
| 某些网络发起 HTTP/3 后一直等 | 防火墙或路径丢弃了 UDP，或者发布的替代端点已失效。 | 保留可用的 TCP 上的 HTTPS。测量回退耗时，回滚时停止发布不可达的端点。 |
| 空闲一段时间后的第一条请求失败 | 对端或中间设备在连接池闲置期间关闭了连接。 | 协调空闲时限，丢弃坏连接。重试要看操作本身及剩余期限。 |
| 请求到达源站之后超时 | 响应丢了或源站处理较慢，原操作可能已经完成。 | 用共同的截止时间和重试预算约束各层。可重试的写入应由服务保存操作标识和相应结果。 |
| 一个慢下载拖累旁边的请求 | 它占用了缓冲区、并发流槽位或连接额度，链路也可能拥塞。 | 限制缓冲和并发流，取消已放弃的工作。测量表明确实有影响时，再隔离不同负载。 |
| 证书轮换时新连接失败 | 不同端点或客户端群体看到的名称、证书链、有效期或信任配置不一致。 | 在各区域用公开域名做探测，监视握手失败与到期时间，分阶段更换证书。 |
| 发布边缘实例时中断正在处理的请求 | 多条流共用一条即将退出的连接。 | 用协议定义的关闭信号停止接纳新工作，并给已接纳的交换预留有期限的完成时间。 |

</div>

HTTP/2 和 HTTP/3 都用 `GOAWAY` 逐步关闭连接。连接突然失效、没有收到有效的关闭信号时，有些请求的结果会变得不确定。安全的读操作通常可以在剩余时间内重试。对写入来说，即使响应丢失，提交也可能已经完成。此类接口需要明确重试约定，例如把操作标识与事务结果一起原子保存，或让客户端能查询操作状态。让各层共享重试预算，可以避免源站已经吃紧时，客户端和网关各自重试，成倍增加负载。[HTTP 重试语义](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2)、[HTTP/2 GOAWAY](https://www.rfc-editor.org/rfc/rfc9113.html#section-6.8)、[HTTP/3 关闭过程](https://www.rfc-editor.org/rfc/rfc9114.html#section-5.2)

## 升级前要测什么

把首字节延迟拆成域名解析、建连、连接池排队、边缘与源站处理，以及响应返回所用的时间。首字节回来得快，大响应体仍可能传很久，所以也要记录完成时间。按协商出的 HTTP 版本、地区和客户端网络比较建连尝试及成功情况。还要包括尝试 QUIC 后回退到 TCP 的请求。只统计成功使用 HTTP/3 的请求，会漏掉这批用户付出的等待。

服务端应监视每秒新建连接数、每条连接承载的请求数、重置次数、活跃流数、缓冲区占用和 TLS 端点的处理器使用率。排查库存接口慢时，资深工程师可以从连接池排队一路追到首字节和完成时间。负责平台升级的 Staff 工程师还要确定连接在哪段链路、数据包如何找到持有连接状态的实例、实例退出需要多久，以及一个端点失效会中断多少工作。上线时要比较相近的客户端和网络群体，也要实际验证回滚。单个区域的中位数更快，往往不足以回答这些问题。

## HTTP/3 标准化之后发生了什么

HTTP/3 规范于 2022 年发布。2023 年发布的域名系统（DNS）HTTPS 记录规范可让域名在第一个 HTTP 响应到来前发布连接参数，包括是否支持 `h3`。HTTP 的替代服务通告也能告诉客户端哪里可以使用 HTTP/3，这通常发生在第一次成功交换之后。支持 DNS 发现的客户端可以更早尝试 QUIC，结果还取决于客户端能力、UDP 是否可达、缓存和回退行为。[HTTP/3 服务发现](https://www.rfc-editor.org/rfc/rfc9114.html#section-3)、[RFC 9460](https://www.rfc-editor.org/rfc/rfc9460.html)

2022 年的 RFC 9218 定义了紧急程度和是否适合分批交付的信号。2024 年的一项研究测了主流浏览器引擎和 12 个 HTTP/3 端点，发现各实现对信号的支持和调度做法存在差异。网页可以表示小样式表应该先于大图片到达，实际发送顺序还要看发送端的调度。Cloudflare 在 2025 年也公开了另一类实验，当时在免费套餐的 QUIC 流量上测试拥塞控制改动。这两个例子说明，同样的协议可以因实现选择而产生不同的传输效果。观察结果应放回各自的测试环境理解。[RFC 9218](https://www.rfc-editor.org/rfc/rfc9218.html)、[HTTP/3 优先级实测](https://research.edm.uhasselt.be/~mwijnants/pdf/herbotsANRW2024.pdf)、[Cloudflare 的拥塞控制实验](https://blog.cloudflare.com/how-cloudflare-uses-the-worlds-greatest-collection-of-performance-data/)

加密客户端问候（ECH）于 2026 年 3 月发布为 RFC 9849。协商成功后，它会加密第一条 TLS 消息中的敏感信息，包括真实服务器名称。目的地址仍可能可见，明文 DNS 也可能暴露目标域名。是否部署 ECH、哪些客户端兼容，都要独立于 TLS 1.3 或 HTTP/3 来评估。[RFC 9849](https://www.rfc-editor.org/rfc/rfc9849.html#section-10)

## 为一段链路选协议

<div class="table-scroll" role="region" aria-label="不同 HTTP 版本的适用条件与成本" tabindex="0">

| 协议 | 适用条件 | 要计入的成本 |
| --- | --- | --- |
| HTTP/1.1 | 兼容性优先，或并发量适中的受控链路 | 并行处理通常需要更多连接，流水线仍受响应顺序限制 |
| HTTP/2 | 稳定的 TCP 链路上有较多并行交换 | 共享丢包恢复和并发流限制，单条连接失效时波及更多请求 |
| HTTP/3 | 频繁重连、丢包或切换网络，而且测到了实际收益 | UDP 可达性、回退、按连接状态路由数据包，以及 QUIC 的运行开销 |

</div>

一次请求超过延迟目标时，先记下它要执行什么操作，建好可用的加密连接花了多久，哪段字节传输或处理过程卡住了，以及同一条连接故障还会影响哪些请求。如果库存结果是被丢失的 TCP 报文段拖住，可以评估 HTTP/3。如果它还在等数据库里的锁，该改的是源站。

## 延伸阅读

- [RFC 9110，HTTP 语义](https://www.rfc-editor.org/rfc/rfc9110.html)定义了各版本共享的方法、状态码与字段含义。
- [RFC 9112，HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112.html)规定消息长度、连接复用和流水线。
- [RFC 9113，HTTP/2](https://www.rfc-editor.org/rfc/rfc9113.html)说明帧格式、流的状态与流量控制。
- [RFC 9114，HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html)描述如何把 HTTP 交换映射到 QUIC，以及如何发现服务、关闭连接和回退。
- [RFC 8446，TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html)可以用来核对完整握手、会话恢复和早期数据的流程。
- [RFC 8470，HTTP 如何处理早期数据](https://www.rfc-editor.org/rfc/rfc8470.html)说明如何应对重放问题，以及什么时候使用 425。
- [RFC 9000，QUIC 传输协议](https://www.rfc-editor.org/rfc/rfc9000.html)解释独立的流、路径验证和连接迁移。
- [RFC 9204，QPACK](https://www.rfc-editor.org/rfc/rfc9204.html)说明首部压缩为何可能重新引入流间依赖。
- [RFC 9460，DNS 服务绑定与 HTTPS 记录](https://www.rfc-editor.org/rfc/rfc9460.html)介绍客户端如何在交换 HTTP 消息前发现连接选项。
- [RFC 9849，加密客户端问候](https://www.rfc-editor.org/rfc/rfc9849.html)说明 TLS 首条消息中哪些信息可以隐藏，以及保护范围到哪里为止。
- [Herbots 等，HTTP/3 优先级实测](https://research.edm.uhasselt.be/~mwijnants/pdf/herbotsANRW2024.pdf)对比了不同生产端点如何调度并发流。
- [Amazon CloudFront 源站设置](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesOrigin.html)展示边缘服务如何在回源时单独协商协议。
