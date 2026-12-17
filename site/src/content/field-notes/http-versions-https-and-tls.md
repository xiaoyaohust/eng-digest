---
title: "How HTTP Works Across HTTP/1.1, HTTP/2, and HTTP/3"
description: "Follow one request through HTTP framing, TLS 1.3, TCP, and QUIC. See where setup time and packet loss hurt, and how to choose and operate a protocol on each hop."
date: 2026-12-16
topic: "Computer Networking Fundamentals"
socialTitle: "HTTP, HTTPS, and TLS"
socialDescription: "How HTTP/1.1, HTTP/2, and HTTP/3 deliver the same request."
tags: [networking, http, https, tls, quic]
featured: true
draft: false
---

A storefront sends a large product image and a small inventory response over the same connection. The inventory check finishes first on the server, yet the browser keeps showing a spinner. On an HTTP/1.1 connection, the check might be waiting for an earlier response. On HTTP/2, a missing TCP segment can hold up both responses. On HTTP/3, the inventory response can get through while the image stream waits for its lost bytes, provided its own data has arrived and the connection has capacity to deliver it.

The inventory API can keep the same address, request method, and response across all three versions. The differences come from how the messages are framed, how the connection is secured, and what each exchange shares with others. Those distinctions explain where changing protocols helps and where the time goes elsewhere.

## What an HTTP request means

Hypertext Transfer Protocol (HTTP) gives a client and server a shared way to talk about a resource. The request method states the intended operation. The target identifies the resource. Header fields carry context, such as accepted formats or cache conditions. A response reports the outcome with a status code and can carry a representation in its body. A gateway can interpret those same fields while forwarding the request to another service. Each request can express its intent independently. An application may still maintain a login session or a shopping cart. [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-1.3)

Here is the HTTP/1.1 text form of a request for item 42.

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

The response body is 18 bytes when transmitted without a trailing line break. In HTTP/2 and HTTP/3, the same exchange has fields such as `:method`, `:path`, `:authority`, and `:status`. The sender encodes those fields inside frames and sends the body in data frames. An intermediary can translate between these encodings while preserving the meaning of the exchange. [HTTP/2 messaging](https://www.rfc-editor.org/rfc/rfc9113.html#section-8), [HTTP/3 messaging](https://www.rfc-editor.org/rfc/rfc9114.html#section-4)

```mermaid
flowchart TB
    H["One HTTP request"]
    H --> A["HTTP/1.1"]
    H --> B["HTTP/2"]
    H --> C["HTTP/3"]
    A --> D["TLS over TCP"]
    B --> D
    C --> E["QUIC over UDP"]
    E --- F["TLS 1.3 inside QUIC"]
```

*Figure 1. The three ways to carry a request to an HTTPS origin. Each HTTP version has its own wire format.*

## HTTP/1.1 and the cost of one exchange at a time

A small client can open a connection, send a request, read the response, and close the connection. This keeps resource ownership simple. It also makes every request wait for connection setup, and a secure service repeats cryptographic work for each fresh connection. HTTP/1.1 normally keeps the connection open for later requests. To reuse it, both sides need to know where each message ends. A valid `Content-Length` can delimit a known body size. Chunked framing can carry a body whose size is unknown at the start. When closure itself marks the end of the response, reuse ends with it. [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-6)

A simple pool can lease a connection to one outstanding exchange at a time. HTTP/1.1 also defines pipelining, where the client can send more requests before receiving the previous responses. Responses still have to come back in request order. A slow first response can hold up a later one whose handler has finished. Opening multiple connections gives concurrent exchanges separate queues, at the cost of more handshakes, sockets, buffers, and congestion controllers. Reusing a few connections can be sufficient for simple origins with modest concurrency. [RFC 9112 on persistence and pipelining](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.3)

If a client abandons an HTTP/1.1 response, it should follow its library's drain or close policy before reuse. Unread body bytes can otherwise sit where the next response parser expects a status line. This also helps explain why a proxy and origin must apply compatible message boundary rules. For connection pool behavior and idle timeouts, see [connection reuse, probes, and timeouts](/field-notes/keep-alive-reuse-probes-and-timeouts/).

## HTTPS and the TLS 1.3 handshake

Hypertext Transfer Protocol Secure (HTTPS) protects HTTP traffic between its endpoints. Transport Layer Security (TLS) encrypts the traffic, detects tampering, and normally authenticates the server to the client. Client certificates are an option for mutual TLS. A browser can still send a request to an unauthorized application route over a valid secure connection. The service must make its own authorization decision. When a proxy terminates TLS, it can read the HTTP exchange and may establish a separate secure connection to the origin. Each termination is a trust boundary. [HTTPS scheme](https://www.rfc-editor.org/rfc/rfc9110.html#section-4.2.2), [TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html)

In a typical full TLS 1.3 handshake over Transmission Control Protocol (TCP), the client sends a `ClientHello` with supported parameters and an ephemeral key share. Server Name Indication (SNI) helps select a virtual host and certificate. Application Layer Protocol Negotiation (ALPN) lets the peers select a protocol such as `h2` or `http/1.1`. The server returns its own key share in `ServerHello`. Both endpoints can now derive handshake keys using their private shares and the other side's public share. [TLS 1.3 handshake](https://www.rfc-editor.org/rfc/rfc8446.html#section-2), [ALPN](https://www.rfc-editor.org/rfc/rfc7301.html)

The server encrypts the rest of its handshake flight, a set of messages it can send without waiting for the peer to reply. The client checks the certificate chain against its trust store and verifies the requested name. `CertificateVerify` proves possession of the certificate's private key by signing the handshake transcript. `Finished` checks the transcript using the derived secret. The client verifies the flight and sends its own `Finished` before sending its first normal request. The certificate key signs during authentication. Symmetric keys derived for this connection protect the application bytes. [RFC 8446 authentication messages](https://www.rfc-editor.org/rfc/rfc8446.html#section-4.4)

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: TCP connection established
    C->>S: ClientHello and key share
    S->>C: ServerHello and key share
    S->>C: Encrypted extensions, certificate, proof, Finished
    Note over C: Verify identity and handshake
    C->>S: Finished, then encrypted HTTP request
    S-->>C: Encrypted HTTP response
```

*Figure 2. A full TLS 1.3 handshake with server authentication. The two server arrows normally belong to a single flight.*

A later connection can resume using a session ticket and a shared secret derived from the previous session. Resumption and early data are separate options. With zero round trip (0-RTT) early data, the client can send some application bytes with its first flight. A server can reject those bytes, and the TLS layer alone cannot provide the same replay protection as normal application data. Treat early data as an explicit application policy. An inventory lookup with no meaningful side effects may qualify. A request that creates an order should wait for the handshake. HTTP defines `425 Too Early` so a server can defer a request until the client can resend it outside early data. [TLS replay considerations](https://www.rfc-editor.org/rfc/rfc8446.html#section-8), [RFC 8470](https://www.rfc-editor.org/rfc/rfc8470.html)

## HTTP/2 interleaves exchanges on one TCP connection

HTTP/2 splits messages into binary frames. A stream identifies an exchange, and frames from several streams can alternate on one connection. The browser can receive inventory response B while image response A is still transferring. Header compression uses HPACK, which represents common fields by index and can remember previously sent fields. The encoder and decoder keep corresponding compression state within the connection. A receiver grants flow control credit for data at both the stream and connection levels. Stream credit limits a slow receiver's backlog for one exchange, while connection credit bounds the total data sent against the connection window. [HTTP/2 streams and flow control](https://www.rfc-editor.org/rfc/rfc9113.html#section-5), [HPACK](https://www.rfc-editor.org/rfc/rfc7541.html)

TCP presents one ordered byte stream. If a segment containing some of A's bytes goes missing, later bytes for B may already be sitting in the receiver's TCP buffer. TCP releases those bytes to HTTP/2 after it fills the gap. HTTP/2 removes the response order constraint of HTTP/1.1 pipelining. The remaining wait comes from sharing one ordered transport stream. This is transport head of line blocking. [HTTP/2 design](https://www.rfc-editor.org/rfc/rfc9113.html#section-1)

Stream limits still matter on a clean network. If a peer accepts 100 concurrent streams and all are occupied, a fresh request waits for a slot or for another connection. A pool with several HTTP/2 connections can reduce queuing and limit how much work a failed socket takes down, at the cost of more connection state and independently competing congestion controllers. Compare measured pool wait, connection churn, and failure impact at the stream counts the service sees. [HTTP/2 concurrency limits](https://www.rfc-editor.org/rfc/rfc9113.html#section-5.1.2)

## HTTP/3 puts independent streams in the transport

HTTP/3 runs on QUIC, a secure transport carried in User Datagram Protocol (UDP) datagrams. QUIC tracks packet numbers for acknowledgments and loss detection. When stream data needs to be sent again, it goes in a new packet with a new packet number and keeps its original stream offset. Each stream has its own byte offsets. A receiver can deliver B's contiguous bytes while waiting for missing offsets in A. QUIC can carry data from several streams in one packet, so a lost packet can still delay all the streams whose bytes it carried. The streams also share connection flow control and a congestion budget. Flow control protects the receiver's buffers, while congestion control limits what the path is asked to carry. Loss can reduce sending capacity for all streams on that connection. [QUIC transport](https://www.rfc-editor.org/rfc/rfc9000.html), [QUIC loss recovery](https://www.rfc-editor.org/rfc/rfc9002.html), [HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html)

```mermaid
flowchart TB
    subgraph T["HTTP/2 over TCP"]
        T1["Missing A bytes"] --> T2["One ordered byte stream"]
        T2 --> T3["A and later B bytes wait"]
    end
    subgraph Q["HTTP/3 over QUIC"]
        Q1["Missing A bytes"] --> Q2["Stream A waits"]
        Q3["B bytes arrive"] --> Q4["Stream B can advance"]
    end
```

*Figure 3. The same loss event can have different consequences for inventory response B. The QUIC case assumes the missing packet carried only A's bytes.*

HTTP/3 uses QPACK for header compression. A request stream can arrive before the encoder stream has delivered a new dictionary entry it references. In that case the headers wait, even when all bytes on the request stream are present. An encoder can use a literal or an acknowledged entry to avoid that dependency. The protocol bounds how many streams may be blocked in this way. Compression can save bytes while adding a scheduling dependency. [RFC 9204 on blocked streams](https://www.rfc-editor.org/rfc/rfc9204.html#section-2.1.2)

QUIC integrates the TLS 1.3 handshake into connection setup. It uses TLS for authentication and key negotiation, then protects QUIC packets with the derived keys. A connection ID helps endpoints recognize a connection after a client port or address changes, such as during a move from a wireless local network to cellular. The endpoint validates a new path when required and adapts to its capacity. Migration depends on a surviving peer connection and a usable path. A proxy fleet must route packets for a connection to the endpoint that owns its state. [TLS for QUIC](https://www.rfc-editor.org/rfc/rfc9001.html), [QUIC migration](https://www.rfc-editor.org/rfc/rfc9000.html#section-9)

## How much time setup can save

Assume an 80 ms round trip time (RTT), an address the client already knows, no resumed session, no packet loss, and a server that can respond immediately. Start the clock when the client first sends traffic. These numbers describe a simplified first connection to an origin with a known working HTTP/3 endpoint. They exclude name resolution, scheduling, and server work.

<div class="table-scroll" role="region" aria-label="Illustrative HTTPS setup time by connection type" tabindex="0">

| Connection | First request can leave at about | First response byte can arrive at about |
| --- | --- | --- |
| Fresh TCP with TLS 1.3 | 2 RTTs, 160 ms | 3 RTTs, 240 ms |
| Fresh QUIC with TLS 1.3 | 1 RTT, 80 ms | 2 RTTs, 160 ms |
| Open and ready | Immediately | 1 RTT, 80 ms |

</div>

TCP first establishes transport state. TLS then takes another round trip before the first normal request. QUIC can establish both together. The setup advantage disappears on open connections, though loss behavior and scheduling can still differ. QUIC Retry, a TLS request for a different key share, packet loss, or waiting for a fallback path can add time. A server is also limited to sending three times the bytes received toward a client address it has yet to validate. A large certificate flight can make that budget visible in handshake timing. [QUIC address validation](https://www.rfc-editor.org/rfc/rfc9000.html#section-8), [TLS HelloRetryRequest](https://www.rfc-editor.org/rfc/rfc8446.html#section-4.1.4)

## The public edge and the origin make separate choices

A small service with controlled clients can begin with HTTPS and a modest HTTP/1.1 pool. As traffic grows, a public edge can absorb incoming connection setup and serve cache hits. HTTP/2 can help a proxy with many concurrent requests to a busy origin. HTTP/3 is a separate decision for the public path, where mobile handoffs, packet loss, and network compatibility matter. At global scale, reducing the round trip to a regional edge can matter more than changing the protocol on an internal hop. Compare the choices at the location and layer where the time is spent.

```mermaid
flowchart LR
    C["Browser"] -->|"HTTP/3 over QUIC"| E["Edge proxy"]
    E -->|"Cache miss over HTTP/2"| O["Origin"]
    E -->|"Cache hit"| K["Edge cache"]
```

*Figure 4. Example deployment with TLS termination at the edge. The cache hit stays at the edge. An origin fetch has its own connection and protocol.*

Amazon CloudFront documents these choices independently. An operator can offer HTTP/3 to viewers. For custom and virtual private cloud origins, HTTP/1.1 is the default. An eligible HTTPS origin can negotiate HTTP/2, and CloudFront can use HTTP/1.1 if that origin cannot accept it. The viewer protocol can improve a slow access link without imposing the same upgrade on every origin. [CloudFront viewer settings](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesGeneral.html), [CloudFront origin settings](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesOrigin.html)

Measure capacity in both connections and active exchanges. At a steady 12,000 requests per second and 120 completed requests per connection, a system opens about 100 connections per second, ignoring failed opens. If the mean connection lifetime is 60 seconds, that rate implies roughly 6,000 live connections. If the mean residence time for an admitted exchange is 100 ms across the same boundary, the request rate implies about 1,200 exchanges in flight. Both are applications of Little's Law in a stable system. A pool can have room for more sockets and still saturate stream slots, data buffers, workers, or the queue to an upstream service. The [connection cost Field Note](/field-notes/tcp-connection-costs/) works through the underlying budgets.

## Failure and recovery

<div class="table-scroll" role="region" aria-label="HTTP failure scenarios and mitigations" tabindex="0">

| Symptom | What may have failed | Operational response |
| --- | --- | --- |
| HTTP/3 attempts stall on some networks | A firewall or network path drops UDP. A published alternative can also be stale. | Keep a working HTTPS path over TCP. Measure fallback delay and stop advertising unreachable endpoints during rollback. |
| The first request after an idle period fails | The peer or an intermediary closed an idle connection between pool uses. | Coordinate idle limits, discard failed connections, and retry only when the operation and remaining deadline permit it. |
| A request times out after reaching the origin | The response was lost or the origin was slow. The operation may already have completed. | Bound retries with a shared deadline and retry budget. For retriable writes, have the service persist operation identifiers alongside the effect. |
| One slow download harms neighboring requests | The exchange uses buffer space, stream slots, or connection credit. The link can also be congested. | Bound buffering and concurrent streams, cancel abandoned work, and isolate workload classes when measurements justify it. |
| New connections fail during certificate rotation | The certificate name, chain, validity, or trust differs across endpoints or client groups. | Probe the public name in each region, monitor handshake failures and expiry, and roll the certificate update out in stages. |
| Deploying an edge instance interrupts active requests | Many streams share the connection being retired. | Drain with the protocol's shutdown signal, stop assigning new work, and give admitted exchanges time to finish within a deadline. |

</div>

HTTP/2 and HTTP/3 both use `GOAWAY` for graceful shutdown. A connection failure without a useful shutdown signal can leave requests in an uncertain state. A safe read can often retry within its remaining budget. With a write, a lost response leaves open the possibility that it committed. For those endpoints, the service must define retry behavior, ideally with an operation identifier stored atomically with the outcome or a way to check status. A retry budget across layers prevents independent clients and gateways from multiplying load when the origin is already struggling. [HTTP retry semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2), [HTTP/2 GOAWAY](https://www.rfc-editor.org/rfc/rfc9113.html#section-6.8), [HTTP/3 shutdown](https://www.rfc-editor.org/rfc/rfc9114.html#section-5.2)

## What to measure before an upgrade

Break down first byte latency into name resolution, connection setup, pool wait, time at the edge and origin, and time returning the response. A client can observe a fast first byte while the rest of a large body finishes slowly, so record completion time too. Compare connection attempts and successes by negotiated HTTP version, region, and client network. Include traffic that attempted QUIC and fell back to TCP. A dashboard built from successful HTTP/3 requests alone hides the setup delay paid by the fallback group.

On the server, monitor new connections per second, requests per connection, resets, active streams, buffer use, and CPU usage at the TLS endpoint. A Senior engineer debugging slow inventory calls can trace an exchange from pool wait through first byte and completion. A Staff engineer deciding whether to change the protocol also asks which hop owns the connection, how packets find that owner, how long instances take to drain, and how much work disappears when an endpoint is lost. The rollout needs a comparison across similar client and network groups and a tested rollback. Those checks can matter more than a faster median in a single region.

## What has changed since HTTP/3 was standardized

The HTTP/3 specification arrived in 2022. Domain Name System (DNS) HTTPS records followed in 2023 and can advertise connection parameters, including support for `h3`, before the first HTTP response. An HTTP alternative service advertisement can also tell a client about HTTP/3, typically after a successful first exchange. When a client supports DNS discovery, it can attempt QUIC sooner. Client support, UDP reachability, caching, and fallback still affect the outcome. [HTTP/3 discovery](https://www.rfc-editor.org/rfc/rfc9114.html#section-3), [RFC 9460](https://www.rfc-editor.org/rfc/rfc9460.html)

RFC 9218 specified urgency and incremental delivery signals in 2022. A 2024 measurement study across major browser engines and 12 HTTP/3 endpoints found that scheduling and support varied. A page can signal that a small stylesheet should arrive before a large image. The result depends on the sender's scheduler. A separate example comes from Cloudflare's 2025 account of testing congestion control changes on its free tier QUIC traffic. Both examples show how implementation choices can change delivery on the same protocol. The observations belong to the environments where they were measured. [RFC 9218](https://www.rfc-editor.org/rfc/rfc9218.html), [HTTP/3 prioritization study](https://research.edm.uhasselt.be/~mwijnants/pdf/herbotsANRW2024.pdf), [Cloudflare's congestion control experiments](https://blog.cloudflare.com/how-cloudflare-uses-the-worlds-greatest-collection-of-performance-data/)

Encrypted Client Hello (ECH), published as RFC 9849 in March 2026, encrypts sensitive portions of the opening TLS message, including the real server name when ECH succeeds. Destination IP addresses can remain visible, and plaintext DNS can reveal the target name. Evaluate ECH compatibility and deployment separately from TLS 1.3 or HTTP/3. [RFC 9849](https://www.rfc-editor.org/rfc/rfc9849.html#section-10)

## Choosing a protocol for a particular hop

<div class="table-scroll" role="region" aria-label="HTTP version trade-offs" tabindex="0">

| Protocol | Suitable conditions | Costs to account for |
| --- | --- | --- |
| HTTP/1.1 | Compatibility or a controlled hop with modest concurrency | More connections for parallel work, plus response order constraints when pipelining |
| HTTP/2 | Many simultaneous exchanges on a reliable path over TCP | Shared loss recovery, stream limits, and larger failure impact per connection |
| HTTP/3 | A measured gain on paths with frequent reconnects, packet loss, or network changes | UDP reachability, fallback, routing of connection state, and QUIC runtime costs |

</div>

For an exchange that missed its latency target, record the requested operation, the cost of obtaining a secure connection, what held up the bytes or work, and which other exchanges could fail with that connection. An inventory request waiting behind a lost TCP segment is a candidate for HTTP/3. The same request waiting behind a database lock calls for a change at the origin.

## Further reading

- [RFC 9110, HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) defines the meaning of methods, response codes, and fields across versions.
- [RFC 9112, HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112.html) specifies message lengths, persistence, and pipelining.
- [RFC 9113, HTTP/2](https://www.rfc-editor.org/rfc/rfc9113.html) describes the frame format, stream states, and flow control.
- [RFC 9114, HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html) maps HTTP exchanges onto QUIC and describes discovery, shutdown, and fallback.
- [RFC 8446, TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html) walks through a full handshake, session resumption, and early data.
- [RFC 8470, Using Early Data in HTTP](https://www.rfc-editor.org/rfc/rfc8470.html) explains how HTTP endpoints handle replay concerns and the 425 response.
- [RFC 9000, QUIC Transport](https://www.rfc-editor.org/rfc/rfc9000.html) describes independent streams, path validation, and connection migration.
- [RFC 9204, QPACK](https://www.rfc-editor.org/rfc/rfc9204.html) shows why compressed headers can reintroduce a dependency between streams.
- [RFC 9460, DNS Service Binding and HTTPS Records](https://www.rfc-editor.org/rfc/rfc9460.html) describes how clients can discover connection options before exchanging HTTP messages.
- [RFC 9849, Encrypted Client Hello](https://www.rfc-editor.org/rfc/rfc9849.html) defines what information the opening TLS message can hide and where that protection ends.
- [Herbots et al., HTTP/3’s Extensible Prioritization Scheme in the Wild](https://research.edm.uhasselt.be/~mwijnants/pdf/herbotsANRW2024.pdf) measures how production endpoints differ when they schedule streams.
- [Amazon CloudFront Origin Settings](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesOrigin.html) shows how one edge service negotiates the origin protocol independently.
