---
title: "Server-Sent Events in Production"
description: "Follow one text/event-stream response from the server's write call to the browser's parser, then plan for proxy buffers, reconnect storms, replay windows, and token streaming."
date: 2026-12-21T18:00:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, sse, http, streaming, reliability]
featured: true
draft: false
socialImage:
  src: "/social/server-sent-events.png"
  alt: "A Server-Sent Events stream from an origin through a proxy to a browser, with event IDs for resuming"
  width: 1200
  height: 630
---

An engineer starts a build and leaves its page open. The page should show each log line as the build machine prints it and flip to green or red when the build ends. Nothing on the page needs to talk back while the build runs. Server-Sent Events (SSE) fit this shape: the browser sends one HTTP request, and the server keeps the response open and writes small text records into it as things happen. Holding that response open is easy on a laptop. In production it runs through proxies that buffer, load balancers that time out idle connections, browsers that limit connections per site, and deploys that cut every stream at once. This article follows the stream through each of those layers and shows what to budget and decide before relying on it.

## The problem with asking again and again

HTTP was built around a client asking and a server answering. A build page that wants new log lines has to ask. The simplest version polls: every two seconds the page requests the lines after the last one it has.

Suppose 50,000 build pages are open across a company during the working day. Polling every two seconds produces 25,000 requests per second, whether builds are printing or idle. A line printed at a random moment waits one second on average before the next poll discovers it. If each poll carries about 1 KB of request headers and cookies, the service receives roughly 25 MB/s of headers alone. Halving the interval halves the average wait and doubles the request rate. These numbers are planning examples with the assumptions stated, and the same convention holds for every calculation below.

Polling has real strengths at small scale. Each request is short, any server can answer it, caches and logs understand it, and a failed request is retried by the next poll. It breaks down when the freshness target shrinks while the population of watchers grows, because the cost is paid per watcher per interval instead of per event.

Long polling reduces the empty responses. The server holds each request until a new line exists or a timeout of perhaps 30 seconds passes, then answers, and the client immediately asks again. A quiet build costs one request every 30 seconds. A busy build that prints 20 lines per second turns into a stream of complete HTTP responses, each followed by a new request, and the client must send a cursor so that lines printed between two requests are not lost. Long polling is still a request and response protocol. It moves the waiting to the server and keeps the overhead per message.

## A response that does not end

SSE keeps the request and response model and removes the end of the response. The browser sends an ordinary GET with `Accept: text/event-stream`. The server answers `200 OK` with `Content-Type: text/event-stream`, sends the headers, and then writes events into the body for as long as it wants. [WHATWG HTML, Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

```http
GET /builds/8812/events HTTP/1.1
Host: ci.example
Accept: text/event-stream
Last-Event-ID: 8812:1041
```

```http
HTTP/1.1 200 OK
Content-Type: text/event-stream
Cache-Control: no-cache, no-transform
X-Accel-Buffering: no
```

The body is UTF-8 text made of lines. A line can end with a carriage return and line feed, a line feed alone, or a carriage return alone. Each line is a field name, a colon, an optional space, and a value. A blank line ends the event and tells the browser to dispatch it. The format defines four fields:

```text
retry: 5000
: heartbeat

id: 8812:1042
event: log
data: Compiling module storage (14 of 40)

id: 8812:1043
event: status
data: {"state":"failed",
data:  "step":"integration tests"}

```

`data` appends its value and a line feed to a buffer. When the blank line arrives, the browser strips the final line feed and delivers the buffer, so the two `data` lines in the last event arrive as one string with an embedded line break. If the buffer is empty, nothing is dispatched. `event` sets the type, and listeners subscribe by that name. Without it the type is `message`. `id` sets the last event ID. The browser keeps that value across events and connections until the server sends a new one. An ID containing a NULL character is ignored. `retry` sets the reconnection delay in milliseconds and is ignored unless the value is all ASCII digits. A line that starts with a colon is a comment, and the browser discards it. Field names are case sensitive and unknown fields are ignored.

Two parsing rules matter in production. If the stream ends in the middle of an event, before its blank line, the partial event is discarded. A server that crashes while writing therefore cannot deliver half an event, which makes the blank line the unit of delivery. The second rule is that the format carries text only. Binary data has to be encoded, and Base64 adds one third to its size.

The framing cost is small. The log event above spends 33 bytes on field names, the ID, and line breaks around a 35 byte line. A polling response would carry a status line, a few hundred bytes of headers, and the same 35 bytes.

<figure>
  <a href="/images/field-notes/server-sent-events/stream-format-en.svg" title="View full size"><img src="/images/field-notes/server-sent-events/stream-format-en.svg" width="640" height="950" loading="lazy" decoding="async" alt="Top: three timelines. Short polling sends a request every two seconds and most responses are empty. Long polling holds each request until an event or a timeout and then the client asks again. SSE sends one GET and the server writes events into one open response. Bottom: the bytes of one event stream, with a retry line, a comment heartbeat, and two events each made of id, event, and data lines, ended by blank lines where the browser dispatches." /></a>
  <figcaption>Figure 1. Polling pays a request for every check. SSE pays one request and then a few bytes of framing per event. A blank line is the point at which the browser dispatches an event.</figcaption>
</figure>

## How the browser connects and reconnects

The browser API is `EventSource`. It takes a URL and one option, `withCredentials`, which decides whether a cross origin request carries cookies.

```js
const source = new EventSource("/builds/8812/events");
source.addEventListener("log", (event) => appendLine(event.data, event.lastEventId));
source.addEventListener("status", (event) => showStatus(JSON.parse(event.data)));
source.onerror = () => markReconnecting(source.readyState);
```

The object moves between three states: `CONNECTING`, `OPEN`, and `CLOSED`. The specification separates two kinds of failure. A network error, including the server closing the response, puts the object back into `CONNECTING`. The browser waits for the reconnection time and sends the request again with a `Last-Event-ID` header holding the last ID it saw. The initial reconnection time is left to the browser and described as probably a few seconds. The browser may add exponential backoff, and the specification makes that optional. A response that is not `200`, or whose type is not `text/event-stream`, fails the connection, and the browser stops retrying. The specification names `204 No Content` as the way for a server to tell a client to stop. [WHATWG processing model](https://html.spec.whatwg.org/multipage/server-sent-events.html#sse-processing-model)

Those rules give the server three controls. It decides where a reconnecting client resumes by interpreting `Last-Event-ID`. It decides how long the client waits by sending `retry`. It ends retries for good with a 204 or any other non 200 status. A common mistake is to return `503` during overload in the hope that clients will back off. With `EventSource`, a 503 tells the browser to give up, and the page stays silent until the user reloads it.

The API has firm limits. It always sends GET, with no request body. Page code cannot add headers such as `Authorization`. It ignores comments, so page code cannot see a heartbeat. These limits shape authentication and much of the recent tooling, covered later.

The server side needs four things from its framework: send headers immediately, write and flush each event as a unit, notice when the client goes away, and stop holding resources for that client. A sketch in Node.js:

```js
app.get("/builds/:id/events", async (req, res) => {
  res.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
  });
  res.write(`retry: ${3000 + Math.floor(Math.random() * 27000)}\n\n`);
  const cursor = parseCursor(req.get("Last-Event-ID"));
  const subscription = buildLog.subscribe(req.params.id, cursor, (event) => {
    res.write(`id: ${event.id}\nevent: ${event.type}\ndata: ${event.json}\n\n`);
  });
  const heartbeat = setInterval(() => res.write(": heartbeat\n\n"), 15000);
  req.on("close", () => { clearInterval(heartbeat); subscription.close(); });
});
```

The jittered `retry` value is deliberate and returns in the section on reconnect storms. The subscription starts from the client's cursor so that a reconnect replays what the client missed. The close handler matters as much as the write path. A server that forgets to unsubscribe leaks one listener per disconnected page.

## Under the response: HTTP/1.1, HTTP/2, and HTTP/3

SSE does not define a transport. It is a body format carried by whatever HTTP version the hop negotiates, and each version changes the costs. The [HTTP versions field note](/field-notes/http-versions-https-and-tls/) covers the framing of each version in detail.

On HTTP/1.1, a response without a known length is sent either with chunked transfer encoding, where each chunk carries its own length, or by closing the connection to mark the end. An SSE response normally uses chunked encoding. A chunk boundary has no relation to an event boundary. One chunk can hold half an event or ten events, and the browser parser handles both. The specification warns that chunking done by a layer unaware of the timing needs can hurt reliability, which in practice means a layer that collects bytes until a chunk is full.

The more visible HTTP/1.1 problem is the connection limit. Browsers open at most six HTTP/1.1 connections to one host, and an SSE stream holds one of them for as long as the page is open. MDN describes the limit as shared across tabs and notes that Chrome and Firefox marked the issue "Won't fix". Open six build pages on the same host and every connection is busy with a stream. The seventh tab's ordinary API calls queue until a stream closes. Users see a page that never finishes loading and suspect the API. The WHATWG text suggests sharing one connection across pages with a shared worker or using a separate host name per stream. [MDN EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource)

HTTP/2 removes that limit by running many streams over one TCP connection. Each SSE response becomes one stream, carried in DATA frames. HTTP/2 does not use chunked encoding, and a `Transfer-Encoding` header on an HTTP/2 message makes it malformed. The server advertises `SETTINGS_MAX_CONCURRENT_STREAMS`. RFC 9113 starts it unlimited and recommends at least 100. MDN gives 100 as the usual default. Six build tabs then use six of roughly a hundred streams on one connection, and API calls keep flowing. [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html)

HTTP/2 adds flow control at two levels. Each stream and the connection as a whole start with a window of 65,535 bytes. A sender may only send DATA up to the window, and the receiver reopens it with `WINDOW_UPDATE` frames as it consumes data. Browsers read eagerly, so the window rarely stalls on the last hop. It matters between a proxy and an origin. If a proxy multiplexes many client streams onto one HTTP/2 connection to the origin and one client stops reading, the proxy stops granting window for that stream. With 400 byte events, a 65,535 byte window lets about 163 events through before the origin's writes for that stream block. Other streams continue only while the connection window has room, so proxies typically configure connection windows much larger than any single stream.

HTTP/2 still runs over one TCP byte stream. When a segment is lost, TCP holds every later byte until the retransmission arrives, so a lost packet carrying a large API response also delays the build log events behind it. HTTP/3 over QUIC gives each stream independent delivery. RFC 9114 states that a stream blocked by loss does not prevent progress on others. QUIC also lets a client move a connection to a new network path using connection IDs, so a phone that changes networks can keep its stream instead of reconnecting. Both help SSE on lossy mobile links. They do not remove the need for resume logic, because a sleeping laptop, a deploy, or a NAT rebinding that outlasts the path still ends the stream. [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114.html) · [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html)

<figure>
  <a href="/images/field-notes/server-sent-events/connection-pools-en.svg" title="View full size"><img src="/images/field-notes/server-sent-events/connection-pools-en.svg" width="640" height="940" loading="lazy" decoding="async" alt="Three panels. HTTP/1.1: six connection slots to one host are all held by SSE streams from six tabs, and a seventh request for API data waits in a queue. HTTP/2: one TCP connection carries many streams, with up to about 100 concurrent streams, stream and connection flow control windows of 65,535 bytes at the start, and a note that one lost TCP segment delays all streams. HTTP/3: QUIC streams over UDP, where loss on one stream does not block the others and the connection can migrate to a new path." /></a>
  <figcaption>Figure 2. The same SSE body behaves differently on each HTTP version. HTTP/1.1 spends a scarce connection per stream, HTTP/2 shares one connection under stream and window limits, and HTTP/3 separates loss recovery per stream.</figcaption>
</figure>

The browser to edge hop and the edge to origin hop negotiate separately. A content delivery network (CDN) can speak HTTP/3 to browsers and HTTP/1.1 to the origin. In that case the origin holds one TCP connection per stream even though users enjoy multiplexing. Count connections at each hop when planning capacity.

## Proxies, compression, and idle timers

An SSE stream crosses several pieces of infrastructure built for responses that finish. Three behaviors break it: buffering, compression, and idle timeouts.

NGINX buffers proxied responses by default (`proxy_buffering on`). It collects upstream bytes and sends them to the client when a buffer fills or the response ends. A stream of small events can sit in the buffer for minutes. NGINX honors an `X-Accel-Buffering: no` response header from the upstream, which disables buffering for that response, and the location can also set `proxy_buffering off`. Other proxies and application frameworks have their own output buffers. A response that streams smoothly with curl against the origin can arrive in bursts through the full path. [NGINX proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)

Compression causes the same symptom through a different mechanism. A gzip or Brotli encoder collects input until it has enough to compress well, then emits a block. A 60 byte event goes into the encoder and nothing comes out. The application has to flush the compressor after each event, which most middleware does not do for streamed responses, or leave the stream uncompressed. `Cache-Control: no-transform` asks intermediaries not to modify the body, and `no-cache` keeps shared caches from storing a response that would never be complete. Compression gains on SSE are often modest anyway, because each event is short and the encoder can only exploit repetition after flushing.

Idle timers are the third problem. Each hop closes a connection that has been silent for longer than its limit. Some limits apply between reads, others to the whole response.

<div class="table-scroll" role="region" aria-label="Idle and response timeouts on common hops" tabindex="0">

| Hop | Documented default | Effect on an SSE stream |
| --- | --- | --- |
| NGINX `proxy_read_timeout` | 60 seconds between two reads from the upstream | A stream silent for a minute is closed by the proxy |
| Envoy route timeout | 15 seconds for the whole response | Every stream ends at 15 seconds unless the route timeout is set to 0 |
| Envoy `stream_idle_timeout` | 5 minutes without activity | Long quiet periods end the stream |
| AWS Application Load Balancer | 60 second connection idle timeout | A silent connection is closed by the load balancer |
| Cloudflare proxy read timeout | 125 seconds waiting on the origin | The edge returns an error or closes after a silent origin |
| Heroku router | 30 seconds to first byte, then a rolling 55 second window | Each byte resets the window, so a quiet stream dies after 55 seconds |

</div>

Sources: [NGINX](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout) · [Envoy timeouts](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) · [AWS ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html) · [Cloudflare 524](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/) · [Heroku](https://devcenter.heroku.com/articles/request-timeout)

The Envoy route timeout deserves attention because its default ends every stream after 15 seconds of response time regardless of traffic. Envoy's documentation recommends setting it to 0 for streaming routes and relying on idle timeouts. The table also explains the heartbeat. The WHATWG text recommends a comment line every 15 seconds or so to keep legacy proxies from dropping the connection. Fifteen seconds sits under every limit in the table, including Heroku's 55 seconds, with room for a delayed timer.

## Slow consumers and backpressure

An event travels through several queues on its way out. The application places it in a per connection queue in user space. A write call copies bytes into the kernel's socket send buffer. TCP sends them as the receiver's advertised window and the congestion window allow. On the client, the browser's network stack reads them and the parser dispatches events to page code.

<figure>
  <a href="/images/field-notes/server-sent-events/buffering-path-en.svg" title="View full size"><img src="/images/field-notes/server-sent-events/buffering-path-en.svg" width="640" height="980" loading="lazy" decoding="async" alt="A vertical path from a publisher through the gateway's bounded queue for each connection, the kernel send buffer, a reverse proxy, a CDN edge, and the browser parser to page code. Side notes mark traps: proxy buffering, compression that waits for a full block, idle timers, and a full send buffer causing EAGAIN. A policy box shows what to do when the queue limit is reached: coalesce replaceable snapshots, or close the stream so the client resumes from its last event ID." /></a>
  <figcaption>Figure 3. Every hop between publisher and page can hold bytes. Delay appears where something buffers, and memory grows where a fast publisher meets a slow reader.</figcaption>
</figure>

A gateway that serves many streams uses nonblocking sockets with a readiness API such as Linux `epoll` or FreeBSD `kqueue`. When the send buffer is full, a write returns `EAGAIN`. The gateway keeps the unsent bytes in its own queue and asks to be told when the socket becomes writable. The kernel send buffer starts at 16 KB by default on Linux and can grow under autotuning, so a slow client first fills kernel memory and then application memory. [Linux tcp(7)](https://man7.org/linux/man-pages/man7/tcp.7.html)

The arithmetic is short. A busy build emits 50 events per second of 400 bytes, or 20,000 bytes per second. A client on a congested hotel network drains 5,000 bytes per second. The queue grows at 15,000 bytes per second, and a 64 KiB application queue fills in about 4.4 seconds. Without a limit, a few thousand such clients in the same incident can exhaust gateway memory.

Every stream needs a cap in bytes and in age, plus a policy for reaching it. The right policy depends on what the events mean. Replaceable state, such as a build's current status or a progress percentage, can be coalesced so that only the newest value waits. Ordered history, such as log lines, cannot be thinned. For that case the gateway closes the stream. The client reconnects with its last ID and replays from a retained log at its own pace, or receives a snapshot if it has fallen too far behind. Closing a slow stream is an act of protection for the other streams on the host. Recording each forced close as a metric shows whether the cap is too tight or a network is struggling.

## Failure scenarios

Most SSE incidents come from connections that are gone but look present, clients that all come back at once, and cursors that point at data no longer kept.

### Half open connections

A laptop lid closes, or a network address translation (NAT) device in a home router drops its mapping. No packet tells the server. The server writes the next event, TCP retransmits it without receiving an acknowledgment, and the write call keeps succeeding while the send buffer fills. Linux gives up on an established connection after 15 retransmissions by default, which tcp(7) puts at roughly 13 to 30 minutes. Until then the gateway holds memory and a subscription for a reader that will never return.

Heartbeats shorten this window on the server side, because writing every 15 seconds forces TCP to discover a dead path sooner than a silent connection would. Setting `TCP_USER_TIMEOUT` or an application deadline on unacknowledged data shortens it further. The browser side is different. `EventSource` ignores comments, so a page cannot tell whether heartbeats are still arriving. A stalled connection that never errors leaves the page showing old data in the `OPEN` state. Applications that need a client watchdog send heartbeats as a named event, for example `event: ping`, and have page code reconnect if none arrives within two or three intervals.

### Reconnection storms

A gateway pool restarts and 200,000 streams drop at once. Every browser waits its reconnection time and retries. If that time is the same few seconds everywhere, the pool receives about 66,700 connection attempts per second for three seconds. Each attempt can involve a Transport Layer Security (TLS) handshake, session or token validation, a subscription, and a replay read. If each client replays 40 missed events of 400 bytes, the storm reads 3.2 GB from the event store, about 1.07 GB per second over those three seconds.

The `retry` field lets the server spread this load in advance. Give each connection a random value, for example between 3 and 30 seconds, and the same 200,000 reconnects average about 6,700 per second over 30 seconds and replay at about 107 MB/s. Because the value is sent per stream, the server can change it under load: lengthen it for new connections when the replay store is saturated. Clients built on `fetch` must implement their own capped exponential backoff with jitter, since nothing retries for them. Admission control at the gateway, which rejects new streams early when it is over capacity, protects the streams already open. With `EventSource`, the rejection should be a dropped connection or a response that keeps retries alive, since a non 200 status stops the client permanently.

### A cursor older than the replay window

`Last-Event-ID` is only as useful as the history behind it. If a build topic emits 200 events per second and the gateway keeps ten minutes, it retains 120,000 events, about 60 MB at 500 bytes each. A client that reconnects after eleven minutes presents an ID the server no longer has. Replaying from the oldest retained event would silently skip the gap. The server should detect that the ID is older than its window and send an explicit reset, for example an `event: snapshot` carrying the full current state and a fresh ID, after which live events continue.

IDs need structure to support this. A bare counter per gateway breaks when the client reconnects to another gateway. An ID that encodes the stream and its position in a durable log, such as `8812:1043` or a Kafka partition and offset, can be resolved anywhere. If the log is ever rebuilt, include an epoch so that a cursor from the old log is recognized as foreign instead of being matched to an unrelated position.

### Duplicates and gaps around reconnect

Delivery across a reconnect is at least once when replay is correct. The server cannot know whether the last events it wrote before the drop reached page code, so it resends from the client's last ID, and the client may see events it already applied. Page code should track the last applied ID per stream and ignore anything older. The opposite risk is a gap between replay and live delivery. A safe sequence subscribes to live events first, records the log position, replays up to that position, and then releases the buffered live events beyond it.

### Planned deploys

A rolling deploy that kills a process ends all its streams together, which turns every deploy into a small reconnect storm. A gateway being retired should stop accepting new streams, send each existing stream a fresh jittered `retry`, and close its streams in batches over a drain period. The clients then reconnect to other instances with their last IDs. The drain must fit inside the orchestrator's grace period. Kubernetes allows 30 seconds by default before it kills a terminating pod, which is short for a gateway holding 100,000 streams. Raise the grace period or shorten the batches, and make sure the load balancer stops routing new streams to the instance as soon as draining begins. [Kubernetes pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)

### Credentials that expire mid stream

A stream authenticated at connect time can outlive its credential. If an access token lasts 15 minutes and a page stays open all day, the server should close the stream when the token expires. The client reconnects with a fresh credential, and the server checks authorization again for each topic. Holding a stream open past revocation turns a long lived connection into a long lived permission.

## From one server to a global fleet

### One process

A single gateway process keeps a map from build ID to open streams and a ring buffer of recent events per build. A publisher calls the gateway directly, and the gateway writes to each subscriber. Replay reads the ring buffer. This handles thousands of streams on one machine, and everything lives in one place. It ends when one host no longer holds enough connections or when a restart must not lose the replay history.

### Several gateways

A load balancer spreads new streams across gateways. A client's stream stays on the gateway that accepted it, and the next reconnect can land anywhere. Two things must move out of the gateway: the event source and the history. Publishers write to a shared channel, and each gateway subscribes to the topics its clients watch. A plain publish and subscribe system such as Redis Pub/Sub delivers live messages and keeps no history, so a gateway that misses a message cannot recover it. A retained log, such as Redis Streams or Kafka, stores each topic's events with positions. A gateway can then serve any client's `Last-Event-ID` by reading from the log. The gateway becomes stateless in the sense that matters: losing one loses connections and nothing that cannot be rebuilt.

<figure>
  <a href="/images/field-notes/server-sent-events/scale-out-en.svg" title="View full size"><img src="/images/field-notes/server-sent-events/scale-out-en.svg" width="640" height="960" loading="lazy" decoding="async" alt="Publishers append events to a retained log partitioned by topic. Three SSE gateways each subscribe to the topics their clients watch and keep a local map from topic to streams. Browsers connect through a load balancer. A reconnecting browser sends Last-Event-ID and is routed to any gateway, which replays from the log if the ID is inside the retained window or sends a snapshot reset if it is older. A note shows jittered retry values spreading reconnects over 30 seconds." /></a>
  <figcaption>Figure 4. Gateways hold connections and a subscription map, while the retained log holds history. Any gateway can resume any client because the event ID names a position in the log.</figcaption>
</figure>

### Large fleets

As topics and gateways multiply, routing becomes the bottleneck. A gateway should subscribe to a topic once, when its first local client asks, and fan out locally to every stream on that topic, so the log delivers one copy per interested gateway instead of one per client. Partition the log by topic so that ordering holds within a topic and load spreads across partitions. A single very popular topic, such as a status page during an outage, still needs a fanout plan: every gateway receives the same events, and the cost is in the local writes. Here the numbers to budget are deliveries per second and bytes out per gateway, alongside the connection count.

Replay history also needs a home sized for the fleet. With 5,000 active builds at 5 events per second and ten minutes of retention at 500 bytes per event, the retained data is about 7.5 GB. That fits in a shared log far more easily than in every gateway's memory.

### Global reach

At global scale, users connect to a nearby region or edge location, and the origin publishes each event once per region. The region's gateways or an edge fanout layer finish delivery. The event ID must mean the same position in every region, which usually means a single ordering owner per topic and asynchronous replication of the log. After a regional failover, a client's cursor may point past what the surviving replica received. The server must recognize that and fall back to a snapshot rather than replaying from the wrong place. Surviving regions also need capacity for the reconnect and replay load of the displaced clients, on top of their new steady state.

## Budgeting connections, heartbeats, and replay

<div class="table-scroll" role="region" aria-label="SSE capacity estimates" tabindex="0">

| Budget | Example calculation | What to measure |
| --- | --- | --- |
| Memory per stream | 1,000,000 streams × 30 KiB ≈ 28.6 GiB | Kernel socket memory, TLS state, parser and queue buffers under real traffic |
| Heartbeat traffic | 1,000,000 streams ÷ 15 s ≈ 66,700 heartbeats/s; at about 90 bytes each on the wire, about 6 MB/s | Packets per second including client acknowledgments, and timer work on the gateway |
| Reconnect storm | 200,000 streams in 3 s ≈ 66,700 connects/s; spread over 30 s ≈ 6,700/s | TLS handshakes, authentication calls, and replay reads per second |
| Replay retention | 200 events/s × 600 s × 500 B = 60 MB for one hot topic | Oldest retained ID per topic and the share of resumes that fall outside it |
| Slow reader | (20,000 − 5,000) B/s fills 64 KiB in about 4.4 s | Queue bytes, queue age, and forced closes per gateway |

</div>

The heartbeat estimate assumes an 8 byte comment, a 9 byte HTTP/2 frame header, about 22 bytes of TLS record overhead, and 52 bytes of TCP and IPv4 headers with timestamps. Each assumption changes with protocol and options, so measure on the deployed path. The memory figure is an assumption to replace with a test that holds idle streams, then busy streams with full buffers, on the real stack. Size the fleet so that the survivors of a lost node or zone can absorb its streams, including the reconnect burst.

## What to watch in production

The connection count alone says little about whether users are getting events. Plot open streams per gateway and their age, connection attempts and successes per second, and closes by reason: client gone, idle timeout, forced close for a slow reader, drain, or error. Track how long the first event takes after connect. Measure delivery lag from publish to write for a sample of events, and from publish to page code using a small synthetic client that connects through the full public path, since only that client sees proxy buffering. Count replays served, resumes that fell outside the window, and snapshots sent. Watch queue bytes and the age of the oldest queued event per gateway.

A buffering proxy shows up as delivery lag with a sawtooth shape: events arrive in bursts at buffer size or at the end of a timeout. A misconfigured route timeout shows up as stream ages that cluster at one value, such as 15 or 60 seconds. A reconnect loop shows up as connection attempts per active user climbing from about one per hour to several per minute. Put connection IDs in sampled logs and traces instead of metric labels, because millions of label values will overload most metric systems.

Load tests should open realistic numbers of long lived streams, and also simulate incidents: kill a gateway, pause a set of readers, cut a route silently without closing it, and measure when delivery resumes and how many clients needed a snapshot. Browsers are expensive to run at that scale. Shopify's team used a Java SSE client packaged as a JAR on virtual machines in several regions for exactly this reason, described below.

## How production systems use it

LinkedIn described its instant messaging delivery in October 2016. It used SSE for the server to client direction, built on the Play framework and Akka actors with one actor per persistent connection, and it reported reaching hundreds of thousands of connections on one machine. The post discusses the file descriptors each connection consumes, and notes that ephemeral ports on the load balancer can run out when connections stay open for long periods. The lesson carries over to any SSE gateway: past a certain size, its limits are operating system and network limits, so they have to be raised and measured deliberately, and each idle connection needs a cheap representation in memory. [LinkedIn engineering](https://engineering.linkedin.com/blog/2016/10/instant-messaging-at-linkedin--scaling-to-hundreds-of-thousands-)

Shopify described the 2022 version of its Black Friday Cyber Monday (BFCM) Live Map in November 2022. The 2021 version delivered data over WebSocket to a presentation layer that the client then polled at intervals of at least 10 seconds. For 2022 the team built a Go SSE server that subscribes to Kafka topics written by a Flink pipeline and pushes events to browsers, behind NGINX, scaling by adding pods. The post reports that data reached clients within milliseconds of arriving in Kafka and within 21 seconds of its creation end to end. Clients authenticated with JSON Web Tokens (JWTs) sent as an authorization header through an `EventSource` polyfill, which works around the native API's lack of custom headers. The broader lesson is that much of the latency came from the polling step, and the server push path removed it. [Shopify engineering](https://shopify.engineering/server-sent-events-data-streaming)

Large language model (LLM) APIs adopted SSE for token streaming. Anthropic's Messages API streams over SSE when a request sets `"stream": true`. Each event has a named type such as `message_start`, `content_block_delta`, or `message_stop`, the stream may contain `ping` events, and errors such as an overload can arrive as an `error` event inside a stream that already returned 200. OpenAI's Responses API streams typed semantic events such as `response.output_text.delta` and `response.completed` over SSE. Both are requested with POST and a JSON body, so browser and server clients parse the stream from a `fetch` response body. The design suits generation because one request produces one ordered response that arrives in pieces, and everything between client and model is already HTTP. It also shows a cost: once the status line is sent, failures have to be reported as events, and clients must treat partial output as provisional until a completion event arrives. [Anthropic streaming](https://platform.claude.com/docs/en/api/messages-streaming) · [OpenAI streaming](https://developers.openai.com/api/docs/guides/streaming-responses)

## Recent developments

The SSE wire format has not changed in years. What changed is the transport underneath it and the places it runs.

The transport became cheaper. HTTP/2 was republished as RFC 9113 and HTTP/3 as RFC 9114, both in June 2022, on top of QUIC in RFC 9000 from May 2021. With HTTP/2 or HTTP/3 to the browser, the six connection limit no longer constrains SSE. This is established practice for the browser hop, with the caveat that origin hops are often still HTTP/1.1. Browser support became complete in January 2020 when Edge 79 added `EventSource`, and the W3C retired its separate SSE Recommendation in January 2021. The WHATWG HTML Standard is the maintained text. [W3C history](https://www.w3.org/standards/history/eventsource)

Streaming over POST with `fetch` became the main way new APIs use SSE. Libraries such as Microsoft's `fetch-event-source` parse the format from a `ReadableStream` and allow POST bodies, custom headers, and application controlled retries. The trade is that the library or application now owns reconnection and `Last-Event-ID` handling. For LLM APIs, retrying a dropped generation usually means sending the whole request again, which costs time and money, so the retry decision belongs to the application. This pattern is established for API clients and still settling for browser applications that need resume. [`fetch-event-source`](https://github.com/Azure/fetch-event-source)

The Model Context Protocol (MCP) shows the same shift in a specification. Its `2024-11-05` revision defined an HTTP with SSE transport using two endpoints: a long lived SSE stream from server to client, which first sends an `endpoint` event, and a separate POST URL for client messages. The `2025-03-26` revision replaced it with Streamable HTTP. A single endpoint accepts POST for each client message and may answer with either one JSON object or a `text/event-stream` response. A client may also GET the endpoint to open a stream for server initiated messages. Sessions use an `Mcp-Session-Id` header, and resumption uses SSE event IDs and `Last-Event-ID`. SSE becomes an optional response mode of an ordinary endpoint, which fits load balancers and serverless platforms better than a mandatory long lived stream. This is emerging practice, with backward compatibility rules for the older transport still in the specification. [MCP transports](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports)

Serverless and edge platforms added streaming responses. AWS Lambda gained response streaming in April 2023 through function URLs and the `InvokeWithResponseStream` API. As currently documented, it streams up to 200 MB per response, raised in July 2025, with the first 6 MB uncapped and later bytes limited to 2 MB per second, and native support on Node.js runtimes. Cloudflare Workers can return a `ReadableStream` as a response body and keep writing to it after returning. These platforms make short SSE responses, such as a model answer or a job's progress, cheap to serve without a dedicated gateway. They suit long lived subscription streams less well because execution time, concurrency, and billing still accrue per open response. [Lambda response streaming](https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html) · [Workers streams](https://developers.cloudflare.com/workers/runtime-apis/streams/)

Fanout proxies hold client connections so that applications do not have to. Pushpin is a reverse proxy that keeps HTTP streaming and long polling connections open while the backend publishes with short HTTP requests. Mercure is a protocol built on SSE with a hub that publishers send updates to and that handles `Last-Event-ID` reconciliation. Its specification is an individual IETF Internet Draft, draft 08 as of August 2026, without formal IETF standing. Fastly provides commercial support for Pushpin, while the Mercure protocol is still a draft that can change. [Pushpin](https://pushpin.org/docs/about/) · [Mercure draft](https://datatracker.ietf.org/doc/draft-dunglas-mercure/)

<figure>
  <a href="/images/field-notes/server-sent-events/modern-shapes-en.svg" title="View full size"><img src="/images/field-notes/server-sent-events/modern-shapes-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Three stacked panels. Browser EventSource: GET with cookies, automatic reconnect with Last-Event-ID, no custom headers, used for dashboards and notifications. POST with fetch and ReadableStream: a JSON request body and an Authorization header, the client parses events and decides on retries, used for LLM token streams and MCP Streamable HTTP. Edge fanout: the origin publishes once to a hub or proxy that holds many client streams near users, used for broadcast updates through Pushpin, Fastly Fanout, or a Mercure hub." /></a>
  <figcaption>Figure 5. Three shapes of SSE in current use. The wire format is identical, while who opens the stream, who resumes it, and who holds the connection differ.</figcaption>
</figure>

None of these developments changes the principles. A stream still needs a resume point, a bound on per client memory, idle traffic below every timer, and a plan for everyone reconnecting at once. They change who implements each part.

## Comparing the alternatives

<div class="table-scroll" role="region" aria-label="Comparison of server push approaches" tabindex="0">

| Approach | Direction and framing | Recovery | Good fit | Main costs |
| --- | --- | --- | --- | --- |
| Short polling | Client asks on a timer, full responses | Next poll returns current state | Loose freshness, small populations | Requests grow with watchers × frequency |
| Long polling | Server holds each request until data or timeout | Client sends a cursor with each request | Infrequent events, plain HTTP stacks | One full response and request per batch |
| Server-Sent Events | Server to client, UTF-8 text events in one response | Browser reconnects with `Last-Event-ID`, the server must replay | Feeds, dashboards, progress, token streams | Text only, GET only for `EventSource`, buffering proxies |
| WebSocket | Both directions, text or binary frames on an upgraded connection | Application defined | Frequent traffic both ways | Separate protocol path through proxies, custom recovery |
| gRPC server streaming | Typed messages on one HTTP/2 stream | Application defined, deadlines per call | Service to service streams with shared schemas | Browser use needs `gRPC-Web` or a proxy |
| WebTransport | Many streams and datagrams in one HTTP/3 session | Application defined | Mixed reliability needs | Still maturing in 2026 |

</div>

The [WebSocket field note](/field-notes/websocket/) covers the bidirectional case in detail. Between SSE and WebSocket, the deciding question is usually the shape of client traffic. If the client sends occasional commands, SSE plus ordinary requests keeps both paths on standard HTTP, with existing authentication, logging, and rate limiting. If the client sends frequent messages, such as cursor positions in a collaborative editor, a single bidirectional channel avoids a request per message. The official `gRPC-Web` client supports unary and server streaming calls, so a browser using gRPC gets a stream similar to SSE in shape. [`gRPC-Web` streaming](https://github.com/grpc/grpc-web#streaming-support) · [W3C WebTransport](https://www.w3.org/TR/webtransport/)

## Tradeoffs

SSE is preferable when updates flow mostly from server to client, when the team wants the stream to pass through existing HTTP proxies, authentication, and observability, and when text payloads are acceptable. Polling is often simpler when staleness of several seconds is acceptable and the watcher population is small, because it needs no long lived state anywhere. WebSocket is the better fit when the client sends often or when binary framing matters.

Within SSE, several choices trade against each other. A longer replay window raises storage cost and lowers the number of snapshot fallbacks. A shorter heartbeat interval detects dead peers sooner and costs packets on every idle stream. Coalescing protects memory and loses intermediate values. A larger per stream queue tolerates brief slowness and lets a few bad clients take more memory. Closing streams on deploy keeps rollouts fast and produces a reconnect wave each time. Each of these settings should come from a stated freshness and completeness target.

## Common misconceptions

"SSE is one way, so the client cannot send anything." The client sends with ordinary HTTP requests. The design question is how a command and the events it causes are correlated, which an idempotency key and the event ID can answer.

"`EventSource` reconnects automatically, so delivery is reliable." Reconnection restores a connection. Events published while the client was away arrive only if the server interprets `Last-Event-ID` and has the history to replay.

"Comment heartbeats tell the browser the stream is alive." The browser discards comments before page code sees them. They keep intermediaries and the server's TCP state honest. A client watchdog needs a named event.

"HTTP/2 removes connection limits." It removes the browser's six connection limit for one host. Stream limits, flow control windows, and HTTP/1.1 hops behind the edge remain.

"Turning on compression always saves bandwidth." For a stream of small events, an encoder that waits for a full block delays delivery, and per event flushing loses much of the compression benefit.

"A 503 tells clients to back off." With `EventSource` it stops reconnection entirely. Use `retry` to slow clients down, and keep non 200 statuses for cases where the client should give up.

## Design heuristics

Start with the freshness target and the completeness target. If a few seconds of staleness is acceptable and watchers are few, polling may be the better choice, and that limit should be revisited as the population grows.

Give every event that matters an ID that names a position in a durable log, and design the snapshot path on the first day. This rule costs little for real time feeds where missed updates are harmless, such as a live viewer count, and those can skip replay.

Send a heartbeat every 15 seconds, below the shortest idle timer on the path, and confirm the timers by measuring the deployed path, since its configuration may differ from the documented defaults. This guidance assumes that the path includes proxies, and a private network with no intermediaries may allow longer intervals.

Jitter the `retry` field per connection and drain gateways in batches. Neither rule helps if the replay store cannot absorb the reconnect load, so size that store for the storm.

Cap each stream's queue in bytes and age, and pick coalescing or forced reconnect by what the events mean. The limit only works if forced closes are visible in metrics.

Prefer HTTP/2 or HTTP/3 on the browser hop. That does not help a deployment whose CDN or load balancer speaks HTTP/1.1 to the origin, which then needs connection budgets per stream at that hop.

## How senior and staff engineers think about it

A newer engineer tends to ask how to open the stream and send events. That part takes an afternoon. More experienced engineers start from what the client must see and work backward.

They ask where state lives. Connections are disposable and belong to gateways. Event history belongs in a retained log with an owner per topic. Current state belongs in a store that can produce a snapshot. If the design puts history in gateway memory, a deploy becomes data loss.

They ask what the scaling unit is. Connection count drives memory and file descriptors. Deliveries per second drive CPU and egress. Reconnects per second drive TLS, authentication, and replay. Each grows differently, and the gateway count should come from whichever runs out first under failure, instead of the steady state.

They ask what happens during partial failure. A gateway that loses its log subscription but keeps its connections open is worse than one that crashes, because clients keep receiving heartbeats and nothing else. Health checks should test the event path, and gateways should close streams when their upstream subscription fails.

They ask about the blast radius of a change. A proxy upgrade that turns on buffering, or a new route with Envoy's default timeout, can break every stream without breaking any ordinary request. Synthetic streaming checks through the public path catch this before users do.

They also ask whether the stream is needed. If users look at a page for ten seconds, a single response and a refresh button may serve them. A push channel earns its operational cost when users watch for long periods and need changes within seconds.

## A mental model

Treat an SSE stream as a cursor over a log that happens to be delivered over HTTP. Three questions follow from that. Where does the cursor point, and can any server resume it? What happens to bytes between the publisher and the page, including every buffer and timer on the path? What happens when every cursor tries to resume at the same moment?

## What to take away

The format is simple on purpose: text lines, four fields, a blank line to dispatch. The engineering lies around it. A stream works in production when its IDs refer to a retained log, its idle traffic stays under every timer on the path, its per client queues have limits and a policy, and its reconnects are spread out and served by capacity reserved for them. HTTP/2 and HTTP/3 make the transport cheaper, `fetch` makes the client flexible, and LLM APIs have made SSE a common way to stream a single response. None of them removes the need to decide what a client sees after it has been away.

## Further Reading

- [WHATWG HTML, Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html) defines the stream format, the parsing rules, and exactly when the browser reconnects or gives up.
- [MDN EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource) documents the browser API and the six connection limit on HTTP/1.1.
- [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113.html) explains HTTP/2 streams, stream limits, and flow control windows that govern multiplexed streams.
- [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html) describes QUIC streams and connection migration, which change how streams survive loss and network changes.
- [Envoy timeout FAQ](https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts) lists the route, idle, and stream timeouts that most often end long responses unexpectedly.
- [NGINX proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) explains response buffering, `X-Accel-Buffering`, and read timeouts for proxied streams.
- [LinkedIn instant messaging](https://engineering.linkedin.com/blog/2016/10/instant-messaging-at-linkedin--scaling-to-hundreds-of-thousands-) shows SSE serving hundreds of thousands of connections per machine with an actor per connection.
- [Shopify BFCM Live Map](https://shopify.engineering/server-sent-events-data-streaming) walks through replacing WebSocket plus polling with a Kafka backed SSE server, including load testing.
- [MCP transports, March 2025 revision](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports) shows SSE used as an optional response mode of a single HTTP endpoint, with resumable event IDs.
- [Anthropic Messages streaming](https://platform.claude.com/docs/en/api/messages-streaming) gives a concrete event schema for token streaming, including pings and errors inside a stream.
