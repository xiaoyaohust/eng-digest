---
title: "Digital Wallet System Design"
description: "Design for one million transfers per second with sharded PostgreSQL, a durable TCC commit decision, and an in-transit ledger that accounts for every cent."
date: 2026-12-19
topic: "Real-Time Systems"
level: [staff, principal]
tags: [system-design, distributed-systems, postgresql, kafka, payments]
featured: true
draft: false
socialImage:
  src: "/social/digital-wallet.png"
  alt: "Digital Wallet System Design. One million cross-shard transfers per second with TCC and a ledger."
  width: 1200
  height: 630
---

Wallet A has $100 and sends $30 to wallet B. A's shard commits the debit, then B's shard becomes unavailable. The status endpoint still says pending. Where is the $30, and what can a worker safely do when it comes back?

The answer depends on a decision persisted alongside the debit. Before that decision, the sender can release a reservation. After it, the system owes the receiver a credit and carries the debt in an in-transit ledger. That distinction drives the storage model, the retry protocol, and the audit trail.

## 1. Requirements and consistency contract

<div class="table-scroll" role="region" aria-label="Functional priorities" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0 | Internal wallet transfers with reservation and recovery, current balances, idempotent submission and status, and an immutable replayable ledger |
| P1 | Paginated transaction history and automated reconciliation and recovery |
| P2 | Push notifications or merchant webhooks for terminal outcomes |
| P3 | Bank funding and withdrawals, FX, risk and AML/KYC, scheduled transfers, splits, fees, and refunds as separate systems |

</div>

Each transfer uses one currency and a positive integer amount in minor units. The two wallets must differ. Overdrafts are disallowed. Requests need no global or per-sender FIFO guarantee, while balance mutations serialize for each wallet.

<div class="table-scroll" role="region" aria-label="Cross-wallet visibility contracts" tabindex="0">

| Cross-wallet visibility requirement | Design |
| --- | --- |
| Both balances must change as one atomic observation | Distributed SQL with cross-shard ACID transactions |
| A transfer can remain pending while every unit of money stays accounted for | Sharded SQL with Try, Confirm, Cancel (TCC) and a ledger |

</div>

This design takes the second contract. A reader can observe a debit before the matching credit. The source wallet cannot spend the same funds again, and the transfer remains an outstanding obligation until the credit posts.

<div class="table-scroll" role="region" aria-label="Service targets" tabindex="0">

| Target | Contract |
| --- | --- |
| Peak throughput | 1,000,000 transfers/s |
| Availability | 99.99% |
| P99 acceptance latency | < 100 ms |
| P99 end-to-end latency | < 1 s under normal peak load |
| P99 balance query latency | < 50 ms |
| Durability | Accepted transfers survive any single node or availability-zone failure |
| Correctness | Strong per-wallet balances, exactly-once business effects, and conservation throughout settlement |
| Operations | Immutable, traceable and replayable changes, horizontal scaling, and automatic recovery |

</div>

Track acceptance availability, eventual completion rate, and completion latency separately. When a shard loses its write quorum, keep in-flight work pending or reject new acceptance until safe writes resume. A second primary would violate the balance contract.

## 2. Capacity and write amplification

Plan for one billion registered wallets, 1M transfers/s at peak, and 200K/s on average. Two status reads per transfer imply 2M status queries/s at peak, plus 500K balance queries/s. The average yields 17.28 billion transfers/day. Sustaining the peak all day would multiply average traffic and storage estimates by five.

<div class="table-scroll" role="region" aria-label="Database write amplification" tabindex="0">

| Cross-shard success path | Local transactions | Approximate row mutations |
| --- | ---: | ---: |
| Accept and write command | 1 | 2 |
| Reserve on sender | 1 | 4 |
| Prepare receiver | 1 | 2 |
| Persist decision and debit sender | 1 | 4 |
| Credit receiver | 1 | 4 |
| Mark success and publish completion | 1 | 2 |
| Total | 6 | 18 |

</div>

That gives 6M database transactions/s and 18M row mutations/s at peak before indexes, WAL, replication, retries, and outbox cleanup. A transfer costs more than one database commit.

<div class="table-scroll" role="region" aria-label="Storage estimates" tabindex="0">

| Retained item | Estimate |
| --- | ---: |
| Transfer record | 250 B |
| Receiver participant | 150 B |
| Three wallet events | 600 B |
| Total per transfer | 1,000 B |
| Raw business data | 17.28 TB/day |
| Seven days of raw data | 121 TB |
| One year of raw data | 6.3 PB |
| One year of immutable wallet events | About 3.8 PB |
| Seven hot days with 1.5× overhead and three copies | About 544 TB, excluding temporary outbox and WAL |

</div>

Keep current balances and unfinished transfers online. Move completed records and immutable history to object storage after verification, and keep Kafka retention short.

<div class="table-scroll" role="region" aria-label="Kafka payload estimates" tabindex="0">

| Kafka payload per transfer | Count | Bytes |
| --- | ---: | ---: |
| Command | 1 | 200 |
| Wallet events | 3 | 600 |
| Completion event | 1 | 150 |
| Total | 5 | 950 |

</div>

Peak producer payload is 950 MB/s. With replication factor three the cluster writes about 2.85 GB/s before consumer reads. At average load this is 16.4 TB/day raw, or about 49 TB/day with three copies. Use multiple Kafka clusters or cells to divide the traffic.

Assume a primary can sustain 10,000 local transactions/s with synchronous replication and the target P99. At 60% utilization, the estimate is `6,000,000 / (10,000 × 0.6) = 1,000` physical write shards. Use many virtual shards to rebalance them. Benchmark the real transaction mix and hot-wallet distribution before treating any of these estimates as capacity.

## 3. High-level architecture

The synchronous request ends after the sender's transfer and command outbox commit. Settlement continues asynchronously, with short local database transactions at each step.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 20
    rankSpacing: 34
    padding: 8
    subGraphTitleMargin:
      bottom: 12
---
flowchart TB
    accTitle: Digital wallet high-level architecture
    accDescr: The gateway and transfer API accept a durable command. Kafka workers settle it across PostgreSQL shards, and downstream consumers read the resulting events.
    subgraph accept["Sync acceptance"]
        client["Client"] --> gateway["API gateway"]
        gateway --> api["Transfer API"]
        api -->|"Commit before HTTP 202"| a[("PostgreSQL shard A<br/>Sender and outbox")]
    end
    subgraph settle["Async settlement and publishing"]
        b[("PostgreSQL shard B<br/>Receiver and outbox")]
        cdc["Debezium CDC"]
        commands["Kafka command topic"]
        events["Kafka event topic"]
        workers["Transfer workers"]
        recovery["Reconciliation<br/>and recovery"]
        a --> cdc
        b --> cdc
        cdc --> commands
        cdc --> events
        commands --> workers
        workers -->|"Local transactions"| a
        workers -->|"Local transactions"| b
        events --> recovery
        a -.->|"Retry index"| recovery
        recovery -.->|"Resume work"| workers
    end
    events --> ledger["Ledger projection<br/>and replay"]
    ledger --> archive[("Object storage")]
    events --> notify["Notifications"]
```

*Figure 1. The API acknowledges durable acceptance. Workers own settlement, and downstream consumers handle facts published from committed writes.*

<div class="table-scroll" role="region" aria-label="Architecture components" tabindex="0">

| Component | Responsibility |
| --- | --- |
| API gateway and Transfer API | Authenticate, validate, create idempotently, and serve state and balances |
| Sharded PostgreSQL | Own balances, coordinator decisions, participants, and immutable events |
| Transactional outbox and Debezium | Publish committed records using change data capture (CDC) |
| Kafka command topic | Schedule work such as `TransferRequested` |
| Kafka event topic | Broadcast facts such as `FundsReserved`, `DebitPosted`, `CreditPosted`, or `TransferSucceeded` |
| Transfer workers | Execute and retry guarded transitions across shards |
| Audit, projection, notification, and archive | Reconcile, index, snapshot, notify, and preserve history independently |

</div>

Commands ask workers to act. Events describe changes that already happened. Duplicate, delayed, or reordered delivery still has to pass the database state guards.

## 4. Data model and cache

Route with `virtual_shard = hash(wallet_id) % VIRTUAL_SHARD_COUNT` and resolve the physical shard through `shard_mapping[virtual_shard]`. Keep the coordinator with A, the receiver participant with B, and each balance with its own ledger and outbox. Each shard can atomically mutate its own records.

### Five core tables

<div class="table-scroll" role="region" aria-label="Core table schema" tabindex="0">

| Table | Key | Fields and constraints |
| --- | --- | --- |
| `wallets` | `wallet_id` | `owner_id`, `currency`, `status`, `posted_balance`, `reserved_balance`, `balance_seq`, `prepared_incoming`, `last_effective_at`. Enforce `0 <= reserved_balance <= posted_balance` and `prepared_incoming >= 0`. |
| `transfers` | `(from_wallet_id, transfer_id)` | `to_wallet_id`, `amount`, `currency`, `request_hash`, `state`, `decision`, `failure_reason`, `created_at`, `updated_at`, `prepare_deadline`, `next_retry_at`. Index `next_retry_at` for nonterminal states. |
| `incoming_transfers` | `(to_wallet_id, from_wallet_id, transfer_id)` | `amount`, `currency`, `state`, `prepare_deadline`, `updated_at`. State is `PREPARED`, `CREDITED`, or `CANCELED`. |
| `wallet_events` | `(wallet_id, seq)` | `from_wallet_id`, `transfer_id`, `counterparty_id`, `event_type`, `currency`, `delta_posted`, `delta_reserved`, `delta_clearing`, `effective_at`, `schema_version`. Index `(wallet_id, effective_at, seq)`. |
| `outbox` | `outbox_id` | `topic`, `partition_key`, `payload` (JSONB), `created_at`. The message ID is stable across retries. |

</div>

Use `BIGINT` for balances, amounts, deltas and sequences. Derive available balance as posted minus reserved. `balance_seq` advances with each ledgered balance change. `prepared_incoming` counts outstanding receiver preparations so wallet closure can wait. The sender owns the coordinator because reservation and debit need to commit atomically with its decisions.

<div class="table-scroll" role="region" aria-label="Ledger event deltas" tabindex="0">

| Event | Δ posted | Δ reserved | Δ clearing |
| --- | ---: | ---: | ---: |
| `RESERVE` | 0 | +X | 0 |
| `RELEASE` | 0 | −X | 0 |
| `DEBIT_POSTED` | −X | −X | +X |
| `CREDIT_POSTED` | +X | 0 | −X |

</div>

A clearing position is logical and keyed by `(from_wallet_id, transfer_id)`, so there is no shared clearing row. Each posted movement satisfies `Δ Posted + Δ Clearing = 0`. The two sides can be separate journal entries in a fuller accounting model. Record opening balances through `OPENING` or a historical funding event.

### Snapshots and archive

`wallet_snapshots` stores `(wallet_id, snapshot_seq)`, posted and reserved balances, and `effective_at`, with an index on `(wallet_id, effective_at DESC, snapshot_seq DESC)`. Archive events in Parquet by wallet bucket and date, sorted by `(wallet_id, seq)`. The manifest records covered ranges, checksums, and verified archive progress.

### PostgreSQL, distributed SQL, and cache

<div class="table-scroll" role="region" aria-label="Database options" tabindex="0">

| Option | Transaction and query model | Operational consequence |
| --- | --- | --- |
| Sharded PostgreSQL | Local relational ACID, conditional updates, and indexed audit queries | Application owns routing, participant protocol, and recovery |
| Distributed SQL, such as Spanner | Cross-shard ACID and relational indexes | Database coordinates transactions. Contention, placement, and network latency drive throughput and P99. |
| Transactional KV, such as FoundationDB | Distributed transactions on ordered key ranges | Application builds audit indexes and designs key access patterns |

</div>

Use PostgreSQL `READ COMMITTED` with conditional updates, row locks, uniqueness, state guards, and a fixed lock order. Under contention PostgreSQL rechecks the update predicate against the current row. An invariant spanning multiple accounts, such as a shared daily limit, would need additional coordination or stronger isolation.

Cache wallet metadata, immutable history pages, or terminal statuses. Pending status changes quickly. A versioned Redis balance can serve a display, while authorization and strongly consistent reads use PostgreSQL. A Redis Cluster operation scoped to one hash slot cannot atomically update two wallets on different shards.

## 5. External API

Authenticate access to the source wallet. The client generates a stable `transfer_id` such as UUIDv7 and reuses it on every retry. Amounts are integer minor units.

```http
POST /v1/wallets/{from_wallet_id}/transfers

{"transfer_id":"019-trans-uuid","to_wallet_id":"wallet-B","amount_minor":3000,"currency":"USD"}

HTTP/1.1 202 Accepted

{"transfer_id":"019-trans-uuid","status":"PENDING"}
```

<div class="table-scroll" role="region" aria-label="Transfer API responses" tabindex="0">

| Response | Meaning |
| --- | --- |
| `400` | Invalid amount or currency |
| `403` | Caller cannot operate the source wallet |
| `409` | The same transfer ID has a different request payload |
| `429` | Admission is rate-limited |
| `503` | Durable acceptance is unavailable |

</div>

Insufficient funds is an asynchronous business failure and appears in the status query. Expose `PENDING`, `SUCCEEDED`, and `FAILED` while keeping protocol states internal.

```http
GET /v1/wallets/{from_wallet_id}/transfers/{transfer_id}

{"transfer_id":"019-trans-uuid","status":"SUCCEEDED","amount_minor":3000,"currency":"USD","updated_at":"2026-12-19T18:30:01Z"}

GET /v1/wallets/{wallet_id}/balance

{"wallet_id":"wallet-A","currency":"USD","posted_balance":10000,"reserved_balance":3000,"available_balance":7000,"balance_seq":128}

GET /v1/wallets/{wallet_id}/transactions?limit=50&cursor=opaque_cursor
GET /v1/wallets/{wallet_id}/balance?as_of=2026-12-01T00:00:00Z
```

History returns posted credits and debits through cursor pagination. The authorized audit endpoint computes effective-time balances and can return an asynchronous job for expensive archive reads.

## 6. P0.1 Cross-shard transfer with TCC

Try reserves sender funds and prepares the receiver. Confirm starts only once the sender durably records a COMMIT with its debit. Cancel starts with an ABORT decision before COMMIT, releases the reservation, and closes the receiver participant. After COMMIT, workers can only retry forward.

```mermaid
flowchart TB
    accTitle: Cross-shard TCC transfer flow
    accDescr: The sender reserves and the receiver prepares. A durable commit debits the sender into clearing and the receiver credit clears that position. An abort before commit releases the reservation.
    start["Shard A accepts T123"] --> reserve["A reserves $30"]
    reserve --> prep["Shard B prepares to receive"]
    prep --> decide{"Sender decides"}
    decide -->|"COMMIT"| debit["A debits $30<br/>Clearing +$30"]
    debit --> transit["In transit<br/>A $70 + B $50 + clearing $30 = $150"]
    transit --> credit["B credits $30<br/>Clearing −$30"]
    credit --> done["A marks SUCCEEDED<br/>A $70 + B $80 = $150"]
    decide -->|"ABORT before COMMIT"| release["A releases the $30 hold"]
    release --> cancel["B cancels or records a tombstone"]
    cancel --> failed["A marks FAILED<br/>A $100 + B $50 = $150"]
```

*Figure 2. The payer's debit adds to clearing and the payee's credit removes from it. Posted A + posted B + in transit stays at $150.*

<div class="table-scroll" role="region" aria-label="Conservation across settlement" tabindex="0">

| Phase | A posted / reserved | A available | In transit | B posted | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| Initial | $100 / $0 | $100 | $0 | $50 | $150 |
| Try / `RESERVED` | $100 / $30 | $70 | $0 | $50 | $150 |
| COMMIT and debit | $70 / $0 | $70 | $30 | $50 | $150 |
| Receiver credited | $70 / $0 | $70 | $0 | $80 | $150 |
| `SUCCEEDED` | $70 / $0 | $70 | $0 | $80 | $150 |

</div>

Reserved funds are part of posted balance and count once. Each numbered step below is one local transaction. The examples use short aliases for UUIDs and show the guards and mutations, with ledger and outbox inserts described at the applicable commit boundary.

### 1. Accept on A

Insert the transfer and its command outbox together. Return `202` after durable commit. The idempotent insert in section 8 handles competing HTTP retries.

```sql
BEGIN;
INSERT INTO transfers (
    from_wallet_id, transfer_id, to_wallet_id, amount, currency,
    request_hash, state, prepare_deadline, next_retry_at
) VALUES ('A', 'T123', 'B', 3000, 'USD', :request_hash,
          'ACCEPTED', :deadline, NOW());

INSERT INTO outbox (outbox_id, topic, partition_key, payload, created_at)
VALUES ('command:A:T123', 'transfer-commands', 'A:T123',
        '{"from_wallet_id":"A","transfer_id":"T123"}', NOW());
COMMIT;
```

### 2. Reserve on A

Lock the coordinator and proceed from `ACCEPTED` only. If the update succeeds, advance to `RESERVED`, append `RESERVE`, and write `FundsReserved` to the outbox in the same transaction. A deterministic rejection can go straight to `FAILED` with a completion event when receiver preparation has yet to start.

```sql
SELECT state, decision FROM transfers
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE wallets
SET reserved_balance = reserved_balance + 3000,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'A' AND currency = 'USD' AND status = 'ACTIVE'
  AND posted_balance - reserved_balance >= 3000
RETURNING balance_seq, last_effective_at;
```

### 3. Prepare on B

Verify that B exists, matches the currency, and can receive. Serialize Prepare and Cancel by participant key. Increment `prepared_incoming` only for a newly inserted participant. A repeated Prepare returns the existing result. A cancel tombstone or expired new Prepare is a rejection.

```sql
INSERT INTO incoming_transfers (
    to_wallet_id, from_wallet_id, transfer_id, amount, currency,
    state, prepare_deadline
) VALUES ('B', 'A', 'T123', 3000, 'USD', 'PREPARED', :deadline)
ON CONFLICT (to_wallet_id, from_wallet_id, transfer_id)
DO NOTHING
RETURNING transfer_id;

-- Only when the insert returned a row.
UPDATE wallets SET prepared_incoming = prepared_incoming + 1
WHERE wallet_id = 'B';
```

Preparation promises that ordinary eligibility changes will not prevent Confirm. Closure or deletion waits for the participant, and a later freeze can block spending while still permitting the credit. A product with a maximum balance must also reserve inbound headroom. Here the amount representation must support the allowed range without overflow.

### 4. Persist COMMIT and debit on A

Lock the transfer. Require `RESERVED`, no decision yet, confirmed receiver preparation, and a valid decision window. Commit the guarded transition, debit, `DEBIT_POSTED` event, and outbox together. Roll back if any required mutation fails.

```sql
SELECT state, decision FROM transfers
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE transfers
SET state = 'COMMITTED', decision = 'COMMIT', next_retry_at = NOW()
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
  AND state = 'RESERVED' AND decision IS NULL;

UPDATE wallets
SET posted_balance = posted_balance - 3000,
    reserved_balance = reserved_balance - 3000,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'A';
```

The event records `(-3000, -3000, +3000)` for posted, reserved, and clearing. Shard A now owes B $30 even if every worker crashes.

### 5. Confirm and credit on B

Check a trustworthy durable COMMIT decision, then lock the existing participant. From `PREPARED`, apply the credit and move to `CREDITED` in the same transaction as `CREDIT_POSTED` and `FundsCredited`. Return the prior result if already credited. Confirm cannot create a participant.

```sql
SELECT state, amount FROM incoming_transfers
WHERE to_wallet_id = 'B' AND from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE wallets
SET posted_balance = posted_balance + 3000,
    prepared_incoming = prepared_incoming - 1,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'B';

UPDATE incoming_transfers SET state = 'CREDITED'
WHERE to_wallet_id = 'B' AND from_wallet_id = 'A' AND transfer_id = 'T123'
  AND state = 'PREPARED';
```

The event records `(+3000, 0, -3000)`. B can now see the credit even if A still reports `PENDING`.

### 6. Finalize on A

After B confirms durable credit, update A and insert the completion outbox only if the state actually changes. Return `SUCCEEDED` to status readers after this commit.

```sql
WITH completed AS (
    UPDATE transfers SET state = 'SUCCEEDED', updated_at = NOW()
    WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
      AND state = 'COMMITTED' AND decision = 'COMMIT'
    RETURNING transfer_id
)
INSERT INTO outbox (outbox_id, topic, partition_key, payload, created_at)
SELECT 'completion:A:T123', 'transfer-events', 'A:T123',
       '{"type":"TransferSucceeded","from_wallet_id":"A","transfer_id":"T123"}',
       NOW()
FROM completed;
```

### State machine and cancellation

```mermaid
flowchart TB
    accTitle: Transfer coordinator and receiver states
    accDescr: The coordinator can fail early or abort before commit. After commit the receiver must reach credited before the coordinator reaches succeeded.
    accepted["A · ACCEPTED"] --> reserved["A · RESERVED"]
    accepted -->|"Early rejection"| failed["A · FAILED"]
    accepted -->|"Cancel before Try"| aborting["A · ABORTING"]
    reserved -->|"ABORT wins"| aborting
    aborting --> canceled["B · CANCELED<br/>Participant or tombstone"]
    canceled --> failed
    reserved -->|"COMMIT wins"| committed["A · COMMITTED<br/>Irreversible"]
    committed -->|"Retry Confirm until durable"| credited["B · CREDITED<br/>A still COMMITTED"]
    credited --> succeeded["A · SUCCEEDED"]
```

*Figure 3. `CREDITED` and `CANCELED` describe B's participant. The sender's `COMMITTED` state has only a forward path to `SUCCEEDED`.*

Before COMMIT, A locks the coordinator, records ABORT, releases any reservation, writes the release event and outbox if funds were reserved, and enters `ABORTING`. B moves `PREPARED` to `CANCELED` and decrements its counter once. If Prepare has yet to arrive, B inserts a `CANCELED` tombstone. This prevents a late Prepare from resurrecting an empty rollback. Once B acknowledges cancellation, A marks `FAILED` and emits the terminal outcome. B cannot cancel an existing preparation unilaterally at its deadline and must read the durable decision.

<div class="table-scroll" role="region" aria-label="Coordinator states and recovery" tabindex="0">

| Coordinator state | Public status | Next action |
| --- | --- | --- |
| `ACCEPTED` | `PENDING` | Reserve, cancel, or fail before Prepare |
| `RESERVED` | `PENDING` | Finish Prepare and decide COMMIT or ABORT |
| `ABORTING` | `PENDING` | Cancel receiver and finalize failure |
| `COMMITTED` | `PENDING` | Retry receiver credit and finalize success |
| `SUCCEEDED` | `SUCCEEDED` | Return terminal result |
| `FAILED` | `FAILED` | Return terminal result |

</div>

### Failures and scaling

<div class="table-scroll" role="region" aria-label="Transfer failure scenarios" tabindex="0">

| Failure | Recovery |
| --- | --- |
| Acceptance commits and Kafka has no command | CDC resumes publication from the outbox |
| Worker dies after reserve | Resume from `RESERVED` |
| Receiver prepares and its response times out | Retry Prepare against the same participant |
| Prepare remains incomplete past the window | Resolve ABORT under the sender lock if still undecided |
| Sender's COMMIT response times out | Reread the sender's durable decision |
| Receiver shard fails after debit | Keep the clearing position and retry Credit after recovery |
| Receiver credits and the worker dies | Retry, observe `CREDITED`, and finalize |
| COMMIT races ABORT | A row lock and state guard serialize the one durable decision |

</div>

A timeout leaves the caller uncertain. Refunding A when B may already have credited creates money. Post-settlement refunds are separately authorized reverse transfers with new IDs. A compensating Saga would depend on B still having the money after it became spendable. TCC instead reserves before the decision and treats settlement after it as an obligation.

Keep coordinators local to senders and transactions short, releasing database locks before network calls. Bound worker concurrency per shard. For wallets on one physical shard, use one local transaction for both balances, ledger entries, and final state. Apply backpressure on unhealthy receiver shards. Kafka workers can process commands concurrently and advance offsets only through a contiguous range whose work completed or is durably recoverable.

## 7. P0.2 Correct balances under concurrency

Two simultaneous transfers of $80 and $70 cannot both reserve against the same $100. Use a conditional update on the wallet row. If $80 reserves first, PostgreSQL rechecks the $70 request against the remaining $20.

```sql
UPDATE wallets
SET reserved_balance = reserved_balance + :amount,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = :wallet_id AND status = 'ACTIVE'
  AND posted_balance - reserved_balance >= :amount;

SELECT posted_balance, reserved_balance,
       posted_balance - reserved_balance AS available_balance,
       currency, balance_seq
FROM wallets WHERE wallet_id = :wallet_id;
```

Read all fields from a single committed row on the primary or via an equivalent strong read path. Sender partitioning in Kafka cannot serialize credits from unrelated senders. Use transfer keys for command distribution and wallet IDs for wallet event partitioning. The wallet row still serializes money movement.

Version-based compare-and-set suits low contention but can cause repeated failures on hot rows. A conditional update queues contending writers at the row, with explicit row locks for coordinator transitions. Use a fixed lock order and bounded deadlock retries, protected failover with fencing, and integer minor units.

A merchant taking 100,000 credits/s can saturate one wallet row. Batch credits in one local commit while preserving an independent participant and ledger event per transfer. Isolate the merchant on a dedicated shard to contain queueing. If the merchant accepts asynchronous aggregation, distribute receipts by transfer ID across sub-wallets. A single immediately spendable balance across those buckets requires additional funding allocation and authorization.

## 8. P0.3 End-to-end idempotency

At-least-once delivery and guarded database transitions combine to give exactly-once business effects. Each stage has a durable identity.

```mermaid
flowchart TB
    accTitle: Transactional outbox and idempotency
    accDescr: Stable transfer IDs, transactionally written outbox entries, and guarded database consumers allow safe retries throughout the pipeline.
    request["HTTP retry<br/>Same transfer key"] --> insert["Unique transfer insert<br/>Compare request hash"]
    insert -->|"Hash differs"| conflict["409 Conflict"]
    insert -->|"Existing match"| existing["Return prior state"]
    insert -->|"New transfer"| tx["Local commit<br/>Business state + ledger when applicable + outbox"]
    tx --> cdc["CDC reads committed outbox"]
    cdc --> kafka["Kafka may redeliver"]
    kafka --> worker["Worker checks state<br/>and participant key"]
    kafka --> projection["Projection dedupes<br/>event ID or wallet sequence"]
    worker -.->|"New guarded transition"| tx
```

*Figure 4. The outbox closes the database-to-broker write gap. Every recipient still has to recognize a duplicate.*

<div class="table-scroll" role="region" aria-label="Idempotency safeguards" tabindex="0">

| Layer | Identity | Guard |
| --- | --- | --- |
| API | `(from_wallet_id, transfer_id)` | Unique key plus `request_hash` |
| Sender | Transfer key and expected state | Row lock and conditional transition |
| Receiver | `(to_wallet_id, from_wallet_id, transfer_id)` | Participant uniqueness and transition |
| Wallet event | `(wallet_id, seq)` | Primary key |
| Outbox | `outbox_id` | Stable message ID |
| Event consumer | Event ID or wallet sequence | Inbox or atomically applied sequence |

</div>

```sql
INSERT INTO transfers (...)
VALUES (...)
ON CONFLICT (from_wallet_id, transfer_id) DO NOTHING
RETURNING transfer_id;

SELECT request_hash, state, decision, failure_reason, updated_at
FROM transfers
WHERE from_wallet_id = :wallet_id AND transfer_id = :transfer_id;
```

Write the command in the insert transaction only for a new transfer. A duplicate with matching parameters returns the existing result. A different amount, receiver, or currency returns `409 Conflict`. The status endpoint uses the same key to route straight to the sender's shard.

CDC sees committed records. If publication succeeds and its checkpoint fails, it can publish again. Likewise, a consumer rebalance can replay unacknowledged entries. Kafka's delivery guarantees do not extend to external database updates, so keep deduplication colocated with business writes.

A seven-day admission window is one possible policy. Validate UUIDv7 time on new creation and reject old IDs as new requests. Serve existing historical transfers through the history path. Keep unfinished records through resolution, reject late new Prepare calls, and retain existing preparations until a real decision. Retire terminal deduplication records and tombstones only after reliable archival and proof that old requests cannot create fresh work.

## 9. P0.4 Ledger replay and historical balance

Append immutable events and update the materialized balance in one transaction. The balance authorizes spending, while the events provide evidence for audit and reconstruction. Coordinator and participant state still carry unsettled decisions.

<div class="table-scroll" role="region" aria-label="Wallet replay example" tabindex="0">

| Seq | Event | Δ posted | Δ reserved | Posted | Available |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | `OPENING` | +100 | 0 | 100 | 100 |
| 2 | `RESERVE` | 0 | +30 | 100 | 70 |
| 3 | `DEBIT_POSTED` | −30 | −30 | 70 | 70 |
| 4 | `CREDIT_POSTED` | +20 | 0 | 90 | 90 |
| 5 | `RESERVE` | 0 | +10 | 90 | 80 |
| 6 | `RELEASE` | 0 | −10 | 90 | 90 |

</div>

A snapshot at sequence 100000 with posted 8000 and reserved 2000 only needs 100 later events to reach sequence 100100. Read the wallet row and its sequence together to take a consistent snapshot without a long lock.

```sql
SELECT snapshot_seq, posted_balance, reserved_balance
FROM wallet_snapshots
WHERE wallet_id = :wallet_id AND effective_at <= :target_time
ORDER BY effective_at DESC, snapshot_seq DESC
LIMIT 1;

SELECT seq, delta_posted, delta_reserved
FROM wallet_events
WHERE wallet_id = :wallet_id AND seq > :snapshot_seq
  AND effective_at <= :target_time
ORDER BY seq;
```

Add the deltas to the snapshot's posted and reserved balances, then derive available. Without a snapshot, replay from opening. Merge verified archive ranges with online events by sequence. `effective_at` is a monotonic per-wallet business time. Physical commit visibility at a wall-clock instant would require dependable commit timestamps, log position mapping, and a consistent cross-shard snapshot. `balance_seq` orders the individual wallet unambiguously.

<div class="table-scroll" role="region" aria-label="Sequence gap handling" tabindex="0">

| Next event when applied through seq 100 | Action |
| --- | --- |
| 99 or 100 | Ignore stale or duplicate delivery |
| 101 | Apply and checkpoint atomically |
| 105 | Backfill the missing range beginning at 101 before advancing |

</div>

SQL indexes serve hot history. Wallet buckets, sorted files, and the manifest locate cold ranges. Kafka partitions carry multiple wallets and lack a per-wallet historical lookup index. Verify archive checksums and sequence coverage before removing online data. Snapshot active accounts by event count, snapshot quieter accounts on demand or periodically, and use per-partition checkpoints for recovery.

If a projection is lost, load a snapshot and replay the tail. If a snapshot fails validation, fall back to a valid predecessor. If Kafka retention has expired, use the authoritative ledger and archive. Keep versioned replay handlers and compare shadow projections before cutover. Replay reconstructs state and must run without transfer or notification side effects. Large full-history scans run offline.

## 10. P1.1 Transaction history

Both debit and credit history live on the wallet's own shard. Query posted entries by sequence, skipping reserve and release events, with a partial index on posted event types for hot accounts.

```sql
SELECT from_wallet_id, transfer_id, counterparty_id, currency,
       delta_posted, effective_at, seq
FROM wallet_events
WHERE wallet_id = :wallet_id
  AND event_type IN ('DEBIT_POSTED', 'CREDIT_POSTED')
  AND seq < :cursor_seq
ORDER BY seq DESC
LIMIT 50;
```

If page one ends at sequence 951, request `seq < 951` for page two. Pin the first page's high watermark when the view must stay stable across requests. Large offsets scan more rows and allow new insertions to shift pages. Archived pages use the manifest, and a lagging projection can fall back to the local authoritative ledger.

A posted debit tells the user what happened on A. Transfer status answers whether B settled. A UI displaying both can batch coordinator lookups by transfer key.

## 11. P1.2 Reconciliation and recovery

Reconciliation independently checks the books. Recovery advances an unfinished protocol according to its durable state. Keeping those roles distinct makes a terminal flag insufficient evidence for a correct balance.

```mermaid
flowchart TB
    accTitle: Event replay and three levels of reconciliation
    accDescr: Snapshots and ledger events rebuild wallet balances. Reconciliation checks each wallet, each transfer, and the global total. Recovery uses authoritative state to resume pending transfers and emits new ledger events.
    snapshots[("Wallet snapshots")] --> replay["Replay by wallet sequence"]
    ledger[("Hot ledger + verified archive")] --> replay
    replay --> l1["Level 1 · Wallet<br/>Replayed vs stored balances"]
    ledger --> l2["Level 2 · Transfer<br/>Debit, credit, clearing, state"]
    l2 --> l3["Level 3 · Currency totals<br/>Posted + in transit"]
    l1 --> review["Confirm against authoritative shards"]
    l2 --> review
    l3 --> review
    index[("Shard retry index")] --> recovery["Recovery worker<br/>Read durable decision"]
    review -->|"Unfinished transfer"| recovery
    recovery -->|"Guarded progress"| writes["Local transactions"]
    writes --> ledger
```

*Figure 5. Replay checks balances and feeds reconciliation. Recovery follows the durable transfer state and produces new entries that go through the same checks.*

### Level 1. Rebuild one wallet

Replay from a snapshot and compare posted and reserved totals to the same committed sequence in `wallets`. Independently compare the reserved balance to the sum of sender transfers in `RESERVED` using a consistent local read. A partial index by payer and state can serve frequent checks.

```sql
SELECT COALESCE(SUM(amount), 0)
FROM transfers
WHERE from_wallet_id = :wallet_id AND state = 'RESERVED';
```

### Level 2. Join both sides of one transfer

Aggregate posted and clearing deltas by transfer key in the event stream or archive. Read state from the authoritative shards when validating a mismatch. Use watermarks, causal order, and completeness checks to avoid comparing sides from different points in settlement.

```sql
SELECT from_wallet_id, transfer_id,
       SUM(delta_posted) AS net_wallet_change,
       SUM(delta_clearing) AS net_clearing_change
FROM wallet_events
WHERE event_type IN ('DEBIT_POSTED', 'CREDIT_POSTED')
GROUP BY from_wallet_id, transfer_id;
```

<div class="table-scroll" role="region" aria-label="Cross-shard reconciliation" tabindex="0">

| Sender | Receiver | Interpretation |
| --- | --- | --- |
| `RESERVED` | `PREPARED` | Waiting for a decision |
| `COMMITTED` | `PREPARED` | Normal in transit. Posted −3000 and clearing +3000 in the example. |
| `COMMITTED` | `CREDITED` | Receiver credited, coordinator has yet to finalize |
| `SUCCEEDED` | `CREDITED` | Complete. Net posted and clearing changes both zero. |
| `SUCCEEDED` | `PREPARED` | Investigate an invariant violation |
| `FAILED` | `CREDITED` | Severe financial discrepancy |

</div>

### Level 3. Conserve funds globally

In the closed system, for each currency, `SUM(Posted) + SUM(In Transit) = Initial Total Funds`. Use a consistent accounting cut and include both sides of outstanding clearing positions. In the running example the totals are `100 + 50 + 0`, `70 + 50 + 30`, then `70 + 80 + 0`. Each equals 150. Reserved funds already count as posted.

### Recover from durable state

```sql
SELECT from_wallet_id, transfer_id, state, decision
FROM transfers
WHERE next_retry_at <= NOW()
  AND state IN ('ACCEPTED', 'RESERVED', 'COMMITTED', 'ABORTING')
ORDER BY next_retry_at
LIMIT 1000
FOR UPDATE SKIP LOCKED;
```

Claim work with a short lease or update the retry time, release locks, then call the other shard. Retry reservation for `ACCEPTED`, finish Prepare or decide ABORT for `RESERVED`, retry Credit for `COMMITTED`, and retry Cancel for `ABORTING`. Terminal records are no-ops. A missing Kafka command cannot strand a transfer that the indexed scan can find.

Reconcile incrementally per shard, aggregate Kafka facts by transfer key, and audit the long-term ledger offline. Monitor pending age, reservation age, in-transit amount, sequence gaps, CDC lag, mismatches, and completion rate. Investigate discrepancies and repair the actual obligation through audited recovery or a separate adjustment.

## 12. P2.1 Notifications

A completion event flows from the outbox through Kafka to a notification worker and then to a push or webhook provider. Maintain delivery state separately using `(event_id, endpoint_id)`, attempt count, and next retry time.

Use backoff on timeouts, a stable event ID for consumer and webhook deduplication, and a provider idempotency key where supported. A provider may accept a request whose reply never arrives, so delivery depends on the provider's guarantees. A separate dead-letter queue holds exhausted attempts. Batch delivery, cap concurrency by merchant and channel, and isolate retries from live traffic. Notification failures leave transfer settlement intact.

## 13. Reliability and disaster recovery

<div class="table-scroll" role="region" aria-label="Availability and disaster recovery" tabindex="0">

| Failure domain | Design and trade-off |
| --- | --- |
| Single AZ | Each shard spans at least three AZs. Use synchronously durable replicas, verify candidate log completeness, elect safely, and fence the old primary. The target is RPO 0 for acknowledged writes under single-AZ failure. |
| Region | Give each wallet one write-owning home region and keep remote replicas and archives. Asynchronous replication can lose acknowledged writes in a regional disaster. A zero-loss regional contract needs synchronous cross-region durability or consensus, with extra latency, cost, and availability constraints. |
| Overload | At 1M arrivals/s and 800K completions/s, backlog grows by 12M per minute. Bound work per shard, rate-limit hot wallets, and apply backpressure using Kafka lag and pending age. Prioritize committed obligations and reduce new reservations. |

</div>

## 14. Bottlenecks and trade-offs

<div class="table-scroll" role="region" aria-label="Scaling bottlenecks" tabindex="0">

| Bottleneck | Cause | Response |
| --- | --- | --- |
| Database write throughput | Six local commits for the normal cross-shard path | Shards, batching, and a same-shard fast path |
| Cross-shard coordination | Multiple network round trips | Short transactions, bounded concurrency, and placement |
| Hot wallet | Serialization at one wallet row | Isolation, batch credits, and sub-wallets where the product allows |
| Status QPS | Repeated polling | Client backoff, terminal cache, and notifications |
| Ledger storage | Tens of TB each day | Compression, tiering, and object storage |
| Events and recovery | High fan-out with bursts after outages | Kafka partitions and cells, independent consumers, retry budgets, and COMMIT priority |

</div>

<div class="table-scroll" role="region" aria-label="Architecture trade-offs" tabindex="0">

| Design | Main benefit | Cost |
| --- | --- | --- |
| Redis-centered wallet | Fast updates within a single slot | Cross-slot settlement, durable decisions, and replay need additional protocols |
| Distributed ACID | Atomic visibility and database-managed recovery | Cross-partition coordination and contention affect tail latency and cost |
| Sharded SQL and TCC | Local authorization and explicit control of routing and recovery | Write amplification and an application-owned state machine with pending visibility |
| Pure event sourcing | Append-only facts and replay | A cross-partition decision and fresh spending authority still need a protocol |

</div>

## 15. Staff and principal follow-ups

<div class="table-scroll" role="region" aria-label="Design follow-ups" tabindex="0">

| Question | Design answer |
| --- | --- |
| When would you choose distributed SQL? | When both balances must become visible atomically. Benchmark contention and network costs at the target load. |
| Why reserve, and why prepare the receiver? | Reserve prevents double-spend and can be released before a decision. Prepare establishes that B will honor a committed credit. |
| What if the sender debited, or the credit reply was lost? | Keep the obligation in clearing until credit posts. Query or retry the same participant until the result is known. |
| What if Cancel comes first? | Persist a receiver tombstone and reject late Prepare. |
| Why use an outbox if Kafka has exactly-once processing? | The outbox makes write and publication intent atomic. PostgreSQL still guards account changes against duplicates. |
| Can Redis or Kafka order authorize spending? | Accurate authorization requires the current wallet state at its serialization point. |
| How do you avoid a full replay to answer one audit query? | Start from the latest eligible wallet snapshot and read the remaining sequence range through SQL or the archive manifest. |
| What would you try for a hot merchant? | Batch and isolate first. Split receipts only if the spending contract supports it. |
| What does clearing explain, and how do refunds work? | Clearing accounts for debit before credit. Refunds use new, authorized reverse transfers and preserve the original entries. |

</div>

The pivotal boundary is the sender's durable COMMIT. Put its decision, debit, clearing entry, and publication intent in one local transaction, then make every subsequent step safely repeatable. The resulting design provides per-wallet correctness at the cost of temporary cross-wallet visibility gaps and substantial coordination and write amplification. The one-million-TPS plan depends on validating those costs with the actual workload.
