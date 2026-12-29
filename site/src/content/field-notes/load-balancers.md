---
title: "Load Balancers in Production"
description: "How a load balancer forwards packets and requests, chooses a backend, decides which servers are healthy, survives its own failures, and what goes wrong when its information is old or its connections live too long."
date: 2026-12-29T05:30:00Z
topic: "What Happens During a Web Request"
tags: [load-balancing, networking, reliability, scalability, http, ebpf, distributed-systems]
featured: true
draft: false
socialImage:
  src: "/social/load-balancers.png"
  alt: "One public address leads to a packet layer, then to a request layer, and then to many backends"
  width: 1200
  height: 630
---

A weather service answers one kind of question. A phone sends its position, and the server returns the forecast for that spot. On a calm day the service receives 5,000 requests per second. When a storm approaches the coast, it receives 100,000. Each answer depends on an exact position and the current minute, so a cache helps very little. Every request has to reach a server that will do some work.

One server can safely handle about 2,000 of these requests per second. The service therefore needs many servers, while every phone knows only one name. Something has to stand at that name, accept the traffic, and decide which server gets each piece of it. That component is a load balancer. This article explains how it moves packets and requests, how it chooses, how it learns that a server is sick, and how it avoids becoming the one machine whose failure takes down everything behind it.

## When one server is not enough

A server runs out of several things at different times. Processor time usually goes first for a service like this one. Memory goes first when each connection holds a large buffer. A network card has a fixed rate, and every open socket uses a file descriptor. Tuning moves these limits and leaves the bigger problem alone, which is that one server is also one power supply, one kernel, and one deployment. [Vertical vs Horizontal Scaling](/field-notes/vertical-vs-horizontal-scaling/) compares growing a machine with adding more of them.

Suppose load tests show that response times stay healthy up to 2,000 requests per second on each server. Dividing gives 50 servers for the storm. That is the smallest number that could work on a perfect day, and three facts of production push it up.

Traffic is never spread evenly. If the busiest server receives 15 percent more than the average, the limit has to sit at least 15 percent above the average. Deployments take servers away. If a release replaces 10 percent of the fleet at a time, the other 90 percent must carry the peak. Buildings fail too. With servers divided over three availability zones, which are separate data centers in one region, losing a zone removes a third of them.

```math
N = \frac{100{,}000}{2{,}000} \times 1.15 \times \frac{1}{0.9} \times \frac{3}{2} \approx 96
```

The fleet grows from 50 to 96, or 32 per zone. At the peak of a storm, with everything working, each server handles about 1,042 requests per second and runs at 52 percent of its safe limit. Amazon describes the same reasoning for its own services. With three zones, it [provisions 50 percent more than the load requires](https://aws.amazon.com/builders-library/static-stability-using-availability-zones/) so that no server has to be started while a zone is failing.

The formula also shows what a load balancer is worth. The factor of 1.15 measures how uneven the spread is. If a poor choice of algorithm lets the busiest server receive twice the average, that factor becomes 2 and the fleet grows to 167. Better decisions about where each request goes are paid back in servers.

## DNS as the first load balancer

The simplest way to use several servers is to publish all of their addresses. The Domain Name System (DNS) can hold many `A` or `AAAA` records for one name, and most name servers rotate the order in which they return them. Each client connects to the first address it receives. This is DNS round robin, and it is old enough that [RFC 1794](https://www.rfc-editor.org/rfc/rfc1794.txt) discussed its weaknesses in 1995.

For four servers and a patient audience, it can be enough. It costs nothing, adds no extra hop, and has no component to operate. Its limits appear with growth, and they share one cause. The name server gives an answer once and has no part in what happens afterward.

A cached answer is reused by many clients. If a large mobile carrier runs one resolver for a million phones, all of them may receive the same order until the record expires. Clients also apply their own preferences. The standard rules for choosing among addresses, in [RFC 6724](https://www.rfc-editor.org/rfc/rfc6724.html#section-6), let a client reorder the list by comparing address prefixes, which undoes the rotation.

A failure is worse. When one of 50 servers stops, about 2 percent of new clients are sent to it. Removing its record helps only after every cached copy expires, and some clients keep an answer longer than they should. Browsers often try a second address when a connection is refused. They have no reason to try one when the first server accepts the connection and then takes ten seconds to answer. DNS also knows nothing about load, so a server that is struggling receives the same share as one that is idle. [DNS Resolution, Caching, and Failure in Production](/field-notes/dns-resolution-caching-and-failure/) follows those cached answers in detail.

The missing piece is a component that sits in the path of the traffic. It sees every new connection, so it can change its mind for the next one.

## The parts of a load balancer

A load balancer owns a **virtual IP address** (VIP), which is an address that belongs to the service and to no single server. Behind the VIP is a **pool** of **backends**, the servers that do the work. A **listener** describes what the balancer accepts, such as TCP on port 443, and a **policy** describes how it picks a backend.

It helps to separate two halves. The **data plane** touches every packet or request, and it has microseconds to make a decision. The **control plane** maintains the information those decisions need. It learns which backends exist, checks their health, computes tables and weights, and distributes all of this to the data plane. Many load balancer outages begin in the control plane, where one wrong update reaches every machine at once.

The largest difference among data planes is how much of the traffic they read. A **Layer 4** (L4) balancer looks at IP addresses, the transport protocol, and ports. A **Layer 7** (L7) balancer reads the application protocol, which is usually HTTP. The numbers come from the OSI network model, and [OSI and TCP/IP in Real Networks](/field-notes/osi-tcp-ip-real-networks/) explains their limits as labels.

## Forwarding packets at Layer 4

A TCP connection is identified by five values, namely the source address, source port, destination address, destination port, and protocol. Together they are called the 5-tuple. An L4 packet balancer picks a backend when a connection begins and then has to send every later packet with the same 5-tuple to the same place. If one packet goes elsewhere, the receiving server finds no matching connection and answers with a reset.

The balancer does not complete the TCP handshake and never sees inside the encryption. The connection exists between the client and the backend. The balancer only changes where packets go, and there are two common ways to do that.

### Rewriting addresses with NAT

In the first design, the balancer uses network address translation (NAT). A packet arrives for the VIP, and the balancer replaces the destination with the address of the chosen backend. The reply must pass through the balancer again, because the client expects an answer from the VIP and would reject one from an unknown address. The balancer restores the VIP as the source and forwards the packet.

Replies come back this way only if the network sends them there. Either the balancer is the default gateway of the backends, or it also replaces the client's address with its own, which is called source NAT. The second option works in any network. It hides the client's address from the backend, and it uses one of the balancer's ports for each connection.

NAT is simple to deploy, since the backends need no changes. Its cost is the return traffic. Suppose each weather request is 2 KB and each response, with map tiles for the local area, is 50 KB. At 100,000 requests per second, requests amount to 1.6 Gb/s and responses to 40 Gb/s. The balancer carries both, and 96 percent of the bytes it moves need no decision at all.

The balancer also needs a **connection tracking table** that maps each 5-tuple to its translation. Entries stay after a connection closes so that late packets are still recognized. Linux keeps a closed connection in this state for [120 seconds by default](https://docs.kernel.org/networking/nf_conntrack-sysctl.html), and an idle open one for five days. At 20,000 short connections per second, the closed ones alone occupy 2.4 million entries. When the table reaches its limit, new connections are dropped while existing ones continue, which makes the failure confusing to diagnose. [NAT: Addresses, Ports, and Connection State](/field-notes/nat-addresses-ports-and-connection-state/) covers this state in depth.

### Letting backends answer directly

The second design avoids the return trip. Each backend is configured with the VIP on a local interface, so it accepts packets addressed to it. The balancer leaves the client's packet unchanged and wraps it in another packet addressed to the backend, using a tunnel format such as IP in IP or Generic Routing Encapsulation (GRE). The backend removes the wrapper, processes the original packet, and replies to the client from the VIP. This is direct server return (DSR). In our example the balancer now carries 1.6 Gb/s plus small acknowledgments, and the 40 Gb/s of responses leave through the ordinary routers.

DSR asks more of the network. The wrapper makes each packet larger, by 24 bytes for GRE over IPv4, so either the network between balancer and backend accepts larger packets or the endpoints agree on smaller TCP segments. Meta's Katran, an open source L4 balancer that works only in this mode, [does not support fragmented packets](https://github.com/facebookincubator/katran) and documents both remedies. Troubleshooting is harder as well, because a capture on the balancer shows half of the conversation. The balancer can no longer observe whether the backend answered. Health has to be learned in other ways.

### Remembering connections without sharing memory

One balancer machine is a single point of failure, so there will be several. The routers in front of them spread packets across all of them. If a balancer is added or removed, the routers may send the packets of an open connection to a different balancer than before. That machine has no entry for the connection in its table.

Copying every table to every machine would solve this and would cost a message for each new connection, in a component that has to handle millions of packets per second. Google's Maglev, described in 2016 and in service since 2008, [uses two mechanisms instead](https://www.usenix.org/system/files/conference/nsdi16/nsdi16-paper-eisenbud.pdf). Each machine keeps its own local table. When a packet has no entry, the machine computes the backend from a hash of the 5-tuple, and every machine uses the same hash function and the same lookup table. Two balancers that have never exchanged a message will send the same connection to the same backend, provided their lists of backends agree.

The connection breaks only when two things change together. The packet moves to another balancer, and the list of backends has changed so that the hash now gives a different answer. Later designs handle that case as well. GitHub's GLB stores [two backends in each row of its table](https://github.blog/engineering/infrastructure/glb-director-open-source-load-balancer/). If the first does not recognize a packet, it passes the packet to the second, which was the owner before the change. Cloudflare's Unimog [uses the same idea](https://blog.cloudflare.com/unimog-cloudflares-edge-load-balancer/), taken from a research system called Beamer. The server already knows which connections it holds, so the balancer can rely on that knowledge and keep no table of its own.

## Reading requests at Layer 7

An L7 balancer is a proxy. It completes the TCP and TLS handshakes with the client, decrypts the bytes, and parses the HTTP request. Then it opens or reuses a second connection to a backend and sends the request there. There are two separate connections, and each has its own congestion control, timeouts, and protocol version. A phone may speak HTTP/3 to a proxy that speaks HTTP/1.1 to the server.

Because it understands requests, the proxy can do much more than spread them. It routes `/v1/forecast` and `/v1/alerts` to different pools, sends 1 percent of traffic to a new version, adds a request identifier, rejects oversized headers, and records a status code and a duration for every call. It can retry a failed read on another backend. It also places a boundary between slow clients and expensive servers. A phone on a weak signal may need 20 seconds to receive 50 KB. The proxy takes the response from the backend in milliseconds, holds it, and feeds it to the phone while the backend moves on.

A pool of open connections to each backend saves handshakes. How well this works depends on the proxy's internal structure. When each worker process has a private pool, adding workers divides the idle connections among more owners, and fewer requests find one. Cloudflare moved from that design to a proxy with a pool shared by all threads, and one large customer's [reuse rate rose from 87.1 to 99.92 percent](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/). New connections to that customer's servers fell by a factor of 160. [Connection Pools in Production](/field-notes/connection-pools/) explains how to size such pools.

Two details of proxying cause trouble again and again. The backend sees the proxy's address as the source, so the client's address has to travel in a header such as `X-Forwarded-For` or, for protocols that have no headers, in a small preamble called the [PROXY protocol](https://www.haproxy.org/download/3.0/doc/proxy-protocol.txt). Any client can send that header too, so the proxy must overwrite what arrives from outside. The second detail is that two programs now parse the same bytes. If the proxy and the backend disagree about where one request ends, an attacker can hide a second request inside the first. This is [request smuggling](https://www.rfc-editor.org/rfc/rfc9112.html#section-11.2), and strict parsing on both sides is the defense.

### Long connections defeat connection balancing

An L4 balancer decides once per connection. That was a reasonable unit when each HTTP/1.1 connection carried a few requests. HTTP/2 lets one connection carry many requests at the same time, and gRPC, which is built on HTTP/2, keeps that connection open for hours.

Consider six gateway servers that each open four HTTP/2 connections to a pool of 20 backends through an L4 balancer. There are 24 connections to place. If each lands at random, on average 5.8 backends receive none, and the busiest holds 3.6 connections against an average of 1.2. That server gets three times its share, and it stays that way, because nothing prompts a client to reconnect. New backends added during the storm receive no traffic either.

The remedy is to decide for each request. An L7 proxy that understands HTTP/2 can read each stream and send neighbors to different servers. Clients that hold a connection to every backend can do the same without a proxy. A weaker fix is to limit the age of connections so that clients reconnect from time to time. [RPC, REST, and gRPC in Production](/field-notes/rpc-rest-and-grpc/) compares these options for gRPC.

<figure>
  <a href="/images/field-notes/load-balancers/data-paths-en.svg" title="View full size"><img src="/images/field-notes/load-balancers/data-paths-en.svg" width="640" height="1040" loading="lazy" decoding="async" alt="Three data paths compared. With L4 NAT, one TCP connection runs from client to backend, the balancer rewrites addresses, and it carries both 1.6 Gb/s of requests and 40 Gb/s of responses. With L4 direct server return, the balancer wraps each packet, and the backend sends its 40 Gb/s of responses straight to the client. With an L7 proxy, TCP and TLS end at the proxy, and a second pooled connection leads to the backend. The lower panel places 24 long HTTP/2 connections on 20 backends. Placed per connection, about 6 backends are idle and the busiest holds about 4 connections. Placed per request, all 20 backends receive the same share." /></a>
  <figcaption>Figure 1. The layer decides where the connection ends, who carries the responses, and how often a choice is made. The rates assume 100,000 requests per second with 2 KB requests and 50 KB responses.</figcaption>
</figure>

### What each design costs

An L7 proxy does more work for each request. It performs public key operations for new TLS sessions, encrypts and decrypts every byte, parses headers, and copies data between two sockets. It needs memory for every open connection and for every response it holds. It also adds a hop of its own, often well under a millisecond inside one zone and longer when the proxy and the backend are in different zones.

The table places the main designs side by side. The fourth removes the middle machine and moves the decision into the caller. A later section returns to it.

<div class="table-scroll lb-table" tabindex="0" role="region" aria-label="Load balancing designs compared">

| Design | Where connections end | What it chooses and remembers | Main limits |
| --- | --- | --- | --- |
| L4 with NAT | At the backend. Requests and responses both pass the balancer. | One backend per connection. A tracking entry for each 5-tuple. | Response bandwidth and the size of the tracking table |
| L4 with DSR | At the backend. Responses go straight to the client. | One backend per connection. A shared hash, often with a local cache. | Tunnel overhead, VIP setup on every backend, half of the traffic visible |
| L7 proxy | At the proxy. A second pooled connection goes to the backend. | One backend per request or stream. Open requests, health, and pools. | Processor time for TLS and parsing, memory for buffers, access to plain text |
| Client side | At the backend. No machine sits in between. | One backend per request. Each client holds the backend list and its own counts. | A library or sidecar for every caller, and clients multiplied by backends in connections |

</div>

## Two layers in front of large services

The two kinds of balancer solve different problems, so large systems use both. An L4 layer accepts all packets for the VIP and spreads connections over a fleet of L7 proxies. The proxies handle TLS and HTTP and spread requests over the backends.

The L4 layer makes the proxies replaceable. A proxy holds expensive state, namely sessions, buffers, and pools. It needs frequent updates for certificates, routes, and security fixes. With a packet layer in front, a proxy can be taken out of service without changing DNS or moving an address. The L4 layer itself changes seldom and forwards packets with little work, so a small number of machines is enough. It is also a good place to drop floods of unwanted packets before they reach a component that would allocate memory for them.

Several L4 machines can share one VIP through routing. Each one announces the address to the routers with the Border Gateway Protocol (BGP). The routers see several paths of equal cost and hash each packet's 5-tuple to choose among them. This is equal cost multipath routing (ECMP). When a machine stops announcing, the routers divide its share among the others.

ECMP is quick and has a flaw. When the number of paths changes, a router may move many flows that had nothing to do with the failed machine. The standard analysis of one common method, in [RFC 2992](https://www.rfc-editor.org/rfc/rfc2992.html), finds that between a quarter and a half of all flows change path. This is the event that Maglev's shared hash was built to absorb. The flows arrive at other balancers, those machines compute the same backend, and the connections continue.

<figure>
  <a href="/images/field-notes/load-balancers/two-tiers-en.svg" title="View full size"><img src="/images/field-notes/load-balancers/two-tiers-en.svg" width="640" height="1040" loading="lazy" decoding="async" alt="One virtual address is announced by four L4 balancers. Routers spread packets over them with equal cost multipath hashing. Every L4 balancer holds the same lookup table, so any of them maps a connection to the same L7 proxy. The proxies end TLS and spread requests over 96 backends in three zones. Lower panels show two failures. When an L4 balancer fails, flows move to others and reach the same proxy. When one proxy of ten fails, about 10 percent of table entries change and about 90 percent of connections continue." /></a>
  <figcaption>Figure 2. The packet layer keeps no shared state. The same table on every machine lets connections survive the loss of a balancer. Losing a proxy breaks only the connections it held, plus a small number whose table entry moved.</figcaption>
</figure>

Meta describes how this layer became cheaper. Its first software balancer ran on the kernel's IP Virtual Server module and needed separate machines. Katran, its successor, processes packets [inside the network driver](https://engineering.fb.com/2018/05/22/open-source/open-sourcing-katran-a-scalable-network-load-balancer/), before the rest of the kernel sees them, and is light enough to run on the same machines as the L7 proxies. Every proxy added to the fleet then adds packet capacity too.

## Choosing a backend

Once a balancer can move traffic, it has to decide where each connection or request goes. The algorithms differ in what they need to know. The more they know, the better the decision can be, and the more it matters how old that knowledge is.

### Taking turns

**Round robin** gives each backend the next request in order. It needs no information and works well when servers and requests are alike. **Weighted round robin** gives a larger machine more turns.

Requests are seldom alike. A forecast for one position may take 5 ms and a regional summary 500 ms. Two servers with the same request count can have very different loads. Google found that round robin could leave its busiest task [using twice as much processor time as the least busy one](https://sre.google/sre-book/load-balancing-datacenter/). A balancer that only takes turns also keeps sending work to a server that has slowed down.

### Counting what is open

**Least connections** sends the next connection to the backend with the fewest open ones. For HTTP, the useful version counts open requests. The count is a good signal because it reacts by itself. A server that slows down finishes less, its open requests pile up, and it receives fewer new ones. Nobody has to configure a weight.

A small simulation shows the size of the effect. It has 100 backends that each serve one request at a time, with random service times that average 10 ms, and 20 balancers that share the traffic at 80 percent of capacity. When all backends are identical, round robin gives a 99th percentile time of 139 ms. Counting each balancer's own open requests gives 126 ms, which is a small gain. Then five of the 100 backends are made half as fast. Under round robin their queues grow for as long as the test runs, because each receives more than it can finish. With the count, the 99th percentile is 222 ms and the queues stay bounded.

Counting has a trap. A broken server that returns an error in 1 ms has very few open requests, so it looks like the best choice. Amazon's engineers call this [a black hole](https://aws.amazon.com/builders-library/implementing-health-checks/), since the failing server attracts more traffic than the healthy ones. The usual repair is to count recent errors as if they were open requests.

A related method weighs response time. A moving average that reacts at once to a slow answer and forgets it slowly, known as [peak EWMA](https://twitter.github.io/finagle/guide/Clients.html), works well when backends are at different distances or run on different hardware. It needs regular traffic to every backend, since an average that is never refreshed says nothing about the present.

### Old news creates herds

One balancer can know exactly how many requests it has open. Twenty balancers each know a twentieth of the truth. The obvious improvement is to let backends report their total load and to have every balancer choose the least loaded one. This can make things worse.

Suppose the report is refreshed every 100 ms. When it arrives, all 20 balancers see that server 17 has the shortest queue. For the next 100 ms every one of them sends its requests to server 17, and the queue there grows long. The next report shows server 17 at the bottom and names another victim. This is herd behavior. Michael Mitzenmacher [studied it in 2000](https://www.eecs.harvard.edu/~michaelm/abstracts/tpds2000.html) and found that sending each task to the server that appears least loaded can hurt performance once the information is old.

The remedy he analyzed is to know less on purpose. The **power of two choices** (P2C) picks two backends at random and sends the request to the less loaded of the two. A server that looks attractive receives only the requests whose random pair included it, so no server can attract the whole crowd. The rule also compares two numbers instead of scanning all of them. Envoy uses it for its [least request policy](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers) when backends have equal weights and names its resistance to herds as a reason.

In the simulation, with reports refreshed every 100 ms, the least loaded rule gives a 99th percentile of 313 ms. Choosing at random gives 228 ms, so the extra information did harm. Two choices with the same old reports gives 148 ms. Round robin, which uses no reports, gives 139 ms here because all the backends in this test are identical. Freshness matters for both. With reports every 5 ms, the two rules are equal at 78 ms, and with perfect information the least loaded rule is best at 46 ms.

That last number explains a disagreement among experts. HAProxy's developers [tested both and defend least connections](https://www.haproxy.com/blog/power-of-two-load-balancing), because one HAProxy process keeps its backends sorted by open requests and always knows the correct answer. Both sides are right about their own case. A single balancer with exact counts should use them. Many balancers with partial or delayed counts should add randomness.

<figure>
  <a href="/images/field-notes/load-balancers/algorithms-en.svg" title="View full size"><img src="/images/field-notes/load-balancers/algorithms-en.svg" width="640" height="1040" loading="lazy" decoding="async" alt="Top: 20 balancers act on the same old report. The least loaded rule sends all of them to one server, while two random choices spread them. Middle: a chart of 99th percentile time against the time between load reports. The least loaded rule rises from 78 ms with 5 ms reports to 313 ms with 100 ms reports, crossing the 228 ms line for random choice. Two choices rises from 78 to 148 ms. Round robin is a flat line at 139 ms. Bottom: when one of 10 backends is removed, hash modulo N moves 90 percent of keys, a ring with 200 points per backend moves 10 percent, and a Maglev table moves 10 percent." /></a>
  <figcaption>Figure 3. Old information turns the best rule into the worst one. The chart comes from a simulation of 20 balancers and 100 identical backends at 80 percent load with a mean service time of 10 ms, averaged over three runs.</figcaption>
</figure>

### Better signals

The open request count treats every request as equal. Backends can say more. In Google's weighted round robin, each response carries the backend's recent request rate and its processor use. A client divides the first by the second to get a weight. The result is the number of requests a server can handle for each unit of processor time.

```math
w_i = \frac{q_i}{u_i}
```

Here *q* is requests per second at server *i* and *u* is its utilization. A server that handles 1,000 requests at 50 percent has a weight of 2,000. One that needs 80 percent for the same work has a weight of 1,250 and will receive less. The signal is smoothed over many seconds, which keeps herds away.

Processor use has its own blind spot. Dropbox found servers whose input and output had become very slow. Their processors were idle because work was waiting, so the balancer [raised their weight and sent them more](https://dropbox.tech/infrastructure/robinhood-in-house-load-balancing-service). The fix was to use the larger of processor use and open requests. A load signal should rise in every way a server can become slow.

### Hashing by key

Sometimes the best server for a request is the one that handled the same key before. If each backend caches forecasts for the regions it has served, sending a region to a random server wastes those caches. **Consistent hashing** maps each key to a backend and moves few keys when the set of backends changes.

The plain approach, `hash(key) % N`, fails that test. When 10 backends become 9, about 90 percent of the keys get a new owner. A hash ring places each backend at a position on a circle and gives each key to the next backend along it. Removing one of 10 backends then moves only the keys it owned.

One position for each backend leaves uneven gaps. In a test with 100,000 keys and 10 backends, the busiest backend held 2.3 times the average. Giving each backend 200 positions, called virtual nodes, brought that down to 1.11. Maglev's table goes further. Each backend has its own shuffled list of table slots, and the backends take turns claiming the next free slot on their lists until every slot is taken.

```ts
function buildTable(backends, size = 65537) { // a prime number of slots
  const table = new Array(size).fill(null);
  const cursor = backends.map(() => 0);
  for (let filled = 0; ; ) {
    for (const [i, backend] of backends.entries()) {
      let slot;
      do slot = preference(backend, cursor[i]++, size); // its own shuffled order
      while (table[slot] !== null);
      table[slot] = backend;
      if (++filled === size) return table;
    }
  }
}
const choose = (table, packet) => table[hash(packet.fiveTuple) % table.length];
```

Since they take turns, every backend ends up with almost the same number of slots, and a lookup is a single array read. The price is a little extra movement. In the same test, removing one backend moved the 9.9 percent of keys that it owned and another 0.3 percent that it did not. The ring moved only what the lost backend owned. Maglev's authors chose this balance on purpose. With tables of the same size, a ring would have needed [nearly 30 percent more backend capacity](https://www.usenix.org/system/files/conference/nsdi16/nsdi16-paper-eisenbud.pdf) to cover its uneven shares.

Even shares of keys do not give even load when one key is popular. During the storm, half of all requests may ask about one city. Consistent hashing with bounded loads limits each backend to a fixed margin above the average and passes the overflow to the next one. Vimeo used it to [cut cache bandwidth by a factor of almost 8](https://research.google/blog/consistent-hashing-with-bounded-loads/) compared with its earlier setup.

### Sticky sessions

A sticky session sends one user to the same backend each time, usually with a cookie that the balancer sets or a hash of the client's address. It lets an application keep login data or a shopping cart in its own memory.

It also gives up most of what this section has described. A busy user cannot be moved. New servers receive only new users. A deployment has to wait for sessions to end or throw them away, and a crash loses them. Hashing the client's address adds another problem, since thousands of people behind one corporate or carrier gateway share an address and arrive at one server. Keep the session in a shared store and any server can take any request. [Stateless vs Stateful](/field-notes/stateless-vs-stateful/) discusses where that state can live. Stickiness remains reasonable as a hint, for example to improve a local cache, when losing it costs only time.

<div class="table-scroll lb-table" tabindex="0" role="region" aria-label="Load balancing algorithms compared">

| Algorithm | What it must know | With many balancers | Suits |
| --- | --- | --- | --- |
| Round robin | The list of backends | No harm. Each balancer takes its own turns. | Similar servers and short, similar requests |
| Least open requests | Exact counts for all backends | Each sees its own share. Shared but old counts cause herds. | One balancer, or requests that vary greatly in cost |
| Power of two choices | Counts for two random backends | Resists herds | Fleets of proxies and client libraries |
| Weights from reported load | Request rate and utilization from each backend | Stable if smoothed over seconds, slow to notice a sudden change | Mixed hardware and uneven request costs |
| Consistent hash | The same backend list everywhere | All agree without talking. A popular key makes one server hot. | Caches, and packet balancers that must agree |

</div>

## Deciding which servers are healthy

Every algorithm assumes a list of servers that can do the work. Keeping that list correct is harder than choosing from it.

### Asking and watching

An **active check** asks. The balancer opens a connection or requests a path such as `/healthz` at a fixed interval and removes a backend after several failures in a row. With a check every 10 seconds and three failures required, a dead server stays in service for about 30 seconds. In our fleet of 96, it would receive about 1 percent of the traffic for that time, which is about 31,000 failed requests. AWS's Application Load Balancer checks [every 30 seconds and needs two failures](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html) by default, so its detection takes about a minute until someone changes the settings.

A **passive check** watches real traffic. If a backend returns several errors in a row, the balancer stops using it for a while. Envoy calls this outlier detection and by default [ejects a backend after five consecutive server errors](https://www.envoyproxy.io/docs/envoy/latest/api-v3/config/cluster/v3/outlier_detection.proto), for 30 seconds at first and longer each time it happens again. With 20 proxies in front of 96 backends, each proxy sends about 52 requests per second to each backend, so five failures take a tenth of a second. Around 100 requests fail where the active check allowed 31,000.

Passive checks need traffic to learn from, and a returning server has to be tried with real requests. Active checks work on idle servers. Most systems use both. The active check decides who may join, and the passive check reacts to what happens next.

Both have to be affordable. Twenty proxies checking 96 backends every five seconds make 384 checks per second in total. If 2,000 client processes each do the same, every backend answers 400 checks per second before it does any work. Large systems let a separate service do the checking and publish the results.

### How deep a check should look

A check that only confirms the process is running will pass while the server returns an error for every real request. A check that tests the database will fail on every server at the same moment when the database has a bad minute. The balancer then removes all of them, and a problem that affected some requests becomes a complete outage.

The way out is to ask a narrower question. A health check should find faults that belong to this server and that another server would not have. A full disk, a stuck thread pool, an expired certificate, and a missing configuration file qualify. A shared database does not, because sending the request elsewhere will not help. Amazon's guidance is similar. Its teams tend to [keep the quick automatic checks local](https://aws.amazon.com/builders-library/implementing-health-checks/) and let a central system react carefully to problems in dependencies.

Kubernetes separates two questions that are often confused. A **readiness** probe asks whether the instance should receive traffic now, and a failure removes it from the pool. A **liveness** probe asks whether it should be restarted. Using one endpoint for both means that an overloaded server gets restarted, which removes capacity at the worst time and starts a cold copy.

Some failures escape every check. A server may answer `/healthz` in 2 ms and take 8 seconds for real work, or drop packets only for some callers. Researchers at Microsoft call this [gray failure](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/06/paper-1.pdf) and describe its key property as a difference in view. The application suffers and the detector sees nothing. Comparing each backend with its peers on real traffic finds many of these cases.

### When most of the fleet looks sick

Removing a bad server is safe while the others have room. Suppose a network problem makes 60 of the 96 servers fail their checks during the storm. The remaining 36 would each receive 2,778 requests per second, above the 2,000 they can handle. They slow down, fail their own checks, and leave too. The balancer has carried out the outage step by step.

A **panic threshold** stops this chain. When too few backends look healthy, the balancer assumes that the checks are wrong or that removal can no longer help, and it sends traffic to all of them. Envoy enters this mode when [fewer than 50 percent are available](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/panic_threshold). AWS calls its version fail open. If 60 servers are in fact dead, then 60 of every 96 requests fail and the rest get an answer. If the checks were mistaken, everything works.

On January 4, 2021, packet loss in the cloud network made a large share of Slack's web servers fail their health checks. Its account of the outage credits [panic mode, along with retries and circuit breaking](https://slack.engineering/slacks-outage-on-january-4th-2021/), for bringing the service back to a degraded state while the network was still unhealthy.

The threshold should follow from capacity. Our fleet can carry the storm with 50 servers, so removing servers is safe until about 52 percent remain, and the default suits it well. A fleet that needs 80 percent of its servers at peak should enter panic mode much earlier.

## Joining and leaving the pool

Servers come and go all day through deployments and autoscaling. Each arrival and departure is a chance to fail requests that would have succeeded.

### Warming up

A new server is slower than its neighbors. Its caches are empty, its connection pools are closed, and a runtime such as the Java virtual machine has not yet compiled the busy code paths. A balancer that counts open requests makes this worse. The newcomer has none, so it receives a burst.

**Slow start** raises the weight of a new backend over a window of time. A simple form grows in a straight line from 10 percent to the full weight *w* over *T* seconds.

```math
w(t) = w \cdot \max\left(0.1,\ \frac{t}{T}\right)
```

With a window of 60 seconds, a new server takes 25 percent of a normal share after 15 seconds and a full share after a minute. Slow start helps when a few servers join a large pool. If a deployment replaces every server at once, all weights are low together and [each one receives an equal share anyway](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/slow_start). Replace servers in small groups, and have the application warm its own caches before it reports ready.

### Draining

Leaving gracefully has a fixed order. First the control plane marks the server as draining, and balancers stop giving it new work. Requests in progress continue. When they finish or a time limit passes, the process exits. This is **connection draining**, and AWS allows [300 seconds for it by default](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-target-group-attributes.html).

The common mistake is to stop the server before the balancers know. In Kubernetes, the signal to stop the process and the removal of the server from the endpoint list [begin at the same time](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/). The second needs a few seconds to reach every proxy. A process that closes its port immediately will refuse connections in that interval, and users see 502 errors with every release. The server should keep accepting work for a short period after it is told to stop, often 5 to 15 seconds, and only then close its listener.

Long connections need an explicit message, since the client will otherwise keep using them. In HTTP/1.1 the server adds `Connection: close` to a response. In HTTP/2 it sends a `GOAWAY` frame that names the last stream it will process. [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html#section-6.8) recommends two frames. The first carries the highest possible number and warns the client to stop opening streams here. The second, at least one round trip later, gives the true last number. Anything above it was never processed and can be sent again safely, even a payment.

WebSocket connections have no equivalent that proxies can use, so the server must close them and the client must reconnect. If a server holds 100,000 of them and closes all at once, the others receive 100,000 handshakes in a second. Closing them over ten minutes makes that 167 per second. Clients should also wait a random time before they return.

Draining sets the speed of a release. Replacing 96 servers eight at a time means 12 rounds. If each round needs two minutes to start and five to drain, the release takes 84 minutes. The same is true of a rollback, so a very long drain also lengthens an incident.

<figure>
  <a href="/images/field-notes/load-balancers/backend-lifecycle-en.svg" title="View full size"><img src="/images/field-notes/load-balancers/backend-lifecycle-en.svg" width="640" height="1040" loading="lazy" decoding="async" alt="The life of a backend as a state diagram. A new server passes its readiness check, enters slow start with 10 percent of its weight, and reaches full service after 60 seconds. Errors in real traffic or failed probes move it to ejected, from which it returns through slow start. A deployment moves it to draining, where it takes no new work, sends GOAWAY, finishes open requests, and then exits. A lower panel shows the panic threshold. With 90 of 96 servers healthy, traffic goes to those 90. With only 36 healthy, each would need 2,778 requests per second against a limit of 2,000, so the balancer sends traffic to all 96." /></a>
  <figcaption>Figure 4. A backend moves through warm up, service, ejection, and draining. The panic threshold overrides ejection when too few servers remain to carry the load.</figcaption>
</figure>

## Keeping the balancer alive

A component that every request passes through must be more reliable than anything behind it.

The traditional arrangement is a pair. One machine holds the VIP and a second waits. They exchange heartbeats through the Virtual Router Redundancy Protocol (VRRP), and with default timers the standby takes over in [less than four seconds](https://www.rfc-editor.org/rfc/rfc9568.html). This is easy to understand and still a good choice for a small site. Half of the hardware sits idle, the pair can carry no more than one machine can, and open connections are lost unless the two also synchronize their tables. A standby that is never used may turn out to be broken on the day it is needed.

The modern arrangement lets every machine work. Several balancers announce the same VIP through BGP, and ECMP divides the traffic among them, as in Figure 2. If eight machines each run at 60 percent and one fails, the other seven rise to 69 percent. Capacity grows by adding a machine, and every machine is tested by real traffic all the time.

Cloud load balancers hide this structure and still show signs of it. A managed balancer is a fleet of nodes in several zones, published through DNS. If clients cache one node's address for hours, they will not follow when the fleet grows. If one zone has two backends and another has ten, and each node sends traffic only within its own zone, the two servers receive half of everything. Allowing nodes to send across zones evens this out. It adds some latency, and depending on the product, a charge for the data that crosses.

### Choosing among regions

A region can fail as a whole, and users far from it wait longer. Global load balancing sends each user to a region before any of the machinery above is involved. It uses the same two tools as a CDN, which are DNS answers that depend on the user's location and measured latency, and anycast, where many sites announce one address and Internet routing picks one of them. [Content Delivery Networks in Production](/field-notes/content-delivery-networks/) compares them in detail.

For load balancing, three consequences matter. DNS moves users gradually, over minutes to hours, as cached answers expire. Anycast moves them as soon as routing changes, and a route change can break open TCP connections because the new site has never seen them. And capacity must already be there. If three regions share the load and one is lost, the other two each take half of its traffic. Every region has to run below 67 percent of its limit on a normal day.

Moving traffic between regions also moves it away from its data. A request that lands in another region may read from a replica that is behind, or may have to cross an ocean for each write. A global balancer can shift users in a minute. Whether the application works after the shift is a question for the data layer.

## What breaks

Load balancers fail in recognizable ways. The table lists the ones worth rehearsing.

<div class="table-scroll lb-table" tabindex="0" role="region" aria-label="Load balancer failure scenarios">

| Failure | How it appears | What limits the damage |
| --- | --- | --- |
| Herd on old load data | Queues jump from server to server in the rhythm of the reports | Two random choices, smoothed weights, fresher signals |
| Long connections pin traffic | A few busy backends, new ones idle after scaling out | Choose per request at L7 or in the client, limit connection age |
| Deep check on a shared dependency | All backends leave the pool within one check interval | Local checks, a panic threshold, a cap on ejections |
| Slow backend | Open requests rise at the proxy and block unrelated routes | Timeouts, a limit on open requests for each backend, passive ejection |
| Fast errors attract traffic | One server has the lowest latency and most of the errors | Count errors as load, eject on consecutive failures |
| Source ports run out | New connections to one backend fail while others work | Reuse connections, add source addresses or backend ports |
| Tracking table is full | New connections time out and old ones continue | Alert at 70 percent, shorten timers, avoid tracking where possible |
| Backend list is stale | Traffic goes to servers that no longer exist, and scaling out changes nothing | Alert on the age of the list, compare it with the source |
| Bad configuration everywhere | Every region returns the same error within a minute | Staged rollout, validation in the proxy, keep the last good version |
| Retries multiply load | Backend traffic rises while user traffic is flat | One layer retries, with a budget |

</div>

Port exhaustion deserves a calculation. A connection from a proxy to a backend needs a source port that is unique for that pair of addresses and destination port. Linux offers 28,232 ports by default, and the side that closes a connection keeps its port in the `TIME_WAIT` state for 60 seconds. If a proxy opens a new connection for each request to one backend and closes it afterward, it can sustain about 470 requests per second to that backend. The full range of about 64,000 ports would raise this to about 1,070. Reusing connections removes the limit. [Ports: Sockets, Connections, and Capacity](/field-notes/ports-sockets-connections-and-capacity/) gives the details.

A slow backend is more dangerous than a dead one. A dead server refuses connections and is gone in seconds. A server that takes 10 seconds for each answer holds a slot at the proxy for all of that time. If it receives 52 requests per second from one proxy, 520 requests are soon waiting there. When the proxy has a limit of 1,000 open requests in total, one bad server of 96 has taken half of it. A separate limit for each backend keeps the damage in one place, and [Timeouts in Production](/field-notes/timeouts/) covers how to choose how long to wait. For retries, the balancer is often the right layer, since it knows about other backends. It should retry only operations that are safe to repeat and stop when retries exceed a small share of traffic, as [Retries in Production](/field-notes/retries/) explains.

### Three outages that began in the balancer

On May 12, 2020, Slack served errors because its proxies had [an old list of backends](https://slack.engineering/a-terrible-horrible-no-good-very-bad-day-at-slack/). The proxies had a fixed number of slots for web servers. Scaling out that morning filled all of them, and the program that updated the list tried to add new servers before freeing the slots of old ones. It failed quietly for eight hours. In the afternoon, autoscaling removed the oldest servers, which were the ones the proxies still knew. Adding servers did not help, because the proxies could not see them.

On November 16, 2021, a race in Google Cloud's configuration pipeline pushed [a corrupted file to its global load balancer](https://status.cloud.google.com/incidents/6PM5mNd43NbMqjCZ5REh). Most endpoints returned 404 for 33 minutes. The pipeline had many validation checks, and the corruption happened near its end, where they no longer helped. The consumer of a configuration is the last place where a bad one can be refused.

On October 20, 2025, after a DNS failure in one AWS region had been repaired, new machines there started before their network settings had fully spread. The health check system of the Network Load Balancer [saw them as failing, then healthy, then failing](https://aws.amazon.com/message/101925/). It removed capacity that worked, and customers saw connection errors until engineers turned off the automatic failover. AWS said it would limit how much capacity one balancer can remove when checks fail. The lesson applies to every automatic system that takes servers away. It needs a speed limit.

## How the design grows

A small service can run on one machine and accept short outages. With two or three servers, a managed load balancer or a single proxy pair is enough. Round robin with a readiness check will do, and the first real improvement is a correct drain during deployments. At this stage, an extra layer brings more risk than it removes.

With tens of servers and several teams, routing by path and version becomes useful, and L7 proxies earn their cost. Requests now differ in price, so counting open requests with two choices replaces turns. Passive checks and slow start become worth configuring. Someone has to own the shared proxy, since a mistake in one team's route can affect all of them.

With hundreds of servers and internal calls in every direction, one central proxy fleet carries each request many times. Teams move the choice into the client or a sidecar for internal traffic. Every client connecting to every backend becomes expensive, so each client uses a subset. Google typically gives a client [between 20 and 100 backends](https://sre.google/sre-book/load-balancing-datacenter/). The subsets have to overlap evenly, or the balancing problem returns in a new form.

At global scale, the entry becomes two layers in many locations, with anycast or DNS in front. Regions are kept independent so that a bad change stays in one of them. The control plane is now the part to worry about most, because it is the only thing all the regions share.

## Operating a load balancer

Look at the balancer from three sides. The client side shows what users experience, the backend side shows what servers deliver, and the balancer's own resources show how close it is to its limits.

<div class="table-scroll lb-table" tabindex="0" role="region" aria-label="Load balancer metrics and their use">

| Metric | What it reveals | A sign of trouble |
| --- | --- | --- |
| Busiest backend divided by the average | How uneven the spread is, and how much capacity it wastes | Above 1.2 for long periods |
| New connections per second, and reuse rate | Handshake cost and port pressure | Connections rise while requests stay flat |
| Open requests for each backend | Queues forming | One backend far above its peers |
| Time to first byte from backends, P50 and P99 | Backend speed without client networks | P99 rises on a few backends only |
| Total time minus backend time | Delay in the proxy or on the client's network | Grows with proxy processor use |
| 502, 503, and 504 by origin | Which side failed | Any that the backend did not send |
| Healthy backends, ejections, and panic mode | Whether removal is out of control | Several ejections in one minute, or any panic |
| TLS handshakes per second and proxy processor use | Room for a reconnect storm | Above 60 percent at normal peak |
| Tracking entries and free ports | Hard limits at L4 | Above 70 percent of the maximum |
| Age of the backend list and configuration | Whether the control plane is alive | Older than a few update intervals |

</div>

The three gateway errors point to different places. A **502** means that the balancer could not get a valid response, because the backend refused the connection, reset it, or sent something malformed. A **503** from a balancer usually means that it had nowhere to send the request, since no backend was available or a limit was reached. A **504** means that a backend accepted the request and did not answer in time. AWS documents [the causes of each](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-troubleshooting.html) for its product. An application can return the same codes, so metrics have to separate those made by the balancer from those it passed along.

A steady trickle of 502 errors at low traffic often comes from idle timeouts in the wrong order. If the backend closes idle connections after 60 seconds and the proxy keeps them for 75, the proxy sometimes sends a request into a connection that is closing. The backend's idle timeout should be the longer one. [Keep-Alive: Reuse, Probes, and Timeouts](/field-notes/keep-alive-reuse-probes-and-timeouts/) describes the race.

An access log line from the proxy can settle most arguments. It should contain the chosen backend, both durations, the number of attempts, and a reason when the proxy itself produced the error.

```text
05:12:44.310 GET /v1/forecast 200 backend=10.0.2.17 upstream_ms=11  total_ms=13    attempts=1 reason=none
05:12:44.327 GET /v1/forecast 504 backend=10.0.3.40 upstream_ms=1000 total_ms=1001 attempts=1 reason=upstream_timeout
05:12:44.329 GET /v1/forecast 503 backend=none      upstream_ms=0   total_ms=0     attempts=0 reason=no_healthy_backend
05:12:44.402 GET /v1/forecast 200 backend=10.0.1.08 upstream_ms=12  total_ms=1840  attempts=1 reason=none
```

The second line blames the backend at `10.0.3.40`. The third blames the pool or the health checks. In the fourth, the backend answered in 12 ms and the client took almost two seconds to receive the result, so the server team has nothing to fix.

The sketch below shows how the ideas of the previous sections combine in one decision. It runs for every request, so each step has to be cheap.

```ts
function pick(pool) {
  let candidates = pool.filter(b => b.passesActiveCheck && !b.ejected);
  if (candidates.length < pool.length * PANIC_THRESHOLD) candidates = pool;
  const [a, b] = twoAtRandom(candidates);
  return cost(a) <= cost(b) ? a : b;
}

function cost(b) {
  const warmup = Math.min(1, Math.max(0.1, b.secondsInService / 60)); // slow start
  const failures = b.recentErrors * ERROR_PENALTY; // a quick failure must not look like free capacity
  return (b.openRequests + failures + 1) / (b.weight * warmup);
}
```

Changes to a balancer deserve more caution than changes to an application, since they affect every service behind it. Send new configuration to one node, then one zone, then one region, and wait between steps. Have each node reject a configuration that fails to parse or that removes most of the backends, and keep running on the last good one. If the control plane disappears, the data plane should continue with what it knows. Practice the failures too. Stop a balancer node, block a zone, and make a health check fail everywhere on a quiet morning with the team watching.

To move an existing service behind a balancer, copy the current behavior first. Match timeouts, header limits, and body sizes. Check that the application reads client addresses from the trusted header. Shift 1 percent of traffic through DNS weights, compare errors and latency, and continue in steps. Slack's move of its WebSocket traffic from one proxy to another [took six months](https://slack.engineering/migrating-millions-of-concurrent-websockets-to-envoy/), with several rollbacks for differences in timeouts and headers and no impact on customers.

## Evidence from large deployments

**The right signal beats an even spread.** Google's Prequal selects servers by [open requests and estimated latency](https://www.usenix.org/system/files/nsdi24-wydrowski.pdf), measured with small probes sent ahead of time, and combines them with the idea of random choices. It replaced a system that balanced processor use very evenly. On YouTube's home page, tail latency fell by 40 to 50 percent and most errors from overload disappeared. Averages over a minute had looked balanced while individual seconds were not.

**Balance is worth hardware.** Dropbox adjusts backend weights with a feedback controller that compares each server's load with the average. On one large proxy cluster, the ratio of the busiest server to the average [fell from 1.26 to 1.01](https://dropbox.tech/infrastructure/robinhood-in-house-load-balancing-service). For some of its largest services, the company reduced the fleet by 25 percent. The evenness factor from the start of this article is a line in the budget.

**Local knowledge is incomplete.** Netflix's gateway counted its own open requests and found that with many gateway nodes, a server that looked idle to one could be the busiest of all. It [combined that count with the server's own report and an error rate](https://netflixtechblog.com/netflix-edge-load-balancing-695308b5548c), compared two random servers, and limited traffic to newly started ones. Each signal covers a case that misleads the others.

**Load can follow load.** Unimog spreads connections inside Cloudflare's data centers and [adjusts them by measured processor use](https://blog.cloudflare.com/unimog-cloudflares-edge-load-balancer/), on the same servers that run every other service. A packet balancer usually has no view of load. A slow control loop beside it can supply one without adding work to the packet path.

## Recent developments

Several changes from the last five years affect how load balancers are built and used. They differ in maturity.

**Established.** Packet processing with eBPF, which runs small verified programs inside the Linux kernel, has become a normal way to build an L4 balancer. A program attached at the eXpress Data Path (XDP) hook sees a packet in the network driver and can forward it before the kernel allocates anything for it. Meta published Katran in 2018 and Cloudflare described Unimog in 2020. Cilium brought [the same approach to Kubernetes](https://docs.cilium.io/en/stable/network/kubernetes/kubeproxy-free/), with Maglev hashing and DSR as options. The principles are those of the older systems. The change is that ordinary servers can do this work beside other software.

Kubernetes itself has been replacing its older parts. Its default way of spreading traffic checks a list of rules that [grows with the number of services](https://kubernetes.io/blog/2025/02/28/nftables-kube-proxy/). An optional replacement based on nftables, which uses one lookup, [became stable in April 2025](https://kubernetes.io/blog/2025/04/23/kubernetes-v1-33-release/). The mode based on IP Virtual Server was [deprecated in December 2025](https://kubernetes.io/blog/2025/12/17/kubernetes-v1-35-release/). For traffic entering a cluster, the Gateway API [reached version 1.0 in October 2023](https://kubernetes.io/blog/2023/10/31/gateway-api-ga/) and separates the settings of the infrastructure team from those of application teams. Ingress NGINX, long a common choice, [ended maintenance in March 2026](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/), which leaves clusters that still use it without security fixes.

Configuration has moved from files to streams. Older proxies read a file and start new processes when it changes, while the old processes stay until their last connection ends. With backends that change every minute and WebSocket connections that last all day, old processes accumulate. In the xDS protocols, which came from Envoy, a proxy [receives updates to backends and routes over an open connection](https://www.envoyproxy.io/docs/envoy/latest/api-docs/xds_protocol) and applies them in place. This changes operations more than principles, and it turns the control plane into a critical service.

**Emerging.** HTTP/3 runs over QUIC, which lets a connection continue when a phone moves from Wi-Fi to a cellular network. The client's address and port change, so a balancer that hashes the 5-tuple sends the next packet to a server that has never seen the connection. QUIC packets carry a connection ID that the server chooses. A server can encode its own identity there, and the balancer can read it. The [standard for this encoding](https://datatracker.ietf.org/doc/draft-ietf-quic-load-balancers/) was still a draft in October 2026, at version 22. AWS [added support to its Network Load Balancer](https://aws.amazon.com/about-aws/whats-new/2025/11/aws-network-load-balancer-quic-passthrough-mode/) in November 2025, based on that draft. Many sites avoid the question by ending QUIC at an L7 edge that can look up connection IDs itself.

Language models have made the old assumption of similar requests untenable. One prompt may ask for ten words and another for ten pages, a server can process only a few at once, and a server that already holds the beginning of a prompt in memory can answer sooner. The Kubernetes [inference extension](https://gateway-api-inference-extension.sigs.k8s.io/api-types/inferencepool/) to the Gateway API asks a separate component to pick a server, using queue length and the use of that memory. AWS took a simpler path in November 2025 and [lets a target set the maximum number of requests](https://aws.amazon.com/about-aws/whats-new/2025/11/aws-application-load-balancer-target-optimizer/) it will accept at once. Both replace a guess about load with a statement from the server.

**Debated.** A service mesh gives every service instance a small proxy, called a sidecar, that balances, encrypts, and measures internal traffic. The cost is one more proxy to run for every copy of every service. Istio's ambient mode, [declared stable in November 2024](https://istio.io/latest/blog/2024/ambient-reaches-ga/), moves encryption to a shared proxy on each machine and uses separate L7 proxies only where they are needed. A technical report from the same month measured [large differences in the latency added by encryption](https://arxiv.org/abs/2411.02267) among four meshes. The makers of Linkerd, who sell a mesh with sidecars, [argue that a failing sidecar affects only one instance, where a shared proxy affects many](https://linkerd.io/2025/05/21/behind-the-great-sidecar-debate/). Published measurements depend on which features are turned on, and most come from people with a product to defend. Test with your own traffic before choosing.

None of these developments changes the questions a balancer has to answer. They change where the answer is computed and how quickly new information reaches it.

## Alternatives and trade-offs

The main alternative to a balancer in the middle is a balancer in the client. A client that knows all backends can choose per request, avoids the extra hop, and has no shared machine that can fail. It suits internal calls at high volume between services that a company controls. The cost is a library for every language, with upgrades that depend on many teams, or a sidecar that brings the hop back at a shorter distance. Public clients cannot be trusted with a backend list, so traffic from the Internet still needs a balancer.

For background work, a queue removes the choice. Workers take the next job when they are free, so a slow worker simply takes fewer. This is the most accurate load balancing there is, and it requires that nobody is waiting for an immediate answer.

Within a design, each setting gives something up. L4 handles far more traffic for each machine and cannot see requests. L7 sees everything and becomes part of the trust boundary, with keys and private data in its memory. Quick health checks shorten outages and remove healthy servers during a brief network problem. A long drain protects users and slows every release. Affinity helps caches and concentrates load. Sending traffic only within a zone saves money and latency, and it spreads load unevenly when zones differ in size.

There is also the choice between a managed balancer and your own. A managed one is preferable when its limits fit and the team is small, since keeping an entry point alive day and night is a job for several people. Running your own makes sense when you need an algorithm or protocol that the provider lacks, when volume makes the price large, or when you need to see inside it during an incident.

## Common misconceptions

**"A load balancer makes a service highly available."** It lets you survive the loss of a backend. The balancer, its configuration, and the database behind the backends can still fail as one.

**"L4 is always faster than L7."** L4 does less work for each packet. A proxy near the user that ends TLS and keeps warm connections can make the whole request quicker.

**"Least connections is the smartest choice."** It is, when one balancer has exact counts. With delayed counts it performed worse than chance in the simulation above.

**"Equal request counts mean balanced load."** Requests differ in cost and servers differ in speed. Compare utilization, open requests, and tail latency.

**"A deeper health check is a better health check."** A check that includes a shared dependency can remove every server at once.

**"Adding servers fixes overload."** It helps when traffic can reach them. Long connections, stale lists, and sticky sessions all keep it on the old ones.

**"Consistent hashing balances load."** It balances keys. One popular key is still one server's problem.

## Rules of thumb and their limits

Start with a managed L7 balancer for web traffic and add a separate L4 layer when you have a reason, such as volume, other protocols, or full control of the proxy fleet.

Use two random choices with open request counts as the default for fleets of proxies. If all requests are small and alike, round robin does as well.

Balance HTTP/2 and gRPC per request. A connection age limit is an acceptable step when nothing on the path can read the requests.

Keep health checks local to the server and quick. Cap how many servers can be removed at once, and calculate the panic threshold from peak load and capacity.

Drain before stopping, and keep listening for a few seconds after the stop signal. Choose the time limit from your longest normal request. Uploads and streams may need their own pool.

Plan capacity for the loss of a zone during a deployment, or decide in writing that deployments stop when a zone is lost. The second option saves about 10 percent of the fleet.

Avoid sticky sessions for correctness. For caching they are useful, as long as the service survives losing them.

## How experienced engineers look at it

An engineer new to the subject asks which algorithm to use. A senior engineer asks what a unit of work is and whether the balancer can see it. That question reveals pinned HTTP/2 connections, requests with very different costs, and checks that test the wrong thing. A staff engineer looks at what all of the services share. The questions become who can push a change to every proxy, what happens when health data is wrong, and how much of the company stops if this component does.

A design review can go through a short list. Name the bottleneck, and confirm that more servers would relieve it. A pool of 200 application servers in front of one overloaded database needs a different kind of help. State where connection state lives and what happens to it when each layer loses a machine. Work out how many servers can be removed before the rest are overloaded, and check that the automation stops before that point. Trace one deployment and one zone failure through the drain timers. Decide what the data plane does when the control plane is silent.

They also ask whether a layer is needed at all. Each one adds a hop, a set of timeouts, a place where headers can be lost, and a team that must be awake. Two servers and a managed balancer serve many businesses well for years.

## Four questions to carry away

A load balancer makes a decision many times per second with information that is slightly wrong. Its design can be examined with four questions.

- **Unit.** Is the choice made per packet, connection, or request, and does that match the work.
- **Knowledge.** What does the balancer know about each backend, and how old is it.
- **Removal.** What makes a server leave the pool, and what stops too many from leaving.
- **Failure.** What happens to open connections and to capacity when the balancer, a zone, or the control plane is lost.

The weather service has its answers. Four L4 machines share one address, and any of them can fail without breaking connections. The proxies choose per request between two random servers. Checks look only at the server itself, and removal stops when half of the fleet remains. New servers warm up for a minute and old ones drain before they stop. When the next storm comes, 96 servers share the 100,000 requests, and the team can lose a building in the middle of a release and still tell people when the rain will start.

## Further Reading

- [Maglev: A Fast and Reliable Software Network Load Balancer](https://www.usenix.org/system/files/conference/nsdi16/nsdi16-paper-eisenbud.pdf) explains ECMP, direct server return, connection tracking, and the hashing method in one readable paper.
- [Load Balancing in the Datacenter](https://sre.google/sre-book/load-balancing-datacenter/) covers subsetting, weighted round robin, and the lame duck state from Google's experience.
- [Load Is Not What You Should Balance: Introducing Prequal](https://www.usenix.org/system/files/nsdi24-wydrowski.pdf) questions the goal of equal utilization and tests the alternatives.
- [How Useful Is Old Information](https://www.eecs.harvard.edu/~michaelm/abstracts/tpds2000.html) is the analysis behind the warning about herds and stale load data.
- [Implementing Health Checks](https://aws.amazon.com/builders-library/implementing-health-checks/) describes shallow and deep checks, fail open, and mistakes made at Amazon.
- [Unimog, Cloudflare's Edge Load Balancer](https://blog.cloudflare.com/unimog-cloudflares-edge-load-balancer/) walks through a packet balancer step by step, including how connections survive table changes.
- [Open-sourcing Katran](https://engineering.fb.com/2018/05/22/open-source/open-sourcing-katran-a-scalable-network-load-balancer/) shows why Meta moved packet forwarding into XDP and onto shared machines.
- [Rethinking Netflix's Edge Load Balancing](https://netflixtechblog.com/netflix-edge-load-balancing-695308b5548c) is a practical account of combining several imperfect signals.
- [Envoy load balancing documentation](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers) states precisely how each policy behaves, along with panic mode and slow start.
- [QUIC-LB](https://datatracker.ietf.org/doc/draft-ietf-quic-load-balancers/) explains how connection IDs can carry routing information without revealing it to observers.
- [A Terrible, Horrible, No-Good, Very Bad Day at Slack](https://slack.engineering/a-terrible-horrible-no-good-very-bad-day-at-slack/) shows how a stale backend list hides for hours and why scaling out did not help.
- [Summary of the October 2025 AWS event](https://aws.amazon.com/message/101925/) includes a detailed section on health checks that removed healthy capacity.

<style>
  .prose .lb-table > table { min-width: 0; }
  .prose .lb-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  @media (max-width: 600px) {
    .prose .lb-table > table { table-layout: fixed; }
    .prose .lb-table :is(th, td) { padding: 8px 5px; font-size: 12.5px; line-height: 1.55; hyphens: auto; }
    .prose .lb-table code { hyphens: none; }
    .prose .lb-table th { font-size: 11px; letter-spacing: 0; }
    .prose .lb-table th:first-child { width: 25%; }
  }
</style>
