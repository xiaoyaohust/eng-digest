---
title: "Employee Address History System Design: Temporal Intervals, Exclusion Constraints, and Bitemporal Reads"
description: "A read-heavy temporal data service that answers where any employee lived at any instant, records moves and historical corrections atomically, and keeps every timeline free of overlaps with half-open periods, a per-employee lock, and a PostgreSQL exclusion constraint."
date: 2026-12-22
topic: "Data & Storage Systems"
level: [staff, principal]
tags: [system-design, temporal-data, postgresql, concurrency, idempotency, outbox]
featured: true
draft: false
socialImage:
  src: "/social/employee-address-history.png"
  alt: "Employee Address History System Design. Temporal intervals, exclusion constraints, and bitemporal reads."
  width: 1200
  height: 630
---

In 2026 an HR admin learns that an employee actually lived somewhere else between 2015 and 2017. The fix has to land in the middle of an existing period, keep the parts before and after it intact, and never let a payroll job that asks "where did this person live on 2016-03-01?" see two answers, or none, while the edit is in flight. A minute later a second admin, who opened the same timeline before the first edit, submits a different change.

The first instinct is often to sketch a data platform: a stream of change events, a search index, a lake for history. That misreads the problem. Ten million employees with ten periods each is about 100 million rows, and writes arrive at roughly one every eight seconds. What makes the problem hard is that every answer must be correct in time: no overlaps, no half-applied corrections, no stale read after a successful write, and no silent loss of an edit that someone else made.

The design below treats each employee's timeline as one transactional aggregate:

1. Periods are half-open `[valid_from, valid_to)` intervals in PostgreSQL, so adjacent periods never share an instant and an open end means "no upper bound", not "until today".
2. A point-in-time lookup is a predecessor query on a B-tree followed by one right-edge check.
3. Every write takes the same per-employee row lock, checks an idempotency key and an `If-Match` version, and commits periods, version, audit, idempotency result, and outbox row in one local transaction.
4. A GiST exclusion constraint rejects overlapping periods in the database even if some write path skips the protocol.
5. Notifications leave through a transactional outbox, and a bitemporal version table answers "what did we believe at version 7" once the core works.

## 1. Requirements and temporal semantics

### Functional priorities

<div class="table-scroll" role="region" aria-label="Functional priorities" tabindex="0">

| Priority | Capability | Scope |
| --- | --- | --- |
| P0.1 | Point-in-time lookup | Given `employee_id` and an instant `t`, return the single address in effect at `t`. `t` defaults to the server's current time. A known employee with no period covering `t` gets an explicit unknown. The service never infers a past or future address. |
| P0.2 | Record an address or a move | Record a first period or a non-conflicting historical one, and record a move at a given effective time, closing the previous open period when needed. Moves scheduled for the future are supported. |
| P0.3 | Historical correction and backfill | An admin overwrites a stated historical range. Old periods that overlap it keep the fragments outside the range, and the whole change applies atomically. Backfilling a missing range uses the same path. |
| P0.4 | Concurrent updates and idempotent retry | A client that retries after a timeout never changes history twice. Two admins cannot overwrite a version the other has not seen. A successful write is readable immediately. |
| P1.1 | Timeline | List an employee's history newest first, with pagination and an optional time window. Pages never mix two versions of the timeline. |
| P1.2 | Audit and change notification | Record who changed which periods, when, and why. Give authorized HR consumers retryable change notifications without putting message transport on the write latency. |
| P2.1 | Bitemporal extension | Answer "what did the system believe this employee's address was at `t`", not only today's corrected fact. Start with lookups by historical version and add a commit-time index only if strict wall-clock queries are required. |
| P3 | Out of scope | Several residents per address, fuzzy address search and geocoding, reverse lookup such as "who lives in this city", atomic edits across employees, a full approval UI, maps, and cross-region active-active writes. |

</div>

### Two kinds of time

Most of the bugs in this kind of system come from mixing up two clocks, so the semantics are fixed before any table is drawn.

- **Valid time** is when an address was true in the real world. **System time** (also called transaction time) is when the system recorded or learned it. Backfilling a 2015 residence in 2026 gives `valid_from = 2015`, not 2026.
- Every instant is a `TIMESTAMPTZ` stored in UTC, and the API uses ISO 8601 with an explicit offset. If the business only cares about local calendar days, pick the business time zone and convert at the edge, or model the whole column as `DATE`. Never mix dates and instants in one column.
- Periods are half-open: `[valid_from, valid_to)`. `valid_to = NULL` means no upper bound. It does not mean "until today", which is why a move scheduled for 2030 can be represented. At `t = valid_to` the instant belongs to the next period, and if there is no next period the answer is unknown.

Three invariants follow, and every later section exists to protect them.

- **I1.** For one employee, at most one address is in effect at any valid instant. Gaps are allowed, because some history was never collected, and coverage does not have to be continuous.
- **I2.** Every successful change commits its periods, its version bump, its idempotency result, and its audit record atomically.
- **I3.** Every successful change to an employee increments that employee's `timeline_version`. A client holding an older version can never silently overwrite a newer one.

A small example: `[2015, 2020)` Minneapolis and `[2020, +∞)` Seattle. A lookup at the 2020 boundary returns Seattle. A lookup in 2014 returns unknown. Years are shorthand throughout this article; real inputs are explicit UTC instants.

### Non-functional requirements

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Concern | Target |
| --- | --- |
| Correctness | No overlapping periods, no half-applied changes, and no stale address after a successful write. Single-employee reads and writes behave linearizably: reads go to the leader in normal operation, and failover requires fencing and durable acknowledgement. |
| Latency | At normal peak, point lookup p95 ≤ 50 ms and p99 ≤ 150 ms. Ordinary writes p95 ≤ 200 ms, small corrections p95 ≤ 500 ms. Bulk imports run asynchronously in batches. |
| Availability and durability | 99.99% for reads and writes, which needs load tests and multi-AZ drills rather than being a property of one database. RPO 0 within a region through synchronous durable replicas. Regional disaster: RPO ≤ 5 min and RTO ≤ 60 min from asynchronous backups and logs. Without a safe replication quorum the service rejects writes and strong reads rather than return a wrong fact. |
| Privacy | A home address is PII. Access is authorized by employee, role, and purpose, encrypted in transit and at rest, and audited for both changes and reads. Logs, events, and metrics never carry a full address. Retention, deletion, and compliance exceptions are set with legal; an immutable audit does not mean keeping PII forever. |
| Scalability | Read-heavy and partitioned by `employee_id`. Write contention stays inside one person's timeline and never becomes a global lock. Watch tail latency, database saturation, replication health, and unusually long timelines. |

</div>

## 2. Capacity estimation

These numbers are assumptions chosen to put pressure on the design, not real HR traffic. A typical internal HR system needs far less read QPS. If the scale turns out smaller, keep the schema and drop the cache and sharding.

### Traffic

<div class="table-scroll" role="region" aria-label="Traffic estimates" tabindex="0">

| Quantity | Assumption | Result |
| --- | --- | --- |
| Timeline size | 10M employees × 10 periods on average | ~100M periods |
| Reads | 5,000 QPS average, 50,000 QPS peak (many dependent services) | ~432M reads/day |
| Peak read mix | 95% point lookups, 5% timeline pages of ~10 rows | 47.5k point lookups/s + 2.5k timeline requests/s ≈ 72.5k result rows/s |
| Peak point response volume | 0.5 KB per point response | ~24 MB/s before protocol overhead |
| Writes | 0.1% of employees change an address per day | 10k operations/day ≈ 0.12/s, with imports bursting to 100 ops/s |

</div>

API write QPS understates the database work. One correction can read and rewrite `k` old periods and produce left and right fragments, so write cost is measured in rows touched, not requests.

### Storage

<div class="table-scroll" role="region" aria-label="Storage estimates" tabindex="0">

| Data | Estimate |
| --- | --- |
| `address_periods` | 300–500 B logical per row × 100M ≈ 30–50 GB. Reserve 2–3× for heap and page overhead, the B-tree, the GiST index, and MVCC bloat: roughly 60–150 GB per copy, verified later with `pg_total_relation_size` on a sample. |
| Growth | If each write nets one new period, about 3.65M new periods per year. |
| `employee_address_state` | 10M × ~100 B ≈ 1 GB logical, plus index and page overhead. |
| Change audit | 10k changes/day × 365 × 2–4 KB ≈ 7–15 GB/year, or about 51–102 GB over 7 years of retention. Heavy correction activity amplifies this. |
| Idempotency records | 90 days of retention ≈ 900k rows. |
| Outbox | 7 days after publish ≈ 70k rows, plus any backlog during an outage. |
| Access audit | 432M reads/day × ~100 B of metadata ≈ 43 GB/day. |

</div>

The last row is the one people miss. Recording who read which address is a much larger stream than the addresses themselves. It goes to a separate append-only pipeline that is partitioned, compressed, and retained by compliance rules. It never goes into the per-employee timeline tables.

### What the numbers say

A few hundred gigabytes per copy is comfortably inside one relational cluster. The hard parts are the 50k QPS peak of strong reads, hot employees, and correctness, not raw storage. The plan is to load test a single PostgreSQL cluster first and shard by `employee_id` only when CPU, I/O, connections, or p99 cross a red line. With 16 logical shards the uniform peak is about 3,125 reads/s per shard. That is not a throughput promise: skew, bursts, and degraded-mode headroom still need tests, and physical nodes can be decoupled from logical shards. Replicas, WAL, and backups are sized separately.

## 3. High-level architecture

The architecture has one synchronous path and one asynchronous path. Every read and write that a client waits for goes from the service to a single per-employee shard on the PostgreSQL leader. Everything that can lag, such as notifying HR systems or cleaning up cache entries, happens after commit through an outbox.

<figure>
  <div role="region" aria-label="High-level employee address history architecture" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/employee-address-history/architecture-en.svg" width="1000" height="848" loading="lazy" decoding="async" style="min-width: 760px;" alt="HR, employee, and admin clients call a stateless Address History Service with auth, query, and mutation modules. The service reads and writes a PostgreSQL leader whose logical shard holds employee_address_state, address_periods, address_outbox, address_change_log, and address_idempotency, optionally consults a Redis cache keyed by timeline version, and replicates synchronously to standbys in other zones. A separate access audit pipeline records reads. After commit, a relay worker publishes outbox rows to Kafka, which feeds HR downstream systems and cache cleanup." /></a>
  </div>
  <figcaption>Figure 1. Solid arrows are the synchronous main path. The dashed violet arrow is an optional cache that is always checked against the leader's version. Dashed orange arrows run after commit and never sit on a client's critical path.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility |
| --- | --- |
| Address History Service | Stateless. Routes by `employee_id`, authenticates callers, and enforces data permissions. Runs point and timeline queries. On writes it owns the business modes, idempotency, row locking, and the interval-splitting algorithm. One service is enough; there is no reason to split read and write microservices yet. |
| PostgreSQL leader | The only source of truth. For each employee, the state row, periods, idempotency records, audit, and outbox live on the same physical shard, so a change is one local transaction. Each shard replicates synchronously to another AZ. Only the leader, or a replica that meets the strong-read conditions, serves strong reads. |
| Redis (not required for the MVP) | Caches complete timelines keyed by employee and version, never "the address on some day". Strong reads hit the database by default; the version-checked cache from section 6 is added for hot employees only. Losing Redis does not affect correctness. |
| Relay worker and Kafka/MQ | Read committed outbox rows and publish change notifications. The client's response never waits for Kafka. The queue is not on the query or correction path, so downstream lag never makes core data stale. |
| Access audit pipeline | The service emits read records to a separate security log stream, omitted from the core data flow. If policy says a sensitive read must be durably audited before it returns, the log write needs durable acknowledgement, its throughput and availability join the SLO, and the read fails closed when the log is down. |

</div>

What stays off the diagram is deliberate: gateways, KMS, load balancers, and monitoring exist, but they do not change any decision in this design.

## 4. Data model, storage choice, and consistency

### Choosing the database

The primary read is an ordered lookup on one key, `employee_id` plus time, which any B-tree handles. The deciding factor is the write. A correction is not a key-value put. It splits, deletes, and inserts several rows for one employee, bumps a version with compare-and-set semantics, and writes an audit record and an idempotency record, and all of that must succeed or fail together.

<div class="table-scroll" role="region" aria-label="Database options" tabindex="0">

| Option | Fit | Cost |
| --- | --- | --- |
| PostgreSQL (chosen) | Local transactions, row locks, and a GiST exclusion constraint enforce both the algorithm and the database-level invariant. 100M rows and a low write rate make a relational design comfortable. | Read scaling on the leader, index maintenance, WAL, and VACUUM. Needs sharding or read optimization as load grows. |
| MySQL / InnoDB | The same composite B-tree and per-employee lock deliver the query and the atomic update. A mature team can pick it. | No range exclusion constraint. Overlap checks rely entirely on every writer following the same lock protocol, and locking existing periods does not protect an empty range. An import tool or background job that skips the protocol can create overlaps, so write entry points need stricter control, tests, and periodic scans. |
| DynamoDB | `employee_id` as partition key and `valid_from` as sort key; a descending Query with Limit 1 finds the predecessor. A pre-created state item with a conditional version update plus `TransactWriteItems` writes a bounded set of fragments and logs atomically. Read throughput scales easily with no leader to manage. | Multi-row corrections hit transaction item-count and size limits. Non-overlap depends on every writer honoring the version protocol, with no database range constraint. Large historical imports need their own atomicity design. Storing the whole timeline in one item with version CAS works only while timelines stay small, and item size, read and write amplification, and hot keys accumulate. |
| Distributed SQL | Worth it when high write throughput and multi-region strong consistency already exist as requirements. Automatic distribution and cross-partition transactions remove manual sharding. | Consensus latency on every write, more complex operations, higher cost. Not every product supports PostgreSQL exclusion constraints, so verify per product and still serialize writes per employee. Not needed here. |

</div>

The main query needs no cross-employee joins and no full-text search. What it needs is a multi-row transaction per employee plus a non-overlap invariant. So the design starts on PostgreSQL and shards by hashed `employee_id` when one cluster is not enough. Adding OpenSearch, Cassandra, or a graph database here would add operational weight without solving anything.

### Timeline tables

Each employee has exactly one `employee_address_state` row and any number of `address_periods`. The state row is created when the employee enters the system, so even an employee with no periods has a stable row to lock. History is not physically deleted when someone leaves the company. This is the core PostgreSQL schema, simplified; production adds foreign keys, permissions, and column-level policies.

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE employee_address_state (
  employee_id BIGINT PRIMARY KEY,
  timeline_version BIGINT NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE address_periods (
  employee_id BIGINT NOT NULL REFERENCES
    employee_address_state(employee_id),
  period_id UUID NOT NULL,
  valid_from TIMESTAMPTZ NOT NULL,
  valid_to TIMESTAMPTZ NULL,
  address JSONB NOT NULL, -- validated structure
  source TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (employee_id, period_id),
  UNIQUE (employee_id, valid_from),
  CHECK (isfinite(valid_from)),
  CHECK (valid_to IS NULL OR
    (isfinite(valid_to) AND valid_to > valid_from)),
  EXCLUDE USING gist (
    employee_id WITH =,
    tstzrange(valid_from, valid_to, '[)') WITH &&
  )
);
```

`address` is JSONB with a fixed shape: `line1`, optional `line2`, `city`, optional `region`, `postal_code` validated per country, and `country_code` as an ISO code. There is no requirement to search or aggregate by city, so structured JSON absorbs international differences in address fields. The service validates the schema and limits lengths. If database-level field constraints or regional indexes become necessary, switch to columns. PII size and the encryption approach are validated separately.

`period_id` is an internal identifier. Splitting a period produces new IDs; fragments do not promise to inherit the old ID. The audit record links old and new rows.

### Two indexes, two jobs

- **Index 1, the read path.** `UNIQUE (employee_id, valid_from)` creates a B-tree and also rejects two periods with the same start. PostgreSQL scans a B-tree backwards, so a separate `DESC` index would be a duplicate. With `LIMIT 1` it finds the predecessor of any instant.
- **Index 2, correctness and the write path.** The `EXCLUDE USING gist` constraint rejects a row whenever `employee_id` is equal and the two ranges intersect. A `NULL` upper bound is unbounded, and half-open ranges let adjacent periods touch without overlapping. The GiST index behind the constraint also serves the overlap queries in sections 7 and 8, so no separate `(employee_id, valid_to)` index is needed.

`btree_gist` is what lets a plain equality on `employee_id` share one GiST index with the range operator `&&`.

### Idempotency, audit, and outbox tables

Three more tables live on the same shard. Primary keys and unique columns double as indexes, and the types are conceptual shorthand.

```sql
address_idempotency(
  employee_id BIGINT, idempotency_key TEXT,
  request_hash TEXT, actor_id TEXT,
  response_status INT, response_json JSONB,
  created_at TIMESTAMPTZ, expires_at TIMESTAMPTZ,
  PRIMARY KEY(employee_id, idempotency_key)
)

address_change_log(
  employee_id BIGINT, timeline_version BIGINT,
  action TEXT, actor_id TEXT, reason TEXT,
  idempotency_key TEXT, recorded_at TIMESTAMPTZ,
  before_periods JSONB, after_periods JSONB,
  PRIMARY KEY(employee_id, timeline_version)
)

address_outbox(
  employee_id BIGINT, timeline_version BIGINT,
  event_id UUID, event_type TEXT,
  created_at TIMESTAMPTZ, published_at TIMESTAMPTZ,
  next_attempt_at TIMESTAMPTZ, lease_until TIMESTAMPTZ,
  lease_token UUID, attempts INT,
  PRIMARY KEY(employee_id, timeline_version),
  UNIQUE(event_id)
)
-- relay index (partial index)
CREATE INDEX outbox_pending
ON address_outbox(next_attempt_at, event_id)
WHERE published_at IS NULL;
```

- **Audit.** `address_change_log` stores the complete old and new period records the change touched, including `period_id`, valid times, address, and source, rather than a line that says "update succeeded". `actor_id` comes from the authenticated identity, and `reason` is mandatory for corrections. `recorded_at` is the time inside the transaction and does not pretend to be the exact commit timestamp. Only restricted roles can read the audit, and its retention and deletion rules are explicit.
- **Idempotency.** `response_json` holds the version, the change and event IDs, and the created period IDs, not a full address. `expires_at` drives background cleanup through a secondary index and small batched deletes.
- **Outbox.** It is pending-delivery state, kept separate from the immutable audit, and it carries no address PII. The partial index `outbox_pending` covers only unpublished rows, so it stays small no matter how much history accumulates.

### Isolation and strong reads

**Write isolation.** `READ COMMITTED` plus a per-employee lock on the state row (`SELECT ... FOR UPDATE`) is sufficient, on one condition: every write entry point, including imports and repair jobs, takes the same lock first, then checks idempotency and version, then reads and modifies periods. The exclusion constraint is the backstop. A plain read runs as one statement and gets one snapshot. A read that spans several statements and must match a version uses a short read-only `REPEATABLE READ` transaction. Running every write under `SERIALIZABLE` would add retries and would still not replace the business version check.

**Strong reads.** Reads go to the leader by default. Neither an asynchronous replica nor Redis can return data that was just written. Strong consistency here means a committed single-employee version. It does not promise an atomic snapshot across employees. Failover must guarantee that acknowledged writes survive and that split-brain cannot happen; "read from the primary" alone does not earn the word "strong".

### Version-keyed cache

The Redis key is `addr:timeline:{employee_id}:v{timeline_version}`, and the value is the sorted period array from one database snapshot, capped at around 200 periods; longer timelines are not cached whole. TTL is 5–15 minutes with jitter. The value can encode absences and gaps, so there is no need for day buckets.

A strong read first reads `timeline_version` from the leader and then fetches that exact key. On a miss it reads version and periods from one consistent snapshot and writes the cache under the version it actually read. It never reads an unchecked "latest" key. The version read still hits the database, so this cache mainly helps hot employees with long or complicated histories, and it should only be added when hit rate and cost data justify it.

### Sharding

Route by `hash(employee_id)` to a fixed logical shard so that every table for one employee, and every unique and exclusion constraint, lives in one database instance. Sharding by `valid_from` would turn every per-employee query into a fan-out, make corrections cross partitions, and make the constraints impossible to enforce across physical shards. Audit data can move to cold archival storage later, but online audit and outbox rows still commit inside the shard.

## 5. External API

The API covers client-to-system calls only; internal worker RPCs are not part of the contract. HTTP bodies use ISO 8601 for every time.

### Authorization and existence

Every endpoint authenticates the caller and checks employee-level access. The responses must not let an unauthorized caller learn whether an employee exists, so a caller without access to an employee gets the same answer whether or not that employee exists, and the distinction between 403 and 404 is only made for callers who are allowed to know.

Read responses return the actual `timelineVersion`. Write requests use `If-Match` as a precondition on that employee's timeline version. That version is deliberately not used as the HTTP strong `ETag` for a point lookup without `at`: time moving forward can change which address is current without any new version, for example when a scheduled move takes effect.

### Reads

```http
GET /v1/employees/{eid}/address?at=2020-01-01T00:00:00Z

200 { employeeId, at, timelineVersion: 7,
      period: { periodId, validFrom, validTo, address } }
200 { employeeId, at, timelineVersion: 7, period: null }
404  employee unknown (for authorized caller)
```

When `at` is omitted the server resolves "now" exactly once. A known employee with no address at `at` gets `200` with `period: null`, which is different from an employee that does not exist. A client that wants to write echoes the version back as `If-Match: "7"`. HTTP caching and conditional GETs follow their own semantics, independent of that precondition.

```http
GET /v1/employees/{eid}/addresses?from=&to=&limit=50&cursor=

200 { timelineVersion: 7, periods: [...], nextCursor: "..." }
```

`from` and `to` are optional and describe a window `[from, to)`. The response contains every complete period that intersects the window, without trimming it to the window. The maximum page size is 100. The cursor is opaque and bound to the employee, the filters, the version, and the last `valid_from`; a client cannot edit it.

### One write endpoint, three modes

```http
POST /v1/employees/{eid}/address-changes
Idempotency-Key: 0d7c...  (required)
If-Match: "7"            (required; first version is 0)

{
  "mode": "RECORD_MOVE" | "INSERT" | "CORRECT",
  "validFrom": "2020-01-01T00:00:00Z",
  "validTo": null,
  "address": {"line1":"...","city":"Seattle",
              "region":"WA","country_code":"US"},
  "reason": "historical correction"
}

200 { timelineVersion: 8, changeId: "event UUID",
      createdPeriodIds: [...] }
```

- **`RECORD_MOVE`** accepts only an open end (`validTo = null`). With no history it creates the first period. With history it only allows a start after the last open period's start, and it closes that period. If a future move is already scheduled, the last period is not open, or the new start is earlier than the last start, it changes nothing and returns 409, pointing the caller to `INSERT` or `CORRECT`. An ordinary move can never wipe out a scheduled future period by accident.
- **`INSERT`** strictly inserts `[a, b)`, open end allowed, and returns 409 on any overlap. It is for uncontroversial backfills that fill a gap.
- **`CORRECT`** replaces the facts inside an explicit cover range `[a, b)`, splitting as needed. `b = null` deliberately overwrites everything from `a` into the future and needs explicit confirmation. Only authorized admins can use it, and `reason` is required.

<div class="table-scroll" role="region" aria-label="Write status codes" tabindex="0">

| Status | Meaning |
| --- | --- |
| 200 | Applied, or a replay of the same request that already succeeded. A replay returns the original 200 even if the timeline has moved on since. |
| 400 | Invalid time range or address. |
| 403 | Caller is not authorized for this employee or mode. |
| 404 | Unknown employee, for a caller allowed to know. |
| 409 | Interval conflict for the chosen mode, or the same idempotency key with a different request. |
| 412 | `If-Match` is older than the current version. Re-read the timeline and submit a new, explicit request. |
| 428 | `If-Match` is missing. |
| 429 | Quota or hot-employee protection. |
| 503 | The service cannot guarantee a correct result right now. Retry with the same key. |

</div>

### P1 and P2 reads

- `GET /v1/employees/{eid}/address-changes?beforeVersion=&limit=50` lets authorized auditors page through changes, newest first, with keyset pagination.
- `GET /v1/employees/{eid}/address?at=...&asOfVersion=5` is the P2 extension: what the system believed was in effect at `at`, as of historical version 5. A deployment without that capability returns an explicit "feature not supported" error. It never ignores the parameter and quietly returns today's answer.

## 6. P0.1 Point-in-time lookup

There is no need to scan the whole history. For an instant `t`, take the period with the largest `valid_from ≤ t`, the predecessor. If its `valid_to` has already passed, there is no address at `t`. The proof is one line: if an earlier period also contained `t`, it would overlap the predecessor and violate I1. The final check matters because gaps are allowed.

The flow is authenticate and authorize, route by `employee_id`, resolve `t`, read the state row and the single candidate from the leader, check the right edge, and return the address or unknown together with the `timeline_version` from the same snapshot.

```sql
SELECT s.timeline_version, p.period_id, p.valid_from,
       p.valid_to, p.address
FROM employee_address_state s
LEFT JOIN LATERAL (
  SELECT period_id, valid_from, valid_to, address
  FROM address_periods
  WHERE employee_id = s.employee_id AND valid_from <= :t
  ORDER BY valid_from DESC
  LIMIT 1
) p ON (p.valid_to IS NULL OR :t < p.valid_to)
WHERE s.employee_id = :eid;
```

No row from `s` means the employee is unknown. A row with `p.period_id IS NULL` means a known employee with no address at `t`. The B-tree on `(employee_id, valid_from)` is walked backwards to one candidate, which is usually an O(log N) index descent plus an O(1) check. That is not a promise of zero heap fetches, I/O, or MVCC visibility work, so confirm the plan with `EXPLAIN ANALYZE` on real statistics and skew.

Do not move the `valid_to` condition into the ordered `LIMIT 1` subquery. The result would still be correct, but when `t` falls in a gap the database would walk backwards through many older rows that fail the filter before giving up. Keeping the right-edge test outside the `LIMIT` caps the work at one row.

<figure>
  <div role="region" aria-label="Half-open valid-time periods and the predecessor lookup" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/valid-time-lookup-en.svg" title="Open full-size diagram"><img src="/images/system-design/employee-address-history/valid-time-lookup-en.svg" width="1000" height="760" loading="lazy" decoding="async" style="min-width: 760px;" alt="One employee's timeline: Austin from 2010 to 2014, a gap until 2016, Minneapolis from 2016 to 2020, Seattle from 2020 to 2030, and a scheduled move to Denver from 2030 with no upper bound. Query 2009 has no predecessor and returns null. Query 2015 finds Austin, fails the right-edge check, and returns null because gaps are never filled. Query 2020 returns Seattle because the boundary belongs to the later period. Query 2026 returns Seattle because Denver has not started. Query 2031 returns Denver." /></a>
  </div>
  <figcaption>Figure 2. The predecessor is the largest start at or before t. The right-edge check turns a gap into an explicit null instead of the nearest older address, and an open end (Denver) is still excluded until its start.</figcaption>
</figure>

### Edge cases that catch people

- At `t = 2020`, the instant a move takes effect, only the new address comes back.
- Inside a gap the answer is `null`. Filling it with the most recent older address is a correctness bug, not a convenience.
- `valid_to = NULL` is an open upper bound, not "now". `valid_from` is what excludes a period that has not started yet.
- "Current address" is the same as-of query at `now`. Looking for the row with `valid_to IS NULL` is wrong, because that row may only take effect in the future.

### The cached path, for hot employees only

Read `s.timeline_version = v` from the leader, fetch `addr:timeline:{eid}:v{v}`, binary-search the sorted array for the predecessor, and apply the same right-edge test. On a miss, read state and periods inside one read-only `REPEATABLE READ` transaction and cache the snapshot under the version that snapshot actually had.

Every cached value matches a version that was committed when it was built. If a write commits after the version read, the read linearizes at the moment it read the older version. A read that starts after the write sees the new version, so it can never hit the old key even if nobody has deleted it yet. Figure 4 in section 11 walks through this sequence.

### Failure modes

- **Replica lag.** Strong reads never go to an asynchronous replica.
- **Stale cache, Redis timeouts, or lost invalidation events.** The version check plus TTL makes them harmless. If Redis is down, fall back to the leader with rate limiting so the fallback does not become a stampede.
- **A key that is too coarse.** A key like `(employee_id, day)` returns the wrong address when the timeline changes twice in one day, which is why the key is the version.
- **Database timeouts.** Retry within a bound with jitter, then return 429 or 503. Never pass off an old result as a strong read.

### Scaling

The single-node costs are B-tree pages and heap I/O, connection count, and repeated reads of hot employees. Prepared statements, connection pooling, good indexes, and keeping hot pages in memory come first, then horizontal shards by employee. Hot employees can use the versioned timeline cache with single-flight coalescing of misses for the same version, but the version read stays on the leader.

To actually offload strong reads, use linearizable read replicas with a read barrier or a consistent distributed SQL store, not a TTL cache. If an NFR degradation is acceptable, clients must opt in to an explicit eventual read that is distinct from the default strong-read contract.

## 7. P0.2 Recording a move or inserting a period

A normal move is an append, and a backfill is a strict insert. Neither one is allowed to become an arbitrary overwrite. Every command takes the state row lock and checks the version before reading or touching periods.

The flow is: open a transaction, lock `employee_address_state`, check idempotency and `If-Match` (section 9), then read the period with the latest start. That is not "the address at the current time".

```sql
SELECT period_id, valid_from, valid_to
FROM address_periods
WHERE employee_id = :eid
ORDER BY valid_from DESC LIMIT 1;
```

**`RECORD_MOVE`.** With no rows, insert `[a, NULL)`. Otherwise require the last period to have `valid_to = NULL` and `a > last.valid_from`, run `UPDATE address_periods SET valid_to = :a WHERE employee_id = :eid AND period_id = :last_id`, then insert the new `[a, NULL)`. Both statements commit together with the version bump, audit, idempotency record, and outbox row.

**`INSERT`.** Check for conflicts with the overlap query below, which section 8 reuses, and insert only if nothing overlaps. The exclusion constraint is the final database check.

```sql
SELECT period_id, valid_from, valid_to, address, source
FROM address_periods
WHERE employee_id = :eid
  AND tstzrange(valid_from, valid_to, '[)') &&
      tstzrange(CAST(:a AS TIMESTAMPTZ),
                CAST(:b AS TIMESTAMPTZ), '[)');
```

Example: the old timeline is `[2015, +∞)` A, and a move to B is recorded for 2020. The result is `[2015, 2020)` A plus `[2020, +∞)` B. A lookup in 2019 returns A, and one in 2020 returns B. A future move works the same way; reading today still returns A.

### Pitfalls

- If the open period is a scheduled `[2030, +∞)`, recording today's move must not quietly rewrite that plan. It returns a conflict, and an admin issues an explicit `CORRECT`.
- For `INSERT`, adjacent boundaries are legal and overlaps are not.
- Calls to external services such as address standardization must never run while holding the database row lock. Validate first, then enter a short transaction.

### Failure modes

- **The `UPDATE` succeeds and the `INSERT` times out, or the process crashes.** The whole transaction rolls back. Nobody ever observes an intermediate "no address" state.
- **Two concurrent first inserts into an empty timeline.** The stable state row serializes them. Locking `address_periods` would lock zero rows and protect nothing. The waiter wakes up, re-checks the version, and gets 412 or proceeds.
- **Constraint violations** map to 409 and roll back. Transient errors are retried with the original idempotency key.

### Scaling

Writes to one employee almost never run concurrently, and the row lock only blocks that employee, so different employees proceed in parallel. Keep transactions short and set a lock timeout. Repeated edits to the same person get a per-employee quota. Long-running imports are batched by employee and never hold a lock across several employees while waiting on the network.

## 8. P0.3 Historical correction

A correction subtracts the cover range from every old period that intersects it, then inserts the new period. It runs once, atomically, under the employee lock. It may fill missing parts inside the cover range, but it never fills gaps outside it.

The flow: validate the mode, permission, and mandatory `reason`; lock the state row and check idempotency and version; fetch every overlapping period (`k` rows) with the GiST overlap query from section 7; compute the fragments; delete every overlapping row; insert the left and right fragments and the new period; bump `timeline_version`; write the audit before and after images, the idempotency result, and the outbox row; commit.

```text
new interval = [a, b)     -- b may be infinity
for each overlapping old [s, e):
    if s < a:
        retain [s, a) with old address/source
    if b is finite and (e is infinity or e > b):
        retain [b, e) with old address/source
    delete old row
insert all retained fragments
insert [a, b) with new address/source
```

The implementation deletes every overlapping row first and only then inserts the fragments and the new period. Inserting a fragment before its parent row is deleted would trip the exclusion constraint, which is checked immediately on each statement. Deletes and inserts share one transaction, so no other transaction ever sees the moment in between. Every fragment keeps the original address and source and gets a new `period_id` and `created_at`. The audit before and after images record the lineage. Merging adjacent periods with the same address can run later as an optional background job, but it is not needed for correctness and must not discard source information.

```text
Before:   [2010----------------2020) A
Correct:        [2015---2017) B
After:    [2010-2015) A [2015-2017) B [2017-2020) A

Before:   [2010-2014) A   gap   [2016----+inf) C
Correct:       [2013-----------2018) B
After:    [2010-2013) A [2013-2018) B [2018-+inf) C
```

The first example keeps both sides of one period. The second covers several old periods and a gap between them. Check the boundaries at 2013 and 2018: each returns exactly one address. The 2015 instant that used to sit in the gap is now explicitly B, and every unknown instant outside this correction stays unknown. If `b` is `NULL` there is no right fragment, and the correction overwrites any scheduled future addresses after `a`, which is why it needs explicit user intent.

<figure>
  <div role="region" aria-label="Historical correction: interval splitting inside one transaction" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/correction-split-en.svg" title="Open full-size diagram"><img src="/images/system-design/employee-address-history/correction-split-en.svg" width="1000" height="1000" loading="lazy" decoding="async" style="min-width: 760px;" alt="A correction covering 2012 to 2018 with address B intersects periods A, D, and C. A keeps a left residual from 2011 to 2012, D is swallowed, the gap from 2015 to 2016 inside the cover becomes B, C keeps a right residual from 2018 with no upper bound, and the gap from 2009 to 2011 outside the cover stays unknown. Below, eight transaction steps: lock the state row, check idempotency, check If-Match, run the GiST overlap query, delete and insert, bump timeline_version to 8, write audit, idempotency and outbox rows, and commit under the exclusion constraint. Side outcomes show 409 for a reused key, 412 for a stale If-Match, and rollback on crash." /></a>
  </div>
  <figcaption>Figure 3. Top: subtracting [a, b) leaves at most one fragment on each side, swallows everything inside, and leaves gaps outside the cover alone. Bottom: the whole edit is one transaction under the state row lock, and the exclusion constraint is checked before commit.</figcaption>
</figure>

### Pitfall 1: locking rows that do not exist

An overlap query, or `SELECT ... FOR UPDATE` on existing periods, cannot lock a range that has no rows in it. Two transactions can both see "no overlap" and both insert. Locking the state row first turns each employee into one transactional aggregate. The exclusion constraint catches writers that bypass the protocol, but it cannot decide how to split, and it cannot stop an admin from overwriting history based on a stale view.

### Pitfall 2: last writer wins is not a conflict policy

Locks solve the physical race; `If-Match` solves conflicting intent. Admins A and B both see version 7. A commits version 8. B then acquires the lock and gets a clear 412 instead of silently overwriting A's change. B re-reads version 8, decides, and submits again with a new idempotency key and the new version.

### Pitfall 3: subtracting a millisecond

Do not fake continuity by setting `valid_to` to one millisecond before the next start. Precision, microseconds, and time zones all break that trick. Use half-open boundaries directly. Treat an unbounded end as infinity in application code rather than comparing against `NULL`. Convert dates around DST changes in an explicitly specified time zone; the server never silently converts a local day.

### Failure modes

- **A crash or constraint conflict midway** rolls back atomically.
- **A deadlock or a killed connection** ends the transaction and releases the lock. Retry within bounds by error class, keeping the same key.
- **A correction over the wrong range** is caught by 412, the mandatory reason, the audit of the original periods, authorization, and a preview in the UI. Undoing it is another correction. Deleting audit rows is never the fix.
- **Drift.** Scan periodically for overlapping or invalid periods and for gaps between state versions and the audit trail. Never auto-fill a gap with the nearest record.

### Scaling

The GiST index bounds the work to the overlap set, and the cost grows with `k`, the number of affected periods, plus index descent and per-row index writes. Because periods do not overlap, the cover's left and right edges produce at most one non-empty fragment each and everything else is fully covered, but the worst case still deletes `k` rows.

Cap the overlap set for a synchronous operation, for example at 1,000 periods tuned by load tests. Reject larger requests and route them to a controlled maintenance job. That job must keep single-employee atomicity, for example by running one large transaction off-peak. It cannot split one replacement into several partial commits that readers can see. If one employee's history grows huge, move to the P2 version model or a new visibility pointer; splitting an employee across shards is not the answer. A normal employee has about ten periods, so this is rarely a bottleneck. Watch `k`, lock waits, GiST and heap bloat, and WAL volume as it grows.

## 9. P0.4 Idempotency, concurrency, and partial failure

Idempotency means one operation produces one business effect, which a unique `period_id` alone does not guarantee. The mutation, the version, the original response, the audit, and the pending event must commit in the same database transaction. An HTTP timeout says nothing about whether that transaction committed.

```sql
BEGIN;
SELECT timeline_version FROM employee_address_state
WHERE employee_id=:eid FOR UPDATE;
-- 1. lookup address_idempotency by (eid, key)
--    match hash + actor -> return recorded result
--    different request -> 409
-- 2. compare timeline_version with If-Match -> 412
-- 3. execute INSERT / MOVE / CORRECT
-- 4. update state SET timeline_version=v+1, updated_at=...;
-- 5. insert audit + outbox (each keyed by eid, v+1)
-- 6. insert idempotency with original response
COMMIT;
-- respond only after successful COMMIT
```

`request_hash` is a deterministic hash over everything that carries meaning: the mode, the normalized request body, the employee endpoint and actor, and `If-Match`. Authentication and authorization run first, so a different payload or a different actor under the same key can never replay someone else's response.

The replay check runs before the version check, and the order matters. Suppose the original request took version 7 to 8 and its response was lost. The client retries with `If-Match: 7` and the same key. Because the key lookup comes first, the client gets the original version 8 response instead of a misleading 412. A different key with a stale version still gets 412.

<div class="table-scroll" role="region" aria-label="Partial failure matrix" tabindex="0">

| Situation | Outcome |
| --- | --- |
| Failure before commit | None of the changes exist. Retry. |
| Commit succeeded, HTTP response lost | The retry hits the key and gets the original response. |
| Two identical requests arrive together | The state row lock serializes them; the second finds the idempotency record. |
| Database fails and the commit outcome is unknown | Return 503 and require a retry with the original key, which resolves after recovery by checking the idempotency table. |
| Address write and audit or outbox in separate transactions | Forbidden. One transaction removes the "address committed, no audit or event" state entirely. |

</div>

A detected duplicate never bumps the version again and never writes a second audit record or event. Replays are guaranteed for the 90-day idempotency window. After expiry the original response is no longer available, but the monotonic version means an old `If-Match` cannot re-apply a mutation that already succeeded. Clients must not retry an old request with a new key and a new version; that is a new operation.

**Scaling.** Each write reads one idempotency primary key, updates one state row, and writes one audit and one outbox row, all scaling with the employee shard. Clean up by `expires_at` in small batches so no large `DELETE` blocks the table, and archive audit periodically. Lock waits are local to one employee and usually far below the read load.

## 10. P1.1 Timeline queries and stable pagination

Page newest first with keyset pagination on `valid_from` in the B-tree, never `OFFSET`, which scans more rows the deeper a client goes. A correction can land between two page requests and cause duplicates or gaps, so the cursor carries `timeline_version`.

The flow reads `state.timeline_version` inside a read-only `REPEATABLE READ` transaction. If a cursor exists and its version no longer matches, the service returns 412 and the client restarts, instead of quietly mixing old and new versions. Otherwise:

```sql
SELECT period_id, valid_from, valid_to, address
FROM address_periods
WHERE employee_id = :eid
  AND (:cursor_from IS NULL OR valid_from < :cursor_from)
  AND (:to IS NULL OR valid_from < :to)
  AND (:from IS NULL OR valid_to IS NULL OR valid_to > :from)
ORDER BY valid_from DESC
LIMIT :limit_plus_1;
```

- The window predicate is an intersection test against `[from, to)`.
- `valid_from` is unique per employee, so the next page starts below the last `valid_from`, and fetching `limit + 1` rows reveals whether there is another page.
- In production the service generates fixed SQL variants depending on which parameters are present, because optional `OR` conditions mislead the planner.
- For a long timeline and a narrow window, first find the predecessor of `from` as in section 6, then scan only starts inside the window and include the predecessor if it really covers `from`. Alternatively use the existing GiST overlap index and sort. Do not build an index for every rare combination.

**Pitfalls and failures.** A cursor is signed and cannot be reused across employees or filters. A concurrent change triggers the version check and a restart; the design neither holds a long transaction nor promises a cross-page snapshot. If a client truly needs a fixed historical snapshot while writes continue, the P2 version table serves it, not a long-lived database transaction. Read failures return retry or rate-limit responses.

**Scaling.** Page size and per-employee history are bounded. Long histories and full exports become asynchronous jobs. Hot employees use the versioned timeline cache, and high QPS is handled by shard routing. P1 queries get their own concurrency quota so they cannot starve P0 lookups of connections and I/O.

## 11. P1.2 Audit and change notification

Audit is persisted synchronously in the write transaction. Notification is asynchronous. The message queue does not need exactly-once delivery; what matters is that downstream state converges correctly and that retries never produce duplicate side effects.

When a write commits, `address_change_log(eid, version)` and `address_outbox(eid, version, event_id)` already exist. A relay worker finds due rows through the pending index. In a short transaction it runs `SELECT ... FOR UPDATE SKIP LOCKED`, writes its own lease and token, and commits. It then publishes to Kafka with `employee_id` as the partition key. After the broker acknowledges, it sets `published_at` only where the `lease_token` is still its own. On failure or lease expiry the row is retried with backoff. Several relay workers can claim in parallel.

```text
Event:
{eventId, employeeId, timelineVersion, eventType}
-- no address details / PII payload
```

The event carries no address details and no PII. Auditors read changes newest first by version:

```sql
SELECT timeline_version, action, actor_id, reason,
       recorded_at, before_periods, after_periods
FROM address_change_log
WHERE employee_id=:eid AND timeline_version < :before_v
ORDER BY timeline_version DESC LIMIT :limit;
```

The first page omits the `before_v` predicate. The before and after columns are a diff of the changed periods, not a full snapshot. Historical versions can be reconstructed by walking backwards from the current state, but that is not suitable for high-QPS system-time queries; P2 adds a dedicated version table for that.

<figure>
  <div role="region" aria-label="Version-keyed cache reads and the outbox relay" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/cache-and-outbox-en.svg" title="Open full-size diagram"><img src="/images/system-design/employee-address-history/cache-and-outbox-en.svg" width="1000" height="930" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: after an admin commits version 8, a client's read goes to the service, which reads timeline_version 8 from the PostgreSQL leader, misses on the Redis key for version 8, reads a repeatable-read snapshot of version and periods, fills the version 8 key with a 5 to 15 minute TTL, and returns the period with version 8. The stale version 7 key is never read and a latest key is not allowed. Bottom: a relay worker claims a pending outbox row with SKIP LOCKED and a lease token, publishes to Kafka keyed by employee_id, receives the broker ack, and marks the row published only if it still holds the lease. Kafka feeds HR downstream systems that deduplicate by eventId and a cache cleanup consumer. Failure cases: a crash after the ack republishes the same eventId, a stale worker's mark updates zero rows, a poison event goes to a DLQ, and a Kafka outage only grows the backlog." /></a>
  </div>
  <figcaption>Figure 4. Top: the leader chooses the version and Redis only answers for that exact version, so a stale entry can exist but can never be read. Bottom: the outbox relay delivers at least once, the lease token stops a stale worker from marking someone else's claim, and consumers deduplicate by eventId.</figcaption>
</figure>

### Why at-least-once, and what consumers must do

If the publish succeeds and the worker dies before marking the row, the event will be sent again. Marking before publishing would lose events instead. The design picks at-least-once. `eventId` is fixed forever for one committed mutation, and consumers deduplicate by `eventId` inside their own transaction, or apply idempotent per-version updates to a materialized view.

The Kafka key only orders messages after they reach a partition. Multiple relays and retries do not guarantee publication in database version order. A consumer that only needs the latest state treats the event as a hint: it re-reads the complete current timeline from the service with a strong read, verifying the version across pages, and atomically applies the snapshot only if it is newer than its local version. A late event never overwrites a newer version. A consumer that must process every version detects gaps, buffers, and fills the missing versions from the audit or replay endpoint.

### Failure modes

- **Kafka is down.** Address changes still succeed and the outbox grows. Alert on backlog age, disk, and retry counts, and throttle non-critical imports once the backlog passes a safe threshold.
- **Lost broker ack, or two workers racing for one lease.** The same `eventId` is published again. The lease token stops an expired worker from marking another worker's claim, and consumers deduplicate.
- **A poison event** goes to a DLQ with an alert, gets fixed manually or automatically, and is replayed. It is never counted as delivered.
- **Audit insert fails.** The whole business transaction rolls back.
- **A consumer falls far behind.** Rebuild from current state or fill from the version log. Do not rely on Kafka's limited retention as a permanent history.

### Scaling

At 0.12 writes/s on average, the outbox and event stream are not a bottleneck in normal operation. Historical import peaks and broker outages need capacity and catch-up planning: relay in parallel per shard, partition by employee key, and publish in batches. Raw audit is readable only with the right permissions, and cold archival or compliance deletion cannot bypass audit policy. A cache-cleanup consumer can delete old version keys on a best-effort basis; strong reads never depend on it being timely.

## 12. P2.1 Bitemporal extension

Valid time says when an address was true. System version says in which revision the system came to know it. The current `address_periods` table plus `updated_at` cannot reconstruct what the system believed earlier, because a correction deletes old periods. The audit log supports occasional forensics, but answering these questions efficiently needs both dimensions stored.

Example: at system version 7 the timeline holds `[2010, 2020)` A. Version 8 backfills `[2015, 2017)` B. A lookup at 2016 returns A as of version 7 and B as of version 8. Comparing `valid_from` with `recorded_at` is a category error and answers neither question.

<figure>
  <div role="region" aria-label="Bitemporal model: valid time by system version" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/bitemporal-en.svg" title="Open full-size diagram"><img src="/images/system-design/employee-address-history/bitemporal-en.svg" width="1000" height="800" loading="lazy" decoding="async" style="min-width: 760px;" alt="Two rows of valid-time bars. As of version 7 the employee lived at A from 2010 to 2020, so t equals 2016 returns A. As of version 8 the timeline is A from 2010 to 2015, B from 2015 to 2017, and A from 2017 to 2020, so t equals 2016 returns B. The address_period_versions table shows p1 with sys_from 3 and sys_to 8, and p2, p3, p4 with sys_from 8 and sys_to NULL. Notes explain that the P0.1 predecessor shortcut fails across versions and that wall-clock asKnownAt queries need a trusted commit-time to version map." /></a>
  </div>
  <figcaption>Figure 5. Each row is the valid-time timeline as one system version saw it. The same instant gives different answers, and both are correct for the version asked. Only rows touched by the correction get new system versions.</figcaption>
</figure>

The extension keeps `address_periods` as the fast table for current facts and adds `address_period_versions` on the same shard, updated in the same transaction. At rollout it is initialized from the verified current state. Earlier versions are explicitly unavailable unless the audit is migrated; the system cannot claim complete history it does not have.

```sql
address_period_versions(
  employee_id BIGINT, period_id UUID,
  valid_from TIMESTAMPTZ, valid_to TIMESTAMPTZ,
  address JSONB, source TEXT,
  sys_from_version BIGINT, sys_to_version BIGINT NULL,
  PRIMARY KEY(employee_id, period_id, sys_from_version)
)
-- closed/open system version range [sys_from, sys_to)
-- optional 2-dimensional exclusion on employee_id,
-- valid range && and int8range(system version) &&
-- index for typical point read:
-- (employee_id, valid_from DESC, sys_from_version DESC)
```

When a mutation moves the version from `v` to `v+1`, the active version rows for every deleted or modified period get `sys_to_version = v+1`. New or modified periods get rows with `sys_from_version = v+1` and `sys_to_version = NULL`. Untouched periods are not copied. When `RECORD_MOVE` truncates the old open period, the old version row is closed and a truncated version is opened. Version rows and the current projection commit together. I1 extends to: for one employee, at one system version and one valid instant, at most one row is in effect.

```sql
SELECT period_id, valid_from, valid_to, address
FROM address_period_versions
WHERE employee_id=:eid
  AND valid_from <= :t
  AND (valid_to IS NULL OR :t < valid_to)
  AND sys_from_version <= :v
  AND (sys_to_version IS NULL OR :v < sys_to_version)
ORDER BY valid_from DESC LIMIT 1;
```

First confirm that `v` is a known version inside the retention window. Old facts from different system versions can overlap in valid time, so the P0.1 shortcut of "find any predecessor, then check it" no longer works: at 2016 the largest `valid_from` across all versions belongs to a row that did not exist at version 7. A B-tree on `(employee_id, valid_from DESC, sys_from_version DESC)` filtered by system version works, but it scans many dead versions when history is long. For two-dimensional filtering, add a GiST index on `employee_id`, `tstzrange(valid_from, valid_to, '[)')`, and `int8range(sys_from_version, sys_to_version, '[)')`, query with two range containment predicates, and optionally add an exclusion constraint that rejects rows overlapping in both dimensions.

### `asOfVersion` first, `asKnownAt` later

Querying by real wall-clock time ("what did we believe on 2026-03-01 at 09:00 UTC") is a stronger requirement. It needs a trusted mapping from commit time to version, recorded in each employee's commit order, plus a defined visibility boundary and precision. Transaction-start `now()` and ordinary `updated_at` are not commit times. If the storage engine keeps commit timestamps, that mapping can be persisted. If it is built from commit-ordered CDC, the service publishes a catch-up watermark and only answers deterministically inside the covered range. The API commits to version numbers as the contract and does not promise a strict `asKnownAt` it has not built.

### Failure modes and cost

- If the version table write fails, the main table rolls back with it.
- Corrections that happened before the extension cannot be recovered from current intervals alone. Keep the change log and publish the range of history that is actually available. Outside retention, return "history unavailable" instead of defaulting to the current address.
- Heavy correction activity inflates version indexes, audit storage, and query cost. Archive cold history by policy, rate-limit infrequent historical queries, and measure the cost of the two-dimensional index. Ordinary HR lookups keep using the P0.1 current-facts table so they never pay the bitemporal cost.

## 13. Scaling and reliability

### Scaling path

1. **One PostgreSQL leader** with synchronous durable replicas in several AZs, connection pooling, and metrics. Load test point and timeline queries, and validate the versioned cache on hot employees.
2. **Logical shards.** When CPU, I/O, connections, or p99 cross a red line, create logical shards by `hash(employee_id)`, each with its own replication.
3. **Resharding with fencing.** Moving an employee's logical shard uses a routing epoch and write fencing, and must move state, periods, audit, idempotency, and outbox together. Copy, catch up through CDC, briefly stop writes, verify, and switch to the single new writer, so two leaders never accept writes at once. Normal requests always touch exactly one shard.

### Failure recovery

- When a leader crashes, fence it strictly and promote a replica that holds every acknowledged write. If no safe candidate exists, fail closed. Promoting a lagging node for availability's sake trades a short outage for wrong answers.
- Keep PITR and encrypted backups, and rehearse restores regularly. After a restore, verify consistency with the audit and version checks. Replaying unconfirmed outbox rows keeps their `eventId`, and consumers stay idempotent.
- Keep the cross-region disaster recovery targets separate from the in-region failover targets. They are different promises with different costs.

## 14. Observability and testing

### What to watch

<div class="table-scroll" role="region" aria-label="Key metrics" tabindex="0">

| Area | Metrics |
| --- | --- |
| API | p95 and p99 latency and error rate for point lookups, timeline pages, and corrections. |
| Database | Query plans, CPU, I/O, connections, replication lag, and synchronous replica health. |
| Correctness | Exclusion constraint violations, 412 and 409 rates, lock waits, periods per employee, and the overlap size `k` of corrections. |
| Notification | Oldest unpublished outbox age, pending count, consumer lag, and DLQ size. |
| Cache | Hit ratio and leader version-check QPS. |
| Security | Unusual access patterns tracked in the separate security log. Home addresses never appear in logs. |

</div>

### Test plan

- **Boundaries:** adjacent periods, gaps, open ends, scheduled future moves, and corrections that span several periods and leave left and right fragments.
- **Concurrency:** two first inserts into an empty timeline, two corrections holding the same old version, a duplicate of the original request, the original key with a changed payload, and a lost response after commit.
- **Delivery and cache:** a worker crash after the Kafka ack, the version race in the cache path, and leader failover.
- **Bitemporal:** querying the same `t` as of v7 and v8 returns different, correct results.
- **Property-based tests** generate random sequences of mutations and check the invariants after each one, above all that for any `t` at most one period matches.

## 15. Trade-offs worth defending

<div class="table-scroll" role="region" aria-label="Design trade-offs" tabindex="0">

| Decision | Alternative | Why this way |
| --- | --- | --- |
| Per-employee aggregate in PostgreSQL | Event-sourced pipeline or data lake | The scale fits one relational cluster; multi-row atomicity and a database-enforced non-overlap rule are the hard requirements. |
| Half-open `[valid_from, valid_to)` with `NULL` as unbounded | Closed intervals or "minus one millisecond" ends | Boundaries belong to exactly one period, adjacency is legal, and future moves are representable. |
| Lock the state row | Lock existing periods, or `SERIALIZABLE` everywhere | A range with no rows cannot be locked, and serializable retries still do not express business intent. |
| `If-Match` version on every write | Last writer wins | Concurrent admins get a 412 instead of silently erasing each other's edits. |
| Replay check before version check | Version check first | A retried request whose response was lost gets its original 200, not a false 412. |
| Version-keyed cache, leader decides the version | TTL cache or `(employee_id, day)` keys | A stale entry can exist but can never be served for a newer version. |
| Transactional outbox with at-least-once delivery | Publish to Kafka inside the request | Kafka outages do not block writes, and no committed change lacks an event. |
| `asOfVersion` before `asKnownAt` | Wall-clock system time from `now()` | Versions are exact. Wall-clock queries need a trusted commit-time map that has to be built deliberately. |

</div>

This is not mainly a storage-capacity problem. It is a temporal correctness problem with a read-heavy access pattern. Make each employee's timeline a transactional aggregate, enforce non-overlapping valid-time ranges in the database, answer point lookups through a predecessor index, and scale by employee without ever trading away correctness.
