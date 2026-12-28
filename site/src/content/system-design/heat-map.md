---
title: "Heat Map System Design: H3 Rollups, Hot Cells, and Bounded Queries"
description: "Turn 10 billion point events a day into a map that answers in under 500 ms, with Kafka and Flink aggregating into four H3 rollup levels and a query planner that refuses to scan raw events."
date: 2026-12-28
topic: "Streaming & Analytics"
level: [staff, principal]
tags: [system-design, geospatial, h3, stream-processing, kafka, flink, clickhouse, analytics]
featured: true
draft: false
socialImage:
  src: "/social/heat-map.png"
  alt: "Heat Map system design. 10 billion events a day become H3 cells and time buckets in four rollup levels, served in under 500 ms."
  width: 1200
  height: 630
---

A heat map answers one question: how much happened here, during this time? A product team wants to see where people tapped in the last hour. An operations team wants the busiest blocks in Seattle right now. The answer is a few thousand colored cells. Behind it sit ten billion events a day, and at peak 600K more arrive every second.

Those two sides pull in opposite directions, so the design separates them. **A write-heavy pipeline ingests events, and a read-optimized path serves the map.** Raw events are written durably to Kafka and to object storage. Streaming jobs keep folding them into hierarchical spatial cells and time buckets. An interactive query never scans raw events. It picks a precomputed resolution that suits the viewport, the zoom level, and the time range.

The whole system rests on one data structure:

```text
(spatial cell, time bucket) -> aggregate
```

Most of the work is in keeping that mapping correct when one cell receives 100K events per second, and cheap to read when someone zooms out to a continent.

## Requirements and boundaries

<div class="table-scroll" role="region" aria-label="Functional scope" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0.1 Ingest point events | Accept a high rate of events, each with a coordinate and a timestamp. |
| P0.2 Query a heat map | Return aggregated intensity for a bounding box and a time range. |
| P0.3 Follow the zoom level | Return a spatial resolution that suits the zoom. |
| P1.1 Historical heat maps | Query past periods, including ranges that do not line up with stored buckets. |
| P1.2 Weights and filters | Support weighted events and a small set of predefined, low-cardinality filters. |
| P1.3 Top-K hotspots | List the hottest cells in a region. |
| P1.4 Rendering | Draw the result on the map in the browser or app. |
| P2.1 Late events | Correct past buckets when events arrive late or out of order. |
| P2.2 Backfill and replay | Rebuild historical aggregates from raw events. |
| P2.3 Exact and offline export | Answer large or arbitrary analytical questions asynchronously. |
| P3 Out of scope | Looking up a single event, real-time filters on arbitrary high-cardinality fields such as `user_id`, arbitrary ad hoc joins, and pushing updates over WebSocket. |

</div>

### The event

```text
HeatEvent
{
    event_id
    tenant_id
    metric_id

    latitude
    longitude

    timestamp

    weight

    event_type
    platform
}
```

With `weight = 1`, the map shows a count. With `weight = transaction_amount`, intensity becomes `SUM(weight)`, and the same pipeline draws a map of money instead of clicks. Every aggregate therefore stores both a count and a weight sum.

### Service targets

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Property | Target |
| --- | --- |
| Ingest availability | 99.99% |
| Query availability | 99.99% |
| Event durability | An acknowledged event is never lost |
| Freshness | 2 to 10 seconds from event to map |
| Query latency | P99 under 500 ms, and under 1 s on a cache miss |
| Consistency | Eventual |
| Deployment | Multiple regions |
| Scalability | Grows horizontally with event volume and with geography |
| Cost | Raw events are not kept long term in an expensive database |
| Query protection | No single query may scan billions of rows |

</div>

Strong consistency would buy nothing here. Nobody can tell whether a cell should read 18,293 or 18,301 at this instant. What users do notice is a missing hour. The contract is **durable ingestion with eventual aggregate visibility**: once the server acknowledges an event, it will appear on the map, a few seconds later.

## Capacity at ten billion events a day

<div class="table-scroll" role="region" aria-label="Capacity estimate" tabindex="0">

| Item | Calculation | Result |
| --- | --- | --- |
| Average event rate | 10B ÷ 86,400 s | About 116K events/s |
| Peak event rate | 5 × average | About 600K events/s |
| Peak ingest bandwidth | 600K × about 100 B of Protobuf | About 60 MB/s |
| Peak ingest requests | 600K ÷ 100 events per batch | About 6K requests/s |
| Raw storage per day | 10B × about 30 B compressed | About 300 GB |
| Raw storage per year | 300 GB × 365 | About 110 TB |
| Peak heat map queries | Assumed | 20K QPS |
| Tiles per viewport | Assumed | 10 to 20 |
| CDN and Redis hit rate | Assumed | 80 to 95% |

</div>

Bandwidth is not the constraint, since 60 MB/s is modest. With SDK batching, neither is the request rate. The constraint is that no database should take 600K separate counter updates per second.

At 110 TB a year, raw events belong in S3 or GCS as Parquet. ClickHouse holds only aggregates.

On the read side, 20K viewports of 10 to 20 tiles make 200K to 400K tile lookups per second. An 80% hit rate leaves 40K to 80K of them for the database. At 95% that drops to 10K to 20K. A few points of hit rate change the size of the cluster, which is why the cache key gets its own section below.

### The compression that makes it work

Take one H3 cell during one minute. It receives 10,000 events and becomes a single row:

```text
cell_id      = 8b28308280a8fff
bucket_start = 10:31
count        = 10000
```

Across the whole system, 10B raw rows a day shrink to tens or hundreds of millions of aggregate rows, depending on how events are spread across the map. Every later decision depends on this ratio.

## Architecture: a write path and a read path

<figure>
  <a href="/images/system-design/heat-map/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/architecture-en.svg" width="420" height="888" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The write path runs from Clients and SDK in 100-event batches to the Ingestion API and Kafka, where the synchronous part ends. Flink then writes rollups to ClickHouse, and a Raw Writer stores Parquet in S3. Spark or Trino reads S3 for exact exports and rebuilds ClickHouse partitions. The read path runs from web and mobile clients through the CDN and API Gateway to the Query Service, the Redis tile cache, and on a miss the Query Planner and ClickHouse." /></a>
  <figcaption>Figure 1. Solid lines are synchronous and dashed lines are asynchronous. The client waits only for Kafka. Interactive reads end at ClickHouse, and anything that needs raw events goes through object storage instead.</figcaption>
</figure>

**The write path** is synchronous up to Kafka. SDKs send batches to the Ingestion API, which returns as soon as Kafka has replicated them. Two consumers then work independently. Flink aggregates events and writes rollups to ClickHouse, and a Raw Writer stores the originals in S3 as Parquet.

**The read path** goes from the web or mobile client through the CDN and API Gateway to the Query Service, then to Redis. On a miss, the Query Planner chooses a rollup level and sends one bounded query to ClickHouse.

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility |
| --- | --- |
| Ingestion API | Authenticate, validate, decode batches, rate limit, and publish to Kafka. It never waits for Flink, ClickHouse, or S3. |
| Kafka | Durable write buffer. It absorbs spikes and decouples ingestion from aggregation. |
| Flink Aggregator | Convert coordinates to H3 cells, assign time buckets, aggregate, and generate rollups. It also handles watermarks, late events, deduplication, and checkpoints. |
| Raw Writer and S3 | Keep the raw source of truth for replay, backfill, offline analytics, audits, and recovery from bugs. |
| ClickHouse | Main serving database. It stores preaggregated cells only. |
| CDN and Redis | Cache results for fixed map tiles. |
| Query Service and Planner | Split a viewport into tiles, choose a level, estimate the cost, and refuse or coarsen expensive queries. |

</div>

If the Ingestion API waited for the analytics side, every slow ClickHouse merge would show up as latency in a client's upload. The Kafka boundary prevents that.

## The spatial model

<figure>
  <a href="/images/system-design/heat-map/spatial-rollup-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/spatial-rollup-en.svg" width="420" height="850" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="On the left, a viewport splits into XYZ tiles. Tile 12/656/1583 becomes a bounding box that covers 544 r9 cells by center. A point belongs to an r11 cell and to its r9, r7, and r5 parents, and one r7 cell has 49 r9 descendants. On the right, a pyramid of four rollup levels: L3 with r5 cells, 1-day buckets, kept 2 years, for zoom 5 and below. L2 with r7, 1 hour, 180 days, zoom 6 to 9. L1 with r9, 5 minutes, 14 days, zoom 10 to 12. L0 with r11, 1 minute, 48 hours, zoom 13 and above." /></a>
  <figcaption>Figure 2. Tiles divide the screen and H3 cells divide the data. A bounding box connects the two. The cell outlines are real H3 geometry, and the children do not fit their parent's edge exactly.</figcaption>
</figure>

### Points, bounding boxes, and tiles

Three spatial ideas appear in this design, and they are easy to mix up.

- **A point** is `(lat, lon)`. It belongs to exactly one H3 cell at each resolution. This is how events enter the system.
- **A bounding box (BBOX)** is a rectangle on the map, written `(min_lon, min_lat, max_lon, max_lat)`. It covers many H3 cells. One around central Seattle might run from -122.35 to -122.25 in longitude and from 47.60 to 47.70 in latitude.
- **An XYZ tile** is `(z, x, y)`: a zoom level, a column, and a row. Each triple names one fixed rectangle, so any tile can be converted to a BBOX.

A tile is how the client divides the screen. An H3 cell is how the backend divides the data. Take tile `z=12, x=656, y=1583`, on the eastern side of San Francisco Bay:

```text
user viewport
  -> several XYZ tiles, for example z=12, x=656, y=1583
  -> BBOX (-122.344, 37.719, -122.256, 37.788)
  -> H3 polyfill at r9: 544 cells whose centers fall inside
  -> one ClickHouse query for the intensity of those cells
```

Polyfill includes a cell when its center lies inside the shape. Neighboring tiles therefore never return the same cell twice, even though hexagons cross tile borders. Many of the 544 cells here are open water and have no rows. The calculations below use 300 cells per tile.

### Why H3 and not rounded coordinates

The obvious shortcut is this:

```sql
GROUP BY round(lat, 4), round(lon, 4)
```

A degree of longitude covers less ground the farther you go from the equator, so these boxes change size with latitude. They also have no natural hierarchy for zooming out. H3 solves both problems and one more:

1. **It is hierarchical.** Every cell has a parent, so r11 rolls up to r9, r7, and r5 with a few bit operations on the ID.
2. **Cell areas are close to uniform.** On a density map, two cells with the same color should mean roughly the same density. A latitude and longitude grid cannot promise that.
3. **A shape converts easily to cells.** Polyfill turns a BBOX or polygon into a list of IDs that a database can look up.

Parent and child relations are exact in the index and approximate on the ground, because seven hexagons do not tile a larger hexagon perfectly. Counts still add up, since every child has exactly one parent. S2 and Quadtree also give a hierarchy and would work with the same architecture.

### Four rollup levels

Storing one resolution forces a bad choice between a blurry street view and an impossible world view. The system stores four, each coarser in both space and time:

<div class="table-scroll" role="region" aria-label="Rollup levels" tabindex="0">

| Level | H3 resolution | Average cell area | Average edge | Roughly | Time bucket | Retention |
| --- | --- | --- | --- | --- | --- | --- |
| `L0` | r11 | ~2,150 m² | ~29 m | A building or a short stretch of street | 1 minute | 48 hours |
| `L1` | r9 | ~0.105 km² | ~200 m | A few blocks | 5 minutes | 14 days |
| `L2` | r7 | ~5.16 km² | ~1.4 km | A neighborhood | 1 hour | 180 days |
| `L3` | r5 | ~253 km² | ~9.9 km | A city or large district | 1 day | 2 years |

</div>

A higher resolution number means a smaller cell. Recent data keeps its detail, and older data keeps only its shape. The same traffic looks like this at each level:

```text
L0  (C11_A, 10:31)       count = 120
    (C11_A, 10:32)       count = 98
    (C11_A, 10:33)       count = 145
L1  (C9_X,  10:30)       count = 8,420
L2  (C7_X,  10:00)       count = 2,300,000
L3  (C5_X,  2026-08-20)  count = 83,000,000
```

Consider a map of the entire United States over the past year. With only `L0`, the query would touch every r11 cell in the country for 365 days of 1,440 minutes each. With `L3`, it reads far fewer r5 cells with 365 buckets each. The gap is several orders of magnitude, and no index can close it.

## Data model and storage choices

### The rollup schema

```text
HeatmapRollup
------------------------------------------------
tenant_id
metric_id
segment_id

cell_id          H3 index of the cell
bucket_start     start of the time bucket

count
weight_sum
------------------------------------------------
```

Each level has its own physical table: `heatmap_l0`, `heatmap_l1`, `heatmap_l2`, and `heatmap_l3`. Within a table, the H3 resolution, the bucket size, and the retention are all fixed. That is simpler than one large table in which every query must remember to filter by level.

**`segment_id` says which slice of traffic a row counts.** Slices are defined in advance:

```text
segment_id = 0  -> ALL
segment_id = 1  -> IOS
segment_id = 2  -> ANDROID
segment_id = 3  -> PURCHASE

cell_id = C123, bucket_start = 10:30
    segment_id = 0  -> count = 1000
    segment_id = 1  -> count = 600
    segment_id = 2  -> count = 400
```

An iOS heat map reads `WHERE segment_id = 1` and never goes back to raw events to filter by platform. Segments may overlap. A purchase on iOS counts in segments 0, 1, and 3, so a query always reads one segment and never adds several together.

**`bucket_start` says which time window a row covers.** In `L1`, events at 10:30:12, 10:31:45, and 10:34:59 all belong to the bucket that starts at 10:30:00 and add 3 to its count. The next bucket starts at 10:35:00.

### The ClickHouse table

```sql
CREATE TABLE heatmap_l1
(
    tenant_id      UInt64,
    metric_id      UInt32,
    segment_id     UInt32,

    cell_id        UInt64,
    bucket_start   DateTime,

    count          UInt64,
    weight_sum     Float64
)
ENGINE = SummingMergeTree
PARTITION BY toDate(bucket_start)
ORDER BY
(
    tenant_id,
    metric_id,
    segment_id,
    cell_id,
    bucket_start
);
```

- **`SummingMergeTree` adds rows that share a sorting key** when it merges parts in the background. Until then, several rows for the same key can coexist, so every query uses `sum(count)` with `GROUP BY`. In a cluster with replicas, use the replicated variant of the engine.
- **The sorting key matches the query.** Tenant, metric, and segment come first as equality filters. H3 IDs that share a parent share a prefix, so at a fixed resolution all descendants of a parent form one contiguous range of `cell_id`. Cells that are close on the map tend to be close on disk.
- **Daily partitions make retention and repair cheap.** Expiring data drops a whole partition, and P2.2 replaces one.

### Is an OLAP store right for online serving?

ClickHouse is an analytical database, so placing it behind a user-facing map can look wrong. The confusion comes from two workloads that share the word "serving".

<div class="table-scroll" role="region" aria-label="Transactional and analytical serving" tabindex="0">

| | Transactional serving | Heat map serving |
| --- | --- | --- |
| Typical request | `GET /orders/{order_id}`, or update a balance | Count events per cell in Seattle over the past hour |
| Reads | Point lookups | Scan 1K to 100K aggregate rows, filter, `GROUP BY`, and `SUM` |
| Writes | Frequent single-row inserts and random updates | Batched appends, mostly immutable |
| Consistency | Strong, transactional | Eventual |
| Good fit | MySQL, Postgres, DynamoDB, Cassandra, CockroachDB | ClickHouse |

</div>

A heat map request is analytical even though a person is waiting for it. ClickHouse is commonly used for this kind of real-time analytics, including logs, metrics, ad analytics, and fraud analytics, where data arrives continuously and must be queryable within seconds. It answers in tens to hundreds of milliseconds because three things line up: columnar storage, batched appends, and Flink having already reduced 600K events per second to a stream of aggregate rows.

### ClickHouse or Cassandra

Cassandra handles heavy writes and is a natural candidate. Model the table with `cell_id` as the partition key and `bucket_start` as the clustering key, then ask for 500 cells over 60 buckets:

<div class="table-scroll" role="region" aria-label="ClickHouse and Cassandra comparison" tabindex="0">

| | Cassandra | ClickHouse (chosen) |
| --- | --- | --- |
| What the application sends | 500 independent partition range reads | One analytical query |
| Where the fanout happens | In the Query Service, across Cassandra nodes | Inside the database, across shards |
| What is read | Rows for each partition | Only the `cell_id`, `bucket_start`, and `count` columns, in compressed blocks, skipping what the index rules out |
| Where the sum happens | In the application, after all rows arrive | On each shard first, as a partial `GROUP BY` and `SUM` |
| What crosses the network | Up to 30,000 rows | Compact partial aggregates |
| Strength | Fast access to one known partition | Scan, filter, and aggregate across many keys |

</div>

ClickHouse does not avoid fanout. Both systems read the same 500 cells. Cassandra exposes the fanout to the application as many partition reads. ClickHouse runs it internally as one distributed query, scans columns on each shard, aggregates locally, and merges only the compact results.

### Why Redis counters are not the store

One Redis counter per cell sounds simpler still. The number of keys is the problem:

```text
cell × minute × metric × tenant × segment
```

All of it would sit in memory, which is the most expensive place to keep history. Reads fan out badly as well. A day of 500 cells at one-minute resolution is 500 × 1,440, or 720,000 keys for one map. Redis serves finished tiles here and never acts as the long-term store.

### Cache fixed tiles, never an arbitrary BBOX

A key such as `bbox=47.602121,-122...` is almost never requested twice, because every pan changes it. Tiles are fixed, so two users looking at the same neighborhood ask for the same key:

```text
heatmap:{tenant}:{metric}:{segment}:{z}:{x}:{y}:{time_window}:{dataset_version}

heatmap:21:click:all:12:656:1583:last5m:v103
    -> compressed list of (cell_id, intensity)
```

`time_window` must be normalized before it reaches the key. If each client sends its own clock reading as `end`, every request is unique and nothing is ever reused. The server snaps `start` and `end` to bucket boundaries first. `dataset_version` lets a backfill retire old entries without deleting them, as P2.2 describes.

## External APIs

### Ingest events

```http
POST /v1/heatmap/events
```

```json
{
  "events": [
    {
      "event_id": "abc",
      "metric": "click",
      "lat": 47.61,
      "lon": -122.20,
      "timestamp": 1786779000,
      "weight": 1
    }
  ]
}
```

The endpoint accepts Protobuf and gzip, and clients are expected to batch. JSON is shown for readability. The tenant comes from the credentials, never from the body. A success response means Kafka has replicated the batch.

### Query tiles

```http
GET /v1/heatmap/tiles/{z}/{x}/{y}
    ?metric=click
    &start=...
    &end=...
    &segment=ios
```

```json
{
  "resolution": 9,
  "bucket_size": "5m",
  "cells": [
    { "cell_id": "...", "value": 18293 }
  ]
}
```

A tile API suits a map better than a free-form BBOX. It gives the CDN and Redis stable keys, normalizes queries, and makes identical requests easy to merge. The CDN key must include the tenant so that one customer never receives another's tile. For clients that think in rectangles, a second endpoint accepts a BBOX and splits it into tiles internally:

```http
GET /v1/heatmap
    ?bbox=...
    &start=...
    &end=...
    &zoom=...
```

### Hotspots and exports

```http
GET /v1/heatmap/hotspots
    ?bbox=...
    &start=...
    &end=...
    &limit=20

POST /v1/heatmap/exports
```

Exports run asynchronously. They cover exact historical analysis, large ranges, and arbitrary filters.

<div class="table-scroll" role="region" aria-label="Error responses" tabindex="0">

| Status | Meaning | Client action |
| --- | --- | --- |
| `422 QUERY_TOO_EXPENSIVE` | The query exceeds its budget even after coarsening | Narrow the request or create an export |
| `429` | Rate limit reached | Slow down |
| `503` | Kafka cannot accept the batch | Keep the batch and retry with exponential backoff and jitter |

</div>

## P0.1 Ingest 600K events per second

The naive version updates a counter in the database for every event. It fails in four ways: the write rate is enormous, a popular cell becomes a contended row, the writes are random, and a database outage reaches every client. The pipeline replaces those updates with memory:

```text
client batch -> Ingestion API -> Kafka -> Flink aggregate -> ClickHouse
```

### One event through the pipeline

Someone in Bellevue taps at 10:31:23. Flink converts `(47.6101, -122.2015)` to an r11 cell, derives the three parents, and assigns a bucket at each level:

<div class="table-scroll" role="region" aria-label="One event at four levels" tabindex="0">

| Level | H3 cell | Bucket |
| --- | --- | --- |
| `L0` | `8b28d5430855fff` | 10:31 |
| `L1` | `8928d543087ffff` | 10:30 |
| `L2` | `8728d5430ffffff` | 10:00 |
| `L3` | `8528d543fffffff` | Today |

</div>

Each level has a key in Flink state, and the event adds to it:

```text
key = (tenant, metric, segment, level, cell, bucket)

count      += 1
weight_sum += weight
```

After a while the state for `L0` looks like this. The number 12,938 means that cell C123 received that many events during the minute 10:31:

```text
(C123, 10:31) -> 12,938
(C124, 10:31) -> 8,201
(C125, 10:31) -> 2,914
(C126, 10:31) -> 41,002
```

Flink cannot wait for a window to close before writing. A one-minute bucket alone would miss the freshness target, and a one-day bucket would show nothing until midnight. It flushes every few seconds instead, and each flush writes only what was added since the last one. Rows in ClickHouse are therefore **deltas**, and `SummingMergeTree` adds them up. This one convention also handles late events in P2.1.

### Hot cells need two stages

<figure>
  <a href="/images/system-design/heat-map/hot-cell-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/hot-cell-en.svg" width="420" height="836" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="With keyBy(cell_id), one Flink task receives all 100K events per second from Times Square while other tasks idle. With two stages, 64 salts give each stage 1 task about 1.6K events per second, with event_id deduplication under a 1-hour or 24-hour TTL, and stage 2 adds 64 partial counts by cell_id. The sink then inserts 10K to 100K aggregate rows at a time into SummingMergeTree, avoiding thousands of small parts." /></a>
  <figcaption>Figure 3. With one key, a single task receives all of Times Square. With 64 salts, each task sees a small share, and the second stage adds up only 64 partial counts per flush.</figcaption>
</figure>

Events do not spread evenly across a map. One cell over Times Square may receive 100K events per second. With `keyBy(cell_id)`, all of them reach the same Flink task. That task falls behind, its backlog grows, and adding machines does not help because the key cannot be split.

**Two-stage salted aggregation** splits it anyway:

```text
stage 1   key = (cell_id, salt), salt in 0..63
          TimesSquare:0, TimesSquare:1, ... TimesSquare:63
          each task keeps a local count

stage 2   key = cell_id
          add the 64 partial counts into the Times Square total
```

Each stage 1 task now handles about 1,600 events per second. Stage 2 receives 64 partial rows per flush in place of 100K events per second. The split is safe because addition does not depend on order or grouping.

Three details decide whether this works in production:

- **Parents are hotter than children.** The r5 cell over New York receives everything its r11 cells receive. Compute the parent levels from stage 1 partials, so that raw events are never keyed by a parent cell alone.
- **Kafka has the same problem.** `key = cell_id` keeps a cell in one partition, which helps aggregation until that partition overheats. Key messages by `hash(cell_id, salt)`, and leave the merge to stage 2.
- **Derive the salt from `event_id`.** A hash of `event_id` spreads load as well as a random number does. It also sends a retry of the same event to the same task, which deduplication needs.

### Duplicates

A client sends a batch, Kafka stores it, and the response is lost. The client retries, and the same events now exist twice. How much this matters depends on what the map is for.

- **For approximate analytics**, a tiny rate of duplication changes no color on the map. Accept it.
- **When counts must be accurate**, Flink remembers each `event_id` for a limited time, with a TTL of 1 hour or 24 hours, and drops repeats. Producers must keep the ID stable across retries.

Do not promise global deduplication forever. At the average rate, one hour of IDs is already about 417 million entries. A full day is 10 billion.

### Write to ClickHouse in batches

Flink must never insert one row per event, and it should not insert one row per key either. Every insert creates a data part on disk. Thousands of small parts give the background merges more work than they can finish, and ClickHouse starts to slow down or reject writes. The sink collects **10K to 100K aggregate rows per insert**, which is also the range ClickHouse recommends.

A checkpoint recovery can replay a batch that was already inserted, and in a table that sums rows this would double the count. Store each batch in the checkpoint before inserting it, and name it after that checkpoint and task. After a crash, Flink sends the same batch again with the same `insert_deduplication_token`, and ClickHouse ignores the repeat.

### When a component fails

<div class="table-scroll" role="region" aria-label="Ingestion failures" tabindex="0">

| Failure | Behavior |
| --- | --- |
| Kafka is unavailable | The API returns `503`, and clients retry with exponential backoff and jitter. It never returns `200` and then drops the events. |
| Flink is down | Ingestion continues and the Kafka backlog grows for as long as Kafka has capacity. After a restart, Flink resumes from its last checkpoint and replays the backlog. |

</div>

The Ingestion API is stateless and scales horizontally. Kafka scales with partitions, and Flink with consumer parallelism. The limit that remains is the hot aggregation key, which is why it comes first.

## P0.2 Answer a query within a fixed cost

<figure>
  <a href="/images/system-design/heat-map/query-planner-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/query-planner-en.svg" width="420" height="852" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The planner allows at most 2,000 cells and 20,000 estimated rows. One hour at zoom 12 needs 3,600 rows and runs on L1. Twenty-four hours needs 86,400 rows and is lowered to L2. If nothing fits, the API returns 422 and points to an export. The exact range 10:07 to 12:43 is stitched from 1-minute, 5-minute, and 1-hour buckets, 25 in total. For 500 cells, Cassandra needs 500 partition reads merged in the application, while ClickHouse runs one query with partial GROUP BY and SUM on each shard." /></a>
  <figcaption>Figure 4. The planner estimates cost before it queries. An exact range combines small buckets at the edges with large ones in the middle. ClickHouse runs the fanout internally and returns only compact sums.</figcaption>
</figure>

### One request

A user looks at a map at zoom 12 and asks for the last hour.

1. **Split into tiles.** The viewport covers tiles A, B, C, D, and so on. Each one is looked up in the CDN and then in Redis. A hit returns immediately.
2. **Choose a level.** On a miss, the planner takes zoom 12 and a one-hour range and picks `L1`, with r9 cells and 5-minute buckets.
3. **Estimate the cost.** The tile holds 300 cells, and 60 minutes hold 12 buckets. That is 300 × 12, or 3,600 rows, where the raw data would have been millions of events.
4. **Run one query** and return a list of cells and intensities.

```sql
SELECT
    cell_id,
    sum(count)      AS event_count,
    sum(weight_sum) AS intensity
FROM heatmap_l1
WHERE tenant_id = ?
  AND metric_id = ?
  AND segment_id = ?
  AND cell_id IN (...)
  AND bucket_start >= ?
  AND bucket_start < ?
GROUP BY cell_id;
```

The 3,600 rows are the ones that match. ClickHouse reads whole granules of 8,192 rows by default, so it scans more than that. Compare the estimate with the `read_rows` figure ClickHouse reports, and correct the planner's constants when they drift apart.

### What the 1-minute buckets are for

A static map of the last hour does not need one-minute precision, and `L1` reads five times fewer buckets. `L0` still earns its storage for five jobs that 5-minute buckets cannot do:

1. **Short windows**, such as the last 3 or 10 minutes.
2. **Minute-by-minute change**, such as an animation of the past hour with one frame per minute.
3. **Uneven boundaries.** For 10:07 to 10:43, one-minute buckets fill the two ends exactly.
4. **The newest data.** At 10:33, the bucket for 10:30 to 10:35 is still incomplete, and `L0` has the latest minutes.
5. **Building coarser levels.** One-minute rows can be rolled up into 5-minute and 1-hour rows.

### Clients never choose the resolution

Consider a request with `zoom = 20`, a BBOX around the entire United States, and a range of two years. A server that obeyed would scan r11 cells across two years and could take the cluster down. A client may state its zoom, and the server decides the resolution. The planner enforces limits on every tile query:

```text
max_cells          target cells             <= 2,000
max_rows_scanned   estimated aggregate rows <= 20,000
max_buckets
max_response_size
```

When an estimate exceeds the budget, the planner first moves to a coarser level. The same zoom 12 tile over 24 hours would need 300 × 288, or 86,400 rows in `L1`, so it drops to `L2`. The `resolution` and `bucket_size` fields in the response say what was used. If no level fits, the API returns `422 QUERY_TOO_EXPENSIVE` and points to an offline export.

### When ClickHouse slows down

The cache serves the previous tile under a `stale-if-error` policy. A heat map from 10 seconds ago is far better than a `500`. When a popular tile expires, single-flight lets one request rebuild it while the others wait for that result.

The Query Service has little work to do, so its CPU is never the limit. The limit is how many rows the database scans and how many shards it touches. Three measures hold it down together: preaggregation makes rows few, the planner caps them, and the tile cache removes most queries altogether. Remove any one of them and the other two cannot protect the database.

## P0.3 Let the resolution follow the zoom

Over downtown Seattle, r11 shows individual buildings. Over the whole country, the same r11 cells are smaller than a pixel.

<div class="table-scroll" role="region" aria-label="Zoom to resolution" tabindex="0">

| Zoom | H3 resolution |
| --- | --- |
| `zoom <= 5` | r5 |
| `zoom 6 to 9` | r7 |
| `zoom 10 to 12` | r9 |
| `zoom >= 13` | r11 |

</div>

Product teams will tune these boundaries. When a user zooms out from 14 to 10, the planner moves from `L0` or `L1` to `L1` or `L2`, and the hexagons on screen get larger.

### Why not store r11 and group it on demand?

It would return the right answer and waste most of the I/O. Reading 10M child rows to produce 100K parent rows costs a hundred times more than reading the 100K parent rows directly. Storing the parents costs disk space, and it buys latency. That is the central trade in this design.

### The table is a starting point

Two situations need more than a lookup by zoom.

**The wide end of a band can exceed the budget.** A tile at zoom 10 covers sixteen times the area of a tile at zoom 12, so our example would grow from 544 cells to about 9,000. The budget has the final say, and the planner drops that tile to r7. At zoom 5 and below there is no coarser level to drop to. There are only 1,365 such tiles in the world, so rebuild them on a schedule, outside the interactive path, and serve them from cache.

**A wide view of a short range falls between levels.** `L3` has the right cells for a map of the continent, but its buckets last a whole day and cannot show the last hour. The planner then takes the coarsest level whose bucket fits the range and groups it with `h3ToParent`. This is the on-demand grouping rejected above. It is acceptable for these few shared tiles because the result is cached and reused by everyone.

## P1.1 Historical queries and uneven boundaries

Two years of one-minute r11 rows would cost more every month and serve almost nobody. Retention follows the levels instead: 48 hours, 14 days, 180 days, and 2 years. The age of the data therefore limits the choice of level, along with zoom and budget:

<div class="table-scroll" role="region" aria-label="Level selection examples" tabindex="0">

| Request | Level |
| --- | --- |
| Last 30 minutes, zoom 14 | `L0` |
| Last 90 days, zoom 8 | `L2` |
| Last year, world view | `L3` |

</div>

### Ranges that do not match a bucket

A user asks for 10:07 to 12:43, and `L2` has one-hour buckets. The three buckets that overlap the range cover 10:00 to 13:00. That includes 7 minutes before and 17 minutes after the requested range. There are two honest answers.

**Approximate, for interactive maps.** Return the three buckets and say so:

```json
{
  "requested": { "start": "10:07", "end": "12:43" },
  "effective": { "start": "10:00", "end": "13:00" },
  "bucket_size": "1h"
}
```

**Exact, when the caller needs it.** Use a coarse middle and fine-grained edges. The planner fits the largest aligned bucket it can into each part of the range:

<div class="table-scroll" role="region" aria-label="Exact boundary stitching" tabindex="0">

| Part of the range | Source | Buckets |
| --- | --- | --- |
| 10:07 to 10:10 | `L0`, 1 minute | 3 |
| 10:10 to 11:00 | `L1`, 5 minutes | 10 |
| 11:00 to 12:00 | `L2`, 1 hour | 1 |
| 12:00 to 12:40 | `L1`, 5 minutes | 8 |
| 12:40 to 12:43 | `L0`, 1 minute | 3 |

</div>

That is 25 buckets in place of 156 one-minute buckets. The levels also differ in cell size, so the finer rows must be raised to the coarsest cell in the mix before anything is added:

```sql
SELECT cell, sum(c) AS event_count
FROM
(
    SELECT h3ToParent(cell_id, 7) AS cell, sum(count) AS c
    FROM heatmap_l0
    WHERE ...   -- 10:07 to 10:10, and 12:40 to 12:43
    GROUP BY cell

    UNION ALL

    SELECT h3ToParent(cell_id, 7) AS cell, sum(count) AS c
    FROM heatmap_l1
    WHERE ...   -- 10:10 to 11:00, and 12:00 to 12:40
    GROUP BY cell

    UNION ALL

    SELECT cell_id AS cell, sum(count) AS c
    FROM heatmap_l2
    WHERE ...   -- 11:00 to 12:00
    GROUP BY cell
)
GROUP BY cell;
```

The result is exact in time and has r7 cells. For an exact map at r9, leave `L2` out and fill the middle from `L1`. Retention sets another limit. Minute edges exist for 48 hours and 5-minute edges for 14 days. An exact range older than that goes to the offline path. Rollups make queries fast by giving up arbitrary time boundaries, and stitching recovers them only while the finer levels still exist.

## P1.2 Filters without a cardinality explosion

Product teams will ask for iOS only, then purchases only, then one campaign. Each new dimension multiplies the number of rows:

```text
country × platform × browser × user × campaign × merchant × ...
```

Storing every combination would undo the compression that makes the system affordable. Rollups support only **predefined, low-cardinality segments**. For each event, Flink updates the overall aggregate and each supported segment that the event belongs to. The schema does not change, and a filtered query only sets a different `segment_id`.

A request such as this one gets a different answer:

```text
platform = iOS AND campaign = 918237 AND user_age = 37
```

Do not add a segment for it. **Arbitrary high-cardinality filtering belongs to the offline analytical path.** If one combination becomes popular enough to deserve its own segment, estimate the extra rows first.

## P1.3 Top-K hotspots

"The 20 hottest cells in Bellevue over the last hour" uses the same rollups as the map:

```sql
SELECT
    cell_id,
    sum(count) AS c
FROM heatmap_l1
WHERE ...
GROUP BY cell_id
ORDER BY c DESC
LIMIT 20;
```

For tens or hundreds of cells, this is all it takes. A worldwide ranking would scan every cell on every request, so it gets a separate rollup. For each `(coarse_region, time_bucket, metric)`, a job stores the top 100 cells in advance. A global query merges those short lists.

For a single bucket the merge is exact up to 100 results, because each cell belongs to one region. Across several buckets it is an estimate, since a cell that ranks 101st in every hour could still make the daily list. Label it as such, or compute a separate list for each range the product offers.

Small regions are aggregated on request, and very large ones are materialized ahead of time. Precomputing everything wastes storage, and computing everything at query time wastes the database.

## P1.4 Render the heat map

<figure>
  <a href="/images/system-design/heat-map/rendering-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/rendering-en.svg" width="420" height="866" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="A tile response lists cell A with 120, cell B with 800, and cell C with 3,000. The client GPU can fill H3 hexagons from cool to warm, or draw a blurred circle at each cell center, add overlaps, and apply a color ramp. Both use the same data. The alternative renders PNG or WebP on the server and caches it on the CDN, which makes the client very simple but hovering and restyling hard." /></a>
  <figcaption>Figure 5. One tile response can be drawn as hexagons or as a continuous surface. Both keep the numbers in the browser. A server-rendered image gives that up in exchange for the simplest client and the easiest caching.</figcaption>
</figure>

The backend returns numbers: cell A has 120, cell B has 800, cell C has 3,000. Turning them into the familiar glow is the renderer's job, and there are three ways to do it.

1. **H3 hexagons.** The client converts each `cell_id` to the coordinates of a polygon and fills it by value, from cool to warm. Mapbox and deck.gl both draw this well, and the user sees distinct cells.
2. **A continuous surface.** The client converts each cell to its center point and uses the value as a weight. The GPU draws a blurred circle around every point, adds the overlaps, and maps the total through a color ramp: blue or green for low density, yellow for medium, red for high.
3. **Server-side tiles.** A renderer turns aggregates into a PNG or WebP image, such as `GET /heatmap/12/656/1583.png`, and the CDN serves it like any other picture.

<div class="table-scroll" role="region" aria-label="Rendering options" tabindex="0">

| | H3 hexagons | GPU density surface | PNG or WebP tiles |
| --- | --- | --- | --- |
| Drawn by | Client GPU | Client GPU | Server |
| Looks like | Distinct cells | Smooth gradient | Whatever the server drew |
| Hover to read a count | Yes | Through the cell data | Difficult |
| Change colors or style | Instantly | Instantly | New image |
| CDN caching | Small data tiles | Small data tiles | Excellent |
| Client complexity | Moderate | Moderate | Very low |

</div>

I would return aggregated vector data and render it on the client GPU. Users can zoom, pan, hover, switch metrics, and change the time range, and the server ships only numbers. Server-side images remain a reasonable choice for embedded maps and very weak devices.

A screen may need 12 tiles at once, and the client assembles them into one map. Three mistakes show up at that point:

- **Blurring each tile separately leaves visible seams.** Merge the points from all tiles into one layer, then blur.
- **Scaling colors per tile creates a checkerboard.** Set the color range from the whole viewport.
- **Switching resolution changes the counts.** An r9 cell contains 49 r11 cells, so its count is far larger for the same activity. Color by density, or set a separate range for each resolution.

The backend decides how hot each place is. The frontend decides how to draw it.

## P2.1 Late and out-of-order events

<figure>
  <a href="/images/system-design/heat-map/correction-sharding-en.svg" title="Open full-size diagram"><img src="/images/system-design/heat-map/correction-sharding-en.svg" width="420" height="822" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="On the left, a late event for 10:01 that arrives at 10:15, after the 5-minute watermark, is appended as a delta of 3, so 100 becomes 103. A larger repair goes from S3 raw events through a batch job, a staging table, and validation to REPLACE PARTITION, then raises dataset_version. On the right, US-West, EU, and Asia each run their own ingestion, Kafka, and Flink. Aggregates go to a shard chosen by H3 parent r4 and a virtual shard salt. Dense Manhattan is spread over several virtual shards, and a Seattle query contacts only the shards of its own region." /></a>
  <figcaption>Figure 6. Small corrections are appended as deltas, and large ones replace a whole partition. Every region ingests locally, and each aggregate row then goes to a shard chosen by geography first and by salt second.</figcaption>
</figure>

A phone records an event at 10:01, loses its connection, and uploads at 10:15. The event belongs to 10:01, wherever the pipeline has got to by then.

Flink works in **event time**. A watermark, for example 5 minutes behind, tells it when a window is probably complete, and allowed lateness keeps the state a little longer. The watermark does not delay the map, because partial results are flushed every few seconds. It only decides when Flink may discard the state.

An event that arrives after that becomes a **correction delta**. Suppose the bucket already shows 100 and three late events arrive:

```text
stored     cell A, bucket 10:01, count = 100
append     cell A, bucket 10:01, count = 3
query      SUM(count) = 103
```

`SummingMergeTree` accepts this as an ordinary insert. No row is located or updated in place. The same three events also add a delta at `L1`, `L2`, and `L3`, or the levels would disagree.

### What happens to the cache

Tiles for the current window have a TTL of 2 to 10 seconds and expire by themselves. Do not invalidate them key by key, because the invalidations could outnumber the reads. This TTL spends from the same freshness budget as the Flink flush, and stacking a CDN TTL on a Redis TTL spends it twice. Keep the values at the low end.

Once a historical bucket has closed, its tiles get a long TTL or become immutable. Rare corrections to old data then stay hidden until the entry expires. If a correction is large enough to matter, treat it as a backfill.

## P2.2 Backfill and replay

A Flink release contains a bug, and several days of aggregates are wrong. The raw events are in S3, so the aggregates can be rebuilt:

```text
S3 raw events
  -> Spark or Flink batch job
  -> staging rollup table
  -> validate against the raw counts
  -> REPLACE PARTITION
  -> dataset_version + 1
```

```sql
ALTER TABLE heatmap_l1
REPLACE PARTITION '2026-08-20' FROM heatmap_l1_staging;
```

Never repair production with a stream of row updates. A reader would see half-corrected data for hours, and a failed job would leave it that way. `REPLACE PARTITION` is atomic on a table, so a query sees either the old partition or the new one.

Two boundaries need care. The replacement is atomic on each shard and not across all of them, so raise `dataset_version` only after every shard has switched. The replacement also erases any delta appended after the batch job read its input. Record a cutoff for the job, and apply later corrections again after the swap.

A new `dataset_version` changes every Redis key, so old entries stop being read and expire on their own. The CDN cannot see that key. Put the version in the tile URL as well, or purge the affected paths.

## P2.3 Exact and offline analysis

The interactive path promises an answer in hundreds of milliseconds. It cannot also promise two years of r11 cells, 15 filters, and exact boundaries. That request goes to a separate path:

```text
S3 Parquet -> Spark or Trino -> export file
```

Taking several minutes, or several tens of minutes, is acceptable there. The separation is what matters: **an analyst's largest job must not share compute with the map**. The two paths read different storage and run on different clusters.

## Scaling across regions and shards

### Several regions

Get the design right in one region first. Then repeat the ingestion side in US-West, the EU, and Asia, each with its own Ingestion API, Kafka, and Flink. Events enter close to the user. Aggregates are then sent to a geographic shard chosen by a coarse H3 parent, such as r3 or r4.

A query maps its BBOX to those coarse parents, contacts only the relevant shards, runs in parallel, and merges the results. A map of Seattle never touches the shards that hold Europe.

### Choosing the shard key

<div class="table-scroll" role="region" aria-label="Shard key comparison" tabindex="0">

| Shard key | Result |
| --- | --- |
| `hash(cell_id)` | Even load, but one Seattle viewport may touch every shard |
| Geography only | One viewport touches one shard, but Manhattan overloads its own |
| `(H3 parent r4, virtual shard salt)` | A viewport touches the few virtual shards of its region, and a dense region is spread over several |

</div>

The third option is the compromise. The planner knows that Seattle belongs to region X and queries only the virtual shards of X.

This salt has a different job from the one in Flink. By the time data reaches ClickHouse, Times Square is one small row per bucket like any other cell. What stays hot is the region, with many active cells and many readers. Derive this salt from `cell_id`, so that each cell lives on one shard and local sums and local rankings are complete.

## Delivery and consistency

<div class="table-scroll" role="region" aria-label="Delivery semantics" tabindex="0">

| Stage | Guarantee | Mechanism |
| --- | --- | --- |
| Ingestion | An acknowledged event is durable | Kafka replicates before the API responds |
| Stream processing | Effectively once | `event_id` deduplication, Kafka offsets in Flink checkpoints, and idempotent aggregate batches |
| Query | Eventually consistent, about 5 seconds behind | Frequent flushes and short TTLs |
| Raw data | Authoritative source for replay | S3 |

</div>

Absolute exactly-once delivery from phone to pixel would add a large amount of machinery for a difference nobody can see. The combination above makes duplication very rare, and a replay from S3 repairs whatever gets through.

## Bottlenecks under heavy writes

<div class="table-scroll" role="region" aria-label="Bottleneck summary" tabindex="0">

| Bottleneck | Cause | Response |
| --- | --- | --- |
| Hot H3 cell | One location receives extreme traffic | Two-stage salted aggregation |
| Hot Kafka partition | The partition key is too concentrated | Salt the key, add partitions |
| Large Flink state | Too many active cells × windows | State TTL, RocksDB state, coarser windows |
| Small ClickHouse parts | Frequent small inserts | Flush aggregates in large batches |
| Dimension explosion | Arbitrary filters are materialized | Predefined segments only |
| Query fanout | The BBOX is too large or the resolution too high | Planner cost limit and a coarser level |
| Cache stampede | A popular tile expires | Request coalescing with single-flight |

</div>

Flink state deserves a closer look, because it grows quietly. Flink must remember an intermediate result for every active cell in every open window. Three measures keep it bounded:

- **State TTL.** Once the 10:31 window has ended and its allowed lateness has passed, delete its state.
- **RocksDB state.** Keep the bulk of the state on local SSD through the RocksDB backend, and use memory as a cache instead of filling the JVM heap.
- **Coarser windows.** Where one-minute windows create too many keys, some metrics can start at 5 minutes or 1 hour.

## Failure modes

<div class="table-scroll" role="region" aria-label="Failure modes" tabindex="0">

| Failure | Effect | Recovery |
| --- | --- | --- |
| Ingestion node crashes | None visible | The load balancer uses another instance |
| Kafka broker crashes | Partition leaders fail over | Replicas |
| Flink worker crashes | Processing pauses | Checkpoint recovery |
| All of Flink is down | Kafka backlog grows | Restart and replay |
| S3 writer fails | Raw sink falls behind | Replay from Kafka |
| ClickHouse replica fails | Queries move to another replica | Replicas |
| ClickHouse is slow | Cache misses take longer | Serve stale tiles, lower the resolution |
| Redis fails | Cache misses spike | Protect the database with limits, and fall back |
| Popular tile expires | Database load spikes | Single-flight |
| Bad aggregation release | Wrong results | Replay raw events and replace the partition |
| Late event | A recent count is briefly low | Correction delta |
| Region goes down | Local service unavailable | DNS or global failover |

</div>

Kafka and S3 appear in most of these recoveries. As long as one of them holds the raw event, any aggregate can be rebuilt.

## What limits the system

The API servers are the easy part. Three things decide how far this design scales.

**The aggregation hot key.** One cell can receive more traffic than one task can process. Two-stage aggregation spreads it.

**Rollup cardinality.** Ten billion events are less dangerous than the number of distinct `(metric × segment × cell × bucket)` combinations, since each one is a stored row. Limits on resolution, segments, and retention control it.

**Query fanout.** A huge BBOX at a high resolution over a long period can cost more than all other traffic combined. The planner estimates the cost, lowers the resolution, and refuses what still does not fit.

The rest of the design follows from a few rules. Raw events never serve the map. Space is indexed with a real hierarchy such as H3. Resolution gets coarser as the view gets wider and the history longer. Kafka absorbs the writes, Flink reduces them, and ClickHouse receives only batches of aggregates. Caches store fixed tiles. S3 keeps the truth, and exact analysis stays on its own path.

The price is precision. A year-old map cannot be broken down by minute, a filter nobody planned for has to wait for an export, and the newest numbers are a few seconds behind. In return, a map built on ten billion daily events reads a few thousand rows.

## Further reading

- [H3 cell statistics](https://h3geo.org/docs/core-library/restable/), for the average area and edge length at each resolution.
- [H3 indexing](https://h3geo.org/docs/highlights/indexing/), on parents, children, and approximate containment.
- [ClickHouse SummingMergeTree](https://clickhouse.com/docs/reference/engines/table-engines/mergetree-family/summingmergetree), on how and when rows are added together.
- [ClickHouse insert strategy](https://clickhouse.com/docs/concepts/best-practices/selecting-an-insert-strategy), for the recommended batch size.
- [ClickHouse partition operations](https://clickhouse.com/docs/reference/statements/alter/partition), including `REPLACE PARTITION`.
- [Timely stream processing in Flink](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/), on event time and watermarks.
- [deck.gl H3HexagonLayer](https://deck.gl/docs/api-reference/geo-layers/h3-hexagon-layer) and [HeatmapLayer](https://deck.gl/docs/api-reference/aggregation-layers/heatmap-layer), for the two client-side rendering styles.
