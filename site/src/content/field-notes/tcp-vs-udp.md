---
title: "TCP vs UDP by Delivery Contract"
description: "Follow the same loss through TCP, UDP, and QUIC. Learn when order matters, when recovery costs too much, and what to measure before changing a production transport."
date: 2026-12-13T06:12:18Z
topic: "Computer Networking Fundamentals"
socialTitle: "TCP vs UDP by Delivery Contract"
socialDescription: "Choose what to recover, what can wait, and where to put the state."
tags: [networking, tcp, udp, quic, congestion-control]
featured: true
draft: false
---

A voice call can play through a missing piece of audio. A service receiving a recording for storage needs the missing bytes before it can validate the file. Both transfers can cross the same network and lose the same packet. The transport choice follows from what the receiver can do with the data that arrives next.

The Transmission Control Protocol (TCP) delivers an ordered stream of bytes. The User Datagram Protocol (UDP) delivers individual messages called datagrams, with timing, recovery, and ordering policy left to the protocol above it. QUIC uses UDP and can supply ordered streams with separate delivery queues, alongside datagrams when both endpoints support them. Start by deciding what must arrive, which units must wait for one another, and when data loses its value. [RFC 9293, TCP](https://www.rfc-editor.org/rfc/rfc9293.html#section-2.2), [RFC 768, UDP](https://www.rfc-editor.org/info/rfc768/), [RFC 9000, QUIC](https://www.rfc-editor.org/rfc/rfc9000.html#section-2), [RFC 9221, QUIC datagrams](https://www.rfc-editor.org/rfc/rfc9221.html).

## One missing packet, two useful outcomes

Start with an open TCP connection. A voice sender puts a length and a timestamp in front of each audio frame and writes the result to the socket. On a quiet link the frames arrive in order and the receiver can reconstruct the records. A TCP read can return a partial record or several records at once. The length field lets the receiver parse either result. [RFC 9293, segmentation and application writes](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.7).

Suppose the sender records frame A at 0 milliseconds and frame B at 20 milliseconds. Each frame has 80 milliseconds from capture to scheduled playback. A packet containing A is lost. B reaches the receiver’s transport at 50 milliseconds. If the missing bytes are repaired at 120 milliseconds, a TCP application receives both frames too late for their scheduled slots. The 120 millisecond timestamp is illustrative. Recovery time on a real connection depends on the traffic and the loss detector.

~~~mermaid
sequenceDiagram
    accTitle: TCP and UDP delivery after the same loss
    accDescr: Frame A is lost. The bytes for B arrive at 50 milliseconds. TCP delivers B after the repair at 120 milliseconds. A UDP receiver can schedule B for 100 milliseconds.
    participant S as Sender
    participant R as Receiver
    alt TCP
        S--xR: A is lost
        S->>R: B arrives at 50 ms
        Note over S,R: B waits at transport
        S->>R: Repair arrives at 120 ms
        Note over S,R: B misses playback at 100 ms
    else UDP
        S--xR: A is lost
        S->>R: B arrives at 50 ms
        Note over S,R: Conceal A and play B at 100 ms
    end
~~~

*An earlier gap delays later TCP bytes on the same connection. This is head of line blocking. In the UDP run, the receiver uses a sequence number and playback timestamp to schedule B.*

The UDP receiver can keep B for its playback slot. It still needs a way to fill A’s missing slot, perhaps with a short estimate of the sound, and it can discard late duplicates. This works when later frames can be decoded despite the gap. If B depends on A, the codec or application needs a repair strategy, such as periodic refresh frames. Interactive media systems also estimate jitter, the variation in arrival time. A larger playback buffer absorbs more variation and adds a corresponding delay to the call. [RFC 8836, congestion control requirements for interactive media](https://www.rfc-editor.org/rfc/rfc8836.html).

For the file upload, buffering B until A arrives preserves data the receiver still needs. If the storage service must survive a crash, its response needs to reflect the application’s durability contract. A transport acknowledgment establishes progress at the receiving TCP endpoint. A successful upload response can establish that the receiver validated and durably stored the complete file, if the service defines that behavior. [RFC 9293, sequence numbers and acknowledgments](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.4).

## TCP keeps track of bytes, gaps, and sending limits

TCP normally uses a three message handshake. A synchronization request, SYN, is answered by a synchronization request with an acknowledgment, SYN with ACK. A final ACK acknowledges the reply. Each direction has its own sequence space. After receiving all bytes through position 999, a receiver can acknowledge position 1000 as the next byte it expects. If it has also received bytes 1200 through 1399, a negotiated Selective Acknowledgment (SACK) option can report the range `[1200, 1400)` while the cumulative acknowledgment stays at 1000. The sender keeps unacknowledged data available and can repair the missing range without resending the range the receiver already has. [RFC 9293, establishing a connection](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.5), [RFC 2018, TCP Selective Acknowledgment](https://www.rfc-editor.org/rfc/rfc2018.html).

A sender that waited for an acknowledgment after every segment would spend much of its time idle. TCP can have many bytes in flight. The receiver’s advertised window limits how far the sender may advance based on receive capacity. The congestion window reflects what the sender’s congestion controller allows on the path. In a steady exchange these two windows bound flight size, and outstanding data consumes part of that allowance. Loss detection can use evidence from later acknowledgments or fall back to a timer. Losing the last segment of a short response can leave the sender with little feedback and make a probe or timer important. [RFC 5681, TCP congestion control](https://www.rfc-editor.org/rfc/rfc5681.html#section-3), [RFC 8985, time based loss detection and tail loss probes](https://www.rfc-editor.org/rfc/rfc8985.html).

Flight size matters for throughput. On a path with 200 megabits per second of available capacity and a round trip time (RTT) of 60 milliseconds, an ideal sender needs about `200,000,000 × 0.060 ÷ 8 = 1,500,000 bytes` outstanding to keep the path busy. With an effective window of 300,000 bytes, the window limited payload rate is about 40 megabits per second under the same assumptions. This calculation excludes headers, loss, and receiver processing. Check both windows and application demand before attributing low throughput to link capacity. [RFC 7323, high performance TCP extensions](https://www.rfc-editor.org/rfc/rfc7323.html#section-1.1).

## UDP preserves each message

The UDP header carries a source port, a destination port, a length, and a checksum. Sending a datagram needs no UDP handshake. The destination port helps the operating system dispatch an arriving message to a socket. A receiver sees each delivered datagram on its own. On Linux a receive buffer too small for the message can truncate it, and a full socket queue can cause a drop after the datagram reaches the host. A successful local send establishes that the local stack accepted the message. [RFC 768, UDP](https://www.rfc-editor.org/info/rfc768/), [Linux UDP socket behavior](https://man7.org/linux/man-pages/man7/udp.7.html).

A small request and response protocol can add a request ID, one deadline, and a bounded retry policy. The original request and its retry can both run. A read can often tolerate that with a rate limit. A command that changes state needs an application rule for recognizing a repeated operation and returning its prior result. That rule also applies after a TCP connection breaks, since the response to a completed operation could be the data that was lost. [RFC 8085, reliability and congestion guidance](https://www.rfc-editor.org/rfc/rfc8085.html#section-3), [RFC 9110, idempotent methods](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2).

The path maximum transmission unit (MTU) is the largest Internet Protocol (IP) packet that can cross the path without IP fragmentation. Headers take part of that space, and a tunnel can leave less room still. If IPv4 fragments a datagram, the receiver needs every fragment to reassemble it. An IPv6 router drops a packet too large for the next link and sends a Packet Too Big message. Only the sender can fragment it. A datagram protocol can size its messages for the path, use feedback or packetization layer probes when supported, and give large transfers a stream based path. Pacing spreads sends across time, and a congestion response lowers the rate when signals indicate the path cannot carry it. [RFC 8085, message size and congestion guidance](https://www.rfc-editor.org/rfc/rfc8085.html#section-3), [RFC 8200, IPv6 packet size](https://www.rfc-editor.org/rfc/rfc8200.html#section-5), [RFC 8899, datagram packetization layer MTU discovery](https://www.rfc-editor.org/rfc/rfc8899.html).

## QUIC moves the order boundary to the stream

Hypertext Transfer Protocol version 2 (HTTP/2) lets many requests share a connection. They still share one TCP byte stream. If an image’s bytes occupy a missing range, a later application programming interface (API) response can be present in the receiver’s TCP buffer and remain invisible to HTTP/2. Opening several TCP connections can separate those delivery queues, with extra handshakes, socket state, and separate congestion controllers. [RFC 9113, HTTP/2 streams](https://www.rfc-editor.org/rfc/rfc9113.html#section-5), [RFC 9317, transport effects on media](https://www.rfc-editor.org/rfc/rfc9317.html#section-6.3).

QUIC maintains separate byte offsets and receive state for each stream. Its packet numbers identify transmissions. When a packet is lost, stream data that needs repair can be carried in a new packet with a new number. Suppose that the lost packet holds only image data. The API stream can advance as soon as all bytes it needs have arrived. When the lost packet holds data from both streams, both may wait for repair. The streams share path capacity and the connection’s congestion controller, and an application can introduce its own dependencies across streams. [RFC 9000, stream multiplexing](https://www.rfc-editor.org/rfc/rfc9000.html#section-12.4), [RFC 9002, loss detection and congestion control](https://www.rfc-editor.org/rfc/rfc9002.html#section-3).

~~~mermaid
flowchart TD
    accTitle: The scope of a transport gap
    accDescr: An image loss delays later API bytes in a shared TCP stream. With separate QUIC streams, the same loss delays the image stream and leaves the API stream eligible for delivery.
    T["HTTP/2 over one TCP connection"] --> TG["Missing image bytes in the shared stream"]
    TG --> TW["Later API bytes wait for repair"]
    TW ~~~ Q["HTTP/3 over one QUIC connection"]
    Q --> QG["Only the image stream loses bytes"]
    QG --> QA["Image waits<br/>Complete API data can be read"]
~~~

*Assume the loss contains only image bytes. The API response can progress on QUIC because its bytes are complete on its own stream.*

HTTP/3 maps HTTP onto QUIC’s secure transport. A QUIC connection can also carry a negotiated DATAGRAM frame for a message that expires quickly. The receiver can acknowledge the packet containing the frame, and the sender accounts for that traffic in congestion control. Loss of the frame does not trigger retransmission. A protocol can send reliable control messages and disposable updates through the same connection if both endpoints support that use of datagrams. An ordinary HTTP/3 download uses reliable streams. [RFC 9114, HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html#section-2), [RFC 9221, datagram behavior](https://www.rfc-editor.org/rfc/rfc9221.html#section-5).

<div class="table-scroll" role="region" aria-label="Transport delivery contracts" tabindex="0">

| Transport | Delivery and ordering | Work left to the application or operator |
| --- | --- | --- |
| TCP | Reliable bytes in order within each connection direction while the connection makes progress | Define message framing and operation outcomes. Budget for sockets, recovery queues, and reconnects. |
| UDP | Individual datagrams may be lost, duplicated, or reordered | Define useful lifetime, pacing, packet size, security, and any recovery or ordering. |
| QUIC streams | Reliable bytes ordered within each stream. Congestion control is shared. | Assign related work to streams, limit concurrent work, and check availability of the UDP path. |
| QUIC datagrams | Messages can be lost or reordered. They share the connection’s protection and congestion budget. | Negotiate support and define expiry, handling of gaps, and receipts that matter to the application. |

</div>

## Failure modes show which layer needs to act

<div class="table-scroll" role="region" aria-label="Common transport failures and design responses" tabindex="0">

| Observation | Likely causes to distinguish | Design response |
| --- | --- | --- |
| A request times out after reaching the server | The operation may still be running or may have completed before the response was lost | Give attempts an end to end deadline. Use a stable operation ID and durable deduplication where repeating an operation could apply a change twice. |
| Small datagrams work and larger ones stall | The path may have a smaller MTU, a tunnel may reduce available space, or fragmented packets may be dropped | Test realistic access paths and packet sizes. Set a conservative size budget and verify the fallback for larger data. |
| Audio gets older while packets keep arriving | A local queue is growing, the access link is congested, or the playback buffer holds too much | Track queueing and lateness separately. Lower the media rate under congestion and discard work after its deadline. |
| QUIC fails on a particular access network | A firewall may block UDP, a middlebox may forget an idle flow, or the path may change | Track setup failure and fallback. Where appropriate, try HTTP over TCP within the same operation deadline. Validate a new QUIC path before relying on it. |

</div>

A quiet socket gives limited evidence during a partition. TCP can report a reset when a peer responds after losing state. A path that drops all packets can take longer to detect. A UDP receiver that sees silence cannot tell whether its peer stopped sending, the path broke, or its own process fell behind. Keep transport timers and application deadlines separate. Use an application response or a replay cursor if the caller must know how far the remote work progressed. [RFC 9293, reset processing](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.5.3), [RFC 8085, middlebox traversal](https://www.rfc-editor.org/rfc/rfc8085.html#section-3.5), [RFC 9000, migration and path validation](https://www.rfc-editor.org/rfc/rfc9000.html#section-9), [RFC 9114, connection establishment and fallback](https://www.rfc-editor.org/rfc/rfc9114.html#section-3.1).

## Scale by the state each endpoint must keep

At small scale, reuse TCP connections for ordinary request traffic. Bound the number of queued requests and connections so a slow peer cannot turn a connection pool into an unbounded wait. A datagram design also needs budgets, even if a server handles multiple peers through one UDP socket. It may hold security state per peer, a reorder buffer, a reply cache, or a mapping in a load balancer. Those resources can grow with peer count, packets per second, or queue depth depending on the protocol. [The cost of a TCP connection](/field-notes/tcp-connection-costs/), [UDP datagrams, deadlines, and delivery](/field-notes/udp-datagrams-deadlines-and-delivery/).

As traffic grows, track packets per second and processor time alongside bits per second. Two workloads with the same byte rate can impose different costs per packet. Meta reported in its 2020 QUIC deployment that batching UDP writes with Generic Segmentation Offload helped reduce processor usage. Changing transport can expose work in the kernel and in calls between the application and the kernel. Measure that work before carrying a result from one implementation or packet mix to another. [Meta Engineering on deploying QUIC](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/).

At an internet edge, identify which hop uses which protocol. A proxy may terminate HTTP/3 for the client and use a different connection to the origin. Amazon CloudFront added HTTP/3 support for viewer connections in 2022 and retained earlier HTTP versions for clients that need them. Its support for client migration illustrates how a connection ID can continue to identify the connection after a client changes networks. The far side still needs routing to the correct connection state. Migration preserves an existing connection when the endpoints retain that state. [AWS on CloudFront HTTP/3](https://aws.amazon.com/about-aws/whats-new/2022/08/amazon-cloudfront-supports-http-3-quic/), [RFC 9000, connection IDs and migration](https://www.rfc-editor.org/rfc/rfc9000.html#section-9).

Measure setup and fallback separately from request latency. Split results by negotiated protocol, network type, and fresh versus reused connections. Compare slow requests on the same workloads and paths when rolling out a change. Record TCP retransmits and connection churn, UDP socket drops and arrivals before deadline, and QUIC handshake failures and loss by path. Put processing cost per successful request and fallback delay next to those measurements. On a voice call, a packet received after playback is a network delivery and a user visible miss.

## What changed between 2022 and 2025

HTTP/3 and QUIC datagrams became Standards Track RFCs in 2022. Together they made encrypted streams and optional datagrams available as standard building blocks. In 2023 the CUBIC congestion controller, already deployed in major operating systems, was published as a Standards Track RFC for TCP. CUBIC adjusts the congestion window around its size at the last congestion event. The choice of controller governs how quickly a sender can advance while TCP’s application delivery contract stays the same. [RFC 9114, HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html), [RFC 9221, QUIC datagrams](https://www.rfc-editor.org/rfc/rfc9221.html), [RFC 9438, CUBIC](https://www.rfc-editor.org/rfc/rfc9438.html).

The Domain Name System (DNS) shows how to switch contracts by message size. A query can use UDP, and a response that cannot fit can signal truncation so the client can try TCP. General purpose DNS implementations support both transports and can choose TCP up front. In 2025, the informational RFC 9715 described constraining UDP responses to avoid IP fragmentation and using TCP where necessary. The document calls out limitations in socket options and deployment experience for some recommendations. Its size guidance is specific to DNS and its paths. [RFC 7766, DNS over TCP](https://www.rfc-editor.org/rfc/rfc7766.html#section-5), [RFC 9715, DNS fragmentation avoidance](https://www.rfc-editor.org/rfc/rfc9715.html).

Also in 2025, RFC 9868 specified a space for UDP transport options after the user payload. It gives supporting endpoints a way to add transport information while keeping the existing datagram boundary. Using those options is a separate deployment decision. Check endpoint and path support before depending on them. [RFC 9868, UDP transport options](https://www.rfc-editor.org/rfc/rfc9868.html).

## Choosing a transport in a design review

“UDP is faster” leaves out the unit being timed. A single datagram avoids a transport handshake, while a reused TCP connection may already be ready to write. Queueing, encryption, loss recovery, and recovery from path changes can account for more of the observed latency. “TCP guarantees delivery” also needs a boundary. Given a connection that continues to make progress, the receiver sees repaired bytes in order. Across a crash or a timed out operation, the application must establish intent, completion, or durability.

For a new service, start with the platform’s existing secure stream transport when requests need complete data. Consider QUIC streams when independent requests frequently share a lossy path, or when supported clients move between networks. Use a datagram policy for work with a defined deadline or replacement rule, preferably through an existing protocol that already addresses congestion and security. An engineer reviewing a rollout should also ask which endpoint owns transport state, which tenants share each connection, and which clients can reach the fallback path. For each message, compare the cost of losing it, repairing it, and making other messages wait. Those costs, measured at the application, decide whether a transport change is worth operating.

## Further reading

- The two base specifications define what an application receives over each transport. [RFC 9293, TCP](https://www.rfc-editor.org/rfc/rfc9293.html), [RFC 768, UDP](https://www.rfc-editor.org/info/rfc768/).
- UDP’s usage guide covers congestion control, message sizing, and the behavior of devices on the path. [RFC 8085](https://www.rfc-editor.org/rfc/rfc8085.html).
- Read QUIC’s stream model alongside its loss detector to see why packet numbers and stream positions differ. [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html), [RFC 9002](https://www.rfc-editor.org/rfc/rfc9002.html).
- The HTTP/3 specification explains how HTTP uses QUIC streams and how clients can fall back to HTTP over TCP. [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html).
- The QUIC datagram specification describes shared congestion control and what a packet acknowledgment establishes. [RFC 9221](https://www.rfc-editor.org/rfc/rfc9221.html).
- CUBIC’s specification explains how a TCP congestion controller grows and reduces its window. [RFC 9438](https://www.rfc-editor.org/rfc/rfc9438.html).
- The DNS guidance gives a production reason to support both datagram and stream delivery in one application protocol. [RFC 9715](https://www.rfc-editor.org/rfc/rfc9715.html).
- The UDP options specification shows where supporting endpoints can place information outside the original UDP user data. [RFC 9868](https://www.rfc-editor.org/rfc/rfc9868.html).
- Meta describes the processor and batching work behind a large deployment. [Meta Engineering on deploying QUIC](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/).
- Amazon documents a deployment at the client facing edge with connection migration and earlier HTTP versions. [AWS on CloudFront HTTP/3](https://aws.amazon.com/about-aws/whats-new/2022/08/amazon-cloudfront-supports-http-3-quic/).
