---
title: "Grocery Inventory System Design for Reservations and Reconciliation"
description: "Serve availability for one billion store-SKU pairs, reserve inventory in store-sharded SQL, and reconcile shopper picks with retailer feeds without double deductions."
date: 2026-12-29
level: [staff, principal]
tags: [system-design, inventory, cqrs, postgresql, redis, kafka, idempotency]
featured: false
draft: false
socialImage:
  src: "/social/inventory-system.png"
  alt: "Grocery inventory system design. Store-sharded reservations, shopper picks, and retailer settlement."
  width: 1200
  height: 630
---

A grocery marketplace can reserve the last estimated carton of eggs at checkout and still find an empty shelf. A walk-in customer may have bought it seconds earlier. A second problem arrives after fulfillment: the marketplace knows its shopper took two cartons, then the retailer's POS feed accounts for those same two cartons. Applying both deductions independently makes inventory appear lower than it is.

The design keeps the retailer's stock estimate, the marketplace's commitments, and the shopper's physical consumption distinct. Browse reads a low-latency CQRS projection. Checkout makes conditional holds in authoritative SQL sharded by store. Shopper results, retailer feeds, and corrections all enter the same transaction model. Committed mutations publish complete after-images through a ledger and transactional outbox. This design uses a multi-store grocery marketplace as its reference and makes no claim about any company's internal implementation.

## Scope and requirements

Each order belongs to one store, so its inventory decision fits in one local transaction. A product is tracked by `(store_id, sku_id)`. Retailer item mappings resolve local SKUs to platform canonical SKUs. A UPC can identify a product across stores and cannot stand in for the inventory key.

Walk-in shoppers, POS sales, WMS adjustments, restocks, and other channels can all change physical stock. The platform guarantees that concurrent internal commitments stay within its current eligible estimate. Actual shortages remain possible and require policies for stale or unknown stock, partial fulfillment, external adjustments, and shortages on accepted orders.

Adding an item to a cart leaves inventory untouched. Checkout starts a 10-minute tentative `HOLDING` reservation. An accepted order moves to `ALLOCATED` and retains its commitment until fulfillment or authorized cancellation. The tentative hold TTL applies only to `HOLDING`.

| Priority | Capability | Required behavior |
| --- | --- | --- |
| P0.1 | Browse availability | Query a single SKU or 20 to 60 SKUs and return `IN_STOCK`, `LOW_STOCK`, `OUT_OF_STOCK`, or `UNKNOWN`, plus a quantity bucket, confidence, and freshness. |
| P0.2 | Reserve at checkout | Use a store-local transaction for all-or-nothing or partial holds, with idempotent commands and stable line IDs. |
| P0.3 | Reservation lifecycle and order/payment Saga | Allocate accepted orders, release on cancellation, payment failure, or tentative expiry, and close complete or partial fulfillment. Recover retries without duplicate or leaked holds. |
| P0.4 | Multi-source ingestion | Normalize and order POS, ERP, WMS, restock, and manual inputs. Verify completeness and settlement coverage, deduplicate, and reject stale overwrites. |
| P0.5 | Shopper fulfillment | Record `FOUND`, `NOT_FOUND`, and `PARTIAL_FOUND`, consume the actual picked amount once, release unfulfilled holds, and update confidence or suppression from observations. |
| P1.1 | Weighted items and substitutions | Reserve to an agreed tolerance or upper bound, settle actual weight and partial fills, and swap same-store holds atomically after consent. |
| P1.2 | Reconciliation | Compare against authoritative snapshots with coverage watermarks. Check holds, debit overlays, and the ledger. Repair proven drift and quarantine large discrepancies. |
| P2.1 | Hot stores and SKUs | Absorb read spikes, snapshot storms, cache stampedes, and write contention with bounded fallbacks and admission control. Protect checkout. |
| P2.2 | Operations and auditing | Manage assortment, source quality, and buffers. Support audit, replay, repair, metrics, and alerts. |
| P3 | Outside scope | Search and ranking, pricing and the full payment gateway, route planning, atomic cross-store orders, procurement and warehouse optimization, and ML model training. Predictions can supply confidence signals. |

The following are design targets.

| Dimension | Target or constraint |
| --- | --- |
| Availability | Browse 99.99%, counting a valid `UNKNOWN` response separately from freshness and accuracy. Reserve 99.9%+. Loss of leader quorum stops new holds. Redis and stale replicas cannot authorize them. |
| Latency | Single SKU p99 ≤ 80 ms. A 20 to 60 SKU batch p99 ≤ 150 ms. Local reservation p99 ≤ 250 to 300 ms excluding payment and order RPCs. Committed read projection p95 ≤ 2 s as a planning target. |
| Consistency | A store-local transaction commits reservations, positions, ledger, and outbox. Conditional holds are linearizable per store-SKU, with one local decision across all order lines. Browse, notifications, and external synchronization can converge asynchronously. |
| Freshness | Target under one minute for a healthy feed, subject to source cadence, and seconds for projection. Gaps, old observations, or uncertain coverage produce `UNKNOWN` or `LOW_CONFIDENCE`. Checkout applies stricter age and quality gates. Processing time cannot substitute for the physical observation time. |
| Durability | Acknowledge writes after synchronous multi-AZ durability within a region. Replay raw feeds and outbox events with at-least-once delivery and idempotency. Set explicit RPO and RTO for asynchronous cross-region recovery. |
| Security | Customers can read assortment and availability. Authorize Order, Payment, and Shopper by order or assignment. Authenticate retailer feeds, enforce store allowlists, and validate schemas. Limit exposure of internal quantities and supply data. |
| Cost and correctness | Measure physical stock-outs separately from internal overcommit. Keep authoritative holds off stale reads. Surface externally induced deficits and resolve them without rewriting history or silently releasing orders. |

## Capacity estimates

The baseline is 50,000 stores × 20,000 active SKUs per store = **1B store-SKU pairs**, with traffic concentrated on a small share of stores and items.

| Workload | Daily and average volume | Peak planning volume |
| --- | --- | --- |
| Browse | 8M DAU × 100 lookups/day = 800M/day, about 9,259/s | 10× ≈ 93K/s. Plan for **100K item lookups/s**, or about 5K requests/s at 20 SKUs per batch. A batch of 60 cuts requests without changing item throughput. At a 90% hit rate, KV serves about 10K lookups/s. |
| Reservations | 2M orders/day × 15 lines = 30M lines/day, about 347 lines/s and 23 orders/s | 20× ≈ 6.9K lines/s and 463 order requests/s. Header, line, position, ledger, outbox, and index writes dominate the HTTP request count. |
| Accepted inventory mutations | 200M/day, about 2,315/s, including reservation activity and external changes | 10× ≈ 23K/s. Budget 25 to 40K/s for after-image projection. Model raw feed and shopper observations separately, without counting the 30M reservation lines twice. |
| Full snapshots | 20K rows per store, or 1B rows/day at one full snapshot per store, about 11.6K raw rows/s | A retailer pushing 1,000 stores sends 20M rows. Processing them in 10 minutes takes about 33K raw rows/s. |

At 100K responses/s and about 100 B per item, availability returns roughly 10 MB/s of payload before REST/TLS overhead. At 250 B per event, 200M events/day take 50 GB/day and 23K events/s take about 5.75 MB/s before replication, serialization, and larger after-images. Queue capacity and database contention matter more than payload bandwidth.

| Data | Size and retention |
| --- | --- |
| KV serving view | 1B × 300 B ≈ 300 GB raw, or 1 to 2 TB with replication, indexes, and overhead. |
| SQL `inventory_position` | 1B × 400 B ≈ 400 GB raw, with assortment, indexes, and replicas taking the total into the TB range. |
| Ledger | 50 GB/day, 1.5 TB over 30 days, and 18.25 TB/year raw, before indexes, WAL, replicas, and after-images. Keep 30 to 90 days hot, and archive with checkpoints and replayable events. |
| Kafka | 350 GB raw for 7 days, about 1.05 TB at 3× replication before overhead. Retain receipts and watermarks past hot-log cleanup where needed to reject old replays. |
| Reservations | 2M headers/day × 250 B ≈ 0.5 GB/day and 30M lines/day × 220 B ≈ 6.6 GB/day, totaling about 213 GB raw over 30 days. |
| Active tentative holds | About 13,800 average at 23 orders/s × 600 s if every hold lasts its full TTL, or about 278K in a 20× burst. Estimate allocated orders separately using pick duration. Keep expiry indexing independent of history cleanup. |

A full snapshot can push writes and projections toward 1B rows/day if every row advances its own cursor or freshness. The 200M estimate covers normal accepted mutations, so budget full snapshot processing separately. Chunking, controlled cadence, and verified coverage watermarks can reduce write amplification. A cache outage likewise needs a bounded fallback for the 100K browse peak.

## High-level architecture

<figure>
  <a href="/images/system-design/inventory-system/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/architecture-en.svg" width="440" height="848" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Browse reads Redis and KV. Checkout, shoppers, and validated retailer feeds share the SQL write path. Committed Kafka events drive the serving projection and reconciliation." /></a>
  <figcaption>Figure 1. CQRS browse, store-sharded writes, and retailer feeds</figcaption>
</figure>

The API Gateway authenticates customer, shopper, and partner roles, routes by store, and applies batch limits, idempotency keys, deadlines, and rate limits. Availability Service uses Redis MGET and KV BatchGet, combining per-item after-images with store feed health. It returns per-SKU `UNKNOWN` on partial timeouts and uses the same availability path for substitute candidates.

Inventory Write Service is the sole route for reserve, allocate, release, pick finalization, feeds, and manual corrections. It routes by store and commits position, reservation or consumption details, ledger, outbox, and idempotency results together. Browse and inventory commands are synchronous. An order learns the outcome of its hold from the write service without waiting for the projection. Checkout/Order coordinates payment RPCs outside the inventory transaction.

Partner ingest authenticates and durably stages raw messages or snapshots, maps item IDs and units, and validates epoch, sequence, and coverage. Its acknowledgment confirms durable intake. Normalization, gap detection, DLQ handling, backpressure, reconciliation, analytics, and replay run asynchronously. The expiry sweeper also runs asynchronously, with each actual release committed through the write path.

Outbox Relay publishes committed events to Kafka at least once. The Projection Worker uses full, versioned after-images to update KV and refresh or invalidate Redis. Raw feeds and committed events can share a Kafka cluster with isolated topics and consumer pools. Reconciliation reads source evidence, SQL positions, and the ledger, then submits corrections through Inventory Write Service. A projection outage leaves authoritative reservations available while their write shard is healthy.

## Inventory semantics and data model

### From source quantity to ATP

All quantities use canonical integers. `EACH` counts individual items. `WEIGHT` uses grams or a smaller canonical unit if the scale requires it. The server normalizes conversions, tolerance, and rounding before inventory writes.

<figure>
  <a href="/images/system-design/inventory-system/quantities-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/quantities-en.svg" width="440" height="520" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Source stock falls from 10 to 8 as verified POS coverage clears the pending debit of 2. With 3 reserved and 1 buffered, ATP stays at 4." /></a>
  <figcaption>Figure 2. Available to promise and the pending debit overlay</figcaption>
</figure>

| Quantity | Meaning |
| --- | --- |
| `source_qty` | The estimate derived from the latest valid authoritative source snapshot or delta. |
| `unreflected_qty` | Pending debit for actual platform consumption whose inclusion in `source_qty` has yet to be proven. |
| `reserved_qty` | Outstanding holds on open lines of tentative and allocated reservations, including picks still in progress. |
| `safety_buffer_qty` | A nonnegative policy buffer based on delay, historical misses, and store quality. |

`on_hand_est = source_qty - unreflected_qty` preserves a negative estimate as evidence. `ATP = max(0, on_hand_est - reserved_qty - safety_buffer_qty)` is available to promise. A new hold also requires active assortment and passing source freshness, quality, and availability gates.

With `source=10, unreflected=2, reserved=3, buffer=1`, ATP is 4. When the POS proves it has accounted for those two items, set `source=8` and `unreflected=0` atomically. ATP stays at 4. Keeping both deductions understates stock. Clearing the debit before proof can overpromise. If an external sale or correction creates a deficit against existing holds, preserve the deficit and route the affected orders to shortage handling.

### Authoritative store state

```text
store_assortment(store_id,sku_id,active,category_id,
                 substitution_group_id,uom,unit_scale,
                 min_step_qty,min_order_qty,max_order_qty,
                 low_stock_threshold,default_tolerance_pct,
                 policy_version)
  PK(store_id,sku_id)
  IDX(store_id,substitution_group_id,active,sku_id)
inventory_position(store_id,sku_id,stream_id,
                   source_qty,unreflected_qty,reserved_qty,
                   safety_buffer_qty,source_epoch,
                   source_cursor,physical_as_of,
                   confidence, suppression_until,
                   version,updated_at)
  PK(store_id,sku_id)
feed_profile(store_id,stream_id,authority_mode,
             source_id,epoch,state,stale_after_sec,
             last_covered_cursor,last_seen_at,
             last_complete_snapshot_at,ownership_epoch,
             health_version)
  PK(store_id,stream_id)
ingest_receipt(store_id,stream_id,epoch,upstream_event_id,
               sku_id,payload_hash,decision,processed_at)
  PK(store_id,stream_id,epoch,upstream_event_id,sku_id)
snapshot_batch(store_id,stream_id,epoch,snapshot_id,
               as_of_cursor,as_of_ts,expected_parts,
               received_parts,state,manifest_ref)
  PK(store_id,stream_id,epoch,snapshot_id)
feed_ingest_job(store_id,ingest_id,stream_id,epoch,raw_ref,
                state,accepted_count,processed_count,
                quarantined_count,created_at,updated_at)
  PK(store_id,ingest_id)
```

Each store-SKU has one canonical physical source stream at any given time. Other streams supply observations or explicitly non-overlapping events. `INCLUSIVE` sources include platform sales and must supply verifiable settlement or cursor coverage. `EXCLUSIVE` sources leave those sales out, retaining the overlay until a verified baseline handoff. `UNVERIFIED` feeds trigger conservative degradation and cannot prove settlement.

`source_epoch` changes on explicit reinitialization or authority switch. `source_cursor` orders the external stream according to its contract. `position.version` increases separately for each store-SKU on holds, consumption, pick feedback, source application, and policy changes. Freshness comes from a verified physical `as_of`, never from a Kafka processing timestamp. Policy bounds confidence and buffer changes. An expired `suppression_until` still requires fresh source evidence before an in-stock decision.

`feed_profile.state` is `HEALTHY`, `GAP`, `DEGRADED`, or `DISABLED`. Checkout checks the authoritative gate in the same transaction and requires matching epochs. An uninitialized SKU is `UNKNOWN` and cannot receive a strong hold. A state or epoch change increments `health_version` and writes an independent health after-image with `stream_id` and `health_version`. `sku_id` and `position_version` can be empty. The health projection uses `quality_version` CAS. `last_seen_at` measures connectivity. Only verified physical evidence, including a complete-through cursor or snapshot that covers the SKU, advances its physical observation time.

### Reservations, consumption, and commands

```text
reservation(store_id,reservation_id,order_id,attempt_id,
            actor_id,state,expires_at,allocation_deadline,
            version,created_at,updated_at)
  PK(store_id,reservation_id)
  UNIQUE(store_id,order_id,attempt_id)
  UNIQUE(store_id,order_id)
    WHERE state IN ('HOLDING','ALLOCATED')
  IDX(store_id,state,expires_at,reservation_id)
  IDX(store_id,state,allocation_deadline)
reservation_line(store_id,reservation_id,line_id,sku_id,
                 requested_qty,min_acceptable_qty,
                 max_acceptable_qty,initial_reserved_qty,
                 held_qty,fulfilled_qty,disposition,
                 replacement_of_line_id,sale_ref,version)
  PK(store_id,reservation_id,line_id)
  IDX(store_id,sku_id,disposition)
  UNIQUE(store_id,sale_ref) WHERE sale_ref IS NOT NULL
consumption(store_id,sale_ref,sku_id,reservation_id,
            line_id,physical_qty,source_covered_qty,
            state,updated_at)
  PK(store_id,sale_ref)
  IDX(store_id,sku_id,state)
command_result(store_id,caller_id,op_id,
               request_digest,result,created_at)
  PK(store_id,caller_id,op_id)
```

A reservation moves from `HOLDING` to `ALLOCATED` and then `CLOSED` on complete or partial fulfillment. Cancellation before physical consumption can produce `CANCELLED`. An expired tentative hold produces `EXPIRED`. An allocation deadline triggers investigation and compensation. A terminal order with physical consumption retains its fulfilled amounts and debits.

Line dispositions are `OPEN`, `FULFILLED`, `PARTIAL`, `NOT_FOUND`, `RELEASED`, `UNAVAILABLE`, and `REPLACED`. Only `OPEN` lines can have positive `held_qty`. `initial_reserved_qty` records the initial hold. Top-ups change `held_qty` and append a ledger entry. Finalization clears the outstanding hold and records `fulfilled_qty`. Header and line checks share the transaction. Stable `line_id` values support repeated SKUs, replacements, and retries. `UNIQUE(order_id,sku_id)` would lose distinct lines.

A stable `sale_ref` is assigned to each consumption line and shared with the shopper and retailer. POS can create the row first with `physical_qty=NULL`. `source_covered_qty` is an absolute quantity proven to be in the canonical source, even when the same acknowledgment is delivered repeatedly. A known physical quantity contributes `max(0, physical_qty - source_covered_qty)` to the pending debit. Flag conflicting coverage for review and retain debits without proof. Consumption states are `PENDING_COVERAGE`, `COVERED`, `REVIEW`, and `REVERSED`. A reversal needs explicit evidence.

`reserved_qty` equals the sum of every open `held_qty` for the SKU. `unreflected_qty` equals the sum of uncovered physical consumption contributions. One write owner preserves both aggregates across reserves, releases, and source changes. Retain `command_result` for the business retry window, and preserve stable order/attempt results so expiration cannot turn a historical replay into a new command.

Quantities and `unit_scale` are integers, typically `BIGINT`. Order handles money separately in fixed point. Use UTC timestamps and database time for lease decisions. Confidence can use fixed point or calibrated categories and stays outside quantity arithmetic. The lock order is configuration and profile gates in stable key order, header and lines, positions sorted by `sku_id`, then consumption under the SKU lock. Feeds omit header locks. Lifecycle commands with unchanged quantities still keep command results and audit events, with zero-delta ledger entries where needed.

Checkout/Order owns its own durable attempt state outside Inventory DB.

```text
checkout_attempt(order_id,attempt_id,store_id,
                 payment_auth_id,reservation_id,
                 state,version,last_error,updated_at)
  PK(order_id,attempt_id)
```

The attempt tracks payment authorization, hold, order persistence and allocation, `PICKING`, `FULFILLED` or `CAPTURED`, and compensation. Stable operation keys let each RPC retry independently.

### Ledger, outbox, and replay

```text
inventory_ledger(store_id,sku_id,position_version,
                 event_id,event_type,op_id,
                 source_stream,source_epoch,source_cursor,
                 source_event_ts,ingested_at,
                 order_id,reservation_id,line_id,sale_ref,
                 source_delta,reserved_delta,debit_delta,
                 after_state,reason,actor)
  PK(store_id,sku_id,position_version)
  UNIQUE(store_id,event_id)
  IDX(store_id,sku_id,ingested_at)
inventory_outbox(store_id,event_id,sku_id,
                 position_version,payload,state,
                 next_retry_at,created_at)
  PK(store_id,event_id)
  IDX(store_id,state,next_retry_at)
inventory_checkpoint(store_id,sku_id,position_version,
                     state_ref,created_at)
  PK(store_id,sku_id,position_version)
```

Each accepted position mutation increments its version and commits a ledger entry with changes and after-state plus an outbox entry with the full after-image. A transaction touching several lines emits one final after-image per affected SKU. Stable event IDs support retries. Ignored stale or duplicate inputs can record an ingest receipt without incrementing the position version. The relay marks an event sent after broker ACK, so a crash in between can cause safe redelivery.

Checkpoints and ledger watermarks support audit and recovery. Reservation and consumption rows remain operational truth because quantity deltas alone cannot reconstruct the workflow. Replay suppresses live side effects. An after-state rebuild can merge with ongoing writes through the same version gate.

### Serving view and cache

```text
store_sku_view (KV)
  PK = (store_id,sku_id) [hash of pair]
  active,substitution_group_id,uom,min_step_qty,
  low_stock_threshold,source_qty,unreflected_qty,
  reserved_qty,safety_buffer_qty,confidence,
  physical_as_of,suppression_until,stream_id,
  source_epoch,position_version,projected_at
store_feed_health_view (KV)
  PK=(store_id,stream_id)
  health_state,epoch,quality_version,observed_at
Redis: avail:{store_id}:{sku_id}
  value=after-image + position_version + cached_at
Redis: feed_health:{store_id}:{stream_id}
Redis: substitutes:{store_id}:{group_id}:{policy_version}
```

KV stores the latest after-image. Browse derives status from assortment, physical observation time, confidence, health epoch, suppression, and the ATP bucket at read time. Redis stores raw timestamps and versions so freshness can expire with time. Customers receive status, bucket, confidence, and as-of time. Internal source and reservation counts stay private.

Cache entries are per pair, with pipeline/MGET, short TTLs for sparse stock or weak freshness, jitter, and single-flight fills. The service aggregates batches without caching every possible SKU combination. KV writes require a higher `position_version`. Redis compares versions or retains a watermark atomically so late events and old fills cannot roll back a cache entry. The small store feed health view has independent versions and epoch checks. Missing health evidence yields `UNKNOWN`.

### Storage choices and regional ownership

For writes, use PostgreSQL or MySQL-compatible SQL sharded by `store_id`, or distributed SQL with store affinity. The typical 15-line order uses one transaction for holds, lines, constraints, idempotency, ledger, and outbox. SQL gives straightforward lock ordering, atomic failure, and audit joins. Explicit sharding needs a router, rebalancing, failover, and hot-store migration. Distributed SQL can simplify operations and scale-out, with potentially higher p99 from cross-range or cross-region consensus. Start with logical store colocation and choose after testing.

Transactional Dynamo-style KV can implement conditional single-SKU holds and bounded 15-item transactions. Multiple state records, reconciliation joins, transaction size and item limits, hot partitions, and TTL cleanup require additional access patterns and tables. Cassandra LWT offers row CAS. Ordinary batches do not give the required atomicity across partitions. Single-SKU workloads can fit conditional KV. Redis Lua can atomically change a counter, while durable orders, ledger, replay, and external watermarks still need an authority.

For serving, use replicated Dynamo-style KV with hashed pair keys, BatchGet, and conditional writes. Cassandra, Scylla, or Bigtable also fit 1B point keys. For Cassandra, use an ordered per-key writer with replay fencing, LWT, or equivalent CAS. Client timestamps cannot substitute for the version gate. Load-test LWT at the projected update volume. Smaller systems can serve batches from SQL replicas. At 100K item lookups/s, an independent view isolates write load in exchange for lag and storage. Kafka or Pulsar offers partition ordering and replay. A managed durable queue can also work if throughput and replay fit. The outbox closes the gap between database commit and publication.

Each store has a single home write owner with synchronous multi-AZ replication and leader fencing. Loss of quorum stops new writes while safe reads can degrade. Asynchronous regional recovery might target RPO ≤ 5 min and RTO ≤ 30 min, subject to testing. Fence the old owner before activating the replacement and reconcile confirmed supply and order watermarks before reopening writes. Global RPO=0 would require synchronous cross-region durability, with latency and partition-availability costs. A cross-store basket can use child orders and a Saga outside the single-store atomic contract.

## External API

Customer read APIs, Checkout/Order, assigned shoppers, and authorized retailer and operations callers have distinct permissions. Idempotency uses `(store, caller, op_id)`. Reusing the key with a different payload is a conflict. The server validates TTL, quantity, units, and actor, and uses DB time. Return quantities in `canonical_uom`.

```text
GET /v1/stores/{s}/items/{sku}/availability
POST /v1/stores/{s}/availability:batchGet
  {sku_ids:[...]} max 60 (example)
  -> items[{sku_id,status,qty_bucket,confidence,
            physical_as_of,reason,view_version}]
POST /v1/stores/{s}/reservations
  {order_id,attempt_id,op_id,mode:PARTIAL|ALL_OR_NOTHING,
   items:[{line_id,sku_id,requested_qty,uom,
           min_acceptable_qty,max_acceptable_qty}]}
  -> {reservation_id,state,expires_at,version,
      reserved_lines:[...],unavailable_lines:[...]}
GET /v1/stores/{s}/reservations/{r}
POST /v1/stores/{s}/reservations/{r}:allocate
  {order_id,expected_version,op_id}
POST /v1/stores/{s}/reservations/{r}:release
  {line_ids?,reason,expected_version,op_id}
POST /v1/stores/{s}/reservations/{r}/pick-results
  {line_id,pick_op_id,expected_line_version,
   outcome:FOUND|PARTIAL_FOUND|NOT_FOUND,actual_qty,
   uom,finalize, sale_ref?}
POST /v1/stores/{s}/reservations/{r}:close
  {op_id,expected_version}
GET /v1/stores/{s}/items/{sku}/substitutes
POST /v1/stores/{s}/reservations/{r}:replace
  {original_line_id,new_line_id,new_sku_id,
   qty,uom,consent_ref,op_id,expected_version}
POST /v1/retailer/stores/{s}/events
  {stream_id,epoch,events:[{upstream_event_id,
   sku_id,kind,source_cursor,prev_cursor?,as_of,
   qty_delta?,sale_ref?,covered_qty?}]}
  -> 202 {ingest_id,accepted_count}
POST /v1/retailer/stores/{s}/snapshots
  {stream_id,epoch,snapshot_id,as_of_cursor,as_of,
   manifest_ref,expected_parts}
GET /v1/retailer/ingests/{id}
  -> RECEIVED|APPLIED|PARTIAL|QUARANTINED
POST /v1/ops/stores/{s}/reconcile
  {stream_id,snapshot_id,reason,op_id}
GET /v1/ops/stores/{s}/items/{sku}/position
  -> {source_qty,reserved_qty,unreflected_qty,
      ATP,source_cursor,confidence,version,drift}
```

A `PARTIAL` reserve response requires explicit acceptance at checkout. Release rejected held lines and report unavailable lines. Allocate confirms the order and keeps the hold. Pick finalization records actual consumption and releases any unused amount. Close requires terminal lines. Ingest HTTP 202 confirms durable staging. The snapshot contract defines scope and completeness, including when an absent item can be treated as zero.

## Core workflows

### Browse availability

For a page of 20 to 60 SKUs, batch-get cached after-images by pair, fetch misses with bounded KV BatchGet, and load health by store and stream. A point request uses the full key, for example `BatchGet([{store_id:123,sku_id:1},...])`. Return results in request order. A wide-column store uses the same bounded parallel primary-key reads.

Evaluate status in order. An inactive item returns `OUT_OF_STOCK` with `INACTIVE`. Uninitialized data, mismatched epochs, feed gaps, stale observations, or insufficient confidence yield `UNKNOWN`. A credible recent miss can give `OUT_OF_STOCK` or `LOW_STOCK` with `RECENT_NOT_FOUND`. Otherwise ATP of zero is `OUT_OF_STOCK`. Positive ATP at or below `low_stock_threshold` is `LOW_STOCK`. The rest is `IN_STOCK`. Buckets respect UOM and step. A shopper requesting 3 items still gets a fresh checkout decision.

```text
Update store_sku_view[(store_id,sku_id)]
  SET all fields = incoming_after_image
  IF attribute_not_exists(position_version)
     OR position_version < incoming.position_version
```

Kafka can key committed events by `(store,sku)`. Full after-image version 13 can replace 11 even if 12 arrives later. An invalidation alone can let a delayed cache fill repopulate old data. Versioned fills prevent that. Track physical age and projection lag separately. Rebuild with versioned checkpoints or snapshots plus the committed tail while writes continue.

If Redis is down, coalesce requests and limit KV fallback, prioritizing customer purchase and product detail flows. A timed-out KV item returns `UNKNOWN` and the rest of the batch proceeds. Projector lag or aged observations degrade the signal. The 100K item lookup peak stays off authoritative SQL even during an outage. At roughly 5K batch requests/s, a 90% hit rate leaves about 10K KV reads/s. Use short local caching, single-flight, and per-store fairness. An illustrative latency allocation is 10 to 20 ms for the gateway, 30 to 80 ms for parallel cache and queries, and 20 ms for aggregation. Verify p99, partial `UNKNOWN`, hit rate, lag, stale responses, and false in-stock or out-of-stock signals.

### Checkout and partial holds

Checkout starts with stable order, attempt, and operation IDs and an active payment authorization. Inventory validates access, assortment, UOM, and quantities, groups repeated SKUs while preserving line IDs, and routes to the store leader. A command result returns a stored decision after a request digest check. A unique active order constraint excludes a second live attempt.

Lock authoritative gates and the reservation header, then positions in `sku_id` order. Check freshness, confidence, suppression, and epoch. Apply a deterministic line order to allocate available quantities. In `ALL_OR_NOTHING` mode, any unsatisfied line results in a persisted decision with zero holds. In `PARTIAL` mode, choose an explicit amount within each line's range or return it as unavailable. Insert the accepted line holds, increment versions, and commit the `HOLDING` header, `RESERVE` ledger entries, outbox, and command result. Set expiry to DB time plus 10 minutes. When all lines fail, persist a result with zero holds, optionally with a `CANCELLED` header.

```sql
BEGIN;
-- command_result and header: idempotency/unique order
-- check profile state, epoch, assortment and UOM
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id IN (:sku_ids)
ORDER BY sku_id FOR UPDATE;
-- validate all/partial plan before writing
UPDATE inventory_position
SET reserved_qty=reserved_qty+:q,
    version=version+1, updated_at=now()
WHERE store_id=:s AND sku_id=:sku
  AND source_epoch=:validated_epoch
  AND source_qty-unreflected_qty-reserved_qty
      -safety_buffer_qty >= :q;
-- affected rows=1, otherwise retry/UNAVAILABLE
-- INSERT reservation_line(held_qty=:q,...)
-- ledger+outbox after-image, command_result
COMMIT;
```

At ATP=1, an unconditional update after reading allows two callers to see the same item. Sorted locks plus the conditional update serialize checkout and POS writes. A single conditional update also works for one SKU. Configuration and profile updates need a compatible lock or epoch gate to prevent the eligibility check from becoming stale.

For `source=8, unreflected=2, reserved=3, buffer=1`, ATP is 2. A reserves 2, raising `reserved` to 5 and setting ATP to 0. B's request for 1 fails. If an in-store sale later drops source to 6, estimated on-hand falls to 4 and the deficit is 2 including the buffer. Keep A's commitment and route the shortage for resolution.

Holds at cart time tie up scarce stock in abandoned carts. Redis locks followed by nontransactional writes can lose exclusivity when leases expire. Redis `DECR` followed by an asynchronous SQL write leaves durable orders and authority unsynchronized. All release, pick, and replacement paths use the same lock order. Feed writers lock the SKU without reaching back for a reservation header.

A lost ACK returns the persisted result on the same `op_id`. Deadlock or serialization retries roll back the whole transaction and use bounded backoff. Payment or order stalls are handled by the lifecycle. Loss of quorum rejects new holds. An old or unknown feed may yield `UNAVAILABLE` or `UNKNOWN`, even when the shelf has stock. A product can offer substitutes or an explicit unguaranteed flow outside strong reservations. At about 463 peak orders/s × 15 lines, plan for 6.9K potential line updates/s. Use short locks, pre-normalized input, batched ledger writes, and bounded carts and retries. Admission control protects hot SKUs because a single scarce row must still serialize.

### Reservation lifecycle and payment Saga

<figure>
  <a href="/images/system-design/inventory-system/lifecycle-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/lifecycle-en.svg" width="440" height="664" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Payment authorization precedes the 10-minute tentative hold. Allocation preserves the hold until fulfillment or verified cancellation. Expiry applies only to tentative holds." /></a>
  <figcaption>Figure 3. Checkout holds, reservation states, and payment Saga</figcaption>
</figure>

Persist the checkout attempt, authorize an estimate within the consent cap, reserve, and confirm the basket or accept a partial fill. Create the order as `PENDING_INVENTORY`, call `:allocate`, then mark it `ACCEPTED` and start `PICKING`. Final pick results consume actual quantities and release residual holds. Once all lines are terminal, close the reservation and capture the actual amount. Authorizing first accommodates weight, substitution, and partial-fill price changes. Void or adjust authorization when stock falls short and refresh it if necessary before picking. Holding first can avoid payment sessions for unavailable stock, with the cost of tying up inventory while payment responds.

Allocation locks the header and checks idempotency, `HOLDING`, `expires_at > DB now()`, `expected_version`, order, and attempt. It moves the reservation to `ALLOCATED` without reducing physical stock or reserved quantities. Accept the order only after a confirmed allocation. The expiry worker races on the same lock. If expiry wins, cancel the order and void authorization. If allocation wins, the tentative sweeper is ineligible. A lost allocation response is resolved by querying the reservation and retrying the same operation.

Release locks the header, validates the operation, locks positions in SKU order, and releases each selected `OPEN` line. It clears `held_qty` and marks `RELEASED`, leaving fulfilled quantities and debits intact. The header can become `CANCELLED` or `EXPIRED` before consumption. After partial consumption, close only when the remaining lines are resolved. Order owns cancellation and refunds.

```sql
SELECT reservation_id FROM reservation
WHERE store_id=:s AND state='HOLDING'
  AND expires_at<=now()
ORDER BY expires_at LIMIT 200;
```

```sql
SELECT * FROM reservation WHERE store_id=:s
  AND reservation_id=:r FOR UPDATE;
-- verify HOLDING && expires_at<=DB now
SELECT line_id,sku_id,held_qty FROM reservation_line
WHERE store_id=:s AND reservation_id=:r
  AND disposition='OPEN' ORDER BY sku_id,line_id;
UPDATE inventory_position SET reserved_qty=reserved_qty-:h,
  version=version+1
WHERE store_id=:s AND sku_id=:sku AND reserved_qty>=:h;
-- set line held=0, RELEASED; header EXPIRED;
-- ledger/outbox and idempotent result in same tx
```

Select candidates from the time index and recheck state and DB time in the locked transaction. Workers can use small `FOR UPDATE SKIP LOCKED` batches or time buckets. Across stores in a shard, index `(state,expires_at,store_id,reservation_id)` or use a time wheel with shard ownership. A Redis TTL or deleted row cannot decrement `reserved_qty`. The `allocation_deadline` watchdog checks authoritative Order and Shopper state, releases only an explicitly canceled allocation that has not started picking, and escalates picking or uncertainty.

| Failure | Recovery |
| --- | --- |
| Authorization succeeds and reserve fails | Void authorization. If a partial basket is accepted, adjust the authorization as needed. |
| Hold succeeds and order creation fails | Release idempotently. Tentative expiry is a fallback. |
| Pending order and allocation fails | Cancel and void after confirming the outcome. |
| Network partition or lost RPC response | Query durable state and retry with the same key. Preserve one order and one hold. |
| Saga worker outage or delayed sweeper | Resume from `checkout_attempt` using backoff, outbox and reconciliation. Sweep in bounded batches. Delayed release reduces ATP temporarily. |
| Capture fails after physical consumption | Retry capture, pursue payment recovery, or follow the return process. Only a verified return or restock can change inventory. |

Payment authorization and capture are external side effects. Inventory rollback cannot undo them, and the Saga does not enlist Payment in the inventory SQL transaction. Release and close check expected versions and retain terminal records. At 2M orders/day and an estimated upper burst of about 278K tentative headers, partial indexes and bucketed workers keep normal allocation and release off history scans. Give each dependency a deadline, retry budget, and circuit breaker. Watch orphan holds, expiry age and backlog, overdue allocations, compensation count, and authorization/capture discrepancies.

### Multi-source feeds, snapshots, and settlement

<figure>
  <a href="/images/system-design/inventory-system/feeds-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/feeds-en.svg" width="440" height="622" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Validate authority and epoch, then check delta continuity or complete snapshot coverage. A late snapshot cannot overwrite a newer external cursor. Internal position versions order committed after-images." /></a>
  <figcaption>Figure 4. Feed authority modes, snapshots, and ordered deltas</figcaption>
</figure>

Authenticate partners and validate store ownership before returning `202 RECEIVED` for a durably staged payload. Normalize local items and units to canonical store-SKU, UOM, source, epoch, cursor, as-of time, and settlement evidence. For a store-wide sequence, verify continuity on the store stream and derive each SKU's previous relevant cursor. Gaps between successive events for one SKU can be valid when intervening events belong to other SKUs. For per-SKU sequences, check continuity directly. A feed without reliable ordering can supply conservative snapshots or observations.

For a delta, use `ingest_receipt` to return the original decision for the same payload and quarantine an upstream ID reused with different content. Lock the authority gate and position. Apply a new continuous delta, negative for sales and positive for restocks, advance the cursor, and update physical observation time only with trustworthy evidence. In the absence of new physical evidence, keep the previous timestamp and degrade quality. Commit receipt, position version, ledger, and outbox before acknowledging application. An already covered settlement event may prove overlay coverage without reapplying its quantity.

```sql
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id=:sku FOR UPDATE;
-- source epoch must match feed_profile;
-- validate prev/relevant cursor, stable receipt
UPDATE inventory_position
SET source_qty=source_qty+:delta,
    source_cursor=:cursor,physical_as_of=:as_of,
    version=version+1
WHERE store_id=:s AND sku_id=:sku
  AND source_epoch=:epoch
  AND source_cursor=:expected_prev;
-- update receipt, consumption coverage if applicable,
-- ledger + outbox after-image atomically
```

A snapshot needs a signed or validated manifest with scope, parts, checksum verification, `as_of_cursor`, observation time, full or partial status, and coverage rules. Stage all parts. Compare each row's coverage cursor with the current cursor. With verified coverage, a newer snapshot can replace `source_qty`, preserving active holds, unproven pending debits, and recent suppression. Atomically clear only proven debit. An older snapshot can serve as a historical reconciliation point after verified delta replay. A missing row can be applied as zero only under an explicit complete-scope, absent-means-zero contract. Otherwise show `UNKNOWN` or retain prior evidence until stale.

Chunk full-store work by SKU, allowing checkout between short writes. During the snapshot barrier, buffer later deltas and skip earlier deltas only when the watermark proves coverage. SKUs can temporarily have different as-of times. Advance the complete-store watermark only after every relevant row is applied or verified. A gap sets the profile to `GAP`, buffers future events, and triggers missing event recovery or a verified snapshot rebase.

With `source_qty=10, reserved=2, unreflected=0`, fulfilling two items releases that hold and sets `unreflected=2`, making estimated on-hand 8. When the POS commits the sale and proves coverage of 2 for the same `sale_ref`, it sets `source_qty=8` and clears the covered debit atomically. Estimated on-hand stays 8. Leaving the old debit would make the estimate 6.

Under the SKU lock, store absolute `source_covered_qty` only after the source delta applies or a snapshot proves the corresponding sale or cursor is covered. Change the overlay by new minus old contribution and commit source, coverage, debit, version, ledger, and outbox together. A POS-first event can record coverage while `physical_qty` is null. If the retailer omits sale references from snapshots, a strict mapping from `sale_ref` to cursor plus verified snapshot coverage through that cursor is sufficient. Wall-clock ordering is insufficient. Unknown coverage keeps the overlay and triggers investigation. An `EXCLUSIVE` source retains its overlay until a proven handoff or compatible settlement contract. Long-lived accumulation without a trustworthy correction source requires degraded service or manual review.

POS and WMS restock messages can reflect the same physical action. Apply only streams whose effects are defined to be disjoint. A snapshot that predates a shopper miss cannot remove recent suppression. Treat cursor and internal version independently. Record coverage per row by default, even when quantity is unchanged. Skipping unchanged row writes requires a proven complete cut, a delta gate that can use its watermark, and support for deriving safe physical freshness.

Duplicate sales use receipts and cursor gates. Out-of-order events or gaps trigger buffering and replay or signed snapshot rebase. Extended outages age the signal into `UNKNOWN` and block new holds. A source reset requires an explicit epoch switch and validated baseline before enabling new holds. Preserve active holds and debits, and migrate coverage explicitly. Quarantine invalid schemas, unmapped SKUs, or abnormal changes. Record negative estimates as drift and fail closed or review when necessary. Measure raw backlog, DLQ, and applied lag separately.

Budget the normal 200M accepted mutations per day and about 23K/s at peak separately from 20M snapshot rows in 10 minutes at about 33K raw rows/s. Partition raw and normalized streams by store/source where ordering requires it. Use dedicated consumer pools, retailer/store quotas, bounded writes, and bulk diff reads. Different SKUs and streams can proceed independently. A 20K-SKU snapshot should use small transactions. Committed topics key by pair and projections enforce versions. Watch intake-to-apply lag, gaps, epoch changes, stale ratio, uncovered debit age, and snapshot progress.

### Shopper feedback and actual consumption

<figure>
  <a href="/images/system-design/inventory-system/picking-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/picking-en.svg" width="440" height="658" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Pick-first records a pending debit and clears it when POS coverage arrives. POS-first records coverage before finalization. Both converge using the same sale reference." /></a>
  <figcaption>Figure 5. Shopper feedback and POS coverage in either arrival order</figcaption>
</figure>

Scans and `FOUND`, `PARTIAL_FOUND`, or `NOT_FOUND` observations affect confidence and suppression. Finalization is the point at which the service records what physically left the shelf. Validate the shopper's assignment, `ALLOCATED` header, `OPEN` line, UOM, `pick_op_id`, and expected line version. Check that the actual quantity fits consent and the outstanding hold. Top up first or trim when necessary.

Lock the header, line, position, and `consumption` row under the stable `sale_ref`. Read verified coverage and compute `new = max(0, actual - covered)`. The old contribution is zero if only coverage is known. Decrement `reserved_qty` by the entire line hold and increment `unreflected_qty` by `new - old`. Record physical quantity, consumption state, zero `held_qty`, actual `fulfilled_qty`, and `FULFILLED`, `PARTIAL`, or `NOT_FOUND` disposition. Update warranted confidence and suppression, version, ledger, outbox, and command result in the same transaction. When all lines are terminal, close and let Order capture the actual amount.

```sql
SELECT * FROM reservation_line
WHERE store_id=:s AND reservation_id=:r AND line_id=:l
FOR UPDATE;
-- validate ALLOCATED, OPEN, expected_line_version
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id=:sku FOR UPDATE;
SELECT * FROM consumption
WHERE store_id=:s AND sale_ref=:sale FOR UPDATE;
-- compute :debit_change using verified source coverage
UPDATE inventory_position
SET reserved_qty=reserved_qty-:held,
    unreflected_qty=unreflected_qty+:debit_change,
    version=version+1
WHERE store_id=:s AND sku_id=:sku
  AND reserved_qty>=:held;
-- line held=0, fulfilled_qty=:actual, disposition;
-- consumption, ledger/outbox, idempotent result
```

For `source=12, unreflected=0, reserved=5, buffer=1`, ATP is 6. This order holds 3 and another holds 2. If the shopper finds 2, finalization leaves `reserved=2` and `unreflected=2`, increasing ATP to 7 by releasing the unfulfilled unit. POS settlement then sets `source=10` and `unreflected=0`, keeping ATP at 7. If the shopper finds zero, release this order's 3, lower confidence or suppress availability, and leave source and other orders' holds intact.

Pick-first creates a debit until POS coverage arrives. POS-first can temporarily count both the source change and the outstanding hold, conservatively reducing ATP. Later finalization removes that hold and adds only uncovered debit. Either order converges on the same result. Duplicate finalization returns the original result. A terminal line cannot accumulate new fulfilled quantity. Cancellation and finalization contend on the same header/line locks.

Write `PICK_NOT_FOUND` evidence for independent credible misses by order and line, using the `(store,sku,ingested_at)` index or a bounded asynchronous window. A first miss can give temporary `LOW_STOCK`, `UNKNOWN`, or suppression. Repeated misses or a verified count can justify a larger buffer or blocked holds. Restore availability gradually after authoritative evidence. A scan can improve confidence. Increasing source stock requires reliable count evidence. Confidence is calibrated evidence and carries no claim of exact probability.

A cancellation or refund after consumption only releases outstanding holds. A verified physical return may correct a still-uncovered net quantity. A return after coverage requires trustworthy source restock or reconciliation. Record actual overpicks and any deficit even if they violated the approved quantity. Offline shoppers persist their operation IDs and expected versions. An unknown outcome is queried or retried as pending, and a DB outage blocks unverifiable top-ups. Preserve the audit trail during correction. At 30M lines/day and thousands of peak finalizations per second, use store-local short transactions, stable lock order, and batched results. Keep observation analytics asynchronous. Monitor found and partial rates, overpick, deficit, uncovered debit age, duplicate commands, and actual versus planned quantities.

## Weighted items and reconciliation

### Weight tolerance and atomic substitutions

<figure>
  <a href="/images/system-design/inventory-system/repair-en.svg" title="Open full-size diagram"><img src="/images/system-design/inventory-system/repair-en.svg" width="440" height="568" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="Reserve an approved upper weight, consume the actual pick, and swap same-store holds atomically. Reconcile scoped evidence against SQL and either apply a conditional correction or quarantine the discrepancy." /></a>
  <figcaption>Figure 6. Weight tolerance, atomic substitutions, and drift repair</figcaption>
</figure>

`requested_qty` expresses intent, the acceptable range expresses consent, `held_qty` is the commitment, and `fulfilled_qty` is the actual pick. Use consistent integer conversions and minimum quantity steps. For 700 g of beef with an accepted 600 to 800 g range, reserve 800 g, rounding conservatively to a valid selling step within the agreed cap. At 760 g actual, clear the 800 g hold, consume 760 g, and release 40 g. Order prices the actual weight. A request of 1.5 lb is about 680 g. An actual 1.7 lb is about 771 g, above a 10% tolerance of about 748 g. Get consent and reserve additional ATP atomically, or trim to the authorized quantity.

Top-up takes the same header, line, and position locks. Verify `ALLOCATED`, `OPEN`, updated consent and payment cap, positive extra quantity, source eligibility, and `ATP >= extra`. Increase both reserved and held quantities, update the acceptable upper bound, and commit ledger and outbox. Deny unauthorized top-up before picking extra. If physical consumption already occurred, record the actual amount and handle the deficit.

```sql
SELECT sku_id,uom,min_step_qty FROM store_assortment
WHERE store_id=:s AND substitution_group_id=:group
  AND active=true AND sku_id<>:original
ORDER BY sku_id LIMIT 20;
```

Find candidates by same-store assortment group and batch-check availability. Apply preferences, price, pack size, unit, and allergy constraints. A recommendation carries no hold. With explicit or policy-based consent, lock the original line and both positions in SKU order. Verify the original is open and unconsumed and the target is active, eligible, and within unit and payment constraints. With enough target ATP, reserve the target, release the original hold, mark it `REPLACED`, and link `new_line_id` and `replacement_of_line_id`, assigning a new `sale_ref` if needed. Both after-images, ledger entries, and the idempotent result commit together.

If the target sells out, the replacement transaction leaves both sides unchanged. Handle a confirmed miss on the original separately by releasing its hold and recording the observation. Retries reuse the same `op_id`. Excess weight or price can require fresh consent and authorization. Payment failure follows the Saga. Keep `EACH` and canonical grams distinct and use actual fulfilled quantity plus UOM in ledger and payment. A substitute from another store falls outside the local transaction. Bound the candidate list, use its group index and batch cache, and apply the same hotspot admission control to the less frequent top-up and replacement commands. Monitor acceptance, weight variance, and unavailable or partial fills.

### Reconciliation and drift repair

Reconcile the external source estimate, internal holds, pending debit, and serving projection. Start with a verified snapshot and its scope, cursor, and settlement coverage. Compare its quantity with the ledger's source quantity at the same cursor. For a historical snapshot, replay verified later deltas to the current watermark before proposing a correction. Apply `RECONCILE` with CAS on `position.version`, `source_epoch`, and `source_cursor`. Keep active holds, recent credible suppression, and any debit without coverage evidence. Quarantine large discrepancies, negative estimates, or authority conflicts and lower confidence or increase the buffer under policy.

For internal aggregates, recompute under the position lock and a consistent read boundary, or compute from a snapshot and apply only if the position version is unchanged. Compare the following detail totals with the position.

```sql
SELECT COALESCE(SUM(held_qty),0) AS expected_reserved
FROM reservation_line
WHERE store_id=:s AND sku_id=:sku
  AND disposition='OPEN';
SELECT COALESCE(SUM(
  CASE WHEN physical_qty IS NULL THEN 0
       ELSE GREATEST(0,physical_qty-source_covered_qty)
  END),0) AS expected_pending
FROM consumption
WHERE store_id=:s AND sku_id=:sku;
```

```sql
SELECT reserved_qty,unreflected_qty,source_qty,
       source_epoch,source_cursor,version
FROM inventory_position WHERE store_id=:s AND sku_id=:sku;
```

`physical_qty` is the proven net physical consumption. Reversal needs explicit ledger and coverage evidence. State text alone cannot zero a contribution. When archiving covered rows, preserve settlement receipts, idempotency, and unresolved debit records. Index active or uncovered data. Check details for invalid, duplicate, or missing rows before repairing aggregates. When trusted, append a reasoned correction with the new version and outbox event. If the details themselves conflict, freeze new holds and investigate. Replay checkpoint plus ledger by `(store,sku,position_version)` to verify the after-state.

Sample or shard comparisons of the KV projection and SQL. Republish the authoritative full after-image for a missing or behind view, with the usual version check. A matching version and different payload indicates a defect. Isolate it and issue a controlled new snapshot or version after repair. Corrections flow through Write Service, with no write-back from KV.

Small drift can require a tolerance and repeated evidence to avoid oscillation. Preserve history with append-only corrections and treat extra buffer as temporary policy. Missing feed evidence can block holds and make browse `UNKNOWN`. Gaps in replay or ambiguous sale coverage keep debits pending. A worker crash retries with `op_id` and expected version. On conflict, reread and recompute. A mistaken correction needs a new audited event with actor, reason, previous and new values, and evidence.

At 1B pairs, prioritize hot or high-drift stores and retailer/quality cohorts. Combine event-triggered and incremental candidates with periodic full scans. Use snapshot chunks, checkpoints, hot and cold storage, and per-shard I/O limits. Track drift magnitude, coverage backlog, debit age, leaked holds, corrections, false OOS, and not-found rates. Give partners feed quality SLOs and scorecards.

## Hotspots, quality policy, and operations

### Hot stores and scarce SKUs

Cache replication, batching, single-flight, and short low-stock TTLs absorb read spikes. Hash reads by store-SKU while writes route by store. Give hot keys read budgets and scarce SKUs limited admission, short queues, and explicit deadlines. A serialized actor can protect a row, but authoritative conditional SQL and idempotent results still decide the synchronous hold. Derive hot-key signals from ledger/event rates, lock wait, reserve conflicts, and cache QPS. A recent OOS signal may help filter speculative traffic. A stale negative cannot decide a valid purchase.

A cache avalanche uses bounded KV fallback. An independent Redis reserve counter or random write shards for a SKU lose the single total unless quota is coordinated. For extreme flash sales, escrow can preassign non-overlapping quotas from authority, with the cost of coordinating external reductions, stranding unused quotas, and complicating multi-SKU transactions. Grocery stock changes continuously, so ordinary writes stay at one logical boundary. Move a hot store to a dedicated shard with ownership fencing if needed. Splitting a store by SKU sacrifices local multi-item atomicity.

Use bounded retries and explicit unavailable outcomes for row-lock timeouts. Isolate snapshot storms with quotas, lower priority, and dedicated consumers. Feed gaps degrade availability. Put an affected region into read-only mode or pause new reservations until ownership and holds are reconciled. Plan 100K browse item lookups/s and roughly 7K reserve lines/s separately. Load-test thousands of concurrent requests for the final item and a 20K-row snapshot alongside checkout. Measure p99 lock wait, throughput on the hottest shard, QPS, queue depth, and isolation.

### Quality policy, audit, and replay

Calibrate confidence and buffers from historical misses, feed age and errors, count differences, and category freshness needs. Version `policy_version` changes on assortment and positions through the write service. Deactivating an item blocks new holds while keeping accepted commitments. Profiles in `GAP` or `DEGRADED` alert partners and operations. Authorized operators inspect source, hold, debit, ATP, cursor, and reason through the position API. A manual correction requires credible count evidence or a bounded pessimistic policy.

```sql
SELECT position_version,event_type,source_stream,
       source_cursor,source_delta,reserved_delta,
       debit_delta,reason,actor
FROM inventory_ledger
WHERE store_id=:s AND sku_id=:sku
  AND position_version>:checkpoint
ORDER BY position_version LIMIT 1000;
```

Verify after-states from checkpoints to the target version and use them to reconstruct read models. Preserve receipts and watermarks when archiving, so old messages cannot reapply after hot ledger retention. Avoid policy changes that hide shortages by making every item `UNKNOWN`. Monitor both false availability and false OOS. Keep audit logs minimal and free of payment secrets. All policy and inventory changes have an authorized actor, evidence, and committed audit trail.

Roll out new policies by cohort and revert a bad version with a new `POLICY` event. Resume replay with checkpoints, rate limits, and idempotent version gates. A feed quality collapse can trip a store-level circuit breaker and alert the partner. Verify checkpoints and archives before migrating hot records. Partition the ledger by store and time, keep 30 to 90 days hot, and clean published outbox entries within the required replay horizon. Control dashboard cardinality through retailer, store, category, and hot-key top K.

## Correctness invariants and fault injection

These five invariants connect checkout to the eventual shelf outcome.

1. `reserved_qty` equals the sum of `OPEN` line holds for the SKU. Every accepted hold passes the trusted ATP condition in the store-local transaction.
2. `unreflected_qty` equals net physical platform consumption that the canonical source has yet to cover. The transition from hold to physical pick to POS settlement counts each quantity once, retaining uncertain debits.
3. `HOLDING`, `ALLOCATED`, and terminal states have distinct release rules. Expiration uses an explicit transaction, external payment effects have Saga compensation, and a physical pick requires evidence to reverse.
4. Each authoritative mutation commits ledger, version, and outbox atomically. After-image projection uses a version gate so repeated or reordered delivery cannot move it backward.
5. Source quality, freshness, and external changes remain visible. Deficits reach operations and order handling. Corrections require comparable cursor and coverage evidence plus a conditional write.

A small deployment can use one SQL table for both reads and writes. At 100K browse items/s, CQRS isolates hot reads from order locks at the cost of projection lag and storage. The SQL transaction acknowledges the commitment before Kafka receives the event. Projecting raw input would let customer availability diverge from what checkout can authorize. Holding changes a commitment, so the source estimate only changes on external evidence and the debit only on physical consumption or coverage. Across systems, stable event IDs and command IDs, CAS, unique constraints, persisted results, and an outbox give idempotent business effects over at-least-once delivery. Physical zero oversell remains beyond the platform's control because store sales, loss, and expiry can change the shelf independently. Buffers, freshness gates, shopper feedback, and reconciliation reduce the resulting shortages.

| Injected failure or race | Business outcome to verify |
| --- | --- |
| Last item with 100 simultaneous checkouts, reversed multi-SKU input ordering, and retry of a timed-out `op_id` | Exactly one internal success when ATP is 1, consistent lock order, and one recorded result per command. |
| Crash around authorization, reserve, order creation, or allocate, expiry races with allocate, and allocation survives 10 minutes | Saga reaches a confirmed or compensated outcome. Only `HOLDING` expires by TTL. |
| Partial pick, weight over tolerance, and two A/B substitutions racing for the last item | Consume actual quantity, enforce consent, and commit both sides of any successful replacement together. |
| POS sale before or after pick finalization, followed by a duplicate sale | Equivalent final stock and debit in both orders, with a single source deduction and no leaked hold. |
| Late snapshot, cursor gap, epoch reset, missing coverage proof, or missing full-snapshot SKU | Preserve newer state, block unsafe holds, retain unproven debits, and apply zero only under a verified absence contract. |
| External deficit and reconciliation races with reserve | Preserve accepted commitments, surface the deficit, and recompute repair on CAS conflict. |
| Duplicate, out-of-order, or lagging projection and total Redis outage | Monotonic versions, aged signals degrade, bounded KV fallback, and an independent SQL checkout path. |
| Regional failover, checkpoint restore, and replay | Fence the old writer, reconcile watermarks and commitments, and restore state without duplicate side effects. |

Track browse latency, `UNKNOWN`, and false OOS. For checkout and fulfillment, track reserve p99 and results by reason, internal overcommit, physical stock-out, found and partial rates, deficits, hold expiry, overdue allocations, and stuck Sagas. Monitor debit coverage age, source freshness, gaps and quality, quantity drift, projection watermarks, lock conflicts, hot shards, outbox lag, and DLQ age. A healthy checkout protects the current commitment estimate and gives operations evidence to resolve the discrepancy when the shelf disagrees.
