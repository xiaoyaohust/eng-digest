---
title: "Flight Entertainment System Design: Offline Playback on an Aircraft Edge"
description: "Design an in-flight entertainment system for 300 seats with local DRM, full-cabin media failover, signed atomic releases, and a 30-minute airport update window."
date: 2026-12-27
topic: "Infrastructure & Developer Platforms"
level: [staff, principal]
tags: [system-design, edge-computing, video-streaming, postgresql, offline-first, content-distribution]
featured: true
draft: false
socialImage:
  src: "/social/flight-entertainment-system.png"
  alt: "Flight Entertainment System Design. Signed releases on the ground, offline playback for 300 seats."
  width: 1200
  height: 630
---

Once the cabin door closes, a passenger should be able to start a movie, seek to a new scene, and resume after a seatback reboot even if the aircraft spends the entire flight disconnected from the ground. At the next stop, the airline has 30 minutes to deliver as much of the next release as it can. A half-downloaded release must never become visible to passengers.

Treat each aircraft as an autonomous edge cell managed by a ground control plane. The ground packages and signs a complete release, and the aircraft serves the catalog, authorized media, progress, and crew notices over its private cabin network. Design for sustained LAN and SSD throughput under full-cabin failover and for the airport transfer window. Internet API QPS is a secondary concern. Avionics stay in an independent safety domain with no control path from IFE.

## Requirements and boundaries

The initial deployment serves **300 airline-managed seatback devices**. It assumes short ground connectivity and preloaded rights that permit offline playback. Satellite internet can be available without becoming a dependency. The airline and its suppliers determine the approved hardware, airworthiness, and DRM requirements.

| Priority | Capability |
| --- | --- |
| P0.1 | Browse and search movies, episodes, and music by type, language, and rating. Show details, let passengers choose audio and subtitles, and support adaptive bitrate (ABR) playback, pause, and seek. |
| P0.2 | Target content by aircraft type, route, and license window. Resume delta downloads, verify signatures and integrity, activate atomically, and roll back safely. |
| P0.3 | Serve content offline, contain seat or server failures, and lower bitrates when the cabin LAN is congested. |
| P0.4 | Authenticate local devices and sessions, enforce offline DRM, and isolate the avionics safety domain. Derive the seat on the server for sensitive operations. |
| P1.1 | Keep seat sessions, languages, captions, kids mode, and resume state scoped to the current flight and passenger. |
| P1.2 | Render locally stored maps and the route, position, altitude, speed, and ETA from approved one-way snapshots. Mark stale data. |
| P1.3 | Push crew text notices and status prompts, support catch-up after reconnect, and track receipt. Certified cabin safety announcements stay on the independent PA system. |
| P2.1 | Offer watchlists, continue watching, and editorial picks prepared on the ground. |
| P2.2 | Track heartbeat health, help the crew and ground staff diagnose problems, and buffer telemetry for batch upload. |
| P3 | Out of scope: BYOD, internet live streams, retail and payments, seat-to-seat messaging, online multiplayer, cross-flight accounts or personalization, and cabin service or safety controls. BYOD can be added later. Separate systems can own the excluded operational capabilities. |

| Constraint | Design target |
| --- | --- |
| Availability | Core features work for 12 to 16 hours without ground connectivity. Target 99.9% core playback availability per flight, about 43 seconds of downtime per 12 hours. One faulty seat is isolated, and either media node can serve the full cabin. With both nodes or the entire cabin network unavailable, seats can play only permitted preinstalled fallback content. |
| Latency and quality | Catalog/API p95 ≤200 ms, first play p95 ≤2 s on a healthy LAN, rebuffer ratio <0.5%, and notice delivery to online seats p95 ≤2 s. Target a 5-second flight snapshot refresh, subject to the approved data feed. |
| Consistency | Pin a verified release per flight and check release pointers and authorization against local authoritative state. Order preferences and progress per session, with reconciliation for temporarily missing checkpoints. Keep maps fresh within the source contract and deliver committed notices at least once. |
| Durability | Commit critical metadata locally. Healthy synchronous replicas target RPO=0 for acknowledged writes, and degraded operation exposes the increased risk. Clients checkpoint progress every 15 seconds and can replay uncommitted updates. Low-priority logs can be sampled or dropped. |
| Safety and privacy | Segment networks, grant least privilege, verify signatures, protect offline key material, and clear passenger data at session boundaries. Fail closed for security and content rights. Keep flight safety independent of IFE. |
| Operations | Work within aircraft power, cooling, weight, and hardware limits. Treat the 30-minute turnaround as a best-effort update window and keep aircraft operations independent of completion. Report health, versions, and verification results. |

## Size for the cabin and the turnaround

### Aircraft network and disk

For a 12-hour flight with 300 seats, plan for a typical peak of **180 streams (60%) at 3 Mbps**, or **540 Mbps ≈ 67.5 MB/s**. A 30% allowance for protocol overhead, bursts, and background traffic brings that to **702 Mbps**. A 1 GbE backbone can cover this case but leaves insufficient margin for high-bitrate playback across a full cabin on one node.

For the worst case, **300 × 4.5 Mbps = 1.35 Gbps**, with 4 Mbps of video per stream plus an allowance for audio and other overhead. Apply the same factor of 1.3 to budget **1.76 Gbps** of network capacity on **each** media node. Use a **10 GbE-class backbone**, size access links by cabin zone, and measure real throughput with the airframe's wiring. At 1.35 Gbps, the payload alone consumes about 169 MB/s of reads. Require **≥250 MB/s sustained effective reads per node**, including concurrent random access, seeks, cache misses, and TLS overhead. The edge serves pre-encoded media.

With 4-second segments, 180 streams generate 45 video GETs/s plus roughly 45 audio GETs/s, or about 90 total. A full cabin generates about 150/s. If 300 seats start in 10 seconds, the rate is 30 start sessions/s, each with multiple manifest, license, and initial segment requests. Test that burst and random seeks. At the same time, heartbeats generate 300/30 = 10 requests/s, progress 180/15 = 12/s, and map polling 300/5 = 60/s. A coordinated home-screen launch adds about 90 API requests/s (300/10 × 3). The control plane sees tens to roughly 100 QPS in steady state and a few hundred at startup. A local SQL instance has ample scope without sharding.

### Per-aircraft storage

Three video renditions at 1/2/4 Mbps total 7 Mbps. Reserve another 0.5 Mbps for audio and auxiliary data, giving 7.5 Mbps for sizing. Use device capabilities and media type to pick the actual encoding ladder.

| Content | Estimate |
| --- | --- |
| Movies | 200 × 2 hours × 7.5 Mbps ÷ 8 ≈ 1.35 TB |
| Episodes | 300 × 45 minutes × 7.5 Mbps ÷ 8 ≈ 0.76 TB |
| Other assets | 0.3 TB for audio, posters, maps, and captions |
| Library | Approximately 2.4 TB, budgeted at 3 TB |
| Each media node | 8 TB usable SSD for up to 3 TB active, up to 3 TB staging or rollback, plus headroom |

Each node holds an independent media replica. Content addressing makes typical increments smaller. RAID can absorb a disk failure, while independent nodes and backups cover different failures. The catalog is roughly 10 MB for 2,000 items at 5 KB each, excluding segment references. One latest checkpoint per title costs about 3 MB per flight at 300 passengers × 20 entries × 0.5 KB. Raw heartbeats alone add 432 MB per flight (300 seats × 1 KB × 12h/30s). Compress and aggregate them and cap the spool at 0.5 to 1 GB per flight including other events. Keep a bounded budget for several flights so logs cannot fill the media disk.

### Fleet distribution

For 500 aircraft a 100 GB increment per aircraft is **50 TB per round**. A 3 TB active library per aircraft gives **1.5 PB of active logical content**, or **3 PB across two replicas**, excluding staging. Airports can cache objects shared across multiple aircraft.

Moving 100 GB in 30 minutes requires approximately **444 Mbps effective** (100 GB × 8 ÷ 1,800 s) or **635 Mbps nominal at 70% utilization**. A 200 Mbps airport link delivers only **31.5 GB** in the same window at that utilization. If 10 aircraft update concurrently at the higher rate, they need about **6.35 Gbps** at the airport. Pre-stage objects in regional and airport caches, transfer hashes in priority order, and resume across stops. Flight-serving capacity scales per airframe. Distribution and aggregation are fleet-scale workloads on the ground.

<figure>
  <a href="/images/system-design/flight-entertainment-system/capacity-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/capacity-en.svg" width="420" height="727" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Typical and full-cabin throughput with headroom, the 8 TB per-node SSD budget, and the bandwidth needed for 100 GB versus the 31.5 GB a 200 Mbps link delivers in 30 minutes." /></a>
  <figcaption>Figure 1. Either media node must carry the full 1.76 Gbps plan alone. On the ground, 100 GB does not fit through a 200 Mbps link in one stop, so airports cache objects and downloads resume across stops.</figcaption>
</figure>

## Ground to aircraft architecture

<figure>
  <a href="/images/system-design/flight-entertainment-system/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/architecture-en.svg" width="420" height="957" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="A ground CMS, packager and release service publish signed deltas to the aircraft update agent. Seat and crew requests use the local app or redundant media nodes synchronously. The local durable queue drives SSE and a ground-only telemetry upload. An independent avionics domain sends approved data through a one-way gateway." /></a>
  <figcaption>Figure 2. Solid teal lines are synchronous requests and dashed lines are asynchronous work. Seats and crew depend only on services inside the aircraft, and avionics data flows one way.</figcaption>
</figure>

| Component | Responsibility |
| --- | --- |
| Ground CMS, Packager, Release Service | Manage metadata, routes, rights, and target versions. Encode offline, package HLS/CMAF with multiple tracks, and publish a signed immutable manifest. Keep release and targeting metadata in Ground SQL. |
| Ground Object Store and CDN | Serve hash-addressed objects and versioned manifests with HTTP Range and airport pre-caching. Transfers to aircraft run on the ground. |
| Update Agent | Authenticate the ground peer, verify manifests, fetch missing objects, verify both nodes, and install the local catalog. Activate on the ground with no active passenger sessions. Persist checkpoints and installation reports. |
| IFE App Backend and Local License | Own sessions, search, playback authorization, preferences, map snapshots, announcements, and operations reads. Commit critical state to local SQL. |
| Media Server A/B | Serve immutable encrypted objects, manifests, and captions from independent SSD replicas. Enforce local authorization and HTTP Range, with concurrency limits and health-based routing. Each node can serve the full cabin. |
| Local SQL and durable queue | Keep version pointers, session state, progress, and notices in the same database as the release tables. A transactional outbox and a bounded durable spool feed the event dispatcher and telemetry uploader. |
| Seat clients and crew console | Managed seats cache UI state and media buffers locally, decode media, and choose bitrates. The console uses separate crew authentication and routes for notices and diagnostics. |
| Flight Data Gateway | Accept a minimal, approved, read-only feed from independent avionics. Validate timestamps and sequence numbers and expose the latest valid snapshot to IFE. |

The app and media services can share the same pair of edge servers as separate logical roles. Each media node holds the verified blob index and bytes. The release database and local SQL in the diagram are different sets of tables in one aircraft database. The ground update and telemetry uplink have distinct paths.

**Synchronous requests** include catalog and detail reads, playback authorization, media GETs, progress submissions, and the transaction ACK for creating a notice. Media bytes go directly from the media nodes to clients. **Asynchronous work** includes dispatching notices from the outbox to SSE, replay from durable notice history on reconnect, batched telemetry upload on the ground through Ground Ingest and a durable queue to Fleet Monitoring, and large file downloads and installation reports. Passengers can use the aircraft cell without a public message broker.

## Data model, caches, and consistency

### Ground control plane

Ground PostgreSQL tracks release and fleet state, while the object store holds the bytes. The aircraft receives immutable release snapshots. In the schemas below, PK denotes a primary key, FK a foreign key, and IDX a query index.

```text
aircraft(aircraft_id PK, fleet_type, airport_id,
         installed_release_id, last_seen_at)
release(release_id PK, manifest_hash, signature,
        policy_id, valid_from, valid_until, status)
release_target(aircraft_id, release_id, status,
               updated_at, failure_reason)
  PK(aircraft_id, release_id)
  IDX(aircraft_id, updated_at DESC)
blob(blob_hash PK, byte_size, object_key)
release_blob(release_id, blob_hash)
  PK(release_id, blob_hash)
install_report(aircraft_id, attempt_id, release_id,
               status, received_at)
  PK(aircraft_id, attempt_id)
telemetry_receipt(aircraft_id, batch_id, received_at)
  PK(aircraft_id, batch_id)
```

The immutable manifest includes `release_item`, `content_text`, `track`, blob references, and offline license metadata. Its signature binds the `release_id`, hash set, targeting, and validity period. Objects are addressed by SHA-256 hash. Create the release and targets in a transaction, mark the release `READY` once its signed manifest and all blobs exist, and issue a new release for changes. Ground deduplicates reports on `(aircraft_id, attempt_id)`. It checks the reported `release_id` and current job generation before conditionally updating `release_target` and `aircraft.installed_release_id`, so a delayed report cannot roll back ground state. Aircraft can report later.

### Aircraft catalog and releases

The aircraft stores its catalog, activation pointer, and object verification state in local PostgreSQL.

```text
release(release_id PK, manifest_hash, valid_from,
        valid_until, status, verified_at)
local_config(config_id PK=1, active_release_id)
release_item(release_id, content_id, type, category,
             duration_ms, rating_level, featured_rank,
             manifest_hash, poster_hash, drm_policy_id)
  PK(release_id, content_id)
  IDX(release_id, type, category, featured_rank,
      content_id)
content_text(release_id, content_id, lang, title,
             description)
  PK(release_id, content_id, lang)
track(release_id, content_id, track_id, kind,
      lang, codec, bitrate, manifest_hash)
  PK(release_id, content_id, track_id)
drm_policy(release_id, drm_policy_id,
           valid_from, valid_until, policy_flags,
           offline_key_ref)
  PK(release_id, drm_policy_id)
release_blob(release_id, content_id, blob_hash)
  PK(release_id, content_id, blob_hash)
device_blob(node_id, blob_hash, byte_size, status,
            verified_at)
  PK(node_id, blob_hash)
flight(flight_id PK, release_id FK, state,
       started_at, expected_end_at)
install_job(release_id, node_id, blob_hash,
            downloaded_bytes, status, updated_at)
  PK(release_id, node_id, blob_hash)
```

A stable `content_id` spans releases. Each `release_item` binds one version, with localized titles and tracks in `content_text` and `track`. The media entry object is `manifest_hash`, and every segment it references must be an authorized hash in `release_blob`. Blobs stay on SSD. The signed `drm_policy` refers to protected offline material through `offline_key_ref`. Package public assets such as maps as `type='resource'` with blob mappings and filter the passenger media catalog to playable types.

The agent checkpoints downloads in `install_job` and tracks verified objects per node in `device_blob`. Activation changes `local_config.active_release_id` in a transaction. Flight creation copies the pointer into `flight.release_id`, which all clients on that flight use until the flight ends.

### Sessions, playback, announcements, and devices

```text
seat_session(session_id PK, flight_id FK, seat_id,
             device_id, state, lang, subtitle_lang,
             volume_cap, max_rating_level,
             settings_version, parent_pin_hash, created_at)
  UNIQUE(flight_id, seat_id) WHERE state='ACTIVE'
playback_state(session_id, content_id,
               play_epoch, last_seq, position_ms,
               completed, updated_at)
  PK(session_id, content_id)
  IDX(session_id, updated_at DESC, content_id)
playback_request(session_id, request_id,
                 content_id, play_epoch, grant_ref,
                 expires_at)
  PK(session_id, request_id)
watchlist(session_id, content_id, created_at)
  PK(session_id, content_id)
  IDX(session_id, created_at DESC, content_id)
announcement(flight_id, seq, announcement_id,
             request_id, severity, body, expires_at,
             created_at)
  PK(flight_id, seq)
  UNIQUE(flight_id, request_id)
announcement_ack(flight_id, seq, seat_id,
                 received_at)
  PK(flight_id, seq, seat_id)
flight_counter(flight_id PK, next_announcement_seq)
device(device_id PK, seat_id UNIQUE, cabin_zone,
       app_version, last_seen_at, health, error_code,
       heartbeat_epoch, heartbeat_seq)
  IDX(cabin_zone, last_seen_at)
outbox(event_id PK, event_type, flight_id, payload,
       created_at, status, attempts, next_retry_at)
  IDX(status, next_retry_at)
telemetry_spool(event_id PK, flight_id, device_id,
                payload, priority, created_at)
```

The backend assigns a seat session from the device certificate and current flight and clears passenger-private data at handoff. A new playback grant atomically increments `play_epoch` for the session and title and sets `last_seq=0`. Checkpoints are accepted only in that epoch and only when the sequence advances. This preserves backward seeks. Announcements get a monotonic flight-local sequence, with the announcement and outbox rows committed together. `device` holds the latest health snapshot, keeping raw history out of the operational table.

### Cache and object model

<div class="table-scroll" role="region" aria-label="Cache and object model" tabindex="0">

| Layer | Keys, contents, and authority |
| --- | --- |
| Seat client | Cache permitted catalog metadata under `catalog:flight_id:release_id:lang:settings_version`, posters in a `poster:blob_hash` LRU, and preferences, progress, and pending writes under `session:session_id:preferences/progress`. Grow the media buffer to 10 to 20 seconds after fetching the first chunks. Clear prior passenger state at session change. |
| App backend | Cache immutable metadata by `release_id` and personal state by `session_id`. Refresh or invalidate after writes. Keep the last valid `flight_status:{flight_id}` with `received_at`, `source_seq`, and `source_time`. SQL and signed manifests remain authoritative. |
| Media node | Store immutable `/blobs/{sha256}` on SSD with the OS page cache. Choose a manifest by release, content, and device capability. Load the signed release/content-to-blob index, verify it against the pinned release at startup, and check it and the token locally on each GET. |
| Authorization | Cache only still-valid grants. Enforce expiry and flight scope, require signed releases, and update the authorization version with `settings_version` on a kids-mode change. Revoke outstanding grants where possible, require clients and nodes to apply current policy, and bound residual access by the short token TTL. Suspend new grants if policy cannot be checked. |

</div>

### Storage and queue choices

| Decision | Trade-off |
| --- | --- |
| Aircraft PostgreSQL | One relational instance can handle the query volume. Transactions cover activation and flight pinning, notice sequencing and outbox, and session and progress compare-and-swap (CAS). Composite indexes and joins support release, type, category, and language. A synchronous standby adds controlled write failover at the cost of replication and maintenance. |
| SQLite and local KV | SQLite suits signed read-only catalog snapshots, client-side checkpoints, and even a single onboard writer with backups. WAL supports concurrent readers, but writer contention, replication, and failover need handling. RocksDB or another embedded KV suits progress upserts and immutable lookups. Multi-filter queries, uniqueness, ordering, and outbox transactions would need extra indexes or coordination. Use SQLite for seat checkpoints and a signed catalog snapshot for degraded reads. |
| Ground SQL vs. Dynamo-style KV | SQL fits scheduling by aircraft, version, and status, and keeps release and targeting updates transactional for 500 aircraft. KV can fit much larger fleets with fixed access patterns such as aircraft to latest release, with more secondary-index and conditional-write design. An object store keeps large blobs out of SQL WAL, backups, and replication. |
| Catalog search | For roughly 2,000 items, start with a cached release and normalized prefix or substring search. Add PostgreSQL FTS/trigram indexing or a local search index if multilingual tokenization requires it. |
| Durable queue | A local outbox shares a transaction with notices and release events, and a bounded spool recovers after power loss and retries uploads. Kafka or RabbitMQ on the aircraft would add resource and maintenance cost. A ground queue decouples ingestion, replay, and consumer scaling across 500 aircraft. |

### Consistency by operation

| State | Guarantee and failure behavior |
| --- | --- |
| Release and flight versions | Local transactional activation follows validation of both replicas. Flights pin one release. Ground targets and actual installations converge asynchronously across the fleet. |
| Authorization, kids mode, and crew roles | Authoritative checks and writes are local and consistent. Cached grant revocation has a bounded window. License and key expiry are hard limits. Fail closed for unverifiable new grants. |
| Announcements | Persist and order per flight before ACK. Deliver at least once and deduplicate or catch up by sequence. Online receipt is observable separately from commit and gives no evidence that a passenger read the notice. |
| Progress, preferences, watchlists, maps, and telemetry | Session transactions order writes. Optimistic seat updates converge with the backend. Use epoch/sequence for progress and version CAS for preferences. Maps show the latest valid snapshot with a freshness indicator. Telemetry converges asynchronously and may drop low-value events. |

## External APIs

Use HTTPS for onboard requests. The server derives flight, seat, and session from managed-device identity and the session token. Catalog cursors are opaque and bind `release_id`, filters, and the last sort tuple. A release or policy mismatch returns 409 and triggers a catalog refresh. Cap `page_size` at 50 and make repeated POSTs safe with an idempotency key or business sequence.

```text
POST /v1/sessions
  -> {session_id, flight_id, release_id, token, settings,
      heartbeat_epoch}
GET /v1/catalog?type=movie&category=action&lang=zh&cursor=...
  -> {release_id, items[], next_cursor}
GET /v1/catalog/search?q=...&lang=zh&cursor=...
GET /v1/content/{content_id}
  -> {title, duration_ms, rating, tracks[], resume_ms}
POST /v1/playbacks
  {content_id, request_id, device_capabilities}
  -> {play_epoch, manifest_url, media_token,
      expires_at, license_challenge_url, resume_ms}
POST /v1/licenses {challenge, media_token}
  -> device-bound DRM license (offline valid)
GET /media/{release_id}/{content_id}/{blob_hash}
  Authorization: media_token; supports Range
PUT /v1/progress/{content_id}
  {play_epoch, seq, position_ms, completed}
  -> {accepted, last_seq}
PATCH /v1/preferences
  {settings_version, lang, subtitle_lang, kids_policy,
   parent_pin_proof}
  -> {new_version, settings}; 409 on conflict
GET /v1/continue-watching?cursor=...
GET /v1/watchlist?cursor=...
PUT /v1/watchlist/{content_id}
DELETE /v1/watchlist/{content_id}
GET /v1/flight/status
  -> {position, altitude, speed, eta, source_time,
      received_at, stale}
POST /v1/crew/announcements
  {request_id, severity, body, expires_at}
  -> {announcement_id, seq} (persisted)
GET /v1/announcements?after_seq=N
GET /v1/announcements/stream (SSE, Last-Event-ID)
PUT /v1/announcements/{seq}/ack
POST /v1/devices/heartbeat
  {app_version, health, error_code, heartbeat_epoch, seq}
POST /v1/devices/logs {events[]}
GET /v1/crew/devices?zone=...&status=...

Ground boundary: authenticated aircraft / admin
POST /v1/admin/releases {policy, content_refs}
  -> {release_id, status}; 202 accepted
GET /v1/aircraft/{aircraft_id}/target-release
GET /v1/releases/{release_id}/manifest
GET /v1/blobs/{blob_hash} (Range)
PUT /v1/aircraft/{aircraft_id}/install-reports/{attempt_id}
POST /v1/aircraft/{aircraft_id}/telemetry-batches
  {batch_id, events[]} -> durable ACK
```

A `media_token` is a scoped credential for fetching encrypted objects. The separately issued DRM license lets the trusted player decrypt them. Clients pull VOD through a logical media endpoint that can switch healthy nodes. Small notices use SSE.

## Playback, releases, and failure handling

### P0.1 · Browse, search, and stream

Encode multiple HLS/CMAF bitrates and independent audio and subtitle tracks on the ground. After establishing a session, a seat reads catalog and detail from the pinned `flight.release_id`, filtered by rating, type, category, and language. A playback request checks device, session, kids mode, and the rights window, then uses `playback_request` to idempotently upsert `playback_state` and allocate an epoch. The client gets the local media URL and token, completes the DRM challenge locally, and fetches master and variant manifests, tracks, and segments. Playback and seeks use the manifest time index, so a seek can fetch its target segment directly.

Read `:r` and `:max_rating` from the session and flight. The keyset query below shows the single-language case. In production use a `LEFT JOIN` for the preferred language and `COALESCE` with a default-language record so a missing translation preserves the item.

```sql
SELECT i.content_id, t.title, i.poster_hash
FROM release_item i JOIN content_text t
  ON (t.release_id,t.content_id) =
     (i.release_id,i.content_id)
WHERE i.release_id=:r AND i.type=:type
  AND i.category=:category AND t.lang=:lang
  AND i.rating_level<=:max_rating
  AND (i.featured_rank,i.content_id) > (:rank,:id)
ORDER BY i.featured_rank,i.content_id LIMIT 50;
```

Add `t.title ILIKE :normalized_pattern` or a local search index for search, retaining the release and policy filter and stable rank/ID cursor. Keep `featured_rank` non-null with a common high value for unfeatured items. Details use the release and content primary keys, and `track WHERE release_id=:r AND content_id=:c` loads the audio and subtitles. Check all object references against `release_blob`.

Size the bitrate ladder and ABR feedback for the cabin LAN. Fetch 1 to 2 short segments or smaller startup chunks, based on load tests, before growing to a 10 to 20 second buffer. Requiring 30 seconds of prebuffer would miss the 2-second startup target. Keep audio and captions on the video timeline, measure NIC and TLS CPU costs using end-to-end HTTPS, and verify any zero-copy benefit on the target hardware. A pinned release and a keyset cursor keep paging stable across release transitions.

On a segment timeout or 404, use bounded backoff, try the same hash on the healthy node, and lower the bitrate if needed. A hash mismatch makes that replica unavailable and raises an alert. An already authorized stream can continue on a still-valid grant through an authorization outage. If the client cannot obtain a new grant, deny protected playback or offer permitted fallback. Use a watchdog for a faulty seat.

Budget 1.35 Gbps of payload and 1.76 Gbps per node in N-1 operation. Size cabin zones, apply fair per-seat concurrency and bandwidth limits, and give control traffic priority. Use the OS cache for popular segments and test parallel playback of different titles against random SSD reads. Jitter client starts and periodic calls. Zone affinity can localize traffic as long as cross-zone failover remains available.

### P0.2 · Install content, then activate the release

<figure>
  <a href="/images/system-design/flight-entertainment-system/installation-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/installation-en.svg" width="420" height="828" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The update agent downloads the manifest difference, checks and persists blobs on both nodes, then swaps the active release in a ground-only SQL transaction. New flights pin the release and GC protects referenced blobs." /></a>
  <figcaption>Figure 3. Objects are durable and verified on both nodes before one locked row makes the release visible to new flights.</figcaption>
</figure>

The release service selects content by aircraft type, route, and rights window, encodes and packages it, then uploads and checks all hash-addressed objects. It signs the manifest containing file hashes, release metadata, and license policy before marking the immutable release `READY` and assigning it to aircraft. On the ground, the agent pulls the target and computes the difference between all manifest hashes, including artwork and captions, and the verified set on each node.

```sql
SELECT DISTINCT rb.blob_hash
FROM release_blob rb LEFT JOIN device_blob b
  ON b.blob_hash=rb.blob_hash AND b.node_id=:node
     AND b.status='VERIFIED'
WHERE rb.release_id=:new_release AND b.blob_hash IS NULL;
```

Download missing objects to temporary files in priority order, checkpoint bytes per node in `install_job`, and resume with HTTP Range. Verify the full SHA-256 hash, flush the file with `fsync`, atomically rename it to its immutable path, and persist the directory entry before setting `device_blob=VERIFIED`. Once both replicas cover every reference and rights cover the expected flight, import the catalog and mark the local release `READY`.

During ground maintenance, lock the config row with `FOR UPDATE`. Inside that transaction, require a `READY` release, valid signature and time policy, zero missing blobs on both nodes, and no active flight or passenger session. Flight creation takes the same lock and copies the pointer into `flight.release_id`. Re-running a fully installed release before pointer activation is safe. Report the result by `attempt_id`.

```sql
BEGIN;
SELECT active_release_id FROM local_config
WHERE config_id=1 FOR UPDATE;
-- Require READY, valid signature and policy, both replicas complete,
-- and no active flight or passenger session before changing the pointer.
UPDATE local_config SET active_release_id=:new_release WHERE config_id=1;
COMMIT;
```

An SQL transaction cannot atomically commit SSD writes. Persist and verify objects before making the release visible. Hash checks verify bytes against the manifest. Signature checks and anti-rollback policy determine whether that manifest is trusted. Mark and sweep unreferenced objects while retaining every active, staged, flight-pinned, in-use, and recent rollback reference. Recheck the rollback release's signature, rights, and validity before any rollback.

On power loss, keep the previous legal release and resume from the saved checkpoint. If the temporary file disagrees with the checkpoint, truncate or reverify before resuming. If rename succeeded before the DB write, rehash and repair the record. An incomplete replica, a bad checksum, a full disk, or insufficient rights for the flight blocks activation and raises an alert. With no legal release, serve only permitted fallback. Retry a lost ground ACK idempotently without touching the active pointer.

At 444 Mbps effective, 100 GB fits in 30 minutes. At the slower airport, the same stop delivers only 31.5 GB. Pre-stage shared objects, deduplicate by hash, apply bandwidth quotas, and prioritize content by importance and expiry across several stops. Encrypted bytes deduplicate only when ciphertext matches, so re-encryption can defeat reuse. Queue work by airport or region and keep downloads within the cabin network and disk budgets. Activate only complete releases.

### P0.3 · Operate offline and contain failures

<figure>
  <a href="/images/system-design/flight-entertainment-system/failover-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/failover-en.svg" width="420" height="905" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The seat retries the same hash with the same grant on node B. A database standby is promoted only after fencing the old primary. Degradation progresses from loss of ground connectivity through local fallback for a cabin network outage." /></a>
  <figcaption>Figure 4. Media reads can move to any healthy replica at once, while SQL writes move only after the old primary is fenced. Each failure level keeps a smaller set of features.</figcaption>
</figure>

Each aircraft discovers local services or uses a fixed local failover endpoint. Check the media nodes independently. If A fails, the client can reuse an unexpired grant and its pinned release to fetch the same hash from B. Public DNS, authentication, license services, monitoring, and queues stay outside the in-flight dependency chain.

SQL has one writer and a synchronous standby. Promote the standby only when an independent onboard arbiter or a hardware fencing mechanism establishes that the former primary cannot write. A third arbitration failure domain can support this decision where the deployment allows it. With only two nodes and no reliable fencing, stop writes when leadership is uncertain. A missed heartbeat is insufficient proof.

Healthy synchronous replication gives **RPO=0 for acknowledged writes**. After fencing, a sole surviving writer can continue non-release writes if the degraded-mode policy allows it. Its RPO is then the unreplicated window. Alert on that risk and reconcile and resynchronize before restoring HA. Activation still requires both verified replicas. Avoid shared failure points such as an aircraft IFE switch, power supply, or NIC where certified hardware permits. Expect some in-flight TCP requests to retry when a service moves.

| Failure | Passenger and crew behavior |
| --- | --- |
| Ground link lost | Keep all preloaded features working locally. |
| One media node lost | Route to the surviving node and retry the same hash. Under LAN congestion, reduce bitrate, limit per-seat concurrency, prioritize control requests, and add retry jitter. |
| SQL writes unavailable | Serve a signed read-only catalog snapshot. Still-valid media and DRM grants can continue. Persist progress locally for replay. Reject unverifiable new grants and block activation and new announcement commits. |
| Both media nodes or cabin LAN lost | Show permitted preinstalled clips and static information at the seat. The full VOD library is unavailable. |

Test 300 seats starting together, a full load on either node, random seeks, and announcements during playback. Measure cabin-zone link utilization, startup p95, rebuffer ratio, segment p99 latency, disk and TLS load, replication health, and oldest queue age. Bound retries and pause recommendations or logs under pressure to contain cascading failures.

### P0.4 · Enforce device identity, offline rights, and isolation

<figure>
  <a href="/images/system-design/flight-entertainment-system/security-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/security-en.svg" width="420" height="794" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Four separated network domains, followed by device certificate authentication, local playback authorization, media token membership checks, and a separate offline DRM license." /></a>
  <figcaption>Figure 5. The media token controls which encrypted objects a seat can fetch. The DRM license controls whether the player can decrypt them.</figcaption>
</figure>

Separate the passenger IFE LAN, crew administration, ground update gateway, and independent avionics. Approved, minimal, one-way flight data is the only necessary input from avionics. TLS and scoped tokens control access to encrypted objects. DRM governs decryption by the trusted player and cannot prevent every form of copying.

A managed seat presents its provisioned certificate to establish a session. The service derives the seat and flight from the certified device mapping. For a playback grant, look up the active flight and join the active `seat_session` to verify the device and session. Load `release_item` by `(release_id, content_id)` and `drm_policy` by `(release_id, drm_policy_id)`. Check rating, rights window, device capability, and the protected material reference.

```sql
SELECT release_id FROM flight WHERE flight_id=:f AND state='ACTIVE';
```

Sign a token scoped to release, content, session, authenticated device, policy version, and expiry. At `POST /v1/licenses`, the local license service uses protected, supplier-supported offline material to answer the device challenge with a license bound to the device, content, and lawful window. Each media node checks its local token and session/policy cache and the requested hash's `release_blob` membership. Arbitrary storage paths and hashes from other titles are inaccessible. Keep ground signing keys separate from onboard decryption material.

Enforce kids mode on lists, details, and playback on the server. When the setting changes, bump the policy version and stop disallowed playback. Short-lived, device-bound tokens bound the revocation window. An immediate revocation guarantee would require a live check with the onboard authority and denial when refresh fails. Fail closed when trustworthy time or authorization material is unavailable, and never extend rights to cover a late arrival.

Isolate compromised or revoked devices, reject new grants, rate-limit them, and reconcile revocations with the ground. Offline operation relies on the preloaded revocation data and local isolation. Expired or damaged licenses block the affected content and leave any permitted fallback available. Keep the data path one-way and have the airline and relevant authorities review the actual isolation hardware and installation.

Replicate the authorization index with the media. Verify token signatures locally and keep database and ground DRM calls out of the segment path. Test a burst of a few hundred startup control requests and cap per-seat license retries. Protect high-priority control traffic with isolation and quotas.

### P1.1 · Keep progress and preferences within the seat session

<figure>
  <a href="/images/system-design/flight-entertainment-system/state-flows-en.svg" title="Open full-size diagram"><img src="/images/system-design/flight-entertainment-system/state-flows-en.svg" width="420" height="813" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Playback uses an epoch and increasing checkpoint sequence. Announcements commit with an outbox and replay by sequence. Telemetry is spooled locally and removed after the ground persists and acknowledges the batch." /></a>
  <figcaption>Figure 6. Progress is ordered by epoch and sequence, notices by a per-flight sequence with an outbox, and telemetry is deleted onboard only after a durable ground ACK.</figcaption>
</figure>

Scope passenger state by `session_id` within the flight. Start a session for a new flight or authorized seat handoff. On an ordinary app restart, resume the still-active session. Load default settings at a new session and clear the former session's progress, preferences, watchlist, and cached tokens at handoff. Ended sessions lose authorization, with bounded expiry for old tokens.

For `POST /v1/playbacks`, a durable `playback_request` record maps `request_id` to the same grant and epoch on retries. On first play insert `playback_state`. On later plays lock its row and increment the epoch. Save the request record and update the playback state in the grant transaction. Store only a `grant_ref` to protected, re-signable authorization data. Return the current resume position.

The seat persists position and a pending event locally, then sends an idempotent PUT every 15 seconds or at pause or exit. Validate position against `duration_ms`. Use epoch and increasing sequence to order checkpoints, allowing a newer checkpoint to move backward in the video or reset after completion. Read progress by session and content. Use version CAS for `PATCH /v1/preferences`, verify the parent PIN on the server, and use the current policy in both catalog and authorization.

```sql
UPDATE playback_state
SET position_ms=:pos, last_seq=:seq,
    completed=:done, updated_at=now()
WHERE session_id=:s AND content_id=:c
  AND play_epoch=:epoch AND last_seq<:seq;
SELECT position_ms, completed FROM playback_state
WHERE session_id=:s AND content_id=:c;
```

If writes are unavailable, retain the latest sequence and its position locally per epoch. Discard events when the server reports a stale epoch or ended session. A damaged seat disk can lose uncommitted progress. Keep a failed cache or stale authorization from crossing a policy or passenger change. The steady checkpoint rate is about 12 upserts/s (180/15s), so the composite key, coalescing, and jitter suffice. Purge expired state by flight.

### P1.2 · Show flight status from a local snapshot

Preinstall map data with the release as `type='resource'`. At the gateway, validate approved fields, coordinate ranges, source sequence, and freshness. For example, mark a snapshot stale after 15 seconds where the approved contract allows that threshold. Save the latest valid snapshot under `flight_status:{flight_id}` and serve `GET /v1/flight/status` with its source time and stale flag. Render position and the route locally. Use an approved ETA or label it as an estimate.

Discard out-of-order or invalid readings and handle clock rollback. Keep the last valid position with a stale marker when the feed goes down. The static route remains usable. If no valid snapshot exists, hide position and ETA. VOD continues independently. Keep any diagnostic history in the bounded telemetry spool. Position reads only need the in-memory snapshot.

At 300 seats polling every 5 seconds, the 60 QPS is served by constant-time cache lookups. Jitter polling or fan out lightweight SSE snapshots. The gateway feed is shared by all seats, without per-seat calls into the independent safety domain.

### P1.3 · Commit crew notices before pushing them

Authenticate the crew role and take a `request_id`. In one transaction lock `flight_counter`, assign `next_announcement_seq`, insert the announcement and outbox rows, advance the counter, and commit before ACKing. The dispatcher retries pending outbox items and notifies local SSE hubs. A seat shows the text banner or approved prompt and can ACK receipt. The independent PA remains the means for certified safety broadcasts.

```sql
SELECT * FROM announcement
WHERE flight_id=:f AND seq>:last ORDER BY seq LIMIT :n;
```

Register the stream before reading the `after_seq` backlog to cover the subscription race. Merge live and stored items by sequence, deduplicate repeats, and fetch gaps until the cursor is contiguous. Expired items still advance the cursor, for example with an explicit skip or tombstone. Reconnect by `Last-Event-ID`. Use an idempotent ACK upsert on `(flight_id, seq, seat_id)`, and show the crew receipt counts relative to registered online seats and which seats are missing.

An outbox closes the gap between a committed notice and a crashed dispatcher. Order dispatch per flight and let clients recover from out-of-order delivery. Cap per-connection buffering and disconnect slow consumers so they can catch up after reconnect. An SSE write records transport activity, while a client ACK records receipt. If the DB cannot commit, report the failure and direct the crew to the independent broadcast system.

About 300 SSE connections per plane at 1 to 2 KB per notice per connection yield approximately 300 to 600 KB of fanout traffic. Rate-limit crew writes and queue growth, and prioritize announcements over media contention and telemetry backlog. Live fanout stays onboard.

### P2.1 · Filter watchlists and resume against the current release

The CMS curates `featured_rank`. Watchlists and continue-watching stay local to the passenger session. An idempotent watchlist PUT or DELETE uses `(session_id, content_id)`. To load either list, join against the session's pinned release, apply the same rating policy as the catalog, and skip withdrawn titles. Continue-watching also filters out completed or zero-position entries.

```sql
SELECT p.content_id,p.position_ms,p.updated_at
FROM playback_state p JOIN release_item i
  ON i.content_id=p.content_id AND i.release_id=:r
WHERE p.session_id=:s AND NOT p.completed
  AND p.position_ms>0 AND i.rating_level<=:max_rating
ORDER BY p.updated_at DESC,p.content_id LIMIT 20;
```

Watchlists use a stable `watchlist.created_at DESC, content_id` keyset. Featured reads filter `release_id=:r AND rating_level<=:max_rating` and order by `featured_rank, content_id` with `LIMIT :n`. Scope private caches to the session, and require consent and an account model for any cross-flight profile.

If writes fail, flag limited availability and queue idempotent watchlist changes locally in operation order. The public featured list can still use cached catalog data. Session indexes keep the top-20 query off cabin-wide history, and the retention policy clears ended sessions. Omit recommendations when capacity is needed for playback.

### P2.2 · Diagnose locally and upload telemetry later

Update operational health from a jittered 30-second heartbeat. Assign a new device `heartbeat_epoch` on reconnection, accept increasing sequence within that epoch, and reject an older epoch. Update the seat's `device` row with `last_seen_at`, `health`, `error_code`, `heartbeat_epoch`, and `heartbeat_seq`. Aggregate error and playback quality events into a bounded `telemetry_spool`. The crew dashboard reads the latest state by seat or cabin zone.

```sql
SELECT device_id,seat_id,last_seen_at,health,error_code
FROM device
WHERE cabin_zone=:z AND last_seen_at<now()-interval '90 seconds'
ORDER BY last_seen_at;
```

The 90-second threshold is a configurable example of 3 missed heartbeats, with maintenance and startup taken into account. Query `device` by primary key for one seat. Mark a missing heartbeat as suspect first to limit misdiagnosis and synchronized cabin restarts.

During a ground stop, compress and batch events with `flight_id`, `device_id`, and `event_id`. Ground Ingest persists the batch in a durable queue or staging store and records the idempotent `telemetry_receipt` before ACK. The receipt must never get ahead of durable data. Delete the onboard events only after the durable ACK. Batch and event IDs make retries safe. Fleet analysis can finish later.

Disconnection leaves events in the bounded spool. Aggregate or drop low-priority records first and count drops. Reserve a separate quota for critical faults, keep upload and updates within the ground link's budget, and exclude DRM secrets and passenger-identifying activity. Default to anonymous aggregates. Diagnostics has no avionics privileges.

At 10 heartbeats/s per aircraft, a reconnect burst across 500 aircraft calls for aircraft-keyed ground queue partitions, batched writes, and randomized upload starts. Keep ingestion independent of release distribution and monitor spool age, upload lag, drops, and the share of affected seats.

## What must survive failures

1. **A flight already in the air reads one complete, verified, lawful release.**
2. **A new passenger can neither read nor control a former passenger's session or another seat.**
3. **A failure in media delivery, ground connectivity, or IFE leaves independent flight safety systems unaffected.**

| Acceptance case | What to verify |
| --- | --- |
| Playback load and startup storm | 180 streams at typical peak, 300 at full cabin, and 300 seats starting and seeking together. Measure startup p95, rebuffering, segment tail latency, and N-1 throughput. |
| Offline and hardware failure | Disconnect external connectivity for 12 to 16 hours, lose either media node, then test primary loss and a two-node SQL partition. Check fallback, fencing, observed RPO/RTO, and that only one writer can exist. |
| Interrupted or invalid install | Cut power halfway through the download then reboot. Try missing blobs, a bad signature, and expired rights. Verify resume and that the pointer never exposes an incomplete or unauthorized release. |
| Session and notice replay | Send duplicate and out-of-order progress and announcements, reconnect, and hand the seat to a new passenger. Verify epoch and sequence guards, persisted notice ACK versus online receipt, and passenger cache cleanup. |
| Backpressure and isolation | Hold a ground queue backlog and fill the spool to quota. Verify bounded storage, continued playback and notices, and the one-way avionics boundary. |

A global database would make a seat's local state depend on a cross-region quorum during a disconnect, although aircraft have no need to share hot flight state. Multicast fits synchronized live media more readily than VOD because passengers choose different positions, rates, and tracks. For this workload, unicast with local caching fits the access pattern. The onboard SQL, outbox, and static file servers already meet the workload without Redis, Kafka, or a large service fleet. Scale the ground services separately for aircraft targeting, distribution, and aggregation.

The release defines what the aircraft can serve, and the flight and session define who can use it. Once airborne, the cabin network delivers locally authorized media from redundant local storage while a small transactional control plane keeps the state that matters. Put the engineering effort into release integrity, offline rights, measured failover, and the avionics boundary.
