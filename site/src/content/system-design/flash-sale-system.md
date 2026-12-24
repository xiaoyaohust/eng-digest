---
title: "Flash Sale System Design: Traffic Funnels, Redis Gates, and Hot-Row Batching"
description: "How to sell 10,000 discounted items to 2.5 million simultaneous buyers without overselling: reject about 98% of a 1M RPS spike with stateless layers, admit the rest through a Redis Lua gate, and let batched PostgreSQL transactions decide who actually bought."
date: 2026-12-24
topic: "Real-Time Systems"
level: [staff, principal]
tags: [system-design, flash-sale, inventory, redis, kafka, postgresql, idempotency, payments]
featured: true
draft: false
socialImage:
  src: "/social/flash-sale-system.png"
  alt: "Flash Sale System Design. Traffic funnels, Redis gates, and hot-row batching."
  width: 1200
  height: 630
---

At the moment a flash sale opens, buyers click at about 1M requests per second, and the most popular item has 10,000 units. Millions of people press the same button in the same few seconds. The system must never sell unit 10,001, must hold every buyer to a purchase limit, must give each winner ten minutes to pay, and must put unpaid stock back on sale without ever releasing something that was already paid for.

Two instincts lead in opposite directions here. One is to write every click straight to the database, where a single inventory row handles a few hundred transactions per second and the connection pool dies first. The other is to let Redis decide everything, which is fast and atomic right up to the first failover, when acknowledged decrements disappear and the new primary sells them again.

The design below uses cheap, stateless layers to turn away about 98% of requests and spends its correctness budget on the few that remain. One division of labor runs through all of it: **Redis rejects quickly, and PostgreSQL decides who bought.** If Redis is wrong, a few extra people get through the gate and the database stops them. That is an awkward moment for those users, but it is never an oversell.

1. A CDN, a waiting room, and stateless gateway checks cut 1M RPS to at most 50K RPS before any stateful component is touched.
2. A Redis Lua script admits roughly as many units as there are in stock and rejects everyone else in one round trip.
3. Kafka, partitioned by SKU, lets a worker commit about 200 orders with one update to the inventory row, which lifts a single SKU from a few hundred orders per second to several thousand.
4. Inventory, purchase quota, order, and outbox rows share one shard, so one local transaction covers all of them.
5. Payment and expiry compete through a conditional update on the same order row. Exactly one wins, and money is captured only after payment wins.

## 1. Requirements and scope

### Functional priorities

<div class="table-scroll" role="region" aria-label="Functional priorities" tabindex="0">

| Priority | Capability | Scope |
| --- | --- | --- |
| P0.1 | Purchase without overselling | A click on "Buy" reserves stock and creates an order awaiting payment. At no instant may reserved plus sold units exceed total stock. |
| P0.2 | Per-user limit and idempotency | Each user can buy at most `L` units of a SKU, for example 2. Double clicks, several devices, and retries cannot break the limit or create a second order. |
| P0.3 | Timed payment and release | Payment is due within 10 minutes. Unpaid stock becomes sellable again, and a paid order is never released by mistake. |
| P1.1 | Fair waiting room | Control the rate at which buyers enter the purchase path so that neither network speed nor click count improves anyone's odds. |
| P1.2 | Sale page and stock display | Show price, countdown, and one of three stock states: available, temporarily held, or sold out. |
| P2.1 | Bot and fraud defense | Stop scripts and bulk-registered accounts. |
| P2.2 | Operational controls | Sale configuration, prewarming, pause, and adding stock. |
| P3 | Out of scope | Coupon stacking, multi-item carts, returns, logistics, sale reminders, and stock allocation across warehouses. |

</div>

### Three questions that change the design

Most clarifying questions adjust a number. These three change which components exist.

<div class="table-scroll" role="region" aria-label="Questions that change the design" tabindex="0">

| Question | Assumption here | If the answer is the opposite |
| --- | --- | --- |
| Can we oversell slightly and compensate? | No. These are physical goods. | For virtual vouchers, Redis can be the inventory truth directly, which removes the queue and the batched database writes. |
| Is the limit per SKU or for the whole sale? | Per SKU. | With a sale-wide limit, quota and inventory no longer share a shard and need cross-shard coordination (section 8). |
| Will users accept 1 to 3 seconds of "processing"? | Yes. | Without that, drop the queue, write synchronously, and split the inventory into several rows (section 5). |

</div>

### Non-functional requirements

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Concern | Target |
| --- | --- |
| Correctness | `available + reserved + sold = total` always holds, and the purchase limit cannot be broken. |
| Peak traffic | 1M RPS of purchase clicks for about 10 seconds. |
| Purchase latency | P99 of 200 ms to answer "accepted" or "not this time". |
| Final result latency | P99 of 3 seconds for an accepted request to learn whether it bought anything. |
| Tolerance for underselling | Brief underselling is allowed. Unpaid stock is sellable again within 2 minutes of expiring. |
| Availability | 99.99% for the sale page and waiting room. The purchase path chooses consistency first and stops accepting orders when the database is unavailable. |
| Durability | An order the user was told they won survives the loss of one availability zone. |
| Isolation | The sale has its own Redis, Kafka topics, and databases, so it cannot slow down ordinary checkout. |

</div>

## 2. Capacity: a funnel and a hot row

The planning case is one sale with 100 SKUs and 10,000 units each, or 1 million units. Five million people take part and click twice on average in the first 10 seconds. The hottest SKU attracts 2.5 million of them, half of all traffic.

### The traffic funnel

<div class="table-scroll" role="region" aria-label="Traffic funnel estimates" tabindex="0">

| Layer | Calculation | Peak |
| --- | --- | --- |
| Sale page reads | 5M users × 10 refreshes / 300 s, with a 5× peak factor | ~1M QPS, all served by the CDN |
| Purchase clicks | 5M × 2 / 10 s | 1M RPS, of which 500K for the hottest SKU |
| Admitted to the Purchase API | Capped at 10K/s per SKU and 50K/s for the sale | 50K RPS |
| Passed by the Redis gate | Total roughly equals stock | ~1M over the whole sale |
| Written to the database | 1M units sold over about 60 s | 17K orders/s on average, designed for 40K orders/s |

</div>

Going from 1M RPS to 17K orders per second means that about 98% of traffic has to be rejected before it reaches a stateful component.

### The hot row is the real bottleneck

The stock of one SKU is one row. An update holds that row's lock for the round trips inside the transaction plus a commit that replicates synchronously to another availability zone, about 2 to 5 ms in total. Committing one order at a time therefore caps a SKU at 200 to 500 transactions per second. Selling 10,000 units would take 20 to 50 seconds, far from the 3-second target.

If one transaction carries 200 orders and takes about 20 ms, the theoretical rate is 10K orders per second. This design plans on half of that, 5K orders per second per SKU.

The schema and SQL from this article were also timed on a 2-core test machine. Treat the results as orders of magnitude only, and measure again on production hardware with synchronous replication before launch.

<div class="table-scroll" role="region" aria-label="Measured throughput for one SKU" tabindex="0">

| Method | Throughput for one SKU |
| --- | --- |
| One order per transaction, 3 ms of added commit latency, 20 concurrent clients | ~190 orders/s |
| 200 orders per transaction, one worker | ~14,500 orders/s |
| Redis gate Lua script on one key | ~120,000 calls/s |

</div>

More machines cannot fix a single row that must be updated serially. Batching can. That is the first reason this design has a queue. Absorbing the spike is the second.

<figure>
  <div role="region" aria-label="Traffic funnel and hot-row batch commit pipeline" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/traffic-funnel-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-system/traffic-funnel-en.svg" width="1000" height="1010" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: a funnel narrows from 1M RPS of purchase clicks to 50K RPS after the gateway and waiting room, about 1M passes in total through the Redis gate, and 17K to 40K orders per second written across 8 shards; about 98 percent is rejected before stateful components. Middle: committing one order at a time gives 190 to 500 orders per second because each commit holds the row lock for 2 to 5 ms, while 200-order batches are planned at 5K and measured at about 14.5K. Bottom: the order worker locks the inventory row, drops redelivered orders, reads user quota, decides in memory by offset and writes back with unnest, commits, writes the result key, and only then commits the Kafka offset." /></a>
  </div>
  <figcaption>Figure 1. Stateless layers remove about 98% of the traffic. What remains is limited by one row lock per SKU, so the worker spreads the cost of one synchronous commit over 200 orders.</figcaption>
</figure>

### Storage and machines

<div class="table-scroll" role="region" aria-label="Storage and machine estimates" tabindex="0">

| Item | Calculation | Result |
| --- | --- | --- |
| Data per sale | 1M orders × ~1 KB (order, quota, payment, outbox) | 1 GB, or ~6 GB with indexes and three replicas |
| Database shards | 40K orders/s ÷ 5K orders/s per shard | 8 primaries |
| Kafka ingest | 50K/s × 300 B | 15 MB/s, which is small |
| Redis memory | 1M orders × 2 entries × ~100 B | 200 MB |
| Result polling | Worst case 50K/s × 3 s in flight × 1 poll/s | 150K QPS, served by Redis |
| API Gateway | 1M RPS ÷ 20K per machine, doubled for headroom | ~100 machines |

</div>

Storage is not a constraint. The rest of the design is about the funnel and the row.

## 3. High-level architecture

A purchase waits only until Kafka confirms that the request is durable. Everything after that point runs in the background and the client polls for the outcome. Payments take a different route and write to the database synchronously.

<figure>
  <div role="region" aria-label="High-level flash sale architecture with the synchronous and asynchronous boundary" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-system/architecture-en.svg" width="1000" height="1190" loading="lazy" decoding="async" style="min-width: 760px;" alt="A client reads static pages and admission JSON from a CDN and sends admitted purchases to an API gateway that authenticates, rate limits, and checks tickets without state. The Purchase API calls the Redis gate, then produces to the Kafka purchase-request topic, where the synchronous part ends. An order worker reads batches of 200 and writes one transaction to PostgreSQL, sharded by sale and SKU, holding sale_items, inventory, user_quota, orders, payments, and outbox. Change data capture publishes to the Kafka order-events topic, which feeds slot return to the Redis gate, fulfillment, notification, and the my-orders view. On the right, the Payment Service exchanges calls with the payment provider and writes to PostgreSQL synchronously, and an expiry worker releases unpaid stock." /></a>
  </div>
  <figcaption>Figure 2. Solid teal arrows are synchronous. The purchase path becomes asynchronous once Kafka acknowledges the write, while the payment path on the right stays synchronous down to the database. Dashed orange arrows run in the background.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility | When it fails |
| --- | --- | --- |
| CDN / Edge | Static page, item state JSON, and the admission threshold file | The display goes stale. Correctness is unaffected. |
| API Gateway | Authentication, per-user rate limits, stateless ticket validation | Requests are rejected outright. |
| Purchase API | Calls the gate, produces to Kafka, returns 202, serves polling | The client retries with the same idempotency key. |
| Redis Gate | Remaining admission slots per SKU, fast rejection | It may admit too many or too few. It cannot cause an oversell. |
| Kafka `purchase-request` | Partitioned by SKU; turns concurrent requests into an ordered stream that can be batched | Users wait longer while a backlog drains. |
| Order Worker | Processes one batch per transaction and decides who bought | It replays after a restart and deduplicates by `order_id`. |
| PostgreSQL | The only source of truth for inventory, quota, orders, and payments | The system stops accepting new purchases. |
| Payment Service | Creates payments, handles PSP webhooks, moves orders to paid | Webhook retries or active queries fill the gap. |
| Expiry Worker | Finds overdue unpaid orders and releases stock and quota | Release slows down and the sale briefly undersells. |
| Kafka `order-events` | Produced from the outbox; returns gate slots and feeds downstream systems | Downstream systems lag. Orders are unaffected. |

</div>

### Where synchronous ends

- **Synchronous:** click → Gateway → Redis gate → successful Kafka write (`acks=all`) → 202. If the gate is empty, the client gets `SOLD_OUT` right here.
- **Asynchronous:** the worker writes the batch to the database while the client polls, usually for 1 to 2 seconds.
- **Synchronous:** a payment webhook writes directly to the database and never enters the `purchase-request` queue. Payments arrive at a few dozen per second per SKU, so there is no hot-row problem to solve, and the direct write removes a stage of delay.
- **Asynchronous:** returning gate slots, fulfillment, notifications, and the "my orders" view are all driven by outbox events.

### Why two topics

`purchase-request` carries commands: "please process this". Only the Order Worker consumes it. `order-events` carries facts: "this already happened". It has many consumers. The two need different retention, different partition counts, and different lag alerts, so sharing one topic would force every setting to be a compromise.

## 4. Data model

### Shard by SKU, where the contention is

A purchase has to deduct stock, consume quota, create an order, and write an outbox row, and all four must succeed or fail together. Sharding by `(sale_id, sku_id)` puts the related rows of all four tables on the same shard, so one local ACID transaction is enough.

```text
vshard   = hash(sale_id, sku_id) % 1024
order_id = 'v' + vshard + '-'
           + hash128(sale_id, sku_id, user_id, idempotency_key)
```

- **The ID carries its own route.** Polling and payment can find the shard from `order_id` alone, with no broadcast and no lookup table.
- **The ID is derived from the idempotency key.** A retried request produces the same ID, and the primary key removes the duplicate.
- **Placement can be manual.** The mapping from `vshard` to physical database is a table we control. Sale items are known in advance, so the 100 SKUs can be spread evenly over 8 databases and two bestsellers never land together by accident.

The cost is that "my orders", a query by `user_id`, would touch every shard. The `order-events` stream feeds an order view in the main site, sharded by `user_id`, that may lag by a few seconds.

Sharding by `user_id` instead would make the purchase limit easy and turn every stock deduction into a cross-shard transaction, with all of them still fighting over the same inventory row. The transaction boundary belongs on the side that is hot.

### `sale_items`: configuration

```sql
CREATE TABLE sale_items (
  sale_id        BIGINT,
  sku_id         BIGINT,
  price_minor    BIGINT NOT NULL,       -- smallest currency unit
  currency       CHAR(3) NOT NULL,
  per_user_limit INT NOT NULL,
  start_at       TIMESTAMPTZ NOT NULL,
  end_at         TIMESTAMPTZ NOT NULL,
  status         TEXT NOT NULL,         -- SCHEDULED | LIVE | PAUSED | ENDED
  version        BIGINT NOT NULL DEFAULT 0,
  PRIMARY KEY (sale_id, sku_id)
);
```

This is separate from `inventory` because workers hold the inventory row's lock almost continuously during a sale. If `status` lived on that row, an operator pressing Pause would queue behind the very traffic they are trying to stop.

### `inventory`: the truth about stock

```sql
CREATE TABLE inventory (
  sale_id   BIGINT,
  sku_id    BIGINT,
  total     INT NOT NULL,
  available INT NOT NULL,               -- can be sold
  reserved  INT NOT NULL,               -- held, awaiting payment
  sold      INT NOT NULL,               -- paid
  PRIMARY KEY (sale_id, sku_id),
  CHECK (available >= 0 AND reserved >= 0 AND sold >= 0),
  CHECK (available + reserved + sold = total)
);
```

The two `CHECK` constraints are the last line of defense. Even if application code has a bug, the database refuses to commit a transaction that oversells.

### `user_quota`: the purchase limit

```sql
CREATE TABLE user_quota (
  sale_id  BIGINT,
  sku_id   BIGINT,
  user_id  BIGINT,
  held_qty INT NOT NULL CHECK (held_qty >= 0),  -- unpaid + paid
  PRIMARY KEY (sale_id, sku_id, user_id)
);
```

A `UNIQUE (sku_id, user_id)` constraint on `orders` looks simpler and fails twice. With a limit of 2, a user may place two orders of 1 unit each, which the constraint forbids. And after an order expires the user should be able to try again, which the constraint also blocks.

### `orders` and `payments`

```sql
CREATE TABLE orders (
  order_id        TEXT PRIMARY KEY,
  sale_id         BIGINT NOT NULL,
  sku_id          BIGINT NOT NULL,
  user_id         BIGINT NOT NULL,
  qty             INT NOT NULL,
  amount_minor    BIGINT NOT NULL,      -- price snapshot at order time
  status          TEXT NOT NULL,
  reject_reason   TEXT,                 -- SOLD_OUT | LIMIT_REACHED | PAUSED
  created_at      TIMESTAMPTZ NOT NULL,
  expires_at      TIMESTAMPTZ,          -- database write time + 10 minutes
  paid_payment_id TEXT,                 -- which payment won
  paid_at         TIMESTAMPTZ
);
CREATE INDEX orders_expiry ON orders (sale_id, sku_id, expires_at)
  WHERE status = 'PENDING_PAYMENT';

CREATE TABLE payments (
  payment_id    TEXT PRIMARY KEY,       -- same vshard prefix as the order
  order_id      TEXT NOT NULL,
  psp_ref       TEXT UNIQUE,
  amount_minor  BIGINT NOT NULL,
  status        TEXT NOT NULL,
  next_retry_at TIMESTAMPTZ
);
CREATE INDEX payments_retry ON payments (next_retry_at)
  WHERE status IN ('INITIATED', 'CAPTURE_PENDING',
                   'VOID_PENDING', 'REFUND_PENDING');
```

```text
orders:    (new) ---> REJECTED
             |
             v
       PENDING_PAYMENT ---> EXPIRED       (timeout, stock released)
             |
             v
            PAID ---------> CANCELED      (capture failed for good)

payments:  INITIATED ---> CAPTURE_PENDING ---> CAPTURED
             |
             +----------> VOID_PENDING -----> VOIDED
             |
             +----------> REFUND_PENDING ---> REFUNDED
```

`orders_expiry` is a partial index that contains only unpaid orders. An order leaves the index as soon as it is paid or expires, so the index tracks orders in flight and does not grow with history. `payments_retry` does the same for payments that still need work.

Rejected requests get a `REJECTED` row too, so polling always finds a definite answer in the database. The row count stays bounded because the gate has already limited what reaches this point to roughly the size of the stock.

### `outbox`

```sql
CREATE TABLE outbox (
  event_id      TEXT PRIMARY KEY,       -- 'released:' + order_id; repeats conflict
  event_type    TEXT NOT NULL,          -- OrderCreated | OrderRejected | OrderPaid | StockReleased
  partition_key TEXT NOT NULL,          -- sku_id
  payload       JSONB NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL
);
```

The event ID is built from the event kind and the order ID, so writing the same event twice violates the primary key instead of producing a second event.

### Redis keys

<div class="table-scroll" role="region" aria-label="Redis keys" tabindex="0">

| Key | Type | Content |
| --- | --- | --- |
| `gate:{sale:sku}` | integer | How many more units may be admitted |
| `held:{sale:sku}` | hash | `user_id` → units admitted |
| `seen:{sale:sku}` | hash | `order_id` → quantity, changed to `R` once returned |
| `result:{order_id}` | string | `PROCESSING` (TTL 60 s) or the final result (TTL 5 s) |

</div>

The braces are Redis Cluster hash tags. They place the first three keys in the same slot, which is what allows one Lua script to operate on all of them.

## 5. Technology choices and their costs

### Where the inventory truth lives

Each of these four options can support a working flash sale. They differ in what they make you pay.

<div class="table-scroll" role="region" aria-label="Inventory store comparison" tabindex="0">

| | Redis as truth | PostgreSQL sharded by SKU (chosen) | DynamoDB | Spanner / CockroachDB |
| --- | --- | --- | --- | --- |
| Throughput for one SKU | ~100K/s | A few hundred one at a time, ~5K/s batched | At most 100 actions per transaction, so ~49 orders per batch and up to several thousand/s | Lower one at a time; also needs batching |
| Four changes, one atomic step | Possible in Lua, but orders are not in Redis | One local transaction | `TransactWriteItems` | One transaction, even across shards |
| Primary failure | May lose acknowledged decrements | Synchronous replication, nothing lost | Nothing lost | Nothing lost |
| Finding expired orders | ZSET | Partial index | Needs a GSI, eventually consistent | Secondary index |
| Reconciling a SKU | Needs a separate program | One SQL statement, one snapshot | Needs an export or a scan | One SQL statement |
| Main cost | Risk of overselling | You operate the sharding | Conflicts on the hot item cancel whole batches | Higher commit latency and price |

</div>

**Why Redis is not the truth.** Redis is fast enough and atomic enough. Failover is the problem. Replication is asynchronous, so a primary can acknowledge a decrement and die before copying it, and the promoted replica keeps selling from a larger number. The Redis documentation says plainly that Redis Cluster does not guarantee strong consistency and that `WAIT` does not turn it into a strongly consistent store. At 10,000 admissions per second and 100 ms of replication lag, one failover could oversell about 1,000 units.

**Why PostgreSQL over DynamoDB.** DynamoDB meets the throughput target. Two things decide against it here.

- Payments and expiries update the same inventory row. A DynamoDB transaction that meets a concurrent change is canceled as a whole, so a single payment can force a 49-order batch to start over. A PostgreSQL row lock makes the later transaction wait a few milliseconds and then continue, with no work thrown away.
- The core invariant is "the inventory row equals the sum of the order rows". PostgreSQL checks it with `CHECK` constraints and a `GROUP BY` inside one snapshot. DynamoDB needs application code and an offline scan.

For a team that cannot operate databases, or for sales whose size varies wildly, DynamoDB is the better choice, with more complicated retries and reconciliation accepted as the price.

**When to move to Spanner or CockroachDB.** Two requirements justify it: a purchase limit that spans SKUs, such as 2 items for the whole sale, or stock that several regions must write at once. Cross-shard commit latency is then unavoidable, and the database's own transactions are more reliable than a handwritten TCC protocol.

### Is the queue necessary?

<div class="table-scroll" role="region" aria-label="Synchronous writes versus batched queue" tabindex="0">

| | Synchronous database write | Kafka plus batch worker (chosen) |
| --- | --- | --- |
| User experience | One response with the final result | 202 first, then 1 to 2 seconds of polling |
| How it beats the single row | Split stock into 20 to 50 rows | Merge 200 orders into one row update |
| Cost of that approach | Fragmented leftovers: with 1 unit left in each row, a request for 2 fails and has to probe row by row | One more component and one more stage of delay |
| Traffic bursts | Occupy API threads and database connections | Pile up in Kafka while database load stays level |
| Best fit | Up to a few hundred units per SKU | 10,000 or more units per SKU, with several bestsellers opening together |

</div>

With only 300 units in stock, committing one order at a time finishes in a second or two. In that case, remove Kafka and write synchronously.

### Why Kafka

<div class="table-scroll" role="region" aria-label="Queue comparison" tabindex="0">

| | Kafka (chosen) | SQS FIFO | Redis Streams |
| --- | --- | --- | --- |
| Order within a SKU | Partition | Message group | One stream per SKU |
| Messages per fetch for one SKU | Hundreds | At most 10 | Hundreds |
| Loss after acknowledgement | `acks=all` with `min.insync.replicas=2` survives one broker failure | None | Lost together with the gate |
| Operations | Heavier | Lightest | Light |

</div>

Batch size sets the throughput of a SKU directly. SQS FIFO returns at most 10 messages at a time and holds back the next batch of a group until the current one finishes. At 15 ms per batch that is about 700 orders per second, or 15 seconds for 10,000 units. Kafka hands over 200 at once and finishes in 2 to 3 seconds. If a 20-second result were acceptable, SQS would be the better pick because there is no cluster to run.

### Consistency by data type

<div class="table-scroll" role="region" aria-label="Consistency choices" tabindex="0">

| Data | Consistency | Reason |
| --- | --- | --- |
| Inventory, quota, order state | Strong: `READ COMMITTED` plus row locks | An error here is an oversell or a double charge. |
| Redis gate | Approximate, drift allowed | The database decides again. |
| Stock state on the page | 1 to 2 seconds behind | It only affects display. |
| My orders, notifications | Eventually consistent | The outbox guarantees delivery in the end. |

</div>

## 6. External API

### Item and sale state

```http
GET /v1/sales/{sale_id}/items/{sku_id}          CDN, TTL 1s

200 { "price_minor": 1999, "currency": "USD", "per_user_limit": 2,
      "start_at": "...", "server_time": "...",
      "stock_state": "AVAILABLE" }   // AVAILABLE | HELD_OUT | SOLD_OUT
```

`HELD_OUT` means every unit is reserved but some are still unpaid, so waiting is worthwhile. `SOLD_OUT` means `sold = total`, and the user can leave.

### Waiting room

```http
POST /v1/sales/{sale_id}/items/{sku_id}/ticket       before the sale, login required
200 { "ticket": "<signed: sale, sku, user_id, issued_at>" }

GET  /v1/sales/{sale_id}/items/{sku_id}/admission    CDN, TTL 1s, same body for everyone
200 { "seed": "...", "threshold": 0.0042,
      "state": "OPEN", "next_poll_ms": 3000 }
```

### Purchase

```http
POST /v1/sales/{sale_id}/items/{sku_id}/orders
Idempotency-Key: 7f3c...
X-Sale-Ticket: <ticket>
{ "qty": 1 }

202 { "order_id": "v0417-9ab2...", "status": "PROCESSING",
      "poll_after_ms": 500 }
```

`user_id` comes from the login session, never from the body. Otherwise anyone could burn someone else's quota.

<div class="table-scroll" role="region" aria-label="Purchase status codes" tabindex="0">

| Status | Meaning | What the client does |
| --- | --- | --- |
| 202 | Accepted, not yet bought | Poll |
| 200 | Repeat of an idempotency key whose result is known | Show the result |
| 403 `NOT_ADMITTED` | Not this user's turn yet | Wait for `next_poll_ms` |
| 409 `SOLD_OUT` / `LIMIT_REACHED` | No stock, or the limit is reached | Stop |
| 429 | Too many requests | Back off |
| 503 | Gate or Kafka unavailable | Retry with the same idempotency key |

</div>

### Order status and payment

```http
GET  /v1/orders/{order_id}
200 { "status": "PENDING_PAYMENT", "amount_minor": 1999, "expires_at": "..." }
200 { "status": "REJECTED", "reason": "SOLD_OUT" }

POST /v1/orders/{order_id}/payments
201 { "payment_id": "v0417-c01d...", "psp_client_secret": "..." }

POST /v1/webhooks/psp                                called by the PSP, signature verified
```

Card numbers go from the client directly to the payment service provider (PSP) and never pass through these services.

## 7. P0.1 Purchase without overselling

2.5 million people want 10,000 units. Writing each request to the database exhausts the connection pool, and relying on Redis alone loses decrements during failover. So the decision is made twice. The Redis script reduces millions of requests to about 10,000. The Order Worker then takes 200 messages at a time and, in one transaction, locks the inventory row, decides, writes the orders, and deducts the stock. The guarantee against overselling comes from the row lock and the `CHECK` constraints in that second step, and it does not depend on whether Redis was right.

### Step 1: reject without state

The Gateway verifies the login and the ticket, allows one request per user per second, and caps each SKU at 10K/s. A rejected request never touches Redis.

### Step 2: the Redis gate

```lua
-- KEYS: gate, held, seen     ARGV: order_id, user_id, qty, limit
if redis.call('HEXISTS', KEYS[3], ARGV[1]) == 1 then return 'DUP' end
local left = redis.call('GET', KEYS[1])
if not left then return 'NOT_READY' end
local qty  = tonumber(ARGV[3])
local held = tonumber(redis.call('HGET', KEYS[2], ARGV[2]) or '0')
if held + qty > tonumber(ARGV[4]) then return 'LIMIT' end
if tonumber(left) < qty then return 'SOLD_OUT' end
redis.call('DECRBY', KEYS[1], qty)
redis.call('HINCRBY', KEYS[2], ARGV[2], qty)
redis.call('HSET', KEYS[3], ARGV[1], qty)
return 'OK'
```

The tempting shortcut is `DECR`, followed by `INCR` when the result is negative. It has two holes. If the process dies between the two commands, the counter stays too low forever and the sale undersells. And after the item sells out, a flood of requests drives the counter deep below zero, so returning one unit leaves it negative and nobody can buy that unit. The script checks before it deducts, so the counter never goes negative.

### Step 3: Kafka, then 202

The order of operations is fixed: write `result:{order_id} = PROCESSING` with `SET NX`, then produce to Kafka with `key = sku_id` and `acks=all`, and return 202 only after Kafka confirms.

`PROCESSING` has to be written first. Without it, every poll for an order that is still in the queue would miss Redis and fall through to the database. It also has to use `NX` and precede the produce, because otherwise a fast worker could write the final result and the API would then overwrite it with `PROCESSING`.

### Step 4: one transaction per batch

A SKU lives in exactly one partition, and the worker handles a batch in offset order.

```sql
BEGIN;                                  -- READ COMMITTED

-- (1) lock this SKU and read its configuration
SELECT i.available, s.status, s.per_user_limit, s.price_minor
FROM inventory i JOIN sale_items s USING (sale_id, sku_id)
WHERE i.sale_id = :sale AND i.sku_id = :sku
FOR UPDATE OF i;

-- (2) messages redelivered by Kafka: skip orders that already exist
SELECT order_id FROM orders WHERE order_id = ANY(:order_ids);

-- (3) quota already held by the users in this batch
SELECT user_id, held_qty FROM user_quota
WHERE sale_id = :sale AND sku_id = :sku AND user_id = ANY(:user_ids);

-- decide in memory, in offset order:
--   order_id already seen in this batch  -> skip
--   status is not LIVE                   -> REJECTED (PAUSED)
--   held + qty > limit                   -> REJECTED (LIMIT_REACHED)
--   available < qty                      -> REJECTED (SOLD_OUT)
--   otherwise accept, and update held and available in memory

-- (4) write everything back in bulk
INSERT INTO orders (order_id, sale_id, sku_id, user_id, qty, amount_minor,
                    status, reject_reason, created_at, expires_at)
SELECT d.order_id, :sale, :sku, d.user_id, d.qty, d.amount_minor,
       d.status, d.reject_reason, now(),
       CASE WHEN d.status = 'PENDING_PAYMENT'
            THEN now() + INTERVAL '10 minutes' END
FROM unnest(:d_order_ids, :d_user_ids, :d_qtys, :d_amounts,
            :d_statuses, :d_reasons)
  AS d(order_id, user_id, qty, amount_minor, status, reject_reason);

INSERT INTO user_quota (sale_id, sku_id, user_id, held_qty)
SELECT :sale, :sku, t.u, t.q
FROM unnest(:users, :user_qtys) AS t(u, q)            -- merged per user
ON CONFLICT (sale_id, sku_id, user_id)
DO UPDATE SET held_qty = user_quota.held_qty + EXCLUDED.held_qty;

UPDATE inventory
SET available = available - :taken, reserved = reserved + :taken
WHERE sale_id = :sale AND sku_id = :sku;

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
SELECT e.event_id, e.event_type, CAST(:sku AS TEXT), e.payload, now()
FROM unnest(:event_ids, :event_types, :payloads)
  AS e(event_id, event_type, payload);

COMMIT;
```

After the commit, the worker writes `result:{order_id}`, and only then commits the Kafka offset. In the opposite order, a crash in between would lose messages. In this order the worst case is a replay, and replays are idempotent.

### Step 5: polling

`GET /v1/orders/{order_id}` reads `result:{order_id}` from Redis first. If the key is missing, the `vshard` inside the ID leads to the right shard and a primary-key read:

```sql
SELECT status, reject_reason, amount_minor, expires_at
FROM orders
WHERE order_id = :order_id AND user_id = :login_user;
```

If neither place has a record, the API returns 404 and the client repeats the POST with its original idempotency key.

A 202 is not a purchase. Only `PENDING_PAYMENT`, committed in the database, means the user got the item. Until then the interface says "Confirming your order" and never "Congratulations". When the gate and the database disagree, a few users go from `PROCESSING` to `REJECTED`, and product copy has to be written with that in mind.

### When the gate deducts and Kafka never hears about it

If the produce call fails, or the API process dies right after the Lua script, a slot is taken and no order exists. Two mechanisms cover this.

- **The client retries.** It never got a 202, so it repeats the request with the same idempotency key. The `order_id` is the same and the script returns `DUP`. When the API sees `DUP` and there is no final result yet, it produces to Kafka again. If the first message did arrive, step (2) of the worker filters the duplicate.
- **The client gives up.** A calibration job repairs the leak. When a SKU's consumer lag has been 0 twice in a row and the gate differs from the database's `available`, the job runs `SET gate = available`. It may let a few extra requests through at that moment, and the database stops them.

The easy mistake is to treat `DUP` as success and return immediately. The message is then lost for good and the user watches "processing" forever.

<figure>
  <div role="region" aria-label="Redis gate atomicity, failure recovery, and slot return" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/redis-gate-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-system/redis-gate-en.svg" width="1000" height="1090" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: the gate, held, and seen keys share a hash tag and therefore one Redis Cluster slot. The Lua script checks duplicate, readiness, limit, and stock before it deducts, so the counter never goes negative. Middle: the API writes PROCESSING with SET NX, produces to Kafka with acks=all, and returns 202; if the produce fails, the client retries with the same key, the script returns DUP, and the API produces again because there is no final result. Bottom: StockReleased and OrderRejected events run the return script, which marks seen as R and adds the slot back for expired, limit, and paused orders but not for sold-out rejections. A calibration job sets the gate to the database's available count after consumer lag is zero twice in a row." /></a>
  </div>
  <figcaption>Figure 3. The gate is allowed to drift, and every way it can drift has a repair: DUP retries recover lost messages, the return script is idempotent through the R marker, and calibration resets the counter from the database once the queue is empty.</figcaption>
</figure>

### Why the database still needs `FOR UPDATE`

Kafka assigns a partition to one consumer in a group, but during a rebalance the old consumer may not have stopped yet, and two processes can work on the same batch. The row lock makes the second transaction wait. Once it gets the lock, step (2) sees the orders the first one wrote and skips them.

`READ COMMITTED` is sufficient because every transaction that changes stock or quota takes the `inventory` row lock first, so work on one SKU is already serial. Each statement gets a fresh snapshot, which means a read issued after the lock is granted sees the latest commit. Under `REPEATABLE READ`, the snapshot can be fixed before the wait ends, and the transaction then fails with a serialization error. On a hot row that turns into constant retries.

### Failure modes

<div class="table-scroll" role="region" aria-label="Purchase failure modes" tabindex="0">

| Failure | Effect | Handling |
| --- | --- | --- |
| Redis failover loses some decrements | The gate admits too many | The database answers `SOLD_OUT`. No oversell. |
| Redis is completely unavailable | Nobody can be admitted | Return 503 and stop accepting. On recovery, wait for lag to reach zero and rebuild all three keys from `inventory`, `user_quota`, and `orders`. |
| Worker crashes after commit, before writing the result | Polling temporarily finds no result | The replayed message skips the database write and fills in the result. `PROCESSING` also expires after 60 seconds, and polling falls back to the database. |
| One bad message fails the whole batch | The SKU is stuck | Retry by bisecting the batch until the single message is found, send it to a DLQ, and write a failure to its result key. |
| Database primary fails | The worker pauses | Kafka keeps the messages. Work resumes on the synchronous replica and users wait longer. |
| Kafka is unavailable | Purchases cannot be accepted | Return 503. Do not fall back to direct database writes, because the burst would take the database down. |

</div>

### Scaling

- **One SKU.** The limit is the `inventory` row. Raise the batch size from 200 to 500 first, then place the worker in the same availability zone as the database to shorten round trips. Beyond roughly 10K orders per second for a single SKU, split its stock into 4 to 8 rows with one partition each and accept that leftovers have to be merged.
- **Many SKUs.** Add partitions and shards; this scales linearly. Do not use the default hash partitioner. Map 100 SKUs explicitly to 100 partitions so that two bestsellers never slow each other down.
- **Redis.** One key handles about 100K operations per second and admission caps each SKU at 10K/s, so it is not a bottleneck. If admission control fails, each API instance caches `SOLD_OUT` locally for 1 second to keep the post-sellout traffic off Redis. It cannot be cached for longer, because released stock comes back.

## 8. P0.2 Purchase limits and idempotency

These two are often confused. Idempotency means the same request sent many times counts once. A purchase limit means different requests from the same person add up to at most `L`. The `order_id` primary key provides the first and `user_quota.held_qty` provides the second. Both are decided inside the transaction from section 7, and Redis `seen` and `held` only reject early.

With a limit of 2 and one unpaid unit already held:

<div class="table-scroll" role="region" aria-label="Quota and idempotency scenarios" tabindex="0">

| Request | Idempotency key | Quantity | Result |
| --- | --- | --- | --- |
| Phone retries the previous order | K1 (old) | 1 | Same `order_id`, returns the original order |
| Laptop buys 1 more | K2 (new) | 1 | `held` goes from 1 to 2, accepted |
| Tablet buys 1 more | K3 (new) | 1 | 2 + 1 > 2, `LIMIT_REACHED` |
| Another try after the first order expires | K4 (new) | 1 | Expiry lowered `held` to 1, accepted |

</div>

The lookup behind these decisions is step (3) of the batch transaction, a read on the `user_quota` primary key. This query checks that the counters are right:

```sql
SELECT q.user_id, q.held_qty, COALESCE(SUM(o.qty), 0) AS actual
FROM user_quota q
LEFT JOIN orders o
  ON  o.sale_id = q.sale_id AND o.sku_id = q.sku_id
  AND o.user_id = q.user_id
  AND o.status IN ('PENDING_PAYMENT', 'PAID')
WHERE q.sale_id = :sale AND q.sku_id = :sku
GROUP BY q.user_id, q.held_qty
HAVING q.held_qty <> COALESCE(SUM(o.qty), 0);   -- should return 0 rows
```

### Details that break naive versions

- **Two requests from one user in the same batch.** Accumulate `held` in memory in order, and merge the rows per user before writing. PostgreSQL does not let one `INSERT ... ON CONFLICT DO UPDATE` touch the same row twice. It raises an error and the whole batch fails.
- **Reading quota and then writing it.** On its own that is a race. It is safe here because the `inventory` row is already locked, so all quota reads and writes for a SKU are serial. The rule for the codebase is that any transaction modifying `user_quota` must already hold the matching `inventory` row lock, and expiry follows it too.
- **The same key with a different quantity.** The `order_id` is identical, so the first result is returned and the quantity does not change. A stricter API compares `qty` and returns 409 on a mismatch.
- **An old key after the order expired.** The client gets the `EXPIRED` order back, and it does not come back to life. A new click on "Buy" must generate a new key. When a slot is returned, the entry in `seen` changes to `R` instead of being deleted. If it were deleted, a retry with the old key would take another gate slot, the worker would skip the message because the order exists, and the slot would leak.

### A limit for the whole sale

If each user may buy 2 items across all SKUs, quota has to be sharded by `user_id` and no longer shares a shard with inventory. Reserve quota first, then reserve stock, and give the quota back if stock fails, with both steps deduplicated by `order_id`. Reserving quota first keeps the worst case mild: a user is temporarily short one unit of quota, and nothing is oversold. If rules like this multiply, move to a database with cross-shard transactions.

### Failure modes and scaling

- If Redis loses `held`, a user may pass the gate a few extra times. The database rejects them with `LIMIT_REACHED`, and the `OrderRejected` event returns the slot.
- An expired order whose quota was not reduced cannot occur on its own, because both changes are in one transaction. The query above still runs every minute as a safety net.
- `user_quota` is sharded with its SKU and grows by about 1 million rows per sale. It is archived afterwards and is not a bottleneck.

## 9. P0.3 Timed payment and stock release

Payment completes at a third party and the result can arrive minutes later. The hardest moment is minute 10, when a user's payment succeeds just as the system releases the stock. Handled badly, the system either sells a paid item to someone else or charges a user who gets nothing.

Both sides therefore run a conditional update on the same order row and require `status = 'PENDING_PAYMENT'`. The row lock lets only one of them succeed. Payment uses authorize and capture as separate steps: funds are held first and captured only after the order state has been won. The loser voids the authorization, and the user is never charged.

### Flow A: payment

1. The client calls `POST /payments`. The service checks that the order is still `PENDING_PAYMENT` and that `now() < expires_at`, writes a payment in `INITIATED`, and creates an authorize-only payment at the PSP. It uses `payment_id` as the idempotency key and also puts it in the PSP metadata.
2. The user completes authorization on the PSP's page.
3. The PSP sends a webhook. The service verifies the signature, reads `payment_id` from the metadata, routes by `vshard`, and runs this transaction:

```sql
BEGIN;
UPDATE orders
SET status = 'PAID', paid_payment_id = :payment_id, paid_at = now()
WHERE order_id = :order_id AND status = 'PENDING_PAYMENT'
RETURNING sale_id, sku_id, qty;

-- 1 row updated: payment won
UPDATE inventory
SET reserved = reserved - :qty, sold = sold + :qty
WHERE sale_id = :sale AND sku_id = :sku;

UPDATE payments
SET status = 'CAPTURE_PENDING', next_retry_at = now()
WHERE payment_id = :payment_id AND status = 'INITIATED';

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
VALUES ('paid:' || :order_id, 'OrderPaid', CAST(:sku AS TEXT), :payload, now());
COMMIT;
```

4. After the commit, the service calls capture at the PSP and moves the payment to `CAPTURED`. Fulfillment starts from there. A failed capture is found through the `payments_retry` index and retried.

If the first `UPDATE` changes 0 rows, read the order once and branch:

<div class="table-scroll" role="region" aria-label="Payment outcomes when no row was updated" tabindex="0">

| Order state | What happened | Action |
| --- | --- | --- |
| `PAID`, and `paid_payment_id` is this payment | Duplicate webhook | Return 200 and do nothing |
| `PAID`, and `paid_payment_id` is another payment | The user paid twice from two tabs | Set this payment to `VOID_PENDING` |
| `EXPIRED` | Expiry won | Set this payment to `VOID_PENDING` and tell the user they were not charged |

</div>

### Flow B: expiry

The Expiry Worker runs once per second for each SKU:

```sql
BEGIN;
WITH due AS (
  SELECT order_id FROM orders
  WHERE sale_id = :sale AND sku_id = :sku
    AND status = 'PENDING_PAYMENT'
    AND expires_at <= now() - INTERVAL '60 seconds'   -- grace period
  ORDER BY expires_at
  LIMIT 500
  FOR UPDATE SKIP LOCKED
)
UPDATE orders o SET status = 'EXPIRED'
FROM due WHERE o.order_id = due.order_id
RETURNING o.order_id, o.user_id, o.qty;

UPDATE inventory
SET available = available + :sum, reserved = reserved - :sum
WHERE sale_id = :sale AND sku_id = :sku;

UPDATE user_quota q SET held_qty = q.held_qty - t.n
FROM unnest(:users, :sums) AS t(user_id, n)           -- merged per user
WHERE q.sale_id = :sale AND q.sku_id = :sku AND q.user_id = t.user_id;

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
SELECT 'released:' || e.order_id, 'StockReleased', CAST(:sku AS TEXT),
       e.payload, now()
FROM unnest(:expired_ids, :payloads) AS e(order_id, payload);
COMMIT;
```

The scan uses `orders_expiry`, which holds only unpaid orders, so it costs almost nothing when nothing is due. `StockReleased` then travels through CDC into `order-events`, and a consumer returns the gate slot:

```lua
-- KEYS: gate, held, seen     ARGV: order_id, user_id, give_back
local q = redis.call('HGET', KEYS[3], ARGV[1])
if not q or q == 'R' then return 0 end   -- already returned, or lost in a failover
redis.call('HSET', KEYS[3], ARGV[1], 'R')
redis.call('HINCRBY', KEYS[2], ARGV[2], -tonumber(q))
if ARGV[3] == '1' then redis.call('INCRBY', KEYS[1], q) end
return 1
```

An order the database rejected with `SOLD_OUT` passes `give_back = 0`. The database has no stock left, and putting the slot back would only send more people on a wasted trip. Rejections for `LIMIT_REACHED` or `PAUSED`, like expired orders, pass `give_back = 1`.

### Walking through the race

<div class="table-scroll" role="region" aria-label="Payment and expiry race timeline" tabindex="0">

| Time | Payment transaction | Expiry transaction |
| --- | --- | --- |
| T1 | `UPDATE orders ...` locks the row | |
| T2 | | `SELECT ... SKIP LOCKED` skips the row |
| T3 | Commits; the order is `PAID` | |
| T4 | | The next scan no longer finds the row in the index |

</div>

In the other direction, expiry locks the row first and payment waits. When payment gets the lock, PostgreSQL evaluates the `WHERE` clause again against the newest version of the row, finds `EXPIRED`, and updates 0 rows. The payment then takes the void path.

<figure>
  <div role="region" aria-label="Order and payment state machines and the minute-10 race" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/payment-race-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-system/payment-race-en.svg" width="1000" height="1040" loading="lazy" decoding="async" style="min-width: 760px;" alt="Left: the order state machine moves from new to REJECTED or PENDING_PAYMENT, then to PAID or EXPIRED, and from PAID to CANCELED if capture fails for good. The payment state machine moves from INITIATED to CAPTURE_PENDING and CAPTURED, to VOID_PENDING and VOIDED, or to REFUND_PENDING and REFUNDED. Right: two timelines around minute 10. When payment locks the order row first, expiry skips the locked row and the payment is captured. When expiry locks first, payment waits, matches zero rows, and voids the authorization, so the user is not charged. Bottom: the lock order is orders, then inventory, then user_quota, and expiry waits for a 60-second grace period after expires_at." /></a>
  </div>
  <figcaption>Figure 4. Both transactions require PENDING_PAYMENT on the same row, so one of them always finds nothing to update. Capture happens only after the order is PAID, which is why the losing payer is voided and never charged.</figcaption>
</figure>

### Design decisions behind the flow

- **Why not a Redis TTL?** An expiring TTL only deletes a key. It does not put stock back, and it does not know whether the user has paid. Release has to check the order and change stock and quota together, and that is a database transaction. Redis expiry notifications are also fire-and-forget, so a disconnected consumer misses them.
- **Why poll instead of using a delay queue?** A delay queue fires on time, but it still has to run the same conditional update, and it still needs a scan as a fallback for lost messages. One indexed query per SKU per second is 100 QPS for the whole sale, so a single mechanism is enough. A delay queue makes more sense with millions of SKUs to scan.
- **Lock order.** Deadlocks appear when transactions lock rows in different orders. The convention is existing order rows, then the `inventory` row, then `user_quota` rows. Payment and expiry both follow it. The Order Worker locks `inventory` and then inserts new orders, but nobody else can see those orders before the commit, so no cycle can form. Each expiry transaction handles a single SKU, so two workers never lock several inventory rows in different orders.
- **When the 10 minutes start.** `expires_at` is computed when the worker writes the order, using the database clock. Counting from the click would let queueing delay eat into the user's time to pay.
- **How long an authorization lasts.** Capture runs within seconds, so there is plenty of margin. With Stripe, for example, online card authorizations are valid for 7 days by default on most networks. If capture fails for good, the order moves from `PAID` to `CANCELED`, and the same transaction lowers `sold`, raises `available`, and returns the quota.
- **Payment methods without separate capture.** Some wallets and bank transfers charge immediately. A payment that arrives after expiry then goes to `REFUND_PENDING`, is refunded automatically, and the user is notified. The grace period makes this rarer and cannot eliminate it.
- **Lost webhooks.** Webhooks alone are not enough. A payment job uses `payments_retry` to find records stuck in `INITIATED` and asks the PSP directly. If the payment turns out to be authorized, it runs the same conditional update.
- **Recovering from an outage.** After the database or the PSP has been down for 5 minutes, a large number of orders are overdue at once, and the Expiry Worker would release all of them even though those users were trying to pay. Recovery therefore stops the Expiry Worker first, extends `expires_at` on the affected orders by the length of the outage, and then starts it again.

### Failure modes

<div class="table-scroll" role="region" aria-label="Payment and expiry failure modes" tabindex="0">

| Failure | Effect | Handling |
| --- | --- | --- |
| Every Expiry Worker stops | Stock is not released and the sale undersells | Run several instances; `SKIP LOCKED` keeps them from waiting on each other. Alert on the age of the oldest overdue order. |
| `StockReleased` is delayed | The database has stock while the gate stays at 0 | Outbox retries, plus calibration when lag is 0 |
| `StockReleased` is delivered twice | The gate would be credited twice | `seen` is already `R`, so the second call returns 0 |
| Capture succeeds but the response times out | Unknown whether the user was charged | Retry with `payment_id` as the idempotency key; there is no second charge |
| Inventory and orders disagree | There is a bug | The reconciliation query below raises an alert and the SKU is paused |

</div>

The reconciliation query is a single statement and therefore a single snapshot, so it does not raise false alarms while the sale is running:

```sql
SELECT i.sku_id, i.reserved, i.sold, o.pending_qty, o.paid_qty
FROM inventory i
LEFT JOIN (
  SELECT sale_id, sku_id,
         SUM(qty) FILTER (WHERE status = 'PENDING_PAYMENT') AS pending_qty,
         SUM(qty) FILTER (WHERE status = 'PAID')            AS paid_qty
  FROM orders WHERE sale_id = :sale
  GROUP BY sale_id, sku_id
) o USING (sale_id, sku_id)
WHERE i.sale_id = :sale
  AND (i.reserved <> COALESCE(o.pending_qty, 0)
    OR i.sold     <> COALESCE(o.paid_qty, 0));   -- should return 0 rows
```

### Scaling

- **Payments.** If 70% of orders are paid within 5 minutes, that is about 2.3K per second for the sale, or about 300 per second on each of 8 shards. The number to negotiate early is the QPS limit the PSP gives you.
- **Releases.** Orders created together expire together. 300,000 orders expiring within one minute is about 5K per second, which is easy at 500 per batch spread across SKUs.
- **The second wave.** Released stock attracts another rush. Returned slots still go through the waiting room at a controlled rate, and nobody sends a notification to everyone at once.

## 10. P1.1 A fair waiting room

First come, first served rewards fast networks and scripts and pushes all the traffic into the same second. Dropping requests at random in the Gateway protects the system, but then more clicks mean better odds.

Instead, everyone who arrives before the sale opens joins one pool, and the pool is released in random order at a controlled rate. The rank comes from `user_id`, so any machine can compute it independently and no central queue has to store 5 million positions.

```text
issued before start:  rank = hash(seed, user_id) / 2^64          -- in [0, 1)
issued after start:   rank = 1 + seconds_after_start / 3600      -- behind the pool
admitted when:        rank < threshold
```

### Flow

1. From 30 minutes before the sale, users log in and collect a signed ticket. The service signs it, stores nothing, and only counts tickets to get `pool_size`.
2. At opening time the `seed` is published. Clients and the Gateway each compute the rank.
3. Once per second the Admission Controller updates the admission file on the CDN, raising `threshold` by the number of people to admit in that second divided by `pool_size`. For the hottest SKU, 10,000 people per second from a pool of 2.5 million raises it by 0.004 per second.
4. The client reads the file every `next_poll_ms` and submits the purchase automatically once `rank < threshold`.
5. The Gateway repeats the check with the `seed` and `threshold` it keeps in memory. It does not trust the client.
6. The controller chooses the next second's admissions from three signals: slots left in the gate, Kafka lag, and `available` in the database. It stops admitting when lag exceeds 2 seconds, and when `available` reaches zero it changes `state` to `HELD_OUT` or `SOLD_OUT`.

The inventory row answers which of the two it is:

```sql
SELECT CASE WHEN available > 0 THEN 'AVAILABLE'
            WHEN reserved  > 0 THEN 'HELD_OUT'
            ELSE 'SOLD_OUT' END AS stock_state
FROM inventory
WHERE sale_id = :sale AND sku_id = :sku;
```

<figure>
  <div role="region" aria-label="Stateless waiting room and the commit-reveal admission loop" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/waiting-room-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-system/waiting-room-en.svg" width="1000" height="1000" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: a timeline. Thirty minutes before the sale, users collect signed tickets and the hash of the seed is published. At opening the seed itself is revealed, and clients and the gateway compute rank as hash of seed and user ID divided by 2 to the 64th; tickets issued later get rank 1 plus seconds after start over 3600. Middle: a number line from 0 to beyond 1 where a rising threshold admits lower ranks first and late arrivals queue behind the whole pool. Bottom: the admission controller reads gate slots, Kafka lag, and database availability every second, updates the threshold and the AVAILABLE, HELD_OUT, or SOLD_OUT state in a CDN file, clients poll it, and the gateway verifies the rank again." /></a>
  </div>
  <figcaption>Figure 5. The rank is a pure function of the seed and the user ID, so no server stores a queue. Publishing the seed's hash before the sale and the seed at opening lets anyone verify that the order was not rigged.</figcaption>
</figure>

### Pitfalls

- **The seed must not leak early.** Anyone who knows it can register accounts in bulk and keep the ones with low ranks. Only the hash of the seed is published before the sale, and the original value follows at opening. This commit-reveal step lets anyone verify that nobody chose the winners.
- **Bind the rank to `user_id`, not to a ticket ID.** Otherwise collecting several tickets is the same as entering the draw several times.
- **Being admitted does not mean there is stock.** Some admitted people do not buy, so admissions run at about 1.5 times the remaining stock. The copy says "It's your turn, trying to buy now".
- **The Gateway's threshold can be 1 second older than the client's.** It will sometimes reject a user who qualifies, so `NOT_ADMITTED` must be retryable.

### Failure modes and scaling

- If the Admission Controller dies, `threshold` stops rising and the system rests in a safe state. Leader election keeps one active instance with standbys, and the threshold is stored in the database so that a successor continues from the same value.
- If the CDN file fails to update, clients see an old threshold and keep waiting. They do not rush in.
- Five million people reading the file every 10 seconds is 500K QPS for one object of a few hundred bytes, which a CDN handles. Users far from the front get a larger `next_poll_ms`.

If there is no time to build a waiting room, the minimum is a Gateway limit of 10K/s per SKU that answers 429 to the rest. The system stays safe, but it is not fair.

## 11. P1.2 Sale page and stock display

Read traffic peaks in the last few minutes before opening, when everyone refreshes the same page. The page itself is static and served by the CDN. Only the price and stock state sit in a small JSON file with a 1-second TTL, generated in the background, so a user request never triggers a database query.

A publishing job runs the `stock_state` query from section 10 once per second, merges it with the price and times from `sale_items`, and writes the result to the CDN origin. One query per shard means 8 QPS for the whole sale. With origin shield and request collapsing, the CDN goes back to the origin at most once per second per SKU, or about 100 QPS for 100 SKUs.

- **Do not show an exact count.** The number is already 1 to 2 seconds old when the user sees it, and it encourages frantic refreshing. Three states are enough to make a decision.
- **Calibrate the countdown with `server_time`.** Client clocks can be minutes off. Whether a purchase is allowed depends on `start_at` on the server and has nothing to do with the countdown.
- **Keep the two kinds of "out of stock" apart.** If the page says "sold out" while units are merely held by people who have not paid, users leave, and nobody is there to buy the stock released 10 minutes later.

If the publishing job stops, the CDN serves the old content through `stale-while-revalidate`, and the purchase path still gives correct answers. Reads scale out with the CDN.

## 12. P2.1 Bot and fraud defense

Purchase limits apply to a `user_id`, so an attacker with ten thousand accounts walks past them. The expensive checks belong before the sale, when tickets are issued, and the confirming checks belong after payment and before shipping. During the seconds around opening, only stateless checks run.

- **At ticket time:** account age, phone verification, device fingerprint, and a behavior score, with a CAPTCHA for suspicious users. There are 30 minutes for this, so it can be slow.
- **At purchase time:** the Gateway checks only the signature and the request rate.
- **After payment, before shipping:** look for clusters of orders with the same address, card, or device. A match cancels the order and releases the stock.

The cluster query runs in an offline risk database fed by `OrderPaid` events. The `orders` table in this design stores neither addresses nor devices; the risk service adds both from user profiles.

Rate limiting by IP alone does not work. Carrier NAT and office networks put thousands of legitimate users behind one address, so IP is one input to the score and the hard limit is on `user_id`. A CAPTCHA at opening time is also a mistake, because the verification service becomes the bottleneck itself.

If the risk service is down, ticketing degrades to requiring a login and a rate limit. The check before shipping still runs, so there is a second chance to catch abuse.

## 13. P2.2 Operational controls

When a price is wrong or the system misbehaves, the sale has to stop within seconds. The state lives in `sale_items.status` and is enforced in two places. The Gateway pulls the configuration every second and rejects new requests, and the Order Worker checks the status again inside its transaction, which catches requests already sitting in Kafka.

```sql
UPDATE sale_items
SET status = 'PAUSED', version = version + 1
WHERE sale_id = :sale AND sku_id = :sku AND version = :expected;
```

- **Prewarm.** Ten minutes before opening, load `gate` from `inventory.available`. If the key is missing, the gate returns `NOT_READY`, so a forgotten prewarm admits nobody.
- **Pause.** Update `status` and `version`. The worker turns the remaining messages into `REJECTED (PAUSED)`, and orders that already exist can still be paid.
- **Add stock.** One transaction adds `n` to both `total` and `available`. The calibration job brings the gate up to date.
- **Fix a price.** Existing orders keep the `amount_minor` they were created with, and changing `sale_items` does not affect them. Whether to void them is a business decision, and nobody may change the amount quietly. Configuration changes need approval from two people and leave an audit record.

If the Gateway cannot fetch the configuration it keeps using the old value, but the check in the worker still applies, so a pause always takes effect in the end. These operations are rare and have no scaling concern.

## 14. Bottlenecks, monitoring, and regions

### Where it can break

<div class="table-scroll" role="region" aria-label="Bottleneck summary" tabindex="0">

| Location | Bottleneck? | Prevention |
| --- | --- | --- |
| The single `inventory` row | Yes, the central one | Batch commits, then split the row |
| 1M RPS at the entrance | Yes | CDN, waiting room, stateless rejection in the Gateway |
| Several bestsellers on one shard | Possible | Place SKUs by hand before the sale |
| Result polling | Possible | `PROCESSING` placeholder, backoff with jitter |
| PSP limits | Possible | Ask for a higher limit early and admit at a matching rate |
| One Redis key | No, as long as admission works | Cache `SOLD_OUT` locally if admission fails |
| Storage volume | No | Archive after the sale |

</div>

### What to watch, in order

1. **Reconciliation difference.** It should always be 0. Pause the SKU immediately if it is not.
2. **Consumer lag of `purchase-request`,** per SKU.
3. **Drift between the gate and `available`.**
4. **Age of the oldest overdue order** that has not been released.
5. **Longest time spent in `CAPTURE_PENDING`, `VOID_PENDING`, or `REFUND_PENDING`.**

### Several regions

Each SKU has one home region that handles its writes. Static pages and the waiting room run at the edge everywhere, because they need no shared state beyond a small file. Users far from the home region pay cross-region latency on the purchase and polling calls, whose number is already limited by admission.

## 15. Trade-offs worth defending

<div class="table-scroll" role="region" aria-label="Design trade-offs" tabindex="0">

| Decision | Alternative | Why this way |
| --- | --- | --- |
| Redis as a gate, PostgreSQL as the truth | Redis decides alone | Asynchronous replication can lose about 1,000 decrements in one failover. The gate may drift; the row lock may not. |
| Kafka plus 200-order batches | Synchronous writes over split rows | One commit pays for 200 orders and leftovers do not fragment. Below a few hundred units per SKU, the synchronous version wins. |
| Shard by `(sale_id, sku_id)` | Shard by `user_id` | The hot row and everything that must commit with it stay in one local transaction. "My orders" becomes an asynchronous view. |
| `order_id` derived from the idempotency key | Random ID plus a deduplication table | Retries collide on the primary key, and the ID routes itself. |
| `user_quota` counter | `UNIQUE (sku_id, user_id)` on orders | Limits above 1 and repurchase after expiry both work. |
| Conditional update plus authorize and capture | Distributed lock, or charge first and refund | Exactly one side wins on the order row, and the loser has never been charged. |
| Deterministic rank with commit-reveal | Central queue of 5M positions | Any machine can compute it, and anyone can verify it afterwards. |
| Brief underselling | Releasing stock aggressively | Expiry and calibration recover the stock within minutes. An oversell cannot be taken back. |

</div>

Two problems are stacked here: a funnel and a hot row. The funnel is solved by layers that hold no state, and the hot row is solved by making each commit carry more orders. The price is that a buyer waits one or two seconds for a confirmed result. With a few hundred units per item, that price is not worth paying, and the right design is a synchronous write with no queue at all.
