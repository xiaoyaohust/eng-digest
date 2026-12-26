---
title: "Connection Pools in Production"
description: "Follow one database query from an expensive handshake to a borrowed connection, then work out how large the pool should be, what a borrowed session leaves behind, where a proxy helps, and how a full pool turns a slow query into an outage."
date: 2026-12-26T20:55:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, connection-pool, databases, postgresql, http, capacity, reliability]
featured: true
draft: false
socialImage:
  src: "/social/connection-pools.png"
  alt: "Forty application instances sharing a small set of database connections through a pool, with a short waiting line in front of it"
  width: 1200
  height: 630
---

An orders service answers 5,000 requests per second, and each request needs one database query that takes 2 ms. The query is cheap. Opening a connection to run it costs several network round trips, a password proof, and a new process on the database server, so a service that connects for every request spends most of its effort on introductions. A connection pool keeps a set of open connections and lends them out one at a time. That sounds like a small optimization, and it changes three things at once: how long a request takes, how much work the database will accept at the same moment, and what happens when the database slows down. This article builds a pool from its simplest form, looks inside the ones that production systems use, works out how large a pool should be, and then follows the failures that a pool can cause as well as the ones it prevents.

## The price of saying hello

A client cannot send SQL to PostgreSQL on a new socket. It first opens a TCP connection, asks whether the server supports encryption, completes a Transport Layer Security (TLS) handshake, names the user and database, and proves that it knows the password. Each step waits for an answer before the next one can start.

<div class="table-scroll" role="region" aria-label="Round trips needed before the first query on a new PostgreSQL connection" tabindex="0">

| Step | Round trips | What it settles |
| --- | --- | --- |
| TCP handshake | 1 | Both kernels hold state for the connection |
| `SSLRequest` and its one byte answer | 1 | The server is willing to use TLS |
| TLS handshake | 1 with TLS 1.3, 2 with TLS 1.2 | Keys and the server's identity |
| Startup message and authentication request | 1 | User, database, and authentication method |
| SCRAM password exchange | 2 | The client knows the password and the server knows its stored proof |
| Total before the first query | 6 or 7 | |

</div>

SCRAM is the challenge and response method that PostgreSQL uses for passwords. The message order comes from the [PostgreSQL protocol documentation](https://www.postgresql.org/docs/current/protocol-flow.html) and its [SASL chapter](https://www.postgresql.org/docs/current/sasl-authentication.html). I checked the count by placing a small logging proxy between `psql` and a local server. The trace also showed a detail that no table of protocols would reveal: PostgreSQL 14 accepted only one elliptic curve by default, the client guessed a different one, and the TLS 1.3 handshake needed an extra round trip to agree. PostgreSQL 18 added that second curve to its default list. Measure your own handshake before trusting anyone's count, including this one.

Suppose a round trip inside one zone takes 0.5 ms and the two sides together spend 5 ms on cryptography and session setup. These inputs, like the others in the calculations below, are planning assumptions to replace with your own measurements. Six round trips and the setup work take 8 ms. The query then needs 2.5 ms including its own round trip. A request that opens its own connection spends 10.5 ms with the database, and 76 percent of that is setup. If the database is in another region with a 30 ms round trip, the handshake alone takes 180 ms.

A laptop gives a rough sense of how far apart the two cases can be. On one machine, over the loopback interface, eight `pgbench` clients that kept their connections ran between 85,000 and 131,000 simple reads per second. When every transaction opened its own encrypted connection, the same eight clients managed between 237 and 394. The ratio was above 300 in each pair of runs. A tiny query on a local link exaggerates the effect, and macOS creates processes slowly, so take the direction from this test and the size from your own.

### What the server pays

PostgreSQL starts a new operating system process for every connection. That process has private memory for its catalog cache, its plans, and its sort space. Andres Freund measured the overhead of a connection running a simple read workload at about 7.6 MiB, and at about 1.3 MiB when the server used huge pages. [Measuring the memory overhead of a Postgres connection](https://blog.anarazel.de/2020/10/07/measuring-the-memory-overhead-of-a-postgres-connection/) At 5,000 connections that is roughly 37 GiB in the first case and 6.3 GiB in the second, before any query asks for memory to sort. MySQL and other servers use a thread per connection by default, which costs less than a process and still costs something.

Creating the process has a price in processor time as well. If each new connection costs the server 2 ms of CPU, then 5,000 new connections per second occupy ten cores that never read a row.

The server also has a hard limit. PostgreSQL sets `max_connections` when it starts, the default is typically 100, and three of those are held back for superusers. Shared memory is sized from this value, so raising it has a cost even when the extra slots stay empty. [PostgreSQL connection settings](https://www.postgresql.org/docs/current/runtime-config-connection.html)

### What the client runs out of

The machine that closes a TCP connection first keeps a record of it in the `TIME_WAIT` state, usually for 60 seconds on Linux, so that late packets cannot be mistaken for a new conversation. While the record exists, the same combination of addresses and ports is generally not available for a new connection to the same destination.

Spread the 5,000 requests over ten instances. Each opens and closes 500 connections per second to one database address, and after a minute each holds about 30,000 of these records. The default Linux range has 28,232 local ports. The service fails with an error about assigning an address while its CPU is idle and the database looks healthy. The [ports field note](/field-notes/ports-sockets-connections-and-capacity/) works through this limit, and the [article on TCP connection costs](/field-notes/tcp-connection-costs/) covers handshake and memory budgets in more depth. This article takes those costs as given and studies the component that spreads them over many requests.

## Three simple designs and where each one stops

### Open, use, close

One connection per request is the easiest design to reason about. Nothing is shared, so nothing leaks between requests, and a crash cleans up after itself. A nightly job or an administrative tool needs nothing more. The design stops working when the arrival rate makes setup the largest expense, as above, or when a burst of requests asks the server for more connections than it allows.

### One shared connection

The next idea is to open a single connection at startup and guard it with a lock. Setup now happens once. A PostgreSQL connection runs one query at a time, so the lock also serializes the whole service. At 2.5 ms per query, the ceiling is 400 queries per second. Worse, every caller inherits the slowest one. If somebody runs a report that takes three seconds while 300 requests arrive per second, 900 requests are standing in line when it finishes. When the database restarts, the only connection dies and every request fails until something notices.

### A fixed set of connections

The natural repair is to open twenty connections and hand them out. In Go this takes a few lines:

```go
type Pool struct {
	idle chan *Conn // filled with 20 open connections at startup
}

func (p *Pool) With(ctx context.Context, fn func(*Conn) error) error {
	select {
	case c := <-p.idle:
		defer func() { p.idle <- c }()
		return fn(c)
	case <-ctx.Done():
		return ctx.Err()
	}
}
```

This is a correct small pool, and it already has two good properties. The caller passes a function, so the connection comes back even when the function returns an error. A caller that waits too long gives up when its context expires. Twenty connections at 2.5 ms each can carry up to 8,000 queries per second.

The gaps appear over weeks of operation. A connection whose server vanished goes back on the channel and fails the next borrower, and the one after that. A connection that was left inside an open transaction carries its locks to a stranger. Nothing replaces a dead connection, so the pool shrinks until it is empty. All twenty are opened at startup even if the service is idle, and nobody can see how long callers wait. A production pool is this program plus answers to those problems.

## What a pool keeps track of

A pool is a small scheduler for a scarce resource. The vocabulary is worth fixing early. A connection is *idle* when it is open and nobody holds it, and *leased* when a caller has borrowed it. Taking one is called acquiring, borrowing, or checking out. The time a caller spends in line is *wait time*, and the time it then keeps the connection is *hold time*. Those two numbers explain most of what a pool does.

Each connection moves through a small set of states. It is created, which includes every round trip in the first table. It becomes idle or goes directly to a waiting caller. It is leased, and on return it is cleaned and either becomes idle again or is discarded. A background task removes connections that have been idle too long or have lived too long. If all connections are leased and the pool may not grow, the caller joins a queue with a time limit.

<figure>
  <a href="/images/field-notes/connection-pools/lifecycle-en.svg" title="View full size"><img src="/images/field-notes/connection-pools/lifecycle-en.svg" width="640" height="990" loading="lazy" decoding="async" alt="Top: creating a connection takes TCP, TLS, and authentication steps. The connection then moves between idle and leased, passing a check on the way out and a reset on the way back. A connection that fails the check, exceeds its idle time, or passes its maximum lifetime is closed. Middle: a caller that finds no idle connection waits in a queue and leaves either with a connection or with a timeout. Bottom: with first in first out order every connection stays in use, and with last in first out order a few stay busy while the rest become idle and can close." /></a>
  <figcaption>Figure 1. A connection cycles between idle and leased many times and is created once. The queue in front of it has two exits.</figcaption>
</figure>

### Which idle connection to lend

When several connections are idle, the pool has to choose. A queue lends the one that has rested longest, which is first in, first out. A stack lends the one returned most recently, which is last in, first out.

The difference shows at low traffic. Take 20 open connections and 40 borrows per second that hold for 5 ms each. On average 0.2 connections are in use. A queue touches every connection once each half second, so none is ever idle for long, and all 20 stay open around the clock. A stack serves nearly everything with one or two connections. The other 18 reach their idle limit and close, and the server gets its memory back. The busy ones are also the ones most likely to have warm caches in the server process.

The queue has its own merits. Regular use keeps firewalls and load balancers from forgetting a quiet connection. If the address in front of the database is a balancer over several replicas, rotating through all connections also spreads the load.

<div class="table-scroll" role="region" aria-label="How five pools choose a connection and serve waiting callers" tabindex="0">

| Pool | Idle connection it lends first | Order for waiting callers |
| --- | --- | --- |
| HikariCP (Java) | The one this thread returned most recently, then any free one found by scanning a shared list | A fair handoff queue |
| Go `database/sql` | The most recently returned | A waiter chosen at random |
| `pgxpool` (Go) | Usually the most recently returned, in generations | Arrival order |
| SQLAlchemy `QueuePool` (Python) | The longest idle, or the most recent with `use_lifo` | Not documented |
| PgBouncer | The most recently returned, or rotation with `server_round_robin` | Arrival order |

</div>

These come from the source code and documentation of each project as of December 2026. [HikariCP `ConcurrentBag`](https://github.com/brettwooldridge/HikariCP/blob/dev/src/main/java/com/zaxxer/hikari/util/ConcurrentBag.java) · [Go `database/sql`](https://github.com/golang/go/blob/master/src/database/sql/sql.go) · [`puddle`, the pool under `pgxpool`](https://github.com/jackc/puddle) · [SQLAlchemy pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html) · [PgBouncer configuration](https://www.pgbouncer.org/config.html)

HikariCP has a further reason for its order. Threads that reuse their own last connection rarely compete for a shared lock. Each thread keeps a short private list, and an entry is claimed with a single atomic compare and swap. Only a thread that finds nothing there looks at the shared list, and only then does it wait for a handoff. The choice serves processor caches and lock contention first, and any effect on idle connections is secondary.

The Go entry in the last column surprises people. When a connection comes back and callers are waiting, `database/sql` gives it to a random one. Under a long queue, a request can wait much longer than others that arrived after it. The average is the same and the tail is wider.

### Who waits, and for how long

The queue needs a limit. HikariCP calls it `connectionTimeout` and sets it to 30 seconds unless told otherwise. SQLAlchemy also defaults to 30 seconds. PgBouncer waits 120 seconds. Go has no pool setting for it and uses the deadline of the caller's context, so a call without a deadline can wait forever.

These defaults suit a program that would rather be late than fail. A web request with a one second budget gains nothing from a connection that arrives after 29 seconds. The user has left, and the work done for them delays somebody who is still there. Set the wait limit well below the request deadline, so that a full pool produces a quick and legible error.

### Lifetime, idle time, and size

Three more settings govern the quiet hours.

An idle limit closes connections that nobody has used for a while. HikariCP uses ten minutes and applies it only when the pool is allowed to shrink. PgBouncer also uses ten minutes, and `pgxpool` uses thirty.

A maximum lifetime retires a connection by age even when it is busy. It bounds the memory that a long lived server process accumulates, and it lets the pool discover new addresses after a failover or a scaling event. A leased connection is left alone and is closed when it returns. The HikariCP documentation recommends setting the lifetime several seconds shorter than any limit imposed by the database or the network.

Age has a trap. Imagine a deploy that starts 200 instances within one minute, each opening 20 connections. All 4,000 are the same age. With a fixed lifetime of 30 minutes, they all expire in the same minute, and the database receives 67 new connections per second in a wave that repeats every half hour. Random variation breaks the wave. HikariCP used to vary the lifetime by up to 2.5 percent and raised that to 25 percent in version 6.1.0, with the stated aim of avoiding mass expiry. With 25 percent, the same 4,000 connections retire over about eight and a half minutes, near 8 per second. In `pgxpool` the variation is a separate setting, and it is zero until you choose a value. [HikariCP changes](https://github.com/brettwooldridge/HikariCP/blob/dev/CHANGES)

The last setting is whether the pool may shrink at all. HikariCP recommends a fixed size: leave `minimumIdle` alone, and the pool holds `maximumPoolSize` connections at all times. The reasoning is that a pool that shrinks at night has to grow during the morning rush, which is when new connections are most expensive. The argument on the other side is about shared databases. If 60 services each hold their full size all day, the database carries thousands of idle connections for peaks that never coincide. A fixed size suits one service that owns its database. A pool that shrinks suits many services with different schedules, or a fleet that is charged for each connection.

Go has a default that catches many teams. `database/sql` keeps only two idle connections, and its maximum is unlimited. A program that sets the maximum to 50 and forgets the idle setting will open up to 50 under load, close 48 as soon as they come back, and open them again a moment later. It has a pool on paper and pays for handshakes all day.

## Checking that a connection still works

A pooled connection can die in silence. The server restarts, a firewall drops an idle flow, or a cable is pulled. The local socket still looks open, because TCP reports nothing until someone sends data. The next borrower discovers the truth.

The bad case is a peer that has vanished without sending a reset. The kernel retransmits the query and waits longer after each attempt. With the default Linux setting `tcp_retries2 = 15`, it can take more than 924 seconds to give up. [Linux TCP settings](https://docs.kernel.org/networking/ip-sysctl.html) A borrower without its own time limit will hold that connection for about 15 minutes, and the pool will count it as busy.

<div class="table-scroll" role="region" aria-label="Ways to detect dead connections and what each one costs" tabindex="0">

| Strategy | What it costs | What it misses | Example |
| --- | --- | --- | --- |
| Test on every borrow | One round trip added to every hold | A failure between the test and the query | SQLAlchemy `pool_pre_ping` |
| Test only after a quiet period | A round trip on some borrows | Death within the quiet period | HikariCP after 500 ms, `pgxpool` after 1 second, PgBouncer after 30 seconds |
| Probe idle connections in the background | Steady light traffic | Death since the last probe | HikariCP `keepaliveTime`, 2 minutes by default |
| Use it, and replace it on a connection error | Nothing in the normal case | Queries that cannot be repeated safely | Go retries twice, then insists on a new connection |

</div>

The cost of the first row is easy to underestimate. A 0.5 ms test in front of a query that holds the connection for 2.5 ms raises the hold time by 20 percent. The pool now needs 20 percent more connections for the same traffic. The second row removes nearly all of that cost on a busy service, since a connection used 100 ms ago rarely needs an examination.

No test closes the gap between checking and using. The server can restart a microsecond after it answers. Every client therefore needs the last row in some form, and the last row depends on whether the query may run twice. The Go library retries only when the driver reports `ErrBadConn`, an error that drivers are supposed to return only if the server cannot have executed the statement. A connection lost after the query was sent leaves an unknown outcome, and repeating an insert may insert twice. The [article on RPC and REST](/field-notes/rpc-rest-and-grpc/) discusses keys that make such repeats safe.

TCP keepalive works one layer below. It asks the other kernel whether the connection exists, and it can keep a firewall's record alive. It cannot tell whether the database process behind the socket is stuck. The [keep alive field note](/field-notes/keep-alive-reuse-probes-and-timeouts/) covers probe timing, idle timers along the path, and the settings that bound a dead peer. For a pool, three rules from there are enough: enable keepalive on pooled sockets, retire idle connections before the shortest timer on the path does, and give every query its own deadline.

## State that a borrower leaves behind

A new connection is a clean session. A returned one has a history, and the next borrower inherits it.

<div class="table-scroll" role="region" aria-label="Session state that can leak between borrowers" tabindex="0">

| What was left | What the next borrower sees | What removes it |
| --- | --- | --- |
| An open transaction | Old data, held locks, and a commit that includes someone else's writes | `ROLLBACK` on return |
| A failed transaction | Every statement is rejected until it ends | `ROLLBACK` on return |
| `SET search_path` or a tenant setting | Queries that read another tenant's tables | `RESET ALL`, or `SET LOCAL` inside a transaction |
| Temporary tables | A name that already exists, or somebody else's rows | `DISCARD TEMP`, or `ON COMMIT DROP` |
| Session advisory locks | A lock that nobody remembers to release | `pg_advisory_unlock_all()`, or locks scoped to a transaction |
| Prepared statements | A name collision, or memory that grows | `DEALLOCATE ALL`, or a driver that tracks names |

</div>

Pools differ in how much they clean. SQLAlchemy issues a rollback on every return and warns that this may not be enough for other kinds of state. In session mode, PgBouncer runs `DISCARD ALL`, which clears everything and also throws away cached plans. Go lets the driver decide through a reset hook. HikariCP restores the settings it knows about, such as isolation level and read only mode, when the application changed them through the JDBC interface. A `SET` sent as plain SQL is invisible to it.

The tenant row deserves the most care. Many systems with row level security set a variable such as `app.tenant_id` at the beginning of a request and let database policies filter by it. If one request sets it for the session and a later request forgets to set it, the later request runs with the earlier tenant's identity. No error appears. Using `SET LOCAL` inside an explicit transaction ties the value to the transaction, so it disappears at commit or rollback whether or not anybody remembers.

Poolers themselves can get this boundary wrong. PgBouncer 1.26.2, released on December 15, 2026, fixed a flaw in which transaction and statement pooling could return a server connection to the pool while its client was still sending a large message. The rest of the message then went to whichever connection next used that slot, possibly one authenticated as another user. The default session mode was not affected. [PgBouncer changelog](https://www.pgbouncer.org/changelog.html) A shared connection is a security boundary, and the software that shares it needs prompt patches.

## How large the pool should be

Start with what the traffic needs. Little's law says that the average number of items in a system equals the arrival rate multiplied by the time each one stays. For a pool, with averages throughout:

```math
\text{in use} = \text{borrow rate} \times \text{hold time}
```

If a service borrows 800 times per second and holds each connection for 10 ms, eight connections are in use on average. The hold time runs from acquiring to returning. It includes the network, the query, and any code that runs in between. A handler that calls a payment provider for 300 ms while it holds a connection has a hold time of at least 300 ms, whatever the database dashboard says about query time.

Eight is an average, and a pool of exactly eight would have a line that never ends. How much extra to add depends on how uneven the traffic is. The following numbers assume random arrivals and hold times that vary in the common exponential pattern, with the standard Erlang C formula for the wait.

<div class="table-scroll" role="region" aria-label="Mean wait for a connection at 800 borrows per second" tabindex="0">

| Pool size | Mean wait when the hold time is 10 ms | Mean wait when the hold time is 12 ms |
| --- | --- | --- |
| 9 | 6.5 ms | Grows without limit |
| 10 | 2.0 ms | 26 ms |
| 12 | 0.35 ms | 1.8 ms |
| 16 | 0.01 ms | 0.08 ms |

</div>

Read the second row from left to right. The database became 20 percent slower, and the wait in front of it became more than ten times longer. This is the reason that a service can look healthy for months and then fall over after a small regression in one query. The first few connections beyond the average remove most of the waiting, and beyond 16 almost none is left to remove.

<figure>
  <a href="/images/field-notes/connection-pools/sizing-en.svg" title="View full size"><img src="/images/field-notes/connection-pools/sizing-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top: a chart of mean wait against pool size for hold times of 10 and 12 milliseconds. Both curves rise steeply as the pool approaches the average number of connections in use, and both are close to zero at 16. Middle: throughput of a read benchmark is 0.26 million transactions per second with 10 clients, 1.65 million with 100, and 1.72 million with 1000, while mean latency grows from 0.04 to 0.58 milliseconds. Bottom: 40 instances with 20 connections each need 800, a rolling deploy needs 1000, and scaling to 100 instances needs 2000, compared with a server limit of 500." /></a>
  <figcaption>Figure 2. Too few connections make callers wait. Too many make the database slower. The product of pools and instances reaches the server limit sooner than either number suggests.</figcaption>
</figure>

### Why more is slower

A database has a certain number of cores and a certain amount of storage bandwidth. Once those are busy, another active connection adds no capacity. It takes a share of the same cores, and the server spends more time switching between processes, waiting for internal locks, and refilling processor caches. Throughput reaches a knee and then levels off or falls.

A published benchmark shows the shape. Freund ran read only queries against data in memory on a 72 vCPU virtual machine. With 100 clients the server completed 1.65 million transactions per second, and with 1,000 clients 1.72 million. Ten times the connections brought 4 percent more throughput. By Little's law, the average transaction went from about 0.06 ms to 0.58 ms. This was a friendly case, with a new version of PostgreSQL and no writes. Workloads that write or compete for locks usually fall after the knee. [Improving Postgres connection scalability](https://techcommunity.microsoft.com/blog/adforpostgresql/improving-postgres-connection-scalability-snapshots/1806462)

If the waiting has to happen somewhere, the pool is a better place than the database. A request waiting in the application holds a little memory. A query waiting inside the database holds a process, a snapshot that blocks cleanup, and perhaps row locks that stop others.

### The formula and its limits

The PostgreSQL wiki offers a starting point, and the HikariCP project made it famous:

```text
active connections = (core_count * 2) + effective_spindle_count
```

A server with 16 physical cores and a fully cached data set gets 32. The number surprises people who are used to pools of several hundred. [Number of database connections](https://wiki.postgresql.org/wiki/Number_Of_Database_Connections) · [About pool sizing](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing)

Four details decide whether it applies. The core count excludes hyperthreads, and a cloud vCPU is often one hyperthread, so 32 vCPUs may be 16 cores. The spindle count describes spinning disks. The wiki says that nobody had analyzed how the formula works with solid state drives, and network storage behaves differently again. The number counts connections that are doing work, and a connection held open while the application thinks is not one of them. Most of all, the result describes the whole database. If 40 instances share it, 32 active connections are less than one for each instance, and no setting inside a single instance can express that.

Treat the formula as the first point of a load test. Run the expected mix of queries, raise the number of active connections in steps, and watch where throughput stops rising while latency continues to climb.

### Pools multiply

Each process has its own pool, and none of them knows about the others. Forty instances with a maximum of 20 can open 800 connections. If `max_connections` is 500, the service works on ordinary days, because the pools are rarely full. A rolling deploy that is allowed 25 percent extra capacity runs 50 instances for a few minutes and can ask for 1,000. An autoscaler that reaches 100 instances can ask for 2,000. The scaling event usually happens because of high load, so the database begins refusing connections at the worst possible moment.

Work backward from the server. Suppose 47 connections are set aside for other services, migrations, and monitoring, and 3 for superusers. That leaves 450. Divided by the 50 instances that exist during a deploy, each may have 9. Runtimes that start several worker processes per instance need to divide again. If the result is smaller than what one instance needs by Little's law, the arithmetic is telling you that instances cannot own their connections any more, and a shared pooler or a second database has to enter the design.

### Bound the line as well

A pool without a limit on waiting hides overload until memory runs out. Suppose a pool of 20 serves queries that hold for 5 ms, and 1,000 requests arrive per second. Then a missing index stretches the hold time to 500 ms. The pool can now serve 40 per second, and 960 more join the line each second. With a wait limit of 30 seconds, about 29,000 callers end up in line, each with its own memory and often its own thread. With a limit of 200 ms, about 190 do, and the rest receive an error that a client can act on.

A short wait limit turns the pool into a concurrency limiter for the database. That may be the most valuable thing it does. The database sees at most 20 queries at a time from this instance, whatever happens in front of it.

## Pools for HTTP

The same idea serves HTTP clients, and the protocol version changes its shape.

An HTTP/1.1 connection carries one exchange at a time, just like a database connection. A client that sends 1,000 requests per second to a service that answers in 60 ms needs 60 connections on average. The pool is kept per destination, because a connection to one host is useless for another. The current specification asks clients to be conservative and gives no fixed number. [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.4)

An HTTP/2 connection carries many exchanges as streams. The same 60 concurrent requests fit on one connection if the server allows the recommended minimum of 100 streams. The specification says that clients should not open more than one connection to a host and port under the same configuration. The pool now lends stream slots, and its size is a question about concurrent streams. HTTP/3 keeps this model and moves it to QUIC, where a lost packet delays only the streams whose data it carried. [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html#section-9.1)

<figure>
  <a href="/images/field-notes/connection-pools/protocols-en.svg" title="View full size"><img src="/images/field-notes/connection-pools/protocols-en.svg" width="640" height="985" loading="lazy" decoding="async" alt="Three panels. Database pool: four requests map to three connections, each leased to one request for a whole transaction, and the fourth request waits. HTTP/1.1 pool: each connection to one host carries one exchange at a time, and unread response bodies keep a connection occupied. HTTP/2: many requests share one connection as streams, up to a stream limit, and they all depend on one server and one socket. Below each panel is what runs out first and what breaks when a connection fails." /></a>
  <figcaption>Figure 3. The unit of lending changes from a session, to an exchange, to a stream. So does the amount of work lost with one socket.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Database, HTTP/1.1, and HTTP/2 pools compared" tabindex="0">

| Property | Database pool | HTTP/1.1 pool | HTTP/2 connection |
| --- | --- | --- | --- |
| What a borrower holds | A session, for a transaction or longer | A connection, for one exchange | One stream among many |
| State left behind | Transactions, settings, locks | An unread response body | None after the stream closes |
| What runs out first | `max_connections`, then cores | Sockets and local ports | Streams, then one server's capacity |
| Work lost when a socket breaks | One transaction | One exchange | Every open stream |
| Effect of adding servers | None until connections are replaced | Gradual, as connections turn over | None until the connection is replaced |

</div>

Two habits from HTTP pools deserve attention. The response body has to be read to the end and closed before an HTTP/1.1 connection can be reused. In Go, a caller that forgets to close the body keeps the connection out of the pool, and one that closes without reading may cause the connection to be thrown away. The second habit is a small idle limit. The Go HTTP client keeps two idle connections per host by default. After a burst of 60 parallel calls to one host it keeps two and closes 58, and the next burst pays for 58 handshakes. [Go HTTP transport](https://github.com/golang/go/blob/master/src/net/http/transport.go)

Both versions remember old addresses. According to the .NET documentation, `HttpClient` resolves DNS only when a connection is created and ignores the time to live that the DNS server gives. The documented remedy is `PooledConnectionLifetime`, a maximum age. [HttpClient guidelines](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/http/httpclient-guidelines) With HTTP/2 the effect is stronger, since one long connection can pin all of a client's traffic to one server. The [HTTP versions field note](/field-notes/http-versions-https-and-tls/) explains multiplexing and loss in detail.

## A pool outside the application

When the pools of many instances add up to more than the database can hold, the pool has to move to a place that all of them share. PgBouncer, Odyssey, ProxySQL, and managed services such as Amazon RDS Proxy all sit between the application and the database. They accept thousands of client connections and map them onto a small number of server connections.

The gain comes from how rarely a client connection works. Take 800 client connections that each run ten transactions per second, at 4 ms per transaction. By Little's law, 32 server connections are busy on average. The other 768 clients are thinking, and through a pooler they cost about as much as an open socket. PgBouncer documents 2 kB of memory per connection.

<figure>
  <a href="/images/field-notes/connection-pools/proxy-en.svg" title="View full size"><img src="/images/field-notes/connection-pools/proxy-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top: 40 instances with 20 connections each connect directly to a database limited to 500 connections. They ask for 800 and some are refused. Middle: the same 800 client connections reach two poolers, which hold 60 server connections in total. Bottom: a timeline of two clients. In session pooling, client A keeps server connection 1 from connect to disconnect, including its idle time. In transaction pooling, the same server connection serves A, then B, then A again. In statement pooling it changes hands after every statement." /></a>
  <figcaption>Figure 4. A pooler shares server connections among clients. The pooling mode decides how soon a connection may move to someone else.</figcaption>
</figure>

### Three moments to hand it back

A pooler has to decide when a client is finished with a server connection. PgBouncer gives three answers, and other products use the same terms.

<div class="table-scroll" role="region" aria-label="Session, transaction, and statement pooling compared" tabindex="0">

| Property | Session pooling | Transaction pooling | Statement pooling |
| --- | --- | --- | --- |
| Server connection is held | Until the client disconnects | Until the transaction ends | Until the statement ends |
| Sharing | None while clients stay connected | High when transactions are short | Highest |
| Transactions with several statements | Work | Work | Rejected |
| `SET` for the session | Works | Unsafe, except for settings the pooler tracks | Unsafe, except for settings the pooler tracks |
| `LISTEN` | Works | Does not work | Does not work |
| Session advisory locks | Work | Do not work. Use `pg_advisory_xact_lock` | Do not work |
| Temporary tables | Work | Only with `ON COMMIT DROP` | Do not survive the statement |
| Prepared statements in the protocol | Work | Work in PgBouncer when `max_prepared_statements` is above zero | Same as transaction pooling |
| SQL level `PREPARE` | Works | Does not work | Does not work |
| Suits | Clients that connect often and leave quickly, or need session features | Web services and functions with short transactions | Single statement reads in autocommit mode |

</div>

The [PgBouncer feature list](https://www.pgbouncer.org/features.html) is the source for most rows. The word *unsafe* describes a quiet failure. A `SET` in transaction mode succeeds. It changes the server connection that happened to be assigned, and then the client moves on to another connection without the setting while a stranger inherits it. Neon's documentation warns about this for `search_path`, where a query can read or write tables in the wrong schema. [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)

`NOTIFY` works in transaction mode while `LISTEN` does not, because sending is a single statement and receiving needs a session that stays. Services that listen should hold one direct connection for it. The same applies to schema migrations, which often take session locks, and to logical replication.

Managed proxies tend to choose safety over sharing. When RDS Proxy sees a change of session state that it cannot track, it *pins* the client to its current server connection until the client disconnects. Results stay correct, and the sharing disappears without an error. For PostgreSQL, the list of causes includes `SET`, temporary tables, `LISTEN`, declared cursors, and SQL level `PREPARE`. A reset query of `DISCARD ALL` from a pool in the application also causes pinning. Watch the metric <code>DatabaseConnections<wbr>CurrentlySessionPinned</code>. [Avoiding pinning](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy-pinning.html) ProxySQL follows a similar rule for MySQL and disables sharing for a connection after statements such as `GET_LOCK()` or `CREATE TEMPORARY TABLE`. [ProxySQL multiplexing](https://proxysql.com/documentation/multiplexing/)

### Prepared statements across a shared connection

A prepared statement is parsed once under a name and then run many times with different values. The name belongs to one server connection. In transaction pooling, the client prepares `s1` on one connection and tries to run it on another that has never heard of it. For years the advice was to switch prepared statements off.

PgBouncer 1.21.0, released in October 2023, solved this for statements prepared through the wire protocol, which is what most drivers do. It gives each distinct query text an internal name, remembers which client used which name, and prepares the statement on a server connection if it is missing there. The release notes report between 15 and 250 percent more throughput in synthetic benchmarks. Version 1.24.0, from January 2025, turned the feature on by default with room for 200 statements per server connection. The SQL commands `PREPARE` and `EXECUTE` still pass through untouched and still fail. Other poolers vary. Supabase's documentation says its shared pooler does not support prepared statements in transaction mode, so check the product and the version before relying on this. [PgBouncer 1.21.0 notes](https://www.pgbouncer.org/changelog.html) · [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

### What the extra hop costs

A pooler is another process that every query passes through. It adds a fraction of a millisecond within a zone, needs a second copy for availability, and is one more place to look during an incident. PgBouncer uses one core per process, so a busy installation runs several processes on the same port.

It can also hide a queue. Most applications keep their own small pool in front of the pooler, which avoids a handshake to the pooler for each request. When the pooler runs out of server connections, the application has already borrowed a client connection successfully. Its wait time looks perfect. The delay appears as a long hold time, exactly as if the query were slow. Measure both queues, and give the pooler a wait limit shorter than the application's query timeout. PgBouncer's default of 120 seconds is far longer than most.

## Failures that start in the pool

<figure>
  <a href="/images/field-notes/connection-pools/failures-en.svg" title="View full size"><img src="/images/field-notes/connection-pools/failures-en.svg" width="640" height="1005" loading="lazy" decoding="async" alt="Left panel: 1 percent of requests run a two second query. Twenty connections are occupied by those queries, fast requests wait behind them, clients time out and retry, and the retries lengthen the line. Right panel: ten threads each hold one of ten connections for an outer transaction and wait for a second connection for an inner one. No connection can come back, so nobody moves until a timeout. Below: the minimum pool size that avoids the deadlock is threads times connections per thread minus one, plus one, which is eleven here." /></a>
  <figcaption>Figure 5. On the left, a few slow queries take every slot and retries keep them full. On the right, each thread waits for a connection that only another waiting thread could return.</figcaption>
</figure>

### A connection that never comes back

A leak is a borrow without a return. An early `return` skips the close, an exception escapes, a result set is abandoned halfway, or a transaction is opened in one function and finished in another that never runs. Each leak removes one connection permanently. With a pool of 20 and one leak per 10,000 requests, a service at 100 requests per second runs dry in about 33 minutes. A restart cures it for another 33 minutes, which is how such bugs survive.

The symptom is distinctive: in use connections climb in steps and never fall, while the database shows sessions that are idle or idle inside a transaction. Prevention is structural. Borrow through a construct that returns the connection by itself, such as `try` with resources in Java, `with` in Python, a deferred close in Go, or a function like the one in the first example. HikariCP can log the stack trace of a borrower that exceeds `leakDetectionThreshold`. The setting is off by default. On the server, `idle_in_transaction_session_timeout` ends sessions that hold a transaction open while doing nothing.

### A slow query that takes every slot

A pool is shared by all the queries of a service, so its slowest users determine its capacity. Consider 1,000 requests per second on a pool of 20. Ninety nine percent hold a connection for 5 ms and need about 5 connections. The other 1 percent run a search that takes two seconds. By Little's law those 10 requests per second need 20 connections on their own. The total is 25, the pool has 20, and every request in the service begins to wait, including the ones that have nothing to do with search.

Then the callers respond. They time out and try again. If each makes up to three attempts, the offered load approaches three times the original, and the database continues to execute abandoned queries unless someone cancels them. The Amazon Builders' Library describes how retries at several layers multiply and how retry budgets contain them. [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)

Several measures work together. Give each query a time limit on the server with `statement_timeout`, so that abandoned work ends. Keep the wait for a connection short. Retry at one layer with a budget. Put slow and fast work into separate pools: a pool of 4 for searches and 16 for everything else means that a flood of searches slows only searches. This separation is called a bulkhead, after the walls that keep one flooded compartment from sinking a ship. Its price is that idle capacity in one pool cannot help the other.

### Waiting for yourself

A thread can need a second connection while it still holds the first. An outer transaction saves an order, and an inner function writes an audit record in a separate transaction so that the record survives a rollback. With a pool of 10 and 10 busy threads, all ten can take their first connection at the same moment. Each now waits for a second one. No connection will come back, because every holder is waiting. The CPU is idle, the database is idle, and the service does nothing until the wait limit expires.

HikariCP's sizing guide gives the minimum pool that makes this impossible, where `T` is the number of threads and `C` is the number of connections that one thread holds at once:

```math
\text{pool size} \geq T \times (C - 1) + 1
```

Ten threads with two connections each need at least 11. The Spring documentation gives the same rule for its `REQUIRES_NEW` propagation setting and says to avoid that setting unless the pool exceeds the number of concurrent threads by at least one. [Spring transaction propagation](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/tx-propagation.html)

The formula is a safety floor. A server with 200 request threads would need 201 connections, which conflicts with everything in the sizing section. A better repair is to need only one connection at a time: pass the existing connection to the inner function, use a savepoint, write the audit record after the outer transaction ends, or give audit writes their own small pool. The deadlock is easy to miss in testing because it needs as many simultaneous borrowers as there are connections. A test with a pool size of one finds it at once.

### After a failover

A primary database fails and a replica takes over. The DNS name now points to the new primary, and the pool does not look up names for connections it already has. Three kinds of old connection remain.

- Some receive a reset. They fail quickly and are replaced.
- Some lead to a machine that is gone. They hang until a timeout, as described earlier.
- Some lead to the old primary, which has returned as a read only replica. They answer health checks perfectly and fail every write with error `25006`, read only transaction.

The third kind defeats `SELECT 1`. A pool can treat that error as a reason to discard the connection, and drivers can ask for a writable server when they connect, for example with `target_session_attrs=read-write` in `libpq`. A maximum lifetime sets an upper bound on how long any stale connection survives, though half an hour is a long bound during an outage. Many pools have a call that marks every connection for replacement, and a runbook should say how to trigger it.

A proxy can absorb part of this. Amazon says RDS Proxy bypasses DNS caches and reduces failover time by up to 66 percent for RDS databases with a standby in a second zone, which is a vendor figure. [Planning for RDS Proxy](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy-planning.html) Cloudflare's Hyperdrive, which is also a managed pooler, documents a manual restart for rare cases in which its pool has not yet moved to the new primary. [Hyperdrive connection pooling](https://developers.cloudflare.com/hyperdrive/concepts/connection-pooling/) Rehearse the failover either way.

### Everyone reconnects at once

After the failover, every pool in the fleet is empty at the same moment. Forty instances with 20 connections each send 800 handshakes to a server that has just started and has a cold cache. Each handshake costs CPU, slow handshakes time out, and the clients try again. The database can spend its recovery on password checks.

The same surge follows a deploy, an expiry wave without variation, or the first request after an idle night. The defenses are to limit how many connections each pool opens at once, to wait a random and growing time between failed attempts, and to let the server refuse early. PgBouncer waits before it repeats a failed login, and new clients receive an error during that time instead of joining the attempt. A pooler also protects the database by its position: clients reconnect to the pooler, and the pooler opens its few dozen server connections.

### Instances that multiply without asking

Serverless platforms take the multiplication problem to its limit. A classic function environment handles one request at a time, so a pool inside it can never have more than one user. A burst of 1,000 concurrent requests creates 1,000 environments and 1,000 database connections. If a request takes 200 ms and uses the database for 10 ms of that, only 50 of those connections are doing anything. When the burst ends, the platform may freeze the environments without closing their sockets, and the connections stay open on the server.

Containers with an autoscaler behave the same way more slowly. The usual remedy is a pooler in transaction mode outside the functions, with a pool of one or two inside each. AWS recommends a proxy for production functions that use its relational databases. [Lambda with Amazon RDS](https://docs.aws.amazon.com/lambda/latest/dg/services-rds.html)

### A lending rule that broke a network

An account from Facebook shows how far a pool's policy can reach. Cache servers kept pools of database connections and lent the most recently used one first. The network between the clusters used several physical links, and each connection was tied to one link by a hash. When one link became congested, queries on it finished last, so its connections were returned last and ended up on top of the stack. The next queries preferred them. Traffic gathered on the congested link and kept it congested, long after the event that started it. The failure caused several outages and resisted explanation for more than two years. The repair was one line that changed the order in which the pool lent its connections. [Metastable Failures in Distributed Systems](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf)

The paper's general point is that the trigger and the loop that sustains a failure are different things, and the loop is the part to remove. Pools take part in several such loops, because they turn delay in one place into pressure in another.

## From one process to a global fleet

A single service with one database needs a pool in the process and few decisions: a size from Little's law with some room, a short wait limit, a lifetime with variation, and a query timeout. Most systems never need more, and adding a proxy at this stage brings an extra system to operate and no benefit.

With dozens of instances, the total begins to matter more than any single pool. Someone has to own a budget for the database's connections, divide it among services, and revisit it when an autoscaler limit changes. Read replicas bring separate pools for reads and writes, with a policy for each.

With hundreds of instances or many services on one database, direct connections stop adding up. A pooler in transaction mode enters, first as a single pair. Later it is divided by workload, so that a flood of background jobs cannot take the connections of the public API. Per user and per database limits at the pooler become the place where fairness is enforced.

With sharded databases, connections multiply along a second axis. Each pooler needs connections to each shard, and adding shards increases the total even when traffic is constant. The pooler layer has to be sharded as well.

Across regions, the round trip becomes the main cost. A handshake that takes 6 round trips takes 420 ms over a 70 ms path. Place the pool near the database, so that only one round trip per query crosses the distance, or move the code that makes several queries next to the database and send one request to it. A pool in every region that writes to one primary also needs a share of the budget, including the regions that are idle now and take over later.

## Running it

<div class="table-scroll" role="region" aria-label="Signals to monitor for connection pools" tabindex="0">

| Signal | What it reveals | OpenTelemetry name |
| --- | --- | --- |
| Connections in use and idle, against the maximum | How close the pool is to full | `db.client.connection.count`, `db.client.connection.limit` |
| Callers waiting | A line that exists now | `db.client.connection.pending_requests` |
| Wait time at p95 and p99 | What the line costs requests | `db.client.connection.wait_time` |
| Hold time at p50 and p99 | Slow queries, work done while holding, a hidden queue in a proxy | `db.client.connection.use_time` |
| Wait timeouts | Requests that failed because of the pool | `db.client.connection.timeouts` |
| Creation rate and creation time | Churn, handshake trouble | `db.client.connection.create_time` |
| Closures by reason | Lifetime, idle limit, failed check, leak | Pool specific |
| Server connections against `max_connections` | The budget of the whole fleet | From the server |
| Active sessions, and sessions idle in a transaction | Real concurrency, and forgotten transactions | `pg_stat_activity` |
| Clients waiting at the pooler | The second queue | `SHOW POOLS` in PgBouncer |

</div>

The metric names come from the OpenTelemetry conventions, which still marked the pool metrics as in development in December 2026, so libraries may differ. [OpenTelemetry database metrics](https://opentelemetry.io/docs/specs/semconv/db/database-metrics/)

A pool gauge sampled every 15 seconds misses a queue that lasts for one. Record waits as a histogram and count timeouts, because both keep the evidence of short events.

Alert on what callers feel. A reasonable set to begin with is any sustained rate of wait timeouts, a p99 wait above a tenth of the request deadline, and server connections above 80 percent of `max_connections`. A pool that is full with nobody waiting is well sized and does not need a page.

### Reading the signals together

<div class="table-scroll" role="region" aria-label="Diagnosing a full pool from combined signals" tabindex="0">

| Wait time | Hold time | Active sessions on the server | Likely cause |
| --- | --- | --- | --- |
| High | Normal | Few | The pool is too small for the traffic, or traffic grew |
| High | High | Many, busy | Slow queries or a saturated database. A larger pool will make it worse |
| High | High | Many, waiting for locks | A blocking transaction. Find the holder |
| High | High | Few, idle in transaction | The application holds connections while doing something else |
| High | Climbs in steps | Few, idle | A leak |
| Low | High | Few | A queue in a proxy or in the network |

</div>

The second and fourth rows account for much of the wasted effort in pool incidents. In both, the visible symptom is a full pool, and the tempting response is to enlarge it. In the second row that adds load to a saturated server. In the fourth it buys a little time and leaves the cause in place.

### Order the time limits

Time limits should shrink from the outside to the inside. If a request has one second, a consistent set is a 200 ms wait for a connection, a 500 ms statement timeout on the server, and a client query timeout slightly above it. The server then stops the work before the client gives up, and the client gives up before its own caller does. A client that stops waiting without cancelling leaves the query running and the connection unusable until it ends.

### Change and shutdown

Pool settings deserve the same care as code. Change one service at a time, watch wait time and server activity together, and calculate the total for the largest number of instances, including the extra ones during a deploy. An increase of 5 on 100 instances is 500 connections.

On shutdown, stop accepting requests, let the current ones finish, and then close the pool. Closing the pool first turns requests in progress into errors. A pooler needs more patience, since its clients keep their connections for hours. Remove it from the balancer, wait for clients to reach their maximum lifetime and reconnect elsewhere, and only then stop it. A client pool without a maximum lifetime can keep an old pooler alive for as long as it likes.

Four drills find most problems before users do: restart the database under load, block traffic to it without a reset, run one query that sleeps for a minute in every slot, and scale the service to its configured maximum. For each one, write down how long recovery took and which limit ended the trouble.

## How organizations combine these ideas

Cloudflare rewrote its proxy to origin servers partly because of pools. NGINX gave each worker process its own connection pool, so adding workers divided the connections into smaller groups and reduced the chance of reuse. Pingora, described in September 2022, uses threads that share one pool. Across all customers it opened a third as many new connections per second, and for one large customer the share of requests on reused connections rose from 87.1 to 99.92 percent. The lesson concerns the scope of a pool. The same number of connections is worth more when more borrowers can reach them, and sharing costs coordination between threads. [How we built Pingora](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/)

Notion met multiplication along the shard axis. An account from July 2023 describes its move from 32 database shards to 96. About 100 PgBouncer instances could each open 6 connections to each shard, or 600 per shard. During the migration, three new shards would live on each old database, and the same settings would have opened 18 connections per pooler to each one. Fewer connections per shard caused queries to back up in tests. The team split the poolers into four groups, each responsible for 24 databases, before moving the data. Its account also shows a second use of a pooler: traffic was paused there while each database switched over. The lesson is to calculate the connection total for the middle of a migration, when both layouts exist. [Notion on resharding](https://www.notion.com/blog/the-great-re-shard)

Cloudflare's database team wrote in August 2022 about many internal tenants on shared PostgreSQL clusters. It found static limits per tenant hard to choose and easy to defeat, because a tenant with few connections can still run expensive queries. The team added the ability to lower a tenant's pool size while the system runs, and it described an adaptive limit modeled on TCP Vegas, which grows a tenant's share while transaction times stay steady and shrinks it when they rise. The article presents the adaptive part as an approach and gives no production results. The idea is that a pool size can be a control signal. [Performance isolation among database tenants](https://blog.cloudflare.com/performance-isolation-in-a-multi-tenant-database-environment/)

These are accounts by the companies themselves, and their gains came from particular starting points. They support a pattern and do not predict your numbers.

## Recent developments

Pooling itself is old. PgBouncer's first release dates from March 2007. The changes of the last five years are mostly about removing its restrictions and moving it to new places.

<div class="table-scroll" role="region" aria-label="Recent developments in connection pooling and their maturity" tabindex="0">

| Development | When | Maturity | What it changes |
| --- | --- | --- | --- |
| Faster snapshots with many sessions | PostgreSQL 14, 2021 | Established | Idle connections cost far less CPU |
| Direct TLS negotiation | PostgreSQL 17, 2024 | Available, needs support on both sides | One round trip fewer per new connection |
| Prepared statements in transaction pooling | PgBouncer 1.21, October 2023, on by default since January 2025 | Established | Removes the most common obstacle to transaction mode |
| Pooling as a managed, shared service | RDS Proxy, Supavisor from August 2023, Hyperdrive | Established as a service, products differ | The pool is outside your servers and has its own limits |
| Many threads at low cost | Java 21, September 2023 | Established | The pool becomes the only limit on concurrency |
| Several requests per function instance | Vercel in February 2025, AWS Lambda Managed Instances in November 2025 | Emerging | A pool inside a function is useful again |
| Tracking of more session settings | PgBouncer 1.26, September 2026 | New | `search_path` stops leaking, with PostgreSQL 18 or later |
| Multithreaded and sharding poolers | PgDog, SPQR, and Multigres, measured in 2025 and 2026 | Emerging | More throughput per process, more features in the hop |

</div>

### Idle connections became cheaper

Before PostgreSQL 14, every query had to look at every open connection to decide which changes it was allowed to see. Idle connections therefore slowed active ones. In Freund's benchmark, 48 active clients ran 1.04 million transactions per second alone and 0.37 million when 10,000 idle connections were present. After the change, the second figure was 1.12 million. Advice from before 2021 that a few hundred idle connections ruin a server should be read with this in mind.

The improvement leaves the other costs alone. Memory, process creation, and contention among active queries are as they were, and an idle connection can become active at any moment. The pool is still what keeps active work near the knee.

### The thread limit disappeared

For decades Java servers ran a fixed number of request threads, often 200, and that number quietly protected the database. Virtual threads, final in Java 21, are cheap enough to create one per task. The design document tells developers to stop using thread pools to limit access to a scarce resource and to use a semaphore. [JEP 444](https://openjdk.org/jeps/444) A connection pool is such a semaphore. After the switch, 10,000 requests may stand in front of 20 connections, so the wait limit and the hold time matter more than before. Code that keeps a connection for the length of a request will be the first to suffer.

Rails moved in the same direction from a different starting point. Its record library used to lease a connection to a thread for the rest of the request. Version 7.2, released in 2024, added a `with_connection` method that leases one for a block, and an option that warns about the old style. The pull request gives the reason: applications with many more threads or fibers than connections. [Rails 7.2 Active Record changes](https://github.com/rails/rails/blob/7-2-stable/activerecord/CHANGELOG.md)

### Functions learned to share

The rule that a pool inside a function is useless was true while each environment served one request. Two platforms have changed that. Vercel introduced a model in February 2025 in which one instance handles several requests, and its documentation now advises creating the pool outside the handler and closing idle connections before the instance is suspended. AWS announced Lambda Managed Instances on November 30, 2025, where one environment can process several invocations at once. The standard Lambda type still handles one at a time. The arithmetic of instances multiplied by pool size returns with these models, and so does the need for a budget. [Vercel database pool guidance](https://vercel.com/docs/functions/functions-api-reference/vercel-functions-package) · [Lambda Managed Instances](https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances.html)

### Poolers compete again

PgBouncer runs on one core per process. Newer projects use several. In a benchmark published in February 2026 by the consultancy Postgres.ai, with everything on one machine and read only queries, PgBouncer had the lowest overhead at 4 clients and stayed near 36,000 transactions per second as clients increased. PgDog and SPQR reached about 77,000 and 80,000 at 64 clients. The test ran a single PgBouncer process, and a real installation can run several. All of these figures are far above what most services send to one database. [Pooler latency benchmark](https://gitlab.com/postgres-ai/postgresql-consulting/tests-and-benchmarks/-/work_items/72)

Supabase reported in August 2023 that a cluster of its Supavisor pooler held one million client connections with a pool of 400 to the database, at 20,000 queries per second. The database was the limit. The result describes how many quiet clients a pooler can carry, and each of those clients ran one query every 50 seconds. [Supavisor at one million connections](https://supabase.com/blog/supavisor-1-million)

There is a standing disagreement about where pooling belongs. The PostgreSQL wiki records a deliberate decision to leave it out of the server, on the grounds that no single design fits all needs and that a separate machine is often better. Critics answer that every serious deployment then has to add a second system. PostgreSQL 19, released in November 2026, still ships without a pooler. I found no published plan with a date for changing that.

On the HTTP side, HTTP/2 and HTTP/3 have reduced many pools to one connection per destination. For HTTP/3 between servers the evidence is thinner. Envoy supports it for upstream connections and still describes the fallback path for networks that block UDP as alpha. [Envoy connection pooling](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/connection_pooling)

None of these changes the central arithmetic. Work in progress still equals arrival rate multiplied by time, and the database still has a fixed number of cores.

## Choosing where the pool lives

<div class="table-scroll" role="region" aria-label="Where to place a connection pool and what each placement trades" tabindex="0">

| Placement | How it behaves | What it costs | Fits when |
| --- | --- | --- | --- |
| No pool | A handshake for each use | Setup time and server CPU | Rare jobs and tools |
| Inside the process | Borrowing takes microseconds and session features work | Total grows with instances, and unused connections cannot be shared | One or a few services with a known maximum size |
| Beside the process, as a sidecar | Shared by the processes of one host | Total still grows with hosts | Runtimes with many worker processes per host |
| A shared pooler, transaction mode | Total is set in one place, whatever the number of clients | A hop, session restrictions, a system to run | Many instances, functions, or services on one database |
| A managed proxy | As above, operated by a provider | Price, pinning rules, fewer settings | Teams that prefer to buy the operation |
| A service in front of the database | Clients call an API and never see a connection | An API to design and own | Many teams need the same data |
| A queue in front of the work | Load is flattened and few connections suffice | The answer arrives later | Work that nobody waits for |

</div>

The last two rows change the problem. If a hundred services share one database and each needs its own budget, pooling treats a symptom of shared ownership. An API with one owner and one pool may be the better boundary. If a nightly import opens 200 connections in order to finish sooner, a queue with 10 workers may finish at the same time, since the database was already at its knee.

A pool in the application and a shared pooler often appear together. The inner pool saves the handshake to the pooler, and the pooler protects the database. Keep the inner pool small, and remember that the outer one decides what the session can do.

## Tradeoffs

Reuse trades isolation for speed. A shared connection carries state from one borrower to the next, and every gain from reuse has to be paid for with a reset, a rule about session features, or a risk that you accept.

A small pool trades waiting for efficiency. Callers sometimes stand in line, and the database works near its best rate. A large pool removes the visible line and moves it into the database, where it is more expensive and harder to see. A small pool is preferable when the database is shared or close to its limit. A larger one is simpler when a service holds connections across slow network calls that it cannot avoid and the server has room.

A fixed size trades idle resources for predictability. A pool that shrinks returns those resources and pays for new connections at the moment of a rush.

Checking before use trades a round trip for fewer surprises. It is cheap next to a 50 ms report and expensive next to a 1 ms lookup.

A shared pooler trades session features and one more dependency for a stable total. It is worth that when the number of clients is large or unpredictable. For six instances and one database, the pool in the process does the job.

Separate pools trade utilization for containment. Each division leaves some capacity unused and keeps one kind of trouble away from the rest.

## Common misconceptions

"A bigger pool is faster." It is faster while the pool is the bottleneck. After the database is saturated, more connections raise latency and add little or no throughput.

"The pool is full, so it needs to grow." A full pool usually reports that something is being held for too long. Look at hold time first.

"Average query time is 5 ms, so a connection is held for 5 ms." The hold includes network time, other statements in the transaction, and any code that runs before the return.

"`SELECT 1` proves the database is healthy." It proves that this connection could answer a moment ago. It says nothing about writes, locks, or the next microsecond.

"PgBouncer makes PostgreSQL handle more queries." It lets more clients share the same capacity. Throughput rises when connection overhead was the limit, and stays the same when queries were.

"Closing a pooled connection closes it." In most libraries `close()` returns it to the pool, with whatever state it has. The server session goes on.

"HTTP/2 needs no pool." One connection still has a stream limit, a lifetime, and a server at the other end. The client library is pooling, with a size close to one.

"Each service has a small pool, so the database is safe." The database sees the sum of all pools, at the largest scale, in the middle of a deploy.

## Design heuristics

Calculate the connections in use from arrival rate and hold time, add room for variation, and test around that point. Skip the exercise only when the service is so small that the default is obviously enough.

Keep the hold short. Fetch from other services before borrowing, and do slow computation after returning. The exception is work that has to be inside the transaction to be correct.

Make the wait limit shorter than the request deadline, and let the failure be visible.

Budget connections for the largest number of instances that can exist, including a deploy and a failover. Write the sum down where the person changing the autoscaler will see it.

Borrow one connection per task. If a task needs two, give the second its own pool.

Add random variation to every lifetime and every reconnect delay.

Use settings that are local to a transaction wherever a setting affects correctness, even without a pooler. It costs one keyword and keeps the option of transaction pooling open.

Add a shared pooler when the budget no longer adds up. Before that point, it is one more thing that can fail.

## How senior and staff engineers think about it

An engineer new to the subject asks what number to put in the configuration. With experience, the question becomes what the number is protecting.

They look for the actual bottleneck. A full pool is where the pressure shows, and the cause may be a query plan, a lock, a slow provider called inside a transaction, or a server that is out of cores. They ask for hold time before they discuss size.

They ask where the state lives. If a session carries tenant identity, locks, or temporary data, the connection has become part of the correctness of the system. They try to move that state into the transaction, which gives the platform freedom to share.

They ask what the scaling unit is. When instances own connections, adding an instance adds load to the database whether or not there is more work. When a pooler owns them, instances and database can scale separately.

They ask about the blast radius. One pool shared by all endpoints lets a search page stop checkout. One pooler shared by all services lets a batch job stop everything. Each division has a cost, and they decide which failures are worth containing.

They ask what happens in the middle of a change. Deploys, migrations, failovers, and shard splits are the times when two sets of connections exist, and limits calculated for steady days are exceeded then.

They ask who owns the budget. `max_connections` is shared by teams that may never talk to each other. Without an owner, each team's setting is reasonable and the sum is not.

They also ask whether the pooler is justified. Transaction pooling asks every team that uses the database to give up session features and to know that they have done so. If a cache, a shorter transaction, or a smaller number of worker processes keeps the total within bounds, the simpler system may be the better choice for several years.

## A mental model

Think of a library reading room with twenty desks. Building a desk is slow, so desks are kept. A reader borrows one, uses it, and leaves. How many desks are occupied depends on how often readers arrive and how long they stay. More desks do not help when all readers need the same librarian. A reader who leaves papers behind confuses the next one, and a reader who falls asleep takes a desk from everyone. When the room is full, a short line with an honest sign is kinder than a long one without.

Four questions cover most designs. How long does each borrower hold a connection? How many borrowers can exist at once, across the whole fleet? What does a borrower leave behind? What does a caller experience when none are free?

## What to take away

A connection is expensive to create and holds state on both sides, which makes it worth keeping and risky to share. The number in use follows from arrival rate and hold time, so shortening the hold does more than enlarging the pool. The useful maximum is set by the database's cores and storage, belongs to the whole fleet, and is usually smaller than intuition suggests. A pool also decides who waits and for how long, and a short limit there keeps one slow query from becoming everyone's outage. Moving the pool into a proxy breaks the link between the number of clients and the number of server connections, in exchange for session features. The failures to rehearse are the ones in which connections are held, stale, or created all at once.

## Further Reading

- [About Pool Sizing](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing) from the HikariCP project makes the case for small pools and derives the minimum size that avoids a nested borrow deadlock.
- [Number of Database Connections](https://wiki.postgresql.org/wiki/Number_Of_Database_Connections) on the PostgreSQL wiki explains the knee, gives the original formula with its caveats, and records why the server has no built in pooler.
- [Analyzing the Limits of Connection Scalability in Postgres](https://techcommunity.microsoft.com/blog/adforpostgresql/analyzing-the-limits-of-connection-scalability-in-postgres/1757266) by Andres Freund separates memory, context switches, and snapshots by measurement.
- [PgBouncer features](https://www.pgbouncer.org/features.html) has the table of PostgreSQL features that each pooling mode breaks, which is worth printing before a migration.
- [Go `database/sql` source](https://github.com/golang/go/blob/master/src/database/sql/sql.go) is a complete production pool in one readable file, with waiters, lifetimes, and retries.
- [HikariCP `ConcurrentBag`](https://github.com/brettwooldridge/HikariCP/blob/dev/src/main/java/com/zaxxer/hikari/util/ConcurrentBag.java) shows how a pool avoids lock contention with a few hundred lines of code.
- [SQLAlchemy connection pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html) describes reset on return, stale connections, and lending order, with an example for each setting.
- [Metastable Failures in Distributed Systems](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf), 2021, explains failures that outlive their trigger, including the one caused by a pool's lending order.
- [Avoiding pinning an RDS Proxy](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy-pinning.html) lists the statements that silently end connection sharing in a managed proxy.
- [How we built Pingora](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/) shows what changes when an HTTP pool is shared by all threads instead of divided among processes.
- [The Great Re-shard](https://www.notion.com/blog/the-great-re-shard) works through connection arithmetic during a live migration.
- [RFC 9113, connection management](https://www.rfc-editor.org/rfc/rfc9113.html#section-9.1) states when an HTTP/2 client should open another connection and when it may reuse one.
