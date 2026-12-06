---
title: "UDP: Datagrams, Deadlines, and Delivery"
description: "Follow a UDP datagram through the kernel and across the network. Learn when to skip recovery, how to size and pace packets, and why QUIC adds reliability selectively."
date: 2026-12-06T18:17:06Z
topic: "Computer Networking Fundamentals"
socialTitle: "UDP: Datagrams, Deadlines, and Delivery"
socialDescription: "Learn where UDP packets disappear, when recovery costs more than it saves, and how QUIC combines reliable streams with datagrams."
tags: [networking, udp, quic, congestion-control, reliability]
featured: true
draft: false
---

A dashboard tracks a vehicle that sends a fresh position every 50 milliseconds. Suppose only the latest position matters and the display must use it within 100 milliseconds of capture. If one update disappears, the next complete position can still arrive in time. An operator's command to pause position reporting has a different contract. It needs confirmation of the outcome, and a later position cannot take its place.

The User Datagram Protocol (UDP) preserves the boundaries of messages and lets the application or a protocol above UDP decide which messages to recover. That flexibility pays off when messages differ in how long they remain useful. It also leaves both endpoints responsible for controlling traffic, handling loss, and protecting data. The timing and capacity examples below are hypothetical.

## A lost packet can make a newer position wait

The simplest implementation can send length prefixed position records over an open Transmission Control Protocol (TCP) connection. TCP gives the receiver an ordered byte stream. If bytes from an older record are missing, the TCP receiver can buffer later bytes, but the application must wait for the gap to be repaired before it can read them. That wait is called head of line blocking. It is a sensible default when later records depend on earlier ones. A complete replacement position can be useful even when its predecessor is gone. [RFC 9293, TCP](https://www.rfc-editor.org/rfc/rfc9293.html#section-2.2).

With UDP, each send can carry one complete position and its sequence number. If update 41 disappears, the receiver can use 42 immediately, then discard 41 if it arrives late. If 42 contained only a change relative to 41, skipping 41 would leave the receiver without a usable position. The message format therefore matters as much as the transport. Complete snapshots make loss easy to tolerate. Deltas save bytes but need a recovery policy, such as sending periodic full snapshots.

```mermaid
sequenceDiagram
    participant S as Position sender
    participant R as Display
    S->>R: Position 40 arrives
    S--xR: Position 41 is lost
    S->>R: Position 42 arrives before its deadline
    Note over R: Show 42 without waiting for 41
```

*Each position is a complete snapshot, so losing one update does not prevent the display from using the next.*

A single socket on a quiet network is enough to try this design. Under load, a receiver can fall behind, the path can lose or reorder datagrams, and a sender without feedback can make congestion worse. Sequence numbers describe which updates are missing. They do not tell the sender which rate the path can sustain. [RFC 8085, UDP usage guidelines](https://www.rfc-editor.org/rfc/rfc8085.html#section-3.1).

## What travels on the wire

The Internet Protocol (IP) carries packets between hosts. UDP adds source and destination ports, which help the receiving operating system deliver traffic to the correct socket. Its header has four fields of two bytes each: source port, destination port, length, and checksum. The length counts the header and payload together. The checksum covers the UDP header and payload plus selected IP information, including the addresses, through a structure called the pseudo header. It detects many transmission errors and misdelivery cases. Cryptographic authentication requires a separate mechanism. A zero checksum can represent an omitted checksum in IPv4. IPv6 normally requires the checksum, with limited exceptions for specific tunnels. [RFC 768, UDP](https://www.rfc-editor.org/rfc/rfc768.html), [RFC 8200, IPv6](https://www.rfc-editor.org/rfc/rfc8200.html#section-8.1).

An application can bind a socket to a local address and port, then send to a peer with `sendto`. Calling `connect` on a UDP socket can set a default peer and restrict which peer's datagrams the socket receives. This changes local socket behavior without a UDP handshake. A successful send indicates that the local stack accepted the datagram for sending. Delivery, reading, and processing at the remote end are separate events. [Linux UDP socket documentation](https://man7.org/linux/man-pages/man7/udp.7.html).

```mermaid
flowchart LR
    A["Sender application"] --> B["UDP socket and IP output"]
    B --> C["Network path"]
    C --> D["Receiver IP and UDP"]
    D --> E["Socket receive queue"]
    E --> F["Receiver reads one message"]
```

*The receiving application gets a message only after the operating system accepts it and finds room in the socket queue.*

On receipt, the stack processes the IP packet, reassembles fragments when needed, and uses protocol, address, and port information to select a socket. A full socket queue can drop new arrivals even if the network delivered them. Another failure is truncation: if a normal Linux UDP receive call supplies a buffer smaller than the datagram, the excess bytes are discarded. An application using `recvmsg` can inspect `MSG_TRUNC` and reject the partial message. Enlarging the socket queue and enlarging the buffer passed to a receive call address different problems. [Linux UDP receive semantics](https://man7.org/linux/man-pages/man7/udp.7.html).

## Size packets for the path

The maximum transmission unit (MTU) is the largest IP packet a link can carry without fragmentation. The path MTU is constrained by the smallest such limit along the route. On a path with a 1,500 byte IP MTU, a UDP payload can use up to 1,472 bytes with a basic 20 byte IPv4 header or 1,452 bytes with a basic 40 byte IPv6 header. Both calculations subtract the eight byte UDP header. IP options, IPv6 extension headers, tunnel headers, and encryption added by a protocol inside UDP can reduce the room available to the application. These figures describe the stated path and headers. A different path can have a smaller limit. [RFC 8085, message size guidelines](https://www.rfc-editor.org/rfc/rfc8085.html#section-3.2), [RFC 8200, packet size issues](https://www.rfc-editor.org/rfc/rfc8200.html#section-5).

Fragmentation makes an entire datagram depend on every fragment arriving. Losing one can prevent the receiver from delivering any of its payload. IPv4 routers can fragment packets when the sender permits it. IPv6 routers report an oversized packet instead, and only the source can fragment it. On Linux, the socket may report `EMSGSIZE` when it knows the send exceeds the path limit. If the path drops larger packets and the corresponding control messages never get back, small messages can work while larger messages silently fail. [RFC 8900, IP fragmentation](https://www.rfc-editor.org/rfc/rfc8900.html), [Linux path MTU behavior](https://man7.org/linux/man-pages/man7/udp.7.html).

Datagram Packetization Layer Path MTU Discovery checks packet sizes with probes whose delivery the peer can confirm at the protocol layer. Starting from a working size, the sender tests larger ones and keeps ordinary traffic within the confirmed limit. One lost probe can reflect congestion, so the algorithm uses continuing evidence, including whether smaller packets still work. When the path changes, the sender needs to confirm the size again. A fixed conservative limit is simpler for small messages. Probing buys efficiency when useful payloads are large enough to justify keeping state per path. [RFC 8899, datagram path MTU discovery](https://www.rfc-editor.org/rfc/rfc8899.html).

## Set separate limits for bandwidth, queues, and retries

Pacing spaces packets over time to avoid bursts. Congestion control adjusts the offered load in response to evidence from the path, such as loss or feedback about congestion. A steady sending rate still overwhelms a path with less available capacity. For Internet traffic, aggregate sends and retransmissions to a destination under the same congestion policy, even if several workers or sockets produce them. Receiver capacity needs its own protection. Datagrams arriving at a full socket queue do not automatically cause a UDP sender to slow down. [RFC 8085, congestion control](https://www.rfc-editor.org/rfc/rfc8085.html#section-3.1).

Suppose 10,000 devices each send 20 datagrams per second with 100 payload bytes. That is 200,000 datagrams per second and 20 MB per second of application payload in decimal units. With basic IPv4 and UDP headers, the corresponding IP rate is 25.6 MB per second before link overhead. Operations such as socket lookup and message parsing happen per message, so a host can reach its packet processing limit while link bandwidth remains available. If a worker consumes 25,000 queued datagrams per second, 2,500 messages ahead of a new arrival imply about 100 milliseconds of waiting at that constant service rate. A larger queue may absorb a burst, but it can also consume the entire freshness budget. For the dashboard, dropping superseded updates can serve readers better than accumulating a backlog.

Retry a message only while the receiver still benefits from it. A status query can have a short retry budget with backoff and randomized timing. A command with a side effect needs a durable operation ID and an application acknowledgment that describes the committed outcome. If the commit succeeds and the reply disappears, the caller must be able to retry the same ID and obtain the recorded result. An acknowledgment from a transport layer does not establish that the operation committed.

## Diagnose failure where it happens

An application observes a gap or a timeout. The fault may be on the network, in an intermediary, on the receiving host, or in the code that consumes the message. Comparison at several points narrows the diagnosis. For example, stable ingress counters and rising socket drop counts point toward host or worker capacity. A gap seen at the receiver gives no equivalent attribution on its own.

<div class="table-scroll" role="region" aria-label="UDP failure symptoms, evidence, and responses" tabindex="0">

| Symptom | Evidence to look for | Response |
| --- | --- | --- |
| Older positions overwrite newer ones | Arrival order differs from sequence order | Track the newest sequence within a sender session and discard older snapshots. Give device restarts a new session identifier. |
| Updates arrive late during a burst | Socket drops, worker saturation, or growing queue age | Pace the sender, bound the queue, and shed obsolete work before processing it. |
| Short messages work and larger ones disappear | Send size errors, or repeatable failure above a size while smaller probes succeed | Lower the datagram size and probe again after the path changes. |
| The first exchange after a quiet period fails | An idle translation or load balancer mapping expired | Expect rebinding and let the protocol revalidate or establish a new session. |
| A command times out after submission | A durable operation record exists without a corresponding client response | Retry the same operation ID within its deadline and return the recorded outcome. |

</div>

Log sequence gaps after allowing for the protocol's reordering policy. Measure useful updates delivered before their deadline, queue age, and socket drops separately. On Linux, `SO_RXQ_OVFL` can expose the socket drop count as ancillary data on received messages. Test with a slow consumer as well as with artificial loss, delay, and reordering on the path. Distinguish packet arrival at the host from application progress. Estimate update age from synchronized clocks or a timing method that does not assume both machines agree on the time. [Linux socket options](https://man7.org/linux/man-pages/man7/socket.7.html).

## Scale the socket and keep each session with its owner

A single receiver can start with a bounded queue and a small worker pool. When measurements show that transitions between the application and kernel dominate, Linux can send several messages with one system call. Generic Segmentation Offload (GSO) can move segmentation of a grouped send to a later stage in the stack or to a capable network interface. The wire still carries individual datagrams. Cloudflare's QUIC transmission experiments illustrate why combining batching and segmentation can help the send path. Batch size is also a latency choice, since waiting to fill a batch can delay an otherwise ready message. [Cloudflare's UDP transmission measurements](https://blog.cloudflare.com/accelerating-udp-packet-transmission-for-quic/).

Adding hosts introduces a question of ownership. AWS Network Load Balancer chooses a UDP target from the protocol, source and destination addresses, and source and destination ports. It maintains flow state with a fixed 120 second idle timeout. The next packet after expiry can be assigned to another backend. A change to the client's address or port, such as after Network Address Translation (NAT) rebinding, also changes the hash inputs. That behavior works for independent exchanges that any healthy backend can handle. A session with state on one backend needs a routing identifier that survives an address change, or a protocol that can resume on a different backend. The UDP header by itself provides neither. [AWS target selection](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/introduction.html), [AWS UDP flow timeout](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/network-load-balancers.html#connection-idle-timeout).

At regional scale, place sessions near clients when latency matters, and decide how they recover if the region or owner disappears. Moving an address to another region does not move session keys, sequence history, or committed commands. A useful recovery boundary is to rebuild replaceable positions from new snapshots and recover committed commands through durable state. On planned rollout, keep established sessions on an old worker until they drain, or arrange an explicit resumption path. On a crash, routing alone cannot restore state that existed only in memory.

## Choose delivery semantics per message

The Domain Name System (DNS) is a useful classical example. A short lookup can fit in one UDP request and one reply. The client matches the response to its query and handles a timeout. A server can mark a response as truncated so the client can retry over TCP. A resolver that expects a larger response can choose TCP up front and reuse a connection. The tradeoff is between carrying a small exchange with little setup and keeping transport state to handle larger exchanges predictably. [RFC 7766, DNS over TCP](https://www.rfc-editor.org/rfc/rfc7766.html).

QUIC uses UDP as a carrier and implements its own connection state, packet acknowledgment, loss recovery, congestion control, and encryption using Transport Layer Security (TLS). Reliable streams deliver bytes in order within each stream. Losing bytes for one stream does not by itself withhold already deliverable bytes on another stream. A lost packet can contain data from several streams, and all streams on the path still share a congestion budget. The optional QUIC DATAGRAM extension lets replaceable messages share the connection's security and congestion control without transport retransmission. A datagram can wait for send capacity or be dropped, and a successful packet acknowledgment is independent of application processing. [RFC 9000, QUIC](https://www.rfc-editor.org/rfc/rfc9000.html), [RFC 9002, loss and congestion control](https://www.rfc-editor.org/rfc/rfc9002.html), [RFC 9221, QUIC DATAGRAM](https://www.rfc-editor.org/rfc/rfc9221.html).

```mermaid
flowchart LR
    A["Operator commands"] --> B["Reliable QUIC stream"]
    C["Replaceable positions"] --> D["QUIC DATAGRAM frames"]
    B --> E["One secure QUIC connection"]
    D --> E
    E --> F["UDP datagrams on the path"]
```

*Reliable commands and disposable position updates can share a connection while following different recovery rules.*

<div class="table-scroll" role="region" aria-label="Comparison of UDP, TCP with TLS, and QUIC" tabindex="0">

| Transport choice | Delivery contract | Where the work lands |
| --- | --- | --- |
| UDP with an application protocol | Message boundaries with application defined recovery and ordering | The protocol supplies integrity protection, congestion feedback, and any retry or session rules it needs. |
| TCP with TLS | Secure ordered byte stream | Application code frames messages. Missing bytes can delay all later bytes on the connection. |
| QUIC with reliable streams and optional datagrams | Ordered bytes per stream, with optional messages that can be lost | The QUIC implementation handles transport recovery and path feedback. Deployment must support UDP reachability and route sessions correctly. |

</div>

UDP removes a transport handshake for a plain send. It does not remove the cost of an authenticated session, pacing, or application retries. For traffic that needs reliable ordered delivery on one stream, the TCP option often gives the simplest operational model. When a single authenticated session carries several unrelated streams or a mix of reliable and disposable messages, QUIC can express those needs directly. Measure the fraction of messages delivered and still useful, alongside CPU and tail latency. Comparing only the first packet misses most of the tradeoff.

## Changes since 2022

HTTP/3 and QUIC DATAGRAM became standards in 2022. HTTP/3 maps web requests onto QUIC streams, while the extension gives application protocols a way to carry disposable messages in the same secure connection as reliable data. The HTTP/3 specification calls for falling back to an HTTP version over TCP when UDP connectivity prevents establishment. During a rollout, distinguish the effect of the transport from time spent trying and then abandoning it. [RFC 9114, connection establishment](https://www.rfc-editor.org/rfc/rfc9114.html#section-3.1), [RFC 9221](https://www.rfc-editor.org/rfc/rfc9221.html).

Cloudflare described its approach to graceful UDP server restarts in 2025. Its tool programs Linux socket selection with extended Berkeley Packet Filter (eBPF) and maintains routing information for flows during process changes. Established traffic can keep reaching the old processes that hold session state while a new generation accepts new traffic. This addresses a deployment problem created by stateful protocols over shared UDP listener ports. A simple independent request service has less reason to carry that coordination machinery. [Cloudflare's graceful restart design](https://blog.cloudflare.com/quic-restarts-slow-problems-udpgrm-to-the-rescue/).

In 2025, RFC 9868 standardized a way to place UDP transport options after the user data within the IP datagram. Its companion RFC 9869 specifies how those options support path size probes and confirmation. These standards give implementations another place to put that mechanism. For any rollout, verify peer support and behavior across real paths before depending on the options. The existence of a specification alone gives no deployment coverage. [RFC 9868, UDP options](https://www.rfc-editor.org/rfc/rfc9868.html), [RFC 9869, path discovery with UDP options](https://www.rfc-editor.org/rfc/rfc9869.html).

## Draw the boundary before choosing UDP

At the socket, the key decisions are message size, receive capacity, and how to handle missing or reordered updates. At the service level, ask who owns session state during a rollout, how the client reacts when a path blocks UDP, and how side effects survive a retry to another region. Checksums cannot identify the sender. Authenticate state changes, cap queue and session costs, and validate return reachability before sending large replies to a newly observed address. QUIC includes an address validation mechanism and limits responses before validation. [RFC 8085, security considerations](https://www.rfc-editor.org/rfc/rfc8085.html#section-6), [RFC 9000, address validation](https://www.rfc-editor.org/rfc/rfc9000.html#section-8).

For each message, write down when it expires, who should recover it if it goes missing, and what evidence counts as completion. A complete position may expire before another transmission would arrive. An operator command can remain necessary after the network session ends. Those answers determine where to put the recovery policy and which state must outlive the socket.

## Further Reading

- [RFC 768, UDP](https://www.rfc-editor.org/rfc/rfc768.html) specifies the original header, length, and checksum.
- [RFC 8085, UDP usage guidelines](https://www.rfc-editor.org/rfc/rfc8085.html) describes responsibilities for congestion, message size, middleboxes, and security.
- [RFC 8899, datagram path MTU discovery](https://www.rfc-editor.org/rfc/rfc8899.html) explains how to confirm safe packet sizes with probes.
- [Linux UDP socket documentation](https://man7.org/linux/man-pages/man7/udp.7.html) covers truncation, error queues, path MTU behavior, and segmentation.
- [RFC 7766, DNS over TCP](https://www.rfc-editor.org/rfc/rfc7766.html) shows why a protocol built around short UDP exchanges also needs a stream transport.
- [RFC 9000, QUIC](https://www.rfc-editor.org/rfc/rfc9000.html) specifies streams, connection identifiers, migration, and address validation.
- [RFC 9221, QUIC DATAGRAM](https://www.rfc-editor.org/rfc/rfc9221.html) defines which delivery, congestion, and security properties these messages inherit.
- [AWS Network Load Balancer flow behavior](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/network-load-balancers.html#connection-idle-timeout) shows how an intermediary can maintain session affinity for connectionless traffic.
- [Cloudflare's graceful UDP restarts](https://blog.cloudflare.com/quic-restarts-slow-problems-udpgrm-to-the-rescue/) describes how to keep traffic with the process that still owns its state.
- [RFC 9868, UDP options](https://www.rfc-editor.org/rfc/rfc9868.html) specifies the option layout and explains how it interacts with legacy receivers.
