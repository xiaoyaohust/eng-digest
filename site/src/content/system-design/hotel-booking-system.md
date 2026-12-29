---
title: "Hotel Booking System Design for Supply Ingestion, Offers, and Reservations"
description: "Design hotel search for 50 million queries a day, reconcile supplier feeds, and confirm reservations with atomic inventory holds and durable supplier workflows."
date: 2026-12-28
topic: "Real-Time Systems"
level: [staff, principal]
tags: [system-design, hotel-booking, inventory, opensearch, redis, kafka, idempotency]
featured: false
draft: false
socialImage:
  src: "/social/hotel-booking-system.png"
  alt: "Hotel Booking System Design. Supplier feeds, bookable offers, and reservation confirmation at 50 million searches a day."
  width: 1200
  height: 630
---

A traveler looking for a hotel in Seattle wants a price and a room they can book. By the time they choose an offer, the hotel website may have sold the last King Room. A second uncertainty begins when the traveler submits the reservation. The hotel can create the reservation even if its response never reaches the booking platform.

The design puts a separate boundary around each problem. **OpenSearch retrieves hotel candidates**, a derived availability and rate path turns them into offers, and the booking path revalidates against transactional inventory and the supplier. **Inventory belongs to a RoomType pool** such as King Room or Double Queen Room. The hotel's property management system (PMS) usually assigns room 512 at check-in, and a unique villa or vacation rental fits the same model with `capacity = 1`. **Booking offers a synchronous fast path over a durable asynchronous workflow.** A prompt supplier confirmation gets `201 CONFIRMED`. A slow or ambiguous response gets `202 PENDING` while reconciliation continues.

## Requirements and boundaries

The maximum booking horizon is **365 days**, and the maximum stay is **30 nights**. That bounds the `RoomType × StayDate` space. With a 5-year horizon, keep the nearest 365 days materialized at daily granularity, store farther dates as supplier rules or sparse intervals, and expand them as they enter the window.

The hotel PMS, chains such as Marriott and Hilton, channel managers, and third-party suppliers are authoritative for their supply feeds. The platform keeps an operational replica of hotels, room types, rates, availability, and cancellation terms. It durably owns the user reservation workflow and audit record. Payment is an external dependency, with authorization, capture, and void at the workflow boundaries.

The same hotel can appear through Supplier A, Supplier B, and a direct chain connection. Each offer retains its own supplier and inventory view because those connections can sell the same rooms in one PMS pool. Each reservation binds to one supplier.

<div class="table-scroll" role="region" aria-label="Functional requirements" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0 | Ingest supply through Push API or Webhook, Pull API, and batch file or SFTP, then normalize to the canonical schema. Search by destination, `check_in`, `check_out`, guests and rooms, with price, stars, amenities, property type, and distance filters. Combine metadata, availability, and pricing. Return offers grouped as `Hotel -> RoomType -> Supplier -> RatePlan`. Reserve through search, quote and revalidation, reservation, and supplier confirmation. Prevent local double booking, process retries idempotently, and resolve supplier timeouts. |
| P1 | Query `PENDING`, `CONFIRMED`, `FAILED`, or `CANCELLED` reservations. Cancel according to the cancellation policy, supplier capability, and refund policy through `CANCEL_PENDING`, `CANCELLED`, and `CANCEL_FAILED`. Revalidate inventory, rate, tax, and policy and issue a signed short-lived quote with `expires_at`. Reconcile local reservations with supplier records periodically. |
| P2 | Multi-currency, localization, notifications, pagination with `search_after`, sorting and ranking, hotel details and photos, alternate supplier fallback, booking history, and admin tooling. |
| P3 | Out of scope for this design. Reviews, loyalty programs, recommendations, flight and hotel bundles, a dynamic pricing engine, and fraud detection. |

</div>

<div class="table-scroll" role="region" aria-label="Non-functional targets" tabindex="0">

| Requirement | Target |
| --- | --- |
| Search latency | p99 < 500 ms |
| Hotel details latency | p99 < 300 ms |
| Booking fast path | Usually < 3 to 5 seconds |
| Search availability | 99.99% |
| Booking availability | 99.95%+ |
| Search consistency | Eventual consistency is acceptable |
| Booking consistency | Strong consistency |
| Inventory freshness | Seconds to minutes, depending on supplier |
| Reservation durability | High |
| Idempotency | Required |
| Auditability | Required |

</div>

## Capacity

With **10M DAU** and **5 searches per user per day**, the platform serves **50M searches per day**, about **580 QPS** on average and **5K to 6K QPS** at peak. A **1%** conversion rate yields **500K bookings per day**, about **6 QPS** on average and **50 to 100 QPS** at peak. Search absorbs the traffic, while bookings need a tightly scoped transactional path.

At **1M hotels × 5 room types × 365 days**, the baseline is about **1.8B room-type-day** records. At **2 rate plans** on average, it is about **3.6B rate-day** records. These estimates count one supply view per hotel and room type. Additional supplier mappings can multiply the physical row count.

At **500K reservations per day**, the platform writes about **182M reservations per year**. With about **2 KB** per reservation including indexes, budget roughly **360 GB per year raw**, before replicas or backups. Partitioning and sharding spread that load.

## High-level architecture

<figure>
  <a href="/images/system-design/hotel-booking-system/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/architecture-en.svg" width="540" height="824" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="Three paths. Search reads OpenSearch and the availability and rate cache synchronously. Booking commits to a hotel shard before calling the supplier through a connector. Ingestion publishes normalized updates to Kafka, which fans out asynchronously to the catalog, inventory, and search index." /></a>
  <figcaption>Search reads synchronously. Booking commits a hold before calling the supplier. Supply updates fan out asynchronously from Kafka.</figcaption>
</figure>

The **Search Service** resolves destinations, retrieves candidates from OpenSearch, filters availability, calculates prices, ranks results, and paginates. OpenSearch indexes text, geography, amenities, stars, and property type. Availability and rate caches serve a separate derived read model.

The **Booking Service** validates quotes, enforces idempotency, holds inventory, advances the reservation state machine, and handles supplier confirmation and cancellation through the Supplier Connector. Sharded Booking and Inventory SQL stores rates and inventory and commits holds, reservation state, and outbox events atomically. The durable workflow can continue beyond the gateway request.

The **Ingestion Layer** uses adapters such as `MarriottAdapter`, `HiltonAdapter`, `SmallHotelWebhookAdapter`, and `ChannelManagerAdapter` to produce `CanonicalHotelUpdate`, `CanonicalInventoryUpdate`, and `CanonicalRateUpdate`. After a durable publish, downstream consumers update Catalog DB, Inventory DB, the availability cache, and the search index independently.

## Canonical data and transactional storage

Catalog SQL stores canonical hotels, room types, and supplier mappings. A `RoomType` can be `RT100`, a Deluxe King with `max_guests = 3` and a King bed. The PMS may have six interchangeable Deluxe Kings, with individual room assignment deferred to check-in. Search reads indexed metadata from OpenSearch.

```text
Hotel
------------------------
hotel_id PK
name
address
latitude
longitude
city_id
timezone
star_rating
property_type
status
updated_at

RoomType
------------------------
room_type_id PK
hotel_id
name
max_adults
max_children
max_guests
bed_configuration
amenities
status

SupplierHotelMapping
------------------------
supplier_id
supplier_hotel_id
hotel_id

UNIQUE(supplier_id, supplier_hotel_id)

SupplierRoomTypeMapping
------------------------
supplier_id
supplier_room_type_id
room_type_id
```

Daily inventory belongs to a hotel, supplier, and room type. Rates add a rate plan to that key. For a King Room pool of **5** rooms, the Flexible **$250** and Non-refundable **$200** plans draw from the same **5** rooms. Giving each plan a separate stock counter would advertise **10**. Similarly, Supplier A and Supplier B can each show **4** King Rooms from one PMS pool. Keep both offers and their source-specific inventory, and never sum the counts into **8**. A local hold is scoped to the chosen supplier pool, so only the supplier can arbitrate any overlap across suppliers.

<figure>
  <a href="/images/system-design/hotel-booking-system/data-model-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/data-model-en.svg" width="540" height="668" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="External hotel IDs map to one CanonicalHotel with a RoomType. Supplier A, Supplier B, and the direct chain keep separate offers. In the selected supplier pool, the Flexible and Non-refundable RateDay records both use one RoomInventoryDay counter." /></a>
  <figcaption>Canonical identity groups offers for discovery. Inventory stays scoped to the supplier and is shared across its rate plans.</figcaption>
</figure>

A nightly `RateDay.available` flag governs whether that rate can be sold. The numeric room supply lives in `RoomInventoryDay`. Store money in integer minor units, for example `price_minor = 21999` for $219.99, to avoid floating-point rounding.

```text
RoomInventoryDay
--------------------------------
hotel_id
supplier_id
room_type_id
stay_date

total_inventory
held_inventory
booked_inventory

supplier_version
updated_at

PK(
  hotel_id,
  supplier_id,
  room_type_id,
  stay_date
)

available =
total_inventory
- held_inventory
- booked_inventory

RateDay
--------------------------------
hotel_id
supplier_id
room_type_id
rate_plan_id
stay_date

price_minor
currency
available
cancellation_policy_id
supplier_version

PK(
  hotel_id,
  supplier_id,
  room_type_id,
  rate_plan_id,
  stay_date
)
```

The reservation header binds the supplier and stay, and the items record the room types, plans, and quantities selected. The hold records when an unresolved booking should be inspected. The outbox commits workflow events with inventory and reservation updates so a crash cannot lose the next step.

```text
Reservation
--------------------------------
reservation_id PK

user_id
hotel_id
supplier_id

check_in
check_out

status

total_price_minor
currency

supplier_confirmation_id

idempotency_key

created_at
updated_at

ReservationItem
--------------------------------
reservation_id
room_type_id
rate_plan_id
quantity

PK(reservation_id, room_type_id)

InventoryHold
--------------------------------
hold_id
reservation_id
expires_at
status

Outbox
--------------------------------
event_id
aggregate_id
event_type
payload
created_at
published_at
```

<div class="table-scroll" role="region" aria-label="Storage choices" tabindex="0">

| Workload | Store | Reason |
| --- | --- | --- |
| Catalog | Postgres or MySQL | Relationships and uniqueness constraints fit supplier mapping. SQL makes admin queries and incident investigation straightforward at moderate write QPS. |
| Inventory and booking | Sharded Postgres or MySQL, keyed by `hotel_id` | One reservation updates all stay dates and writes Reservation, InventoryHold, and Outbox on the same shard in one local ACID transaction. |
| Search | OpenSearch | The derived index serves full-text and geo queries, typo tolerance, facets, filters, and relevance ranking. |

</div>

DynamoDB offers conditional counter updates, high availability, and horizontal scaling. A reservation still needs an atomic change across N nightly items plus the reservation, hold, and outbox, so transaction constraints and debugging tools matter more than counter throughput. A Cassandra-style store also needs an explicit design for the atomicity boundary. At this booking QPS, hotel-sharded SQL keeps the transaction and operational recovery straightforward.

## Search and offer calculation

`POST /v1/hotels/search` accepts the destination, dates, occupancy, and filters. Checkout is exclusive. October 10 to 13 uses the nights of October 10, 11, and 12. Store `stay_date` as the hotel's local calendar date, so UTC conversion or daylight saving time cannot shift the nights.

```json
{
  "destination": {
    "type": "CITY",
    "id": "seattle"
  },
  "check_in": "2026-10-10",
  "check_out": "2026-10-13",
  "rooms": [
    {
      "adults": 2,
      "children": []
    }
  ],
  "filters": {
    "min_star_rating": 4,
    "amenities": ["POOL"],
    "max_price": 40000
  },
  "sort": "RECOMMENDED",
  "cursor": null
}
```

A broad request can produce **500 candidates × 5 room types × 3 nights × several rate plans**. Running those joins on the booking primary at **6K searches per second** would turn discovery load into booking latency. Give search its own bounded read budget and use derived availability and rate data.

<figure>
  <a href="/images/system-design/hotel-booking-system/search-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/search-en.svg" width="540" height="696" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="OpenSearch retrieves about 200 to 300 candidate hotels. Stage 1 checks Redis summaries and keeps about 80. Stage 2 computes exact offers and ranks the top 20. Progressive widening loads another candidate window within a work budget, and search_after provides the cursor." /></a>
  <figcaption>Cheap filtering limits precise offer work. Widen the candidate set only while the request has budget.</figcaption>
</figure>

**Stage 1 retrieves and filters candidates.** OpenSearch returns about **200 to 300** candidate `hotel_id` values for a query such as Seattle, **4+ stars**, and a pool. Batch-read keys such as `avail_summary:{hotel_id}:2026-10` from Redis and keep about **80** plausible hotels. Each monthly summary uses a compact availability bitmap such as `111111001111...` and a `min_price` array, for example **$199** on day **1** and **$219** on day **2**. A hotel-level summary cannot establish that the same supplier, room type, and plan cover every night, so use it as a prefilter.

**Stage 2 computes exact offers for the reduced set.** A read replica, cache, or materialized read model provides `RoomInventoryDay` and `RateDay` for the chosen hotels. Group by supplier, room type, and rate plan, require a row and enough stock for every night, and rank the top **20**. A Bellevue Hilton offer could read King Room, **$219**, breakfast included, free cancellation, Hilton Direct.

The following query shows the nightly coverage and inventory check. Apply the requested occupancy, sellable rate flags for every night, and currency, tax, and cancellation terms in the offer calculation before returning an offer. `stay_price` here is the sum of nightly minor-unit rates for a room.

```sql
SELECT
    i.hotel_id,
    i.supplier_id,
    i.room_type_id,
    r.rate_plan_id,
    SUM(r.price_minor) AS stay_price
FROM RoomInventoryDay i
JOIN RateDay r
  ON i.hotel_id = r.hotel_id
 AND i.supplier_id = r.supplier_id
 AND i.room_type_id = r.room_type_id
 AND i.stay_date = r.stay_date
WHERE
    i.hotel_id IN (...)
    AND i.stay_date >= :check_in
    AND i.stay_date < :check_out
GROUP BY
    i.hotel_id,
    i.supplier_id,
    i.room_type_id,
    r.rate_plan_id
HAVING
    COUNT(*) = :number_of_nights
    AND MIN(
        i.total_inventory
        - i.held_inventory
        - i.booked_inventory
    ) >= :rooms_requested;
```

**Progressive widening** handles a sparse destination or a sold-out weekend. If candidates **1 to 200** yield only **8** bookable hotels, try **201 to 400**. Stop when there are enough results, for example **24** for a page of **20**, or when the work budget runs out.

**Cursor pagination** uses OpenSearch `search_after` with `query_hash`, `last_sort_values`, and `search_generation`, avoiding deep offsets such as `offset=10000`. Carry the last consumed candidate boundary through pagination. If exact ranking produces more offers than fit on the page, retain the bounded overflow in cursor-backed state so advancing the OpenSearch cursor does not skip those offers. Results may reorder slightly or change between pages when rates change or hotels sell out. If stable candidate ordering becomes a requirement, OpenSearch Point in Time (PIT) can pin the index view. Live offers still need fresh validation.

## Supply ingestion and reconciliation

Suppliers can send Webhooks, REST updates, periodic Pull API responses, or SFTP batches in CSV or XML. The adapter normalizes and validates the data and publishes durably to Kafka. Independent consumers handle events such as `HotelUpdated`, `InventoryUpdated`, `RateUpdated`, and `HotelDeleted`. An OpenSearch slowdown then affects index freshness without blocking supply acceptance.

<figure>
  <a href="/images/system-design/hotel-booking-system/ingestion-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/ingestion-en.svg" width="540" height="670" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="Push, pull, and SFTP adapters normalize updates for Kafka, partitioned by supplier and hotel. Consumers guard writes by version and watermark, retry failed indexing through a dead-letter queue, and compare materialized state with periodic authoritative snapshots." /></a>
  <figcaption>Per-entity ordering, version checks, and authoritative snapshots address different ways for supply state to drift.</figcaption>
</figure>

The local views track `external_version`, `supplier_version`, and `last_synced_at`. Partition Kafka by `supplier_id + supplier_hotel_id`, or by supplier and room type if the source's ordering scope permits it. This gives local ordering for the entity being updated. Persist the version check atomically with the row update, and use `event_id` where consumers need to deduplicate side effects. Given `v100` with **4** rooms, `v102` with **2**, and a late `v101` with **3**, the final value stays at **2**.

```text
if incoming_version > current_version:
    apply
else:
    ignore
```

A supplier can send a full snapshot at `00:00` and changes from **5 to 4** at `00:03` and **4 to 3** at `00:05`. Tie a snapshot to a `snapshot_version`, watermark, or supplier sequence. Apply it against that boundary, preserving newer deltas and treating absent rows as removals only when the snapshot authoritatively covers them. Supplier updates change supplier-owned fields. Local held and booked counters follow the reservation workflow, with the adapter accounting for bookings already reflected in the supplier's numbers.

Periodically compare an authoritative supplier snapshot to materialized state and repair drift through the same version checks. The job catches a missing feed event even when the queue appears healthy. Track lag and the last supplier update, suppress offers from a supplier that exceeds its freshness limit, and retry failed OpenSearch writes before sending them to a dead-letter queue (DLQ). Rebuild the index from canonical data when necessary.

Canonicalization brings supplier records such as “The Westin Seattle,” “Westin Seattle,” and “Westin Seattle Downtown” under one `CanonicalHotel`. Match address, geography, phone, and brand, and route uncertain matches to manual review. The resulting hotel groups offers for display and keeps each supplier inventory view intact.

## Reservations and supplier timeouts

A search at `10:00:00` can display **$219** and lose the last room at `10:02`. `POST /v1/offers/{offer_id}/quote` therefore revalidates inventory, rate, tax, and cancellation terms. The short-lived quote binds the offer, price, version, and `expires_at`. Sign the token to protect it from tampering. The response below shows the quote identifier and core fields. A signed token can travel with this response, or the identifier can resolve to a server-held signed quote.

```json
{
  "quote_id": "Q123",
  "expires_at": "...",
  "price": {
    "amount_minor": 69900,
    "currency": "USD"
  },
  "availability": "AVAILABLE"
}
```

The client submits `POST /v1/reservations` with `Idempotency-Key`. A retry with the same key and input returns the existing reservation and its current state. Enforce `UNIQUE(user_id, idempotency_key)` and reject mismatched input for an existing key. On hotel shards, enforce the invariant across hotels with a durable key registry that binds the key and request identity to one hotel shard and reservation ID before starting the hold. A retry can resume a registry claim if the first worker stopped before opening the transaction.

```text
POST /v1/reservations
Idempotency-Key: abc123
{
  "quote_id": "Q123",
  "guests": [...],
  "payment_token": "..."
}
```

<figure>
  <a href="/images/system-design/hotel-booking-system/reservation-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/reservation-en.svg" width="540" height="862" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="A signed quote and idempotency key enter transaction 1, which locks stay dates in order and commits the hold, pending reservation, and outbox. Payment authorization and the supplier call occur after commit. Success converts held stock to booked, rejection releases it and voids payment, and a timeout returns 202 while a worker reconciles by client reference." /></a>
  <figcaption>The database commits on either side of the supplier call. An unknown outcome remains pending until the supplier can be reconciled.</figcaption>
</figure>

**Transaction 1 places the local hold.** Validate the quote and lock matching inventory rows with `SELECT ... FOR UPDATE` in a fixed order. For **2** rooms on September 10, 11, and 12, lock September 10 first, then 11, then 12. Check that every night exists and has `available >= requested`, then increment `held_inventory` by N and insert `Reservation(PENDING)`, `InventoryHold(expires_at = now + 5 min)`, and `Outbox` together. Commit before calling payment or the supplier. Consistent lock ordering prevents workers from locking the same nights in opposite orders.

**Authorize payment and call the supplier outside SQL.** A worker drives the durable workflow and the API can wait briefly for the result. Carry `our_reservation_id` as the supplier `client_reference` and idempotency key where supported, and record the attempt durably before dispatch. Calling the supplier first lets concurrent workers both attempt to book the last room. Holding the SQL locks during the RPC ties up inventory rows for the length of supplier latency and exposes the database to supplier outages and transaction timeouts.

<div class="table-scroll" role="region" aria-label="Supplier outcomes" tabindex="0">

| Supplier result | Durable transition | Response or follow-up |
| --- | --- | --- |
| Confirmed, e.g. `MARRIOTT-82931` | Transaction 2 atomically changes `PENDING -> CONFIRMED`, subtracts N from held, adds N to booked, stores `supplier_confirmation_id`, and writes `Outbox(ReservationConfirmed)`. | Capture payment through the durable workflow after supplier confirmation. Return `201 CONFIRMED` if the change commits in the fast path, for example in **2 seconds**. |
| Definitively rejected, e.g. `SOLD_OUT` | Transaction 2 changes `PENDING -> FAILED` and releases the hold. | Void the payment authorization. |
| Timed out or outcome unknown | Persist `PENDING_SUPPLIER_CONFIRMATION` and keep the hold. | Return `202 PENDING`. Query the supplier by `client_reference` and resolve the original attempt. |

</div>

A timed-out `POST /book` can have created a reservation even if the response packet was lost. If lookup finds it, apply the confirmation transaction idempotently from the unresolved state. If the supplier definitively reports it absent, retry with the same reference where the supplier's guarantees make that safe. A transient or eventually consistent lookup miss alone cannot establish absence. If the supplier lacks safe idempotency, reconcile against its authoritative records or use manual repair. Releasing the hold or trying another supplier while the first outcome is ambiguous can create two reservations.

The hold prevents the platform's concurrent requests from overselling the selected local pool. Expedia, Booking.com, the hotel website, and the front desk can still compete for the same upstream rooms. For a dedicated allotment of **10** rooms, the platform can be authoritative for that allocation. For shared stock, supplier confirmation is decisive.

An expiration worker checks `expires_at` and releases a hold only when it is expired and the supplier definitely has no booking. For an ambiguous attempt, reconcile before releasing. Conditional state changes protect against a race between confirmation, retry, and expiration. The user can check `GET /v1/reservations/R123` or receive the final state by push or email.

`POST /v1/reservations/{id}/cancel` checks policy, calls the Supplier Cancel API, and releases inventory and issues any refund after supplier cancellation is confirmed. Use `CANCEL_PENDING`, `CANCELLED`, and `CANCEL_FAILED` to distinguish an unresolved timeout from confirmed cancellation or rejection. A boolean `is_cancelled` cannot represent those outcomes.

## Failure modes and recovery

<div class="table-scroll" role="region" aria-label="Failure modes and recovery" tabindex="0">

| Path | Failure | Recovery |
| --- | --- | --- |
| Search | OpenSearch outage | Use multi-AZ replicas and degrade to cached popular searches where possible. Rebuild the derived index from canonical data if needed. |
| Search | Stale availability cache | An offer may sell out between search and quote. Revalidate at quote and booking. |
| Search | Cache unavailable | Narrow candidates, use inventory read replicas within a strict work budget, and shed load to protect booking SQL. |
| Ingestion | Kafka consumer lag | Track event lag and last supplier update. Suppress offers that breach the freshness limit. |
| Ingestion | OpenSearch write fails | Retry through the consumer, then route persistent failures to a DLQ and replay or rebuild. |
| Ingestion | Supplier feed misses an update | Compare the authoritative supplier snapshot with local materialized state and repair drift. |
| Booking | Database failure | Use synchronous multi-AZ replication, a durable transaction log, backups, and PITR. |
| Booking | Worker crashes after the hold | Resume from the committed reservation, hold, and outbox. |
| Booking | Supplier confirms before a local crash | Query by `client_reference` and repair local state to `CONFIRMED`. |
| Booking | Kafka redelivers a message | Make consumers idempotent using `event_id` and `supplier_version` where applicable. |
| Booking | Payment succeeds but the supplier rejects | Use Saga compensation to void the authorization or refund a captured payment. |

</div>

## Shards, hot hotels, and region ownership

Search and supply ingestion drive scale. Run stateless Search Service instances, split OpenSearch into shards and replicas, and partition Redis availability by `hotel_id`. Cache candidate sets for popular queries such as Seattle this weekend, Las Vegas, or New York. Dates, guest counts, and filters make complete result-cache keys too varied to cover most searches.

<figure>
  <a href="/images/system-design/hotel-booking-system/topology-en.svg" title="Open full-size diagram"><img src="/images/system-design/hotel-booking-system/topology-en.svg" width="540" height="696" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="One hotel shard contains all stay dates, the reservation, hold, and outbox. Hot inventory goes through admission control and a per-key queue. Search runs active-active in two regions while all writes for Hotel H123 route to its us-west home writer." /></a>
  <figcaption>Shard by hotel for local ACID transactions and assign each hotel one regional writer.</figcaption>
</figure>

For Hotel `H123`, the September 10, 11, and 12 inventory rows can all live on Shard **37** with the reservation, hold, and outbox. Each reservation stays within one hotel, so different hotels can scale independently. A Taylor Swift weekend can funnel contenders for the last room onto one hotel, room type, and stay-date key. That key still needs a serial decision. Keep transactions short, use atomic conditional decrements where appropriate, admit only as much work as the shard can serve, use a per-key queue, and return `SOLD_OUT` quickly once stock is exhausted. Read replicas cannot resolve write contention on the same inventory.

Search can run active-active, with OpenSearch, Redis, and Search Service in each region. Route every booking write for a hotel to its home region. If `H123` is owned by `us-west`, a request from Europe goes to `us-west` for its hold and state transitions. During failover, fence the old writer before enabling its replacement. One writer keeps both regions from selling the same last room and avoids cross-region distributed transactions in the booking path.

## Consistency contract and engineering checklist

Use strong consistency where money and inventory correctness require it. Discovery can converge eventually, while the quote, local reservation transaction, and supplier confirmation each enforce a separate guarantee.

<div class="table-scroll" role="region" aria-label="Consistency contract" tabindex="0">

| Data | Consistency |
| --- | --- |
| Hotel search metadata | Eventual |
| Search index | Eventual |
| Availability cache | Eventual |
| Search displayed price | Eventual or bounded staleness |
| Quote | Fresh validation |
| Local inventory hold | Strong |
| Reservation state | Strong |
| Outbox with reservation | Same strong transaction |
| Supplier feed | Eventually reconciled |
| Supplier booking | External authority |

</div>

1. Keep broad search joins off the booking primary.
2. Use OpenSearch to retrieve candidates and derived inventory reads to evaluate offers.
3. Model sellable inventory as a RoomType pool and leave physical room assignment to the PMS.
4. Share the room pool across rate plans.
5. Keep supplier stock separate where the upstream pools can overlap.
6. Revalidate discovered offers at quote and booking time.
7. Commit inventory changes before making a supplier RPC.
8. Treat a supplier timeout as an unknown outcome until reconciled.
9. Retry supplier calls only with a stable reference and a proven idempotency guarantee, or after definitive reconciliation establishes that it is safe.
10. Give holds a TTL and require a definitive supplier outcome before releasing a hold tied to an ambiguous attempt.
11. Apply supplier event versions atomically so late or duplicate events cannot regress local state.
12. Treat the local inventory database as an operational replica for shared supply and the supplier as the booking authority.
