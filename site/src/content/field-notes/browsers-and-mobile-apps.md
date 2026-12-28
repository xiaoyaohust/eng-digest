---
title: "Browsers and Mobile Apps as System Clients"
description: "Follow one tap from the input event to a committed write, through the browser's processes and caches, a phone's radio, a suspended app, and a backend that must serve old versions."
date: 2026-12-28T21:00:00Z
topic: "What Happens During a Web Request"
tags: [browser, mobile, networking, caching, offline, api-design, reliability]
featured: true
draft: false
socialImage:
  src: "/social/browsers-and-mobile-apps.png"
  alt: "A tap passes through the interface, the local store, and the network stack before it reaches a server"
  width: 1200
  height: 630
---

A parcel company gives its drivers a phone app and its dispatchers a web console. A driver standing in an underground garage taps "Delivered." The phone's cellular radio has been asleep and needs about a quarter of a second to wake. The signal drops while the request is in flight. The driver locks the screen and walks away, and the operating system suspends the app a few seconds later. In the office, a dispatcher's browser tab still shows the stop as open because it is reading a cached copy of the route.

Every server in this system may be healthy while the two people disagree about what happened. The outcome depends on code running on machines the company does not own, over networks it cannot see, under schedulers that belong to Apple, Google, and the browser vendors. Architecture diagrams tend to draw that code as one box labeled "client" with an arrow leaving it. This article opens the box.

## The client that only draws

The first version of the driver app can be small. A tap sends a request, the screen shows a spinner, and the response replaces the spinner with new data. All state lives in the database. The client keeps nothing it cannot fetch again, which makes it easy to reason about. Early web applications worked this way by construction, since each click loaded a complete page that the server had rendered.

This design holds up on office Wi-Fi with a server 10 ms away. It weakens as each assumption behind it fails. At a round trip time (RTT) of 80 ms, a screen that makes four dependent calls spends at least 320 ms waiting on the network. On a lossy link, some of those calls never answer, and the app has no record of what the driver wanted to do. If the process is killed while a request is pending, the intent disappears with it. If the server renames a field, every installed copy of the old app breaks at once.

Each repair moves some state or some decision onto the device. A cache avoids a round trip and introduces staleness. A stored queue of pending writes survives a lost connection and introduces duplicates and conflicts. Local rendering hides latency and introduces a second copy of the truth. After a few of these repairs the client is a replica of part of the server's data, with its own storage, its own scheduler, and a link that fails often. The rest of this article treats it that way.

## What one tap sets in motion

A touch or click arrives as an operating system event and joins a queue for the thread that owns the interface. Browsers call it the main thread, and so do iOS and Android. That thread runs event handlers, updates application state, computes layout, and prepares the next frame. It does these jobs one at a time.

The display sets the pace. A 60 Hz screen asks for a new frame every 16.7 ms and a 120 Hz screen every 8.3 ms. The browser or toolkit needs part of each interval for its own work, so application code gets less than the full budget. A handler that holds the main thread for 100 ms skips six frames at 60 Hz and twelve at 120 Hz, and any tap that arrives during that time waits behind it. [Android's rendering guide](https://developer.android.com/topic/performance/issues/render) gives the same budgets and counts any frame that takes longer than 700 ms as frozen. If an Android app fails to respond to input for five seconds, the system reports it as [Application Not Responding](https://developer.android.com/topic/performance/issues/anr).

Sending a request does not hold the main thread. The handler passes a description of the request to a network component that runs elsewhere, and the thread moves on. The cost comes back with the response. Bytes have to be decrypted, decompressed, parsed, turned into objects, compared with existing state, and drawn. Parsing is often the surprise. If a mid range phone parses JavaScript Object Notation (JSON) at 50 MB per second, a 2 MB response takes 40 ms, which is more than two frames at 60 Hz if it happens on the main thread. Native apps can parse on a background thread. A web page can use a worker, though the result usually has to be copied back.

Network time and frame time differ by an order of magnitude, and adding them up explains most interface decisions. Take an 80 ms RTT and 40 ms of server work. Suppose the phone's radio is asleep and needs 260 ms to wake, the figure measured later in this article. A cold request also needs a Domain Name System (DNS) lookup, Transmission Control Protocol (TCP) setup, Transport Layer Security (TLS) 1.3 setup, and the exchange itself. Assume one round trip for each.

```math
\begin{gathered}
T_{\text{cold}} = 260 + 80 + 80 + 80 + (80 + 40) = 620\ \text{ms} \\
T_{\text{warm}} = 80 + 40 = 120\ \text{ms}
\end{gathered}
```

The cold request spans about 37 frames at 60 Hz. The warm one spans about 7. Neither can fit inside a single frame, so no server optimization makes a round trip feel like a direct response to a finger. An interface that acknowledges the tap in the next frame has to do so from local state. The network then confirms or corrects what the user already sees. [Where Network Latency Comes From](/field-notes/where-network-latency-comes-from/) breaks down the network portion.

## Inside the browser

A modern browser is a small distributed system on one machine. Chromium, which underlies Chrome and Edge, splits the work across processes with different privileges. The browser process owns tabs, the address bar, permissions, and decisions about which page loads where. A network service handles DNS, sockets, TLS, cookies, and the HTTP cache. Renderer processes run page code and turn it into drawing instructions. A GPU process rasterizes and presents the result. [Chrome's tour of browser internals](https://developer.chrome.com/blog/inside-browser-part1) shows how these processes cooperate.

The split exists for safety and fault isolation. A renderer executes code from strangers, so it runs in a sandbox and must ask other processes for files or network access. Site isolation goes further and locks a renderer to a single site, so that a compromised page, or one that reads memory through a processor side channel, finds only its own site's data. When Chrome enabled this on desktop in 2018, Google reported [about 10 to 13 percent more memory use](https://security.googleblog.com/2018/07/mitigating-spectre-with-site-isolation.html) in real workloads. Phones have less memory to spend. Chrome for Android isolates only selected sites on devices with about 2 GB of memory or more, and Android WebView does not support multiple renderer processes, according to [Chromium's process model document](https://chromium.googlesource.com/chromium/src/+/main/docs/process_model_and_site_isolation.md).

### From an address to a painted page

When the dispatcher opens the console, the browser process asks the network service for the document. The network service checks for a service worker and a cached response, and otherwise uses or opens a connection. As the first bytes of the response arrive, the browser determines that they are HTML, chooses a renderer process, and hands it the stream. From then on the renderer parses while the network is still delivering.

Parsing produces the Document Object Model (DOM), a tree of elements. Style sheets produce a second tree of rules, the CSS Object Model (CSSOM). The browser combines them to compute styles, calculates the position of each box in layout, records drawing commands in paint, and then composites layers into a frame. The compositor runs on its own thread, so scrolling and some animations stay smooth while the main thread is busy.

Two dependencies hold up the first paint. The browser holds back content until the style sheets in the document head have loaded, because painting without them would mean redrawing everything a moment later. A classic script without `async` or `defer` also stops the parser, since the script could change the document, and it has to wait for earlier style sheets because it may read computed styles. To recover some of the lost time, browsers run a second lightweight parser called the preload scanner. It reads ahead in the raw HTML and requests images, scripts, and style sheets that the blocked parser has yet to reach. [The preload scanner guide](https://web.dev/articles/preload-scanner) lists what it cannot see, including images inserted by scripts and background images referenced from CSS. An application that builds its whole page in JavaScript hides every resource from the scanner.

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/request-to-render-en.svg" title="View full size"><img src="/images/field-notes/browsers-and-mobile-apps/request-to-render-en.svg" width="640" height="1010" loading="lazy" decoding="async" alt="A page load moves from the browser process to a service worker and HTTP cache, then to the network service with its connection pool, and across the network. The returned bytes stream into a renderer process, where the parser and preload scanner work in parallel. Style sheets and classic scripts block the path from DOM and CSSOM through layout and paint. Compositing runs on a separate thread before the GPU process presents the frame." /></a>
  <figcaption>Figure 1. One page load crosses several processes. The amber steps are the points where a missing style sheet, a classic script, or a busy main thread can hold back pixels that have already been downloaded.</figcaption>
</figure>

### Priorities decide what the first round trips carry

A page can discover dozens of resources in its first kilobytes while the connection is still slow. The browser assigns each one a priority based on its type and position. In Chrome, style sheets in the head start at the highest level and images usually start low, then rise if layout shows them inside the viewport. By then the most important image may have waited for a full layout pass. The `fetchpriority` attribute lets the page state the importance in its markup. [Fetch Priority documentation](https://web.dev/articles/fetch-priority)

The hint also has to survive the trip. HTTP/2 and HTTP/3 carry many responses on one connection, and the server decides how to interleave them. HTTP/2's original priority tree was complicated and unevenly implemented, and the current specification deprecates it. [RFC 9218](https://www.rfc-editor.org/rfc/rfc9218.html) replaces it with two values, an urgency from 0 to 7 and a flag for responses that are useful in pieces. A server or content delivery network (CDN) that ignores those values can fill the connection with images while a style sheet waits, and the browser has no way to correct it.

## The browser's side of the network

Page code calls `fetch` and never sees a socket. The browser decides whether to reuse a connection, open a new one, or make the request wait. Those rules shape performance and are easy to miss, because the waiting happens before any server can log it.

### Connection limits, sharding, and coalescing

HTTP/1.1 can carry one exchange at a time on a connection in practice. Browsers respond by opening several. Chromium's source sets [six connections per host and a soft limit of 256 per pool](https://chromium.googlesource.com/chromium/src/+/main/net/socket/client_socket_pool_manager.cc). Suppose a page needs 30 small files at 80 ms each. Six at a time gives five rounds, or 400 ms. With all 30 multiplexed on one HTTP/2 connection, the requests can leave together and finish in little more than one round trip plus transfer time.

The limit led to a workaround called domain sharding. Sites spread assets across names such as `img1` and `img2` to get six connections for each. Under HTTP/2 this became a cost. Every extra name can require its own DNS lookup and handshakes, and priorities no longer apply across the separate connections. HTTP/2 permits coalescing, in which a client reuses a connection for another hostname when the certificate covers it. Browsers usually also require the names to resolve to the same address. A server that receives a request it cannot answer on that connection returns `421 Misdirected Request`. [RFC 9113, connection reuse](https://www.rfc-editor.org/rfc/rfc9113.html#section-9.1.1)

HTTP/3 runs over QUIC, a transport built on the User Datagram Protocol (UDP). It combines transport and TLS setup in one round trip and keeps a lost packet from stalling unrelated streams. A client that has connected before can send data in its first flight, called 0-RTT. An attacker who captures that data can replay it, so it suits safe reads. A server that will not take the risk can answer [`425 Too Early`](https://www.rfc-editor.org/rfc/rfc8470.html). Browsers often discover HTTP/3 through a response header or a DNS record, which means a first visit may still use HTTP/2. [How HTTP Works Across HTTP/1.1, HTTP/2, and HTTP/3](/field-notes/http-versions-https-and-tls/) covers the protocols, and [Connection Pools in Production](/field-notes/connection-pools/) covers pooling in general.

### The round trip that only browsers pay

A browser runs code from many sites under one user's credentials, so it enforces the same origin policy. A script from `console.example` cannot read a response from `api.example` unless the API allows it through Cross-Origin Resource Sharing (CORS). For requests that an old HTML form could not have sent, such as one with an `Authorization` header or a JSON body, the browser first sends an `OPTIONS` request called a preflight and waits for permission.

At 80 ms RTT, every uncached preflight adds 80 ms before the real request leaves. The server can let the browser remember the answer with `Access-Control-Max-Age`. Without that header the default is five seconds. Chromium caps the value at two hours and Firefox at 24 hours. [MDN on Access-Control-Max-Age](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Max-Age) The permission is stored per URL, so an API that puts identifiers in the path sends a new preflight for each one. Serving the API from the same origin as the page removes the exchange. A native app has no same origin policy and never sends a preflight, which is why a mobile engineer and a web engineer can measure different latency from the same endpoint.

CORS protects users from other websites. It gives the server no protection from a program that ignores it, and `curl` sends the request without asking.

## Caches and local storage

The fastest request is one that never leaves the device. A browser has several places to answer from, and each has its own idea of freshness. A resource used moments ago may come from the renderer's memory. A service worker, a script the site installs between its pages and the network, can answer from a cache it controls. The HTTP cache on disk follows the headers the server sent. A CDN comes after all of these.

Three responses from the parcel API show how much a server can express with headers alone:

```http
GET /assets/app.4f9c1d.js
Cache-Control: public, max-age=31536000, immutable

GET /api/routes/today
Cache-Control: private, no-cache
ETag: "route-8812-v41"

GET /api/depots
Cache-Control: public, max-age=60, stale-while-revalidate=600
```

The script's name contains a hash of its content, so a new build gets a new URL and the old one can be cached for a year. The route may be stored, and `no-cache` requires the browser to check with the server before each reuse. It sends the `ETag` back, and an unchanged route costs a small `304` response with no body. That saves bandwidth and still pays the round trip. The depot list is fresh for 60 seconds. For the next 600 seconds the browser may show the stale copy at once and refresh it in the background. The user gets an instant answer that can be up to eleven minutes old. [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) defines the cache rules and [RFC 5861](https://www.rfc-editor.org/rfc/rfc5861.html) the stale extension.

A response without any caching headers may still be stored. The HTTP specification allows a cache to guess a lifetime, commonly from how long ago the resource changed. State the policy explicitly on every response, including the ones that must never be stored.

Caches are also divided for privacy. If two sites load the same library from one CDN, a shared cache would let one site measure whether the user had visited the other. Browsers now key cached entries by the top level site as well as the URL. When Chrome made this change in version 86, in 2020, it measured [a 3.6 percent increase in cache misses and about 4 percent more bytes from the network](https://developer.chrome.com/blog/http-cache-partitioning). Loading a common library from a public CDN therefore no longer gives a new visitor a warm copy from some other site.

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="Client storage layers compared">

| Layer | What it is good for | How the data leaves |
| --- | --- | --- |
| Memory in the page or app process | Decoded objects and images for the current screen. Reads take well under 1 ms. | Page close, process death, or memory pressure. Assume it can vanish at any time. |
| HTTP cache on disk | Responses whose freshness the server can describe in headers. | Expiry, failed revalidation, eviction for space, or the user clearing data. |
| Service worker Cache API | Complete responses the site wants to serve offline. | The site's own code. It never expires entries by itself. |
| IndexedDB, or SQLite in a native app | Structured records, sync cursors, and queued writes. | Application code, eviction in browsers, or uninstall in native apps. |
| `localStorage` | A few small settings. It is synchronous and blocks the main thread. | Application code or eviction. Keep credentials and queues out of it. |
| Cookies | Session identifiers that the server must read on every request. | `Max-Age`, `Expires`, or the browser's own limits. |

</div>

Browser storage is a loan. By default it is held on a best effort basis, and under disk pressure browsers evict data from the origin that was used least recently. [MDN on storage quotas and eviction](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria) Safari also deletes a site's script written storage after [seven days of browser use without interaction with that site](https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/). A dispatcher returning from vacation may find an empty database. Any write that exists only in browser storage has a deadline that the site does not control.

### A service worker is a deployment of its own

A service worker makes a web page usable offline and gives the site full control over caching. It also creates a second release process. The browser installs a new worker beside the old one and by default keeps the old one in charge until every tab that uses it has closed. A dispatcher who never closes the console can run last month's worker, which can serve last month's assets to today's page.

Starting the worker takes time as well. Google's documentation puts startup [at about 50 ms on desktop and 250 ms on mobile](https://web.dev/blog/navigation-preload), and longer on slow devices. The `navigationPreload` feature sends the page request in parallel with startup. Since Chrome 123, in 2024, a site can also [declare routes that skip the worker](https://developer.chrome.com/blog/service-worker-static-routing). Ship a service worker with a tested way to remove it, because a faulty one can keep serving broken pages after the server has been fixed.

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/cache-and-outbox-en.svg" title="View full size"><img src="/images/field-notes/browsers-and-mobile-apps/cache-and-outbox-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Reads fall through memory, a service worker cache or local database, and the HTTP cache on disk before they reach the network. Each step costs more time and has its own rule for freshness. Writes take a separate path. One local transaction updates the visible record and adds an operation to the outbox. When a connection is available, the outbox sends the operation with an idempotency key. The server accepts it, rejects it and causes a rollback, or gives no answer, which leads to a delayed retry with the same key." /></a>
  <figcaption>Figure 2. Reads look for the nearest acceptable copy. Writes are recorded on the device first and leave the outbox only after the server gives a definite answer. The latencies are typical magnitudes.</figcaption>
</figure>

## What changes in a native app

A native app talks to the same servers and lives under different rules. It chooses its own network library, stores data in files that the system does not evict without warning, and can ask the operating system to run code later. In return it gives up the browser's update model, and the operating system can stop it at any time.

The network stack is part of the app's design. On iOS, `URLSession` manages connections, caching, and HTTP versions, and has supported HTTP/3 since iOS 15. It defaults to [six HTTP/1.1 connections per host for each session](https://developer.apple.com/documentation/foundation/urlsessionconfiguration/httpmaximumconnectionsperhost). On Android, many apps use OkHttp. Its connection pool keeps [up to five idle connections for five minutes](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/ConnectionPool.kt) by default, and its [protocol list](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/Protocol.kt) states that it does not implement HTTP/3 itself. Cronet, which is Chromium's network stack packaged as a library, adds [HTTP/3 over QUIC](https://developer.android.com/develop/connectivity/cronet). In every case the pool belongs to a client object. An app that builds a new client for each request pays for DNS, TCP, and TLS every time, and it can leave idle sockets behind. One shared client per process fixes both.

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="Browser and mobile app compared as system clients">

| Concern | Browser | Mobile app |
| --- | --- | --- |
| Network stack | Fixed by the browser. Six HTTP/1.1 connections per host in Chromium, HTTP/2 and HTTP/3 where the server offers them. | Chosen by the app. `URLSession` on iOS, OkHttp or Cronet on Android. Limits, timeouts, and protocol support are configurable. |
| Cross origin rules | The same origin policy applies. A JSON or authorized call to another origin needs a preflight. | No same origin policy and no preflight. The server alone decides who may call. |
| HTTP cache | On by default and partitioned by top level site. | Shared `URLCache` on iOS. OkHttp has no response cache until the app supplies one. |
| Durable local data | IndexedDB and Cache API, subject to quota and eviction. Safari applies a cap of seven days of use without interaction. | SQLite and files in the app's sandbox. They last until uninstall or until the user clears them. |
| Background work | Timers in a hidden Chrome tab can drop to one check per minute after five minutes. Pages can be frozen or discarded. | iOS suspends soon after the app leaves the screen. Android defers work in Doze and can kill cached processes. |
| Release and rollback | The next page load gets new code. Open tabs and service workers can lag for days. | Store review, staged rollout, and user choice. An installed version cannot be recalled. |
| Secrets | `HttpOnly` cookies hide a session from scripts. There is no safe place for a long lived token that scripts can read. | Keychain or Android Keystore, with hardware protection on many devices. |
| Identity of the client | Any program can imitate a browser. | App Attest and Play Integrity provide evidence about the app and device. |
| Field data | Performance APIs and Core Web Vitals. Pages that fail before the script loads report nothing. | Store vitals, crash reports, and custom telemetry. Reports can arrive hours later. |

</div>

A WebView, which embeds a browser engine inside an app, combines both columns. The page is subject to browser rules and eviction, while the shell around it is subject to store releases and app suspension. Teams that adopt one should plan for both sets of limits.

## A radio that sleeps and an address that moves

A phone's cellular radio spends most of its time in a low power state. To send data it must exchange control messages with the network and enter a connected state. After the last packet it stays connected for several more seconds in case more traffic follows. This state machine is called Radio Resource Control (RRC), and the waiting period is called the tail.

Two studies put numbers on it. A 2012 measurement of a US 4G network found [260 ms to connect and an 11.6 second tail](https://www-users.cse.umn.edu/~fengqian/paper/lte_mobisys12.pdf), with the phone drawing about 1.06 W during that tail. A 2021 study of commercial 5G in the US measured [tails of about 10 seconds](https://www-users.cse.umn.edu/~fengqian/paper/5g_sigcomm21.pdf) on the networks it tested. One operator's standalone 5G network also used an intermediate state called `RRC_INACTIVE`, which saves power and shortens the return to service. Operators configure these timers, so the values vary by network.

The tail makes small, frequent requests expensive. Using the 2012 figures, each isolated request costs about 12 J in tail energy no matter how few bytes it carries. An app that polls once a minute for an hour pays for 60 tails, about 1.4 percent of a 15 Wh battery, which holds 54,000 J.

```math
\begin{gathered}
E_{\text{tail}} = 1.06\ \text{W} \times 11.6\ \text{s} \approx 12.3\ \text{J} \\
\frac{60 \times 12.3\ \text{J}}{54{,}000\ \text{J}} \approx 1.4\%
\end{gathered}
```

Grouping the same work into four batches an hour costs about 49 J in tails. The absolute numbers belong to 2012 hardware. The shape still applies, and [Android's guidance](https://developer.android.com/develop/connectivity/network-ops/network-access-optimization) recommends batching and prefetching for the same reason. A request that travels while the radio is already awake adds little energy, so the best time to send low priority telemetry is right after something the user asked for.

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/radio-and-lifecycle-en.svg" title="View full size"><img src="/images/field-notes/browsers-and-mobile-apps/radio-and-lifecycle-en.svg" width="640" height="1010" loading="lazy" decoding="async" alt="Top: a power trace over about 16 seconds. The radio wakes in about 260 ms, transfers briefly, and stays at high power through an 11.6 second tail. Middle: a phone moves from Wi-Fi to cellular. A TCP connection is tied to the old address, so it stops working and a new one needs fresh handshakes. A QUIC connection validates the new path and continues under the same connection ID. Bottom: an app goes from foreground to background, suspended, and terminated. A request in ordinary memory is lost, while a background transfer or a stored outbox entry survives." /></a>
  <figcaption>Figure 3. Three clocks run under a mobile request: the radio's tail, the lifetime of the current network path, and the time the operating system allows after the app leaves the screen. Radio values come from the 2012 LTE study.</figcaption>
</figure>

### Changing networks in the middle of a request

A TCP connection is identified by the addresses and ports at both ends. When a phone leaves the driver's depot and moves from Wi-Fi to cellular, its address changes, and packets sent from the new address do not belong to the old connection. The operating system may report an error at once, or the app may wait for a timeout on a path that no longer exists. Either way the app needs a new connection with new handshakes, and any request in flight has an unknown outcome.

QUIC identifies a connection by an ID carried in its packets. After the client moves, the server sends a challenge to the new address, the client answers, and the same streams continue. [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html#section-9) sets the conditions. Migration cannot begin before the handshake is confirmed. The server can disable it. Congestion control starts over on the new path because the old estimate no longer applies, so a large download slows down before it recovers. The load balancer also has to route packets by connection ID, since the addresses it would otherwise hash have changed. On Android, connection migration is [an option the app sets](https://developer.android.com/reference/android/net/http/ConnectionMigrationOptions.Builder) with its own platform default, so test it on real devices before relying on it.

Multipath TCP takes another approach and lets one connection use several network paths. iOS exposes it through `URLSession`, with a handover mode for moving between Wi-Fi and cellular, and [the server has to support it too](https://developer.apple.com/documentation/foundation/improving-network-reliability-using-multipath-tcp).

An online indicator from the operating system describes an interface. A hotel Wi-Fi network with a sign in page and a garage with one bar of signal can both count as connected. Use the signal as a hint to try again soon, and let the result of a real request decide whether the service is reachable. iOS offers `waitsForConnectivity`, which holds a new request until a usable path appears. It [covers only the time before a connection is established](https://developer.apple.com/documentation/foundation/urlsessionconfiguration/waitsforconnectivity), and a connection that drops later still returns an error.

## The operating system can end your request

On a server, a process that starts a request normally lives long enough to read the answer. On a phone that assumption fails several times a day.

When an iOS app moves to the background, its delegate has [five seconds to finish and return](https://developer.apple.com/documentation/uikit/extending-your-app-s-background-execution-time), and the app is suspended shortly afterward. A suspended app keeps its memory and runs no code. It can ask for extra time to complete a critical task. For periodic refresh, the system chooses the moment and allows [up to 30 seconds](https://developer.apple.com/documentation/backgroundtasks/choosing-background-strategies-for-your-app). Large transfers belong in a background `URLSession`, which [a separate system process carries out](https://developer.apple.com/documentation/foundation/downloading-files-in-the-background) while the app is suspended. iOS 26, released in 2025, added [`BGContinuedProcessingTask`](https://developer.apple.com/documentation/backgroundtasks/bgcontinuedprocessingtask) for long jobs that a person starts and can watch or cancel.

Android ranks processes by importance and [kills cached ones when memory is needed](https://developer.android.com/guide/components/activities/process-lifecycle). When a device sits unplugged and still with its screen off, [Doze](https://developer.android.com/training/monitoring-device-state/doze-standby) cuts network access and defers jobs to maintenance windows that grow further apart. `WorkManager` stores a job so that it survives process death and restarts. Its [shortest repeat interval is 15 minutes](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work), and the actual time depends on the system. Apps that target Android 15 or later get [six hours in any 24 for data sync foreground services](https://developer.android.com/about/versions/15/behavior-changes-15). The direction on both platforms has been the same for years. Background execution is granted for a stated purpose and a limited time.

Browsers behave similarly. Chrome checks timers in a hidden page once per second, and [once per minute after the page has been hidden for five minutes](https://developer.chrome.com/blog/timer-throttling-in-chrome-88) if certain conditions hold. A page can also be [frozen or discarded](https://developer.chrome.com/docs/web-platform/page-lifecycle-api) without a final event. Save state when the page becomes hidden, because an unload event may never fire. A request that must outlive the page can use `fetch` with `keepalive`, with a body limited to [64 KiB](https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#keepalive).

These rules lead to one practical test. For each operation, decide what remains if the process disappears on the next line of code. If the answer is only an in memory callback, the operation is lost.

## Writes that survive a bad network

Return to the driver in the garage. The tap has to produce immediate feedback, survive the loss of the process, and take effect exactly once from the customer's point of view. A common design combines three mechanisms: an optimistic update, a stored queue called an outbox, and an idempotency key.

```ts
async function markDelivered(stopId: string) {
  const op = {
    id: crypto.randomUUID(),
    stopId,
    type: "delivered",
    baseVersion: await db.stops.version(stopId),
  };
  await db.transaction(async (tx) => {
    await tx.outbox.put({ ...op, attempts: 0, nextAttemptAt: 0 });
    await tx.stops.setPending(stopId, "delivered");
  });
  scheduler.requestDrain();
}

async function drain() {
  for (const op of await db.outbox.dueInOrder(Date.now())) {
    const result = await send(op, { "Idempotency-Key": op.id });
    if (result.kind === "accepted") {
      await db.settle(op, result.stop);
    } else if (result.kind === "rejected") {
      await db.rollBack(op, result.reason);
    } else {
      const cap = Math.min(300_000, 1_000 * 2 ** op.attempts);
      await db.outbox.defer(op.id, Date.now() + Math.random() * cap);
      return; // later edits stay behind this one
    }
  }
}
```

The local transaction is the heart of it. The visible change and the queued operation commit together, so the screen can never show a delivery that the app has forgotten to send. The screen reads from the local database and should mark the stop as pending until the server answers. A driver who sees a plain check mark will assume the office can see it too. [Android's guide to offline first apps](https://developer.android.com/topic/architecture/data-layer/offline-first) uses the same structure, with the local database as the source of truth for the interface.

The operation gets its identifier when the user acts, before the first attempt. Every retry carries the same one, including retries after a restart. If the server committed the delivery and the response was lost, the second attempt finds the stored result and returns it. An identifier generated inside `send` would turn each retry into a new delivery. The header name `Idempotency-Key` is widely used by payment APIs. Its [standardization at the IETF](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/) was still at draft stage in November 2026. The server must keep keys for longer than the client may stay offline. A 24 hour window fails a phone that spends the weekend in a drawer.

Only one drain may run at a time, and each operation has three possible endings. An acceptance replaces the local guess with the server's record. A rejection rolls the change back and tells the driver why, because the driver may have left the building already. No answer leads to another attempt later. Transport libraries can also retry without asking. OkHttp, for example, [recovers from stale pooled connections by default](https://github.com/lysine-dev/okhttp/blob/master/okhttp/src/commonJvmAndroid/kotlin/okhttp3/OkHttpClient.kt). An idempotency key protects against those attempts as well.

### Conflicts need a product decision

While the driver was offline, a dispatcher may have reassigned the stop. The `baseVersion` field lets the server notice that the driver acted on an older copy. What happens next depends on the meaning of the data. A delivery is a fact about the physical world and should be recorded even if the stop moved to another route. Two edits to a free text note may need a merge or a choice by a person. For a notification setting, keeping the last write is usually acceptable. Last write wins relies on comparing times, and device clocks can be wrong by minutes, so use a version or a server timestamp for ordering.

### Millions of clients can act as one

A client retry looks harmless on one phone. Across a fleet it becomes a load pattern. Suppose two million apps hold a connection to a gateway and the gateway restarts. If all of them reconnect within one second, the replacement faces two million handshakes per second. Spreading the attempts at random over five minutes brings the average down to about 6,700 per second.

```math
\frac{2{,}000{,}000}{300\ \text{s}} \approx 6{,}667\ \text{s}^{-1}
```

The same burst follows a push notification that opens every app, a timer that fires at the top of the hour, or a mobile network that recovers in one city. Put randomness into every schedule, honor `Retry-After`, and cap the number of attempts. A bad retry policy on a server can be fixed in minutes. In an app it stays in the field for as long as people keep that version, so let the server adjust the interval remotely. [Retries in Production](/field-notes/retries/) covers backoff and retry budgets, and [Timeouts in Production](/field-notes/timeouts/) covers how to choose a limit for each attempt.

## Keeping a local copy current

Once the client holds data, it needs a way to learn about changes. Fetching everything again is a reasonable start for a route with 40 stops. For a dispatcher watching 20,000 parcels it wastes bandwidth on rows that did not change.

Delta sync asks for changes since a position. The server returns changed records, the identifiers of deleted ones, and an opaque cursor for the next call:

```json
{"changes":[{"stop":"S-204","version":7,"status":"delivered"}],"deleted":["S-198"],"next":"c_90418","more":false}
```

Three details decide whether this works. Deletions have to be sent explicitly, since a missing record looks the same as an unchanged one. The client must save the changes and the new cursor in one transaction, or a crash between them loses updates. The server cannot keep its change history forever, so it needs a response that means the cursor is too old and the client must download a new snapshot. A cursor also makes pagination stable. With page numbers, a row inserted at the top shifts every later page and causes a duplicate or a gap.

The other half of the problem is timing. The channel that announces a change can be separate from the call that fetches it, and that separation makes the system easier to operate. A lost announcement then costs only delay, because the next sync finds the change anyway.

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="Channels for delivering updates to clients">

| Channel | What it costs the client | Where it fits |
| --- | --- | --- |
| Polling every N seconds | A request per interval, and a radio tail each time on cellular. Average delay is half the interval. | Data that may be a minute old, and screens open for a short time. |
| Long polling | One held request at a time and a reconnect after each answer. | Environments where only plain HTTP works. |
| Server-Sent Events (SSE) | One open response, with automatic reconnect in browsers. Traffic flows from server to client. | Live dashboards, feeds, and generated text. |
| WebSocket | An open connection with heartbeats that can keep the radio active. The app must handle reconnects and missed messages. | Frequent traffic in both directions while the app is visible. |
| APNs or FCM push | One connection for the whole device, managed by the operating system. Delivery is best effort. | Alerts and hints to a phone whose app is suspended. |

</div>

A suspended app cannot keep its own socket working, which is why mobile platforms run one shared push connection for all apps. Apple describes the Apple Push Notification service (APNs) as [best effort](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns) and advises against sending more than [two or three silent background notifications per hour](https://developer.apple.com/documentation/usernotifications/pushing-background-updates-to-your-app). Firebase Cloud Messaging (FCM) can delay [normal priority messages while a device is in Doze](https://firebase.google.com/docs/cloud-messaging/android-message-priority). Treat a push as a reason to sync, and keep the data itself behind an authenticated API. A typical app uses a WebSocket or SSE while visible, push while suspended, and a delta sync whenever it returns to the foreground. [Long Polling](/field-notes/long-polling/), [Server-Sent Events](/field-notes/server-sent-events/), and [WebSocket](/field-notes/websocket/) have their own articles.

## Drawing the boundary with the backend

Backend services are usually divided by business domain. Screens are divided by what a person needs at one moment. The driver's stop screen shows a parcel, a customer, delivery instructions, a photo, and messages, and each may come from a different service.

If the app calls seven services in three dependent stages at 80 ms RTT, the network alone takes 240 ms. If every call succeeds independently 99 percent of the time and all seven are required, the screen is complete only about 93 percent of the time. An aggregating endpoint makes one 80 ms trip across the public network and performs the three stages inside the data center, where each may take 2 ms. It can also return a partial result that names the missing piece, so the screen can show the address while messages are down.

Payload size has the same shape. A list of 50 stops at 12 KB per full record is 600 KB, which takes 2.4 seconds on a 2 Mbit/s link. If the list screen needs only 400 bytes per stop, the response is 20 KB and takes 0.08 seconds. Fetching too much wastes transfer time, and fetching too little adds round trips.

The Backend for Frontend (BFF) pattern gives each kind of client its own server component, owned by the team that builds that client. SoundCloud's engineers [described it in 2015](https://philcalcado.com/2015/09/18/the_back_end_for_front_end_pattern_bff.html), and [Sam Newman's account](https://samnewman.io/patterns/architectural/bff/) covers its main cost, which is duplicated logic across BFFs. A BFF should hold presentation and aggregation. When business rules move into it, two clients can enforce different rules.

GraphQL lets the client name the fields it wants and resolves them on the server. Facebook built it for its native apps in 2012, and [reported in 2015](https://engineering.fb.com/2015/09/14/core-infra/graphql-a-data-query-language/) that it served millions of requests per second from nearly 1,000 shipped versions of its applications. It suits many screens over one connected data model. In exchange, the server has to limit query cost, batch its lookups, and work without the URL based caching that `GET` provides, unless it uses stored queries. For a company with one app and four screens, a few aggregate endpoints do the same job with less machinery.

<figure>
  <a href="/images/field-notes/browsers-and-mobile-apps/client-boundary-en.svg" title="View full size"><img src="/images/field-notes/browsers-and-mobile-apps/client-boundary-en.svg" width="640" height="1020" loading="lazy" decoding="async" alt="Top: an app calls seven services directly in three dependent stages across the public network. Network time is 240 ms, and all seven succeed 93.2 percent of the time. Middle: web, app version 2.0, app version 1.5, and app version 1.2 call two backends for frontends. These fan out inside the data center, so the client makes one 80 ms round trip. Bottom: the boundary handles version differences with additive fields, idempotency keys, retry delays set by the server, and a minimum supported version." /></a>
  <figcaption>Figure 4. An aggregating backend moves dependent calls onto a fast network and gives old app versions a stable contract. It also adds a service that someone has to run.</figcaption>
</figure>

### Every version you ever shipped is still a client

A website can replace its code on the next page load. A mobile release passes store review and then waits for each device to install it. Apple's phased release reaches [1, 2, 5, 10, 20, 50, and 100 percent of users with automatic updates over seven days](https://developer.apple.com/help/app-store-connect/update-your-app/release-a-version-update-in-phases/). It can be paused, and a version already on a phone stays there. Google Play supports [staged percentages and a halt](https://support.google.com/googleplay/android-developer/answer/6346149). Neither store can roll a device back to the previous build, so the repair for a bad release is another release.

Old versions linger. If an app has 10 million installs and 3 percent run a version more than a year old, a breaking API change affects 300,000 people. The server contract therefore has to grow by addition. Add optional fields, keep the meaning of existing ones, and never reuse a retired name. Clients must ignore fields they do not recognize and must have a defined behavior for unknown enumeration values. An app that crashes on a new delivery status turns a routine server deployment into an outage.

Feature flags and remote configuration return some control. Ship new code disabled, enable it for a small group, and turn it off from the server if errors rise. The flag service must not become a startup dependency, so cache the last known values and bundle safe defaults. Keep one more mechanism in reserve. A minimum supported version, checked at startup, lets the server ask very old apps to update. Android provides an [immediate update flow](https://developer.android.com/guide/playcore/in-app-updates) for this. Build it into the first release, because it cannot be added to versions that are already installed.

The web has a milder form of the same problem. A tab opened on Monday runs Monday's code on Friday. After a deployment it may request a script chunk that no longer exists. Keep old assets available for at least as long as tabs stay open, and send the build version with each API call so the server can tell the client to reload.

## Trust ends at the server

Everything shipped to a device can be read and changed by its owner. A person can decompile an app, edit JavaScript in a console, or replay a request with a different account number. Validation on the client improves the experience. The server has to repeat every check that protects data or money, and a secret embedded in an app should be considered public.

For the web, the central question is what an attacker can take if one malicious script runs on the page. A token in `localStorage` can be copied and used from anywhere. A session cookie marked `HttpOnly` cannot be read by scripts, although the script can still send requests while the page is open. Because browsers attach cookies automatically, cookie sessions need protection against cross site request forgery through `SameSite` and, for sensitive actions, a token check. In August 2026 the IETF published [RFC 10017](https://www.rfc-editor.org/rfc/rfc10017.html), best current practice for OAuth in browser applications. It strongly recommends an architecture for business and sensitive applications in which a backend holds the OAuth tokens and the browser holds only a cookie. That backend is also called a BFF, and one service can play both roles.

Native apps have better storage. Keychain and Android Keystore keep credentials away from other apps, and [Android Keystore can hold keys in hardware that never releases them](https://developer.android.com/privacy-and-security/keystore). Malicious code inside the app's own process can still ask for a signature. [App Attest](https://developer.apple.com/documentation/devicecheck/establishing-your-app-s-integrity) and [Play Integrity](https://developer.android.com/google/play/integrity/overview) give the server evidence that a request came from a genuine app. Use the result as one input to a risk decision, because some legitimate devices cannot produce it.

Certificate pinning is disputed. It makes an app accept only specific keys, which blocks interception by a certificate the device would otherwise trust. It can also disconnect every installed copy when a certificate changes. Android's documentation [does not recommend it](https://developer.android.com/privacy-and-security/security-ssl), and Apple says it is [unnecessary in most cases](https://developer.apple.com/news/?id=g9ejcf8y). An app with a regulatory need to pin should pin to certificate authority keys, include a backup key, and set an expiration date.

## What breaks

Client failures are hard to see from the server because many of them end before a request arrives. The table lists the ones that deserve a test before release.

<div class="table-scroll client-table" tabindex="0" role="region" aria-label="Client failure scenarios">

| Failure | How it appears | What limits the damage |
| --- | --- | --- |
| Response lost after commit | The app shows an error and the server has the write. A second tap creates a duplicate. | An operation ID created at the tap, stored on the device, and honored by the server. |
| Process killed during a request | The user's action vanishes with no error anywhere. | Commit to the outbox before sending. Test by killing the app at each step. |
| Network connected but unusable | Requests hang and spinners never end. | A deadline for each request, cached content, and a visible offline state. |
| Fleet wakes in unison | A traffic spike after an outage, a push, or the top of an hour. | Jitter in every timer, `Retry-After`, and load shedding at the edge. |
| Cache outlives a deployment | Old HTML asks for deleted scripts, or an old service worker serves old pages. | Hashed file names, `no-cache` on HTML, retained assets, and a worker removal path. |
| Expired session on many calls | Ten parallel requests get `401` and start ten token refreshes. With rotating tokens, most of them fail. | One shared refresh that the other requests wait for. |
| Poison item in the outbox | One invalid operation blocks every later one. | Classify permanent rejections, move them aside, and show them to the user. |
| Wrong device clock | Valid certificates and tokens look expired, and edits sort incorrectly. | Server time for ordering and expiry, with an estimated offset on the client. |
| Schema change on upgrade | The app crashes at launch while migrating its local database. | Migration tests from every supported version, and the ability to rebuild from the server. |
| Storage evicted | A returning user starts with an empty database and a missing queue. | Treat browser data as rebuildable and send queued writes early. |

</div>

A crash at launch is the most severe entry. An app that fails before it reads remote configuration cannot be repaired by a flag, and the person sees only an icon that does not open. Keep startup code small, fetch configuration early, and consider a safe mode that skips optional features after two failed launches in a row.

## How the design changes with scale

A small product can use a server rendered site or a simple app, one API, HTTP caching with correct headers, and one shared network client. Reads go to the server, and failed writes show a retry button. The most valuable investment at this stage is in things that are hard to add later: stable identifiers for operations, tolerant parsing, a version header on every request, and a minimum version check.

A growing product meets variety. There are more screens, more services, and more old versions. This is the point at which aggregate endpoints or a BFF pay for themselves, along with feature flags, staged rollouts, and field measurements. Local storage helps when people revisit the same data or work with poor coverage. An app that people open twice a year gains little from offline sync.

A large product has fleets on both sides. Client behavior is now a source of load, so polling intervals, retry limits, and prefetch rules become server controlled settings with owners. A one second reduction in a refresh interval can require a capacity review. API changes need data on which versions still call each field. Mobile teams split the app into modules and guard a shared startup budget, since every team would like to initialize its library first.

At global scale, the median user's network differs from the engineering team's. A phone sold for a low price in a region with 300 ms RTT can be the common case. Teams respond by terminating connections close to users, serving smaller images and bundles, and testing on slow devices. Regional failure also reaches the client. An app that caches a resolved address or a regional hostname can keep calling a failed region long after DNS has moved. [DNS Resolution, Caching, and Failure in Production](/field-notes/dns-resolution-caching-and-failure/) explains those delays.

## Operating code on other people's devices

A server dashboard can show 99.99 percent success while users stare at a blank page. Requests that never arrived are absent from server logs. Measurement has to begin on the device, a practice called Real User Monitoring (RUM).

For the web, the common baseline is Core Web Vitals. Largest Contentful Paint (LCP) measures when the main content appears and should be at most 2.5 seconds. Interaction to Next Paint (INP) measures the delay from an interaction to the next frame and should be at most 200 ms. Cumulative Layout Shift (CLS) measures unexpected movement and should be at most 0.1. Each is judged at the [75th percentile of page visits, separately for mobile and desktop](https://web.dev/articles/vitals). INP [replaced First Input Delay in March 2024](https://web.dev/blog/inp-cwv-launch), because the older metric looked only at the first interaction and ignored the time spent handling it. Safari 26.2, released in December 2025, [added support for the LCP and INP measurements](https://web.dev/blog/lcp-and-inp-are-now-baseline-newly-available). Before that, sites had no such data from iPhones, so a trend line that starts to include them can move without any change in the site.

Google Play judges apps by [user perceived crash and unresponsive rates](https://developer.android.com/topic/performance/vitals). An app that exceeds 1.09 percent of daily users for crashes or 0.47 percent for unresponsiveness can lose visibility in the store. Alongside those, record cold start time, the share of cached screens, outbox depth and age of the oldest item, sync cursor age, and the number of active versions.

Attribution needs a breakdown on the client. For each request, record queue time, DNS, connection setup, time to first byte, download, and parsing, along with the protocol, network type, connection reuse, and app version. A trace ID created on the device ties that record to server spans. If the server took 40 ms of a 900 ms request, more database work will not help the user. OpenTelemetry can carry this context end to end. Its Browser SDK had [its first release in May 2026](https://opensource.datadoghq.com/otel-news/2026/05/), and the project's documentation still labels [browser instrumentation experimental](https://opentelemetry.io/docs/languages/js/getting-started/browser/). Plan for changes in the data format.

Client telemetry has a survivorship problem. If 2 percent of page loads fail before the monitoring script starts, those users contribute nothing, and the average looks better on the worst days. A faster site can even appear slower, because people on weak networks begin to stay long enough to be counted. Compare the number of page requests at the edge with the number of reports received, and watch the gap. Mobile reports have a delay as well. A crash is often uploaded at the next launch, so a new version can look healthy for its first hours.

Sampling and privacy limit what may be collected. Drop URLs' query strings and identifiers before upload, sample high volume events, and send reports with other traffic so that monitoring does not keep the radio awake.

## What large deployments have shown

Uber described in 2019 how it replaced TCP with an early version of QUIC in its rider and driver apps. Its measurements on mobile networks had found that the slowest retransmissions took almost 30 seconds. The company placed Cronet beneath the existing OkHttp interface, so application code did not change, and kept OkHttp where Cronet failed to load. It reported [10 to 30 percent lower tail latency for HTTPS traffic](https://www.uber.com/us/en/blog/employing-quic-protocol/). The transferable idea is the seam. A stable interface around the network stack let the company compare two transports in production and fall back.

Facebook reported in 2020 that QUIC carried more than 75 percent of its internet traffic, and that people in its app saw [6 percent fewer request errors and 20 percent lower tail latency](https://engineering.fb.com/2020/10/21/networking-traffic/how-facebook-is-bringing-quic-to-billions/) than with HTTP/2. Both reports come from companies with mobile traffic over difficult networks and staff to tune the transport.

Delivery Hero's experience, [presented in October 2026](https://www.devclass.com/devops/2026/10/31/http/3-is-faster-with-some-work-and-help-from-cloudflare/5306786), shows the other side. HTTP/3 cut handshake latency by 51 percent and the response time of the home screen by 17 percent. Cronet, however, took about 800 ms to initialize at the 90th percentile, which consumed much of the gain at startup until the team overlapped that work with other tasks. Some lossy regions became slower, which the team attributed to the congestion control algorithm on the server side. A protocol upgrade includes its library's startup cost, the server's congestion control, and a fallback for networks that block UDP. Measure by region before enabling it everywhere.

Slack found that its desktop client made a history request for every channel at startup. The team added a single endpoint that returned unread counts for all channels and loaded message history only when needed. Load time fell [by 10 percent overall and by 65 percent for its largest test teams](https://slack.engineering/making-slack-faster-by-being-lazy/). The improvement came from changing what the client asked for.

## Recent developments

The past few years have brought new tools for hiding latency, along with stricter limits on what clients may do. They differ in maturity.

**Established practice.** Browsers can keep a complete page in memory when the user leaves it and restore it instantly on return. This is the back/forward cache, or bfcache. Chrome's data shows that [one in five page visits on mobile and one in ten on desktop](https://web.dev/articles/bfcache) are back or forward moves. Pages sent with `Cache-Control: no-store` used to be excluded, and that rule alone kept about 17 percent of these visits on mobile out of the cache. Chrome [relaxed the rule in March and April 2025](https://developer.chrome.com/docs/web-platform/bfcache-ccns) for pages where it considers this safe. Closing connections when a page is hidden and avoiding `unload` handlers keeps a page eligible.

**Emerging practice.** The Speculation Rules API lets a page tell the browser which links to fetch or fully render before the user follows them. Shopify enabled a conservative form for its storefronts in June 2025, starting the fetch when the user presses down on a link. It measured [average improvements of 130 ms on desktop and 180 ms on mobile](https://performance.shopify.com/blogs/blog/speculation-rules-at-shopify). Cloudflare reported [45 percent lower LCP on successful prefetches](https://blog.cloudflare.com/introducing-speed-brain/), a figure that covers only the visits where the guess was right. Wrong guesses cost bandwidth and server work, and rendering a page early can run its analytics for a visit that never happens. Support is [still limited](https://developer.mozilla.org/en-US/docs/Web/API/Speculation_Rules_API), mostly to browsers based on Chromium, so treat it as an enhancement.

**A mixed record.** Early Hints, HTTP status 103, lets a server name critical resources while it is still preparing the page. In Cloudflare's 2022 lab tests, desktop LCP improved [by about 6 percent at the median and 16 percent at the 75th percentile](https://blog.cloudflare.com/early-hints-performance/). Shopify's 2025 field data showed modest gains on desktop and [worse results on mobile](https://performance.shopify.com/blogs/blog/early-hints-at-shopify), most clearly when four or more resources were preloaded. The studies differ in pages, devices, and method, and both can be right. Preloading spends scarce bandwidth on a guess. Run your own experiment, and start with one or two resources.

**New security defaults.** Device Bound Session Credentials tie a login to a key in the device's hardware, so a stolen cookie soon stops working elsewhere. Google announced [public availability in Chrome 146 on Windows in April 2026](https://blog.google/security/protecting-cookies-with-device-bound-session-credentials/). Servers must add registration and refresh endpoints, and other clients continue with ordinary cookies.

**Still debated.** Local first software treats the copy on the device as primary and syncs in the background. The idea was [set out by Ink & Switch in 2019](https://www.inkandswitch.com/essay/local-first/), and its strict form lets data outlive the company that made the app. The production systems most often cited are more centralized. A [review of the sync engines at Linear, Figma, and Asana](https://stack.convex.dev/object-sync-engine) found that all three keep the authoritative copy on a server. A sync engine makes ordinary interactions immediate. It also moves authorization, schema migration, and partial replication into a layer that few teams have operated before. It fits applications in which people work for hours on a bounded set of data.

Running language models on the device follows a similar pattern. It removes a round trip and keeps input local. The hardware floor is high for now. Chrome's built in foundation model [requires a desktop computer, 22 GB of free storage, and either more than 4 GB of video memory or 16 GB of RAM](https://developer.chrome.com/docs/ai/get-started). An application that uses it needs a server fallback, which means operating both paths.

These developments change implementation choices. The underlying constraints remain. Light still takes time to cross an ocean, background execution is still a grant from someone else, and a server still has to check what a client claims.

## Trade-offs

A web application is preferable when reach, instant updates, and links matter more than deep device access. A native app earns its extra release cost when people use it daily, work offline, or need reliable background transfers and notifications. Many products need both, and the parts worth sharing are the API contract and the rules on the server. Sharing interface code is a separate decision with its own costs.

Rendering on the server puts content in the first response and suits pages that are read once. Rendering on the client suits long sessions in which the application shell is loaded once and only data changes. Doing both adds hydration, the step in which JavaScript attaches to HTML that is already visible. During hydration a page can look ready and ignore taps, which INP records.

Optimistic updates trade certainty for speed. They fit actions that almost always succeed and are easy to reverse, such as marking a message as read. For a payment or the last seat on a flight, show the pending state plainly and wait for the server.

Each step toward a richer client buys latency and availability with consistency and operational work. A cached read can be stale. An offline write can conflict. A local database needs migrations. Prefetching buys speed with other people's data plans. Take each step when a measured problem justifies it.

## Common misconceptions

**"The API is fast, so the app is fast."** The server's 40 ms can sit inside a 900 ms interaction made of radio wake up, handshakes, queued requests, parsing, and rendering.

**"HTTPS and a hidden endpoint keep the API private."** Anyone can inspect traffic from their own device. TLS protects data from people between the client and the server. The user is at one end.

**"A `no-cache` response is never stored."** It may be stored and must be checked before reuse. `no-store` is the directive that forbids storage.

**"HTTP/3 makes every app faster."** It helps most with handshakes, loss, and network changes. On a stable, warm connection the difference can be small, and a poor configuration can make it slower.

**"If the request timed out, it did not happen."** The timeout describes the client's wait. The server may have committed the write.

**"We can fix it in the next release."** Some users will never install the next release. Plan for the current version to run for years.

## Rules of thumb and their limits

Acknowledge every tap from local state within 100 ms. This applies to feedback, and the wording must still be honest about what the server has confirmed.

Use one shared network client per process and one origin where possible. Separate clients make sense when large downloads would starve interactive calls.

Aim for one round trip per screen. A screen that streams its slow parts separately can break this rule and feel faster.

Give each write an identity before it leaves the device. Reads and naturally idempotent updates can do without one.

Put a server controlled setting behind every timer, retry, and prefetch in a mobile app. Keep the number of settings small enough to test.

Prefer batching to polling, and push to both when the app is suspended. A person looking at a live map still needs a stream.

Test on a slow phone, on a real cellular network, with the app killed halfway. Emulated throttling misses radio wake up, network handover, and thermal limits.

## How experienced engineers look at it

An engineer new to this area usually starts with the request, and asks how to make it succeed. A senior engineer looks at the states around it, including pending, unknown, stale, and rejected, and makes sure each has a visible form and a way out. A staff engineer looks at the fleet and at time. The relevant facts are how many versions are live, what they do when the service is down, and how long a mistake would remain in the field.

A design review can work through a short list. Identify where each piece of state lives and which copy wins. Establish what the user sees when the device is offline and what survives a killed process. Name the smallest unit that can be rolled back, and the group affected when it cannot. Estimate the traffic if every client reconnects at once. Find out which behavior can be changed without a release. State how the team will learn about a failure that produces no request.

The same people also ask whether the machinery is needed. A sync engine, a BFF for each platform, and a service worker are all commitments to operate more software. If the users have reliable networks and the data is small, correct cache headers and a good loading state may be the whole answer. The design to prefer is the one whose failure modes the team can explain and test.

## A replica with a borrowed runtime

It helps to picture a browser tab or a mobile app as a replica with a borrowed runtime. It is a replica because it holds a copy of data that can be stale, accepts writes that can conflict, and catches up over an unreliable link. Its runtime is borrowed because the operating system or browser decides when it runs, how long it may use the network, and when its storage disappears. The team that wrote it cannot restart it, log in to it, or upgrade it on command.

Four checks follow from that picture. Know which copy of the data is authoritative. Record intent on the device before using the network. Assume the process can stop after any line. Assume that every version ever shipped will call the server tomorrow.

The driver in the garage now has a better system. The tap updates the screen in the next frame, and the delivery sits in a local database with its own identifier. The phone sends it when the signal returns, even if the app was closed in between. The dispatcher's console receives a hint, fetches the change, and shows the stop as delivered. The server has recorded it once.

## Further Reading

- [Inside look at modern web browser](https://developer.chrome.com/blog/inside-browser-part1) is a four part illustrated tour of Chrome's processes, page loads, rendering, and input handling.
- [Chromium process model and site isolation](https://chromium.googlesource.com/chromium/src/+/main/docs/process_model_and_site_isolation.md) states which protections apply on each platform, including the weaker ones on phones.
- [HTTP Caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) is the authority on freshness, validation, and what each `Cache-Control` directive permits.
- [QUIC, RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html) defines connection IDs, path validation, and the exact conditions for connection migration.
- [A Close Examination of Performance and Power Characteristics of 4G LTE Networks](https://www-users.cse.umn.edu/~fengqian/paper/lte_mobisys12.pdf) measures radio states and tail energy, and its method explains why batching works.
- [A Variegated Look at 5G in the Wild](https://www-users.cse.umn.edu/~fengqian/paper/5g_sigcomm21.pdf) repeats that kind of measurement on commercial 5G networks.
- [Choosing background strategies for your app](https://developer.apple.com/documentation/backgroundtasks/choosing-background-strategies-for-your-app) summarizes what iOS allows after an app leaves the screen.
- [Build an offline first app](https://developer.android.com/topic/architecture/data-layer/offline-first) works through local sources of truth, queued writes, and conflict handling on Android.
- [OAuth 2.0 for Browser-Based Applications, RFC 10017](https://www.rfc-editor.org/rfc/rfc10017.html) compares browser token architectures against specific attacks.
- [Pattern: Backends For Frontends](https://samnewman.io/patterns/architectural/bff/) discusses ownership, duplication, and when a general API is enough.
- [Web Vitals](https://web.dev/articles/vitals) defines the field metrics and thresholds used to judge page experience.
- [Local-first software](https://www.inkandswitch.com/essay/local-first/) presents the original argument and is candid about unsolved problems.

<style>
  .prose .client-table > table { min-width: 0; }
  .prose .client-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  @media (max-width: 600px) {
    .prose .client-table > table { table-layout: fixed; }
    .prose .client-table :is(th, td) { padding: 8px 6px; }
    .prose .client-table th:first-child { width: 24%; }
  }
</style>
