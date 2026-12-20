---
title: "WebSocket in Production"
description: "Trace a WebSocket from its opening handshake to message delivery, then budget for fanout, slow clients, and mass reconnects."
date: 2026-12-20T03:42:20Z
topic: "Computer Networking Fundamentals"
tags: [networking, websocket, tcp, pubsub, reliability]
featured: true
draft: false
socialImage:
  src: "/social/websocket.png"
  alt: "Closeup of a WebSocket route from a client through a gateway to an event stream"
  width: 1200
  height: 630
---

A stock dashboard opens on a warehouse floor. A picker scans the last unit, and every screen watching that item should update. A second later, a screen changes its subscription to a different aisle. WebSocket lets the server send the first update and the client send the second request over the same open connection. Keeping that path open moves work into connection state, outgoing queues, and recovery when the path disappears.

## Start with an HTTP request

The simplest dashboard asks for current stock every five seconds. This works when users can tolerate stale data for a few seconds. Every request has a deadline, ordinary HTTP tooling can observe it, and different workers can serve successive requests. HTTP connection reuse can save transport setup. Conditional requests can shrink unchanged responses, while the request rate remains.

Suppose 100,000 open dashboards poll every five seconds. With evenly spaced polls, the service receives 20,000 requests per second even on a quiet night. An update that arrives at a random point in the interval waits an average of 2.5 seconds to be discovered, before network and processing time. Reducing the interval to one second raises that baseline to 100,000 requests per second. These are planning examples throughout the article, with assumptions stated next to each calculation.

Long polling keeps each request open until an update arrives or a deadline expires. A quiet client issues fewer requests. An active client opens a new request after each response or batch, so it needs a cursor to cover the gap between requests. The server still holds pending work, and synchronizing timeout retries can cause a burst. Server Sent Events (SSE) keep a regular HTTP response body open and stream text records to the client. An ordinary HTTP request can still change a subscription. That pairing often fits dashboards whose upstream commands are infrequent.

## Open the WebSocket

On the classic HTTP/1.1 path, a client first establishes Transmission Control Protocol (TCP) state and, for a `wss://` connection, negotiates Transport Layer Security (TLS). It then sends an HTTP request to switch this connection to WebSocket. The following messages show the HTTP text inside TLS. [RFC 6455 opening handshake](https://www.rfc-editor.org/rfc/rfc6455.html#section-4)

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
  sequence:
    width: 84
    height: 34
    actorMargin: 48
    diagramMarginX: 8
    messageMargin: 26
    mirrorActors: false
---
sequenceDiagram
    accTitle: Opening a WebSocket over HTTP/1.1
    accDescr: The client and gateway establish a secure connection, exchange an Upgrade request and response, then send WebSocket messages in both directions.
    participant C as Client
    participant G as Gateway
    C->>G: TCP and TLS setup
    C->>G: GET with Upgrade
    G-->>C: 101 + Accept
    C->>G: Subscribe
    G-->>C: Stock update
```

</div>

The key shown here is the RFC example. A client generates a fresh random 16 byte value and sends its Base64 encoding. The server appends the RFC constant to that encoded string, hashes it with SHA-1, and encodes the result in Base64 for `Sec-WebSocket-Accept`. The client checks the result to confirm that its peer understood the upgrade. TLS supplies peer authentication and protects traffic. The application separately authenticates the session and authorizes each subscription or command. Browser clients can send ambient credentials such as cookies, so check the browser's `Origin` against the expected origins before accepting a cookie based session. Treat `Origin` as a browser security signal and use credentials to establish identity. [RFC 6455 server handshake](https://www.rfc-editor.org/rfc/rfc6455.html#section-4.2.2) · [WHATWG opening handshake](https://websockets.spec.whatwg.org/#opening-handshake)

The server can select the offered `stock.v1` subprotocol, which defines the meaning of messages such as subscribe and update. Extensions are negotiated separately and change framing or payload handling. After the `101`, both sides speak WebSocket on that connection. With a reverse proxy, the hop to the backend can have its own connection. HTTP/1.1 `Upgrade` and `Connection` apply to one hop. NGINX documents forwarding those headers explicitly when proxying an upgrade. [NGINX WebSocket proxying](https://nginx.org/en/docs/http/websocket.html)

## A frame on the wire

TCP hands the receiver ordered bytes. A socket read might return part of a frame or several frames at once. A parser reads the first two bytes, reads any additional length and mask bytes, then consumes the declared payload. The first byte contains the final fragment bit (`FIN`), three extension bits (`RSV`), and a four bit opcode. The second contains the mask bit and a seven bit length field. Values through 125 encode the length directly. Values 126 and 127 mean that an unsigned big endian length follows in 2 or 8 bytes respectively, with the top bit clear in the 8 byte form. The sender uses the shortest encoding. [RFC 6455 framing](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.2)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: WebSocket frame fields in wire order
    accDescr: Two leading bytes are followed by an optional extended length, a four byte mask for client frames, and the payload.
    A["Byte 1 · 8 bits<br/>FIN 1 · RSV 3 · opcode 4"]
    B["Byte 2 · 8 bits<br/>MASK 1 · length 7"]
    C["Extended length<br/>0, 2, or 8 bytes"]
    D["Client mask key<br/>4 bytes when MASK = 1"]
    E["Payload<br/>Declared number of bytes"]
    A --> B --> C --> D --> E
```

</div>

The client masks every frame, including control frames. It chooses a fresh unpredictable four byte key. Payload byte `i` is combined using exclusive OR with key byte `i mod 4`. The receiver repeats the operation to recover the original bytes. Server frames are unmasked. Masking keeps browser code from controlling the exact bytes an intermediary sees on the wire. The key travels in the frame and offers no confidentiality. Without extensions a 20 byte client payload occupies 26 WebSocket bytes before TLS and transport overhead. The same payload from the server occupies 22 bytes. [RFC 6455 masking](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.3) · [Intermediary considerations](https://www.rfc-editor.org/rfc/rfc6455.html#section-10.3)

A text message begins with opcode `0x1` and must be valid UTF-8 once assembled. A binary message begins with `0x2`. If `FIN` is clear, further fragments use opcode `0x0` until one sets `FIN`. A UTF-8 character can span two fragments. In base WebSocket, data fragments from different messages cannot interleave, but control frames can appear between fragments. Close (`0x8`), Ping (`0x9`), and Pong (`0xA`) are final frames with at most 125 payload bytes. A peer that receives Ping replies with Pong carrying the same payload, unless it has already received Close. A Close can carry a status code and UTF-8 reason. The receiving peer replies with Close if it has not sent one. When both sides have exchanged Close, the server closes the underlying TCP connection. [RFC 6455 fragmentation and controls](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.4)

Splitting a large message lets a sender put a Ping between fragments before the message finishes. Those frames still share an ordered stream. If TCP loses earlier bytes, a later Ping waits behind the gap. This is head of line blocking. The browser's JavaScript WebSocket API leaves protocol Ping and Pong to the user agent. A dashboard can exchange application messages to measure whether its own event path is responsive. [WHATWG Ping and Pong](https://websockets.spec.whatwg.org/#ping-and-pong-frames)

The `permessage-deflate` extension, standardized in 2015, compresses a message before framing. The first frame uses `RSV1` to indicate compression. Retaining the compression context across messages can help when their contents repeat, at the cost of memory per connection and direction. The peers can negotiate context reset and window limits. Profile CPU and memory with representative payloads and active connections before enabling it. Set a limit on decompressed message size and evaluate compression separately for traffic that mixes secrets and untrusted data. [RFC 7692](https://www.rfc-editor.org/rfc/rfc7692.html)

## One gateway becomes several

On one host, keep a local map from item IDs to subscribed sockets. After the stock service commits a change, the gateway finds the subscribers and queues the encoded message for each one. When a single host runs out of sockets or write capacity, spread new connections across gateways. A live connection stays attached to the gateway that accepted it for its lifetime. Another gateway needs to learn about changes for its own clients.

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: Stock events fan out to gateways
    accDescr: Committed stock changes enter an event log and subscription router. Two gateways each hold a local socket map and deliver to their own clients.
    S["Stock service"] --> L["Committed event log"]
    L --> R["Subscription router"]
    R --> A["Gateway A<br/>Socket map"]
    R --> B["Gateway B<br/>Socket map"]
    A --> C["Clients"]
    B --> D["Clients"]
```

</div>

Publish changes by topic through a publish and subscribe layer, often called Pub/Sub. A gateway subscribes upstream when its first local client needs a topic and drops that subscription after its last listener leaves. The router can use that interest to send one copy per interested gateway. Each gateway does its own local fanout. Broadcasting every event to every gateway is simpler while traffic and node count are low. Interest routing cuts unnecessary interhost traffic, but the subscription state needs cleanup when a gateway dies. It also needs a way to recover gaps during subscription changes.

For changes a client must recover, record events in a durable, ordered source per item or partition. A transactional outbox can commit an inventory update and its pending event together. The publish step can retry, giving the same update more than one trip through the delivery path. Give each update a stable identifier and each ordered stream a cursor. On subscribe, an atomic snapshot with a sequence number lets the client start from that version. The server must hand off from replay to live delivery without losing the boundary. One approach is to subscribe to live events before recording the log’s latest position. Buffer live events within a fixed budget, replay through the recorded position, then deliver buffered events beyond it in order. On an expired cursor or overflow, restart from a newer snapshot.

The connection is a delivery path. TCP acknowledgments confirm receipt by the peer's transport, and a successful local write may only mean the bytes entered a buffer. If a command changes stock and the connection dies before the result comes back, the client has to recover an ambiguous outcome. Retry with the same idempotency key and store it alongside the effect, so the command handler can return the recorded result. For received updates, track the last applied cursor and ignore duplicate events. These rules survive reconnects and gateway changes.

## Budget for quiet sockets and busy ones

In the original [C10K problem](https://www.kegel.com/c10k.html), ten thousand concurrent clients forced engineers to rethink the cost of dedicating execution resources to each connection. At a million connections, sometimes called C1M, a modest per connection cost can exhaust a host. A TCP socket consumes a file descriptor and kernel state, including memory for send and receive queues as traffic arrives. User space retains TLS state, parser buffers, subscription metadata, and queued writes. Reverse proxies and network address translation (NAT) devices may retain state on the same path. A listener can serve clients from one local port because established TCP connections are distinguished by both endpoint addresses and ports. Check proxy upstream port ranges and NAT mappings separately.

Readiness APIs such as Linux `epoll` and FreeBSD `kqueue` let a small number of event loops work on sockets ready for input or output. In the usual nonblocking, edge triggered `epoll` pattern, the reader drains available bytes until the socket reports `EAGAIN`. A writer holds partially written data, resumes when the socket is writable, and stops watching writes when its queue empties. A loop also needs fair scheduling so a busy socket or a synchronous task does not delay everyone else's reads and timers. [Linux epoll](https://man7.org/linux/man-pages/man7/epoll.7.html) · [FreeBSD kqueue](https://people.freebsd.org/~jlemon/papers/kqueue_freenix.pdf)

<div class="table-scroll" role="region" aria-label="Connection resource estimates" tabindex="0">

| Budget | Example calculation | What to measure |
| --- | --- | --- |
| Socket memory | 1 million sockets × 24 KiB ≈ 22.9 GiB | Measure incremental kernel and process memory with TLS and realistic traffic. Socket buffer limits and allocated memory differ. |
| Heartbeat traffic | 1 million sockets × 120 bytes ÷ 30 seconds = 4 MB/s | Assume 120 bytes per observed round trip at one hop. Count packets, timer work, and traffic at each hop separately. |
| Hot topic fanout | 20 updates/s × 50,000 listeners × 200 bytes = 200 MB/s | The result is payload egress before framing, encryption, or network overhead. Count deliveries as well as ingress events. |
| Slow client queue | (40 − 10) messages/s × 250 bytes = 7.5 kB/s | At constant rates an empty 60 kB payload queue fills in 8 seconds. Track bytes and time spent waiting. |

</div>

These values use illustrative loads. A quiet socket test establishes a baseline. Repeating it with filled buffers, realistic churn, and negotiated compression exposes costs that an idle test misses. Linux can adjust TCP receive buffers within configured bounds. Use measured memory under load to set admission limits with headroom for a node loss. [Linux TCP socket behavior](https://man7.org/linux/man-pages/man7/tcp.7.html)

## Slow clients and broken paths

The outgoing path has multiple queues. An application places a message in a gateway queue. A write moves bytes toward the kernel send buffer. The network and receiving stack then deliver them to the client, whose application still has to process them. A small or closed TCP receive window can slow the writer after the intermediate buffers fill. A browser can also read from the network while its JavaScript cannot keep up. The `bufferedAmount` property counts application bytes queued by the browser's own sends. Use explicit credits or acknowledgments if a sender needs feedback on the receiver's application progress. [WHATWG WebSockets API](https://websockets.spec.whatwg.org/#the-websocket-interface)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: Outgoing queue and slow client policy
    accDescr: Events enter a bounded gateway queue, then a socket send buffer. At the byte or age limit, replaceable updates can be coalesced, while recoverable updates require reconnect and replay.
    E["Incoming events"] --> Q["Bounded send queue"]
    Q --> B["Socket buffer"]
    B --> C["Client"]
    Q --> L["Byte or age limit"]
    L --> P["Coalesce snapshots<br/>or resume"]
```

</div>

Give each socket a byte cap and an age limit for unsent data. Keep the newest unsent value when a newer stock snapshot replaces an older one. When the client needs every ordered delta, stop delivery on overflow and let it replay from its last applied cursor. A connection can also exceed a limit for incoming messages. Bound frame and message sizes, decompression work, and the rate of commands. Enforce limits per connection and per tenant so a busy topic cannot take the host's queue space.

A process crash can break the transport promptly. A sleeping laptop or failed network path can leave it apparently open until traffic or a timer exposes the loss. Inventory the idle timeout at each hop, then set a heartbeat cadence with enough margin and spread the timers across connections. NGINX documents a default 60 second upstream read timeout for this proxying path. A Pong confirms that the remote protocol endpoint answered. If the product needs evidence that stock events are being processed, measure application acknowledgments or progress markers too. [NGINX timeout behavior](https://nginx.org/en/docs/http/websocket.html) · [RFC 6455 Ping and Pong](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.5.2)

## Reconnects and deploys

If 300,000 clients return in five seconds, they average 60,000 opens per second before retries. Spread the first attempts uniformly across 60 seconds and that average falls to 5,000. Use a randomized first delay and capped exponential backoff with jitter for later failures. An average hides peaks, so estimate the full recovery workload. An open may require TLS, authentication, subscription rebuild, and replay. Reserve capacity and bound each of those stages. A client that briefly got through the handshake should keep its backoff history until the session is usable and stable. [RFC 6455 abnormal closure recovery](https://www.rfc-editor.org/rfc/rfc6455.html#section-7.2.3)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: Reconnecting with a delivery cursor
    accDescr: After a path fails or a server drains, a client backs off with jitter, opens and authenticates, then replays retained events or fetches a fresh snapshot.
    F["Path lost or draining"] --> J["Backoff with jitter"]
    J --> A["Open and authenticate"]
    A --> R["Resume from cursor<br/>or fetch snapshot"]
    R --> L["Continue live delivery"]
```

</div>

For a planned deploy, stop assigning new connections to the retiring gateway before closing existing ones. Keep the process and its routing alive during a bounded drain. Send a Close for a planned departure, release connections in batches, and let clients resume on healthy nodes. Align the process deadline, load balancer behavior, and orchestrator grace period. Kubernetes marks terminating endpoints unready, but the application and traffic path still need behavior for sockets that were open at that moment. During a rollout, keep old and new message envelopes and resume cursors compatible until the old connections are gone. [Kubernetes pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)

## Scale by the resources that run out

When gateways saturate on connection count, add gateways and allocate new sessions by available capacity. Long sessions mean a new instance can sit nearly idle while an older one stays full. Controlled draining or staggered session retirement can redistribute that load. When event routing saturates, partition it by the ordering key so each stream has an owner. Adding partitions can spread independent topics. A single popular topic still needs a fanout plan, such as forwarding one copy to each region and distributing locally, while keeping its source ordering.

At global scale, accept connections near clients and choose where each stream is ordered and written. The nearest gateway can forward a command to the stream's owning region. That adds a network hop but keeps the update order in one place. An asynchronous replica can serve replay after failure only through its replicated position. Define which acknowledged updates might be absent after failover. Encode the stream identity and position in the resume cursor, and use a snapshot when the new region cannot honor it. Ensure a former writer cannot keep issuing authoritative updates after ownership moves. Size the surviving regions for the reconnect and replay load, as well as for their new steady state.

## Watch establishment, delivery, and recovery

Plot attempted and successful handshakes, accept latency, connections per gateway, and connection age. Break failures down by handshake stage and closes by code or transport error. Count event loop lag, descriptor use, memory, queue bytes, and the age of the oldest pending delivery. A socket count that looks normal can hide a delivery backlog. Measure event age from commit to application acknowledgment for a sampled set of clients, and track cursor replay counts, expired cursors, and snapshot fallbacks. Keep connection identifiers in sampled logs or traces instead of using them as metric dimensions.

Load test the shape of an incident as well as its nominal throughput. Remove a gateway while clients are subscribed to a popular topic. Pause a group of readers. Cut a route without sending a Close. Measure when delivery resumes and how many clients fall back to a snapshot. Compare those results against network, memory, and CPU budgets. A production limit should account for the cost of operating with a failed node and repeated opens.

## What production systems separate

Slack's 2023 description puts socket ownership and subscriptions in geographic gateways. Channel servers own subsets of channels selected by consistent hashing. A channel server can reach subscribed gateways, which finish distribution locally. Slack describes draining an unhealthy gateway region to another region. This setup keeps client attachment and channel ownership independently scalable, in exchange for a routing hop and state on both sides. Monitor the channel to gateway link alongside the client to gateway link. [Slack engineering](https://slack.engineering/real-time-messaging/)

Discord's 2017 Elixir writeup describes a similar split between the process for a WebSocket session and the process for a guild, its term for a Discord server. As larger groups drove expensive fanout between hosts, Discord grouped deliveries by destination node so remote work could be spread there. In 2023 Discord described moving the interhost fanout into a separate sender process to keep that work off the guild process. Reducing duplicate interhost sends still leaves work proportional to the number of online recipients at the edge. That is the part a benchmark with quiet sockets will miss. [2017 Discord writeup](https://discord.com/blog/how-discord-scaled-elixir-to-5-000-000-concurrent-users) · [2023 Discord article](https://discord.com/blog/maxjourney-pushing-discords-limits-with-a-million-plus-online-users-in-a-single-server)

Managed services can own transport state on your behalf. Amazon API Gateway has offered WebSocket APIs since 2018. Its documented defaults include 500 new connections per second per account per region, a 10 minute idle timeout, and a two hour maximum lifetime. Plan for churn and stale connection IDs when delivering from a backend. Cloudflare introduced a Durable Objects hibernation API in beta in 2023. It lets the platform keep accepted WebSockets connected while an idle object leaves memory. An event can recreate the object, which restores per socket data from attachments and reconstructs other state as needed. Both models shift socket operations to a platform. The application still decides what to persist, how to authorize delivery, and how to recover a gap. [AWS launch](https://aws.amazon.com/blogs/compute/announcing-websocket-apis-in-amazon-api-gateway/) · [AWS quotas](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-execution-service-websocket-limits-table.html) · [Cloudflare release notes](https://developers.cloudflare.com/workers/platform/changelog/#2023-05-26) · [Cloudflare hibernation](https://developers.cloudflare.com/durable-objects/best-practices/websockets/)

## HTTP/2, HTTP/3, and WebTransport

RFC 8441 from 2018 places WebSocket in one HTTP/2 stream. The server advertises Extended CONNECT support. The client opens a stream with `:method = CONNECT` and `:protocol = websocket`. A successful 2xx response establishes the tunnel. WebSocket framing then runs inside stream data. The HTTP/1.1 `Sec-WebSocket-Key` and `Sec-WebSocket-Accept` exchange gives way to the protocol pseudo header. Other HTTP/2 streams can share the connection, but packet loss can still block them at the shared TCP byte stream. [RFC 8441](https://www.rfc-editor.org/rfc/rfc8441.html)

RFC 9220 specified the corresponding HTTP/3 mechanism in 2022. QUIC delivers data in order within each stream. Loss on one stream can delay that stream while another stream with its bytes available can make progress, subject to shared connection flow control and congestion. Each WebSocket still has one ordered stream. Several logical message types inside that WebSocket share its ordering and wait behind any missing bytes. HTTP/3 support at a proxy alone says little about WebSocket negotiation on each hop. Test the deployed route and record the negotiated protocol. Envoy documents translating an HTTP/1.1 Upgrade into Extended CONNECT on a configured intermediate hop. [RFC 9220](https://www.rfc-editor.org/rfc/rfc9220.html) · [QUIC streams](https://www.rfc-editor.org/rfc/rfc9000.html#section-2) · [Envoy upgrades](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/http/upgrades.html)

<div style="max-width: 24rem; margin-inline: auto;">

```mermaid
---
config:
  flowchart:
    nodeSpacing: 16
    rankSpacing: 26
    padding: 7
---
flowchart TB
    accTitle: WebSocket bindings and WebTransport
    accDescr: HTTP/1.1 Upgrade uses the connection, HTTP/2 and HTTP/3 Extended CONNECT use one stream for each WebSocket, and WebTransport offers multiple streams and datagrams.
    A["HTTP/1.1 Upgrade<br/>One connection"]
    B["HTTP/2 Extended CONNECT<br/>One HTTP/2 stream"]
    C["HTTP/3 Extended CONNECT<br/>One QUIC stream"]
    D["WebTransport over HTTP/3<br/>Streams and datagrams"]
    A --> B --> C -.-> D
```

</div>

WebTransport over HTTP/3 adds reliable unidirectional and bidirectional streams and unreliable datagrams in one session. A fast changing preview can use a datagram and tolerate loss, while a stock correction can use a reliable stream. The application supplies boundaries for messages carried in streams and chooses ordering across them. In 2026, the World Wide Web Consortium (W3C) published a Candidate Recommendation snapshot of the browser API, and the HTTP/3 wire binding remained an Internet Engineering Task Force (IETF) draft. This is an emerging option for applications whose traffic benefits from different delivery modes. Validate browser and network coverage before depending on it. [W3C WebTransport](https://www.w3.org/TR/webtransport/) · [IETF HTTP/3 binding draft](https://datatracker.ietf.org/doc/draft-ietf-webtrans-http3/)

## Choose the delivery shape

<div class="table-scroll" role="region" aria-label="Delivery approach comparison" tabindex="0">

| Approach | What stays open | Delivery and recovery | Good fit |
| --- | --- | --- | --- |
| HTTP polling | Independent request and response exchanges can reuse a transport connection | The next request gets a current snapshot. Freshness depends on poll interval. | Infrequent changes and a tolerance for stale reads |
| Long polling | A pending HTTP request ends on an update or timeout | Reopen with a cursor to bridge the gap. Each response ends a poll. | Prompt delivery with low event rates and ordinary HTTP handlers |
| Server Sent Events | One HTTP response streams text events to the client | The browser reconnects with `Last-Event-ID` when available. The server supplies replay. | Predominantly server to browser updates |
| WebSocket | One full duplex, ordered message channel | Text or binary frames, with application defined recovery across sessions | Frequent traffic in both directions from browser or native clients |
| gRPC streaming | A remote procedure call typically rides one HTTP/2 stream | Typed messages and call deadlines, with ordering within each direction of a call. The application supplies resume semantics. | Service to service streams with a shared schema and native clients |
| WebTransport | A session groups streams and datagrams | Reliable order per stream and best effort datagrams. The application selects the delivery mode and recovery. | Interactive traffic with different reliability needs |

</div>

SSE event IDs give the server a place to start replay. A retained event source is still needed. Native gRPC clients support bidirectional streaming. The official gRPC-Web client currently offers unary and server streaming modes, so check the browser path before treating it as equivalent to native gRPC. The transport choice and application delivery guarantee are separate design decisions. [HTML EventSource](https://html.spec.whatwg.org/dev/server-sent-events.html) · [gRPC call model](https://grpc.io/docs/what-is-grpc/core-concepts/) · [gRPC-Web streaming support](https://github.com/grpc/grpc-web#streaming-support)

## Set the contract before the connection count

Start with the time an update can wait and the consequences of missing it. Regular HTTP polling can meet a loose freshness budget at small scale. A stream can meet a tighter one if the delivery queues and receivers keep up. A stream that carries only invalidation notices can drop them when a later refresh repairs the state. An event feed that must preserve changes needs a retained source, a cursor, and a bound on how long the client can be away.

Three assumptions often lead to the wrong capacity or correctness plan. Adding gateways creates room for sockets, while a hot publisher or downstream interface may still cap deliveries. A heartbeat can succeed while subscription routing is stalled. A message supplied to a successful send can still be missing from the client view. Use delivery and recovery objectives that refer to what the client sees. Test them during a failover, when the write, replay, and reconnect paths compete for capacity.

For an architecture review, locate the owner of each live socket, of each stream's ordering, and of its durable history. Budget for the busiest topic and for the node or region whose loss would displace the most clients. Specify how a client proves where it stopped, how long that position remains replayable, and what state it receives after expiry. Review the command path as well as the event path. If committing a change and knowing that it committed can happen at different times, define how a retry discovers the first result.

A live gateway holds a set of sockets and bounded queues. The durable source holds whatever a returning client must see. An upgrade opens the path between client and gateway. A resume contract tells the client how to recover state when that path goes away. Both need to work on the busiest day and during the deploy that interrupts it.

## Further Reading

- [RFC 6455](https://www.rfc-editor.org/rfc/rfc6455.html) specifies the handshake, bit layout, masking rules, and close behavior.
- [RFC 7692](https://www.rfc-editor.org/rfc/rfc7692.html) explains compression negotiation, retained context, and window bounds.
- [The WHATWG WebSockets Standard](https://websockets.spec.whatwg.org/) defines the browser API, including send buffering and closing behavior.
- [Linux epoll manual](https://man7.org/linux/man-pages/man7/epoll.7.html) explains readiness, edge triggered behavior, and nonblocking reads.
- [RFC 8441](https://www.rfc-editor.org/rfc/rfc8441.html) specifies how an HTTP/2 stream becomes a WebSocket tunnel.
- [RFC 9220](https://www.rfc-editor.org/rfc/rfc9220.html) maps the same mechanism onto HTTP/3 streams and closure.
- [WebTransport over HTTP/3 draft](https://datatracker.ietf.org/doc/draft-ietf-webtrans-http3/) describes the evolving relationship between sessions, streams, and datagrams.
- [Slack's messaging architecture](https://slack.engineering/real-time-messaging/) shows geographic gateways, channel ownership, and region drains.
- [Discord's Elixir fanout](https://discord.com/blog/how-discord-scaled-elixir-to-5-000-000-concurrent-users) describes grouping interhost deliveries by destination.
- [Cloudflare's WebSocket hibernation documentation](https://developers.cloudflare.com/durable-objects/best-practices/websockets/) shows which connection state survives object eviction and how to restore it.
