---
title: "Content Delivery Networks in Production"
description: "How a CDN picks a nearby site, shares one cached copy among millions of readers, shields the origin from misses, and fails when a key, a purge, or a configuration change goes wrong."
date: 2026-12-28T22:30:00Z
topic: "What Happens During a Web Request"
tags: [cdn, caching, networking, anycast, edge-computing, performance, reliability]
featured: true
draft: false
socialImage:
  src: "/social/content-delivery-networks.png"
  alt: "A visitor reaches a nearby edge site, then a shared shield cache, and only one request in a hundred continues to the origin"
  width: 1200
  height: 630
---

A museum in Oregon puts its collection online. The pages, the scanned paintings, and the visitor accounts all come from one data center near the museum. Visitors in Portland find the site quick. A visitor in Seoul opens the same page and waits about half a second before the first byte of each new connection, although the servers are idle. Then a scan of a rediscovered painting spreads through the news, and 100,000 requests arrive every second for files that almost never change.

The museum has two problems, and they have different causes. The visitor in Seoul is far away. The crowd is asking one building for the same bytes over and over. A content delivery network (CDN) addresses both by placing machines near visitors and letting those machines answer from stored copies. This article explains how a request finds the right machine, how that machine decides whether it may answer, and what happens to the origin, the server that holds the authoritative version, when it may not.

## One building, a global audience

Distance sets a floor that no server can lower. Seoul and Oregon are about 8,500 km apart along the surface of the Earth. Light in optical fiber covers roughly 200 km per millisecond, so a straight cable would give a round trip time (RTT) of about 85 ms. Real cables bend, and real networks hand traffic to each other where contracts allow. Facebook engineers used [150 ms for the round trip between Seoul and Oregon](https://www.usenix.org/sites/default/files/conference/protected-files/srecon15europe_slides_shuff.pdf) in a 2015 talk about this same problem. [Where Network Latency Comes From](/field-notes/where-network-latency-comes-from/) breaks that number into its parts.

A browser pays the round trip several times. A new connection with Transmission Control Protocol (TCP) and Transport Layer Security (TLS) 1.3 needs one round trip for each handshake, and the request itself needs a third. Add 50 ms of work on the server, and the first byte arrives 500 ms after the visitor clicks. This leaves out the Domain Name System (DNS) lookup. A 100 KB image takes longer still, because a new TCP connection starts by sending about 14.6 KB and roughly doubles that amount each round trip. The image needs three such flights, which adds two more round trips and brings the total to 800 ms.

```math
\begin{gathered}
T_{\text{first byte}} = 3 \times 150 + 50 = 500\ \text{ms} \\
T_{\text{100 KB}} = 500 + 2 \times 150 = 800\ \text{ms}
\end{gathered}
```

Buying more servers in Oregon changes the 50 ms and leaves the 750 ms alone.

The crowd creates a different limit. At 100,000 requests per second and 100 KB per response, the building has to send 10 GB every second, which is 80 Gb/s. A server with a 25 Gb/s network card that should run at no more than 60 percent can carry 15 Gb/s, so bandwidth alone calls for six servers. Those can be bought. The link between the building and its internet provider, and the links between that provider and the visitors' networks, are harder to enlarge on the afternoon a painting becomes famous. Traffic from every visitor also squeezes through the same few interconnections, where any congestion delays everyone.

Both limits come from one arrangement. Every byte starts at the same place, even when an identical byte made the same trip a millisecond earlier.

## A reverse proxy solves the easy half

The direct fix is a cache in front of the application. A reverse proxy such as nginx or Varnish accepts requests on behalf of the application, keeps copies of responses, and answers repeated requests from memory or disk. A few lines of configuration can take most of the load off the application. The museum could also rent one server in Seoul, install the same proxy, and point Korean visitors at it. The images could move to object storage, which has far more bandwidth than the museum's own link.

For a site with one main audience this may be all that is needed. It weakens as the audience spreads.

One proxy in Seoul helps Seoul. Visitors in São Paulo, Lagos, and Mumbai each need their own, and something has to decide which visitor uses which proxy. That decision must react when a proxy fails. Each new proxy starts empty and fetches everything from Oregon by itself, so 50 proxies can send 50 copies of the same request. When the museum corrects a caption, someone has to remove the old page from 50 disks. When the painting goes viral in one country, a single proxy there takes the entire load while the others sit idle. Every machine needs certificates, security updates, monitoring, and a contract with a hosting company.

A CDN is what remains after solving those problems once and sharing the result among many customers. The parts are a way to steer visitors, a large set of cache sites, a hierarchy that merges their misses, a protocol for freshness and removal, and a control system that keeps thousands of machines consistent. The rest of the article takes them in the order a request meets them.

## The vocabulary of a request path

A **point of presence** (PoP), also called an edge site, is a group of servers in a facility near many users, usually a building where internet providers interconnect. A large CDN has hundreds. The **origin** is the customer's own server, storage bucket, or load balancer. A **hit** is a request answered from a stored copy. A **miss** goes further toward the origin. A copy is **fresh** while its stated lifetime has not run out and **stale** afterward. A **purge**, or invalidation, ends the life of a copy early. A **shield** is a cache placed between many edge sites and the origin so that their misses meet in one location.

A CDN is a shared cache, in contrast to the browser's private one. A copy stored for one visitor will be handed to others. That sharing is the source of its efficiency and of its worst accidents. [Browsers and Mobile Apps as System Clients](/field-notes/browsers-and-mobile-apps/) covers the private cache that sits in front of it.

## Getting a visitor to a nearby site

The visitor types one hostname, and the CDN has hundreds of sites that could answer. Two mechanisms do most of the steering. They act at different layers and know different things about the visitor.

### Anycast lets routing decide

With anycast, every site announces the same IP address to its neighboring networks through the Border Gateway Protocol (BGP). Each network on the internet picks one of the announced routes by its own policy and sends its visitors that way. When a site withdraws its announcement, routers pick another site within seconds to minutes, and no client has to look anything up again. An attack against the address is also divided among the sites, because each part of the internet sends its share to a different place.

BGP does not measure latency. It compares business preferences and the number of networks on the path. A 2015 study of Microsoft's anycast CDN found that it worked well for most clients and [sent around 20 percent of them to a site that was not the best available](https://conferences.sigcomm.org/imc/2015/papers/p531.pdf). For one request in five, anycast was at least 25 ms slower than the best single site the researchers could measure. The same study watched clients move. On the first day, 7 percent of clients landed on more than one site, and over a week 21 percent did.

Movement matters because a TCP connection lives in the memory of one site. If a routing change sends the next packet elsewhere, the new site has no record of the connection and rejects it. Short web requests rarely notice. Long downloads and streams have to be able to resume. [IP Addresses in Production](/field-notes/ip-addresses-in-production/) discusses anycast routing in more detail.

### DNS lets the CDN decide

With DNS steering, the CDN runs the authoritative name server for the hostname and returns a different address to different askers. It can combine measured latency, the current load of each site, and the cost of each link. Facebook's edge [assigns people to sites this way](https://engineering.fb.com/2017/08/21/networking-traffic/steering-oceans-of-content-to-the-world/), through a global system that answers DNS queries.

The name server has a blind spot. It usually sees the address of the visitor's DNS resolver, and it must guess that the visitor is near it. The guess fails for people who use a public resolver in another country. EDNS Client Subnet (ECS), described in [RFC 7871](https://www.rfc-editor.org/rfc/rfc7871.html), lets a resolver attach part of the visitor's address to the query. When Akamai used that information for visitors on public resolvers, it reported [half the round trip time, a 30 percent better time to first byte, and eight times as many DNS queries](https://conferences.sigcomm.org/sigcomm/2015/pdf/papers/p167.pdf), since an answer could no longer be shared by everyone behind one resolver. The extension also tells more parties where the visitor is. The RFC itself recommends leaving it off unless it brings a clear benefit.

DNS steering is also slow to change. An answer with a time to live (TTL) of 60 seconds keeps sending visitors to a failed site for at least that long, and some clients hold answers past their expiry. [DNS Resolution, Caching, and Failure in Production](/field-notes/dns-resolution-caching-and-failure/) explains where those answers linger.

### Most large networks mix the two

The methods combine well. Microsoft's FastRoute kept anycast as the entry and [placed DNS servers in the same sites as the proxies](https://www.usenix.org/system/files/conference/nsdi15/nsdi15-paper-flavel.pdf), so an overloaded site could use DNS answers to hand part of its traffic to a less busy layer. Other designs announce separate anycast addresses for regions and use DNS to choose among them. The table shows what each method contributes.

<div class="table-scroll cdn-table" tabindex="0" role="region" aria-label="Anycast and DNS steering compared">

| Property | Anycast | DNS with ECS |
| --- | --- | --- |
| Who chooses | Every network on the path, through BGP policy | The CDN's name server, for each answer |
| What it knows | Reachability and path preference | Measured latency, site load, and cost, for a resolver or a client prefix such as a /24 |
| Time to leave a failed site | BGP convergence, usually seconds to a few minutes | Remaining TTL, often 20 to 300 seconds, plus clients that ignore it |
| Shedding 10 percent of a site's load | Hard. Withdrawing a route moves whole networks at once. | Direct. Return another address in 10 percent of answers. |
| Effect on open connections | A route change can break them | None. The connection keeps its address. |
| Typical weakness | A distant site chosen by policy | A distant resolver mistaken for the visitor |

</div>

## Ending the connection near the visitor

Suppose the visitor in Seoul reaches a site 30 ms away, and that site is 120 ms from Oregon. The edge site finishes the TCP and TLS handshakes itself. It holds a certificate for the museum's hostname and speaks HTTP to the visitor as if it were the origin. Behind it, a pool of connections to the origin is already open and warm.

If the edge has a fresh copy, all three round trips are short and the first byte arrives after 90 ms. If it does not, the request continues to Oregon over a connection that needs no setup.

```math
\begin{gathered}
T_{\text{hit}} = 3 \times 30 = 90\ \text{ms} \\
T_{\text{miss}} = 3 \times 30 + 120 + 50 = 260\ \text{ms}
\end{gathered}
```

Even the miss takes about half as long as going direct. The rest of the image also arrives sooner, because TCP grows its sending rate once per round trip and the visitor's round trip is now 30 ms. The Facebook talk reports the same effect with older protocol versions. A request that took 600 ms directly [took 240 ms through a site in Tokyo](https://www.usenix.org/sites/default/files/conference/protected-files/srecon15europe_slides_shuff.pdf) with no caching at all.

<figure>
  <a href="/images/field-notes/content-delivery-networks/request-path-en.svg" title="View full size"><img src="/images/field-notes/content-delivery-networks/request-path-en.svg" width="640" height="1010" loading="lazy" decoding="async" alt="Three timelines for a visitor in Seoul. Going directly to Oregon takes three 150 ms round trips plus 50 ms of server work, so the first byte arrives at 500 ms and a 100 KB image completes at 800 ms. Through a nearby edge site with a miss, the times are 260 ms and 320 ms. With a hit, they are 90 ms and 150 ms. Above the timelines, anycast and DNS are shown as two ways to choose the edge site, and a warm pooled connection joins the edge to the origin." /></a>
  <figcaption>Figure 1. The edge turns three long round trips into short ones. A miss still crosses the ocean once, over a connection that is already open. The model leaves out DNS and packet loss.</figcaption>
</figure>

The advantage has a boundary. If the visitor already has a warm connection, a direct request takes 150 + 50 = 200 ms, and an edge miss takes 30 + 120 + 50 = 200 ms as well. On a warm path, a CDN saves time through hits, through better routes, or through faster recovery from loss. A lost packet on the last mile is detected and resent across 30 ms where the direct path would need 150 ms.

The second leg can improve too. Several providers measure many paths between their own sites and relay traffic along a faster or less congested one, sometimes on private fiber. Akamai described this kind of [overlay network in 2010](https://groups.cs.umass.edu/ramesh/wp-content/uploads/sites/3/2019/12/The-akamai-network-a-platform-for-high-performance-internet-applications.pdf). The gain depends on how bad the public path is, so it has to be measured per route.

Between the edge and the origin, one pool serves visitors from everywhere. The origin sees hundreds of busy connections where it used to see hundreds of thousands of short ones, and it performs far fewer handshakes. The pool needs matching timeouts on both ends. If the origin closes idle connections after 60 seconds and the edge keeps them for 90, some requests will be sent into a closed connection and fail. [Keep-Alive: Reuse, Probes, and Timeouts](/field-notes/keep-alive-reuse-probes-and-timeouts/) and [Connection Pools in Production](/field-notes/connection-pools/) describe that race.

## Inside one site

A site may contain dozens of servers. If each one caches independently, a popular image is fetched once per server, and every disk fills with the same popular files. Forty servers with 10 TB each would hold about 10 TB of distinct content.

Giving each object an owner fixes this. The site hashes the object's cache key to pick the server responsible for it. The 40 disks then behave like one 400 TB cache, and an object enters the site once. A plain rule such as `hash(key) % 40` works until a server is added. Changing the divisor to 41 gives about 98 percent of the keys a new owner, which empties the cache in practice. Consistent hashing places servers and keys on a circle and assigns each key to the next server along it. Adding a 41st server then moves about 1/41 of the keys, or 2.4 percent. The technique was [published in 1997 for exactly this caching problem](https://www.cs.princeton.edu/courses/archive/fall09/cos518/papers/chash.pdf).

A request therefore touches two servers. A Layer 4 load balancer, which looks only at addresses and ports, hands the new connection to any healthy server. That server finishes TLS, parses HTTP, and computes the key. It then asks the owner over the site's internal network. The first server cannot simply be the owner, because one HTTP/2 or HTTP/3 connection carries requests for many different objects.

Ownership creates hot spots. If the famous painting accounts for 30 percent of a site's traffic, its owner receives 30 percent of the load while 39 others share the rest. Sites handle this by recognizing hot keys and keeping extra copies, either in the memory of every front server or on the next few servers along the circle. Akamai's description of its clusters [spreads popular content over the first k servers in each content group's order](https://people.cs.umass.edu/%7Eramesh/Site/HOME_files/CCRpaper_1.pdf) and raises k with demand.

## Tiers that merge misses

Hundreds of sites near visitors are good for latency and bad for reuse. A simple model shows why. Assume requests for one object arrive at a cache at random with an average rate λ, and each fill stays fresh for a time *T*. After a miss, the cache serves about λ*T* requests before the copy expires. The hit ratio follows.

```math
h = \frac{\lambda T}{1 + \lambda T}
```

Take a scan that is requested 100 times per hour worldwide and has a TTL of one hour. In a single shared cache the hit ratio is 100/101, or 99 percent. Spread the same requests evenly over 200 sites and each site sees 0.5 per hour. The hit ratio falls to 0.5/1.5, or 33 percent, and the origin receives about 67 requests per hour. Nothing about the object changed. Its audience was divided.

A shield puts the audience back together. Edge sites send their misses to one designated upper site, and only that site talks to the origin. The 67 misses per hour now arrive at one cache, which answers nearly all of them. The origin sees about one request per hour. Akamai called this [tiered distribution](https://groups.cs.umass.edu/ramesh/wp-content/uploads/sites/3/2019/12/The-akamai-network-a-platform-for-high-performance-internet-applications.pdf). [Amazon's Origin Shield](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/origin-shield.html) and [Cloudflare's Tiered Cache](https://developers.cloudflare.com/cache/how-to/tiered-cache/) are current versions, with the second offering an extra regional layer.

<figure>
  <a href="/images/field-notes/content-delivery-networks/cache-tiers-en.svg" title="View full size"><img src="/images/field-notes/content-delivery-networks/cache-tiers-en.svg" width="640" height="1010" loading="lazy" decoding="async" alt="Inside an edge site, a load balancer passes the connection to any server, which hashes the cache key on a ring to find the owner of the object. Misses from 200 edge sites travel to regional caches and then to one origin shield. The shield merges simultaneous misses into one request to the origin. A panel at the bottom compares one object requested 100 times per hour: 33 percent hits and 67 origin requests per hour without a shield, and about one origin request per hour with it." /></a>
  <figcaption>Figure 2. Hashing gives each object one owner inside a site. Tiers give it one path to the origin across all sites. The numbers use the random arrival model with a one hour TTL.</figcaption>
</figure>

The shield also concentrates connections, so the origin keeps a small number of warm pools. The price is a longer path on a full miss and one more component that can fail. Place the shield close to the origin. The long leg then runs inside the provider's network, and the short leg carries the uncached fetch. A shield near visitors would put every miss from other continents through a detour. Plan for its loss as well. Some systems fall back to letting edge sites contact the origin directly, which keeps the site up and multiplies origin traffic at the same moment.

## What may be stored, and for how long

The origin tells caches what to do through response headers. The rules are in [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html), and CDNs follow them with documented exceptions. Three responses from the museum show the usual patterns.

```http
# /assets/app.a1b2c3.js: the name changes when the content does
Cache-Control: public, max-age=31536000, immutable

# /exhibitions/spring: browsers recheck, the CDN keeps a copy
Cache-Control: max-age=0, must-revalidate
CDN-Cache-Control: max-age=600, stale-while-revalidate=60, stale-if-error=86400
Surrogate-Key: exhibition-42 artist-7
ETag: "9f3c"

# /account: belongs to one person
Cache-Control: private, no-store
```

`max-age` gives the lifetime in seconds for any cache. `s-maxage` overrides it for shared caches only. `private` keeps the response out of shared caches, and `no-store` keeps it out of all of them. `no-cache` sounds like the same thing and means something else. The response may be stored and must be checked with the origin before each reuse.

One field for browsers and CDNs forces a compromise, because the site can purge the CDN and cannot purge a laptop. [RFC 9213](https://www.rfc-editor.org/rfc/rfc9213.html), from 2022, added targeted fields such as `CDN-Cache-Control`. A CDN that supports the field obeys it and ignores `Cache-Control`, so the edge can hold a page for ten minutes while browsers recheck each time. Check your provider's documentation before relying on it, since vendors also have their own names for the same idea.

### A stale copy is still useful

When a copy expires, the cache does not have to download the object again. It sends a conditional request with the stored `ETag` or modification date, and the origin replies `304 Not Modified` if nothing changed. The 304 saves bandwidth and still costs a round trip to the origin.

Two extensions from [RFC 5861](https://www.rfc-editor.org/rfc/rfc5861.html) remove that wait. With `stale-while-revalidate=60`, a cache may serve the expired copy for up to 60 more seconds while it refreshes in the background. With `stale-if-error=86400`, it may keep serving the old copy for a day if the origin returns errors or cannot be reached. The second one turns a CDN into protection against outages. The museum's exhibition page would stay readable while the data center is down, with yesterday's text. For a page of ticket prices that might be the wrong choice, so the value belongs to the owner of the content.

### Freshness is counted from the origin

A tier can surprise people who set TTLs. Responses carry an `Age` header that says how long ago the origin produced or confirmed them. If a page with a lifetime of 600 seconds has been in the shield for 500 seconds, an edge site that fetches it receives a copy with 100 seconds left. Total staleness stays within 600 seconds, as intended, and the edge refreshes more often than the setting suggests. A custom rule that restarts the clock at every tier breaks that bound. With three tiers, a ten minute setting can become thirty minutes of staleness.

### The key decides who shares

The cache key is the string that identifies a stored response. By default it is roughly the scheme, host, path, and query string. Two requests with the same key get the same bytes. A key that is too narrow serves the wrong content. A key that is too wide splits one audience into many small ones, with the effect the formula above describes.

Query strings are the usual source of waste. Marketing links add `utm_source` and click identifiers, so one page acquires thousands of keys. Normalization at the edge removes parameters that do not change the response, sorts the rest, and lowercases the host. An allowlist is safer than a blocklist, because new tracking parameters appear without notice. An allowlist also needs maintenance. If the application starts using `?page=` and nobody adds it, every page of results shows page one.

`Vary` extends the key with request headers. `Vary: Accept-Encoding` is reasonable, since a few compression formats exist. `Vary: User-Agent` creates a separate copy for each of thousands of browser strings, and `Vary: Cookie` often creates one per visitor. The better pattern is to reduce the header at the edge to a small set of values, such as `mobile` and `desktop`, and vary on that. Support differs here as well. Cloudflare, for example, [ignores `Vary` values other than `Accept-Encoding` unless configured to respect them](https://developers.cloudflare.com/cache/concepts/cache-control/), which means an origin that relies on `Vary: Accept-Language` could serve Korean to everyone.

## Pull, push, and warming

In a **pull** CDN, content enters a cache when somebody asks for it. Nothing needs to be planned, only requested files take up space, and the first visitor in each region waits for the miss. This suits websites, where nobody knows in advance which pages will matter.

In a **push** design, the publisher places content before anyone asks. It suits large files with predictable demand. Netflix knows its catalog and can predict what each area will watch, so its Open Connect servers [download new content during off peak hours](https://openconnect.netflix.com/Open-Connect-Overview.pdf) and copy from each other. The peak evening traffic then stays near the viewer. The publisher takes on the work of predicting demand, tracking which file is where, and removing old versions.

Between the two is warming. Before a planned launch, a script requests the important URLs so that caches are full when visitors arrive. Warming one edge site does nothing for the others. Requests sent through the shield are more effective, because a single fill serves the misses of every site. Warm at a limited rate, or the warm up becomes the load spike it was meant to prevent.

Large files need one more technique. A video player asks for byte ranges, and a visitor who watches ten seconds of a 2 GB recording should not cause a 2 GB fetch. Edge software splits the object into fixed pieces and caches each one separately, as in [nginx's slice module](https://nginx.org/en/docs/http/ngx_http_slice_module.html), whose documentation uses 1 MB pieces, or [Fastly's segmented caching](https://www.fastly.com/documentation/guides/full-site-delivery/caching/segmented-caching/). All pieces must come from the same version of the file, which is one reason to publish large media under new names. Range handling can also be abused. A 2020 study found that [all 13 CDNs it tested](https://nisl.github.io/files/papers/DSN2020-backfired.pdf) could be made to fetch a large object from the origin in response to a request for a tiny range, with traffic amplified up to 43,000 times. The providers were notified. Origin rate limits remain a sensible second defense.

## Removing a copy that is wrong

A stored copy becomes wrong the moment its source changes. There are four ways to deal with that, and most sites use several at once.

<div class="table-scroll cdn-table" tabindex="0" role="region" aria-label="Ways to replace cached content">

| Method | What happens | Delay and cost | Where it falls short |
| --- | --- | --- | --- |
| Expiry by TTL | Each copy ages out and is checked again | Up to one TTL. A 60 s TTL costs up to one origin check per minute for each cache that faces the origin. | Every reader can see old content until then |
| Purge by URL | One key is deleted or marked stale everywhere | Varies by provider, from under a second to minutes | The caller must know every URL and variant |
| Purge by tag | All responses labeled `artist-7` become invalid | Similar delay, one call for thousands of objects | Tagging bugs. A broad tag can empty the cache. |
| Hashed file name | New content gets a new URL such as `app.a1b2c3.js` | Immediate for pages that carry the new name | The page with the reference still needs its own short TTL |

</div>

Hashed names avoid the hard problem by never changing what a URL means. [AWS recommends versioned names over invalidation](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Invalidation.html) for files that change often, partly because a purge cannot reach copies in browsers and corporate proxies. Use them for scripts, styles, images, and downloads. Keep the old files available for a while, since a page cached ten minutes ago still refers to them.

Pages need stable addresses, so they need purging. Tags make it manageable. The origin attaches labels to each response, and one call for `artist-7` covers the artist's page, every exhibition that shows a work, and the search results that include it. The CDN has to find those objects without scanning its disks. One approach records the purge itself, checks each stored object against recent purges when it is requested, and [deletes the files later](https://blog.cloudflare.com/instant-purge/). Another keeps an index from tags to objects on every machine. Cloudflare replaced its earlier central design with the second approach and reported in 2024 a median of under 150 ms for global purges by tag.

A **soft purge** marks copies stale where a hard purge makes them unusable. Combined with `stale-while-revalidate`, it lets visitors keep getting an answer while one request fetches the update. [Fastly supports both kinds](https://www.fastly.com/documentation/guides/concepts/edge-state/cache/purging/), with the soft version limited to purges by URL and by key. Use the hard kind for legal removals and leaked data.

### A purge can lose a race

Purging looks like a single action and is a distributed one. Consider an editor who saves a correction. The application commits to the primary database and purges the page at once. A visitor's request misses a moment later, the origin renders the page from a read replica that is 200 ms behind, and the old text goes back into the cache with a full TTL. The purge succeeded and the page is still wrong.

Three habits prevent this. Send the purge after the write is visible to whatever renders the page, or have the render after a purge read from the primary. Send a second purge a few seconds later as insurance. Give every purged page a finite TTL, so that a lost purge heals by itself. In a tiered cache the shield must be cleared before the edge sites, otherwise an edge refills from an upper copy that is about to be deleted. Providers usually handle that order for their own tiers. Two different CDNs stacked on top of each other need it from you.

## When many requests miss together

Consider the most popular image at 20,000 requests per second across all sites, with a fetch that takes 500 ms. When its copy expires everywhere, 10,000 requests arrive before the first response is back. If each goes to the origin, a cache that worked for an hour turns into an attack that lasts half a second. This is a cache stampede, also called a thundering herd.

The first defense is request collapsing. While one request is fetching a key, later requests for the same key wait and share its response. Within one server this is a map from key to pending fetch. Consistent hashing extends it to a site, since all requests for the key meet at one owner. A shield extends it to the world. Without a shield, 200 sites that each collapse perfectly still send 200 requests.

The second defense removes the wait. With `stale-while-revalidate`, visitors keep receiving the old copy while one background request refreshes it, so a popular object with steady traffic never makes anyone wait at expiry. The third defense is to avoid shared expiry times. If a deployment fills 50,000 objects in one minute with the same TTL, they expire in one minute too. Adding a random 10 percent to each lifetime spreads the refreshes.

This sketch shows how an edge server combines the pieces.

```ts
async function serve(request) {
  const key = cacheKey(request); // normalized host, path, and allowed parameters
  const entry = await store.get(key);

  if (entry?.isPassMarker()) return fetchParent(request); // known to be uncacheable
  if (entry?.isFresh()) return entry.response;
  if (entry?.mayServeWhileRevalidating()) {
    refreshOnce(key, request); // background, at most one per key
    return entry.response;
  }

  try {
    return await fetchOnce(key, request, { maxWaitMs: 3000 });
  } catch (error) {
    if (entry?.mayServeOnError()) return entry.response;
    throw error;
  }
}
```

The wait needs a limit. If the one fetch hangs, everyone behind it hangs too. nginx, for example, turns the lock off by default and, once enabled, [lets waiting requests go to the origin after 5 seconds](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_cache_lock_timeout). A stuck origin then receives the herd late. A shield with a concurrency limit toward the origin, and an error or stale response for the rest, closes that hole.

<figure>
  <a href="/images/field-notes/content-delivery-networks/stampede-and-load-en.svg" title="View full size"><img src="/images/field-notes/content-delivery-networks/stampede-and-load-en.svg" width="640" height="1020" loading="lazy" decoding="async" alt="Top: bars show origin load at 100,000 requests per second. A 99 percent hit ratio leaves 1,000 per second, 97 percent leaves 3,000, and 90 percent leaves 10,000, which is ten times the first. Middle: one popular object expires. With no protection 10,000 requests reach the origin during a 500 ms fetch. Collapsing in each of 200 sites leaves 200, and adding a shield leaves one. Bottom: four controls and what each one prevents, namely stale while revalidate, random TTLs, hashed file names, and an origin concurrency limit." /></a>
  <figcaption>Figure 3. The origin sees the miss ratio. A drop from 99 to 90 percent multiplies its load by ten, and an unprotected expiry can do worse for a moment.</figcaption>
</figure>

### Collapsing can slow down private pages

Collapsing assumes the response can be shared. Suppose the museum forgets to mark `/account` as uncacheable at the edge, and 1,000 people request it in the same second. The edge sends the first request and holds the rest. The response arrives marked `private`, so nobody else can use it, and the next request goes out alone. If each takes 200 ms, the last person waits 200 seconds. Fastly's documentation [warns about this serial queue](https://www.fastly.com/documentation/guides/concepts/edge-state/cache/request-collapsing/) in detail.

Caches avoid it by remembering the outcome. They store a small marker, called hit for pass or hit for miss, that says this key is not shareable and requests should go through in parallel. [Varnish keeps such markers for 120 seconds by default](https://info.varnish-software.com/blog/hit-for-miss-and-why-a-null-ttl-is-bad-for-you). It is better to declare known private paths up front so that they skip the lookup.

### Hit ratio is a statement about the origin

People quote a hit ratio as a grade, and 90 percent sounds close to 99. The origin sees the other side. At 100,000 requests per second, 99 percent leaves 1,000 for the origin and 90 percent leaves 10,000.

```math
\begin{gathered}
\lambda_{\text{origin}} = (1 - h)\,\lambda \\
100{,}000 \times 0.01 = 1{,}000\ \text{s}^{-1} \\
100{,}000 \times 0.10 = 10{,}000\ \text{s}^{-1}
\end{gathered}
```

A nine point drop is a tenfold increase. The same equation gives a safety line. If the origin can handle 3,000 requests per second, the site needs a hit ratio of at least 97 percent to survive that crowd. A configuration change that moves the ratio from 99 to 96 percent is an outage at peak and invisible at night.

Requests and bytes tell different stories. Suppose 95 percent of the museum's requests are for 20 KB thumbnails with a 99 percent hit ratio, and 5 percent are for 10 MB scans with a 60 percent hit ratio. The request hit ratio is 97 percent. The byte hit ratio is 61 percent, because the scans carry almost all the traffic. Processors and databases feel the first number. Network links and invoices feel the second.

## What deserves space on the disk

No site can hold everything, and most of what passes through is never requested again. On one Akamai cluster, [74 percent of about 400 million objects were accessed only once in two days](https://people.cs.umass.edu/%7Eramesh/Site/HOME_files/CCRpaper_1.pdf). Storing them pushes out useful objects and wears out flash drives, which tolerate a limited number of writes.

Akamai's answer was to store an object on its second request. To remember first requests cheaply, each server keeps a Bloom filter, a compact bit array that can say an item was probably seen before and is never wrong when it says it was not. In a trial on 47 servers, the byte hit ratio rose from about 74 to 83 percent and disk writes fell by nearly half. The cost is one additional miss for objects that do become popular. Cloudflare described a variant that [places new objects in memory first and writes them to flash only after repeated use](https://blog.cloudflare.com/why-we-started-putting-unpopular-assets-in-memory/), which avoids that extra miss.

Eviction decides what leaves when the disk is full. Least recently used (LRU) is common and has a weakness for long scans. A crawler that reads a million old pages once can displace the pages people want. Newer policies such as [S3-FIFO](https://jasony.me/publication/sosp23-s3fifo.pdf), from 2023, put new objects in a small trial queue and keep only those that are used again. Its authors measured thousands of traces and found the same pattern of single use. The practical lesson is that admission matters as much as eviction, and a cache that is too full for its traffic shows it as a rising eviction rate well before anyone changes the TTL.

## Private data in a shared cache

The most damaging CDN failure is a correct delivery of the wrong person's page. On December 25, 2015, Steam was under attack, and its caching partner deployed new rules to absorb the traffic. One configuration cached pages for signed in users. According to [Valve's account](https://store.steampowered.com/news/19852/), store page requests of about 34,000 users, some with billing addresses and purchase history, may have been shown to others. On March 30, 2026, Railway rolled out a CDN configuration update that [enabled caching on about 0.05 percent of domains that had it turned off](https://blog.railway.com/p/incident-report-march-30-2026-accidental-cdn-caching). For 52 minutes, responses for signed in users could reach other people. The report adds that most `GET` responses with no explicit cache headers were cached by default.

That last detail deserves attention. HTTP protects some private responses automatically. A shared cache may not reuse a response to a request with an `Authorization` header unless the response explicitly allows it. Cookies get no such protection. RFC 9111 states that a `Set-Cookie` header does not inhibit caching, and some status codes may be cached by heuristic when no lifetime is given. An application that uses cookie sessions and says nothing about caching is relying on the CDN's defaults.

Two attacks aim at the same boundary. In **cache poisoning**, the attacker finds an input that changes the response and is missing from the key. The classic case is [a page that builds links from the `X-Forwarded-Host` header](https://portswigger.net/research/practical-web-cache-poisoning). One request with a hostile value stores a page that loads the attacker's script, and the cache serves it to everyone. In **web cache deception**, the attacker sends a victim a link such as `/account/photo.css`. The application ignores the extra path and returns the account page. The CDN sees a `.css` ending and stores it, and the attacker requests the same address.

The defenses are plain. Make the origin state `private, no-store` on every response that depends on identity, and set that as the framework default. Cache by explicit permission, on listed paths, and never on the file ending alone. Remove unknown forwarding headers at the edge. Refuse to store a response with `Set-Cookie`. Run an automated test that signs in as two users and requests every sensitive path through the CDN. Railway's first corrective step was the same kind of test, together with slower rollouts.

The CDN also ends TLS, so it can read everything that passes through it, including passwords. That makes it part of the trust boundary and of any compliance review. The origin should accept traffic only from the CDN, using mutual TLS or a private connection. If anyone can reach the origin directly, the shield, the filters, and the rate limits can be bypassed by whoever discovers its address.

## Running code near the visitor

Some responses differ for each visitor and still do not need the origin. Checking a signed token, redirecting by country, choosing an experiment group, rewriting a cache key, and assembling a page from cached parts can all run at the edge.

Running code for thousands of customers on every server calls for something lighter than a container for each. Many edge platforms use V8 isolates, which are separate JavaScript heaps inside one process. Cloudflare says an isolate [starts around a hundred times faster than a Node process in a container or virtual machine](https://developers.cloudflare.com/workers/reference/how-workers-works/). Others compile to WebAssembly, where Fastly reported [creating an instance in under 50 microseconds](https://www.fastly.com/blog/lucet-performance-and-lifecycle) in 2019. Limits come with the design. Amazon's [CloudFront Functions](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/edge-functions-choosing.html) give each run less than a millisecond and 2 MB of memory, which fits key normalization and token checks. Longer work goes to a heavier tier.

The hard limit is the location of the data. Take the visitor in Seoul again, with the edge 30 ms away and the database in Oregon, 120 ms from the edge. A page needs three queries, each depending on the last. Code at the edge pays 30 + 3 × 120 = 390 ms. The same code beside the database, 2 ms from it, pays 150 + 3 × 2 = 156 ms. Moving the program closer to the visitor more than doubled the wait. With a single query, the two are nearly equal at 150 and 152 ms. The edge wins when it needs no central data at all, and it answers in 30 ms.

<figure>
  <a href="/images/field-notes/content-delivery-networks/edge-and-data-en.svg" title="View full size"><img src="/images/field-notes/content-delivery-networks/edge-and-data-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Three placements for one request from Seoul over warm connections. Edge code with no central data answers in 30 ms. Edge code that makes three dependent queries to a database in Oregon takes 390 ms. The same code placed next to the database takes 156 ms. Below, two columns list work that suits the edge, such as token checks, redirects, key normalization, and page assembly from cached parts, and work that belongs near the primary data, such as payments, inventory, and reads that must see the latest write. A strip in the middle lists the ways to copy data outward and the staleness or write cost of each." /></a>
  <figcaption>Figure 4. Count the dependent trips to the data. Edge code helps when that number is zero, breaks even near one, and loses beyond that.</figcaption>
</figure>

Copying data outward shifts the problem. An eventually consistent store replicated to every site gives fast reads, and Cloudflare documents that a change in its key value store [may take 60 seconds or more to appear elsewhere](https://developers.cloudflare.com/kv/concepts/how-kv-works/). That is acceptable for a feature flag and dangerous for a revoked session. A store with one authoritative location per object gives consistent answers and brings back the distance for everyone who is far from it. No placement gives every region both fast and strongly consistent writes to the same record, because agreement between regions takes at least a round trip between them.

Platforms have adjusted. Cloudflare can now [place a function near the backend it calls most](https://developers.cloudflare.com/workers/configuration/placement/), and its documentation uses a Sydney visitor with a Frankfurt database as the example. Vercel, which offered an edge runtime for page rendering, [now recommends its Node.js runtime](https://vercel.com/docs/functions/runtimes/edge) for performance and reliability. The edge remains a good place for decisions that depend only on the request. Rendering that depends on a database belongs near the database, with the result cached at the edge where it can be shared.

## What breaks

Many CDN failures look like origin failures from one side and like nothing at all from the other. The table lists the ones to rehearse.

<div class="table-scroll cdn-table" tabindex="0" role="region" aria-label="CDN failure scenarios">

| Failure | How it appears | What limits the damage |
| --- | --- | --- |
| Purge of everything | Hit ratio drops to zero and the origin receives full traffic | Soft purge, purge by tag, collapsing at a shield, and approval for a global purge |
| Hot object expires | A short spike of identical origin requests | Collapsing, `stale-while-revalidate`, and random TTLs |
| Origin is slow | Edge connections and waiting requests pile up, then errors | A timeout for each fetch, a concurrency limit, and `stale-if-error` |
| Error page gets cached | A brief 500 or 404 persists after the origin recovers | Error TTLs of a few seconds and no long TTL on failure codes |
| New parameter splits the key | Origin load climbs slowly with no traffic growth | Parameter allowlist and an alert on distinct keys per path |
| One site fails or is cut off | Visitors in one area see timeouts while global graphs look normal | Route withdrawal, DNS health checks, and metrics by region |
| Shield fails | Misses from every site go to the origin or fail together | A second shield, tested failover, and an origin limit |
| Certificate expires | Every visitor to the hostname sees a security error | Automatic renewal and an outside probe that checks the date |
| Bad configuration spreads | Errors appear in all regions within seconds | Staged rollout, automatic rollback, and a fallback route |

</div>

Retries deserve care in this chain. If the browser, the edge, the shield, and the origin's load balancer each make up to three attempts, one click can turn into 81 requests to a struggling server. Let one layer retry, only for safe methods, and with a budget. [Retries in Production](/field-notes/retries/) works through the arithmetic.

### One change, every site

A CDN keeps its caches independent and its configuration shared. A site that loses power affects one region. A bad rule affects all of them, because fast global distribution is the product.

On June 8, 2021, one Fastly customer made a valid configuration change that triggered a hidden software bug, and [85 percent of the network returned errors](https://www.fastly.com/blog/summary-of-june-8-outage). Fastly detected it within a minute, and 95 percent of the network was normal within 49 minutes. On November 18, 2025, a permissions change in a Cloudflare database caused a generated file for bot detection [to double in size and exceed a limit in the proxy software](https://blog.cloudflare.com/18-november-2025-outage/). The file was distributed to every machine, and core traffic was largely restored after about three hours. On October 29, 2025, Azure Front Door distributed incompatible metadata that [passed every health check in its staged rollout](https://techcommunity.microsoft.com/blog/azurenetworkingblog/-/4479416), because the failure happened asynchronously after the checks had finished.

The three cases teach different lessons. Data files and customer settings are code when a parser reads them, and they need the same staged release. A staged release protects only against failures that show up during the stage, so the stages have to be long enough. The reader of a configuration file should keep the last good version and reject a bad one without crashing. Cloudflare reported in May 2026 that its configuration changes [now roll out gradually with health checks and automatic rollback](https://blog.cloudflare.com/code-orange-fail-small-complete/) in most cases. Customers can apply the same discipline to their own rules by testing on a small hostname first.

Consider also what you can still do during such an incident. After the October outage, Microsoft blocked customer configuration changes for about a week while it added safeguards. If the only way to leave a CDN is a setting inside that CDN, the exit may be closed when it is needed. Keep DNS control with a separate provider, and keep a written and tested route around the edge.

## How the design changes with scale

A small site can turn on a CDN, use hashed names for static files, mark everything else `private, no-store`, and stop there. That setup covers most of the benefit and little of the risk. If all users are in one city and traffic is light, even that may not be necessary.

As traffic grows, public pages become worth caching for short periods. A TTL of ten seconds sounds useless and is powerful. If a page receives 500 requests per second at one cache, ten seconds of freshness turns 5,000 requests into one. This is the stage to add key normalization, tags, a shield, and a rule for who may purge what.

At large scale the origin can no longer survive without the CDN. The team has to treat hit ratio as a capacity input, keep enough origin headroom to refill a cold cache, and test that refill at a controlled rate. Sharding, slicing, and admission rules start to matter because the bill and the drives feel them. Teams often split hostnames by behavior, with static files, media, and dynamic traffic each having separate rules and limits.

At global scale the origin itself becomes several regions. The shield must choose among them, and the purge path has to follow data replication. If a page is purged in every region and re-rendered from a region that has not received the write, the race described earlier returns with a longer delay. Some organizations place caches inside internet providers' networks, as Netflix does. That makes sense when a few hundred files account for most of a very large volume.

## One provider or several

A second CDN protects against the failure of the first. The reasons can be commercial as well as technical. Edgio filed for bankruptcy in September 2024, and customers had to leave [before its platform ended service on January 15, 2025](https://learn.microsoft.com/azure/cdn/edgio-retirement-faq). Those on Azure's version had expected to stay until November of that year.

<div class="table-scroll cdn-table" tabindex="0" role="region" aria-label="Single CDN and multiple CDNs compared">

| Concern | One CDN | Two or more active CDNs |
| --- | --- | --- |
| Provider outage | The site is down or exposed until DNS moves | Traffic shifts after one DNS TTL, or one media segment with steering in the player |
| Cache reuse | One audience and one shield | Each cache sees part of the audience. With an even split and separate shields, the origin fills each object twice. |
| Settings | One rule language | Rules, purges, tags, and certificates duplicated, with drift between them |
| Features | Edge code and logs of one vendor | The common subset, or two implementations |
| Commercial position | One volume commitment and a deeper discount | A credible alternative, with volume split across contracts |

</div>

Switching can happen in DNS, driven by health checks and by real user monitoring (RUM), which means timings reported by visitors' own browsers. For video, the player can switch. [Content steering](https://datatracker.ietf.org/doc/draft-pantos-content-steering/), specified for the common streaming formats, lets a server give players an ordered list of delivery paths and update it during playback. A shared shield in front of the origin reduces the duplicate fills, and it is one more thing both CDNs depend on.

Two active providers suit video platforms, large shops, and services whose outage makes the news. Many others get more from a standby that receives a small share of real traffic, perhaps 5 percent. The share keeps certificates, rules, and purges honest. It leaves the standby cache cold for most content, so the failover plan must include the origin load that follows. An untested second CDN is a second bill.

## Operating a CDN

Look at the edge, the shield, and the origin separately. An average across them hides the interesting part.

<div class="table-scroll cdn-table" tabindex="0" role="region" aria-label="CDN metrics and their use">

| Metric | What it reveals | A sign of trouble |
| --- | --- | --- |
| Request hit ratio by path group | How much request load the origin is spared | A drop of two points on a path near 99 percent, which triples its origin load |
| Byte hit ratio | How much bandwidth is saved | Falls while the request ratio holds, usually large files |
| Origin requests per second, against tested capacity | Remaining headroom | Above 60 percent of capacity at normal peak |
| Time to first byte, for hits and misses separately | Edge speed and origin speed | Slow hits point to the site or its disks. Slow misses point to the origin or the path. |
| Errors made at the edge and errors passed from the origin | Which team should act | Edge errors with a healthy origin |
| Share of revalidations answered 304 | Whether TTLs are too short | Nearly all 304 means lifetimes could be longer |
| Evictions and age at eviction | Whether the cache is large enough | Objects leaving long before their TTL |
| Purge delay, measured by a probe | How long wrong content survives | Provider status says done and a probe still sees the old version |

</div>

A single response can explain itself. [RFC 9211](https://www.rfc-editor.org/rfc/rfc9211.html) defines a `Cache-Status` header in which each cache on the path adds what it did, starting with the one nearest the origin. Many providers still use their own header names for the same facts.

```http
HTTP/2 200
age: 512
cache-status: Shield; hit; ttl=88, EdgeSeoul; fwd=uri-miss; stored
content-type: text/html; charset=utf-8
```

Read from left to right, the shield had the page with 88 seconds left, and the edge in Seoul had no copy, forwarded the request, and stored the result. The `age` of 512 agrees with a 600 second lifetime. When a visitor reports old content, collect this header, the site that answered, and the cache key before purging. A purge destroys the evidence.

Latency reports need the same split. With a 99 percent hit ratio, the slowest one percent of requests is mostly misses, so the 99th percentile measures the origin and the path to it. Making hits faster will not move it. Measure from visitors' devices as well as from the edge, because the edge cannot see failed DNS lookups or visitors who were routed badly and gave up.

Capacity planning starts from the worst case the team accepts. Decide how much traffic the origin must survive with a cold cache, provision for it or enforce a limit, and write down which pages get stale copies or errors beyond it. Use the byte ratio for cost. At 1 PB delivered per month, a 99 percent byte hit ratio leaves 10 TB of origin egress and 90 percent leaves 100 TB. At an illustrative $0.05 per GB, that is $500 and $5,000. Some clouds waive the charge toward their own CDN, so check the contract before optimizing it.

Move to a CDN in steps. Put it in front with caching off and compare errors, client addresses, and header sizes. The origin now sees the CDN's addresses, so rate limits and logs must read the visitor's address from a header that only the CDN can set. Then cache hashed files, then public pages with TTLs of a few seconds, then longer. Lower the DNS TTL before the switch and keep the old path working until it is no longer used.

## Evidence from large deployments

**Layers do different jobs.** Facebook traced 77 million photo requests in a 2013 study. Browser caches answered [65.5 percent, edge caches 20.0, the origin cache 4.6, and storage 9.9](https://www.cs.princeton.edu/~wlloyd/papers/fb-photo-caching-sosp13.pdf). By the time a request reached the edge, the easy hits were gone. The edge answered 58 percent of what it saw and still took most of the remaining load off the data centers. Judge each layer by what it removes from the next one.

**Predictable demand changes the design.** Netflix fills its servers at night because it can predict the evening. The approach depends on a small catalog compared with the audience, on control over the player, and on content that does not change. A news site has none of these and would gain little from copying it.

**Admission saves hardware.** Akamai's second request rule improved the hit ratio by storing less. The lesson applies to any cache with a long tail of single use items, including one in front of a database.

**Routing is never finished.** Microsoft's measurements showed anycast working for most users and poorly for a persistent minority. Akamai's showed DNS steering failing for users of distant resolvers. Both companies found the affected groups by measuring from clients. Averages had hidden them.

## Recent developments

Several changes from the last five years affect how CDNs are used. They differ in maturity.

**Established.** HTTP/3, standardized in 2022, reached many sites through their CDN. In the 2025 Web Almanac's crawl of mobile pages, [29 percent of HTML requests served by CDNs used HTTP/3, and requests served directly from origins showed almost none](https://almanac.httparchive.org/en/2025/cdn). It combines the transport and encryption handshakes into one round trip and keeps streams independent when packets are lost, which helps most on mobile and long paths. On very fast links the extra processing can hurt. A 2024 study measured [up to 45 percent lower throughput than HTTP/2](https://arxiv.org/abs/2310.09423). The edge usually speaks an older version to the origin, where a warm connection on a clean path gains little. [HTTP versions, HTTPS, and TLS](/field-notes/http-versions-https-and-tls/) covers the protocols.

Purging by tag has become a common feature. Amazon CloudFront [added it in April 2026](https://aws.amazon.com/about-aws/whats-new/2026/04/cloudfront-invalidation-cache-tag/), years after some competitors. The standards track has a related idea in [RFC 9875](https://www.rfc-editor.org/rfc/rfc9875.html), published in October 2025, which lets responses declare groups that can be invalidated together.

**Emerging.** Compression is changing in two steps. Zstandard, specified in [RFC 8878](https://www.rfc-editor.org/rfc/rfc8878.html), suits pages compressed on the fly. In Cloudflare's 2024 tests it [compressed 42 percent faster than Brotli at a slightly lower ratio](https://blog.cloudflare.com/new-standards/). Dictionary compression goes further by using the version a browser already has as a reference. [RFC 9842](https://www.rfc-editor.org/rfc/rfc9842.html) standardized it in September 2025. In one Cloudflare test, a 272 KB script went from [92 KB with gzip to 2.6 KB](https://blog.cloudflare.com/shared-dictionaries/) against its previous version. Each previous version is another variant in the cache key, so the saving on the last mile comes with more fragmentation at the edge.

Early Hints, HTTP status 103, lets the edge send remembered preload links while the origin is still working. [Chrome's guidance](https://developer.chrome.com/docs/web-platform/early-hints) limits it to top level page loads, and measured results are mixed. [Browsers and Mobile Apps as System Clients](/field-notes/browsers-and-mobile-apps/) compares two of those studies.

**A new kind of visitor.** Crawlers that collect text and images for AI systems read widely and rarely repeat, which is the opposite of what a cache wants. Wikimedia reported in 2025 that bots made up about 35 percent of page views and [at least 65 percent of its most expensive traffic](https://diff.wikimedia.org/2025/04/01/how-crawlers-impact-the-operations-of-the-wikimedia-projects/), the kind that reaches the core data centers. Cloudflare and ETH Zurich researchers have [proposed separate cache tiers for such traffic](https://blog.cloudflare.com/rethinking-cache-ai-humans/). That remains a proposal. Rate limits, bot rules, and a separate budget for uncached requests are what operators have today.

**In retreat.** Signed Exchanges let another party, such as a search engine, serve a page under the publisher's name. Browser support stayed narrow, and Cloudflare [ended its support in 2026](https://developers.cloudflare.com/changelog/post/2026-06-23-amp-sxg-end-of-life/) after disabling the feature in October 2025. Rendering whole applications at the edge has lost ground too, for the reasons in the section on edge code.

These developments change protocols, tools, and traffic. The reasoning about distance, shared copies, and the miss ratio applies to all of them.

## Alternatives and trade-offs

A CDN is one of several ways to shorten a trip. Running the application in several regions also cuts latency, and it works for writes and personal pages if the data can be placed near its users. It costs far more to build and operate, because state must be replicated and conflicts resolved. A cache holds copies that can be thrown away. A regional replica holds data that must be right. Try the cache first, and move the application when the remaining delay comes from responses that cannot be shared.

Object storage served directly is simpler when the audience is close or patient, as with internal tools and backups. A proxy the team runs itself is preferable when traffic is concentrated in one region, when rules forbid a third party from ending TLS, or when the volume justifies hiring people to run it. For everyone else, the provider's relationships with internet networks are the part that is hardest to reproduce.

Inside a CDN design, each setting trades one quality for another. A longer TTL lowers origin load and lengthens the life of mistakes. More edge sites reduce the distance to visitors and divide the audience of each object. A shield raises reuse and adds a hop. Serving stale content improves availability and gives up accuracy for a known period. Collapsing protects the origin and ties many visitors to the fate of one request. Code at the edge removes a trip for some requests and spreads the application across another platform with its own limits and lock in.

## Common misconceptions

**"A CDN is only for static files."** Dynamic requests gain from nearby handshakes and warm connections, and a public page can be cached for five seconds. The benefit shrinks when the visitor already has a warm connection.

**"A hit ratio of 90 percent is nearly as good as 99."** The origin receives ten times as much traffic.

**"`no-cache` means the response is not stored."** It may be stored and has to be validated before use. `no-store` forbids storage.

**"Purging removes the content from the internet."** Browsers, corporate proxies, and other caches keep their copies until they expire.

**"The nearest site serves the visitor."** Routing policy, load, and resolver location decide. The nearest building may belong to a network that has no direct link to the visitor's provider.

**"The CDN hides our origin."** It does so only if the origin refuses everyone else. Old DNS records, certificate logs, and email headers often reveal the address.

**"Edge functions make an application faster."** They make a request faster if the data is there too.

## Rules of thumb and their limits

Name static files by their content and cache them for a year. Files with addresses that others link to, such as `/logo.png`, need a shorter lifetime.

Mark every response with an explicit cache policy, and make the default private. The default costs hits on public pages until someone reviews them, which is the safer direction.

Choose a TTL by asking the content owner how long a mistake may stay visible, and add purging to shorten it. A purge without a TTL behind it is a promise that no message will ever be lost.

Turn on collapsing and `stale-while-revalidate` for public content. Leave both off where an old answer is harmful, such as prices at checkout.

Put a limit on origin concurrency at the shield. Set it from a load test, since a limit that is too low turns a small spike into errors.

Count dependent trips to the database before moving code to the edge. One slow page may still be worth moving if its queries can be merged into one.

Rehearse leaving the CDN. For a small site, a written procedure tested once a year may be enough.

## How experienced engineers look at it

An engineer new to CDNs tends to see a switch that makes a site faster, and asks how to raise the hit ratio. A senior engineer asks what each response depends on. That question determines the key, the lifetime, and who may see the copy, and the hit ratio follows from the answers. A staff engineer looks at the system as a dependency. The questions are how much traffic the origin could take tomorrow without it, who can change a rule that reaches every visitor, and how long the business can wait if the provider has a bad day.

A design review can work through a few points. State which responses are shared and how that is proved by a test. State how long wrong content can survive and which mechanism ends it. Find the consistency boundary, meaning the write after which every reader must see the new version, and check that no cached path crosses it. Estimate origin load with an empty cache and compare it with tested capacity. Identify the blast radius of a rule change, a purge, and a provider outage. Name the person who owns each.

The same engineers will also ask whether the problem is distance at all. If a page spends 900 ms in a database query, a CDN will hide it from the visitors who get hits and leave it for the rest. If the audience is one office, caching headers on the existing server may be enough. The right amount of CDN is the amount whose failures the team can explain.

## Copies near readers, one source of truth

A CDN can be pictured as a very large set of disposable copies placed near readers, with one source of truth behind them. Four checks follow from that picture.

- **Distance.** Which round trips become short, and which still cross to the origin.
- **Sharing.** Which requests may receive the same bytes, and whether the key says exactly that.
- **Staleness.** How long a wrong copy can live, and what ends its life early.
- **Misses.** How much traffic arrives at the origin when the copies are gone.

The museum can now answer them. The visitor in Seoul connects to a site 30 ms away and starts receiving the painting after 90 ms. The crowd is served from memory in hundreds of cities, and the origin sees a request for the image now and then. The caption was corrected with a single tag. Account pages pass through unstored, and a test checks that every night. If the edge configuration fails tomorrow, the team has a tested DNS change and knows the origin can carry the traffic it will receive.

## Further Reading

- [The Akamai Network: A Platform for High-Performance Internet Applications](https://groups.cs.umass.edu/ramesh/wp-content/uploads/sites/3/2019/12/The-akamai-network-a-platform-for-high-performance-internet-applications.pdf) explains the whole structure of a large CDN, including mapping, tiers, and overlay routing.
- [Algorithmic Nuggets in Content Delivery](https://people.cs.umass.edu/%7Eramesh/Site/HOME_files/CCRpaper_1.pdf) connects load balancing, consistent hashing, and Bloom filters to production measurements.
- [Consistent Hashing and Random Trees](https://www.cs.princeton.edu/courses/archive/fall09/cos518/papers/chash.pdf) is the 1997 paper behind sharded caches and treats hot spots as the central problem.
- [Analyzing the Performance of an Anycast CDN](https://conferences.sigcomm.org/imc/2015/papers/p531.pdf) measures when letting BGP choose works and when it does not.
- [End-User Mapping](https://conferences.sigcomm.org/sigcomm/2015/pdf/papers/p167.pdf) reports the gains and the query cost of EDNS Client Subnet at full scale.
- [HTTP Caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) is the authority on freshness, validation, keys, and shared caches.
- [Request collapsing](https://www.fastly.com/documentation/guides/concepts/edge-state/cache/request-collapsing/) documents the edge cases of merging misses more completely than most sources.
- [Practical Web Cache Poisoning](https://portswigger.net/research/practical-web-cache-poisoning) shows how attackers find inputs that are missing from a cache key.
- [An Analysis of Facebook Photo Caching](https://www.cs.princeton.edu/~wlloyd/papers/fb-photo-caching-sosp13.pdf) follows the same requests through four layers and compares eviction policies.
- [Cloudflare outage on November 18, 2025](https://blog.cloudflare.com/18-november-2025-outage/) is a detailed account of how one generated file stopped a global network.
- [Azure Front Door: lessons from the October outages](https://techcommunity.microsoft.com/blog/azurenetworkingblog/-/4479416) describes a staged configuration rollout and how a delayed failure passed through it.
- [Rethinking cache for AI and humans](https://blog.cloudflare.com/rethinking-cache-ai-humans/) sets out how crawler traffic differs from human traffic and what a cache might do about it.

<style>
  .prose .cdn-table > table { min-width: 0; }
  .prose .cdn-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  @media (max-width: 600px) {
    .prose .cdn-table > table { table-layout: fixed; }
    .prose .cdn-table :is(th, td) { padding: 8px 5px; font-size: 12.5px; line-height: 1.55; hyphens: auto; }
    .prose .cdn-table code { hyphens: none; }
    .prose .cdn-table th { font-size: 11px; letter-spacing: 0; }
    .prose .cdn-table th:first-child { width: 27%; }
  }
</style>
