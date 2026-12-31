---
title: "Design an Item Management System for a Marketplace"
description: "Manage 100 million catalog items with conditional writes, isolated bulk imports, and search that can lag without keeping a deactivated item on sale."
date: 2026-12-31
level: [staff, principal]
tags: [system-design, marketplace, catalog, dynamodb, redis, kafka, opensearch]
featured: false
draft: false
---

Two operators at the same seller open the same item. One corrects its title while the other changes its color. Later, the seller takes the item off sale, but a search result still shows it as active. The first case needs a version check at the write. The second needs an authoritative status check before the marketplace can accept a purchase.

This is a reference design for a marketplace catalog. An Item is a sellable entry comparable to a SKU. It owns the title, description, category, attributes, media references, seller, and lifecycle state. Inventory quantity, price calculation, orders, and recommendations belong to other services and link through `item_id`. The design is independent of any company's internal implementation.

## Scope and requirements

| Priority | Capability | Required behavior |
| --- | --- | --- |
| P0 | Create and validate | Authorize the seller, verify the category, check required attributes and their types, and validate the title and description. A laptop can have `brand`, `cpu`, and `ram`. Shoes can have `size`, `color`, and `material`. |
| P0 | Get and list | Get by `item_id`. List the authenticated seller's items by descending update time with status and category filters and cursor pagination. |
| P0 | Update and change state | Use optimistic concurrency control (OCC) to prevent lost updates. Support `DRAFT → ACTIVE → INACTIVE → ACTIVE` and deletion from any live state. Only server commands can change status. |
| P1 | Import, publish changes, and audit | Create or update in bulk asynchronously. Publish `ItemCreated`, `ItemUpdated`, `ItemActivated`, `ItemDeactivated`, and `ItemDeleted`. Keep immutable audit and version history. |
| P2 | Search, restore, and reference media | Provide seller console full text search in OpenSearch. Restore old content as a new version. Store only `media_id`, URI, and metadata in the catalog. Put media binaries in object storage, including for an Item with 10 images and one video. |
| P3 | Outside scope | Inventory, pricing, recommendations, reviews and ratings, promotions, orders, localization, duplicate product detection, and ML moderation. Activation can check an external moderation decision. |

| Dimension | Target or constraint |
| --- | --- |
| Availability | Reads 99.99%. Writes 99.9%+. |
| Latency | GET p99 below 100 ms with cache and below 200 ms without cache. PATCH p99 below 300 ms. Search p99 below 500 ms. |
| Durability | Replicate across availability zones, take backups, and support point in time recovery (PITR). |
| Consistency | Strong consistency per Item in the primary DB, with conditional writes for concurrency. Cache, search, and downstream consumers converge asynchronously. Audit records become durable asynchronously. |
| Scale | Support 100M+ items, 250K peak read QPS, and 5K peak item mutation QPS. Bulk ingestion can burst higher. |
| Security and retries | Authenticate callers, enforce tenant isolation and scopes, limit request rates and sizes, validate payloads, and record actors. Seller A cannot modify seller B's items. Create and bulk ingestion must be idempotent. |

## Capacity estimates

| Workload | Estimate | Design implication |
| --- | --- | --- |
| Storage | 100M active items × about 4 KB ≈ 400 GB raw. Core fields take about 1 KB, attributes 2 KB, media references 0.5 KB, and metadata 0.5 KB. Replicas, indexes, and database overhead bring the total to about 1 to 1.5 TB. | Keep media binaries and historical versions outside the current Item record. |
| Reads | 50K QPS average and 250K peak. The split is 80% point GET, 15% seller list, and 5% management traffic. At an assumed effective Redis hit rate of 85%, 50K × 15% ≈ 7.5K DB reads/s on average. | Budget seller index reads separately when sizing. Lists that bypass cache and requests that fan out into buckets can raise the DB load above this envelope. |
| Writes | 15M mutations/day ÷ 86,400 ≈ 174 writes/s on average. Bulk can burst to 5K to 20K writes/s. | Size the queue and admission controls for bursts and preserve capacity for online writes. |
| Events | 5K mutations/s × about 1 to 2 KB per event ≈ 5 to 10 MB/s into Kafka. | This estimate uses a compact event envelope. Budget full before and after images, replication, and bulk bursts separately. |

<figure>
  <a href="/images/system-design/item-management-system/capacity-en.svg"><img src="/images/system-design/item-management-system/capacity-en.svg" width="400" height="494" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Catalog storage, average and peak read traffic, cached database reads, bulk write bursts, and Kafka throughput." /></a>
  <figcaption>Capacity envelope. Bulk bursts and cache misses drive different parts of the design.</figcaption>
</figure>

## High level architecture

The API Gateway authenticates seller and internal callers, routes requests, and enforces request size and rate limits. The stateless Item Service authorizes the operation, validates the payload, applies lifecycle rules and optimistic locking, and handles idempotency. It reads through cache-aside Redis and commits mutations to the primary Item DB, the source of truth.

Change data capture (CDC) reads committed changes and publishes them to Kafka. Search Indexer updates OpenSearch for Search, Audit Writer appends to object storage or a long term history store, and Kafka also feeds Recommendation, Ads, Inventory, Price, Catalog Serving, and Analytics. A seller uploads a bulk file to object storage and submits a job. A queue feeds a separate worker pool that runs the same authorization, validation, state transitions, and conditional writes as the online service.

<figure>
  <a href="/images/system-design/item-management-system/architecture-en.svg"><img src="/images/system-design/item-management-system/architecture-en.svg" width="400" height="666" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Online requests and queued bulk workers share Item mutation rules and commit to the same Item DB. CDC and Kafka feed search, audit, and downstream consumers after commit." /></a>
  <figcaption>High level architecture. The primary Item DB marks the boundary between synchronous commits and asynchronous projections.</figcaption>
</figure>

## Storage, indexes, and category schemas

The dominant access patterns are getting an Item by ID, updating one Item, and listing a seller's items. At this scale, a DynamoDB style distributed KV and document store provides flexible maps, single Item conditional writes, managed partitioning, and a change stream. It requires designing indexes around known access patterns and makes uniqueness and multi Item transactions less natural than SQL. For a moderate catalog around 10M items and a few thousand QPS, PostgreSQL with JSONB is the first choice. SQL offers simpler constraints, flexible queries, and mature transactions. Both choices need good key distribution. The tradeoff is who manages physical sharding, index migrations, and bulk load. MongoDB also fits the document model, especially where the team already operates it.

| Record | Keys and fields |
| --- | --- |
| `Items` | PK `item_id`. Fields `seller_id`, `external_item_id`, `category_id`, `title`, `description`, `attributes` (map), `media_refs`, `status`, `schema_version`, `version`, `created_at`, `updated_at`, `deleted_at`. |
| Seller GSI | Partition key `seller_id`, sort key `updated_at#item_id`. |
| Seller status GSI | Partition key `seller_id#status`, sort key `updated_at#item_id`. |
| `ExternalItemMapping` | PK `seller_id#external_item_id`, value `item_id`. |
| `CategorySchema` | `category_id`, `version`, and `attributes` with per field type and required flag. |

```json
{
  "item_id": "ITEM123",
  "seller_id": "SELLER100",
  "external_item_id": "SKU-ABC-123",
  "category_id": "LAPTOP",
  "title": "MacBook Pro 14",
  "description": "...",
  "attributes": { "brand": "Apple", "cpu": "M4", "memoryGB": 16 },
  "media_refs": ["MEDIA1", "MEDIA2"],
  "status": "ACTIVE",
  "schema_version": 8,
  "version": 17,
  "updated_at": "..."
}
```

```json
{
  "category_id": "LAPTOP",
  "version": 8,
  "attributes": {
    "brand": { "type": "STRING", "required": true },
    "memoryGB": { "type": "INTEGER", "required": true }
  }
}
```

`TransactWrite` puts the new Item and conditionally creates `ExternalItemMapping` only if its key is absent. Two concurrent creates for one seller SKU cannot both commit. Category schemas are small, centrally controlled, and read often, so cache them by category and version. The current Item stores the latest state only. Kafka carries before and after images into append only audit history.

The primary partition key is a well distributed `item_id`, such as a random UUID or a UUIDv7 distributed by hash. Partitioning by seller would put a seller such as NIKE, with 10M items in this example, on one hot key. Seller GSIs can still develop that hotspot. For a large seller use `seller_id#bucket` and `seller_id#status#bucket`, with `hash(item_id) % 16` in this example. Query `NIKE#0` through `NIKE#15` in parallel and merge the sorted streams to obtain the top 50. A typical seller needs one shard. Large sellers can use 16 or 64, and a routing directory can support adaptive bucketing. More buckets spread writes and make each list request more expensive.

<figure>
  <a href="/images/system-design/item-management-system/data-model-en.svg"><img src="/images/system-design/item-management-system/data-model-en.svg" width="400" height="612" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The Item document, seller GSIs, conditional seller SKU mapping, cached category schemas, and a 16 bucket merge for the top 50 items." /></a>
  <figcaption>Data model and seller indexes. Bucket the seller indexes while keeping point reads on the Item key.</figcaption>
</figure>

## API contracts

The authenticated principal supplies the seller identity. The Gateway verifies the JWT or OAuth token and passes authenticated roles and scopes. Internal callers such as Moderation or Operations use service identity and role based permissions such as `item:read`, `item:update`, or `item:moderate`. The Item Service checks the action and tenant for every request. An `internal=true` header grants no privileges.

| Operation | Contract |
| --- | --- |
| Create | `POST /v1/items` with `Idempotency-Key: 1234` in this example. Start in `DRAFT` at `version=1`. Derive `seller_id` from the authenticated principal. |
| Get | `GET /v1/items/{itemId}` |
| List | `GET /v1/items?status=&limit=&cursor=`. For example, use `status=ACTIVE` and `limit=50`. The endpoint also accepts an optional category filter. |
| Update | `PATCH /v1/items/{itemId}` with `If-Match: 17` in this example. Return `409 Conflict` when the expected version no longer matches. |
| Activate | `POST /v1/items/{itemId}:activate`. A resource style API can use `POST /v1/items/{itemId}/activation`. |
| Deactivate | `POST /v1/items/{itemId}:deactivate` |
| Delete | `DELETE /v1/items/{itemId}` marks the Item deleted. |
| Submit import | `POST /v1/item-imports` with an already uploaded file reference. Return a `jobId` and `QUEUED`. |
| Check import | `GET /v1/item-imports/{jobId}` |

A create request and its response can look like this. The category schema determines required attributes.

```json
{
  "externalItemId": "SKU123",
  "categoryId": "LAPTOP",
  "title": "MacBook",
  "attributes": { "brand": "Apple", "memoryGB": 16 }
}
```

```json
{ "itemId": "I123", "status": "DRAFT", "version": 1 }
```

PATCH uses JSON Merge Patch. An `attributes` object merges the specified keys. A `null` removes a member subject to schema validation. For example, updating only `color` keeps size and material. An explicit field mask is another workable API contract. The server rejects direct edits to `status`.

```http
PATCH /v1/items/{itemId}
If-Match: 17
Content-Type: application/merge-patch+json
```

```json
{
  "title": "New Title",
  "attributes": { "memoryGB": 32 }
}
```

## Authoritative reads and writes

### Create and retry

Authorize the seller and check for a prior result under `seller_id + idempotency_key`. Bind the key to the request payload so a retry with different content fails. For a new request, read the category schema and validate the payload. In one transaction write the Item, the conditional external SKU mapping, and the idempotency result. Keep that result for 24 hours. This closes the gap where the Item commits but the result needed to answer a retry does not.

A conflicting SKU is a business error. A transient transaction failure returns a retryable 5xx, with no partial write. If the transaction commits and the response is lost, a retry with the same key returns the original item ID and version. If Kafka is unavailable, the Item write still succeeds. CDC delivers the committed change after recovery.

### Exact reads and seller lists

A management GET looks up the Item by key and checks `stored seller_id == authenticated seller_id` before returning it. A seller ID in the query or body is untrusted. Read from Redis for eligible requests and fill a cache miss from the primary DB. Management reads that need the latest version and reads that decide purchase eligibility can use a strong Item read. An authoritative serving path must provide an equivalent current-state check.

The seller list queries the relevant global secondary index (GSI) in descending `updated_at#item_id` order, using the Item ID to break timestamp ties. Use `LastEvaluatedKey` as the next `ExclusiveStartKey` inside an opaque cursor bound to the seller and filters. A category filter on the GSI may need to scan more than one result batch to fill a page. Measure that read cost and add a category keyed access path if the filter becomes a dominant query. For bucketed listings, track each bucket's consumed position and preserve unreturned candidates across pages. `OFFSET` grows with page depth and shifts when writes insert rows ahead of the current page. A cursor reduces those shifts. A mutable sort key and an eventually consistent GSI still allow movement between pages.

### Optimistic updates and cache invalidation

Two operators read version 10. The first changes the title to “Nike Shoes” and commits version 11. The second submits a description edit with `If-Match: 10`. The database rejects `version = 10`, and the API returns `409 Conflict`. The client fetches the authoritative current version, merges the intended edit, and retries. The Item Service validates the merged document against the category schema, including when the category changes. A single conditional write validates the expected version and increments it atomically. Redis or ZooKeeper locks would add another availability dependency and lease expiry to an operation the DB already serializes. When many writers contend on one Item, rate limit or coalesce compatible updates.

Cache-aside uses `item:{item_id}` with a TTL of 1 to 5 minutes. After the conditional DB write commits, issue a best effort Redis `DELETE`. CDC can retry invalidation if it fails. A cache outage does not turn a committed mutation into a failed API response. Updating Redis before the DB would let an uncommitted value escape.

An in-flight read can miss Redis, read version 5, then attempt to fill the cache after a writer commits version 6 and deletes the key. A short TTL bounds this stale fill. To prevent it once the invalidation reaches Redis, atomically record a minimum version and delete the cached value. The fill checks that fence as well as any cached version. Keep the fence long enough to cover in-flight fills. Comparing only to the value at the cache key leaves the empty-key race open. Versioned keys such as `item:123:v6` are another option if readers resolve the current version through a trustworthy pointer. Critical reads use primary state when propagation or cache freshness is uncertain.

### Lifecycle commands

Activation checks required fields, category validity, image references, whether the Item is deleted, whether the seller is active, and the moderation decision where required. The write checks `status IN [DRAFT, INACTIVE] AND version = expectedVersion` and moves the Item to `ACTIVE`. Deactivation moves it to `INACTIVE` with the same version discipline. Neither `DELETED → ACTIVE` nor `BANNED → ACTIVE` is a valid seller transition.

Once deactivation commits, purchase eligibility comes from current Item state. Search may still return an older `ACTIVE` candidate. Item Serving checks authoritative status before returning a critical result, and the purchase decision checks it before accepting a sale. Give deactivation high priority in cache invalidation and keep serving cache TTLs short. A stale index can temporarily add or omit a candidate. It cannot authorize a sale.

Delete is a soft delete from any live state. Set `status=DELETED` and `deleted_at` and increment `version`. Repeated deletion leaves the Item deleted. Preserve audit, legal records, and historical order references. Retention processing physically purges the current record after about 90 days or according to policy, once the required history and references are safe.

<figure>
  <a href="/images/system-design/item-management-system/update-lifecycle-en.svg"><img src="/images/system-design/item-management-system/update-lifecycle-en.svg" width="400" height="620" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="A version checked update returns 409 on conflict. A commit deletes the cached value and fences stale fills. Explicit commands move the Item through draft, active, inactive, and deleted states." /></a>
  <figcaption>Optimistic updates, cache-aside, and lifecycle commands share the same version discipline.</figcaption>
</figure>

## Bulk ingestion and fairness

A seller requests an upload URL and writes a CSV or JSON file to object storage. `POST /v1/item-imports` accepts the uploaded file reference only. The API verifies ownership, pins the file version used by the job, and makes job creation idempotent for that seller. Persist the job before dispatch and reconcile queued jobs if dispatch fails. Workers claim jobs from the queue and stream the file. A million rows in one HTTP body would tie processing to the request lifetime. Looping through synchronous `POST /v1/items` calls for an import or a 500K row update would put bulk traffic on the online path.

```json
{ "jobId": "JOB123", "status": "QUEUED" }
```

| `BulkJob` fields | Values |
| --- | --- |
| Identity and input | `job_id`, `seller_id`, `file_uri` |
| Status | `QUEUED`, `RUNNING`, `COMPLETED`, `PARTIAL_FAILED`, `FAILED` |
| Progress | `total_count`, `success_count`, `failure_count` |
| Timestamps | `created_at`, `updated_at` |
| Error report columns | `row`, `external_item_id`, `error_code`, `reason` |

The queue absorbs bursts and applies backpressure. Scale workers with queue depth within a DB write budget reserved for bulk. Keep the online Item API in a separate worker pool with separate queues, quotas, and capacity budgets. Per seller quotas or weighted fair scheduling prevent a seller with 100M rows from starving other tenants. Back off with jitter and reduce bulk admission when the DB throttles.

Each row runs through the normal Item authorization, schema validation, idempotency, and conditional writes. Use a stable row identity such as `job_id + row` and persist the row's outcome with the mutation so a worker retry cannot apply it or count it twice. Progress comes from recorded row outcomes. Rows commit atomically, and the job permits partial success. A single invalid row leaves 999,999 successful rows committed and produces a downloadable error report. Reserve `FAILED` for jobs that cannot complete successfully and `PARTIAL_FAILED` for jobs that finish with both successful and failed rows.

<figure>
  <a href="/images/system-design/item-management-system/bulk-en.svg"><img src="/images/system-design/item-management-system/bulk-en.svg" width="400" height="582" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="A seller uploads a file by URL, submits a job by reference, and follows job progress. Isolated workers process rows under seller quotas and a database write budget." /></a>
  <figcaption>Bulk ingestion. The queue controls how quickly files become Item writes.</figcaption>
</figure>

## CDC, search, and audit

### Delivery and replay

CDC reads the committed DB stream and publishes events with Kafka partition key `item_id`. The publisher preserves per Item commit order and checkpoints only after Kafka acknowledges. Kafka delivers at least once. A relay retry, consumer retry, or parallel processing can still produce a duplicate or an older version at a consumer. A materialized view applies a change only when `event.version > stored.version`. Keep the version on delete tombstones so a late update cannot resurrect a deleted document.

```json
{
  "itemId": "ITEM123",
  "sellerId": "S1",
  "version": 18,
  "eventType": "ITEM_UPDATED",
  "timestamp": "..."
}
```

The envelope identifies the change. Projection consumers need enough current snapshot fields to apply it or a way to fetch the latest record. A color delta from version 18 cannot repair a missed change from version 17. Audit needs the exact before and after images, plus `item_id`, `version`, actor, timestamp, and `request_id`. It appends immutable entries keyed by Item and version and deduplicates retries. It can retain missing older versions that a current-state projection would discard.

When Kafka is down, the Item DB continues accepting writes. The relay keeps its checkpoint and catches up once Kafka returns. Size and monitor stream retention. If outages can exceed that replay window, retain an exact change log before the stream trims, such as a durable outbox in the same DB transaction. A scan of current state can repair Search but cannot recreate lost audit history. If Audit Writer or its storage is unavailable, Kafka retains the events for replay. Audit lag does not block seller writes.

### Search and authoritative serving

DynamoDB indexes cover a seller list by status and update time. A query such as “red Nike running shoes” combines text relevance with attributes, category, status, and update time filters. Use OpenSearch for that query and scope it to the authenticated `sellerId`. An index document can include `itemId`, `sellerId`, `title`, `categoryId`, `attributes`, `status`, and `version`. Fetch the candidate IDs from OpenSearch, batch get from Item Serving and verify tenant and current status before presenting a critical result.

Monitor indexing lag. A p99 indexing delay below 5 seconds is an example target under normal operation. If the DB is at version 100 and OpenSearch is at 95, track the version gap and reconcile periodically against a DB snapshot. Rebuild the index if needed and catch up with CDC from the snapshot boundary. An OpenSearch outage degrades full text search. Exact GET and seller list still work.

<figure>
  <a href="/images/system-design/item-management-system/cdc-search-en.svg"><img src="/images/system-design/item-management-system/cdc-search-en.svg" width="400" height="612" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Committed changes flow through CDC into Kafka keyed by Item ID. Search applies newer versions and returns candidate IDs. Item Serving checks current state and audit appends independently." /></a>
  <figcaption>Ordered changes and search serving. OpenSearch finds candidates, and current Item state determines eligibility.</figcaption>
</figure>

### Restore a previous version

To restore version 17 when the current Item is at version 20, read the historic snapshot, apply its editable content through the current validation and authorization rules, and commit it as version 21 with a condition on version 20. Record `source_version=17` in the new audit entry. Restore leaves the lifecycle under the same explicit commands and preserves the version watermark used by every consumer.

## Consistency and failure recovery

| Component | Role | Guarantee |
| --- | --- | --- |
| Item DB | Source of truth for current Item state | Strong per Item when read strongly. Conditional writes serialize updates. Seller GSIs are eventually consistent. |
| Redis | Read acceleration | Eventual consistency. Invalidation and version fences limit stale values. |
| OpenSearch | Discovery | Eventual consistency. Current-state checks control critical decisions. |
| Kafka | Change propagation | At least once, keyed by `item_id` for per Item order. |
| Audit Store | Immutable version history | Eventually durable. Replay and deduplication use Item ID and version. |

Commit to the Item DB once. Avoid synchronous dual writes to DB and Redis, DB and Kafka, or DB and OpenSearch. Best effort Redis invalidation follows commit and CDC can repair a missed invalidation. Publication and indexing follow the durable change record. This keeps downstream availability out of the write acknowledgment.

| Failure | Containment and recovery |
| --- | --- |
| Item Service instance dies | Run stateless instances behind a load balancer across availability zones. Retry on a healthy instance with the same idempotency key or expected version. |
| Redis is unavailable | Open a circuit breaker. Coalesce requests by Item, use a local cache for stale tolerant reads, rate limit DB fallback, and shed load. Allowing all 250K peak QPS through can cascade into DB failure. |
| Item DB throttles | Queue bulk work, limit tenants and bot traffic, scale capacity, and back off with jitter. Protect the online write budget first. |
| Kafka or an audit consumer is unavailable | Continue authoritative writes. Alert on lag and replay from durable checkpoints when the dependency recovers. |
| OpenSearch is unavailable | Degrade full text search and keep exact GET and seller lists available. |
| Consumer sees duplicate or unordered events | Deduplicate using `item_id` and `version`. If the projection has version 18, it ignores version 17. Audit still checks whether the exact older record is missing. |

## Partitioning and regional ownership

Scale stateless Item Service instances on Kubernetes or ECS using CPU, RPS, and latency. Distribute the primary data on high cardinality `item_id` and adjust buckets on the seller indexes according to measured skew. Keep bulk and online scaling independent so queued imports cannot consume the DB capacity reserved for interactive edits.

Redis Cluster shards on `hash(item_id)`. Use a small in process cache on hot reads where the caller tolerates staleness. Start Kafka sizing in the range of 128 to 512 partitions with `item_id` as the key and scale consumer groups against lag. Hash by Item ID in OpenSearch too. Seller routing can reduce query fanout, but routing a very large seller to one shard can overload it.

Use one write home region per Item or seller and replicate reads to other regions. For example, Seller A can write in `us-west-2`. Failover fences the old writer before assigning ownership to another region. A DynamoDB Global Tables mode with concurrent regional writes and last writer wins can accept two independent `version=10` to `version=11` transitions. Single writer ownership preserves OCC through failover if the new writer also starts from the authoritative version. Regional replicas can serve stale tolerant reads. Route critical reads to the write owner or a read path with equivalent freshness.

## Why store current state

The common request is to read the current Item. Making an event log the source of truth would add replay, snapshots, event schema evolution, and debugging overhead to that path. A current-state DB gives a direct point read and an atomic version check, while its derived immutable history supports traceability and restores.

An Entity Attribute Value (EAV) schema can turn 50 attributes into 50 rows for one Item and make reads depend on more indexes and joins. Keep core searchable and filterable fields explicit. Store the long tail of category specific attributes in a JSON or map document, validate them against the versioned category schema, and project the attributes needed for search.

The design can be reviewed through five failure scenarios in order. First, two editors use the same version and only one conditional write succeeds. Next, a bulk burst waits behind a write budget that preserves online capacity. Then a Kafka outage leaves a replayable change after each commit. A seller hotspot is spread across secondary index buckets while point reads still use one Item key. Finally, stale search or cache data can change what is discovered, while the primary Item state still decides what can be edited or sold.
