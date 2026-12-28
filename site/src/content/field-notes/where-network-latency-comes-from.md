---
title: "Where Network Latency Comes From"
description: "Follow an HTTPS request through distance, handshakes, queues, packet loss, and host scheduling, then measure which delays land on the critical path."
date: 2026-12-27T23:56:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, latency, tcp, quic, observability]
featured: true
draft: false
socialImage:
  src: "/social/where-network-latency-comes-from.png"
  alt: "Two request timelines show handshake, request and response, and loss recovery time"
  width: 1200
  height: 630
---

A client sends a 64 byte remote procedure call (RPC) to read a product's availability. With a ready connection in the same data center, the call can finish in under 1 ms. Across availability zones (AZs), a single exchange might spend 1 to 2 ms on the network alone. On some intercontinental routes that exchange takes 70 to 150 ms. The exact numbers depend on the endpoints and route. The same operation can occasionally take several hundred milliseconds or seconds when a queue fills, a packet goes missing, or a deadline permits another attempt. A request's size explains only part of its duration. Its critical path, the sequence of dependent events that have to finish before the user can proceed, explains where the time goes. [AWS network measurements by zone and region](https://aws.amazon.com/blogs/networking-and-content-delivery/monitoring-aws-global-network-performance/)

## Start with one call

The first implementation can use a normal HTTPS client, a nearby server, and one elapsed time measured from just before the call until the body has been read. A single process serving nearby clients at low load may need little more. The number becomes hard to act on when one client already has a connection and another must create one, or when the server log starts after a request has waited for a worker.

A useful first split is time spent reaching a ready connection, time from sending the request to receiving the first response byte, and time from that byte to the end of the response. Time to first byte (TTFB) here means elapsed time from the start of the client measurement. With a pool, the clock should start before the caller asks to borrow capacity. With a buffered or streaming response, record when the caller can use the first meaningful result as well as when bytes arrive.

A round trip time (RTT) measures travel to the peer and back at a specified layer. The RTT estimated by a Transmission Control Protocol (TCP) sender includes the behavior of the acknowledgment path. An application exchange also waits for work at the far end. A request asks for bytes, a TCP acknowledgment (ACK) confirms transport receipt, and a response tells the application something about the operation. They have different clocks.

## A budget for a cold and a reused connection

Suppose the 64 byte request yields a 48 KiB response from a service 80 ms away in round trip terms. Use an illustrative symmetric path with about 39 ms of propagation and 1 ms of link, device, and host work in each direction. Assume Domain Name System (DNS) resolution takes 8 ms, the server waits 1 ms for kernel receive and worker dispatch and 2 ms in its service queue, then spends 3 ms preparing the response. The security handshake here uses Transport Layer Security (TLS) 1.3. The 1 ms for far end dispatch is counted with server time, after the outward path has delivered the request to the host. Use a fast link whose payload drain adds about 1 ms at the end, and suppose the cold response needs two extra round trips for congestion window growth. The client has no local backlog. These numbers are a budget for one example.

<div class="table-scroll latency-table" tabindex="0" role="region" aria-label="Cold and reused HTTPS request budget in milliseconds">

| Phase | Cold | Reused |
| --- | --- | --- |
| DNS resolution | 8 ms | 0 ms |
| TCP setup | 80 ms | 0 ms |
| TLS 1.3 setup | 80 ms | 0 ms |
| Request travels to server host | 40 ms | 40 ms |
| Dispatch, queue, and handler | 6 ms | 6 ms |
| First response byte travels back | 40 ms | 40 ms |
| Additional ACK clocked flights | 160 ms | 0 ms |
| Remaining transfer at line rate | 1 ms | 1 ms |
| **First byte / complete** | **254 / 415 ms** | **86 / 87 ms** |

</div>

<figure>
  <a href="/images/field-notes/network-latency/waterfall-en.svg" title="View full size"><img src="/images/field-notes/network-latency/waterfall-en.svg" width="640" height="640" loading="lazy" decoding="async" alt="The cold request spends 8 ms on DNS, 80 each on TCP and TLS, 86 on reaching the first byte, 160 on additional flights, and 1 on the final drain. Reuse keeps only the 86 ms exchange and 1 ms drain." /></a>
  <figcaption>Figure 1. Both calls do the same application work. On the cold connection, setup delays the first byte and the initial congestion window delays completion.</figcaption>
</figure>

The cold connection in this model can put about 14.6 KB in its first response flight, then about 29.2 KB in the next, leaving some of the response for a third flight. A flight is the data that can be outstanding before more acknowledgments arrive. Real senders release bytes as individual ACKs return. TLS records and headers consume space, ACK behavior varies, and bytes from the handshake can affect the available window. The reused connection here has enough window and receiver credit to send the body in one pass. An idle or busy multiplexed connection can have different headroom. Reuse and pool wait deserve separate measurements. [TCP initial window, RFC 6928](https://www.rfc-editor.org/rfc/rfc6928.html) · [Connection Pools in Production](/field-notes/connection-pools/) · [Keep-Alive: Reuse, Probes, and Timeouts](/field-notes/keep-alive-reuse-probes-and-timeouts/)

The rows add up here because the model treats them as consecutive critical path intervals. In a trace, speculative DNS can overlap application work, a proxy can stream while its upstream is still sending, and a fanout can wait on many calls at once. Add elapsed intervals only where they are sequential. For a forward path that differs from the return path, budget the two directions separately.

## Four costs on the packet path

**Propagation** is the time between putting a signal on the medium and seeing it at the other end. Light travels about 300 km/ms in vacuum. The effective group index of common single mode fiber is about 1.47, putting the speed at about 200 km/ms. For endpoints 6,000 km apart along a great circle, that gives a straight fiber RTT floor of roughly 60 ms. At a path stretch of 1.3× to 2×, that becomes roughly 78 to 120 ms before queueing. This is an illustrative range. Cable landings, terrain, conduits, and interprovider routing under Border Gateway Protocol (BGP) policy all affect the path. One study of US terrestrial routes compared a median 1.3× conduit path estimate with an earlier empirical rule of thumb of 2.1× for Internet latency relative to straight fiber. A transoceanic route needs its own measurement. [Fiber specification](https://brightspotcdn.byu.edu/c5/a3/eaf794ab47889d39559a4fac1e68/smf28.pdf) · [Dissecting Latency in the Internet's Fiber Infrastructure](https://arxiv.org/abs/1811.10737)

**Serialization**, also called transmission delay, is the time to clock the bits onto a link. For a packet of *L* bytes on a link with rate *R* bits per second it is 8*L* / *R* seconds, before framing overhead. A 1,500 byte packet takes 12 µs at 1 Gb/s and 1.2 ms at 10 Mb/s. A 9,000 byte packet takes 72 µs and 7.2 ms, respectively. The maximum transmission unit (MTU) limits the largest IP packet the link can carry. Jumbo MTUs can reduce packet processing per byte on a fabric that supports them throughout. A mobile radio's scheduled rate or a home uplink can still dominate the transfer. A store and forward device waits for the frame before forwarding it. A device with cut through forwarding can begin earlier, and packets in a long transfer can be pipelined across links. The slowest effective link sets a ceiling on sustained delivery rate. [Path MTU and packet size, RFC 8899](https://www.rfc-editor.org/rfc/rfc8899.html)

**Processing** is work done on receipt, forwarding, or delivery. A router chooses a next hop by looking up the destination prefix. A stateful firewall or network address translator (NAT) may look up a flow and rewrite addresses, ports, or checksums. A Layer 4 (L4) load balancer can select a backend using transport metadata. A Layer 7 (L7) proxy might terminate encryption, parse HTTP, acquire a separate upstream connection, and schedule work in another process. That last path includes both work and places to wait. The packet can spend microseconds in an unloaded host stage and milliseconds waiting on a busy proxy worker. Measure the worker queue separately from the CPU time spent doing the forwarding. [Istio data plane benchmarks and setup](https://istio.io/latest/docs/ops/deployment/performance-and-scalability/)

**Queueing** begins when a packet arrives while the resource it needs is busy. Ten packets waiting at an egress port are ten serialization intervals ahead of the newcomer if their sizes are equal and the port serves them in order. A 1 MB backlog on a 10 Mb/s uplink takes 800 ms to drain. That gives a concrete mechanism for an otherwise healthy call to miss its deadline while another process uploads data.

## Queues grow before a link reaches its average limit

An M/M/1 queue models random independent arrivals, exponentially distributed service times, and one server. Let its arrival rate be λ, its service rate be μ, and its utilization be ρ = λ/μ. With ρ below 1, the expected wait before service in units of mean service time is ρ / (1 − ρ). At 50%, 90%, and 99% utilization the respective waits are 1, 9, and 99 service times. The total average time in the system also includes service. Packet sizes, bursts, flow scheduling, and finite buffers change the curve in practice. A busy send port can accumulate a queue during a burst even when a minute average leaves room.

```math
W_q = \frac{1}{\mu}\frac{\rho}{1-\rho}, \qquad \rho = \frac{\lambda}{\mu}
```

<figure>
  <a href="/images/field-notes/network-latency/queues-en.svg" title="View full size"><img src="/images/field-notes/network-latency/queues-en.svg" width="640" height="740" loading="lazy" decoding="async" alt="Propagation, serialization, and processing form the baseline. In the M/M/1 example the queue wait climbs from 1 service time at 50 percent utilization to 9 at 90 percent and 99 at 99 percent. Schematics show a persistent deep queue and a controlled shallow queue." /></a>
  <figcaption>Figure 2. The curve is an unbounded queue model. The buffer sketches show where two different controls act, at the bottleneck queue and at the sender.</figcaption>
</figure>

A deep tail drop queue accepts packets until it runs out of space. A sender using CUBIC increases its congestion window according to a cubic function of time since a congestion event and reduces it when congestion is signaled. With tail drop and persistent traffic, the signal can arrive only after a large queue has built up. The overloaded link can still deliver good bulk throughput. The extra queue delay, called bufferbloat, affects other traffic that shares it. With Explicit Congestion Notification (ECN), a cooperating queue can mark a packet while still forwarding it, and the receiver reports the mark to the sender. CUBIC can respond to ECN as well as loss. [CUBIC, RFC 9438](https://www.rfc-editor.org/rfc/rfc9438.html)

Active queue management (AQM) signals congestion before the buffer fills. Controlled Delay (CoDel) observes how long packets spend in the queue and acts when the minimum stays above a target for an interval, leaving room for transient bursts. Flow Queue CoDel (FQ-CoDel) adds flow separation and schedules queues so a large upload is less likely to hold up a sparse flow. Proportional Integral Controller Enhanced (PIE) adjusts drop or mark probability using estimated delay and its trend. CAKE combines shaping, queue management, and flow isolation. A shaper can make the queue you control the effective bottleneck by pacing below the next hop's sustained rate. Radio rates can change faster than the shaper can track them. [CoDel](https://www.rfc-editor.org/rfc/rfc8289.html) · [FQ-CoDel](https://www.rfc-editor.org/rfc/rfc8290.html) · [PIE](https://www.rfc-editor.org/rfc/rfc8033.html) · [CAKE](https://man7.org/linux/man-pages/man8/tc-cake.8.html)

Bottleneck Bandwidth and Round Trip Propagation Time (BBR) changes what the sender measures. It estimates a delivery rate and a minimum RTT, then uses their product as an estimate of the bytes the path can hold in flight without a standing queue. It paces sends and probes for more capacity or a lower RTT. It can reduce self induced queues on some paths. Other flows, stale rate estimates, and excess probing can still create delay. An AQM at a shared bottleneck and a congestion controller at a sender can coexist. [BBR congestion control draft](https://datatracker.ietf.org/doc/draft-ietf-ccwg-bbr/)

## Setup, windows, and missing bytes

DNS adds work when the client needs an address. A fresh answer can come from the application, operating system, or recursive resolver cache. On a cache miss after the time to live (TTL) expires, a recursive resolver may traverse delegations to reach an authoritative server, reusing any cached intermediate answers. A truncated User Datagram Protocol (UDP) answer can be retried over TCP. A fresh TCP connection brings another handshake in addition to the query exchange. Measure separate cold and warm name resolution, and keep resolver paths distinct from service paths. [DNS over TCP, RFC 7766](https://www.rfc-editor.org/rfc/rfc7766.html) · [DNS Resolution, Caching, and Failure](/field-notes/dns-resolution-caching-and-failure/)

Ordinary TCP setup costs about 1 RTT at the client. The client sends SYN, receives SYN plus ACK, and sends the final ACK, which can accompany the first data. A full TLS 1.2 handshake traditionally takes about 2 more RTTs before ordinary client application data. A full TLS 1.3 handshake takes 1 under ordinary conditions. A retry during negotiation can add a trip. With prior session state, TLS 1.3 can carry early data with the first handshake message, called 0-RTT. On ordinary TCP that still follows TCP setup. Early data can be rejected or replayed, so only send operations whose application contract permits it. A fresh handshake and a reused live connection have different latency and safety properties. [TCP, RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html) · [TLS 1.2, RFC 5246](https://www.rfc-editor.org/rfc/rfc5246.html) · [TLS 1.3, RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html)

The TCP sender limits outstanding bytes with a congestion window, usually written as cwnd. The receiver advertises its own window based on available receive capacity. The lower of the two limits constrains the sender. In TCP slow start, new acknowledgments increase cwnd, giving roughly a doubling per RTT under favorable ACK and send conditions. The term describes starting with a restricted window. RFC 6928 permits an initial window of up to ten segments under its formula, giving 14,600 bytes for a maximum segment size of 1,460 bytes. A link delivering 100 Mb/s at 80 ms RTT could hold about 1 MB in flight at that rate. A fresh small window can therefore leave a high capacity path idle while the sender waits for early ACKs. [RFC 6928](https://www.rfc-editor.org/rfc/rfc6928.html) · [TCP congestion control, RFC 5681](https://www.rfc-editor.org/rfc/rfc5681.html)

With enough later packets arriving after a hole, traditional fast retransmit can react after three duplicate ACKs. Selective Acknowledgment (SACK) describes byte ranges already received, so the sender can target gaps. Recent ACKnowledgment (RACK) uses per segment send times and evidence of newer deliveries to infer loss while allowing for reordering. Tail Loss Probe (TLP) sends a probe when a short flight goes quiet, which can elicit the ACK needed for recovery. When feedback never arrives, a retransmission timeout (RTO) can dominate. The timer tracks smoothed RTT and its variation. RFC 6298 recommends an initial RTO of 1 s before a sample and rounding a computed RTO below 1 s up to that value. Linux commonly uses a 200 ms floor for established TCP and doubles the timer on consecutive expirations, subject to implementation limits and configuration. That 200 ms is an example of a data RTO floor, with different behavior during setup and during faster recovery. [RACK-TLP, RFC 8985](https://www.rfc-editor.org/rfc/rfc8985.html) · [TCP retransmission timer, RFC 6298](https://www.rfc-editor.org/rfc/rfc6298.html) · [Linux IP sysctls](https://docs.kernel.org/networking/ip-sysctl.html)

## The ordering boundary depends on the transport

In Hypertext Transfer Protocol (HTTP) 1.1, many clients use one outstanding request per connection. A slow response ties up the connection. Pipelining permits more requests but still delivers responses in order. Separate connections avoid that ordering dependency at the cost of more handshakes, sockets, and independent congestion windows. HTTP/2 interleaves application frames from several streams over one TCP connection. A loss can still block delivery of later bytes on that single ordered byte stream, including frames for unrelated requests. [HTTP/1.1, RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html) · [HTTP/2, RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html)

QUIC carries encrypted packets over UDP and integrates TLS 1.3 with transport setup. With no extra address validation retry, a fresh exchange normally gives the client application sending keys after 1 RTT. HTTP/3 maps separate requests onto separately ordered QUIC streams. When a packet carrying stream A is lost, already received stream B bytes can be delivered if B has no missing bytes and its HTTP header dependencies are ready. A packet can carry multiple streams, and the streams still share connection congestion control and connection level flow control. QUIC has its own loss detection and probe timeout (PTO), with RTT, variation, and acknowledgment delay inputs. It has no TCP style 200 ms timer requirement. Connection IDs let a supported connection survive a change of client address, such as moving from Wi-Fi to cellular. Address validation and a fresh path estimate can still cost time after a move. [QUIC, RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html) · [QUIC recovery, RFC 9002](https://www.rfc-editor.org/rfc/rfc9002.html) · [HTTP/3, RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html)

These ordering boundaries are per connection. A proxy can accept HTTP/3 and then use HTTP/2 for its upstream leg. An application can also require every response regardless of transport stream independence. The [RPC, REST, and gRPC field note](/field-notes/rpc-rest-and-grpc/) covers how the application contract and RPC framing fit above those transport choices.

## Inside a Linux host

On a typical send path a system call crosses from the application to the kernel. The kernel may copy bytes into socket send memory, and TCP decides what can be sent under the two windows. The IP stack routes the packet and applies any relevant policy. The queueing discipline (qdisc) at egress schedules when the packet can pass to the driver. The driver posts descriptors to a transmit ring and the network interface card (NIC) reads the buffers using direct memory access (DMA). Offloads can defer segmentation to the NIC. If the socket, qdisc, or driver ring is backed up, an application can have finished its write while the last bytes are still on the host.

On receive, the NIC places data into memory associated with a receive ring. Interrupt moderation can wait to notify the CPU about several arrivals at once. Linux NAPI, the kernel receive polling mechanism, lets a driver process batches up to a budget, commonly from a network soft interrupt. When soft interrupt work is deferred to a `ksoftirqd` thread, scheduling competes with other runnable work. The stack may aggregate segments before passing data up through TCP into the receive socket. Waking a thread or event loop is another scheduling step. Batching and offloads can save CPU at high packet rates, while the extra wait for a batch or a runnable core can matter for a sparse latency sensitive flow. [Linux NAPI documentation](https://docs.kernel.org/networking/napi.html) · [Linux receive scaling](https://docs.kernel.org/networking/scaling.html)

<figure>
  <a href="/images/field-notes/network-latency/host-en.svg" title="View full size"><img src="/images/field-notes/network-latency/host-en.svg" width="640" height="870" loading="lazy" decoding="async" alt="Two host paths trace socket and driver queues, NIC DMA, receive polling and wakeup, including an optional sidecar. The second panel shows a small write held until a delayed acknowledgment arrives, about 40 ms in the example." /></a>
  <figcaption>Figure 3. A packet can wait in a host even on an unloaded link. A separate timer interaction can hold a second small write at the sender.</figcaption>
</figure>

The Nagle algorithm can hold a second small segment while previously transmitted data is unacknowledged. Delayed ACK lets a receiver briefly wait to acknowledge more segments together or to piggyback an ACK on its reply. Suppose a request's header goes out in one small write and the tail in a second. The receiver needs the tail to reply and the TCP sender waits for an ACK before sending the tail. The receiver's delayed ACK timer can then set the pace. Linux TCP defines approximate delayed ACK bounds of 40 ms and 200 ms from its tick rate, though actual behavior depends on the kernel, the ACK state, and scheduling. A roughly 40 ms plateau on a local path fits this example, and older or different stacks can show a roughly 200 ms plateau. Confirm the packet order before attributing it to this interaction. [TCP Nagle and delayed acknowledgments, RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html) · [Linux TCP timer definitions](https://github.com/torvalds/linux/blob/master/include/net/tcp.h)

Many low latency request protocols enable `TCP_NODELAY` to allow those small writes to be sent promptly. It disables Nagle on that socket and leaves the peer's ACK policy alone. Combining the header and body in one write or through vectored I/O also removes the dependency in this example. Small packets increase per packet cost, so verify the write pattern and CPU budget before applying the setting fleet wide. The delayed ACK timer and the retransmission timer can both make a trace show a round number. A capture with no missing bytes and a sender waiting for a delayed ACK points to a different mechanism from a captured retransmission.

## Virtual interfaces, proxies, and bypass

A virtual machine can add a guest driver, a virtual switch, and scheduling of the virtual CPU. In a container network a virtual Ethernet pair (`veth`) can carry the packet from its namespace into a host bridge or routing path. An overlay such as Virtual Extensible LAN (VXLAN) adds tunnel encapsulation and reduces the space available for an inner packet at a fixed MTU. Rules in `iptables` can classify, translate, or redirect traffic, often with connection tracking. An extended Berkeley Packet Filter (eBPF) data plane can select a backend from a map at a socket or packet hook. The actual path depends on where policy and translation happen. [VXLAN, RFC 7348](https://www.rfc-editor.org/rfc/rfc7348.html) · [Cilium service data plane](https://docs.cilium.io/en/stable/network/kubernetes/kubeproxy-free/)

A service mesh sidecar is a proxy beside the application. An `iptables` redirect in one common design passes the application's connection to a local proxy, and the destination can run a second proxy. The local socket hop can use loopback or another local path. The proxies can terminate or originate mutual TLS on their network leg, pool upstream connections, and apply policy. A warm connection saves setup, while parsing, copies, scheduling, and a full upstream worker queue remain possible. Under light load a virtual hop might be measured in microseconds. CPU contention or proxy queueing can move the cost into milliseconds. The measured latency of a mesh depends on request size, load, concurrency, and proxy placement. [Istio performance benchmarks](https://istio.io/latest/docs/ops/deployment/performance-and-scalability/)

When profiles show that packet or syscall work limits a tight latency budget, moving that work can pay. The Data Plane Development Kit (DPDK) supports polling queues in user space and can dedicate cores to packet handling. Express Data Path (XDP) runs early at ingress. An AF_XDP socket can redirect frames to user space, with zero copy on supported paths. OpenOnload, originally from Solarflare, offers a user level network stack for supported sockets and hardware. Linux `io_uring` is asynchronous I/O with shared submission and completion rings. It can batch operations and reduce syscall overhead while ordinary socket operations still use the kernel network stack. These options change CPU usage, isolation, NIC requirements, and where traces can see the work. A route that spends most of its budget in propagation or a remote dependency has little to gain from dedicating a core to polling. [DPDK](https://www.dpdk.org/) · [AF_XDP](https://docs.kernel.org/networking/af_xdp.html) · [OpenOnload](https://github.com/Xilinx-CNS/onload) · [io_uring](https://man7.org/linux/man-pages/man7/io_uring.7.html)

## Fanout makes the tail part of the request

Suppose a service needs all its parallel reads. Each has a 1% chance of exceeding a fixed latency threshold. If reads are independent, all finish within that threshold with probability 0.99 raised to the number of reads. The chance that at least one is slow is 1% with one read, 9.6% with ten, 39.5% with 50, and 63.4% with 100. The mean of single read times can barely move while an aggregate request frequently waits for a straggler. Google's Jeffrey Dean and Luiz André Barroso describe this effect and ways to limit it in *The Tail at Scale* (2013). [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/)

```math
P(\text{at least one slow read}) = 1 - (1-p)^N
```

<figure>
  <a href="/images/field-notes/network-latency/fanout-en.svg" title="View full size"><img src="/images/field-notes/network-latency/fanout-en.svg" width="640" height="775" loading="lazy" decoding="async" alt="A one percent slow read probability becomes 9.6, 39.5, and 63.4 percent for 10, 50, and 100 independent required calls. A missing segment holds later TCP bytes until recovery, while a complete QUIC stream can continue independently." /></a>
  <figcaption>Figure 4. Fanout waits on application dependencies. Transport ordering can add another shared wait when responses occupy the same connection.</figcaption>
</figure>

In the model one slow read is defined using a single call's p99 threshold. In a fleet, a p95 duration describes the threshold at or under which 95% of recorded calls complete. A p99 or p99.9 can expose waits from rare loss, runtime pauses, or failover. Interpret these percentiles alongside deadline failures and canceled requests. A success only histogram can improve when the slowest calls time out. Retain counts, and compute percentiles from merged distributions where the histogram schemas agree. Averaging each host's p99 answers a different question from finding the fleet's p99. Adding a p99 from each phase also cannot recover the p99 of the full request.

Shared network links, a paused worker, or a hot shard make calls dependent. If every read slows in exactly the same 1% of requests, the union is 1%, with every branch slow during those events. Real incidents can also raise the chance that an individual read is slow as concurrency increases. Inspect slow requests by shared host, connection, destination, and time. Use batching to reduce the number of separate trips. When the contract allows it, a deadline bound partial result or quorum can remove some branches from the critical path. A delayed duplicate to an independent replica can help a read with a rare straggler. It consumes spare capacity and should be budgeted and canceled where the service can stop its work.

Sequential calls accumulate their own cost. Adding 1 ms of cross AZ RTT to each of 25 sequential RPCs adds 25 ms before any extra work. A remote write that requires a second region to acknowledge can add an interregion RTT to the commit path. Zone or region preference can preserve short routes under normal operation. During failures, the remote path may have both higher RTT and lower spare capacity. Test that path with the same dependency depth and traffic shape it will see after failover.

## Failures that change the timing shape

A large upload and a slow interactive call on the same access link suggest a loaded queue. Compare RTT at idle and while the upload runs, check both directions, and test whether shaping at the actual bottleneck helps. Datacenter fan in can produce a shorter version. Many servers replying to one receiver at once can overflow the switch port's buffer even when each sender's link looks quiet. Pacing and limiting simultaneous replies reduce the burst. Shallow buffers with suitable ECN can signal early congestion.

A small request can pass while larger responses repeatedly stall when a tunnel or middlebox changes the effective MTU and feedback about oversized packets fails to reach the sender. Look for the size boundary and repeated loss after the next larger packet, compare both sides of the tunnel, and verify path MTU discovery. For UDP and QUIC, packetization layer probes can help infer what the path carries. Increasing a local interface MTU on its own leaves the rest of the path unchanged. [Datagram path MTU discovery, RFC 8899](https://www.rfc-editor.org/rfc/rfc8899.html)

A rolling restart or an idle timeout can invalidate many reused connections. Connection creation, DNS work, and proxy or server accept queues can then spike together. Stagger reconnection and retirement, check that pools acquire capacity within the caller's budget, and measure new versus reused paths through the rollout. A silent path failure may cost several transport timers if the application waits long enough. A retry then starts another attempt, which can overlap work the first attempt left behind. Track transport retransmissions and application attempts separately. An end to end deadline limits the time the caller can spend, while an attempt budget and admission control constrain extra work. [Timeouts in Production](/field-notes/timeouts/) · [Retries in Production](/field-notes/retries/)

## From a rack to a region and an edge

A small service benefits from one ready nearby connection and a direct measurement at both ends. As demand grows, finite workers and simultaneous callers make admission, pool acquisition, and send queues visible. Bound concurrency and record time waiting for it. Once a service spans zones, keep related work and read replicas close to where requests are served, with enough capacity to take traffic from a failed zone. Kubernetes service traffic distribution, for example, can express a same zone preference and use endpoints elsewhere when necessary. A small local replica set can be overloaded by a local skew in demand, so compare queue time and error rate with fallback enabled. [Kubernetes topology aware routing](https://kubernetes.io/docs/concepts/services-networking/topology-aware-routing/)

At global scale, an edge can terminate connections nearer the user and serve cached or locally computable results without a trip to origin. Anycast advertises the same address from multiple locations and lets routing policy pick a path. That choice reflects reachability and policy, and can land the user at a site with a longer path than a geographically closer one. A cache miss or synchronous write still pays for its origin path. Keeping warm edge to origin connections saves setup without changing that distance. Regional reads can require a freshness contract, and moving write ownership or changing acknowledgment rules affects consistency and durability. Treat those as product decisions. [Operation of anycast services, RFC 4786](https://www.rfc-editor.org/rfc/rfc4786.html)

## What recent deployments changed

HTTP/3 was standardized in 2022. Meta's earlier 2020 QUIC rollout reported 20% lower tail latency relative to HTTP/2 in its tests. A 2022 study of sites over varying network conditions measured gains particularly on high latency or mobile networks. A 2025 Akamai account describes a separate edge problem. Some QUIC handshakes needed a second exchange because of the amount the server could send before validating the client's address. Their deployment work brought those handshakes back to one round trip. The common gain is removing a wait that actually occurred on the path. The size of that gain depends on traffic, handshake shape, and the fallback policy. [Meta rollout](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/) · [HTTP/3 adoption and performance study](https://www.sciencedirect.com/science/article/pii/S0140366422000421) · [Akamai edge deployment](https://www.akamai.com/blog/performance/2025/jul/real-performance-improvements-2025)

On fast links, a QUIC implementation can be limited by packet processing before it reaches line rate. A study comparing HTTP/3 and HTTP/2 measured up to 45.2% lower transfer rate for HTTP/3 in its fast path experiments and traced costs in the receiver stack. Implementations differ in batching, UDP offloads, and CPU efficiency. Some networks block or rate limit UDP, making fallback time part of the user budget. A rollout needs experiments split by device, access network, protocol, and payload size, with CPU cost, success rate, and time to usable data measured together. [QUIC throughput study](https://arxiv.org/abs/2310.09423) · [Streaming operations, RFC 9317](https://www.rfc-editor.org/rfc/rfc9317.html)

BBRv1 estimated delivery rate and minimum RTT to run a paced model. BBRv2 added tighter control of outstanding data using congestion feedback, including loss and, in deployed variants, ECN. BBRv3 continues this approach with explicit buffer or link headroom and changes to probing intended to improve coexistence with other flows. The IETF BBRv3 description remains an Internet Draft. Fairness between different RTTs and competing congestion controllers depends on the queue and traffic mix. A fleet can compare the change using p99 queue delay, loss, and per flow throughput on shared paths. [BBRv2 implementation update](https://datatracker.ietf.org/meeting/112/materials/slides-112-iccrg-bbrv2-update-00.pdf) · [BBRv3 draft](https://datatracker.ietf.org/doc/draft-ietf-ccwg-bbr/)

Data Center TCP (DCTCP) responds to the fraction of packets marked with ECN. A fabric whose switches mark at a shallow threshold can keep queues short while senders reduce their windows in proportion to congestion. Low Latency, Low Loss, Scalable Throughput (L4S) takes more frequent congestion signaling to mixed networks. The 2023 architecture and experimental protocol describe an identifier for compatible senders, scalable congestion response, and a coupled pair of queues intended to share capacity with classic traffic. Deployments need endpoint and bottleneck support. One upgraded sender cannot force the rest of an Internet path to provide shallow queues. DCTCP belongs to controlled data center fabrics. L4S on public access networks remains an emerging, path dependent option. [DCTCP, RFC 8257](https://www.rfc-editor.org/rfc/rfc8257.html) · [L4S architecture, RFC 9330](https://www.rfc-editor.org/rfc/rfc9330.html) · [ECN protocol, RFC 9331](https://www.rfc-editor.org/rfc/rfc9331.html) · [Coupled queue management, RFC 9332](https://www.rfc-editor.org/rfc/rfc9332.html)

Production eBPF has two distinct jobs. A service data plane such as Cilium can use a socket hook to select a backend on connect, bypassing the usual service translation path through packet rules on supported flows. For diagnosis, targeted kernel hooks can collect retransmissions or the elapsed time between enqueue and dequeue in the host, summarized in histograms close to the event. A high packet rate can make even a small probe expensive, especially when it emits a record for every packet. Filter by service or peer and measure probe overhead. Long lived connections and local redirects can also change which addresses appear at each hook. [Cilium socket load balancing](https://docs.cilium.io/en/stable/network/kubernetes/kubeproxy-free/) · [BCC networking tools](https://github.com/iovisor/bcc#network-and-sockets-tools)

## Trace a slow request from the outside in

Start with the affected client and a comparable healthy one. Keep network, zone pair, endpoint, payload, negotiated protocol, and connection reuse visible in the comparison. A slow tail confined to fresh connections suggests a different investigation from a tail that also hits established sockets. Use representative client telemetry for the distribution and a controlled probe to reproduce a specific phase.

```sh
curl -sS -o /dev/null -w 'dns=%{time_namelookup} connect=%{time_connect} tls=%{time_appconnect} ready=%{time_pretransfer} first=%{time_starttransfer} total=%{time_total} http=%{http_version}\n' https://example.com/
ss -ti
```

For a single fresh HTTPS request over TCP with no redirects or proxy, these curl times are cumulative seconds. Subtract DNS from connect for the establishment interval, connect from TLS for the TLS interval, and first byte from total for the remainder of the response. Subtract ready from first byte to bound the request through response start. That interval can include upload, network travel, proxy and upstream waits, and handler work. Retries, redirects, address racing, reused sockets, and QUIC change the interpretation of the connection milestones. Running curl once per process normally starts without a reusable socket. Use multiple transfers in one client process or instrument the real pool to measure reuse. [curl write out variables](https://curl.se/docs/manpage.html#-w)

In an OpenTelemetry trace, compare the client interval with spans for proxy ingress, upstream selection and pool acquisition, and server dispatch and execution. A gap before the server span could include network transit, a proxy, a queued worker, or missing instrumentation. Record those events where they occur. Use monotonic durations locally. Comparing timestamps across hosts for one way delay needs clock synchronization good enough for the interval being measured. At submillisecond scale, clock error can exceed the interval. Correlate connections and request IDs where possible, since one socket RTT sample may cover traffic from several requests. [OpenTelemetry traces](https://opentelemetry.io/docs/concepts/signals/traces/)

On Linux, `ss -ti` or the socket's `TCP_INFO` can expose smoothed RTT, variation, congestion window, and retransmission information. Compare counts over the affected interval and match them to the right socket. `tcpdump` or Wireshark can show sequence gaps, ACKs, and retransmissions. Capture near both ends to distinguish where time passed, with care for capture drops and host offloads that change apparent segmentation. `mtr` can help identify a route change or RTT increase carried through to the destination. A single intermediate hop that drops probe replies while later hops stay healthy may be rate limiting those replies. An idle Internet Control Message Protocol (ICMP) ping samples reachability and round trip travel for its own packets. It can miss real service queues, handshake work, and the effect of load. [BCC networking tools](https://github.com/iovisor/bcc#network-and-sockets-tools)

Use eBPF tools such as `tcpretrans` for TCP retransmissions and probes, and `tcplife` for the lifetime and byte totals of TCP sessions. A session lifetime includes idle time. To attribute an application delay, pair these with time series for qdisc backlog, driver drops, soft interrupt backlog, scheduler delay, and proxy or pool wait. QUIC uses UDP at the socket layer. Use the endpoint's transport stats or QUIC event logs for stream, loss, and recovery evidence. Establish a baseline before tuning and run the probe while the workload that caused the problem is active.

## Match the change to the measured wait

<div class="table-scroll latency-table" tabindex="0" role="region" aria-label="Latency sources, evidence, and engineering changes">

| Cost and example | Signal on the critical path | Change and its cost |
| --- | --- | --- |
| Distance, 60 ms straight fiber RTT over 6,000 km | Stable RTT floor by region pair | Move a read or termination point closer. Local reads need a freshness policy. |
| Setup, 160 ms for TCP and TLS 1.3 at 80 ms RTT | Fresh connections add two RTTs to the reused path | Reuse or combine handshakes. Track socket capacity, fallback, and retirement. |
| Serialization, 1.2 ms per 1,500 B at 10 Mb/s | Transfer time grows with bytes | Reduce bytes or expand the constrained link. Compression trades CPU for bandwidth. |
| Queueing, 800 ms for 1 MB at 10 Mb/s | Loaded RTT and backlog rise together | Shape, pace, or manage the bottleneck queue. Leave room for bursts. |
| Host wait, about 40 ms in the delayed ACK example | Second small write waits for an ACK | Coalesce the writes or try `TCP_NODELAY`. Check packet rate and CPU. |
| Loss, 200 ms example Linux data RTO floor | Retransmit and a gap before response bytes | Fix the underlying loss or path MTU. Evaluate transport and recovery behavior. |
| Fanout, 39.5% chance at least one of 50 reads is slow in the model | Slowest required span dominates | Batch calls or limit required branches. Changing required results changes the API contract. |

</div>

A service owner can often fix one queue or write pattern with a small experiment. A Staff engineer reviewing a cross region proposal also has to account for who owns the route and its failover, where authoritative state lives, and which caller experiences the extra trip. Set latency and success targets by traffic class and measure before and after at representative load. Replay the rollout with an unhealthy zone and reduced local capacity. A faster median with a larger outage blast radius or a p99.9 that misses the user deadline may fail the original objective.

Count the miles a request travels, the trips it must make, the bytes it must move, and the queues or timers it can enter. Then locate those waits on the critical path. The numbers tell you whether to move work closer, avoid an exchange, make a queue shorter, or remove a dependency. A repeat measurement with the same route, load, and connection state shows which part of the budget actually changed.

## Further Reading

- [Dissecting Latency in the Internet's Fiber Infrastructure](https://arxiv.org/abs/1811.10737) connects route geometry to measured fiber latency and shows how to choose a realistic propagation baseline.
- [Increasing TCP's Initial Window, RFC 6928](https://www.rfc-editor.org/rfc/rfc6928.html) explains the short transfer gains and burst risks of enlarging the first flight.
- [TLS 1.3, RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html) shows the key exchange timing and the conditions under which a server can accept early data.
- [RACK-TLP, RFC 8985](https://www.rfc-editor.org/rfc/rfc8985.html) explains how TCP uses delivery times and probes to recover when duplicate ACKs are scarce.
- [HTTP/3, RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html) explains which dependencies HTTP retains after mapping requests onto separate QUIC streams.
- [FQ-CoDel, RFC 8290](https://www.rfc-editor.org/rfc/rfc8290.html) connects flow scheduling and queue sojourn time to the experience of a small interactive flow.
- [Linux NAPI documentation](https://docs.kernel.org/networking/napi.html) explains receive polling, budgets, and ways interrupt control trades CPU work for time.
- [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/) shows how request completion changes when many component results are required.
- [Akamai's 2025 performance report](https://www.akamai.com/blog/performance/2025/jul/real-performance-improvements-2025) describes why production handshakes sometimes use more trips than the nominal protocol diagram.
- [BBR congestion control draft](https://datatracker.ietf.org/doc/draft-ietf-ccwg-bbr/) details how a paced sender estimates path capacity, controls inflight data, and makes room for competing flows.
- [L4S architecture, RFC 9330](https://www.rfc-editor.org/rfc/rfc9330.html) describes what endpoints and queues must each do to deliver frequent congestion feedback.

<style>
  .prose .latency-table > table { min-width: 0; }
  .prose .latency-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  @media (max-width: 600px) {
    .prose .latency-table > table { table-layout: fixed; }
    .prose .latency-table :is(th, td) { padding: 8px 6px; }
    .prose .latency-table:first-of-type th:first-child { width: 48%; }
  }
</style>
