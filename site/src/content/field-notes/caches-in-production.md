---
title: "Caches in Production"
description: "How shared application caches cut repeated reads, how stale values return after invalidation, and how to protect the database when the cache goes cold."
date: 2026-12-31T17:10:00Z
topic: "What Happens During a Web Request"
tags: [caching, databases, performance, distributed-systems, reliability]
featured: true
draft: false
socialImage:
  src: "/social/caches-in-production.png"
  alt: "A thousand misses for one hot key become one database read through request coalescing"
  width: 1200
  height: 627
---

A product detail service receives 50,000 reads per second for one item during a sale. Each request fetches the same database row, decodes it, and formats the same public fields. If the API checks eligibility and price in separate helpers, even one request may fetch that row twice. Passing the row between helpers removes the duplication inside one request. Reusing the public result across requests removes database and application work across the fleet.

Suppose a load test gives this read path a budget of 2,000 database queries per second while writes and other queries still meet their latency targets. Assume one database query per miss, with no retries or request merging. At a 95% cache hit rate, 2,500 queries per second reach the database and the service is already over budget. At 80%, it sends 10,000. If the cache disappears and every read falls through, it sends all 50,000. In this simplified model, 96% is the minimum hit rate at the limit, with zero headroom.

```math
Q_{\mathrm{db}} = Q_{\mathrm{read}}(1-h), \qquad
1 - \frac{2{,}000}{50{,}000} = 0.96
```

These are hypothetical numbers for a particular route and key. A read replica can help if its lag is acceptable and reads are distributed across replicas. Each replica still has to execute every query it receives, and a burst pinned to one replica or to the primary for fresh reads still lands on one machine. If a miss runs several queries, multiply by that fanout before allowing for retries. The price of a cache is a second copy with its own lifetime. The database keeps the authoritative record, while the application must decide when its copy can answer and how much traffic to forward when it cannot.

## A table inside one process

Start with a hash table keyed by item ID. Store the public result and an expiration deadline. On lookup, hash the key, find its entry, and compare the deadline with a monotonic clock, which measures elapsed time without jumping when the wall clock changes. A usable entry is a hit. An absent or expired entry is a miss. On a miss, fetch the row, build the public result, and store it with a time to live (TTL), the interval before the entry stops counting as fresh. A write can delete the entry after the database commits.

This is enough for a small process with a bounded working set, the set of items it repeatedly touches. The entry can hold an immutable object in the format the handler already needs, so a hit costs a lookup and avoids serialization and a network round trip. Bound the table by memory or estimated object weight. A TTL limits age while a size bound limits how much memory a burst of distinct keys can occupy before those entries expire.

Run ten processes and the same item can occupy memory ten times. One writer can clear its own copy while nine peers keep serving the previous version. A restart wipes one process's working set. A coordinated rollout can wipe all ten. If several threads see the same deadline pass before any refill completes, several can fetch the same row. A shared cache reduces duplication across processes and gives them one place to invalidate a shared copy. It adds a network dependency and still needs a plan for concurrent misses.

## Which layer can answer

An HTTP cache stores an eligible response, normally keyed by method and target URI with any applicable request header selection such as `Vary`. Browser misses continue to the next HTTP hop. A content delivery network (CDN) can answer at the edge, and a reverse proxy such as Varnish or an NGINX proxy cache can answer nearer the app. The origin supplies freshness directives and validators. Operators may also purge a shared HTTP cache. [Browsers and Mobile Apps as System Clients](/field-notes/browsers-and-mobile-apps/) covers device storage and validation. [Content Delivery Networks in Production](/field-notes/content-delivery-networks/) covers edge cache keys, purges, and origin shields.

The application can reuse a product record even if every caller gets a different HTTP response. Its local cache stores an application object. Its shared cache, for example Redis or Memcached, may hold a serialized record across the fleet. Application code owns the key and the invalidation rules. On a shared miss the service queries the database. The database buffer pool caches index and table pages, with page management handled by the storage engine. A page hit avoids a storage read but still leaves query execution, visibility checks, and the response.

<figure>
  <a href="/images/field-notes/caches-in-production/read-path-en.svg" title="View full size"><img src="/images/field-notes/caches-in-production/read-path-en.svg" width="640" height="790" loading="lazy" decoding="async" alt="A miss at each layer travels from the browser to the CDN, reverse proxy, local application cache, shared application cache, and database. The first three layers can store HTTP responses. The database buffer pool stores pages. A page miss goes to storage." /></a>
  <figcaption>Figure 1. Each layer can stop a different kind of work. The browser and CDN articles cover the HTTP layers in detail.</figcaption>
</figure>

The sequence is illustrative. Many private responses skip shared HTTP caches. A load balancer can send successive requests to different processes, and an API gateway can authenticate or route them before the application looks up an object. [Load Balancers in Production](/field-notes/load-balancers/), [API Gateways in Production](/field-notes/api-gateways/), and [Web Servers and Application Servers in Production](/field-notes/web-and-application-servers/) cover those handoffs.

A key defines which callers can reuse a value. A service might store public fields under `product:v2:42:en-US`, where `v2` is the encoding version, 42 is the item ID, and `en-US` is the locale. Assemble eligibility and account prices separately. If a result depends on tenant, currency, region, or a permissions decision, include the relevant inputs in the key or keep the result out of the shared cache. Authorize each request before serving data that requires it. Every extra dimension reduces reuse, so cache the smallest result that callers can safely share.

## Four ways to put the cache on the path

### The application loads on a miss

In `cache-aside`, the app gets the key from the cache. On a hit it decodes the value and returns it. On a miss it acquires room in the database budget, reads the record, and tries to fill the cache. A fill failure can still leave this caller with a valid database result. A timeout on the initial lookup consumes part of the caller's time budget and should use the same bounded fallback as any other miss.

On a write, the app commits the database transaction, then deletes the cache entry. Updating the cache first exposes uncommitted data. If a reader misses after that early update, for example because the entry is evicted, it can fetch the old database value. Its fill can complete after the commit and restore that old value. Deleting first has the same refill race while the old version is still committed. Commit then delete orders the operations for the usual case, while an earlier read can still finish after both. The database commit and the cache delete have no shared transaction. If the delete fails after the commit, an existing entry can serve the old version for its entire remaining TTL. A value filled just before the write has almost the full TTL left.

### The cache owns the loader or writer

In `read-through`, the application calls a cache interface with a loader registered behind it. The interface checks for a hit, and on a miss calls the source, stores the result, and returns it. A library in the process can implement this interface. A service in front of a remote cache can also implement it. That boundary is a place to give all callers the same timeouts, negative entries, and request merging. A write made outside the interface still needs invalidation.

In `write-through`, the cache interface synchronously writes to storage as part of the write request and waits for the required result before it acknowledges success. One ordering commits the database and then publishes the committed value in the cache. A crash between those steps leaves a durable update with a stale copy. A client that sees an error after the commit needs idempotency, meaning a retry of the same operation has the same effect as the original. Concurrent publishers still need ordering by version.

In `write-behind`, the cache interface accepts a write and schedules the database update for later. The interface may immediately show the new value while a reader of the database still gets the old one. A process crash can lose any acknowledged writes held only in memory. A durable queue or log can make acceptance recoverable if the service waits for it before acknowledging. The drain still needs ordered application per key, duplicate handling, and limits on backlog. Pending writes are part of the system of record until they reach the database. Evicting a cached copy must leave the pending write safe.

<figure>
  <a href="/images/field-notes/caches-in-production/write-paths-en.svg" title="View full size"><img src="/images/field-notes/caches-in-production/write-paths-en.svg" width="640" height="900" loading="lazy" decoding="async" alt="Four timelines show cache aside reading and updating, read through loading behind the cache interface, write through acknowledging after storage and cache publication, and write behind acknowledging before storage catches up. A failed cache aside delete leaves the old value readable." /></a>
  <figcaption>Figure 2. Commit, cache visibility, and acknowledgement sit at different points in the four paths.</figcaption>
</figure>

<div class="table-scroll cache-table" tabindex="0" role="region" aria-label="Four cache patterns compared">

<table role="table">
  <thead role="rowgroup">
    <tr role="row">
      <th scope="col" role="columnheader">Pattern</th>
      <th scope="col" role="columnheader">Read visibility</th>
      <th scope="col" role="columnheader">Write path</th>
      <th scope="col" role="columnheader">Crash boundary</th>
      <th scope="col" role="columnheader">Useful when</th>
    </tr>
  </thead>
  <tbody role="rowgroup">
    <tr role="row">
      <th scope="row" role="rowheader"><code>cache-aside</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Read visibility</span><span>Hits can lag the committed row</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Write path</span><span>App commits, then deletes</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Crash boundary</span><span>Committed write survives. Delete may be lost.</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Useful when</span><span>App owns reads and writes</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>read-through</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Read visibility</span><span>Loader fills misses. Hits can lag until invalidated.</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Write path</span><span>Separate writer commits and signals the cache</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Crash boundary</span><span>Committed write survives. A fill can be retried.</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Useful when</span><span>Callers share loader policy</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>write-through</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Read visibility</span><span>Cache can lag until publication completes</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Write path</span><span>Interface commits and publishes before success</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Crash boundary</span><span>Commit can survive without publication or an acknowledgement</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Useful when</span><span>Synchronous storage fits write budget</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>write-behind</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Read visibility</span><span>Cache can lead storage while writes queue</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Write path</span><span>Interface accepts write, then drains it later</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Crash boundary</span><span>Acknowledged memory only writes can disappear</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">Useful when</span><span>Durable buffering and delayed storage are acceptable</span></td>
    </tr>
  </tbody>
</table>

</div>

## Expiring a copy and invalidating a version

An expire after write TTL starts when the cache stores an entry. It limits how long that entry can count as fresh. It says nothing about how old the source version already was when it arrived. An expire after access policy can keep a popular old entry alive whenever hits extend its deadline. Use an absolute freshness deadline or a version check for data with a maximum staleness requirement. If two layers cache the same object, resetting the full TTL when copying the entry into the local cache can extend its life. Propagate the original deadline or limit the local TTL to the remaining lifetime.

An invalidation is a signal that a known change made a copy obsolete. Deleting on the write path gives an immediate attempt. Recording an invalidation event in the same database transaction as the row update makes the intent recoverable. A relay then delivers it to caches with retries. This pattern is called a transactional outbox. The database transaction includes the recorded event, while cache delivery happens separately. Track delivery lag. A consumer can see duplicates or receive older events later, so apply invalidations idempotently and in version order for each key. A local copy also needs a way to recover after losing its invalidation stream, such as dropping the affected local keys before trusting remote hits again.

A read can revive an old value even when deletion succeeds. Reader A misses and gets version 7 from the database, then pauses. A writer commits version 8 and deletes the cache entry. Reader B fills version 8 first. If A then publishes version 7 unconditionally it overwrites version 8. If B never arrived, A could still refill the empty slot with version 7. A comparison against the cached value catches the first case. The second needs a retained minimum version, also called a fence, or a lease that the invalidation revokes.

<figure>
  <a href="/images/field-notes/caches-in-production/stale-refill-en.svg" title="View full size"><img src="/images/field-notes/caches-in-production/stale-refill-en.svg" width="640" height="672" loading="lazy" decoding="async" alt="Reader A fetched version 7 before a writer committed version 8. The writer deletes the old value and records a minimum version of 8. A later attempt to cache version 7 is rejected even if the payload slot is empty." /></a>
  <figcaption>Figure 3. An empty value slot can still carry an ordering constraint. The minimum version must outlive any old fill it is meant to reject.</figcaption>
</figure>

Have the database return data and its revision from the same snapshot. Compare and fill atomically at the cache. Give the payload a short TTL and keep the fence separately for the lifetime of possible delayed fills and stale source reads, or handle the missing fence by verifying with the authority. If invalidation has yet to arrive, the cache cannot infer the unseen version. A caller that must see its own write can carry the minimum acceptable revision and bypass any lower version, reading the primary or a replica known to have caught up. The same issue appears if a lagging replica supplies the refill after a successful delete. A refill from the primary, or from a replica checked against the needed revision, closes that route.

A version can also live in the key, such as `product:42:rev8`. A late fill of `rev7` cannot overwrite `rev8`. Readers must learn the current revision through a trustworthy pointer or from the request's own snapshot. A stale pointer still selects a stale value, and obtaining a fresh pointer on every read can bring back the database trip. Versioned keys work especially well when a parent object can publish an immutable child reference.

## What happens inside a cache

A three entry table repeatedly serves A, B, and C. A report then requests D, E, and F once each. Least recently used (LRU) evicts A, B, and C if it admits every new item. The report's scan has evicted all three useful entries. Exact LRU can use a hash table and a doubly linked list. Each hit moves an entry and updates shared metadata, which can be expensive under contention. Memcached's segmented LRU uses separate queues and background maintenance to approximate recency and reduce work on the request path. Its expiry checks on access and its background crawler reclaim expired entries at different times. An expired object can already be ineligible for reads while its bytes still occupy memory. [Memcached's implementation notes](https://memcached.org/blog/modern-lru/)

Least frequently used (LFU) favors entries used more often. A lifetime count can keep yesterday's popular item after traffic has moved on. TinyLFU uses a bounded sketch, a compact array of shared counters, to estimate recent frequency and periodically ages the counts. It compares a new candidate with an eviction candidate before admitting it. In Window TinyLFU (`W-TinyLFU`), a small recency window gives new arrivals a chance when a burst starts. When a candidate leaves that window it has to earn a place in the main segment. Caffeine uses this arrangement. For large variations in object size, also weigh entries by byte cost and track bytes saved. Reusing a large record can be valuable and can evict many useful small ones. [TinyLFU paper](https://arxiv.org/abs/1512.00727) · [Caffeine eviction design](https://github.com/ben-manes/caffeine/wiki/Efficiency)

A remote cache pays for client encoding, a connection pool slot, a network trip, shard scheduling, and decoding the response. It saves time when those costs are smaller than the work avoided. To route a key, one design hashes it onto a ring and assigns it to the first token clockwise. Adding a token changes ownership of the preceding interval. Virtual nodes put several tokens under each physical server to spread movement and the key population. With equal capacity and reasonably even token placement, adding a ninth server to eight moves about one ninth of uniformly hashed keys in expectation. Those keys may be cold at their new owners. A single hot key still lands on one owner. Redis Cluster illustrates a different implementation with explicit hash slots and slot ownership. [Consistent hashing paper](https://people.csail.mit.edu/karger/Papers/web.pdf) · [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)

## When misses arrive together

### One hot key expires

Suppose 1,000 concurrent requests see the same expired key before any refill completes. Without coordination this can produce 1,000 database reads. This is a cache stampede on one key. A per key singleflight group records the first in progress load. Later callers subscribe to its result, and the group removes the entry when that load finishes. Within one group that is one database attempt for this wave. A local group across 20 application processes can still produce up to 20 attempts. Fleet wide collapse needs a shared owner, a short lease with safe publication, or a service that performs the load on behalf of callers. A mutex is another option. Callers must check the cache again after acquiring it.

<figure>
  <a href="/images/field-notes/caches-in-production/hot-key-en.svg" title="View full size"><img src="/images/field-notes/caches-in-production/hot-key-en.svg" width="640" height="634" loading="lazy" decoding="async" alt="Two paths for 1,000 concurrent misses on one key. Independent refills issue up to 1,000 database reads. Singleflight inside one group elects one loader and shares its result with 999 waiting callers." /></a>
  <figcaption>Figure 4. Request coalescing reduces load at the database. The load still needs a deadline and the waiting queue needs a bound.</figcaption>
</figure>

A slow loader now delays its waiters. Bound waiting by their deadlines and bound the load itself. Use a load context that can outlive the first caller's cancellation when other callers are still waiting. Avoid letting all waiters retry together when the leader fails. A soft deadline can trigger background refresh while an old copy is still served under a hard deadline. Keeping an entry without automatic expiry also requires a refresh health signal and a limit on how old a response may be. Probabilistic early refresh increases the chance of a refresh as expiration approaches. It reduces collisions but provides no guarantee of one loader, so keep the same downstream budget. [Stampede prevention paper](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf)

### Missing items and polluted negatives

Repeated reads for a nonexistent ID can all pass through to storage, a failure often called cache penetration. Cache a verified absence briefly as a distinct value, and invalidate it when the item is created. A timeout or temporary database error provides no evidence of absence. Storing it as missing hides real items until the negative expires. An absence observed on a lagging replica has the same risk. A flood of distinct invalid keys rarely hits a negative cache and can evict useful entries. Validate inputs, cap memory or admission for negatives, and rate limit origin attempts by traffic class. Keep authorization failures scoped to the identity and policy that produced them.

### Many keys disappear together

A batch fill with identical deadlines, a shard outage, or a fleet restart can give the service a wave of misses across many keys, sometimes called a cache avalanche. A cache at its memory limit can look just as cold when scan traffic evicts its working set faster than normal traffic can reuse it. Randomize lifetimes within the freshness budget for batch expiry. Use admission control and a size bound for churn. During an outage treat cache timeouts separately from ordinary misses, stop spending the full timeout on every request once the cache is known to be unavailable, and keep a rate and concurrency limit in front of the database. Stale copies for eligible routes, partial responses, or explicit errors take the remaining traffic. Restore cache traffic and prewarm gradually under the same budget.

### A hit can still overload a shard

A hot key can exhaust one shard's processing or network capacity while almost every lookup hits. A large key can monopolize connection or network time, create decoding spikes, and displace many smaller entries. Measure per shard request and byte rates and sample the keys causing the most load. Keep a bounded local copy of a hot immutable object, split a large value along the fields callers actually need, or replicate reads of a hot value when the application can reconcile freshness. Adding capacity by hashing more keys across more shards helps the aggregate and gives an individual key only one owner. Split or replicate that key deliberately when it exceeds one owner's budget.

## From one process to multiple regions

A local cache fits when one process serves enough repeat traffic and its memory limit can hold the useful entries. A shared remote cache becomes useful as processes multiply, warm the same objects independently, and need common invalidation. When network trips or a few extremely popular keys dominate remote load, add a bounded local tier above it. The local tier absorbs bursts and has a shorter freshness window or receives invalidation messages. Measure the remote hit rate over the traffic that actually reaches it. At 80% local hits and 90% remote hits conditional on a local miss, 2% of requests miss both tiers.

When a shared node runs into memory or throughput limits, partition by key. A rolling migration may make moved keys cold, so cap movement, warm only high value keys, and watch the database during failover as well as planned rebalancing. A hot key needs the separate treatment described above. Cross region calls add distance to every remote hit. A regional cache fed by a regional read replica saves that trip at the cost of lag. Put a time or version budget on the data that can be served there. If a replica is 5 seconds behind and fills an entry for 30 seconds, a reader could see a version about 35 seconds behind by expiration in that scenario. Lag and refreshes without version checks can produce a longer gap. A write confirmation page can route to the primary until the required revision reaches the region. Give each region its own fallback budget so losing one cache cannot exhaust a shared database.

## Operating the miss path

Start the dashboard with origin queries per second, per key class and per shard, against tested capacity. Publish the fraction of requests that hit, miss, time out, bypass, or receive stale data for each layer. A healthy average hit rate can hide the one item or tenant whose misses exhaust a connection pool. Track queueing for a cache or database connection, cache timeout rates, and hit and miss latency separately, including the tail. A slow cache miss pays for the failed lookup and the database work. The notes on [connection pools](/field-notes/connection-pools/), [timeouts](/field-notes/timeouts/), [retries](/field-notes/retries/), and [network latency](/field-notes/where-network-latency-comes-from/) explain those costs in detail.

Track cache memory and key size, age at eviction, eviction rate, and expiry rate. Evictions rising before TTL suggests capacity or admission pressure. Expirations spiking together suggest aligned deadlines. Record failed deletions, invalidation lag, oldest pending write, and the count and duration of sampled stale serves. In traces put the cache decision, key class, value revision, loader result, and fallback reason next to the database span. Sample hot keys safely without putting raw user identifiers into metric labels. A write and read probe can measure time to converge across replicas and processes. A hit is evidence of reuse. The probe checks whether that reused copy is current enough.

Enforce rate and concurrency budgets for database fallback before relying on cache capacity. In the product example, if the read budget is 2,000 queries per second, offer at most that many database reads from this route under the tested load mix and reduce the budget if other work consumes it. Keep queues short enough for caller deadlines. During a cold test disable or slow one cache shard, recycle a set of app instances, and check that cheap errors or allowed stale responses occur before database saturation. During a format migration, accept the previous encoding or warm the new namespace progressively. Flipping every key at once behaves like a full purge. A targeted invalidation retains useful entries and leaves more room for recovery.

## What production systems made explicit

In 2013, Facebook documented a Memcache deployment where a miss could obtain a per key lease token. A client needed the token to fill, and deleting the key invalidated outstanding tokens. The lease addressed two separate hazards, duplicate loads and stale fills. The paper also describes routing a lookup that gets no response from a cache server to a small shared pool named Gutter. It reduced repeated fallbacks for the same lost keys without remapping their entire load to the remaining normal cache servers. The spare path still had limited capacity. [Scaling Memcache at Facebook](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala)

Meta's 2022 report describes measuring cache consistency from a client's view. Its Polaris system consumes invalidation events, queries cache replicas, and checks suspect results again at later intervals. This distinguishes a value that is briefly behind from a persistent disagreement and avoids immediately sending every suspect read to the database. A sampled measure of how long a version takes to become visible answers a different operational question from the hit rate. [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/)

## Changes in the last few years

RFC 9111 updated the HTTP caching standard in 2022, including rules for freshness and serving stale responses. The `Cache-Control` extensions `stale-while-revalidate` and `stale-if-error` already appeared in RFC 5861 in 2010. The first permits serving an HTTP response stale for a bounded interval while attempting revalidation in the background. The second permits reuse on eligible errors for a bounded interval. These are established HTTP mechanisms. An application's object cache needs its own policy for permitted stale reads, limits, and invalidations. An expired HTTP response and an outdated database revision have separate clocks. [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) · [RFC 5861](https://www.rfc-editor.org/rfc/rfc5861.html)

A 2024 Cloudflare engineering example used probabilistic early revalidation in a Worker to avoid a separate lock service for an HTTP cache. It illustrates when a team might trade deterministic exclusion for fewer coordination calls. The approach can admit zero or multiple refreshes in one interval, so a shared application cache protecting a fragile query still needs a hard origin limit. In process, Caffeine illustrates an established alternative for a different problem. Its admission policy keeps scarce local memory focused on reusable entries, while its asynchronous refresh can keep an old value available during loading. The 2024 refresh guide shows how a lookup can trigger refresh after a soft deadline while a separate expiry deadline still applies. Both require a separate freshness contract when source data changes. [Cloudflare implementation](https://blog.cloudflare.com/sometimes-i-cache/) · [Caffeine refresh documentation](https://github.com/ben-manes/caffeine/wiki/Refresh)

Managed caches have changed how teams buy capacity. In 2023 AWS launched ElastiCache Serverless with usage based billing for storage and compute. Its documentation describes charging by storage in GB hours and processing units that reflect compute and transfer. This is one provider's operating model. Applications still depend on a stateful cache even when their own workers are stateless. The provider absorbs some capacity management while the service retains decisions about key distribution, invalidation, and what happens when the cache slows down. [Launch announcement](https://aws.amazon.com/about-aws/whats-new/2023/11/amazon-elasticache-serverless/) · [Metering documentation](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.corecomponents.html)

## Alternatives for the work you want to remove

A read replica replays database changes and supports ordinary queries. Use it when queries are diverse and the extra capacity is worth the lag. It keeps the database's query and visibility model, but each read still executes on the replica and waiting for a particular revision can add latency. A shared cache saves repeated query and computation cost when the same inputs recur. It also introduces explicit freshness and invalidation for each cached result.

A materialized view stores the result of a query, for example a report over many rows. Its freshness comes from refresh or maintenance rules. A database such as PostgreSQL can store that result and refresh it explicitly, so readers query a stable relation instead of filling ad hoc entries on demand. Updating a derived field on the write path, such as maintaining a count in the same database transaction, can give readers a consistent value at the cost of extra write work, contention, and repair or backfill when the logic changes. A cache is often cheaper for an expensive result that only a small active subset of records ever requests. [PostgreSQL materialized views](https://www.postgresql.org/docs/current/rules-materializedviews.html)

A shared cache is optional when a direct indexed read is already cheap and comfortably within capacity. A remote lookup can make a rarely reused result slower, especially on misses. Treat an in memory store used as the authoritative record as a database. Its acknowledgement, persistence, replication, backup, and recovery settings must meet the durability required for the data. A name such as Redis does not set that contract. Treat a fleet wide flush as taking away a read tier and budget for the resulting traffic before issuing one.

## The design review starts with a cold cache

Identify the work that a hit saves and where the misses concentrate. Broad read amplification calls for reuse or less work per request. A single hot key calls for a per key capacity and refill plan. Record which store owns each field, the maximum age a caller can observe, and which writer or change stream owns invalidation. Check whether the freshness promise still holds when a fill races a write, a replica lags, or a regional invalidation subscriber disconnects. Give values that affect money, inventory commitments, or authorization a fresh path when their correctness requires it.

Draw the boundary around each possible failure. Losing one process should warm one local cache. Losing one shard should consume only its portion of the fallback budget. A rollout, DNS or network failure, or global purge can remove an entire tier. Size the origin protection for those cases and agree which requests may see a stale value, which may queue briefly, and which will receive an error. Measure the time between a committed change and the last stale answer users can see. If that interval or the operating cost exceeds what the route can afford, a cheaper query or a different data placement may be enough.

For each cacheable value, keep three facts together. Its key defines who may reuse it. Its version and deadline define when it may answer. Its miss path defines how much load the source can accept. Those facts let you reason about the same cache when it is warm, when a writer changes the data, and when the entire tier is gone.

## Further reading

- [RFC 9111, HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111.html) specifies response selection, freshness, and validation at HTTP boundaries.
- [RFC 5861, HTTP Cache-Control Extensions for Stale Content](https://www.rfc-editor.org/rfc/rfc5861.html) specifies separate windows for background validation and serving stale responses on errors.
- [Scaling Memcache at Facebook](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala) traces leases, cache failure isolation, and invalidation across regions.
- [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/) shows how to test convergence from outside the cache.
- [Caching challenges and strategies](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/) describes cold start testing, fallback budgets, and tradeoffs around caching errors.
- [TinyLFU](https://arxiv.org/abs/1512.00727) explains how a frequency sketch helps distinguish a reusable value from a one time scan.
- [Replacing the cache replacement algorithm in memcached](https://memcached.org/blog/modern-lru/) walks through segmented queues and the background expiry crawler.
- [Consistent Hashing and Random Trees](https://people.csail.mit.edu/karger/Papers/web.pdf) gives the original motivation for limiting key movement as cache ownership changes.
- [Optimal Probabilistic Cache Stampede Prevention](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf) analyzes how random early refresh reduces concurrent recomputation.
- [Caffeine refresh documentation](https://github.com/ben-manes/caffeine/wiki/Refresh) describes when asynchronous refresh starts and what happens to the old value while it runs.

<style>
  .prose .cache-table > table { min-width: 0; table-layout: fixed; }
  .prose .cache-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  .prose .cache-table tbody th { background: none; text-transform: none; }
  .prose .cache-table-label { display: none; }
  @media (max-width: 600px) {
    .prose .cache-table :is(table, tbody, tr, th) { display: block; }
    .prose .cache-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .prose .cache-table tbody th { background: var(--color-bg-raised); border-right: 0; padding: 10px 12px; }
    .prose .cache-table td {
      display: grid;
      grid-template-columns: minmax(0, 6.8rem) minmax(0, 1fr);
      gap: 8px;
      border-right: 0;
      padding: 8px 12px;
      font-size: .875rem;
    }
    .prose .cache-table-label { display: block; font-weight: 700; }
  }
</style>
