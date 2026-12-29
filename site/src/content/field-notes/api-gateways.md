---
title: "API Gateways in Production"
description: "How an API gateway turns a public request into a service call, enforces identity and quotas, rolls out configuration, and limits the damage when a shared entry point fails."
date: 2026-12-29T05:45:00Z
topic: "What Happens During a Web Request"
tags: [api-gateway, networking, security, reliability, distributed-systems, http, grpc]
featured: true
draft: false
socialImage:
  src: "/social/api-gateways.png"
  alt: "A client request passes through API gateway policy checks and reaches a service"
  width: 1200
  height: 630
---

A phone opens an order screen. The data it needs comes from eight services for identity, orders, line items, catalog, payments, shipping, returns, and notifications. The phone can call the orders and identity services first, but it needs an order ID before it can fetch the line items and a shipment ID before it can ask for tracking. It also needs a public endpoint and a compatible access policy for every service it calls.

An API gateway gives the phone a public contract that can survive changes to those services. It accepts the connection, identifies the API operation and caller, enforces the policy for that operation, and forwards an accepted request. A backend for frontend, or BFF, can then assemble the screen behind this contract. The distinction matters when a screen changes, a service moves, or a policy dependency goes down. Each change should have a known owner and a bounded effect on traffic.

## A screen built from eight services

Consider a hypothetical mobile connection with a round trip time, or RTT, of 60 to 120 ms. After connections are warm, three serial waves of dependent requests still cost 180 to 360 ms in network turns alone. If each wave starts a new TCP connection and performs a full TLS 1.3 handshake, charge two more round trips per wave. That gives 540 to 1,080 ms under those assumptions, before DNS misses, server work, or transfer time. Independent calls and connection setup can overlap. DNS answers can be cached, HTTP/2 can multiplex streams on an existing connection, and HTTP/3 uses QUIC with a different setup cost. The arithmetic applies to the critical path, the longest chain of dependent work. [Browsers and Mobile Apps as System Clients](/field-notes/browsers-and-mobile-apps/) and [Where Network Latency Comes From](/field-notes/where-network-latency-comes-from/) explain the client and network portions separately. [HTTP/3 specification](https://www.rfc-editor.org/rfc/rfc9114.html).

A single public call over a warm connection spends one mobile round trip before accounting for server and transfer time. An order BFF can run the same dependency graph close to the services, fetching independent fields together and stopping calls when the client disconnects. A gateway that simply forwards all eight browser calls via one hostname can save connection setup. The client still waits through any dependent request waves. Reducing the number of crossings takes a coarser API operation or a server that assembles the response.

Public exposure has a second cost. The Go, Java, Python, and Node teams all have to operate TLS, authentication, permission checks, abuse limits, and audit logs. Browser clients also need consistent cross origin resource sharing rules, or CORS. CORS governs what browser code can read across origins and gives native clients no access control. Some services will rotate certificates or interpret identity claims differently, and old mobile clients may keep calling a hostname or response shape for months. Every new public endpoint needs an owner who can answer for those behaviors.

## Start with a reverse proxy

A reverse proxy accepts requests on behalf of servers. For two services, a small NGINX configuration can keep the public host stable:

```nginx
location /v1/orders/ {
    proxy_pass http://orders;
}
location /v1/catalog/ {
    proxy_pass http://catalog;
}
```

Here `orders` and `catalog` stand for separately configured upstreams. The proxy preserves the path with this form of `proxy_pass`. A team can terminate TLS once and add a route without a client release. NGINX can test configuration and reload gracefully by starting new workers while old workers drain. This is a reasonable deployment model for a small route table with one owner. Overlapping generations still consume resources, and long streams make drain policy observable to clients. [NGINX process control](https://nginx.org/en/docs/control.html).

At higher change rates, the bottleneck is coordinating ownership. Dozens of teams want to register routes, change backends found through service discovery, check tenant entitlements, and translate public JSON to private gRPC. A shared file with manually reviewed edits serializes those operations, and a fleet reload couples changes for unrelated tenants. Some reverse proxies can implement every one of these policies. They take on the gateway role when they enforce and operate the public API contract.

## Where the gateway sits

North to south traffic crosses a system boundary, usually between a public client and a service owner. East to west traffic runs between services inside the system. A typical request goes through a content delivery network (CDN) and web application firewall (WAF), then an entry load balancer and a gateway. A CDN can answer a cache hit. A WAF evaluates patterns and network signals associated with abuse. A gateway applies the rules for the API operation and authenticated tenant. Deployment units can combine these roles. [Content Delivery Networks in Production](/field-notes/content-delivery-networks/) and [Load Balancers in Production](/field-notes/load-balancers/) cover the earlier stages.

<figure>
  <a href="/images/field-notes/api-gateways/edge-stack-en.svg" title="View full size"><img src="/images/field-notes/api-gateways/edge-stack-en.svg" width="640" height="750" loading="lazy" decoding="async" alt="The browser or phone crosses the CDN and WAF, entry load balancer, and API gateway. The gateway forwards to a BFF or API service. Internal calls cross service mesh proxies that enforce workload identity and mutual TLS." /></a>
  <figcaption>Figure 1. The public API contract sits at the gateway. Internal calls carry workload identity across the service mesh.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Responsibilities and decision inputs along the request path" tabindex="0">

| Role | Decision inputs | Example decision or output |
| --- | --- | --- |
| Reverse proxy | Public host, path, or listener configuration | Forward `/v1/orders/` to a named upstream |
| Load balancer | TCP or UDP flow at Layer 4, or HTTP request at Layer 7, plus endpoint health | Keep a flow on one destination or pick a healthy endpoint for a request |
| API gateway | API host, method, route, authenticated principal and tenant | Require `orders:read`, charge quota, and send accepted requests to the order route |
| BFF | Screen requirements, fanout budget, and client contract | Fetch line items and payment status concurrently and assemble the order screen |
| Service mesh | Source and destination workload identities and internal route | Establish mutual TLS (mTLS) and cap concurrent calls from the BFF to orders |

</div>

An L4 load balancer can send the connection to a healthy gateway replica. The gateway selects an upstream cluster, a group of service endpoints, and its own balancer or a mesh proxy picks a healthy endpoint. A mesh may run as a sidecar beside each service or use node proxies with additional application layer proxies where needed. Its usual concerns include mutual authentication between workloads, internal timeouts, bounded retries, and telemetry. Internal mTLS tells the orders service which workload called it. A verified user claim and the service's own authorization logic determine whether that user may view an order.

## Inside the request path

The **data plane** handles live traffic. The **control plane** compiles routes, policies, certificates, and endpoint information and distributes them to proxies. A healthy gateway serves most requests using an already installed configuration. Even where a route needs an external policy decision, that decision service is a separate dependency from the system that publishes configuration.

<figure>
  <a href="/images/field-notes/api-gateways/data-control-en.svg" title="View full size"><img src="/images/field-notes/api-gateways/data-control-en.svg" width="640" height="950" loading="lazy" decoding="async" alt="Route and policy changes are validated, deployed to a canary, and installed by proxies with ACK or NACK feedback. Live requests pass through TLS, route lookup, authentication and authorization, validation and quota, conversion, and the upstream pool, with telemetry exported asynchronously." /></a>
  <figcaption>Figure 2. Configuration changes have a feedback path. Requests use the installed rules and follow a separate pipeline.</figcaption>
</figure>

### From a connection to a route

A TLS listener negotiates the application protocol and selects a certificate for the requested server name. If a CDN terminates the public connection first, the origin hop can establish its own TLS session. The HTTP codec parses and bounds headers and associates each request with a stream. Many HTTP/2 or HTTP/3 streams can share a connection. Route and identity decisions still apply to each request. The gateway establishes or borrows its own upstream connections.

The normalized host or `:authority` selects a virtual host. The method, path, headers, and sometimes query parameters narrow the match. A common implementation indexes exact hosts in a hash table and path prefixes in a radix tree, a trie with shared runs of characters compressed into edges. For `/v1/orders/7`, the lookup can remember the most specific matching prefix as it consumes path bytes. Prefix lookup is roughly `O(L)` for a path of length `L` when finding the next edge costs constant time. Header predicates and regex rules are additional work. A sequential matcher can walk up to `R` route candidates, and even a regex engine with bounded matching time can spend work on each rule. Actual precedence is implementation specific. Envoy, for example, supports ordered routes and a matcher API. [Envoy HTTP routing](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/http/http_routing).

Route matching and authorization have to agree on what the upstream receives. Normalize path and authority consistently, and strip client supplied headers reserved for infrastructure. If a rewrite can change which route is selected, run authorization against the final destination or keep the selected route fixed. Test these semantics with the actual proxy and backend, especially around path boundaries and rewrites. [Envoy external authorization](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/ext_authz_filter).

### From policy to an upstream stream

One pipeline starts with connection and header limits, selects a route, verifies identity, checks coarse permissions, and enforces that tenant's rate limit. Cheap validation can happen early. Any validation that reads the body needs explicit size and time bounds, and a route that accepts a stream needs a policy for incremental validation. In practice rate checks and validation can change order. A cheap preauthentication limiter keyed to a connection or trusted client address protects the authentication work. A quota keyed to the customer needs a verified tenant first.

A filter can return a response immediately, pause while an external check runs, or continue to the next filter. The last stage chooses an upstream host, acquires a connection or a stream slot, and writes the request. A circuit breaker can cap active or pending upstream requests before they exhaust the pool. A deadline has to cover waiting for that slot as well as the network and service work. [Connection Pools in Production](/field-notes/connection-pools/) covers pool behavior, [Timeouts in Production](/field-notes/timeouts/) covers deadlines, and [Retries in Production](/field-notes/retries/) covers when another attempt is safe.

Response filters can map errors, strip internal headers, or translate the payload back to the public format. If the gateway terminates a trace span, it forwards the appropriate context, such as the W3C `traceparent` header, on the upstream request. A sampled trace or buffered access log records the policy result and upstream timing. Export through a bounded queue so a collector outage can drop telemetry without stalling requests. Envoy documents the filter and upstream stages in its [request walkthrough](https://www.envoyproxy.io/docs/envoy/latest/intro/life_of_a_request). [W3C Trace Context](https://www.w3.org/TR/trace-context/).

### Why one slow filter can stall many requests

An event loop handles sockets that are ready to read or write, runs timers, and resumes requests whose asynchronous work has completed. While one request waits for an upstream response, its worker can move other streams forward. Envoy uses worker threads with separate event loops, NGINX runs event loops in worker processes, and Netflix moved Zuul from a blocking servlet model to Netty. The pattern saves a blocked thread per request and allows many long lived connections. An implementation can use a worker per core or share work across threads. [Netflix's Zuul 2 release](https://netflixtechblog.com/open-sourcing-zuul-2-82ea476cb2b3).

Asynchronous I/O gives the loop a chance to do something else. A synchronous certificate lookup, an expensive plugin callback, or a long regex match occupies the worker until it returns. If a worker handles 2,000 request arrivals per second and is blocked for 50 ms, roughly 100 more arrivals can accumulate during the stall, even before the requests it was already serving. Bound plugin work and move unavoidable blocking work to a separate executor with a finite queue and a deadline. The executor needs its own saturation metric. [NGINX worker architecture](https://blog.nginx.org/blog/inside-nginx-how-we-designed-for-performance-scale).

## Configuration without a fleet restart

An xDS style control plane turns a desired state into versioned resources. A proxy subscribes to configuration for listeners, routes, clusters, and endpoints over a stream. State of the world updates send the resource set for the subscription where that model applies. Delta updates can send named additions, changes, and removals. Incremental delivery saves bandwidth and parsing when only a few routes change. The proxy still needs to validate and install what it receives. [Envoy xDS protocol](https://www.envoyproxy.io/docs/envoy/latest/api-docs/xds_protocol).

An acknowledgment (ACK) tells the publisher that the proxy accepted the update at the protocol level. A negative acknowledgment (NACK) reports a rejected update, with error detail. Traffic probes are needed to find accepted configs with faulty behavior. Different proxies can hold different versions during propagation. To move traffic from cluster X to Y, publish Y and its endpoints first, let Y warm, then repoint routes and retire X after old traffic drains. A rollback needs the same attention to referenced resources.

A useful publication unit has a schema, ownership checks, and tests for effective routes and policies. Compile a proposed change and replay representative matched routes, expected denials, and requests for hostnames that should have no route. Start with a small cell and compare errors, denies, and latency by configuration version before expanding. A connected proxy can continue with the last accepted configuration during a control plane interruption. A fresh proxy needs a source for bootstrapping, and keys, endpoint discovery, or policies may have freshness requirements even when an old route table keeps serving.

## Identity at the edge and permissions at the resource

Authentication establishes the caller's identity for the presented credential. Authorization decides what the caller may do. OAuth 2.0 supplies an authorization framework. OpenID Connect adds an identity layer, including an ID token intended for the client that requested authentication. The API checks an access token issued for that API. A token can be opaque or use a structured format such as JSON Web Token (JWT). [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html) · [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519.html).

For a signed JWT, configure trusted issuers and allowed algorithms. Fetch or distribute the issuer's JSON Web Key Set (JWKS), cache the keys, and use the key identifier within that trusted set. Verify the signature, issuer, audience, expiration, and applicable time claims before using the subject, tenant, or scopes. Make key rotation an explicit cache policy. Keep old and new keys available for an overlap period, merge concurrent refreshes into one fetch, and bound refresh work triggered by unknown keys. Local verification usually takes no network round trip on a key cache hit. Revocation visibility depends on expiration and on any separate revocation mechanism. [JWT Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html).

With OAuth token introspection, the gateway asks the authorization server whether the token is active and obtains its authorized metadata. This supports opaque tokens and gives the issuer a chance to apply recent revocations on each check. A positive result cache reduces traffic but also extends the time a revoked credential may be accepted. A separate external authorization service can evaluate a route policy using verified identity and method. Introspection and external authorization have different jobs even when one deployment provides both. Set bounded lookup deadlines and protect the pools for each. [RFC 7662](https://datatracker.ietf.org/doc/rfc7662/) · [Envoy external authorization](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/ext_authz_filter).

An edge check can require `orders:write`. Only the order service has the current record, its tenant ownership, and the rules for changing an order after shipment. It checks those facts when applying the update. The gateway can forward its verified principal in a reserved internal header across an authenticated hop or use a short lived internal token scoped to the destination. The receiving service verifies the trusted caller and limits who can write the identity context. Strip any external value for that header at ingress. This keeps a central policy change from becoming a prerequisite for every business rule change.

## Rate limits, quotas, and failure policy

A rate limit bounds how quickly work can arrive. A quota bounds consumption over a period or against an allocation, such as billable requests in a month. A concurrency cap bounds work already admitted. A slow upstream can reach its concurrency limit with a low request rate, so the controls protect different resources.

A token bucket stores a balance and the last time it was updated. At an arrival, add elapsed time times the refill rate, capped by bucket capacity. Admit the request if the new balance covers its cost, then subtract that cost in the same operation. At 100 tokens per second with a capacity of 200, a full bucket admits a burst of 200 single token requests and earns another 50 tokens over the next 0.5 seconds. Sliding windows count arrivals in the recent time interval. Exact timestamps cost memory proportional to the number retained, while subwindow counters use less memory at the cost of approximation. [Rate Limiter Algorithms](/coding/rate-limiter-algorithms/).

<figure>
  <a href="/images/field-notes/api-gateways/auth-quota-en.svg" title="View full size"><img src="/images/field-notes/api-gateways/auth-quota-en.svg" width="640" height="840" loading="lazy" decoding="async" alt="Local cached JWKS verification and quota checks need no dependent network round trip. Remote introspection and a shared quota owner add a check. Hybrid quota uses leased batches and contacts the owner when refilling. Failure policy depends on the protected operation." /></a>
  <figcaption>Figure 3. Identity and quota checks have distinct freshness rules. A remote call moves state ownership outside the gateway and adds a dependency to admission.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Latency and state ownership for quota enforcement" tabindex="0">

| Mechanism | Per request path | Behavior with 10 eligible replicas |
| --- | --- | --- |
| Local token bucket | In process balance update, 0 extra network RTT | 100 per second on each replica allows up to 1,000 per second in aggregate |
| Shared quota owner | One synchronous check, assume 1 to 3 ms in this example | One authoritative bucket can enforce 100 per second across replicas while the owner is healthy |
| Batch leases | In process while a grant lasts, contact the owner to refill | A grant of 20 to each replica can tie up to 200 tokens in outstanding leases |

</div>

Giving each of 10 replicas one tenth of the limit fixes the aggregate ceiling while all remain in that set. Uneven load can leave cold replicas with idle tokens while hot replicas reject requests. Autoscaling also changes the set that owns the budget. Local buckets work well to protect individual workers and instances, where a strict shared limit is unnecessary.

A central check typically keys a bucket by tenant and API product or operation. In Redis, a short atomic script can refill, check, decrement, and set expiration on that bucket without a race between concurrent callers. The synchronous cost in the table is an assumed end to end call on a healthy path, including socket and server work. A hot tenant can saturate one shard, and failover with asynchronous replication can lose acknowledged debits. Use sharding to separate tenants, monitor the hottest keys, and treat strict spend guarantees as an accounting requirement with explicit durability and retry semantics. A retried debit after an ambiguous timeout can double charge unless the protocol deduplicates it. [Redis rate limiting](https://redis.io/docs/latest/develop/use-cases/rate-limiter/).

A hybrid design reserves tokens from a quota owner and spends them locally. Reserve each grant atomically and fence it by epoch or expiry, with rules that prevent serving from an expired grant after the owner reallocates it. At 10 replicas with batches of 20, up to 200 tokens can be reserved and idle. When the owner subtracts the grant at issuance, the batch spends existing quota. Larger batches lower refill traffic and strand more capacity on lightly loaded replicas. If grants expire during a partition, decide whether each route stops admitting requests or uses a small emergency allowance. Count that allowance in the maximum overshoot across the fleet.

A quota service timeout is different from a confirmed quota denial. Return a `429` for the latter, ideally with a useful retry or reset hint. A protected paid write can fail closed when its required admission policy is unavailable, with a temporary failure such as `503`. A low risk public read can fail open on a quota backend outage while retaining a local cap. Invalid or unverifiable access credentials on a protected route still fail authentication. Failure policy belongs to the operation and its risk budget, and needs tests for timeout, partial failure, and recovery.

## Protocol translation and contract changes

A gateway can accept public HTTP/1.1, HTTP/2, or HTTP/3 with JSON and call an internal gRPC service over HTTP/2. Transport termination and message translation are separate. For transcoding, a Protobuf descriptor and `google.api.http` mapping tell a filter how the public path, query, and JSON body populate the request message. For example, `GET /v1/orders/7` can set `id` on a `GetOrder` request. The response mapping must define how gRPC status, trailers, missing fields, and deadlines appear to HTTP clients. An existing JSON contract may use shapes that differ from the default Protobuf JSON mapping. Large bodies, streaming RPCs, and cancellation deserve separate tests. [Envoy gRPC JSON transcoding](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/grpc_json_transcoder_filter) · [RPC, REST, and gRPC in Production](/field-notes/rpc-rest-and-grpc/).

A path version such as `/v1/` makes the contract visible in URLs, routing rules, and logs. A header version keeps URLs stable and needs to participate in cache selection when responses differ. Stripe documents date based API versions that clients can select with `Stripe-Version`. A date names a particular behavior set. An additive field usually works with tolerant decoders, but a strict decoder or new enum value can break existing consumers. Test old client fixtures and track requests by contract version before removing one. [Stripe API versioning](https://docs.stripe.com/api/versioning).

Contract version and rollout cohort are separate. A gateway can send 5 percent of eligible traffic to a new implementation with the same contract using weighted routing or a stable tenant assignment. Record the actual selected backend and compare failures, denials, and tail latency by cohort. Shadowing copies a request to a candidate and discards its response. It consumes capacity and can duplicate side effects, so restrict it to authorized test data or read only operations without side effects, with a separate capacity budget. A canary can be undone by shifting the weight. A schema that the upstream already changed may require a different rollback.

## Keeping screen assembly out of shared policy

Rewriting a header or attaching one cached lookup is small enough to fit within a gateway's work budget. A screen that calls eight services, handles missing shipping data, and changes with every client release belongs to a BFF with a named team. A mobile BFF can return a compact order view, a web BFF can split details into separately fetched panels, and a partner API can keep its own published schema. Each can have its own deadline and fallback for optional calls. Duplication across BFFs is a real maintenance cost. Shared domain logic can stay in reusable services with their own contracts. [Backends for Frontends pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/backends-for-frontends).

<figure>
  <a href="/images/field-notes/api-gateways/bff-cells-en.svg" title="View full size"><img src="/images/field-notes/api-gateways/bff-cells-en.svg" width="640" height="830" loading="lazy" decoding="async" alt="A single gateway that owns every route, workflow, and database lookup shares one failure boundary. Separate order and partner cells have independent gateway policy rollouts and capacity. Order gateway routes to Web and mobile BFFs, and the partner gateway owns a separate contract." /></a>
  <figcaption>Figure 4. BFFs separate client release cycles. Cells separate gateway capacity and the impact of a bad rollout.</figcaption>
</figure>

A gateway turns into a distributed monolith when plugins own business workflows, query databases, or require teams to coordinate releases of otherwise independent services. The symptom is an order change that must wait for a shared gateway release, or an order rules migration that changes latency for a partner route. Move response assembly to the team that owns the client contract. Move resource decisions to the service that owns the data. Keep an explicit budget for the network calls and compute that shared gateway policies are allowed to use.

## What breaks under production traffic

### A valid configuration breaks traffic

A new prefix can shadow an existing route. A timeout can be syntactically valid and shorter than the cross zone round trip. A permission change can deny every old client or admit the wrong tenant. Schema checks catch malformed input. Route ownership checks, positive and negative policy fixtures, and traffic replay catch errors in behavior. Phase rollout by cell, check both the data plane signals and the installed version, and stop or roll back automatically when the canary crosses its error budget. Retain the last known working bundle, including dependencies needed to roll back.

### Admission adds latency and multiplies waiting

Each synchronous check adds a dependency before the upstream gets any work. Consider two serial checks, each taking 2 ms for 99 percent of requests and 50 ms otherwise. With independent slow events, `1 - 0.99² = 1.99%` of requests encounter at least one slow check. The combined p99 is 52 ms even though each check's p99 is 2 ms in this example. At 10,000 requests per second, the hypothetical checks put roughly 199 requests per second into the slow path. Correlated overload changes the distribution and can concentrate failures into the same incident. Use traces and measured joint timings instead of adding percentiles.

A synchronous dependency can hold an entire wave of connections waiting. Give auth and quota calls their own deadline and concurrency limit. Use remaining request time for upstream selection and work. If the BFF and mesh both permit two attempts per hop, one request can already cause four upstream attempts before a client retries. Pick one owner for retries, bound them with a budget, and propagate cancellation to release capacity when callers give up.

### Buffering eats the heap

If 2,000 uploads hold 8 MiB each in the proxy, the payloads alone occupy about 15.6 GiB. Full buffering may be appropriate on a small route with a hard body limit, for example to validate a bounded JSON schema. For large uploads, stream with backpressure so a slow upstream causes the gateway to pause reading, and cap both per stream and process buffers. A signed direct upload can also move file traffic to object storage. [Envoy overload manager](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/operations/overload_manager).

Server-Sent Events (SSE) need chunks to flush promptly, and WebSocket sessions can stay open for hours. Buffering can erase the expected update cadence before it causes memory pressure. Keep an idle timer appropriate to the route, bound concurrent streams, and plan draining and reconnection. Once response bytes have reached the client, replaying the call can duplicate events or leave a corrupted response. [Server-Sent Events in Production](/field-notes/server-sent-events/) · [WebSocket in Production](/field-notes/websocket/).

### One tenant fills a shared resource

A plugin can leak memory or consume most of a worker's CPU. A regex with expensive backtracking, where the engine supports it, can tie up that worker and delay unrelated tenants. Supply plugin owners with execution and memory budgets, and use a regex engine with predictable matching bounds. Meter filter time and bytes, load shed at memory or queue thresholds, and isolate expensive workloads with distinct worker pools, processes, or cells. A per tenant request counter by itself cannot contain the work done after admission.

## Capacity, isolation, and diagnosis

Start with one configuration and replicas across independent availability zones. The gateway can be stateless for user sessions while still holding connections, key caches, quota leases, and the installed configuration. Losing a replica loses that ephemeral state and triggers reconnects and cold pools. Balance new connections over surviving replicas, prepare capacity to carry the peak with a zone out, and drain connections before terminating healthy replicas. Benchmark different mixes of TLS handshakes, streaming connections, and transcoding. A single requests per second figure hides the saturation limit for each workload.

At a larger scale, separate external from internal gateways when their exposure and policy differ, or use cells, which are repeatable groups with their own gateway deployment, capacity, and configuration rollout. Route a tenant or domain to its assigned cell, leaving headroom for failover. Cells that share an authorization service, quota database, or simultaneous configuration push still share those failure modes. In multiple regions, keep policy read paths regional where possible and reserve regional slices of global quotas if a request cannot afford a cross region consensus path. Strict global allocation during a partition requires either denying new grants or bounding what each region can spend independently.

Operations starts with time attributed to the component that used it. Record gateway filter and queue time, policy calls, upstream connection or stream acquisition, upstream time to first byte, and response streaming separately. Total request time minus upstream time can mislead when streams overlap or a slow client delays completion. Measure p50, p95, and p99 by route and response source. Use route templates as metric labels and keep specific tenant IDs in controlled logs or sampled traces to contain metric cardinality.

A gateway can emit `401` for missing or invalid credentials, `403` for a denied operation, `429` for confirmed throttling, `502` for an invalid upstream response, or `504` after an upstream timeout. A backend can send several of the same codes. Log whether a policy filter, the gateway's upstream handling, or the backend produced the response. Include route, attempt count, response reason, and configuration version. Monitor accepted and rejected configuration updates, propagation and stale replicas, event loop lag, filter duration, limiter and WAF decisions, pool queue depth, and dropped telemetry. Exclude bearer tokens and redact sensitive payloads. [HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html).

Netflix documented a mature example in 2023. As Zuul adopted mTLS to its origins, connection churn mattered. HTTP/2 multiplexing and assigning each gateway loop a subset of upstream servers reduced the number of connections needed. That choice has a load distribution cost if subsets are small or endpoint health changes unevenly. Cloudflare's 2022 Pingora writeup describes a different design, with a shared connection pool across threads inside the proxy process. Sharing improves reuse across workers and requires coordination over shared state. In both systems the number of legitimate request arrivals was only one input to connection capacity. [Netflix's connection churn analysis](https://netflixtechblog.com/curbing-connection-churn-in-zuul-2feb273a3598) · [Cloudflare's Pingora writeup](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/).

## What changed at the gateway

### Kubernetes gives route ownership a home

Kubernetes Gateway API reached general availability in October 2023 for `GatewayClass`, `Gateway`, and `HTTPRoute`. Version 1.1 in May 2024 brought `GRPCRoute` and mesh support into the Standard channel. The infrastructure provider supplies a controller and class, platform operators manage listeners and eligible attachments, and app owners manage routes. Common rules such as header matches and weighted routing can move from controller specific Ingress annotations into typed resources. A controller reconciles those resources into a working data plane. Portability still depends on conformance and the features it implements, especially authentication and quota extensions. [Kubernetes Gateway API v1.0](https://kubernetes.io/blog/2023/10/31/gateway-api-ga/) · [Kubernetes Gateway API v1.1](https://kubernetes.io/blog/2024/05/09/gateway-api-v1-1/).

In 2026, version 1.5 brought client certificate validation into the Standard channel. Version 1.6 did the same for `TCPRoute` and `UDPRoute`. The same configuration family can now describe encrypted HTTP listeners and more Layer 4 routes. Per operation admission still requires inspecting the application request. [Kubernetes Gateway API v1.5](https://kubernetes.io/blog/2026/04/21/gateway-api-v1-5/) · [Kubernetes Gateway API v1.6](https://kubernetes.io/blog/2026/08/03/gateway-api-v1-6-release/).

### Extensions gain an isolation boundary

Proxy-Wasm defines an ABI, the calls and data layout shared between a proxy host and a WebAssembly plugin. Envoy and Istio work on this approach was public in 2020. A host can restrict which calls a module makes and isolate module memory from the rest of the proxy more directly than a native in process extension. Startup and compilation, memory per VM, and copying or encoding data across the ABI can be visible costs. Plugins still consume CPU inside the sandbox. Test execution bounds, failure behavior, and version compatibility across runtimes. Envoy documents its HTTP Wasm filter as experimental. [Google's proxy Wasm overview](https://opensource.googleblog.com/2020/03/webassembly-brings-extensibility-to.html?m=0) · [Envoy Wasm filter](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/wasm_filter).

### GraphQL routing uses the query as an input

A federated GraphQL router takes a composed schema, builds a query plan for fields owned by multiple subgraphs, and executes dependent fetches in order while running independent fetches concurrently. It assembles the GraphQL response and can cache plans to reduce planning cost. An API gateway can sit before it and enforce access and tenant quotas on the GraphQL route. The router needs limits on operation complexity and fanout because one HTTP request may trigger many subgraph calls. Field ownership and authorization still have to be explicit in the graph and its services. [Apollo supergraph routing](https://www.apollographql.com/docs/graphos/routing/v1/about-router).

### Model traffic changes the unit of admission

Cloudflare announced an AI gateway beta in 2023, and the Envoy AI Gateway project released version 1.0 in June 2026 after an initial release in 2025. The project took the name Agent Router in September 2026. Provider credentials, tenant limits, and request tracing fit the established gateway role. Model routing adds decisions about supported parameters, cost, and token budgets. For streamed responses over SSE, the final output token count may be known only at completion. Reserve a bounded amount before dispatch, reconcile against reported use, and define how canceled streams are charged. [Cloudflare's 2023 announcement](https://blog.cloudflare.com/announcing-ai-gateway/) · [Envoy AI Gateway 1.0 release](https://theagentrouter.ai/blog/v1.0-release-announcement/).

Failover across providers before response bytes are sent can keep a route available. Models still differ in output quality, tool calls, and data handling, and an interrupted stream may already have incurred cost. Semantic caches, which reuse an answer for a similar prompt, need isolation by tenant and permission, model and prompt version, and a definition of what equivalence is acceptable. Prompt guardrails are checks with coverage and error rates that vary by implementation. Treat similarity based reuse and guardrails as emerging policy choices, and measure failures with the same care as latency or throughput.

## Deciding what the gateway should own

For a few private endpoints with one team and a stable host, a reverse proxy and service middleware may already meet the requirements. A shared gateway earns its place when several independently operated services need a consistent public contract and a shared place to apply identity, admission, and routing policy. An additional network hop, its software updates, and the on call load are part of that decision. Count the full cost of any synchronous dependencies introduced by a new filter.

Before moving a rule to the edge, name the authoritative state, the team that controls it, and the amount of staleness allowed. A tenant quota can have one owner with limited grants to replicas. An order's edit permission uses the record at the service. Before making the gateway a shared platform, decide how a route migrates from one cell or implementation to another, how a config version is rolled back, and how operators will tell a gateway rejection from an upstream failure. Exercise those paths with a disconnected control plane and a slow dependency before rollout.

The public contract is the stable part of the request path. The gateway admits a request, converts it where needed, and hands it to an owner. Client teams can change response assembly in a BFF, and service teams can move implementations behind the route. During a failure, the owner should be able to identify the rejected or delayed stage, keep the affected cohort bounded, and let unaffected requests continue through their own budgets.

## Further Reading

- [Envoy: Life of a Request](https://www.envoyproxy.io/docs/envoy/latest/intro/life_of_a_request) follows sockets, filters, streams, and upstream pools through a concrete proxy.
- [Envoy xDS protocol](https://www.envoyproxy.io/docs/envoy/latest/api-docs/xds_protocol) describes subscriptions, acknowledgments, and ordering across dependent configuration resources.
- [RFC 8725: JWT Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html) explains how to bind JWT verification to the intended issuer, audience, and token type.
- [RFC 7662: Token Introspection](https://datatracker.ietf.org/doc/rfc7662/) specifies how a protected resource asks about the current state of an OAuth access token.
- [Netflix: Curbing Connection Churn in Zuul](https://netflixtechblog.com/curbing-connection-churn-in-zuul-2feb273a3598) shows why multiplexing and endpoint subsetting were useful after adding mTLS.
- [Cloudflare: How We Built Pingora](https://blog.cloudflare.com/how-we-built-pingora-the-proxy-that-connects-cloudflare-to-the-internet/) connects thread and pool design to upstream connection reuse.
- [Redis rate limiting](https://redis.io/docs/latest/develop/use-cases/rate-limiter/) describes atomic quota operations and the data structures for different windows.
- [Envoy gRPC JSON transcoding](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/grpc_json_transcoder_filter) shows how descriptors and HTTP annotations define the translation.
- [Backends for Frontends](https://learn.microsoft.com/en-us/azure/architecture/patterns/backends-for-frontends) describes when to give different clients separate response assembly services.
- [Kubernetes Gateway API v1.0](https://kubernetes.io/blog/2023/10/31/gateway-api-ga/) explains how networking configuration is divided between infrastructure operators and application owners.
- [Apollo supergraph routing](https://www.apollographql.com/docs/graphos/routing/v1/about-router) explains how a router turns a GraphQL operation into coordinated service calls.
- [Envoy AI Gateway 1.0 release](https://theagentrouter.ai/blog/v1.0-release-announcement/) documents, on the renamed project's site, a concrete implementation of model traffic routing and usage policies.
