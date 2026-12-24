---
title: "Long Polling in Production"
description: "Follow one HTTP request that waits for news, from the client's cursor to the server's waiter table, then plan for timeout chains, missed events, and synchronized returns."
date: 2026-12-23T23:55:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, long-polling, http, polling, reliability]
featured: true
draft: false
socialImage:
  src: "/social/long-polling.png"
  alt: "A long poll carrying a cursor from a client through a proxy to a server that holds the request until an event arrives"
  width: 1200
  height: 630
---

A chain of shops has 100,000 label printers. Each one sits behind the shop's firewall and needs to know when head office has a label for it to print, which happens about once a minute. The printer can open outbound HTTPS connections, and nothing outside can connect to the printer. Long polling fits this shape: the printer sends an ordinary HTTP request, and the server waits to answer until it has a job or until a time limit passes. The printer handles the answer and asks again. The idea takes one sentence, and it still carries production traffic in message queues, service discovery, build runners, and chat protocols. The engineering is in what happens while the request waits and in the short interval when no request is waiting. This article follows both, and shows how to choose the time limit, the cursor, and the capacity that keep the loop correct.

## A request that usually finds nothing

HTTP gives the server no way to start a conversation. A server that learns something new has to wait until the client asks. The simplest client asks on a timer, which is called short polling. Every few seconds the printer requests its pending jobs, and the server answers at once with a list that is usually empty.

This design has strengths that are easy to undervalue. Each request is brief and independent. Any server can answer it. A failed request is repaired by the next one. Ordinary load balancers, logs, and rate limiters understand it without special configuration. For a few hundred clients that can tolerate ten seconds of delay, it may be the whole solution.

The trouble comes from one number that controls two things. If the client asks every P seconds, a job that appears at a random moment waits P/2 seconds on average before anyone asks for it. The fleet of N clients sends N/P requests per second whether or not there is work. Cutting the delay in half doubles the traffic, and the extra traffic is almost entirely empty answers.

Put numbers on the printers. Assume an empty exchange costs about 1,000 bytes of request headers, 200 bytes of response headers, and 0.2 ms of server CPU for decryption, parsing, authentication, and a lookup. These are planning assumptions to replace with measurements, and so are the inputs to every calculation below.

<div class="table-scroll" role="region" aria-label="Cost of empty polls for 100,000 quiet clients" tabindex="0">

| Strategy for 100,000 quiet clients | Requests per second | Header traffic | CPU for empty exchanges | Average added delay for a new job |
| --- | --- | --- | --- | --- |
| Short poll every 1 s | 100,000 | 120 MB/s | 20 cores | 0.5 s |
| Short poll every 5 s | 20,000 | 24 MB/s | 4 cores | 2.5 s |
| Long poll held for 25 s | 4,000 | 4.8 MB/s | 0.8 cores | About one network transit |

</div>

At one job per printer per minute, the fleet receives about 1,667 jobs per second. Polling every second sends 100,000 requests to find them, so more than 98 percent of the answers are empty. The last row of the table is the reason long polling exists. It breaks the link between the delay and the request rate, because the server decides when to answer.

## Let the request wait

A long poll is a normal request whose response is deferred. RFC 6202, published in April 2011, describes the cycle in four steps: the client sends a request, the server defers its response until an update is available or a timeout has occurred, the server sends a complete response, and the client sends a new request. [RFC 6202](https://www.rfc-editor.org/rfc/rfc6202.html)

The printer includes its position in the list of jobs it has already seen, called a cursor:

```http
GET /shops/s1/jobs?after=1041 HTTP/1.1
Host: print.example
Accept: application/json
Authorization: Bearer ...
```

If job 1042 already exists, the server answers immediately. If nothing is newer than 1041, the server parks the request. Eleven seconds later a job arrives, and the server completes the response:

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"events":[{"seq":1042,"type":"label","sku":"A-7731"}],"next":1042}
```

If nothing arrives before the server's limit, it answers anyway with an empty list and a cursor. APIs differ on how to say "nothing happened." Some return `200` with an empty list, some return `204 No Content`, and some return `304 Not Modified`. RFC 6202 recommends `200` with a body that states what occurred. A body has one practical advantage, since it can carry an updated cursor. A `204` or `304` response has no body, so any new position has to travel in a header.

The empty answer is part of the protocol. It tells the client that the path still works, it gives the server a regular chance to refuse, redirect, or slow the client, and it ends the request before an intermediary gives up on it.

<figure>
  <a href="/images/field-notes/long-polling/poll-timelines-en.svg" title="View full size"><img src="/images/field-notes/long-polling/poll-timelines-en.svg" width="640" height="980" loading="lazy" decoding="async" alt="Top: two timelines over 45 seconds. Short polling every five seconds sends ten requests, and two events wait until the next poll. Long polling holds each request and answers when an event arrives or when the 25 second limit passes. Bottom: a magnified gap between two long polls. The response travels to the client, the client processes it, and the next request travels back. Event 1043 arrives during those 90 milliseconds, when no request is waiting. Without a cursor it is lost, and with after=1042 the next poll returns it at once." /></a>
  <figcaption>Figure 1. Short polling pays for every check. Long polling pays for each event or timeout, and leaves a short gap after every response in which no request is waiting.</figcaption>
</figure>

### How many requests a long poll saves

The saving depends on how often events arrive. If a client's events arrive at random with an average rate of λ per second and the server holds each poll for at most T seconds, the average poll lasts (1 − e^(−λT)) / λ seconds. For a printer with one job per minute and a 25 second limit, that is about 20.4 seconds. The fleet then sends about 4,900 requests per second, and about 34 percent of them return a job.

The formula has two useful extremes. When events are rare, the rate per client approaches one request every T seconds. When events are frequent, every event ends a poll and the rate approaches one request per event. A client that receives 20 events per second would send up to 20 requests per second, which is worse than polling once a second. RFC 6202 describes the natural brake on this. When messages queue while no request is waiting, the server delivers them together in the next response. Servers that expect bursts make this deliberate by waiting a few tens of milliseconds after the first event to collect others, which trades a small delay for fewer round trips.

### How late an event can be

A waiting request receives an event after one network transit. The bad case is an event that occurs just after a response has left. It has to wait for that response to reach the client, for the next request to reach the server, and for the new response to travel back. RFC 6202 puts this maximum at more than three network transits. With 40 ms each way, the typical delay is 40 ms and the unlucky one is above 120 ms, plus processing time on both sides. Packet loss adds to both figures.

## What the server holds while it waits

A parked request looks idle, and it still occupies something. What it occupies decides whether one machine can hold two hundred of them or two hundred thousand.

### One thread per request

The oldest server model assigns a thread or process to each request until the response is finished. For ordinary requests that take 20 ms, a pool of 200 threads can serve 10,000 requests per second. Long polls change the arithmetic. If each one waits 25 seconds, the same pool completes 8 per second. Apache Tomcat's HTTP connector defaults to 200 request threads, so 200 quiet printers would occupy every one of them, and the next request of any kind would wait. [Tomcat HTTP connector](https://tomcat.apache.org/tomcat-10.1-doc/config/http.html)

The general rule is Little's law: the number of requests in progress equals the arrival rate multiplied by the time each one stays. Four thousand polls per second held for 25 seconds means 100,000 in progress. Giving each an operating system thread with a 1 MiB stack would reserve about 98 GiB of address space, and the scheduler would have 100,000 threads to track. Facebook described this problem when it launched Chat in 2008. The browser made a request that did not return until the server had data, and the post explains that an Apache process would sit for about a minute per quiet user, time that could have served some 60 ordinary page requests. The team wrote the holding component as an `epoll` driven server in Erlang. [Facebook Chat](https://engineering.fb.com/2008/05/13/web/facebook-chat/)

### A readiness loop and a table of waiters

The alternative separates the connection from the thread. Sockets are set to nonblocking mode, and a small number of threads ask the kernel which of them have something to do, using `epoll` on Linux or `kqueue` on the BSD family and macOS. A quiet socket costs memory and no thread. [Linux epoll(7)](https://man7.org/linux/man-pages/man7/epoll.7.html)

When a poll arrives and finds nothing new, the handler records a small entry in a table of waiters, keyed by what the client is interested in, and returns control to the loop. The entry holds a way to complete the response, the client's cursor, and a deadline. Three things can remove it: an event for its key, its deadline, or the client's departure. Whichever comes first has to cancel the other two, or the server leaks timers and subscriptions a little at a time.

The mechanism has different names in different runtimes. A Node.js handler returns and finishes the response later. The Java Servlet specification has asynchronous processing, where `startAsync` lets the container thread go back to its pool. Go gives each request a goroutine that blocks in ordinary code while the runtime parks it, and a goroutine's stack can be as small as 2 KiB in the current runtime. Rust servers on Tokio store the suspended handler as a compact state machine. In each case the thread is released and the state is kept. [Jakarta Servlet 6.0](https://jakarta.ee/specifications/servlet/6.0/jakarta-servlet-spec-6.0) · [Go stack source](https://github.com/golang/go/blob/master/src/runtime/stack.go)

<figure>
  <a href="/images/field-notes/long-polling/server-waiters-en.svg" title="View full size"><img src="/images/field-notes/long-polling/server-waiters-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Top: a pool of 200 threads, each blocked by one held poll, and request 201 waiting in a queue. Bottom: an event loop watches many quiet sockets through epoll or kqueue. Parked polls live in a waiter table keyed by shop, each with a cursor and a deadline. Three triggers remove a waiter: an event wakes every waiter on its key, a deadline sends an empty answer, and a client disconnect frees the entry without an answer." /></a>
  <figcaption>Figure 2. A blocking pool spends a thread on every quiet client. An event loop spends a table entry, and each entry leaves by exactly one of three exits.</figcaption>
</figure>

### Register first, then read

The most common bug in a hand written long poll sits between two harmless looking lines. The handler checks the event log, finds nothing, and then registers as a waiter. An event that lands between the check and the registration wakes nobody, and the client waits the full 25 seconds for something that already exists. This is the lost wakeup that condition variables were designed to prevent.

The fix is to register before reading. If an event lands during the read, the notification is remembered, and the handler reads again instead of going to sleep. This Node.js handler shows the order:

```js
async function poll(req, res) {
  const { shop, cursor } = parsePoll(req);
  let after = cursor;
  const gone = new AbortController();
  res.on("close", () => gone.abort());
  const deadline = Date.now() + 20_000 + Math.random() * 10_000;

  let wake = () => {};
  let pending = false;
  const remove = waiters.add(shop, () => { pending = true; wake(); });
  try {
    while (!gone.signal.aborted) {
      pending = false;
      const batch = await eventLog.readAfter(shop, after, MAX_BATCH);
      if (batch.expired) return send(res, 410, { reason: "cursor expired" });
      const left = deadline - Date.now();
      if (batch.items.length > 0 || left <= 0) {
        return send(res, 200, { events: batch.items, next: batch.next });
      }
      after = batch.next;
      if (pending || gone.signal.aborted) continue;
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, left);
        wake = () => { clearTimeout(timer); resolve(); };
        gone.signal.addEventListener("abort", wake, { once: true });
      });
    }
  } finally {
    remove();
  }
}
```

The notification carries no data. It only says that the log is worth reading again, so a lost or repeated notification cannot corrupt what the client receives, and ten notifications during one read collapse into one more read. The log remains the single source of truth. The `finally` block removes the waiter on every exit, including the one where the client has gone.

### Noticing that the client left

A shop closes, the printer is unplugged, and the server still holds a request for it. If the connection is closed cleanly, the server's runtime reports it: the `close` event in Node.js, or a cancelled `Request.Context()` in Go when the connection closes or an HTTP/2 stream is cancelled. The handler has to listen for that signal and act on it. [Go net/http](https://pkg.go.dev/net/http#Request.Context)

A connection can also vanish silently when power fails or a network address translation (NAT) device forgets the mapping. No packet says so. Long polling limits the damage by design. The server's own deadline arrives within 30 seconds, it writes an answer, and the entry leaves the table. The write then fails or goes unacknowledged, and TCP cleans up later. An idle WebSocket needs a separate heartbeat to get the same bound.

## The gap between two polls

After each response, a client has no request waiting until its next one arrives. For the printers, 40 ms for the response, 10 ms of processing, and 40 ms for the next request leave a gap of 90 ms in a cycle of about 20.5 seconds. That is 0.44 percent of the time, and it is easy to dismiss. Across the fleet, about 7 jobs per second land in somebody's gap, or roughly 630,000 a day. A server that delivers only to waiting requests drops all of them.

A cursor closes the gap. The server keeps recent events in a log, each with a position, and every poll names the last position the client has handled. An event that arrives in the gap is found by the first read of the next poll, which returns at once. The waiting request becomes an optimization on top of a query that is already correct. If the wait were removed, the client would still receive every event, only later.

### What makes a good cursor

A cursor has to follow the order in which events become visible. Timestamps are a weak choice, because two events can share one, clocks on different servers disagree, and clocks can step backward. A database sequence has a subtler flaw. Two transactions take numbers 100 and 101, and 101 commits first. A poll reads up to 101 and moves on. Then 100 commits behind the cursor and is never delivered. Assign the position in commit order, for example from a log with one writer per key, or hold back reads until every lower number has committed or aborted.

Treat the value as opaque to clients. That leaves the server free to encode a partition, an offset, and an epoch in it, and to change the encoding later. The epoch matters when a log is rebuilt or restored from a backup. Consul's documentation tells clients to check for this case directly: if the returned index is lower than the previous one, reset it to 0, or the client may miss updates for an unbounded time. [Consul blocking queries](https://developer.hashicorp.com/consul/api-docs/features/blocking)

### Quiet clients need a moving cursor too

Suppose the log keeps the last 1,000 events for all shops together. One printer receives nothing all morning, so its cursor stays at an old position while other shops push the log forward. When its next poll arrives, its position has been discarded, and it looks far behind even though it has missed nothing.

This happened in practice with version 2 of the etcd API, where a watch was a long poll with a `waitIndex` and the server kept the most recent 1,000 events across all keys. Its documentation advises resuming from the store's current index instead of the index of the last change to the key, because the older value could already be cleared. Kubernetes addresses the same problem in its watch protocol with a `BOOKMARK` event that carries only a newer `resourceVersion`. In a long poll, the empty answer does this job for free, provided that it returns the position the server scanned up to. [etcd v2 API](https://etcd.io/docs/v2.3/api/) · [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/#efficient-detection-of-changes)

### Duplicates, order, and acknowledgment

The client's loop has to decide when to move its cursor:

```js
let cursor = await loadSnapshot();
let failures = 0;
while (!stopped.aborted) {
  try {
    const res = await fetch(`/shops/s1/jobs?after=${cursor}`, {
      signal: AbortSignal.any([stopped, AbortSignal.timeout(75_000)]),
    });
    if (res.status === 410) { cursor = await loadSnapshot(); continue; }
    if (!res.ok) throw new Error(`poll failed with ${res.status}`);
    const { events, next } = await res.json();
    for (const event of events) await applyOnce(event);
    cursor = next;
    failures = 0;
  } catch {
    const cap = Math.min(30_000, 500 * 2 ** failures++);
    await sleep(Math.random() * cap);
  }
}
```

Moving the cursor after the work means a crash between the two repeats the work, so delivery is at least once and `applyOnce` has to recognize an event it has already handled. Moving it first would turn the same crash into a lost job. With one request in flight at a time, order is preserved. A client that opens a second poll before the first returns, perhaps after a timeout it judged too early, can receive answers out of order and should ignore any response whose range it has already passed.

A second kind of long poll gives each item to exactly one client, as a job queue does. There the server cannot treat "response sent" as "job received," because the response may have been written to a dead connection. Telegram's Bot API uses the cursor itself as the acknowledgment: an update is confirmed when the client calls `getUpdates` with an `offset` above its ID. Amazon SQS hides a received message for a visibility timeout and shows it again unless the consumer deletes it. Either way, a job is finished only when a later request says so. [Telegram getUpdates](https://core.telegram.org/bots/api#getupdates) · [SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)

## The timeout chain

To every device between the client and the server, a held poll looks like a backend that has stopped responding. Each device has a limit on how long it will tolerate that.

<div class="table-scroll" role="region" aria-label="Documented timeouts that end a held poll" tabindex="0">

| Hop | Documented default | What a held poll sees |
| --- | --- | --- |
| Envoy route timeout | 15 seconds for the whole response | `504` after 15 seconds, before a 25 second hold can finish |
| Amazon API Gateway REST integration | 29 seconds, which can be raised for Regional and private APIs since June 2024 | The gateway gives up on the integration |
| Heroku router | 30 seconds to the first byte, fixed | An H12 error page, while the application keeps working on the request |
| NGINX `proxy_read_timeout` | 60 seconds between two reads | A failed attempt, which may be passed to the next upstream |
| AWS Application Load Balancer | 60 second idle timeout | `504` when the target stays silent |
| Cloudflare proxy read timeout | 125 seconds waiting on the origin | Error `524` |

</div>

Sources: [Envoy timeouts](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) · [API Gateway announcement](https://aws.amazon.com/about-aws/whats-new/2024/06/amazon-api-gateway-integration-timeout-limit-29-seconds/) · [Heroku](https://devcenter.heroku.com/articles/request-timeout) · [NGINX](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout) · [AWS ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-load-balancer-attributes.html) · [Cloudflare 524](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/)

The rule that follows is an ordering. The server's hold has to be shorter than every intermediary's limit, and the client's own timeout has to be longer than all of them. When the ordering is right, the server always speaks first, every quiet cycle ends with a normal `200`, and an error means that something is wrong. RFC 6202 reports that holds of up to 120 seconds had worked in experiments and calls 30 seconds a safer value. A hold drawn at random between 20 and 30 seconds, proxies set to 60, and a client limit of 75 leave room for a slow network and a late timer at each step.

<figure>
  <a href="/images/field-notes/long-polling/timeout-chain-en.svg" title="View full size"><img src="/images/field-notes/long-polling/timeout-chain-en.svg" width="640" height="960" loading="lazy" decoding="async" alt="Top: horizontal bars for a healthy budget. The server hold ends between 20 and 30 seconds, the proxy limit is 60 seconds, and the client limit is 75 seconds, so the server answers first. Middle: a broken budget in which a proxy limit of 15 seconds ends every quiet poll with a 504 and raises the quiet request rate from 4,000 to about 6,700 per second. Bottom: 100,000 clients returning after a broadcast, as one spike within 200 milliseconds or spread across 5 seconds at 20,000 per second." /></a>
  <figcaption>Figure 3. The shortest timer decides who answers. Keep the server's hold as the shortest, and spread out the moment at which clients return.</figcaption>
</figure>

The failure is easy to misread when the ordering is wrong. Suppose a new route goes through Envoy with its default 15 second limit while the server holds for 25. Busy clients see no change, because events answer their polls early. Quiet clients get a `504` every 15 seconds. Their request rate rises from 4,000 to about 6,700 per second, the error rate on the dashboard jumps, and clients that back off after errors now spend seconds with no poll waiting. The server's logs may show nothing except clients that disconnected.

NGINX has a sharper version of this trap. Its `proxy_next_upstream` setting defaults to retrying on `error` and `timeout`, so a poll that outlives the read timeout can be sent to a second server, and then a third, while the client is still waiting on the first attempt. One quiet client then occupies several backends in turn. Hold times below the read timeout avoid it, and turning off the retry for the polling route removes it. [NGINX retry rules](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_next_upstream)

Idle connection reuse needs the opposite ordering. Between polls the connection is idle for a moment, and if the server closes it just as the next request leaves, the client sees a reset. AWS recommends an application idle timeout longer than the load balancer's. The [keep alive field note](/field-notes/keep-alive-reuse-probes-and-timeouts/) covers that race.

## Caches, connections, and HTTP versions

### Keep responses out of caches

A poll is a GET, and caches are built to answer GETs. RFC 9110 lists `204` and `410` among the responses that a cache may store by heuristic when no explicit rule is given. A cached "nothing happened" would answer later polls instantly, and the client would spin in a tight loop without ever reaching the server. A cached `410` would trap a client in repeated resets. Send `Cache-Control: no-store` on every response, including the errors. RFC 6202 recommended `no-cache`, which permits storage and requires revalidation. `no-store` states the intent more directly. [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-204-no-content)

There is one deliberate exception. When thousands of clients watch the same public resource with the same cursor, their requests are identical, and a cache is allowed to collapse them into a single request to the origin. That can turn an edge cache into a fanout layer, provided that each cursor value has one permanent answer. Whether a particular content delivery network collapses requests that wait for 25 seconds has to be tested. [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html#name-constructing-responses-from)

### Connections on HTTP/1.1

An HTTP/1.1 connection carries one exchange at a time, so a held poll owns its connection until it ends. Browsers commonly open six connections to a host. A page that long polls has five left, and six open tabs that each poll the same host leave none for anything else. RFC 6202 advises a single long poll shared across tabs, which browser applications arrange today with a shared worker or by electing one tab. [MDN connection management](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Connection_management_in_HTTP_1.x)

The same scarcity appears between a proxy and its backends. Every held poll needs its own upstream connection, so a proxy that pools a few dozen connections will starve ordinary requests. A proxy that opens a connection per poll can run out of local ports toward one backend address. The usual Linux range holds about 28,000 of them, as the [ports field note](/field-notes/ports-sockets-connections-and-capacity/) explains. More backend addresses, or HTTP/2 on that hop, raises the ceiling.

### What HTTP/2 and HTTP/3 change

HTTP/2 turns a held poll into one open stream on a shared connection. The six connection limit stops mattering, and RFC 9113 recommends that servers allow at least 100 concurrent streams. Header compression helps polling more than most traffic, since each request repeats the headers of the one before, and after the first request most of them shrink to short references into a table. Cancellation is cleaner as well. On HTTP/1.1 a client abandons a poll by closing the connection, and on HTTP/2 it resets one stream and keeps the rest. [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html)

HTTP/3 carries each stream over QUIC, where a lost packet delays only the streams whose data it held, and a connection can survive a change of network address. A phone that moves from a wireless network to cellular may keep its poll. The client still needs its cursor for the times when it does not. Each hop negotiates its own version, so an edge can speak HTTP/3 to the client and hold one HTTP/1.1 connection per poll to the origin. [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html)

## Failure scenarios

### Everyone comes back at once

Head office sends a price change to every shop. The server answers 100,000 polls in the same instant, and every printer immediately asks again. If they return within 200 ms, the service faces a burst equal to 500,000 requests per second, each with authentication and a log read. A server restart produces a similar wave, with new TLS handshakes added.

The burst also leaves an echo. All of those new polls started together, so with a fixed 25 second hold they expire together, return together, and repeat the spike every 25 seconds until something breaks the rhythm. Random hold times break it. Consul applies this on the server, adding up to one sixteenth of the requested wait so that concurrent requests do not wake at the same moment.

For broadcasts, the response can carry a suggested delay before the next poll, chosen at random by the server. Spreading 100,000 returns over 5 seconds brings the average to 20,000 per second. The cost is that a second event in that window waits up to 5 seconds for its recipient. After failures, clients use exponential backoff with full jitter, as the client loop above does. Jitter without a growing cap still lets a large fleet overwhelm a service that has only just restarted. [AWS on backoff and jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)

### A cursor older than the history

A printer is switched off for a week, comes back, and asks for everything after 1041. The log keeps ten minutes. Starting from the oldest retained event would hide the missing week. The server should say that the position is gone and let the client start over from a snapshot.

Kubernetes defines this exchange precisely. A watch from a `resourceVersion` that is no longer retained receives `410 Gone`, and the client clears its cache, lists the current state, and watches from the version in that list. With etcd 3, clusters keep five minutes of changes by default. Matrix, an open chat protocol whose clients long poll `/sync`, takes a softer line. If too much has happened, the server returns only the newest messages, marks the timeline as limited, and gives a token that lets the client fetch the missing part later. The first approach suits state, where only the present matters. The second suits history, where the user may scroll back. [Matrix syncing](https://spec.matrix.org/latest/client-server-api/#syncing)

Resets deserve a limit of their own. An outage longer than the log's retention sends every client to the snapshot path together, and that path is usually the most expensive query in the system.

### A hot key turns waiting into spinning

When a watched value changes many times per second, every poll returns immediately and the loop runs at full speed on both sides. Consul's documentation warns that this tends to happen during an incident, when the cluster is least able to absorb it. It advises against sleeping in every iteration, since that delays the normal case, and recommends a token bucket in the client: a couple of quick iterations are free, and sustained churn slows the loop to something like one request every 15 seconds. The server can enforce the same limit by delaying the answer, so that one misbehaving client cannot set the pace.

The same loop appears when a server returns early for the wrong reason. A handler that treats a zero cursor as "answer now" or a proxy that serves a cached empty result produces thousands of polls per minute from a client with nothing to do. A floor on the client side, such as no more than two empty answers per second, contains bugs like this on the day they ship.

### Overload and deploys

Held requests hide load. A server with 50,000 parked polls uses almost no CPU, so a balancer that places requests by CPU will send it more. Balance on requests in progress, and cap the waiters per process and per customer. At the cap, answer immediately with an empty result and a suggested delay, which degrades the client to short polling. Rejecting with `503` and `Retry-After` is the stronger measure for when even that costs too much.

Deploys are easier here than for most long lived connections. A server that is shutting down stops accepting new polls, answers the held ones early with an empty result and a small random delay, and closes each connection after its response. Clients return through the load balancer to another instance with the same cursor. A process can empty itself within one hold period, which should fit inside the orchestrator's grace period. Kubernetes allows 30 seconds by default. [Kubernetes pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)

## From one process to a global service

### One process

A single process keeps the log and the table of waiters in memory. A publisher appends an event and wakes the waiters for that key. Everything the handler needs is local, and this serves tens of thousands of quiet clients on ordinary hardware. A restart loses the log, which means that every client's cursor is invalid afterward.

### Several nodes

With several nodes, a printer's poll waits on node A while its job arrives through node B. Something has to carry the news across, and something durable has to hold the events.

Keep these two jobs separate. Events go to a shared log or table. A lightweight publish and subscribe channel carries a hint that a key has changed, and the node holding the poll reads the log when it hears the hint. Because the hint has no payload, losing one costs delay and no data: the poll's deadline passes, the client returns, and the first read finds the event. A slow background check of the log for keys with waiters shortens even that delay. This is why a channel that drops messages, such as Redis Pub/Sub, is acceptable here and would be a poor place to put the events themselves.

GitLab's runner fleet works this way. A runner asks for a job and sends the token from its last answer. GitLab Workhorse, the proxy in front of the Rails application, subscribes to a Redis channel for that runner's key and holds the request, up to a configured time that the documentation's examples set to 50 seconds. When a job is created, a background task changes the token, Workhorse releases the request, and the request then reaches Rails, which runs the query that assigns the job. The expensive application is contacted when there is a reason to contact it. [GitLab long polling](https://docs.gitlab.com/ci/runners/long_polling/)

<figure>
  <a href="/images/field-notes/long-polling/scale-out-en.svg" title="View full size"><img src="/images/field-notes/long-polling/scale-out-en.svg" width="640" height="990" loading="lazy" decoding="async" alt="Clients reach any of three stateless poll nodes through a load balancer. Each node keeps a local waiter table. A publisher first appends an event to a retained log and then sends a wake hint over a publish and subscribe channel. The node holding the poll reads the log after its cursor and answers. Below, two outcomes for a returning cursor: inside the retained window the node replays from the log, and outside it the node returns 410 and the client loads a snapshot. A note says that a lost hint costs only delay." /></a>
  <figcaption>Figure 4. The log holds events and the channel carries hints. Any node can answer any client, because the cursor travels with the request.</figcaption>
</figure>

### Sessions or cursors

Where the position lives decides how a fleet can be balanced. In the design above it travels in the request, so any node can answer any poll. Engine.IO, the transport layer under Socket.IO, makes the other choice. The server creates a session, the client sends its `sid` with every request, and undelivered packets wait in the memory of the process that owns the session. A poll that reaches a different process gets a `400`. Socket.IO deployments with several servers therefore need session affinity at the load balancer whenever long polling is enabled, and ASP.NET Core SignalR has the same requirement in most setups. In exchange, sessions can emulate a two way connection with ordered delivery. The price is that losing a process loses its sessions. [Engine.IO protocol](https://socket.io/docs/v4/engine-io-protocol/) · [Socket.IO on several nodes](https://socket.io/docs/v4/using-multiple-nodes/) · [SignalR scaling](https://learn.microsoft.com/en-us/aspnet/core/signalr/scale)

### Large fleets and several regions

As the fleet grows, hints become the bottleneck. If every node hears every hint, 50 nodes and 1,667 jobs per second mean more than 83,000 hint deliveries per second, nearly all of them for keys that nobody on that node is waiting for. Nodes should subscribe only to keys they hold, or requests should be routed by key so that one group of nodes owns each partition. Temporal's matching service takes the second route. Workers poll a task queue, the queue is split into partitions, four by default, and a poll that lands on an empty partition is forwarded toward a parent partition where work may be waiting. [Temporal matching service](https://github.com/temporalio/temporal/blob/main/docs/architecture/matching-service.md)

Across regions, a client polls a nearby region that holds a replica of the log. Replication lag adds to delivery time and nothing else changes, until a failover sends a client to a region that has not yet received its latest events. The cursor is then ahead of the log. A server that waits for something newer would stay silent through events the client needs, so it should recognize a position beyond its own end and either wait for replication to catch up or force a reset.

## Capacity and what to watch

<div class="table-scroll" role="region" aria-label="Capacity estimates for a long polling fleet" tabindex="0">

| Budget | Example calculation | What to measure |
| --- | --- | --- |
| Held requests | 4,000 polls/s × 25 s = 100,000 | Requests in progress per node, and the limit set for them |
| Memory for waiting | 100,000 × 20 KiB ≈ 1.9 GiB | Resident memory per held poll, including TLS and socket buffers |
| Steady request rate | 100,000 ÷ 20.4 s ≈ 4,900 polls/s | Polls by outcome: events, empty, expired cursor, error, client gone |
| Return after a broadcast | 100,000 in 0.2 s = 500,000/s, or 20,000/s over 5 s | Peak arrivals in 100 ms buckets, since averages per minute hide the spike |
| Log retention | 1,667 events/s × 600 s × 500 B ≈ 500 MB | Age of the oldest event, and resets caused by expired cursors |

</div>

The 20 KiB figure is a placeholder. Park 10,000 real polls through the real TLS terminator, divide the growth in memory by 10,000, and use that. File descriptors need one per connection at the server and two at a proxy, one for each side. Leave enough headroom for the remaining nodes to take over the polls of a lost one, including the burst when they arrive.

Ordinary latency charts mislead on a polling route. The median response takes many seconds when nothing is happening, and it falls when traffic rises. Exclude polling routes from general latency alerts, and measure the delay from an event's commit to the write of the response that carries it.

The distribution of hold times is the most informative single chart. A healthy quiet fleet shows a cluster at the configured limit and a spread of shorter times from real events. A sharp cluster at 15 or 60 seconds means that some proxy is answering first. A cluster near zero means that clients are spinning. The share of polls that return events shows whether the design still suits the traffic. If nearly every poll returns something, the clients have become a stream, and a streaming transport would cost less. Track `504` responses from the edge separately, because the application never sees them, and keep one synthetic client polling through the public path.

## How production systems use it

Several systems expose long polling under other names. Their choices line up well enough to compare.

<div class="table-scroll" role="region" aria-label="Long polling in production systems" tabindex="0">

| System | Client's position | Longest wait | When history is gone |
| --- | --- | --- | --- |
| Amazon SQS `ReceiveMessage` | None. The queue tracks delivery. | 20 seconds | Messages expire with the queue's retention |
| Consul blocking queries | `index` from the last answer | 5 minutes by default, 10 at most, plus jitter | Every answer is the full current result |
| Kafka consumer fetch | Offset per partition | 500 ms by default | The consumer's offset reset policy applies |
| Telegram `getUpdates` | `offset`, which also acknowledges | Set by the client's `timeout` | Updates are kept for at most 24 hours |
| Matrix `/sync` | `since` token | Set by the client's `timeout` | A limited timeline and a token for the gap |

</div>

SQS shows the economics. By default, `ReceiveMessage` checks a sample of the servers that store the queue and returns immediately, so it can come back empty while messages exist elsewhere. Setting `WaitTimeSeconds` above zero makes the call query all servers and wait up to 20 seconds for a message. AWS presents this as a way to lower cost, because every call is billed as a request, including the empty ones. The arithmetic is simple: one idle consumer that polls once a second makes 86,400 calls a day, and with 20 second waits it makes 4,320. AWS notes that an empty answer can still occur in rare cases while messages exist, so one empty response is weak evidence that a queue is drained. The documentation also warns that the HTTP client's timeout has to exceed the wait, which is the timeout chain again. [SQS polling](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-short-and-long-polling.html) · [SQS pricing](https://aws.amazon.com/sqs/pricing/)

Consul shows long polling over state. A client watching the healthy instances of a service passes the last `X-Consul-Index` and receives the full current list when something has changed. Intermediate changes are merged, which suits configuration and discovery, where only the latest value matters. The documentation is candid that a return does not guarantee a change, since an unrelated write or the timeout can also end the wait. Clients compare the result with what they have before acting. The general lesson is to define an answer as "look again," so that waking someone too often is harmless.

Kafka uses the same pattern beneath a consumer API that feels like a stream. Its design documentation explains the choice to have consumers pull: a slow consumer falls behind and catches up, where a pushing broker could overwhelm it. The weakness of pulling is a busy loop on an empty partition, and the fetch request solves it with a long poll. The broker waits until at least `fetch.min.bytes` are available or `fetch.max.wait.ms` passes. Raising the first setting trades delay for larger batches. The unit of waiting here is bytes, a useful idea for any poll where events are small and frequent. [Kafka design](https://kafka.apache.org/39/design/design/) · [Kafka consumer settings](https://kafka.apache.org/39/generated/consumer_config.html)

Temporal applies it to work distribution. Its documentation lists the benefits of having workers poll task queues: a worker asks only when it has spare capacity, tasks wait safely if a worker dies, and workers need no open inbound ports. The printers have the same reasons. Pull is a form of flow control, and the long wait removes its usual penalty in latency. [Temporal task queues](https://docs.temporal.io/task-queue)

GitLab documents a cost that is easy to overlook. A single runner process can serve several projects with a limited number of concurrent requests. When long polling is on, a request for a quiet project occupies one of those slots for the full hold, and a job for another project waits behind it. The remedy is at least one slot per registered runner. AWS gives the equivalent advice for SQS, recommending a thread per queue. Any client that waits on several sources through a shared pool has this problem.

## Recent developments

### From long polls to streams inside infrastructure

Systems that began with long polling have moved their busiest internal paths to streams. Version 2 of the etcd API used one long poll per watch, and version 3 multiplexes many watches over one gRPC stream, which its documentation credits with reducing memory and connection overhead. Consul 1.10, released in June 2021, enabled a streaming backend by default for service health. Servers publish change events, and client agents build a local view, which replaces repeated transfers of whole results. The HTTP interface that applications call kept its blocking query semantics. Long polling stayed at the boundary, where simplicity and compatibility matter, and streaming took over where the same two programs exchange many changes. This is established practice. [etcd v3 API](https://etcd.io/docs/v3.5/learning/api/)

### Blocking code became cheap again

Java 21, released in September 2023, made virtual threads a standard feature. A handler can block on a queue in plain sequential code while the runtime takes it off its operating system thread. JDK 24, in March 2025, removed most of the remaining cases where a blocked virtual thread held on to its carrier inside `synchronized` code. For Java teams this removes the main reason to write long polls with callbacks. The memory for each connection remains, and so does the need to limit how many requests wait. [JEP 444](https://openjdk.org/jeps/444) · [JEP 491](https://openjdk.org/jeps/491)

### Serverless pricing changed the arithmetic

A long poll is mostly waiting, so its cost on a serverless platform depends on whether waiting is billed. AWS Lambda's event functions are priced by duration and memory. If each execution environment handles one request at a time, holding 100,000 polls at 128 MB consumes 12,500 gigabyte seconds every second, which would use the monthly free allowance of 400,000 gigabyte seconds in 32 seconds. That design is a poor fit at any price.

Platforms that bill for active CPU change the calculation. Cloudflare Workers charge for CPU time and list no charge for duration. Vercel introduced active CPU pricing in June 2025 and continues to bill for the memory held while requests wait. AWS now offers Lambda Web Functions, whose environments serve many requests at once and are billed for active CPU plus memory over the environment's life. Holding polls becomes plausible on such platforms, and duration limits, concurrency limits, and memory charges still have to be checked for each one. The newer pricing is recent enough that a cost test should come before a commitment. [Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/) · [Vercel active CPU](https://vercel.com/changelog/lower-pricing-with-active-cpu-pricing-for-fluid-compute) · [Lambda Web Functions](https://docs.aws.amazon.com/lambda/latest/dg/web-functions.html)

A second pattern moves the waiting to the provider. When a Lambda function consumes an SQS queue, Lambda runs the long polls and invokes the function once messages exist. Temporal's Serverless Workers, in public preview as of December 2026, take a related approach: when no worker is polling for a task, the service starts one. [Lambda with SQS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-scaling.html) · [Temporal Serverless Workers](https://docs.temporal.io/serverless-workers)

### Poll outcomes as a scaling signal

Someone has to choose how many polls each worker keeps open. Too few leave tasks waiting, and too many crowd the service with empty waits. Temporal made poller autoscaling generally available in October 2026. The service sends feedback, scaling up on backlog and arrival rate and scaling down on poll timeouts, and each worker adjusts its count. It turns the share of empty polls into a control signal. The idea transfers to any fleet of pollers, though the feature itself is new. [Temporal poller autoscaling](https://temporal.io/changelog/poller-autoscaling-ga)

### Newer transports and standards work

Browsers now have a third option. Socket.IO added WebTransport beside polling and WebSocket in version 4.7.0 in June 2023, and MDN lists the browser API as available across current browsers since March 2026. Engine.IO still starts with long polling by default and upgrades when something better works, because a plain HTTP request is the option most likely to get through. [Socket.IO 4.7.0](https://socket.io/docs/v4/changelog/4.7.0) · [MDN WebTransport](https://developer.mozilla.org/en-US/docs/Web/API/WebTransport)

Long polling has never had a standard wire format, and each API invents its own parameters. An individual Internet Draft from November 2026, part of a proposal called Braid, defines a long poll mode for HTTP subscriptions with a version header as the cursor and a held `304` as the empty answer. It gives serverless functions and buffering proxies as the reasons that a mode without open streams is still needed. The draft has no formal standing in the IETF, and should be read as an experiment. [Braid poll and push draft](https://datatracker.ietf.org/doc/draft-toomim-httpbis-braid-poll-and-push/)

These changes alter who holds the waiting request and what the wait costs. The cursor, the timeout ordering, and the return burst work as they did in 2011.

## Comparing the alternatives

<div class="table-scroll" role="region" aria-label="Comparison of approaches for server updates" tabindex="0">

| Approach | Who can send | State while quiet | Passes through ordinary HTTP proxies | Suits |
| --- | --- | --- | --- | --- |
| Short polling | Client asks, server answers | None | Yes | Loose freshness, few clients |
| Long polling | Client asks, server answers late | One held request | Yes, if hold times fit their limits | Sparse events, job pickup, restrictive networks |
| Server-Sent Events | Server streams text | One open response | Yes, unless a proxy buffers the body | Frequent updates to browsers, token output |
| WebSocket | Both sides at any time | One upgraded connection | Needs upgrade support on every hop | Frequent traffic in both directions |
| gRPC streaming | Both sides, typed messages | One HTTP/2 stream | Needs HTTP/2 from end to end | Service to service streams |
| WebTransport | Both sides, streams and datagrams | One HTTP/3 session | Needs UDP and HTTP/3 support | Media, games, mixed reliability |

</div>

<figure>
  <a href="/images/field-notes/long-polling/transport-choice-en.svg" title="View full size"><img src="/images/field-notes/long-polling/transport-choice-en.svg" width="640" height="990" loading="lazy" decoding="async" alt="Five rows compare short polling, long polling, Server-Sent Events, WebSocket, and gRPC streaming or WebTransport by direction of data, the shape of the exchange on the wire, and best fit. Below, a rule of thumb by event rate per client: under about one event every few seconds long polling is a good default, between that and many events per second a server stream costs less, and frequent traffic from the client calls for a bidirectional channel." /></a>
  <figcaption>Figure 5. Moving down the list, each option keeps more state on the connection and asks more of the network in return for cheaper messages.</figcaption>
</figure>

The clearest dividing line is the cost per event. Long polling pays a full request and response for each batch. Server-Sent Events pay a few bytes of framing, because the response never ends. At one event per minute the difference is invisible. At ten events per second a stream is far cheaper. An output such as text generated by a language model, which arrives as dozens of small pieces per second, belongs on a stream. The [Server-Sent Events field note](/field-notes/server-sent-events/) covers that case.

The second line is the network. A streaming response depends on every proxy forwarding bytes as they arrive. A proxy that collects a whole response before passing it on breaks the stream and leaves long polling unharmed, because each answer is complete. RFC 6202 made this observation in 2011. The third line is client traffic. If the client sends often, the [WebSocket field note](/field-notes/websocket/) describes the channel built for it.

## Tradeoffs

Hold time trades request volume against the risk of hitting a limit on the path. Doubling it from 25 to 50 seconds halves the idle requests, from 4,000 to 2,000 per second, and brings the hold within reach of a 60 second proxy limit. Beyond that the savings shrink in absolute terms while dead clients stay in the table longer.

Batching trades latency for efficiency. Waiting 50 ms after the first event adds up to 50 ms and can collapse a burst of 20 events into one response. For a price change that is a clear gain, and for a typing indicator it may not be.

Returning full state trades bandwidth for simplicity. Consul's approach needs no event history and cannot leave a client with a partial view. It resends the whole result for a small change, which hurts when the result is large and changes often. Returning events is compact and requires a retained log, a reset path, and duplicate handling.

Long polling is preferable when events are sparse, when the client controls its own pace, or when the network in between is unknown. Short polling is simpler when delay hardly matters. A stream is the better choice when events are frequent and the path is under your control. Many products use two: a stream when it works and long polling when it does not.

## Common misconceptions

"Long polling is obsolete." It lost its role as the main way to push to browsers. It remains the documented consumption model of SQS, Consul, Kafka, and Temporal, all of which are in active use.

"Long polling delivers events in real time, so nothing is missed." Delivery is prompt only while a request waits. Completeness comes from the cursor and the log behind it.

"Every waiting client needs a thread." It needs a connection and a small amount of memory. Whether it also needs a thread depends on the server's design.

"A longer hold is always more efficient." Past the shortest timeout on the path it produces only errors, and the reduction in requests is already small by then.

"An empty response means there is nothing to read." It means nothing was found before the deadline. SQS says so explicitly, and a replica that lags behind has the same effect.

"HTTP/2 makes long polling free." It removes the browser's connection limit and most of the header cost. The server still holds a request, a timer, and a subscription for each client.

## Design heuristics

Make the endpoint correct with a wait of zero. If a client that never waits still receives every event in order, the hold is only an optimization and can be shortened under load. An interface without a cursor cannot be repaired this way.

Hold for 20 to 30 seconds and randomize it. Raise that only after confirming every timer on the deployed path. Private networks with known proxies can go much higher, and Consul's default of five minutes shows it.

Let the client suggest a wait and let the server cap it. This lets a caller with a short deadline ask for less, and keeps a caller from asking for an hour.

Return a new cursor in every answer, including empty ones. The exception is a queue that tracks delivery itself, where the client has no position to keep.

Send hints through the wake channel and events through the log. A system small enough to keep both in one process can merge them until it needs a second node.

Put a floor on the loop. A client should never be able to send unlimited polls because a server answered too quickly. Set the floor high enough that a legitimate burst is not delayed.

Revisit the choice when most polls return data. That measurement is a better guide than a general preference for one transport.

## How senior and staff engineers think about it

An engineer meeting long polling for the first time tends to ask how to keep the request open. That is a few lines in most frameworks. With experience, the questions move to what is true when the request is not open.

They ask where the position lives. If the client carries it, servers are interchangeable, and a deploy or a crash costs one round trip. If a server's memory holds it, every restart is a small data loss event, and the load balancer becomes part of the correctness argument.

They ask which component decides to end the wait. There should be one, and it should be the server. When a proxy or a client timer ends most waits, the system runs on its error path all day, and real errors become invisible among routine ones.

They ask what the scaling unit is. Quiet clients consume memory and descriptors. Active clients consume requests. Broadcasts consume return capacity for a few hundred milliseconds. A fleet sized on the average of these will fail on the third.

They ask about the blast radius of the snapshot path. A cache of recent events shields the main database every ordinary day, and a long outage removes that shield for all clients together. Rate limits on resets, and a snapshot that can be served from a cache, turn that moment into a slow recovery instead of a second outage.

They also ask who owns the path. Within one organization, a stream over a known network is a reasonable default. When the client is a printer in someone else's shop, behind a proxy nobody has documented, a plain request that ends within 30 seconds is the one most likely to work, and to keep working after the proxy is replaced.

## A mental model

Think of a long poll as a query with patience: "give me everything after this position, and if there is nothing yet, take up to 25 seconds to answer." Three questions follow. Is the query correct when the patience is zero? Is the server's patience shorter than everyone else's on the path? What happens when every client asks again at the same moment?

## What to take away

Long polling separates freshness from request rate by letting the server choose when to answer. The wait itself is cheap on a server that parks requests in a table instead of on threads. Correctness comes from a cursor over a retained log, with a reset for clients that fall behind it. Stability comes from a hold that ends before any proxy's limit and from randomness wherever clients could act together. When most polls come back full, the traffic has outgrown the pattern, and the same cursor and log carry over to a stream.

## Further Reading

- [RFC 6202](https://www.rfc-editor.org/rfc/rfc6202.html) defines HTTP long polling and streaming and is still the best single account of their latency, proxy, and timeout behavior.
- [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html) explains the streams, limits, and cancellation that change what a held request costs on HTTP/2.
- [Consul blocking queries](https://developer.hashicorp.com/consul/api-docs/features/blocking) is a compact lesson in client duties, covering index resets, busy loops, and rate limits.
- [Amazon SQS short and long polling](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-short-and-long-polling.html) shows how waiting reduces both empty responses and false empty responses in a distributed queue.
- [Kafka design](https://kafka.apache.org/39/design/design/) argues the case for consumers that pull and explains why the fetch request waits.
- [GitLab Runner long polling](https://docs.gitlab.com/ci/runners/long_polling/) walks through a proxy that holds requests on a Redis notification and documents how shared slots delay jobs.
- [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/#efficient-detection-of-changes) specifies resumable watches, bookmarks, and recovery after `410 Gone`.
- [Matrix client syncing](https://spec.matrix.org/latest/client-server-api/#syncing) describes a long poll for chat that lets clients fill gaps later.
- [Engine.IO protocol](https://socket.io/docs/v4/engine-io-protocol/) details a session built from long polls and its upgrade to WebSocket or WebTransport.
- [Facebook Chat](https://engineering.fb.com/2008/05/13/web/facebook-chat/) records why a large site moved held requests off its ordinary web servers in 2008.
- [Exponential backoff and jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/) shows with simulations why randomness matters when many clients retry.
