---
title: "DNS Resolution, Caching, and Failure in Production"
description: "Follow a DNS lookup from the application to the authoritative server, then use that path to plan a migration and diagnose stale answers, timeouts, and failed lookups."
date: 2026-12-15T06:09:35Z
topic: "Computer Networking Fundamentals"
lang: en
socialTitle: "DNS in Production"
socialDescription: "Follow a lookup, calculate the cost of a shorter TTL, and find where failover gets stuck."
tags: [networking, dns, caching, reliability, service-discovery]
draft: false
---

At noon, a team moves `api.example.com.` to a new region. Its authoritative servers return the new address. Some clients keep opening connections to the old address, and a worker with an open connection keeps sending requests there without doing another lookup. Both can happen after a successful DNS change. To move traffic safely, the team has to account for three separate events. The authority publishes the new answer, resolvers replace their cached answers, and applications open connections using the new address.

The Domain Name System (DNS) gives independently operated networks a way to look up names. Its design distributes ownership through delegation and distributes read load through caching. Those choices make a global lookup service practical. They also explain why a DNS update has several timelines. The names, addresses, and traffic numbers in the migration below are illustrative.

## A local name file gives way to delegated authority

On a few machines, a local hosts file can map `api.example.com` to an Internet Protocol (IP) address. Each machine can read the file, and a deploy can replace it everywhere under the team's control. As soon as other organizations need to resolve those names, the file becomes a distribution problem. Every owner needs a way to submit changes, every reader needs a recent copy, and the central publisher needs to settle naming conflicts. The early Internet's `HOSTS.TXT` file exposed these limits as networks grew and organizations wanted to manage their own names. [RFC 1034, Domain Names and Their Design](https://www.rfc-editor.org/rfc/rfc1034.html#section-2.1)

DNS organizes names in a tree. The trailing dot in `api.example.com.` denotes the root and makes the name absolute. A **zone** is the portion of the tree one authority serves, excluding portions it has delegated. The `com.` zone tells resolvers which name servers serve `example.com.`. The owner of `example.com.` can publish records underneath it or delegate a subtree such as `dev.example.com.` to another team. Each delegation lets the child operate its portion of the tree without requiring the parent to publish every record. [RFC 9499, DNS Terminology](https://www.rfc-editor.org/rfc/rfc9499.html)

An authoritative server answers for the zone it serves. A recursive resolver does the lookup on a client's behalf, follows referrals, and caches the results. An application often calls a **stub resolver**, a small client in the host's networking stack that delegates the work to a recursive resolver. Some applications bring their own DNS client. The resolver that matters during an incident is the one the affected process actually uses.

## Follow a cold lookup

A lookup asks for a name, a type, and a class. For an Internet address lookup the class is usually `IN`. An `A` record carries an IPv4 address and an `AAAA` record carries an IPv6 address. Records with the same owner name, type, and class form a **resource record set**, or RRset. Two `A` records for the same name are one set. `NS` records identify a zone's name servers. A `CNAME` points to another name. A resolver following that alias must resolve the target too, and the alias and target records have their own cache lifetimes. [RFC 1034, Resource Records](https://www.rfc-editor.org/rfc/rfc1034.html#section-3.6) · [RFC 9499, DNS Terminology](https://www.rfc-editor.org/rfc/rfc9499.html)

```mermaid
flowchart TB
    A["Application asks for api.example.com."] --> B["Recursive resolver checks its cache"]
    B -->|"Valid cached answer"| F["Return the address"]
    B -->|"Cold cache"| R["Root refers the resolver to com"]
    R --> T["com refers the resolver to example.com"]
    T --> Z["example.com authority returns the A record"]
    Z --> F
```

*The recursive resolver follows the referrals. The root and parent servers give it the next place to ask.*

Suppose the client asks for `api.example.com. A` and the resolver has no relevant cached referrals or answers. It can start from a list of root server addresses called root hints. A root server sends it toward the authorities for `com.`, and a `com.` server sends it toward the authorities for `example.com.`. One of the latter can return the requested record. With query name minimisation enabled, the resolver can ask about just `com.` at the root and `example.com.` at the parent before sending the full name to the authority that needs it. [RFC 1034, Resolver Algorithm](https://www.rfc-editor.org/rfc/rfc1034.html#section-5.3.3) · [RFC 9156, Query Name Minimisation](https://www.rfc-editor.org/rfc/rfc9156.html)

A referral can contain **glue**, address records that let the resolver contact the named server. If the child zone uses `ns1.example.com.` as its server, the resolver has to reach that server to ask about names inside `example.com.`. The parent includes the server's address as glue so the resolver can start. An out of zone server name can be looked up via its own delegation. On a repeat query, a resolver with valid records for the child nameservers can start closer to the answer. A lookup for an uncached name can therefore skip the root. [RFC 9471, Glue in Referrals](https://www.rfc-editor.org/rfc/rfc9471.html)

The response also says what happened. The header carries flags and a response code, while separate sections hold the question, answers, authority information, and additional records. Conventional DNS uses port 53 over User Datagram Protocol (UDP) or Transmission Control Protocol (TCP). A server that truncates a UDP response sets the `TC` bit. The resolver can retry over TCP to retrieve the full answer. Extension Mechanisms for DNS (EDNS) let the client advertise the UDP response size it can receive. That advertised size describes the receiver. A path through routers and firewalls may still drop fragments or block TCP. [RFC 1035, Message Format](https://www.rfc-editor.org/rfc/rfc1035.html#section-4.1) · [RFC 7766, DNS over TCP](https://www.rfc-editor.org/rfc/rfc7766.html) · [RFC 9715, Fragmentation Avoidance](https://www.rfc-editor.org/rfc/rfc9715.html)

## A time to live is a cache lifetime

The **time to live** (TTL) gives a resolver a number of seconds for which it can reuse an answer under ordinary caching. The remaining lifetime counts down. When it expires, the next query generally needs a fresh lookup. Suppose 300 independent resolver caches each see continuous demand for the same `A` RRset. If each refreshes once per expiry, a TTL of 300 seconds yields roughly 300 ÷ 300, or one authoritative query per second, averaged across time. Lowering the TTL to 60 seconds yields roughly five per second. This model assumes steady demand, stable cache entries, no prefetch, and successful refreshes. Synchronized expiries, retries, separate record types, and multiple cache views can raise peaks or change the average. [RFC 1034, Caching](https://www.rfc-editor.org/rfc/rfc1034.html#section-2.2)

The effect is easiest to see with two resolvers. In this example the authority has already shortened the TTL to 60 seconds. One resolver fetches the old address at 11:59:50, and another fetches the new address after the switch at 12:00. The first resolver's old answer can remain valid until 12:00:50. An application with an open connection can keep using the prior endpoint after that time as well. Its connection pool follows its own rules.

```mermaid
sequenceDiagram
    participant A as Authority
    participant R as Resolver with a cache
    participant C as Client
    A-->>R: 11:59:50 old address, TTL 60 seconds
    Note over A: 12:00:00 publish the new address
    C->>R: 12:00:20 resolve the name
    R-->>C: Old address, 30 seconds remaining
    C->>R: 12:00:51 resolve the name
    R->>A: Cached answer expired
    A-->>R: New address
    R-->>C: New address
```

*An authority changes the answer at noon. A resolver that cached the old address ten seconds earlier can still return it until its TTL expires.*

Absence can be cached too. `NXDOMAIN` reports that a name does not exist. When an answer contains an alias chain, that status can refer to the final target. A `NOERROR` response can indicate that the name exists but lacks the requested type. That case is commonly called `NODATA`. A newly created record can stay invisible to resolvers that cached the earlier negative answer. The authoritative start of authority (SOA) record supplies the negative caching lifetime through the smaller of the SOA record's own TTL and its `MINIMUM` field in the original zone data. A resolution failure such as `SERVFAIL` is a separate result. It reports that the resolver was unable to complete the lookup. [RFC 2308, Negative Caching](https://www.rfc-editor.org/rfc/rfc2308.html#section-5) · [RFC 9520, Resolution Failures](https://www.rfc-editor.org/rfc/rfc9520.html)

Some recursive resolvers can serve an expired cached answer when they cannot refresh it. This can keep service reachable if the old address still works. It can extend exposure to an address you intend to retire. Treat the stale response policy and connection lifetime as separate from the TTL on the authority. [RFC 8767, Serving Stale DNS Data](https://www.rfc-editor.org/rfc/rfc8767.html)

## Plan the cutover as a change to two systems

Lower the record TTL while the old endpoint still serves traffic. If the previous TTL was 300 seconds, wait at least that long after the lower TTL is served by all relevant authorities before changing the address. A resolver that fetched the old record before the reduction keeps the lifetime it received then. Check the relevant address and alias records separately. Publish the new answer after the new endpoint is healthy. Keep the old endpoint serving until the observed lookup and connection drain supports retiring it. The same reasoning applies to a rollback because some clients will have cached the new address. [Route 53 guidance on TTL and change management](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/best-practices-dns.html)

Before moving an entire zone, check the parent delegation as well as the zone content. The parent has its own cached `NS` records and glue. A zone that uses DNS Security Extensions (DNSSEC) also depends on delegation signer (`DS`) records in the parent. A validating resolver uses the chain of trust from its configured root trust anchor to authenticate the child's signing keys and verify signatures on RRsets. This authenticates data and validated claims of absence. Encrypt the resolver connection separately if privacy on that link is required. Moving a signed zone with incompatible parent and child keys can make healthy servers return records that validating resolvers reject. Coordinate the two sides of the change, and verify from a validating resolver before removing the old service. [RFC 4033, DNSSEC Introduction and Requirements](https://www.rfc-editor.org/rfc/rfc4033.html)

## Failures have different owners

Start the investigation with the client symptom and the exact name, type, and resolver. A lookup failure, a stale answer, and a successful lookup followed by a connection failure require different evidence.

<div class="table-scroll" role="region" aria-label="DNS failures, evidence, and responses" tabindex="0">

| Symptom | Evidence to look for | Response |
| --- | --- | --- |
| Some clients still reach the old region | Compare authority answers, resolver answers with remaining TTL, and client connection destinations | Keep the old region available while caches and connections drain |
| A new hostname intermittently fails | Check whether affected resolvers return cached `NXDOMAIN` or an answer with no records of the requested type | Verify the zone data, then account for the remaining negative cache lifetime |
| Some validating resolvers return `SERVFAIL` after a zone change | Compare parent `DS` records, child signing keys, and signature validity | Restore consistency between the delegation and the signing keys |
| Small responses work but larger responses time out | Compare UDP and TCP success from the same network, and check truncation and path behavior | Allow both transports on the conventional DNS path and avoid UDP responses that need fragmentation |
| A resolver slows down when authority is unreachable | Check retries, upstream latency, failure cache hits, and the number of in flight lookups | Bound retries and coalesce identical misses where the same answer can be shared |
| Answers differ between a laptop and a production workload | Check search suffixes, conditional forwarding, private zones, and the resolver each process uses | Test the fully qualified name from the affected workload and verify its intended DNS view |

</div>

Anycast lets multiple sites advertise the same resolver or authoritative service address. Routing selects a reachable site according to network policy. This adds capacity and can hide the failure of individual sites. A shared configuration change can still affect all sites. In July 2025, Cloudflare attributed a global outage of its public DNS resolver addresses to an internal change that withdrew routes. When DNS is redundant, test whether its routing and publication systems also fail independently. [Cloudflare's July 2025 incident report](https://blog.cloudflare.com/cloudflare-1-1-1-1-incident-on-july-14-2025/)

Measure lookup latency separately from connection and application latency. Track response codes by resolver and query type, cache hits, upstream timeouts, and TCP retries after truncation. Probe both the authoritative and recursive paths from the regions that use them. Direct queries tell you what a serving authority publishes. Queries through the affected recursive resolver uncover its view and cache behavior. Measure where application connections actually land before declaring the traffic migration complete.

```sh
dig example.com. A
dig +tcp example.com. A
dig +trace example.com. A
```

The first command uses the servers listed in `/etc/resolv.conf` unless you select one with `@server`. The second forces TCP for comparison. The third follows the public delegation chain from the machine running the command. A browser using its own encrypted resolver or a workload using a private zone can see different results. Use `+trace` to inspect public delegation, and use the workload's actual resolver path to reproduce its symptom. [Internet Systems Consortium, dig Reference](https://bind9.readthedocs.io/en/v9.20.20/manpages.html#dig-dns-lookup-utility)

## Scale publication, resolution, and traffic separately

A small service can use a managed authoritative zone and the resolvers its clients already have. Classic self managed authoritative DNS keeps several serving copies of a zone. A primary publishes changes. Secondary servers check the zone's SOA serial, a version number, and fetch a full zone or its changes. A notification can prompt an earlier check. This replication protects publication from the loss of an authority. Recursive caches protect lookup capacity. Secondary replication and cache expiry each have their own timing. [RFC 1995, Incremental Zone Transfer](https://www.rfc-editor.org/info/rfc1995/) · [RFC 1996, DNS Notify](https://www.rfc-editor.org/info/rfc1996/)

As a cluster grows, address the shared resolver only when it is the bottleneck. In Kubernetes, NodeLocal DNSCache can run a caching agent on each node. Pods query it locally, and misses for cluster names go to the central cluster DNS service. The local hop can avoid the usual service address translation and connection tracking path. That trades fewer central queries and a shorter path on hits for smaller independent caches and a DNS process to operate on every node. A restart empties one cache and can briefly raise central load. Watch miss rates, memory, and agent health on individual nodes. [Kubernetes NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/)

For a global service, a DNS authority can choose among healthy regions when answering a query. That steers resolvers that fetch a new answer. A proxy or load balancer with a stable address can choose a backend when a connection or request reaches it, which can react without waiting for DNS caches. The proxy then becomes another serving dependency. A DNS failover design also has to separate the **control plane**, which accepts configuration changes, from the **data plane**, which serves answers and can make choices using already published policy. Amazon Route 53 recommends using health checks and routing controls that operate in its data plane for recovery, so an outage of its administrative interface does not become part of the failover procedure. [Route 53 DNS recovery practices](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/best-practices-dns.html)

<div class="table-scroll" role="region" aria-label="DNS and service routing choices" tabindex="0">

| Approach | Decision boundary | Appropriate when | Cost or limitation |
| --- | --- | --- | --- |
| Local hosts file | One host or controlled fleet | The set of names and readers is small | Distribution and freshness become the operator's responsibility |
| DNS routing | When a resolver refreshes an answer | Clients can accept a bounded delay before learning a new destination | Caching, resolver location, and connection reuse affect timing and traffic share |
| Stable name plus proxy | When traffic reaches the proxy | Traffic needs finer control or faster changes between backends | Proxy capacity, reachability, and failure isolation need their own design |
| Private service registry watched by clients or proxies | On endpoint updates within a trusted network | Callers need health or endpoint metadata and can integrate a client | The watch and recovery path adds state, client complexity, and operational work |

</div>

A weighted answer policy controls the mix of answers the authority emits. A busy shared resolver may serve one cached answer to many clients. The resulting share of requests can differ substantially from the share of DNS answers. Observe the traffic split at the endpoints if that split is part of your release criteria.

## Recent standards change the lookup and connection paths

**Encrypted resolver connections.** DNS over HTTPS (DoH) carries DNS messages in encrypted web requests. DNS over Transport Layer Security (DoT) protects a dedicated connection to the resolver. In 2022, DNS over QUIC (DoQ) added a dedicated encrypted transport with separate streams for queries. With separate streams, the resolver can deliver a complete reply on one stream while another stream waits for retransmission. The connection still shares a congestion budget. This still leaves a resolver to choose and operate. The resolver sees queries, and it can use a different transport on its next hop. Keep encrypted DNS and DNSSEC separate in the design. The former protects a connection, while the latter authenticates signed DNS data through a chain of trust. [RFC 8484, DoH](https://www.rfc-editor.org/rfc/rfc8484.html) · [RFC 7858, DoT](https://www.rfc-editor.org/rfc/rfc7858.html) · [RFC 9250, DoQ](https://www.rfc-editor.org/rfc/rfc9250.html)

**Service information in DNS.** The 2023 specification for Service Binding (`SVCB`) and `HTTPS` records lets compatible clients learn service parameters such as target endpoints and supported application protocols before connecting. For example, a client can discover support for Hypertext Transfer Protocol version 3 (HTTP/3) before sending its first HTTP request. Clients still need destination addresses. Older clients can connect using address records alone. Test fallback behavior before treating a service parameter in DNS as part of your availability contract. [RFC 9460, Service Binding and HTTPS Records](https://www.rfc-editor.org/rfc/rfc9460.html)

**Failure caching and transport guidance.** RFC 9520, published in 2023, requires recursive resolvers to cache resolution failures for at least one second and at most five minutes. It also limits aggressive retries. That protects a failing authority from repeated work while allowing recovery after the failure cache entry expires. The informational RFC 9715 from 2025 describes how to avoid IP fragmentation and switch to TCP when a response needs more space. An operator can test both behaviors under load, including whether an expired failure or a lost UDP fragment creates a long incident tail. [RFC 9520](https://www.rfc-editor.org/rfc/rfc9520.html) · [RFC 9715](https://www.rfc-editor.org/rfc/rfc9715.html)

## Set the recovery budget before choosing a TTL

A service owner can start with the old endpoint's drain time and the maximum acceptable time for new traffic to reach its replacement. Work backward through the connection pool, the client resolver, the recursive cache, the authority's publication path, and health detection. If a layer can hold on longer than the budget, decide where to move the routing decision. A shorter TTL may help after the next lookup. A stable proxy or explicit connection draining may be necessary when most of the delay comes from connections already open.

For a shared platform, ask who owns each dependency and what a failure can disable. A second authority has limited value if both copies share the same change path or a broken delegation. A cluster cache adds value when it reduces a measured network or resolver bottleneck. It also changes the recovery procedure when nodes restart together. Choose the routing and caching mechanisms that fit the service's budget, then test with a cold cache, an unreachable authority, a changed delegation, and a client that holds its connections.

During an incident, read the published answer at the authority, the cached answer at the client's resolver, and the destination of an actual connection. End the migration when the latter two measurements show that clients can leave the old endpoint.

## Further reading

- The foundational specifications explain how the namespace is divided and what a query or referral contains. [RFC 1034](https://www.rfc-editor.org/rfc/rfc1034.html) · [RFC 1035](https://www.rfc-editor.org/rfc/rfc1035.html)
- [RFC 9499](https://www.rfc-editor.org/rfc/rfc9499.html) is a glossary for the protocol's roles, boundaries, and cache terminology.
- [RFC 2308](https://www.rfc-editor.org/rfc/rfc2308.html) explains caching absent names and types, while [RFC 9520](https://www.rfc-editor.org/rfc/rfc9520.html) specifies how long failures may be cached.
- [RFC 8767](https://www.rfc-editor.org/rfc/rfc8767.html) explains how serving stale answers affects availability during an authority outage.
- [RFC 4033](https://www.rfc-editor.org/rfc/rfc4033.html) defines which properties DNSSEC provides and where validation fits.
- [RFC 9250](https://www.rfc-editor.org/rfc/rfc9250.html) explains encrypted DNS on QUIC streams and how clients reuse connections.
- [RFC 9460](https://www.rfc-editor.org/rfc/rfc9460.html) specifies the service information compatible clients can discover before connecting.
- [RFC 9715](https://www.rfc-editor.org/rfc/rfc9715.html) describes the operational effects of fragmented UDP DNS responses and the TCP fallback.
- [Route 53 DNS best practices](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/best-practices-dns.html) connect TTL, record migration, and independent recovery paths.
- [Kubernetes NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/) illustrates why a cache on a workload's node can change latency and network state.
- [Cloudflare's public resolver incident report](https://blog.cloudflare.com/cloudflare-1-1-1-1-incident-on-july-14-2025/) shows how a shared routing configuration can undermine an otherwise distributed service.
