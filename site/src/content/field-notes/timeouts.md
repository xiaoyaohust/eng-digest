---
title: "Timeouts in Production"
description: "Follow one silent dependency until it takes down a healthy service, then work through the timers in the path, what they stop and what they leave running, how a deadline travels between services, and how to choose limits that survive a bad day."
date: 2026-12-27T15:30:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, timeouts, deadlines, reliability, retries, grpc, postgresql]
featured: true
draft: false
socialImage:
  src: "/social/timeouts.png"
  alt: "A checkout request passing to an order service and then a database, with less time remaining at each step"
  width: 1200
  height: 630
---

A checkout service handles 500 requests per second with 200 worker threads. A typical request takes 40 ms, so about 20 threads are busy. One request in ten asks a tax service for a rate. One afternoon a firewall change begins to drop packets to the tax service without sending any error back. The threads that call it wait, 50 more of them every second, and in less than four seconds all 200 are waiting. The other 90 percent of requests never needed the tax service, and they fail too. CPU usage is near zero and no process has crashed. A timeout is the rule that says how long a caller will wait before it stops and does something else. The rule is one line of configuration in most libraries, and it raises harder questions about what was stopped, what is still running, and whether the work happened. This article starts from that silent dependency and builds up to the limits, signals, and habits that production systems use.

## Silence carries no information

A function call inside one process either returns, throws, or takes the whole process down with it. A call across a network has another possibility: nothing comes back. The caller cannot tell which of several histories produced the silence.

The request may have been lost before it arrived. The server may have crashed while working on it. The server may be healthy and slow. The work may be complete and the reply lost. Every one of these looks the same from outside, and more waiting does not separate them, because a reply that has not arrived yet and a reply that will never arrive are identical until one of them shows up.

This limit is older than microservices. In 1985 Fischer, Lynch, and Paterson studied a model with no assumptions about processing speed or message delay and no synchronized clocks. They observed that in such a system it is impossible for one process to tell whether another has died or is running very slowly, and they proved that no protocol in that model can guarantee agreement if even one process may fail. [The 1985 paper](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf) Their model excludes algorithms based on timeouts by definition. Real systems leave the model by assuming that messages usually arrive within some bound. A timeout is that assumption written down as a number.

It follows that a timeout is a guess. When it fires, it reports that the caller's patience ended. It has discovered nothing about the server. Most mistakes with timeouts come from treating the guess as a fact.

### What the waiting costs

Little's law says that the average number of items in a system equals the arrival rate multiplied by the time each one stays. For calls that hang until a limit ends them:

```math
\text{stuck calls} = \text{call rate} \times \text{time limit}
```

The tax service receives 50 calls per second. With a limit of 30 seconds, 1,500 calls are stuck at once, and the service has 200 threads. With a limit of 1 second, 50 are stuck, the 18 or so threads that serve other requests keep going, and the outage stays inside the feature that depends on tax. With no limit, the number grows until something runs out.

What runs out depends on the design. A thread per request exhausts threads. An asynchronous server has no thread to lose, so it keeps accepting requests and exhausts connections, file descriptors, or memory, and it takes longer to notice. A pool of database connections empties if the handler holds one while it waits. The [connection pools field note](/field-notes/connection-pools/) follows that case. All of these are the same event: a resource is held for the length of the wait, and the wait has no end.

Arrival rate is set by your users and capacity by your budget. The time limit is the one factor in the product that you choose.

## The simplest choices and where they stop working

### Leave the default

The first version of most programs sets no timeout, often because the author did not know that the default was to wait.

<div class="table-scroll" role="region" aria-label="Default time limits in common software" tabindex="0">

| Software | Limit | Default |
| --- | --- | --- |
| Go `http.DefaultClient` | Whole request | None. Its transport allows 30 seconds to dial and 10 seconds for TLS |
| Go `http.Server` | Reading a request, writing a response | None |
| Python `requests` | Connect and read | None |
| gRPC | Deadline of a call | None |
| Node.js HTTP server | Receiving a whole request | 300 seconds since version 18, none before |
| nginx as a proxy | Gap between two reads from the upstream | 60 seconds |
| Envoy | Complete response on a route | 15 seconds, which Istio turns off |
| PostgreSQL | Statement, lock wait, idle transaction | None for all three |
| MariaDB InnoDB | Wait for a row lock | 50 seconds |
| glibc DNS resolver | One query to one server | 5 seconds, 2 attempts |

</div>

These values come from the documentation as of December 2026. [Go `net/http`](https://pkg.go.dev/net/http) · [Python requests](https://requests.readthedocs.io/en/latest/user/advanced/#timeouts) · [gRPC deadlines](https://grpc.io/docs/guides/deadlines/) · [Node.js HTTP](https://nodejs.org/docs/latest-v22.x/api/http.html) · [nginx proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) · [Envoy timeouts](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) · [Istio traffic management](https://istio.io/latest/docs/concepts/traffic-management/) · [PostgreSQL client settings](https://www.postgresql.org/docs/current/runtime-config-client.html) · [MariaDB InnoDB variables](https://mariadb.com/kb/en/innodb-system-variables/) · [`resolv.conf`](https://man7.org/linux/man-pages/man5/resolv.conf.5.html)

Library authors have a reason for this. They cannot know whether your call is a cache lookup or an overnight export, and a wrong default would break somebody. An infinite default moves the decision to you and does so in silence. It works for a script with a person watching, since the person is the timeout. It works in a small service for as long as the dependency fails loudly, with a refused connection or a reset. The first silent failure ends that period.

### One number for everything

After the first outage, a team often sets one global limit, perhaps five seconds, in a shared client. This is a large improvement, because every wait now ends. Its weaknesses appear gradually as the system grows.

The first problem is variety. The same number covers a lookup that normally takes 2 ms and a report that takes 8 seconds. The report always fails. The lookup may hang for 2,500 times its normal duration before anyone gives up.

The second is nesting. Service A calls B, and B calls C, all with five seconds. B spends some time on its own work before calling C, so A always gives up before B does. B then finishes a request that nobody is waiting for, and so does C. The next sections call this an inverted timeout.

The third is shape. A limit on the complete response suits a small JSON document. Apply it to a file download or a token stream and it cuts healthy transfers in the middle. Envoy's own documentation lists this first among common problems: streaming responses are cut off after 15 seconds, because the route timeout covers the whole response.

The fourth is hidden work. The Amazon Builders' Library describes a client with a limit near 20 ms that ran well except right after deployments. The timer included opening a new encrypted connection, which took longer than 20 ms, and only new processes had to open one. [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) The number was right for the request and wrong for the first request.

Each problem asks for more structure: separate limits for separate phases, and one total that covers all of them.

## Four words worth separating

A *timeout* is a duration. It starts when some event happens and ends a wait. "Wait at most 300 ms for response headers" is a timeout.

A *deadline* is a point in time. "This request is worthless after 12:00:01.000" is a deadline. A deadline can be turned into a timeout at any moment by subtracting the current time. The difference matters when work has several steps. Three sequential steps with a 300 ms timeout each may take 900 ms. Three steps that share one deadline cannot exceed it together.

A *budget* is the time that remains before the deadline. It shrinks as work proceeds, and it can be divided among steps or handed to another service.

*Cancellation* is the signal that asks running work to stop. A timeout ends the caller's wait. Whether the work ends depends on whether somebody delivers a cancellation and whether the worker listens. The two are often confused, because many libraries offer them through one function.

Elapsed time should come from a monotonic clock, which only moves forward. A wall clock can jump when the machine synchronizes with a time server. A deadline computed from wall time may then expire early or live too long. Go attaches a monotonic reading to the values returned by `time.Now`, and Linux measures the timeout of `epoll_wait` against `CLOCK_MONOTONIC`. In languages with two clocks, choosing the right one is up to you.

## Every phase has its own timer

A single HTTP request passes through phases that fail for different reasons, and each can stall by itself.

<figure>
  <a href="/images/field-notes/timeouts/budget-en.svg" title="View full size"><img src="/images/field-notes/timeouts/budget-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top: a one second deadline spans the whole request. Under it, separate limits cover the pool wait at 100 milliseconds, DNS at 150, TCP connect at 250, TLS at 250, and response headers at 600. Together they allow 1,350 milliseconds, more than the deadline. Middle: inside the 600 milliseconds for headers, the server nests its handler at 550, a database statement at 400, and a lock wait at 100. Bottom: a response body with a limit on each gap of 200 milliseconds can continue indefinitely until the overall deadline ends it." /></a>
  <figcaption>Figure 1. Limits on phases find a stall quickly. Only the outer deadline bounds the total.</figcaption>
</figure>

### Name lookup

The resolver sends a small packet, usually over UDP, and waits. If nothing returns within five seconds, glibc tries the next server, and it goes through the list twice by default. One dead name server can therefore add five seconds to a request that later succeeds. Many HTTP client settings labeled "connect timeout" do not include the lookup, and AWS warns about implementations whose timeout skips DNS or TLS. The [DNS field note](/field-notes/dns-resolution-caching-and-failure/) covers resolution itself. For this article one habit is enough: find out whether your client's timer has started when the lookup begins.

### Opening the connection

A TCP connection starts with a SYN packet. If no answer arrives, the kernel sends it again. [RFC 6298](https://www.rfc-editor.org/rfc/rfc6298.html) sets the first retransmission timeout at 1 second when no round trip has been measured yet, and doubles it after each attempt. Linux 6.5, released in August 2023, began to space the first few retries evenly.

<div class="table-scroll" role="region" aria-label="When Linux sends a SYN again with default settings" tabindex="0">

| Kernel | SYN sent again at, in seconds | `connect()` fails after |
| --- | --- | --- |
| Before 6.5 | 1, 3, 7, 15, 31, 63 | 127 seconds |
| 6.5 and later | 1, 2, 3, 4, 5, 7, 11, 19, 35, 67 | 131 seconds |

</div>

The second row follows from `tcp_syn_retries = 6` and `tcp_syn_linear_timeouts = 4` in the [kernel documentation](https://docs.kernel.org/networking/ip-sysctl.html). An application that relies on the kernel waits more than two minutes to learn that a host is unreachable.

Inside a data center a round trip takes about a millisecond, so a handshake that has not finished after 100 ms has almost certainly lost a packet. The kernel will not try again until a full second has passed. This leaves two sensible choices for a connect timeout. One is well under a second, with a new attempt by the application, preferably to another address. The other is a little over a second, so that the kernel's first retry has a chance to work. A limit of exactly one second gives up at the moment the retry leaves. The Python requests documentation still recommends a value slightly above a multiple of 3, which matches the 3 second initial timeout that RFC 6298 replaced in 2011.

A connect timeout per address also multiplies. If a name resolves to an IPv6 and an IPv4 address and both are unreachable, a client that tries them in turn waits twice as long as configured. The TLS handshake that follows has its own round trips and its own way to stall, for example when a small packet passes and a full sized certificate packet does not. Envoy includes it in the connect timeout, and Go times it separately.

### After the connection is open

A successful write tells the application very little. `write()` returns when the kernel has copied the bytes into a send buffer. The manual for [`send`](https://man7.org/linux/man-pages/man2/send.2.html) says that no indication of failure to deliver is implicit in the call. In a small test on a laptop I opened a connection to a process that never reads. A complete `POST` request was accepted in about 10 microseconds, and the kernel took more than 800,000 bytes before a send blocked. The peer application had not read any of it.

If the network path goes dark after that, the kernel retransmits and doubles its wait up to two minutes at a time. With the default `tcp_retries2 = 15` it gives up after at least 924.6 seconds, more than 15 minutes. During that time a thread blocked in `read()` sees nothing at all. The socket option `TCP_USER_TIMEOUT` shortens this. It limits how long sent data may stay unacknowledged before the kernel closes the connection. It covers the transport only. If the remote kernel acknowledges data for a process that is deadlocked, the option never fires.

Quiet connections with nothing in flight are a separate subject. The [keep alive field note](/field-notes/keep-alive-reuse-probes-and-timeouts/) covers idle timers and probes, and this article leaves them there.

### Waiting for the response

Once a request is sent, a client can measure three different things, and libraries use overlapping names for them.

A response header timeout measures from the end of the request to the first bytes of the answer. It covers queueing and processing on the server, and it is usually the best single detector of a slow dependency.

A read timeout measures each gap between bytes. It restarts whenever data arrives. I tested this with a server that sends a 12 byte body at one byte every 400 ms. A Python client with `timeout=0.5` waited 4.9 seconds and reported success. Nothing misbehaved, since no single gap was longer than half a second. A slow or hostile server can use this to hold a client for as long as it likes.

An overall timeout covers everything. In Go, `Client.Timeout` includes the connection, redirects, and reading the body, and it keeps running after `Do` returns. It is the only one of the three that bounds the total.

Streams need a different combination. For a download or a token stream, limit the time to the first byte, limit the silence between pieces, and set a generous maximum on the whole. The gap limit then finds a stall in seconds while a healthy transfer runs for minutes.

### The server has timers too

Clients can hold servers hostage. An attacker who opens thousands of connections and sends one header byte every few seconds occupies a server that waits politely. This attack, known as Slowloris, needs almost no bandwidth. A phone on a bad network does the same by accident.

A server therefore needs a limit for receiving headers, one for the body, one for the handler, one for writing the response, and one for idle connections. Go leaves all of these unset, and its documentation recommends `ReadHeaderTimeout` for most users, because the acceptable time for a body depends on the endpoint. Node.js changed its default for a complete request from no limit to 300 seconds in version 18 and says that the setting protects against denial of service. When a server gives up on a slow request, the HTTP status is `408`. When a proxy gives up on the server behind it, the status is `504`. The difference tells the reader of a log which side was slow.

A write timeout has an unpleasant side effect in some servers. In Go it ends the ability to write the response, and the handler keeps running. The client sees a closed connection while the handler completes its work and finds out only when it writes. A handler needs a deadline of its own inside the write timeout.

### Inside the database

The database is often the last hop, and it holds locks that other requests want. Limits there protect more than the caller.

`statement_timeout` in PostgreSQL ends a statement that runs too long, counted from the arrival of the command at the server. `lock_timeout` ends a statement that waits too long for one lock. `idle_in_transaction_session_timeout` ends the whole session when a client opens a transaction and then goes quiet. `transaction_timeout`, new in PostgreSQL 17 in 2024, limits the complete transaction. All of them are off by default, and the documentation advises against setting them in the server's main configuration file because every session would be affected. Backups and migrations are sessions too. Set them per role, per session, or per transaction.

What happens to the transaction differs, and I ran each case on a local PostgreSQL 14 server.

<div class="table-scroll" role="region" aria-label="What a PostgreSQL time limit does to the transaction" tabindex="0">

| Limit | What the client receives | What happens to earlier work in the transaction |
| --- | --- | --- |
| `statement_timeout` | Error `57014` | The transaction is aborted. Later statements fail with `25P02`, and `COMMIT` answers `ROLLBACK` |
| `statement_timeout` after a savepoint | Error `57014` | `ROLLBACK TO` the savepoint recovers, and the earlier update commits |
| `lock_timeout` | Error `55P03` | The same as for a statement timeout |
| `idle_in_transaction_session_timeout` | Error `25P03`, then a closed connection | Rolled back, and its locks are released |

</div>

The answer to `COMMIT` deserves attention. The server does not raise an error for it. It replies `ROLLBACK`, and a program that ignores the first error and never looks at that reply believes that it has saved the data.

Other engines choose differently. When a lock wait expires in InnoDB, only the statement is rolled back and the transaction stays open, unless `innodb_rollback_on_timeout` is set. An application that catches the error and commits will save half of its work. MySQL's `max_execution_time` applies to `SELECT` statements only. Read the rule for your own engine before writing the error handler.

A lock timeout matters most for schema changes. I held a read transaction open on a table, started an `ALTER TABLE`, and then ran a plain `SELECT` in a third session. The `ALTER` waited for the first transaction, and the simple read waited behind the `ALTER`. With a longer first transaction, every query on that table would have joined the line. A `lock_timeout` of a second or two on migrations, with a retry later, keeps one waiting change from becoming an outage.

### The timers side by side

<div class="table-scroll" role="region" aria-label="Time limits by layer, what starts them, what they miss, and how to set them" tabindex="0">

| Limit | Runs from and to | What it does not notice | What remains after it fires | How to choose it |
| --- | --- | --- | --- | --- |
| Pool wait | Asking for a connection until one is lent | Anything after the loan | Nothing was sent, so a repeat is safe | A small part of the request budget |
| DNS lookup | Query until answer | A wrong or old address | Nothing was sent | Hundreds of milliseconds, with a cache |
| TCP connect | First SYN until the connection is open | A stuck application, since the kernel accepts for it | Nothing was sent to the application | Several round trips, or just over 1 second |
| TLS handshake | Connection open until keys are agreed | A slow handler | No request was sent, except with early data | Round trips plus CPU time under load |
| Response headers | Request sent until first response bytes | A body that stalls | The server may still be working | Tail latency of the endpoint |
| Read gap | Last byte until next byte | A slow trickle | The server may still be working | Longest healthy pause between pieces |
| Write gap | Bytes offered until the kernel takes them | Whether the peer has read them | A partly sent request | Similar to the read gap |
| `TCP_USER_TIMEOUT` | Data sent until acknowledged | A hung process behind a healthy kernel | A closed connection and an unknown outcome | Tens of seconds on long connections |
| Overall deadline | Start until complete response | Which phase was slow | Whatever the server does after cancellation | What the user or caller can use |
| `statement_timeout` | Command arrives until it completes | Time between statements | An aborted transaction | Below the client's limit |
| `lock_timeout` | Start of one lock wait until it is granted | Several lock waits in a row | An aborted transaction | Far below the statement limit |

</div>

The fourth column is the one that incident reviews keep returning to. For the first four rows the request never reached the application, so a repeat is safe. For the rest the outcome is open.

## Inside a timer

A timeout looks free in code. A busy server creates an enormous number of them, and nearly all are cancelled before they fire.

Take a proxy that handles 50,000 requests per second with four timers each. It arms 200,000 timers per second and cancels about as many. If timers are removed at once when a request finishes after 40 ms, about 8,000 are live. If they are left in place until they would have fired, a 1 second limit leaves 200,000 in memory, and a 30 second limit leaves 6 million. The data structure has to be cheap for insertion and removal, since expiry is the rare case.

### Heaps

A minimum heap keeps the earliest timer at the root. Finding the next expiry is immediate, and adding or removing an entry touches one node per level. With 200,000 timers a binary heap has about 18 levels. Go gives each scheduler processor its own heap with four children per node, which halves the depth and reduces contention among cores. A heap keeps exact times and preserves order.

### Wheels

A timing wheel gives up some of that order. Picture a clock face with 64 slots of 1 ms each. A timer due in 20 ms goes into the slot 20 positions ahead, onto a linked list. Each tick advances the hand and fires whatever is in the slot. Insertion and removal take constant time however many timers exist.

One wheel covers only 64 ms. A hierarchy adds coarser wheels: 64 slots of 64 ms, then 64 slots of about 4 seconds, and so on. Tokio, the Rust runtime, uses six levels of 64 slots and covers about two years at 1 ms resolution. A timer for 1,500 ms starts on the second wheel, in slot 23, and moves to the first wheel as its time approaches. George Varghese and Tony Lauck described these structures in 1987. [Hashed and hierarchical timing wheels](https://www.cs.columbia.edu/~nahum/w6998/papers/sosp87-timing-wheels.pdf)

Linux went one step further in version 4.8 in 2016. Its wheel no longer moves timers down to finer levels. A 1,500 ms timer on a kernel with 1 ms ticks is rounded up to a 64 ms boundary and fires from there, a little late and never early. The [comment in the source](https://github.com/torvalds/linux/blob/master/kernel/time/timer.c) gives the reason: the vast majority of timeouts are cancelled before expiry, and one that does expire means that something is already wrong, so a slight delay does not matter. Kafka moved its pending requests from a queue with logarithmic cost to hierarchical wheels in 2015, so that a finished request leaves the timer at once instead of waiting for a purge. [Kafka's purgatory](https://www.confluent.io/blog/apache-kafka-purgatory-hierarchical-timing-wheels/)

<figure>
  <a href="/images/field-notes/timeouts/timers-en.svg" title="View full size"><img src="/images/field-notes/timeouts/timers-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top left: a minimum heap with the earliest timer at the root, where insertion walks one path. Top right: a circular timing wheel with 64 slots of one millisecond, where insertion goes straight to a slot. Middle: three wheels with slots of 1 millisecond, 64 milliseconds, and about 4 seconds. A timer for 1,500 milliseconds lands in slot 23 of the second wheel. Bottom: an event loop asks for the nearest deadline, sleeps in epoll_wait for that long, handles ready sockets, then fires expired timers. A callback that blocks for 300 milliseconds makes a 100 millisecond timer fire at 300." /></a>
  <figcaption>Figure 2. Heaps keep exact order and wheels make cancellation cheap. Both depend on a loop that is free to look at them.</figcaption>
</figure>

### Who notices that time is up

A data structure does not fire by itself. In an event loop, one thread asks for the nearest deadline and passes the remaining time to the call that waits for sockets:

```python
while True:
    wait = max(0, timers.earliest() - monotonic())
    for sock in epoll.poll(wait):      # sleeps until a socket is ready or time is up
        sock.callback()
    for timer in timers.expired(monotonic()):
        timer.callback()
```

If one callback computes for 300 ms, every timer due in that interval fires late. The same happens during a garbage collection pause or when a container is out of CPU quota. Late timers have an awkward companion: a response may have arrived during the pause and be sitting in the socket buffer. In the loop above, sockets are handled before timers, so the response wins. In the opposite order the client reports a timeout for an answer that it already holds. A wave of timeouts against many healthy dependencies at once usually means that the caller was not running.

### What each runtime stops

<div class="table-scroll" role="region" aria-label="What happens to running work when a time limit expires in four runtimes" tabindex="0">

| Runtime | What expiry does | What may keep running |
| --- | --- | --- |
| Go `context.WithTimeout` | Closes a channel that the code can watch | Any goroutine that does not look at it |
| Java `CompletableFuture.orTimeout` | Completes the future with an exception | The task that was computing the value |
| Python `asyncio.timeout` | Raises `CancelledError` inside the task, then converts it to `TimeoutError` | Code that swallows the exception, and blocking calls in threads |
| Rust `tokio::time::timeout` | Drops the future, which releases what it owned | A future that never yields, and tasks that were spawned separately |

</div>

The differences come from how each runtime views interruption. Killing a thread at an arbitrary line can leave a lock held or a structure half updated, so modern runtimes make cancellation cooperative. The Java documentation says that interrupts are not used to control processing for this class. The Python documentation shows a coroutine that catches the cancellation and then runs forever. [Python asyncio](https://docs.python.org/3/library/asyncio-task.html) · [Java `CompletableFuture`](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CompletableFuture.html) · [Tokio `timeout`](https://docs.rs/tokio/latest/tokio/time/fn.timeout.html) In all four, expiry is a request that the work has to honor.

### Work that outlives its caller

The gap grows when the work is on another machine. The client stops waiting, and the server still has a thread, a database connection, and a query. People call this zombie work.

Something has to carry the news. An HTTP/1.1 client closes the connection. An HTTP/2 client resets one stream, and HTTP/3 does the same with the code `H3_REQUEST_CANCELLED`. A server framework may then cancel the request's context. If the handler passed that context to its database driver, the driver has to reach the database as well.

That last step is less direct than most people expect. A PostgreSQL connection is busy while a query runs, so the driver opens a second connection and sends a cancel request with a secret key from the first. The [protocol documentation](https://www.postgresql.org/docs/current/protocol-flow.html) states that the signal may or may not have an effect and that the client has no direct way to tell whether it succeeded.

If nobody sends a cancel request, the server usually does not notice. I started an `UPDATE` that sleeps for two seconds, killed the client after 0.6 seconds, and looked at the server half a second later. The statement was still active. It then finished and committed. The client had vanished and the row had changed. PostgreSQL offers `client_connection_check_interval` to look for closed sockets while a query runs, and it is off by default. The dependable tool is a `statement_timeout` on the server, because it needs no message from anyone.

In Go the pieces fit together like this:

```go
func (s *Store) Reserve(ctx context.Context, id string) error {
	deadline, ok := ctx.Deadline()
	if !ok {
		return errors.New("reserve: caller must set a deadline")
	}
	limit := time.Until(deadline) - 30*time.Millisecond // leave room to answer
	if limit < 20*time.Millisecond {
		return context.DeadlineExceeded // too little time to be useful
	}
	return s.inTx(ctx, func(tx *sql.Tx) error {
		// The server enforces its own copy of the limit.
		q := fmt.Sprintf("SET LOCAL statement_timeout = %d", limit.Milliseconds())
		if _, err := tx.ExecContext(ctx, q); err != nil {
			return err
		}
		_, err := tx.ExecContext(ctx, "UPDATE stock SET held = held + 1 WHERE id = $1", id)
		return err
	})
}
```

`SET LOCAL` lasts until the transaction ends, so the setting does not leak to the next user of a pooled connection. The function refuses to begin work that it cannot finish. The limit applies to each statement, so a transaction with many statements needs the calculation repeated or a `transaction_timeout`.

## A deadline that travels

Return to A, B, and C, with numbers this time. A gives the whole operation 1,000 ms. B does 150 ms of its own work and then calls C with a fixed limit of 3,000 ms. C is having a bad day and needs 2,500 ms per request.

A gives up at 1,000 ms. B and C continue until 2,650 ms. Every request leaves 1,650 ms of work in C that nobody will read. At 200 requests per second, C has 500 requests in progress, and all of them will be discarded. If C also serves other callers, those callers now compete with abandoned work.

<figure>
  <a href="/images/field-notes/timeouts/propagation-en.svg" title="View full size"><img src="/images/field-notes/timeouts/propagation-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top: with fixed limits, A gives up at 1,000 milliseconds, while B and C run until 2,650. The last 1,650 milliseconds are wasted, and C holds 500 requests at once. Bottom: with a deadline passed along, B sends C a budget of 830 milliseconds, C stops at 980, and A receives an error before 1,000. C holds 166 requests at once. A strip at the end shows that a duration of 830 milliseconds is safe to send, while a clock time is wrong by the difference between two clocks." /></a>
  <figcaption>Figure 3. Both chains fail the same requests. The second one stops paying for them.</figcaption>
</figure>

The alternative is to pass on what is left. B has used 150 ms, keeps 20 ms to build its reply, and gives C a budget of 830 ms. C stops at 980 ms, B reports the failure, and A hears about it before its own limit. C now holds at most 166 requests. The slow requests still fail, because no arrangement of timers makes C faster. The capacity that the first design wasted is available to requests that can succeed.

Google's SRE book describes this as deadline propagation: set the deadline once near the user, and let every call in the tree inherit it. It suggests subtracting a little for network transit and for the caller's own processing, and setting an upper bound on calls to backends that are not critical. [Addressing cascading failures](https://sre.google/sre-book/addressing-cascading-failures/)

### Why the wire carries a duration

A deadline is a point in time, and sending it as a clock reading looks natural. It fails when clocks disagree. If C's clock runs 400 ms ahead of B's, a deadline 830 ms away looks like 430 ms, and C rejects work that it could have finished. If the clock runs behind, C works past the end.

gRPC therefore converts the deadline to a remaining duration for the wire. The `grpc-timeout` header holds up to eight digits and a unit, so `830m` means 830 milliseconds. The receiver adds it to its own monotonic clock and has a local deadline again. Go and Java pass the deadline to outgoing calls by default, and C++ has to be told.

The duration has a weakness of its own. The receiver starts counting when it reads the message, so the time spent on the network and in the kernel's receive buffer is invisible. AWS engineers point out that in extreme overload, requests can wait in TCP buffers until the client has already given up, and the server cannot see that they are old. [Using load shedding to avoid overload](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/) The usual correction is a small margin at each hop and a short queue. Where clocks are well synchronized, a service can also send the start time as an extra hint and compare the two.

### Proxies and plain HTTP

Envoy separates the total from the attempt. A route has a timeout for the whole exchange, including retries, and `per_try_timeout` limits each attempt. Callers inside the mesh can override the total with `x-envoy-upstream-rq-timeout-ms`, and Envoy tells the service how long it is prepared to wait in `x-envoy-expected-rq-timeout-ms` so that the service can exit early. For gRPC, a route can honor the caller's `grpc-timeout` up to a maximum and subtract an offset, which lets the proxy report the timeout before the client cancels. [Envoy router](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/router_filter)

Two facts about proxies cause most surprises. A proxy that enforces a timeout cannot forward a deadline that the application drops between its incoming and outgoing calls. And if only the proxy retries on a per attempt limit, the service behind it may receive the second attempt while still working on the first.

HTTP itself has no standard header for this. An IETF draft for a `Timeout` header [expired in 2010](https://datatracker.ietf.org/doc/html/draft-loreto-http-timeout), and I found no current replacement. Organizations define their own header, and it helps only where every service reads it. Middleware is the right place, because a rule that depends on every engineer remembering it will be broken by the third service.

### Refusing work that is already late

A server that knows the deadline can decline. The check belongs in three places: when a request leaves the queue, before each expensive step, and before any step that cannot be undone.

```python
def admit(request, now):
    left = request.deadline - now
    if left <= 0:
        return reject("expired in queue")
    if left < typical_service_time(request.method):   # for example the median
        return reject("cannot finish in time")
    return start(request)
```

Suppose a request arrives with 1,000 ms, waits 900 ms in a queue, and needs 150 ms of work. Starting it consumes 150 ms of a scarce worker and produces nothing. Rejecting it takes microseconds and leaves the worker for a request that arrived later and still has time. The estimate of service time is the delicate part. AWS notes that a cache hit and a miss differ greatly and that clever estimates can backfire. Dropping requests whose deadline has passed is safe in every case, so begin there.

### Where the deadline should stop

Some work must not be abandoned halfway. A payment service that has called the card network should record the result even if the browser has gone. Once an operation passes its point of no return, detach it from the caller's deadline and give it a new limit of its own. In Go, `context.WithoutCancel` keeps the trace information and drops the cancellation, and a fresh timeout goes on top. A job placed on a queue is similar. The user's one second means nothing to it, and it needs an expiry that reflects when the result stops being useful.

Optional work needs the opposite. A page that shows recommendations can give them the smaller of 100 ms and the remaining budget, and continue without them.

## A timeout does not say what happened

A client asks a payment service to charge a card and receives a timeout. Three different worlds are possible.

<figure>
  <a href="/images/field-notes/timeouts/outcomes-en.svg" title="View full size"><img src="/images/field-notes/timeouts/outcomes-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Three timelines between a client and a payment service end in the same timeout. In the first the request is lost and no charge exists. In the second the server is still working and commits the charge after the client gives up. In the third the charge is committed and the reply is lost. Below, a blind retry leads to one, two, and two charges. A retry with the same idempotency key leads to one charge in all three cases." /></a>
  <figcaption>Figure 4. The client sees one error. The number of charges after a blind retry depends on a history that it cannot see.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Three server states behind one client timeout" tabindex="0">

| State of the server | Charges now | After a blind retry | After a retry with the same key |
| --- | --- | --- | --- |
| The request never arrived | 0 | 1 | 1 |
| Still running, and it will commit | 0, soon 1 | 2 | 1 |
| Committed, and the reply was lost | 1 | 2 | 1 |

</div>

Imagine one million charges per day with 0.1 percent timing out, and suppose that half of those had taken effect or soon would. A blind retry would charge 500 customers twice, every day.

The middle row is the one people forget. The first attempt is alive while the second begins, so the two race. Looking up the order before retrying does not help, because the lookup can say "no charge" a moment before the first attempt commits.

The repair is an idempotency key: an identifier that the client creates before the first attempt and sends with every repeat. The server stores the key in the same transaction as the effect, under a unique constraint. A repeat finds the stored result and returns it. A repeat that finds the first attempt in progress waits or receives a conflict. Stripe's first API version saves the status and body for a key and may remove keys once they are at least 24 hours old, and it treats a reused key after removal as a new request. [Stripe idempotent requests](https://docs.stripe.com/api/idempotent_requests) That detail sets a limit on the client: it must stop repeating before the server forgets. An IETF draft for an `Idempotency-Key` header reached [revision 09](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/) in November 2026 and is not yet a standard.

Sometimes the protocol narrows the uncertainty. A timeout while waiting for a pool or a connection means that nothing was sent. In HTTP/3, a stream rejected with `H3_REQUEST_REJECTED` was not processed, so the client may send it again. An explicit refusal is worth much more than silence, and an overloaded server that says no quickly gives its callers something they can act on.

The same ambiguity exists one level down. If the connection breaks after `COMMIT` is sent and before the answer arrives, the application does not know whether the transaction exists. The key in the table answers that question too. The [article on RPC and REST](/field-notes/rpc-rest-and-grpc/) discusses the semantics of repeating calls in more depth.

## Too short and too long

### Too short

A limit below the natural spread of latency turns healthy responses into errors. Each false timeout wastes the work that the server did, and a retry asks for it again.

The damage is limited while the server has spare capacity. It becomes dangerous when the server slows down, because the share of requests over the limit rises, retries add load, and the load slows the server further. Suppose the server can process 1,000 requests per second and receives 900. A short disturbance pushes latency above the limit, and every request is tried three times. The offered load is 2,700. The disturbance ends, and the server stays overloaded by the retries that the overload causes. Clients may see close to zero successes while the server is completely busy.

This state is called a metastable failure, since it continues after its trigger is gone. A 2022 study of public incidents found retries to be a sustaining cause in more than half of them. In one of its experiments, a replicated state machine served about 6,200 requests per second to clients with a 3 second timeout and up to four retries. An 80 percent cut in the primary's CPU for 10 seconds was enough. Attempts peaked near 20,000 per second, useful throughput fell by about 90 percent, and the system did not recover after the CPU returned. With a 9 second cut it recovered. [Metastable failures in the wild](https://www.usenix.org/system/files/osdi22-huang-lexiang.pdf)

### Too long

A long limit has the failure from the opening of this article. Slots fill with calls that will not succeed, and requests that have nothing to do with the slow dependency wait in line for a thread. The upstream caller of this service then sees timeouts and may do the same to its own callers. The failure climbs the call graph from the bottom to the top.

It takes few bad requests. If 5 percent of 1,000 requests per second hang for 30 seconds, they occupy 1,500 slots. Average latency reported by the server can look normal during this, because hung requests are not recorded until they end.

<figure>
  <a href="/images/field-notes/timeouts/two-sided-en.svg" title="View full size"><img src="/images/field-notes/timeouts/two-sided-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Left, too short: 900 requests per second against a capacity of 1,000. A brief slowdown passes the limit, each request is tried three times, 2,700 attempts per second arrive, and the overload sustains itself. Right, too long: 50 calls per second hang, 200 slots fill within four seconds, and requests that do not need the dependency fail. Bottom: a chart of limits from 50 milliseconds to 5 seconds for 400 calls per second. False timeouts fall from 17.7 percent to almost zero as slots held in a hang rise from 20 to 2,000. With 200 slots, limits between about 200 and 500 milliseconds are workable." /></a>
  <figcaption>Figure 5. A short limit fails through extra load and a long one through held slots. The usable range lies between them.</figcaption>
</figure>

### Both at once

The two sides can be put on one page. The following table assumes 400 calls per second to a dependency whose latency has a median of 20 ms and a p99 of 200 ms, with the long tail of a lognormal distribution, and a caller with 200 slots for these calls. The last two columns describe a complete hang.

<div class="table-scroll" role="region" aria-label="False timeouts and slots held for different time limits at 400 calls per second" tabindex="0">

| Limit | Calls cut off on a normal day | Cut off when every call is 3 times slower | Slots held in a hang, one attempt | Two attempts |
| --- | --- | --- | --- | --- |
| 50 ms | 17.7% | 57.3% | 20 | 40 |
| 100 ms | 5.2% | 30.3% | 40 | 80 |
| 200 ms | 1.0% | 11.2% | 80 | 160 |
| 400 ms | 0.12% | 2.8% | 160 | 320 |
| 1,000 ms | under 0.01% | 0.2% | 400 | 800 |
| 5,000 ms | under 0.01% | under 0.01% | 2,000 | 4,000 |

</div>

With one attempt, 400 ms cuts off about one call in 800 and holds 160 of 200 slots in the worst case. With a retry, the same limit needs 320 slots and fails. A retry policy and a timeout are one decision. If no row satisfies both sides, the answer lies outside the table: fewer calls, a faster dependency, more slots, a cache, or a way to continue without the answer.

### Limits on retries

Four mechanisms keep a timeout from multiplying load.

A retry budget caps retries as a share of traffic. Google describes a rule in which a client retries only while retries stay below 10 percent of its requests, which holds the total near 1.1 times normal load, where a plain limit of three attempts allows almost 3. [Handling overload](https://sre.google/sre-book/handling-overload/) The gRPC library uses a similar idea with a counter of tokens.

Retrying in one layer prevents multiplication. Three layers with three attempts each can produce 27 calls at the bottom. AWS works through a five layer example that reaches 243.

Backoff with jitter spreads repeats over time. The delay grows after each attempt, and a random part keeps thousands of clients from returning together. Every delay counts against the deadline, and an attempt that cannot finish before the deadline should not start.

A circuit breaker stops calling a dependency after repeated failures and probes it later. The caller then fails in microseconds and holds no slots, so the breaker removes the cost of waiting for a timeout that is almost certain. There is disagreement here. The AWS article says breakers add modes of behavior that are hard to test and can lengthen recovery, and prefers a token bucket for retries. A breaker fits best where a fallback exists. In either case, let only the call's own limit count as evidence against the dependency. A call that failed because the caller had 5 ms left says nothing about the server. Grab reached the same rule after propagating deadlines through its Go services. [Context deadlines and how to set them](https://engineering.grab.com/context-deadlines-and-how-to-set-them)

## Choosing the numbers

### Start from the outside

Ask how long the answer is useful. A person waiting for a page may give it a second or two, and a payment terminal has a limit fixed by a partner. That number is the deadline, and everything else divides it.

### Look at the distribution

Amazon's published method is to choose an acceptable rate of false timeouts, such as 0.1 percent, and to read the matching percentile of the dependency's latency, here p99.9. Measure it at the caller, because the server's own histogram omits the network, the connection setup, and the time in its accept queue.

The mean is useless for this. In the table above the mean is 33 ms and the p99.9 is 426 ms. A limit of "twice the average" would cut off more than one call in ten.

Three traps sit in the data. A histogram taken behind an existing timeout is truncated: with a 200 ms limit in place, no sample above 200 ms exists, and the p99.9 reads as 200. Measure with a longer limit on a small share of traffic, or use the server's numbers for the tail. The second trap is sample size. Of 1,000 samples, only one lies beyond p99.9, and about 100,000 are needed to have a hundred there. The third is that percentiles from several machines cannot be averaged. Merge the histograms and compute the percentile afterward.

If the distribution is narrow, with p99.9 close to the median, add padding, or a small shift in the whole distribution will push most requests over the edge.

### Check the bad day

Multiply call rate, limit, and attempts. If the result exceeds the slots you can spare, the limit is too long for the capacity you have, whatever the percentile says. This check takes a minute, and it is the one most often skipped.

### Fit the layers together

Each layer has to leave room for the one inside it:

```math
T_{\text{outer}} \ge n \times T_{\text{try}} + \text{backoff} + \text{own work} + \text{margin}
```

For two attempts of 300 ms, 50 ms of backoff, 100 ms of local work, and a 50 ms margin, the outer limit has to be at least 800 ms. A caller with 1,000 ms can afford it. A caller with 700 ms cannot, and a second attempt that is always cut short adds load without adding success.

<div class="table-scroll" role="region" aria-label="An example of nested limits from the edge to the database" tabindex="0">

| Layer | Limit | What it has to contain |
| --- | --- | --- |
| Browser or app | 1,500 ms | The gateway limit and a mobile round trip |
| Edge gateway | 1,200 ms | The orchestrator and its error page |
| Orchestrating service | 1,000 ms | Two attempts of the call below, backoff, and its own work |
| One attempt to the order service | 300 ms | The database statement and serialization |
| Database statement | 200 ms | The lock wait and the query |
| Lock wait | 50 ms | Nothing |

</div>

Inner limits fire first, so the error comes from the layer that knows the most about the cause. With propagation in place, these become upper bounds and the remaining budget decides. Each hop uses the smaller of the two.

Sequential calls add up, and so do their error rates. Three required dependencies that each lose 0.1 percent of calls to false timeouts cost about 0.3 percent in total. If the objective is 99.9 percent success, that alone spends three times the error budget. Parallel fanout is harsher. If a request waits for 100 servers and each exceeds the limit 1 percent of the time, 63 percent of requests meet at least one slow server.

### Different work, different patience

Reads are usually safe to repeat, so they suit shorter limits with one retry. Writes suit longer limits and few repeats, each with a key, since giving up early leaves the most uncertainty. Critical dependencies deserve a large share of the budget, and optional ones a small fixed share with a fallback. Calls that move large bodies should be limited by progress as well as by total time.

There is an honest disagreement about how close to the tail to go. The AWS method uses the timeout to detect trouble early. The Spanner documentation says that its approach differs from many systems: set the deadline to the longest time for which a response is useful, and do not set a short one in order to retry, because its clients already retry internally and an operation may never complete. [Spanner deadlines](https://cloud.google.com/spanner/docs/deadline-exceeded) Both are right for their settings. A stateless lookup with interchangeable replicas gains from giving up early. A transaction that queues for locks loses its place each time.

## Failure scenarios

<div class="table-scroll" role="region" aria-label="Failures, which timer sees them, and how to limit them" tabindex="0">

| What fails | What the caller sees | What limits the damage |
| --- | --- | --- |
| Process crashes, host is alive | A refused connection or a reset, at once | Retry elsewhere. No timer is involved |
| Host or path disappears | Silence | Connect timeout for new connections, response timeout for open ones |
| Process hangs, kernel is alive | Connections open and data is acknowledged, no answer | Response timeout. Transport timers do not fire |
| Dependency becomes slow | A rising share of timeouts | Retry budget, breaker, shedding |
| Caller pauses for garbage collection or CPU quota | Timeouts against many healthy services at once | Watch scheduling delay, read sockets before firing timers |
| Clock steps | Deadlines expire early or never | Monotonic clocks, durations on the wire |
| Deploy with cold connections | A burst of timeouts in new processes | Open connections before taking traffic, limit setup separately |
| A lock is held too long | Statement timeouts on unrelated requests | `lock_timeout`, limits on idle transactions |

</div>

### A limit that growth crossed

In September 2015, storage servers in DynamoDB asked an internal metadata service for their list of partitions and had a fixed time in which to receive it. A new feature had made the lists of some servers much larger, and the time to produce them crept toward the limit without anyone watching it. A brief network disruption then made many servers ask at once. The large lists took longer than allowed. Servers that missed the limit stopped serving customers and asked again, which kept the metadata service overloaded. The remedies included more capacity, a longer time allowance, and monitoring of the size of the lists. [AWS summary of the event](https://aws.amazon.com/message/5467D2/)

The same report contains the opposite error. The AWS console made a call to DynamoDB during login that did not need to succeed. Its timeout was very long, so login hung for tens of seconds on an optional step.

The first case is the more instructive one. The limit was reasonable when it was chosen, and the work grew underneath it. A timeout is a claim about a distribution, and distributions move.

### A limit inside startup

PostHog described four incidents over ten days in October 2025. Its nodes were short of CPU, and new instances could not open their database pools within a 20 second startup limit. They were killed and started again, which cost more CPU. Retries in Envoy without a bound added parallel work at the same time. A change meant to reduce timeout errors made matters worse and was rolled back within minutes. The team names CPU sizing as the primary cause, and its changes included longer limits, retry limits, and CPU alerts. [PostHog's incident report](https://posthog.com/handbook/company/post-mortems/2025-10-21-feature-flags-recurring-outages) A timeout in a startup path decides whether capacity can return, so it should be judged under the worst load that a restart might meet.

## From one service to a global fleet

A single service with one database needs few parts: an overall limit on incoming requests, a limit on every outgoing call, and a statement timeout. Set them in one shared client and stop there.

With several services, nesting becomes the problem. Fixed limits that were each sensible begin to contradict each other, and no single team can see it. This is the point at which to pass deadlines, retry in one layer, and require idempotency keys on writes.

With hundreds of services, nobody can review each pair. Teams move the policy into a shared library or a service mesh and make a deadline mandatory. Per method defaults live next to the interface definition, and owners change them with evidence. Load shedding by remaining budget belongs in the framework.

Across regions, distance enters the arithmetic. A call from Virginia to Frankfurt spends about 90 ms per round trip before any work begins, and a new TLS 1.3 connection needs two round trips before it can carry a request. A limit tuned inside one region fails every cross region call after a failover. Keep separate values for local and remote calls, or decide that a request never crosses a region with less than some minimum budget. Failover detectors have limits too, and those need to be longer than an ordinary network disturbance, since moving a primary is more disruptive than waiting for one.

## Running it

### What to record

"Timeout" as a single error count hides the cause. Record who gave up and in which phase.

<div class="table-scroll" role="region" aria-label="Signals for operating timeouts" tabindex="0">

| Signal | Why it matters | Where to take it |
| --- | --- | --- |
| Timeouts by phase: pool, connect, TLS, headers, body | Each phase has a different owner and repair | Client library |
| Local limit or inherited deadline | A short budget from upstream is not the dependency's fault | Client library |
| Remaining budget when a request arrives, as a histogram | Shows upstream waste before failures begin | Server middleware |
| Requests that expired in the queue | A direct measure of overload | Server middleware |
| Work finished after the caller left | The amount of zombie work | Server, on completion |
| Attempts per request | Early sign of amplification | Client library or proxy |
| Ratio of p99.9 latency to the limit | Headroom before growth crosses the limit | Computed |
| Scheduling delay of the event loop or threads | Separates a slow caller from a slow server | Runtime metrics |

</div>

gRPC distinguishes `DEADLINE_EXCEEDED` from `CANCELLED`, and its metrics carry the status on both client and server. The two sides often disagree, and the gap is informative. If the client counts timeouts and the server counts successes for the same calls, the server is finishing late. If the server never saw the calls, look at the network or the queue in front of it.

Put the limit into the error message. "Timed out after 212 ms waiting for response headers from tax, limit 300 ms, 212 ms left in caller budget" can be understood at three in the morning. "Context deadline exceeded" cannot. Go has allowed a reason to be attached to a deadline since version 1.21, through `context.WithTimeoutCause`.

Alert on the combination of a rising timeout rate and a rising number of attempts per request. Either alone can be routine. Together they describe the beginning of a retry storm. A slower alert on the ratio of p99.9 to the limit, for example above 70 percent for a week, catches growth.

### Reading round numbers

Real latency is spread out. Timers are exact. A narrow spike in a latency histogram is usually somebody's default.

<div class="table-scroll" role="region" aria-label="Latency spikes and the default timers that commonly cause them" tabindex="0">

| Spike near | Likely timer |
| --- | --- |
| 1 second on new connections | One lost SYN, sent again by the kernel |
| 5 seconds before anything else happens | A name server that does not answer |
| 15 seconds | Envoy's route timeout |
| 30 seconds | Go's dial limit, or a HikariCP pool wait |
| 60 seconds | nginx waiting for the upstream |
| 127 or 131 seconds | `connect()` with default Linux settings |
| More than 15 minutes | Data sent into a dead path until `tcp_retries2` runs out |

</div>

### Rehearse the silence

Most tests use a server that is up or down. The case in the opening paragraph is neither. Three faults are worth injecting in a test environment, and later in production with care.

Drop packets without answering, for example with a firewall rule that uses `DROP`. This tests the connect and response limits, and `REJECT` does not, since it answers at once. Add delay with [`tc netem`](https://man7.org/linux/man-pages/man8/tc-netem.8.html), first a little and then up to three times normal, and watch attempts per request. Freeze the dependency with `SIGSTOP`. Its kernel keeps accepting connections and acknowledging data, so only the application's own timers can notice.

For each fault, write down how long detection took, which limit ended the wait, how many slots were held, whether unrelated requests suffered, and whether the system recovered by itself when the fault ended. The last item finds metastable behavior, and it needs realistic load to mean anything.

### Changing a limit

Treat a new limit as a behavior change. Lowering one can fail a customer whose requests are always slow. Log what the new value would have cut off before enforcing it, release it to a small share of traffic, and compare success rates as well as latency. Change the outer limit first when raising values and the inner one first when lowering them, so that the nesting holds at every moment. Keep the value in configuration that can change without a deploy, because during an incident it is one of the few controls that acts within seconds.

## How organizations combine these ideas

Dropbox made deadlines mandatory. Its account of Courier, published in January 2019, says that forcing engineers to define deadlines in their service definitions fixed whole classes of reliability problems. The deadline also leaves the RPC layer. A legacy database library writes it into a comment in the SQL text, and a proxy in front of MySQL kills queries that exceed it. [Courier](https://dropbox.tech/infrastructure/courier-dropbox-migration-to-grpc) The lesson is about enforcement. A limit that the interface requires will exist, and one that a guideline recommends will exist in some services. The price was agreement across every team on one framework.

Amazon describes sending timeout hints with requests and passing the remaining time through each hop, then checking it when a request leaves a queue. Its engineers write that enforcing client timeouts on the server is still better than the alternative, despite the complexity. The lesson is that the server benefits from a client's limit only if it is told about it.

Mux, a video company, wrote in 2020 about an outage in which an optional backend slowed down. The caller had 2 seconds. The service called the optional backend once for each item in a list, in sequence, and the first slow call used up the whole budget. The team wrote the total as a formula with the number of items in it and chose a limit that fits the formula, using a histogram to see how many calls it would cut off. [Tuning timeouts and retries at scale](https://mux.com/blog/tuning-timeouts-and-retries-at-scale) The lesson is that a loop multiplies a limit, and the count belongs in the calculation. A shared deadline would have bounded the loop without knowing the count.

These are accounts by the companies themselves. They show what worked in one place and do not measure what each part contributed.

## Recent developments

Timeouts are old, and the arithmetic has not changed. The last five years brought better places to put them and more attention to stopping work.

<div class="table-scroll" role="region" aria-label="Recent developments in timeout handling and their maturity" tabindex="0">

| Development | When | Maturity | What it changes |
| --- | --- | --- | --- |
| Safer server default in Node.js | Version 18, April 2022 | Established | Slow request attacks are bounded without configuration |
| Structured timeouts in Python | `asyncio.timeout`, version 3.11, October 2022 | Established | One limit around a block with many awaits |
| Even spacing of early SYN retries | Linux 6.5, August 2023 | Established | Faster recovery from lost connection attempts |
| Limit on a whole transaction | PostgreSQL 17, September 2024 | Established | Closes the gap between statement and idle limits |
| Cheaper timers in Go | Version 1.23, August 2024 | Established | Abandoned timers are collected at once |
| Adjustable maximum TCP retransmission wait | Linux 6.15, May 2025 | New | Dead paths are found sooner without a user timeout |
| Hedging in gRPC | In the specification, uneven across languages | Emerging | A second copy replaces waiting |
| Structured concurrency in Java | Seventh preview in JDK 27, 2026 | Preview | A scope with a timeout cancels all its subtasks |
| Limits that adjust themselves | Research in 2025, narrow production uses | Contested | The number follows measured latency |

</div>

### Hedging: act before the limit

A hedged request sends a second copy when the first is slower than expected and takes whichever answer comes first. The idea became widely known through a 2013 article by Jeff Dean and Luiz André Barroso. In a benchmark that read 1,000 keys from 100 servers, sending a second copy after 10 ms cut the p99.9 from 1,800 ms to 74 ms and added 2 percent more requests. Tied requests go further: both copies are sent, each knows about the other, and the one that starts first cancels its twin. [The Tail at Scale](https://www.barroso.org/publications/TheTailAtScale.pdf)

Hedging separates two jobs that a short timeout tries to do together. The hedge delay reacts to slowness near p95, and the deadline stays at the limit of usefulness. The first copy is not thrown away, so its answer still counts. The method needs operations that are safe to run twice, replicas that are slow independently, and a cap on extra load. If the whole service is slow, every request sends a second copy, and hedging becomes a retry storm that starts earlier.

Support is uneven. The gRPC guide lists Java as supported, while C++ and Go are marked as not yet available, as of December 2026. [gRPC request hedging](https://grpc.io/docs/guides/request-hedging/) Envoy can send a hedge when a per attempt limit expires. Cassandra does this inside the database: a coordinator asks another replica once a read passes the 99th percentile for its table.

### Limits that adjust themselves

A limit that follows measured latency would remove the manual work and survive growth. One adaptive timeout has run nearly everywhere for decades. TCP computes its retransmission timeout from a running average of the round trip and its variation:

```math
\text{RTO} = \text{SRTT} + 4 \times \text{RTTVAR}
```

Two companions keep it stable. The wait doubles after each expiry, and a loss also reduces the sending rate. An adaptive request timeout without these companions is hazardous. If the limit rises with latency, a slow dependency earns more patience exactly when slots are scarce, and the protection fades. If the limit is held to a percentile, a fixed share of requests is cut off by construction, healthy or not. If timed out requests are left out of the statistics, the measured latency falls during an incident and the limit tightens into it.

The Cassandra documentation reports a version of this problem with its percentile setting. A single unavailable host can push the percentile so high that the second request is no longer sent when it is needed. [Cassandra table options](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/ddl.html)

Research supports the need more than any one solution. A study at NSDI in 2025 examined six systems, among them HBase, etcd, and Kafka, and found that all of them handle slow components with static limits that trigger only for the most severe faults. The authors built a library that tracks both the value and the frequency of updates, and in their evaluation it reduced the degradation from slow faults by 65 percent on average. [One Size Fits None](https://www.usenix.org/system/files/nsdi25-lu.pdf) That work concerns detecting slow components inside a system. I did not find a detailed public account of a large company running fully automatic request timeouts, so treat the idea as unproven at that scale. A cautious middle course is to compute a suggestion from data every week, bound it above and below, and let a person approve it.

### Stopping the right work

A second line of research looks at what gets cancelled. Atropos, presented at SOSP in 2025, observes that overload controls based on queueing delay tend to drop the victims of contention and leave the request that causes it. A timeout has the same bias: short queries stuck behind a lock expire while the holder keeps going. The system tracks who holds the scarce resource and cancels that request. The authors surveyed 151 popular applications and found that 76 percent already have some support for cancelling a running task. In their tests throughput stayed at 96 percent of normal on average, with fewer than 0.01 percent of requests dropped. [Atropos](https://orderlab.io/paper/atropos-sosp25.pdf) It is a prototype. The observation is useful today: after a wave of timeouts, look for the request that did not time out.

### QUIC and HTTP/3

QUIC changes some meanings. The connection's idle timeout is negotiated as the smaller of the two advertised values, and it must be at least three times the current probe timeout, so very small values are raised. A connection is named by an identifier that does not depend on addresses, so a phone can move from WiFi to a mobile network and keep it. A short silence may be a migration in progress, and a limit tuned for a wired network will interrupt it. Streams are independent, so one can be cancelled or can stall without holding up the others. [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html#section-10.1) The request deadline is unaffected. It belongs to the application whatever carries the bytes.

None of these developments removes the guess. They make it cheaper to hold, easier to pass on, and quicker to act upon.

## Comparing the alternatives

A timeout is one of several ways to deal with a dependency that may not answer.

<div class="table-scroll" role="region" aria-label="Alternatives and companions to a timeout" tabindex="0">

| Approach | How it decides | What it costs | Fits when |
| --- | --- | --- | --- |
| Fixed timeout per call | Elapsed time against a constant | Tuning, and slots held until it fires | Every remote call, as the last line of defense |
| Propagated deadline | Time left for the whole operation | Agreement among all services | Call chains of two or more hops |
| Heartbeat or lease | Missed signals from the peer | Steady traffic and false suspicion | Long work, membership, leader election |
| Hedged request | Elapsed time near p95, then a second copy | A few percent more load, safe repeats | Reads with replicas |
| Circuit breaker | Recent failure rate | Extra modes to test | A dependency with a fallback |
| Load shedding | Queue delay or concurrency at the server | Some requests fail at once | Services that can be overloaded |
| Asynchronous job | The caller does not wait | Status tracking and a changed interface | Work longer than a connection should last |

</div>

These combine more often than they compete. The last row deserves more use than it gets. If an operation regularly takes 40 seconds, a 60 second timeout in five layers of proxies is fragile. Accept the job, return an identifier, and let the client ask or be told. The [long polling field note](/field-notes/long-polling/) covers one way to deliver the result.

A heartbeat separates slow from dead better than a timeout alone. A worker that reports progress every few seconds can run for an hour, and its silence is noticed in seconds.

## Tradeoffs

A short limit trades correctness of the verdict for speed of detection. It frees resources early and misjudges some healthy calls. It is preferable when repeats are safe, replicas are interchangeable, and slots are scarce. A long limit trades slots for certainty and suits writes, rare calls, and callers with room to wait.

Limits per phase trade simplicity for diagnosis. Five numbers point to the stage that failed, and all five need an owner. One overall limit is often enough for a small service, provided that it exists.

Propagated deadlines trade local autonomy for global economy. A service that inherits a deadline can no longer promise its own caller a fixed behavior, since the result depends on how much time was left. Error rates in the middle of the chain may rise after propagation is introduced, and the added errors were wasted work before.

Cancellation trades simple code for reclaimed capacity. Every handler needs safe points at which it can stop, and each one is a new path to test. It repays the effort where work is expensive or holds locks. For a 2 ms lookup, finishing is cheaper than stopping.

Enforcement on the server trades flexibility for certainty. A statement timeout works when the network and the client are both gone. It also ends the one legitimate long query that nobody mentioned.

## Common misconceptions

"A timeout means the server is down." It means that the caller stopped waiting. The server may be healthy and the caller paused.

"The request timed out, so it did not happen." It may have happened, and it may be about to.

"We set a 500 ms timeout, so calls take at most 500 ms." That holds only if the limit covers the lookup, the connection, every address, all attempts, and the body. A read timeout restarts with each byte.

"When the client times out, the query stops." It stops if someone delivers a cancellation and the server honors it, or if the server has a limit of its own.

"Longer timeouts are safer." They reduce false alarms and raise the number of slots that a hang can hold. Safety depends on which of the two is closer to its limit.

"Retries fix timeouts." They fix independent and rare slowness. When the server is overloaded, retries are part of the load.

"TCP will tell us if the other side is gone." It will, after 15 minutes or more with default settings on Linux, and only if data is waiting for an acknowledgment.

"gRPC handles deadlines for us." It carries and propagates them. No deadline exists until a client sets one, and a handler has to stop its own work.

"Timers have to be precise." A timeout that fires 5 percent late has done its job. Systems that need exact timing need another mechanism.

## Design heuristics

Give every remote call a limit, including calls to the same machine. The exception is a stream that should stay open, which needs a limit on silence.

Set one overall deadline where the request enters, and derive the rest from it. In a system with a single hop, the derivation is trivial and the habit is still useful.

Choose the first value from the latency distribution at the caller, then check it against the slots held in a complete hang. When the two disagree, change the design before stretching the number.

Let inner limits expire before outer ones. The exception is work past its point of no return, which gets a limit of its own.

Retry in one layer, within the deadline, with a budget and jitter. Do not retry a write without a key.

Give the database its own statement limit. It is the one limit that still works after everything upstream has failed.

Separate the time to connect from the time to respond. The first depends on distance and the second on work.

Give optional calls a small fixed limit and a fallback that has been tested.

Review limits when payloads, regions, or dependencies change. A number without a recorded reason will be copied to places where it does not fit.

## How senior and staff engineers think about it

An engineer new to the subject asks what value to use. With experience, the question becomes what happens in the second after the timer fires.

They look for the resource that is held during the wait. If it is a thread, a hang stops the service. If it is a few kilobytes of memory, a longer limit may be harmless. They ask how many are in use in the worst case and who else needs them.

They ask where the outcome is recorded. A timeout on a write opens a question, and some durable place has to answer it. If no such place exists, they design it before discussing milliseconds.

They ask for the failure boundary. One slow dependency should cost one feature. When a timeout alone cannot ensure that, they separate the slots, so that calls to the tax service can use 30 of the 200 threads and never the rest.

They read the call graph as a whole. Each team's limit can be defensible while the combination is inverted. They look for the longest path, the loops, and every layer that retries, and they ask who owns the total.

They ask what happens during change. Limits that hold in steady state are crossed by cold caches, new connections, failovers to a distant region, and a slow release of twice the usual payload. They test those moments.

They ask how the system leaves the bad state. A design that recovers only when an operator turns off traffic is incomplete, even if it survives most disturbances.

They also ask whether the added machinery is justified. Three services with short chains may need nothing beyond plain limits in a shared client. Propagation, hedging, and automatic tuning each bring code that runs mainly during incidents, which is when untested code is least welcome. A smaller design that has been rehearsed is often the better one.

## A mental model

Think of a timeout as a promise you make to everyone else who is waiting. By giving up on one answer at a known moment, you keep a place free for the next request. The promise says nothing about the answer you gave up on.

Four checks cover most designs. Name what is held while you wait. Name when the answer stops being useful. Name who tells the worker to stop. Name where you will look to learn what happened. A call that has all four can fail quietly. A call that lacks one of them is where the next incident review will begin.

## What to take away

A network can answer with silence, and silence does not reveal its cause, so every remote call needs a point at which the caller decides. The cost of deciding late is call rate multiplied by the limit, held in threads, connections, or memory. The cost of deciding early is healthy work thrown away and, with retries, extra load at the worst time. A percentile and a slot count together show whether a usable value exists between them. Limits on phases find the fault, and one deadline bounds the total. Passing the remaining time to the next service, and refusing work that is already late, saves the capacity that abandoned requests would have used. Expiry in the caller stops nothing elsewhere unless a cancellation is delivered or the server keeps a limit of its own. The outcome of a write stays open until a key and a durable record settle it. The next time a service stalls with an idle CPU, you can ask which wait has no end, and find it.

## Further Reading

- [Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/) in Google's SRE book explains deadlines, propagation, and how a few hung requests exhaust a server, with worked numbers.
- [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) from the Amazon Builders' Library gives the percentile method and the pitfalls that its engineers met.
- [Using load shedding to avoid overload](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/) shows how a server uses a client's time limit to drop work that nobody will read.
- [The Tail at Scale](https://www.barroso.org/publications/TheTailAtScale.pdf), 2013, introduces hedged and tied requests and shows why rare slowness dominates large fanouts.
- [Metastable Failures in the Wild](https://www.usenix.org/system/files/osdi22-huang-lexiang.pdf), 2022, studies outages that outlive their trigger and measures how timeouts and retries sustain them.
- [Impossibility of Distributed Consensus with One Faulty Process](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf), 1985, is the origin of the argument that slow and dead cannot be told apart without assumptions about time.
- [Hashed and Hierarchical Timing Wheels](https://www.cs.columbia.edu/~nahum/w6998/papers/sosp87-timing-wheels.pdf), 1987, derives the timer structures that kernels and runtimes still use.
- [gRPC deadlines](https://grpc.io/docs/guides/deadlines/) is a short official guide to setting and propagating deadlines and to the server's duty to stop.
- [Envoy timeouts](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) lists every important proxy timer with its default and the symptom that points to it.
- [PostgreSQL client connection defaults](https://www.postgresql.org/docs/current/runtime-config-client.html) defines the statement, lock, transaction, and idle limits and how they interact.
- [Linux IP sysctl](https://docs.kernel.org/networking/ip-sysctl.html) documents the retransmission settings behind the longest waits in this article.
- [One Size Fits None](https://www.usenix.org/system/files/nsdi25-lu.pdf), 2025, tests how six distributed systems react to slow faults and argues against static limits.
