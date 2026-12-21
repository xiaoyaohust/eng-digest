---
title: "Email System Design: Sharded Mailboxes, the SMTP 250 OK Boundary, and Exabyte Storage"
description: "A Gmail-scale mail service for one billion users and 40 billion deliveries a day, built on a durable SMTP 250 OK boundary, per-user SQL transactions, modseq-driven sync, and content-addressed blob storage."
date: 2026-12-20
topic: "Collaboration & Scheduling"
level: [staff, principal]
tags: [system-design, distributed-systems, email, mysql, kafka, storage]
featured: true
draft: false
socialImage:
  src: "/social/email-system.png"
  alt: "Email System Design. Sharded mailboxes, the SMTP 250 OK durability boundary, and exabyte-scale storage."
  width: 1200
  height: 630
---

A remote mail server finishes streaming a message to us, receives `250 OK`, and deletes its own copy. A second later the inbound node that answered loses power. If the message existed only in that node's memory, it is gone. The sender believes it was delivered, the recipient never sees it, and no log anywhere records the loss.

Most of an email service looks like CRUD over folders and flags. The hard parts sit underneath, and this problem really tests four of them:

1. Working with an internet you do not control. SMTP peers time out, retry, and resend, so the system must never lose a message it accepted, must retry safely, and must stay idempotent.
2. Storage at exabyte scale. Deduplication, hot and cold tiering, and cost dominate the design more than request rate does.
3. Treating one user's mailbox as one consistency unit, so that flags, labels, and unread counts stay correct under concurrent devices.
4. Drawing the line between the main path (receive, send, read) and asynchronous enrichment (search, push, anti-spam).

The design below keeps each user's mailbox in a SQL shard keyed by `user_id`, so every mailbox change is a single-shard local transaction. It also pins down the persistence boundary behind an inbound `250 OK`, uses one monotonic `modseq` per mailbox for sync, caching, search versioning, and migration, and reclaims deduplicated attachments safely. Section 17 explains why this replaces an earlier design built on denormalized NoSQL tables.

## 1. Requirements and scope

### Functional priorities

<div class="table-scroll" role="region" aria-label="Functional priorities" tabindex="0">

| Priority | Capability | Scope |
| --- | --- | --- |
| P0.1 | Send | Compose To, Cc, Bcc, body, and attachments. Deliver to local and external domains. A double click or network retry never sends twice. The message appears in Sent immediately. |
| P0.2 | Receive | Accept internet mail over SMTP and local mail, then write it into every recipient's mailbox. Once we reply `250 OK`, the message can never be lost. |
| P0.3 | Browse | Label and folder list with unread counts, newest-first pagination within a folder, message detail, and attachment download. |
| P0.4 | Mailbox state | Read and unread, star, move and label, archive, and delete to Trash with purge after 30 days. Concurrent devices produce correct results and exact unread counts. |
| P1.1 | Search | Search your own mail by sender, subject, body, attachment name, and date range. |
| P1.2 | Anti-spam and anti-virus | Filter inbound spam, phishing, and malware. Stop compromised accounts from mass mailing and protect sending IP reputation. |
| P1.3 | Real-time push and multi-device sync | New mail appears on online clients in real time. An action on one device reaches the others within seconds. |
| P2.1 | Threading | Group messages on the same topic into a conversation. |
| P2.2 | Undo send and scheduled send | Cancel during a short window or send at a chosen time. |
| P3 | Out of scope | IMAP, POP3, and Exchange access, contacts and calendar, mailing lists, S/MIME and PGP, custom enterprise domains and admin consoles, eDiscovery and legal hold, quota billing, AI summaries and smart reply, mailbox import and export. |

</div>

### Three questions that decide the architecture

Daily active users matter less here than three clarifications. Each answer removes a family of designs.

<div class="table-scroll" role="region" aria-label="Clarifying questions" tabindex="0">

| Question | Answer | Consequence |
| --- | --- | --- |
| Do we interoperate with the rest of the internet over SMTP, or is this a closed system? | Interoperate | External dependencies are uncontrolled. We need retry queues and bounces, and exactly-once delivery to other providers is impossible. |
| Once we accept an inbound message, is losing it ever acceptable? | Never | `250 OK` can only be sent after the message is durably persisted. |
| How fresh must search and other devices be? | Your own actions are visible immediately (read-your-writes). Search and other devices may lag by seconds. | This splits what goes into the main transaction from what can be projected asynchronously. |

</div>

Further assumptions:

- 1B registered users and 500M daily active users. Mail is retained until the user deletes it. A message is capped at 25 MB, and larger files go through drive links.
- Each user has a home region, and mailbox data is written in that region.
- The mailbox uses a label model, as Gmail does. Inbox, Sent, Drafts, Spam, and Trash are system labels. A "folder" is a mutually exclusive label, and a message can carry several labels.

### Non-functional requirements

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Property | Target |
| --- | --- |
| Durability | Zero loss after an inbound `250 OK`. Zero loss after a send request returns `202`. |
| Availability | Mail API 99.99%. Inbound SMTP 99.99%, where a brief `4xx` loses nothing because the peer retries. |
| List and detail latency | List P99 < 200 ms. Opening a message P99 < 300 ms. |
| Send acceptance latency | `POST send` P99 < 500 ms. The response only promises that the message is persisted and queued. |
| Delivery latency | Local P50 < 1 s and P99 < 5 s. External delivery is best effort and depends on the peer. |
| Search | Query P99 < 1 s. New mail becomes searchable within 10 s at P99. |
| Consistency | Each user's mailbox is strongly consistent, with read-your-writes and exact counts. Search, push, and other devices are eventually consistent. |
| Delivery semantics | Exactly-once business effect inside the system through idempotency. At-least-once over external SMTP with a stable Message-ID. |
| Scale | 40B mailbox deliveries per day and exabytes of attachments over the years, with horizontal scaling. |
| Security | TLS in transit, encryption at rest, tenant isolation, SPF, DKIM, and DMARC, and HTML sanitization against XSS. |
| Cost | Storage is the largest cost, controlled with deduplication, compression, erasure coding, and hot and cold tiers. |

</div>

Availability and durability are asymmetric in email. Inbound SMTP should return a temporary `4xx` and let the peer retry rather than claim a success it cannot back. SMTP is a store-and-forward protocol, and sending servers usually keep retrying for days. That built-in retry is the best backpressure mechanism the system has.

## 2. Capacity estimation

### Traffic

Assume 1B users and 500M DAU. Each user receives 40 messages a day after the SMTP edge has already rejected obvious spam. Each active user sends 5 messages a day to 2.5 recipients on average. User-driven peaks are 2.5× the average, and inbound peaks are 2×.

<div class="table-scroll" role="region" aria-label="Traffic estimate" tabindex="0">

| Operation | Calculation | Average | Peak |
| --- | --- | ---: | ---: |
| Mailbox deliveries, one per recipient | 1B × 40 = 40B/day | 463K/s | ~1M/s |
| Unique inbound message content | ~15B/day, because one message often reaches several local recipients and newsletters fan out | 175K/s | 350K/s |
| Send requests | 500M × 5 = 2.5B/day | 29K/s | 72K/s |
| Open inbox or a list | 500M × 20 = 10B/day | 116K/s | 290K/s |
| Open message detail | 500M × 30 = 15B/day | 174K/s | 435K/s |
| State changes (read, move, delete) | ~20B/day | 231K/s | 580K/s |
| Search | 500M × 2 = 1B/day | 12K/s | 30K/s |

</div>

User API reads peak around 1M QPS. Mailbox writes, deliveries plus state changes, peak around 1.6M transactions/s. This is not a read-mostly system. It reads heavily and writes heavily.

### Storage

<div class="table-scroll" role="region" aria-label="Storage estimate" tabindex="0">

| Data | Unit size | Per day | Per year (logical) |
| --- | ---: | ---: | ---: |
| Mailbox metadata per recipient: `messages` row, label rows, change log | ~1 KB | 40 TB | 14.6 PB |
| Bodies, deduplicated by unique content and compressed | ~15 KB | 225 TB | 82 PB |
| Attachments: 20% of unique messages, 500 KB average, ~30% saved by content-addressed dedupe | — | ~1 PB | ~380 PB |
| Search index, one document per recipient | ~2 KB | 80 TB | 29 PB |
| Raw inbound spool kept 7 days for replay | ~115 KB | 1.7 PB | ~12 PB rolling |

</div>

Converted to physical storage:

- Blobs (bodies and attachments) with erasure coding at about 1.4×: roughly 650 PB per year.
- Metadata: 14.6 PB × 1.3 for secondary indexes × 3 replicas ÷ 2 for MyRocks compression ≈ 28 PB per year.
- Search index: 29 PB × 2 for primary and replica shards ≈ 58 PB per year.

Three conclusions follow. Bodies and attachments are more than 90% of the bytes, so they belong in object storage and the database stores only references. The search index is larger than the metadata store because it holds one document per recipient, which makes it the second largest cost. And 15 PB of new logical metadata each year means thousands of shards in any database.

### Bandwidth and Kafka

Inbound traffic is 15B unique messages × 115 KB ≈ 1.7 PB per day, an average of 20 GB/s and a peak of 40 GB/s, spread over MX nodes in several regions.

Kafka carries references and metadata, about 1 KB per event, and never message bodies. Each delivery produces roughly three events (`inbound`, `delivery`, `mailbox-events`), plus the state changes. The peak is about 1M × 3 + 0.6M ≈ 3.6M events/s, or 3.6 GB/s of writes and about 11 GB/s on disk at replication factor 3. Split it into several clusters by region and cell.

### Mailbox DB shards

- Writes: 1M deliveries/s × ~5 rows + 0.6M state changes/s × ~4 rows ≈ 7.4M row writes/s at peak.
- Storage: about 19 PB of logical data per year including indexes. At 3 TB per shard, that is about 6,300 new shards per year, each with three replicas.
- With only the first year's 6,300 shards, peak load per shard is about 1,200 row writes/s. Later years add shards, so per-shard write rate keeps falling.

The Mailbox DB is bound by storage capacity, not write QPS. Storage density plus single-user transactions should drive the database choice, not raw write throughput. Section 4 builds on this.

## 3. High-level architecture

The design separates three lanes. Interactive reads, state changes, and send persistence go straight from the Mail API to storage. Anything slow, fanned out, or dependent on the outside world goes through Kafka to workers. Inbound SMTP has its own short synchronous path that ends at a durability boundary.

<figure>
  <div role="region" aria-label="High-level email system architecture" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/email-system/architecture-en.svg" width="1000" height="876" loading="lazy" decoding="async" style="min-width: 760px;" alt="Clients call an API gateway and Mail API, which read and write the sharded Mailbox DB, Redis, the global directory, and the blob store synchronously. External MTAs reach SMTP Inbound, which writes raw MIME to the blob store and an event to Kafka before replying 250 OK. Kafka feeds the delivery pipeline, send scheduler, SMTP outbound sender, indexer, and push fanout. CDC from the Mailbox DB publishes mailbox events that drive search and the push gateway." /></a>
  </div>
  <figcaption>Figure 1. Solid arrows are synchronous calls on the main path. Dashed arrows are asynchronous work driven by Kafka. The Mailbox DB is the only source of truth for mailbox state, and everything to its right is a replayable projection.</figcaption>
</figure>

How to read the diagram:

- **Left lane.** A user's reads, state changes, and send persistence are synchronous Mail API calls against the storage layer. None of them pass through Kafka.
- **Middle lane.** All slow, fan-out, or externally dependent work goes through Kafka to asynchronous workers.
- **Right lane.** SMTP Inbound writes the raw message to the blob store, then writes one event to Kafka. Only when both succeed does it reply `250 OK`.
- **Change stream.** Every Mailbox DB commit reaches Kafka's `mailbox-events` topic through CDC on the binlog rows of `mailbox_changes`. That stream drives search indexing and push.

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility |
| --- | --- |
| Mail API | Authentication, validation, rate limiting, mailbox read and write transactions, send persistence, search orchestration, and signed attachment URLs |
| Push Gateway | Holds WebSocket connections, registers which node holds each user in Redis, and pushes change notifications to clients |
| SMTP Inbound (MX) | SMTP and TLS, edge anti-spam (IP reputation, SPF, DKIM, DMARC), recipient validation, and replying `250` only after persistence |
| Kafka | `inbound` (one event per unique message, references only), `delivery` (one per recipient, key `user_id`), `mailbox-events` (CDC, key `user_id`), and `outbound-smtp` (key recipient domain) with retry topics |
| Delivery Pipeline | The Parser handles each unique message once: MIME parsing, attachment extraction, virus scanning, spam scoring, and per-recipient fan-out. The Mailbox Writer runs one single-user transaction per recipient. |
| Send Scheduler and Dispatcher | Finds due sends (supporting undo and scheduled send), builds MIME and signs DKIM, routes local recipients to internal delivery, and queues external recipients by domain |
| SMTP Outbound Sender | MX lookup, per-domain connection pools and throttling, retry with backoff, and bounces (DSN) |
| Indexer | Consumes `mailbox-events` and writes to Elasticsearch with external versions |
| Push Fanout | Consumes `mailbox-events`, coalesces notifications, and forwards them to the Push Gateway or to APNs and FCM |
| Mailbox DB | SQL sharded by `user_id` (MySQL with MyRocks, managed by Vitess). The single source of truth for mailbox state. |
| Blob Store | S3-style object storage for bodies, content-addressed attachments, and the inbound spool |
| Search (Elasticsearch or OpenSearch) | Per-user routed inverted index, eventually consistent |
| Redis | Inbox first-page and label-count caches, the connection registry, rate-limit counters, and the address directory cache |
| Directory | Small global tables: email address to `user_id`, and `user_id` to shard and home region |

</div>

### Synchronous and asynchronous boundaries

<div class="table-scroll" role="region" aria-label="Synchronous and asynchronous paths" tabindex="0">

| Path | Mode | Reason |
| --- | --- | --- |
| Client → Mail API → Mailbox DB (read, change state, persist a send) | Sync | The user needs immediate confirmation and read-your-writes |
| Client → Mail API → Elasticsearch → Mailbox DB (search) | Sync | The query is synchronous even though indexing is not |
| SMTP Inbound → Blob + Kafka | Sync, before `250` | This is the durability boundary |
| `inbound` → Parser → `delivery` → Mailbox Writer → DB | Async | One message fans out to many shards, scanning is slow, and none of it may hold the SMTP session open |
| Mailbox DB → CDC → `mailbox-events` | Async | Outbox pattern: the commit is the fact, and its event is guaranteed to follow |
| `mailbox-events` → Indexer → Elasticsearch | Async | Search may lag by seconds, and an Elasticsearch outage must not affect sending or receiving |
| `mailbox-events` → Push Fanout → Push Gateway | Async | Push is only a hint (a tickle). A lost push is repaired by pulling. |
| Scheduler → `outbound-smtp` → SMTP Outbound → external MTA | Async | External dependencies are slow and unreliable and may need retries over days |

</div>

## 4. Data model and cache

Every mailbox table's primary key starts with `user_id`. All of a user's data lives on one shard, so every user request is a local transaction on one shard and no request ever needs a cross-shard transaction.

Sharding uses a directory, `user_directory(user_id → shard_id)`, rather than `hash(user_id) % N`. A directory lets us move individual users when a shard grows too large or one user becomes hot, without resharding everything. A few global tables live elsewhere: `address_directory` (email address to `user_id`) and `blob_refs` (partitioned by blob hash).

<figure>
  <div role="region" aria-label="Mailbox shard transaction, blob deduplication, and modseq cache validation" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/mailbox-storage-en.svg" title="Open full-size diagram"><img src="/images/system-design/email-system/mailbox-storage-en.svg" width="1000" height="900" loading="lazy" decoding="async" style="min-width: 760px;" alt="A directory maps each user to one MySQL MyRocks shard. Inside the shard, one local transaction locks the mailboxes row, increments modseq, writes messages, message_labels, label counters, and a mailbox_changes row. Bodies and attachments are stored once under their SHA-256 key, and blob_refs keeps a reference set for each hash with a seven-day grace period before deletion. Redis caches carry the modseq they were built from and are bypassed when older than mseq or the client's min_modseq." /></a>
  </div>
  <figcaption>Figure 2. One user, one shard, one local transaction. The mailbox row's <code>modseq</code> orders every change, deduplicated content lives once in the blob store with a reference set, and caches are trusted only when their <code>modseq</code> is current.</figcaption>
</figure>

### Global directory tables

These are small tables on a separate cluster with read replicas in every region and a Redis cache in front.

```sql
CREATE TABLE address_directory (
  email_address  VARCHAR(320) PRIMARY KEY,  -- normalized (lowercase) address
  user_id        BIGINT NOT NULL,
  status         TINYINT NOT NULL           -- ACTIVE / SUSPENDED / DELETED
);

CREATE TABLE user_directory (
  user_id      BIGINT PRIMARY KEY,
  shard_id     INT NOT NULL,
  home_region  VARCHAR(16) NOT NULL,
  migrating    BOOLEAN NOT NULL DEFAULT FALSE
);
```

### Tables inside a mailbox shard

```sql
-- One row per user. The monotonically increasing modseq is the spine of the design.
CREATE TABLE mailboxes (
  user_id      BIGINT PRIMARY KEY,
  modseq       BIGINT NOT NULL,   -- +1 on every mailbox change
  quota_bytes  BIGINT NOT NULL,
  used_bytes   BIGINT NOT NULL
);

CREATE TABLE labels (
  user_id       BIGINT,
  label_id      INT,              -- 1 INBOX, 2 SENT, 3 DRAFT, 4 SPAM, 5 TRASH, >=100 custom
  name          VARCHAR(255),
  total_count   INT NOT NULL,
  unread_count  INT NOT NULL,
  PRIMARY KEY (user_id, label_id)
);

-- Message metadata, one copy per recipient. Bodies and attachments are references.
CREATE TABLE messages (
  user_id          BIGINT,
  message_id       BIGINT,              -- Snowflake: globally unique, time ordered
  thread_id        BIGINT NOT NULL,
  dedupe_key       BINARY(16) NOT NULL, -- hash(RFC Message-ID), else hash(ingest_id)
  internal_date    BIGINT NOT NULL,     -- arrival time in this mailbox, used for sorting
  from_addr        VARCHAR(320),
  from_name        VARCHAR(255),
  recipients_json  JSON,                -- To/Cc (the sender's own copy also keeps Bcc)
  subject          VARCHAR(998),
  snippet          VARCHAR(200),        -- list preview
  body_blob_key    VARCHAR(80) NOT NULL,  -- body/{sha256}
  headers_blob_key VARCHAR(80),           -- raw headers for "show original"
  attachments_json JSON,                -- [{att_id, name, mime, size, blob_key}]
  size_bytes       INT NOT NULL,
  is_read          BOOLEAN NOT NULL,
  is_starred       BOOLEAN NOT NULL,
  spam_score       SMALLINT,
  state            TINYINT NOT NULL,    -- ACTIVE / PURGED
  trashed_at       BIGINT NULL,
  modseq           BIGINT NOT NULL,
  PRIMARY KEY (user_id, message_id),
  UNIQUE KEY uk_dedupe (user_id, dedupe_key),
  KEY idx_thread (user_id, thread_id, internal_date),
  KEY idx_trash (state, trashed_at)     -- for the 30-day purge job
);

-- Ordered label → message index, the workhorse of list pages.
CREATE TABLE message_labels (
  user_id        BIGINT,
  label_id       INT,
  internal_date  BIGINT,
  message_id     BIGINT,
  is_read        BOOLEAN NOT NULL,      -- the only denormalized mutable field, for "unread only"
  PRIMARY KEY (user_id, label_id, internal_date, message_id),
  KEY idx_unread (user_id, label_id, is_read, internal_date, message_id),
  KEY idx_msg (user_id, message_id)     -- find all label rows of a message on state change
);

-- Change log: both the transactional outbox and the source of multi-device delta sync.
CREATE TABLE mailbox_changes (
  user_id      BIGINT,
  modseq       BIGINT,
  message_id   BIGINT,
  change_type  TINYINT,     -- ADDED / FLAGS / LABELS / REMOVED
  payload      JSON,        -- labels, is_read, and so on after the change
  created_at   TIMESTAMP,
  PRIMARY KEY (user_id, modseq)
);  -- kept for 30 days; CDC reads the binlog and publishes to Kafka mailbox-events

-- Sending: the Idempotency-Key is written in the same transaction as the business rows.
CREATE TABLE outbound_messages (
  user_id               BIGINT,
  message_id            BIGINT,          -- the message in the sender's Sent label
  idempotency_key       VARCHAR(64) NOT NULL,
  rfc_message_id        VARCHAR(255) NOT NULL,  -- <snowflake@mail.example.com>, stable across retries
  status                TINYINT NOT NULL,     -- SCHEDULED / DISPATCHING / DISPATCHED / CANCELLED
  send_at               BIGINT NOT NULL,  -- now + undo window, or the user's chosen time
  dispatch_lease_until  BIGINT NULL,
  PRIMARY KEY (user_id, message_id),
  UNIQUE KEY uk_idem (user_id, idempotency_key),
  KEY idx_due (status, send_at)           -- scanned by the per-shard scheduler
);

CREATE TABLE outbound_recipients (
  user_id     BIGINT,
  message_id  BIGINT,
  rcpt_addr   VARCHAR(320),
  rcpt_type   TINYINT,       -- TO / CC / BCC
  is_internal BOOLEAN,
  status      TINYINT,       -- PENDING / DELIVERED / DEFERRED / BOUNCED
  attempts    INT,
  last_code   VARCHAR(64),   -- last SMTP reply code
  PRIMARY KEY (user_id, message_id, rcpt_addr)
);

-- P2: conversations
CREATE TABLE threads (
  user_id       BIGINT,
  thread_id     BIGINT,
  subject_norm  VARCHAR(255),
  last_date     BIGINT,
  msg_count     INT,
  unread_count  INT,
  PRIMARY KEY (user_id, thread_id)
);

CREATE TABLE thread_refs (
  user_id    BIGINT,
  ref_hash   BINARY(16),     -- hash of one Message-ID
  thread_id  BIGINT,
  PRIMARY KEY (user_id, ref_hash)
);
```

### Blob store layout

<div class="table-scroll" role="region" aria-label="Blob store layout" tabindex="0">

| Key | Content | Properties |
| --- | --- | --- |
| `spool/{ingest_id}` | Raw inbound MIME | Written once, deleted by a 7-day lifecycle rule, used for replay after failures |
| `body/{sha256}` | Text and HTML body, compressed | Content addressed, so a newsletter body is stored once |
| `att/{sha256}` | Attachment | Content-addressed dedupe, erasure coded, moved to cold storage after one year |

</div>

Bodies and attachments are shared across users, so they need reference-based reclamation. A global `blob_refs` table in a wide-column store is partitioned by blob hash:

```text
blob_refs:
  PARTITION KEY  (blob_hash)
  CLUSTERING KEY (user_id, message_id)
```

It stores a reference set, not a counter. Inserts and deletes are idempotent, so retries can never miscount. The table only sees single-key access and needs no transactions, which makes a wide-column store a good fit here. The database comparison below explains why the mailbox store itself does not use one.

### Search document

```jsonc
{
  "user_id": 12345,            // also the routing key
  "message_id": 7301,
  "thread_id": 7299,
  "from": "bob@x.com", "to": ["..."], "cc": ["..."],
  "subject": "...",
  "body": "...",               // plain text of the first 100 KB of the body
  "attachment_names": ["invoice.pdf"],
  "labels": [1, 101],
  "has_attachment": true,
  "internal_date": 1734567890000
}
// Indexed with version = modseq and version_type = external.
// is_read and is_starred are not indexed (see P1.1).
```

### Redis

<div class="table-scroll" role="region" aria-label="Redis keys" tabindex="0">

| Key | Content | Purpose |
| --- | --- | --- |
| `mseq:{user_id}` | Current `modseq` | Cache version. The writer updates it after commit, and a Lua compare-and-set only lets it increase. |
| `list:{user_id}:{label_id}` | First 50 summaries and the `modseq` they were built at | Opening the inbox, the hottest path |
| `lbl:{user_id}` | Per-label counts and `modseq` | Unread counts in the sidebar |
| `conn:{user_id}` | Set of Gateway nodes holding the user's connections, with TTL | Push routing |
| `rl:send:{user_id}` | Send-rate counter | Stopping mass mailing |
| `addr:{email}` | `user_id` and shard | Inbound recipient validation, the most frequent global read |

</div>

Each cached value carries the `modseq` it was built from, and it only counts as a hit when that equals `mseq:{user_id}`. Every write returns the new `modseq` to the client, and the client's next read sends it as `min_modseq`. If the cached `modseq` is older, the read bypasses the cache and goes to the primary. This guarantees read-your-writes exactly, instead of relying on delete-after-write invalidation, which has a classic race between deleting a key and a concurrent reader refilling it with stale data.

### Choosing the mailbox database

The Mailbox DB is SQL sharded by `user_id`: MySQL with the MyRocks storage engine, with Vitess handling shard routing and migration. The realistic alternatives compare as follows.

<div class="table-scroll" role="region" aria-label="Database comparison" tabindex="0">

| Dimension | Sharded SQL (MySQL + MyRocks / Vitess) ✅ | Wide-column (Cassandra, Bigtable, Scylla) | Distributed SQL (Spanner, TiDB, CockroachDB) | DynamoDB |
| --- | --- | --- | --- | --- |
| Atomic multi-row update for one user | Local transactions, natively | Atomic only within one partition. Cross-partition logged batches have no isolation, and counters cannot share a batch with regular tables. | Supported, with one-phase commit inside one key range | `TransactWriteItems` caps at 100 items and doubles write cost |
| Multiple access paths (label and time, thread, Message-ID dedupe, unread only) | Local secondary indexes on the same shard, maintained in the same transaction | One denormalized table per path, with write amplification and self-managed consistency | Global secondary indexes, so writes cross nodes | GSIs are asynchronous and eventually consistent |
| Storage density, the bottleneck here | MyRocks is LSM with compression and uses about half the space of InnoDB | LSM with the best compression | Moderate | Managed and billed per GB, the most expensive |
| Write throughput | Add shards. Per-shard QPS is low in this problem. | Linear scaling, the strongest | Automatic splits | Automatic |
| Frequent deletes and moves | No special issue | Tombstones: archiving keeps deleting from Inbox, so Inbox reads scan many tombstones | No special issue | No special issue |
| Resharding and operations | Needs a tool such as Vitess. Directory sharding moves individual users. | Adding nodes rebalances automatically | Automatic | Fully managed |
| Cost and lock-in | Open source | Open source | Spanner ties you to GCP. Few public TiDB or CockroachDB cases run at hundreds of petabytes. | The most expensive at this scale |

</div>

Why sharded SQL wins here:

- **Every request is scoped to one user.** SQL's real weakness is cross-shard joins and transactions, and this access pattern never triggers it. What remains are SQL's biggest strengths: single-shard ACID and secondary indexes.
- **Mailbox operations are naturally multi-row atomic.** Moving a message deletes one `message_labels` row, inserts another, changes two label counters, advances `modseq`, and appends a change-log row. In SQL that is one local transaction. In Cassandra you either accept drifting unread counts (counter increments are not idempotent, so a retry double counts) or build an outbox, a projector, and reconciliation yourself, which is far more complex.
- **The bottleneck is storage density, not write QPS (section 2).** Cassandra's main advantage is write throughput, which this problem does not need. MyRocks brings LSM-level compression to SQL. Facebook's migration of its user database from InnoDB to MyRocks is a public production example of the space savings.
- **Cassandra's tombstone problem is real for mail.** Inbox is both the most read and the most deleted partition, because archiving, deleting, and moving all remove a row from Inbox. Accumulated tombstones make the hottest read steadily slower.
- **When to choose differently.** On GCP, Spanner with interleaved tables rooted at `user_id` gives single-user transactions plus automatic sharding and removes the Vitess operational burden. For append-and-read workloads that need no exact counts, such as a compliance archive, Cassandra or Bigtable is cheaper.

<div class="table-scroll" role="region" aria-label="Other component choices" tabindex="0">

| Component | Choice | Alternatives considered | Reasoning |
| --- | --- | --- | --- |
| Search | Elasticsearch or OpenSearch, `routing = user_id` | (1) In-shard full-text indexes such as MySQL `FULLTEXT` or Postgres GIN. (2) Custom per-user Lucene segments in object storage, loaded on demand. | (1) Strongly consistent and one fewer system, but weak CJK tokenization and relevance. Index maintenance competes with OLTP for IO and buffer pool, and the index (29 PB/year) is bigger than the metadata, which would double the storage bottleneck on the most expensive tier. (2) The cheapest, since cold users' indexes use no memory or SSD, but costly to build. A good evolution path at 10× scale. |
| Queue | Kafka | SQS, RabbitMQ | Per-`user_id` ordering (search versions, push), replay (index rebuilds, disaster recovery), and high throughput. Kafka has no native delayed messages, so SMTP retries use tiered retry topics (1m, 10m, 1h, 6h), and undo and scheduled send use the database scheduler. |
| Large objects | S3-style object store with erasure coding | `BLOB` columns in the database, HDFS | Database BLOBs put the most bytes on the most expensive tier and amplify replication and backups. Object storage is replicated, cheap, and tierable. |
| Cache | Redis | Memcached | Needs sets (connection registry), TTL, and atomic Lua compare-and-set |
| `blob_refs` | Wide-column (Cassandra or similar) | Inside the Mailbox DB | It is accessed by `blob_hash`, a different dimension from user sharding, and only needs idempotent set inserts and deletes without transactions |

</div>

### Consistency by data type

<div class="table-scroll" role="region" aria-label="Consistency choices" tabindex="0">

| Data | Consistency | Implementation |
| --- | --- | --- |
| Mailbox metadata and label counts | Strong per user | Single-primary shard with semi-synchronous replication to another AZ. User requests read the primary by default, or a replica that has caught up to `min_modseq`. |
| Send idempotency records | Strong | Unique index, written in the same transaction as the business rows |
| Search index | Eventual, P99 < 10 s | CDC → Kafka → Indexer with external versions |
| Push | Best effort | Push only a `modseq` hint, and the client pulls the delta |
| Blobs | Write once, immutable | Content addressed and readable immediately after write |
| Address directory | Read-heavy, eventual | Global read replicas plus cache. A new account is written to the directory before it starts accepting mail. |
| External delivery | At-least-once | Stable Message-ID so the peer can deduplicate |

</div>

## 5. External API

All endpoints take an OAuth bearer token. The `user_id` always comes from the token and never from the URL, which prevents reading someone else's mailbox by editing a path. Pagination uses opaque cursors, and every write response returns the latest `modseq`.

Attachments are uploaded before sending:

```http
POST /v1/attachments
{ "filename": "invoice.pdf", "mime": "application/pdf", "size": 812345, "sha256": "..." }

→ 201 { "attachment_id": "att_9f1", "upload_url": "<pre-signed URL, valid 15 minutes>" }
```

The client uploads directly to object storage with `PUT`. A virus scan runs asynchronously after upload, and only a clean attachment can be referenced by a send.

Sending:

```http
POST /v1/messages:send
Idempotency-Key: 6c0e...-uuid
{
  "to": ["a@x.com"], "cc": [], "bcc": ["c@y.com"],
  "subject": "Q4 plan", "body_html": "...", "body_text": "...",
  "attachment_ids": ["att_9f1"],
  "in_reply_to": "msg_123",          // optional, for threading
  "send_at": null                    // optional, scheduled send
}

→ 202 { "message_id": "msg_456", "status": "SCHEDULED",
        "undo_until": "...", "modseq": 88123 }

POST /v1/messages/{id}:cancelSend
→ 200 { "status": "CANCELLED" }  |  409 { "error": "ALREADY_SENT" }
```

Browsing:

```http
GET /v1/labels
→ 200 { "labels": [ { "label_id": 1, "name": "INBOX", "total": 1520, "unread": 12 } ],
        "modseq": 88123 }

GET /v1/messages?label_id=1&unread_only=false&limit=50&cursor=<opaque>
→ 200 { "messages": [ { "message_id", "thread_id", "from_name", "subject", "snippet",
                        "internal_date", "is_read", "has_attachment" } ],
        "next_cursor": "...", "modseq": 88123 }

GET /v1/messages/{id}
→ 200 { "headers": {...}, "body_html": "<sanitized HTML>",
        "attachments": [ { "att_id", "name", "size", "mime" } ],
        "labels": [1], "is_read": true }

GET /v1/messages/{id}/attachments/{att_id}
→ 302 Location: <signed URL, valid 5 minutes>
```

Changing state:

```http
PATCH /v1/messages/{id}
{ "add_labels": [101], "remove_labels": [1], "is_read": true }    // an incremental intent, not a full overwrite
→ 200 { "modseq": 88124 }

POST /v1/messages:batchModify
{ "message_ids": [...up to 1000], "add_labels": [], "remove_labels": [1], "is_read": true }
→ 200 { "modseq": 88130 }

POST /v1/mailbox/jobs       // for example "mark all as read" or "empty trash"
{ "type": "MARK_ALL_READ", "label_id": 1 }
→ 202 { "job_id": "job_77" }

DELETE /v1/messages/{id}                    // move to Trash
DELETE /v1/messages/{id}?permanent=true     // only allowed for messages already in Trash
```

Search and sync:

```http
GET /v1/search?q=from:bob invoice after:2026/01/01&limit=50&cursor=...
→ 200 { "messages": [ ...summaries... ], "next_cursor": "..." }

GET /v1/mailbox/changes?since_modseq=88100&limit=500
→ 200 { "changes": [ { "modseq", "message_id", "type", "payload" } ],
        "modseq": 88124, "has_more": false }
→ 410 Gone  // since_modseq is older than the retention window; resync fully

WS  /v1/stream   // server push: { "type": "mailbox_changed", "modseq": 88124 }
```

## 6. P0.1 Sending mail

A send has five requirements at once: one click sends once, the API returns quickly, external delivery may fail or take days, local recipients receive within seconds, and the message shows up in Sent immediately.

The API only persists and queues. In one local transaction on the sender's shard it writes the Sent copy and the send task, then returns `202`. The Send Scheduler and SMTP Outbound do the actual delivery asynchronously. Externally, delivery is at-least-once with a stable Message-ID. Local recipients skip SMTP and reuse the inbound pipeline's Mailbox Writer.

Figure 3 shows both delivery directions. This section follows the outbound half, and section 7 follows the inbound half.

<figure>
  <div role="region" aria-label="Inbound and outbound email delivery flows" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/delivery-flows-en.svg" title="Open full-size diagram"><img src="/images/system-design/email-system/delivery-flows-en.svg" width="1000" height="1020" loading="lazy" decoding="async" style="min-width: 760px;" alt="Outbound: the client posts a send with an Idempotency-Key, one sender-shard transaction writes the Sent copy and the outbound task, and the API returns 202. The scheduler claims due sends with a compare-and-set, local recipients go to the delivery topic and Mailbox Writer, and external recipients go to per-domain SMTP queues with retries at 1m, 10m, 1h, and 6h for up to five days before a bounce. Inbound: SMTP Inbound checks the connection, validates recipients, writes raw MIME to the spool and an event to Kafka with acks=all, and only then replies 250 OK. A failure before that point returns 451. The Parser scans and fans out per recipient, and the Mailbox Writer deduplicates with dedupe_key in a single-user transaction." /></a>
  </div>
  <figcaption>Figure 3. Outbound, the durable point is the sender-shard commit before <code>202</code>. Inbound, it is spool plus Kafka before <code>250 OK</code>. Everything after either point is retryable and idempotent.</figcaption>
</figure>

### Flow

1. The client has already uploaded attachments directly to object storage with `POST /v1/attachments`, and the virus scan has passed.
2. `POST /v1/messages:send` arrives at the Mail API with an `Idempotency-Key`. The API authenticates, checks the recipient count (≤ 500) and quota, and applies a send-rate limit in Redis.
3. The body is written to `body/{sha256}` in the blob store, which is idempotent.
4. One local transaction runs on the sender's shard:

```sql
BEGIN;
-- Always lock the mailboxes row first and take the new modseq (avoids deadlocks, see P0.4).
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;

INSERT INTO outbound_messages
  (user_id, message_id, idempotency_key, rfc_message_id, status, send_at)
VALUES (:u, :mid, :idem, :rfc_id, 'SCHEDULED', :now + 10000);
-- uk_idem conflict → ROLLBACK, look up the existing message_id and return it unchanged

INSERT INTO messages (user_id, message_id, ..., is_read, modseq)
VALUES (:u, :mid, ..., 1, :modseq);
INSERT INTO message_labels (user_id, label_id, internal_date, message_id, is_read)
VALUES (:u, 2 /* SENT */, :now, :mid, 1);
INSERT INTO outbound_recipients (...) VALUES (...);   -- one row per recipient
UPDATE labels SET total_count = total_count + 1 WHERE user_id = :u AND label_id = 2;
INSERT INTO mailbox_changes (user_id, modseq, message_id, change_type, payload)
VALUES (:u, :modseq, :mid, 'ADDED', ...);
COMMIT;
```

5. The API returns `202` with `message_id`, `status: SCHEDULED`, `undo_until`, and `modseq`.
6. Each shard runs one Send Scheduler, with leader election. About every 200 ms it scans for due tasks and claims each with a compare-and-set, which is also how it races against undo:

```sql
SELECT user_id, message_id FROM outbound_messages
 WHERE status = 'SCHEDULED' AND send_at <= :now
 ORDER BY send_at LIMIT 500;

UPDATE outbound_messages
   SET status = 'DISPATCHING', dispatch_lease_until = :now + 60000
 WHERE user_id = :u AND message_id = :m AND status = 'SCHEDULED';
-- continue only if exactly 1 row changed
```

7. The Dispatcher builds the MIME without a Bcc header and signs it with DKIM. Local recipients become `delivery` events keyed by the recipient's `user_id` and go straight to the Mailbox Writer. External recipients are grouped by domain and written to `outbound-smtp` keyed by domain. When every write succeeds, the task becomes `DISPATCHED`.
8. The SMTP Outbound Sender resolves MX records (cached), opens TLS connections, and reuses per-domain connection pools with throttling. Several recipients at the same domain go in one SMTP transaction.
   - `2xx`: the recipient becomes `DELIVERED`.
   - `4xx`, including greylisting: `DEFERRED`, then tiered retry topics at 1m, 10m, 1h, 6h, and so on for up to 5 days.
   - `5xx`, or still failing after 5 days: `BOUNCED`, and a bounce message (DSN) is delivered to the sender's Inbox.
9. Delivery status is written back to `outbound_recipients` with idempotent single-shard updates.

### Pitfalls interviewers probe

- **"Can you guarantee exactly-once delivery?"** No. If the connection drops after `DATA` and before the `250` arrives, we cannot know whether the peer kept the message. We must retry, and the peer may receive it twice. Every retry reuses the same `rfc_message_id`, and major providers, including our own inbound path, deduplicate by Message-ID. Inside the system, the `Idempotency-Key` plus a compare-and-set state machine gives an exactly-once business effect.
- **Where does the `Idempotency-Key` live?** In the unique index on `outbound_messages`, written in the same transaction as the business data. No window exists where the key is recorded without the business write, or the reverse. Keeping it in Redis would open exactly that window. It shares the lifetime of the Sent message, is tiny, and needs no TTL.
- **Bcc leakage.** The MIME sent to To and Cc recipients must never contain a Bcc header. Bcc appears only in the SMTP envelope's `RCPT TO`. The sender's own Sent copy keeps the Bcc list.
- **Why write Sent at request time instead of after delivery?** Users expect to see the message in Sent immediately, and delivery can take days. Delivery status lives separately in `outbound_recipients`, so the UI can show "sent" or "partially bounced". It also makes undo send natural (P2.2).
- **Why not scan for spam or call SMTP synchronously in the API?** An external MX can take tens of seconds to answer, and synchronous calls would exhaust the API thread pool. Attachments are scanned at upload, and outbound spam scoring runs in the Dispatcher.
- **Why don't local recipients use SMTP?** Skipping it saves a TLS handshake and a MIME parse and lowers latency. Local delivery must still reuse the same Mailbox Writer, so filtering rules, spam handling, and deduplication behave identically on the recipient side.
- **Domain partitioning makes `gmail.com` a hotspot.** One large domain can be 30% of outbound traffic, more than one partition can carry. Large domains are split into sub-partitions with key `domain + hash(recipient) % K`, and the peer's per-domain concurrency limit is enforced by a global token bucket in Redis.
- **Sending IP reputation.** New and suspicious accounts use a separate IP pool, so one compromised account cannot get the whole service's IPs blocklisted.

### Failure modes

<div class="table-scroll" role="region" aria-label="Send failure modes" tabindex="0">

| Failure | Consequence | Handling |
| --- | --- | --- |
| API crashes after commit, and the client times out and retries | Duplicate request | The same `Idempotency-Key` hits the unique index and returns the existing `message_id` |
| Dispatcher writes to Kafka and crashes before marking `DISPATCHED` | Duplicate dispatch | Downstream is idempotent per `(message_id, recipient)`: locally through `dedupe_key`, externally by checking whether the recipient is already `DELIVERED` before sending |
| Dispatcher crashes and the task stays `DISPATCHING` | Message not sent | The Scheduler reclaims it after the lease expires |
| Peer returns `4xx` or greylists | Delay | Exponential backoff for up to 5 days, then a bounce |
| An entire recipient domain is down | Backlog for that domain | Per-domain partitions and circuit breakers keep other domains unaffected |
| Sending IPs are blocklisted | Widespread bounces | Monitor bounce and complaint rates, switch IP pools, and suspend suspicious accounts |

</div>

### Scaling

- The Mail API is stateless and scales horizontally.
- Scheduler load is small: 72K sends/s at peak, spread over thousands of shards, is single digits to a few dozen per shard per second, so scanning `idx_due` costs almost nothing.
- SMTP Outbound scales consumers per domain partition. The limit is usually the peer's rate limit rather than our machines, so outbound needs per-domain traffic shaping.

## 7. P0.2 Receiving mail

An external MTA delivers over SMTP. The moment we reply `250 OK`, responsibility for the message moves from the sender to us. After that we filter, parse, classify, write into each recipient's mailbox, and deduplicate repeated deliveries.

The design has two phases, shown on the inbound side of Figure 3:

- **Phase A, synchronous inside the SMTP session.** Edge checks, then raw MIME to the blob spool, then an event to Kafka with `acks=all`. Only then do we reply `250 OK`. Any failure returns `451` so the peer retries later.
- **Phase B, asynchronous.** The Parser processes each unique message once: it parses the MIME, moves attachments into content-addressed storage, scans for viruses, scores for spam, and fans out per recipient. The Mailbox Writer runs once per recipient: it applies the user's filters, chooses labels, and writes with one single-user transaction.

### Flow

1. An external MTA connects to an MX host, which runs SMTP Inbound. It checks IP reputation, real-time blocklists (RBLs), and connection rate limits, and negotiates STARTTLS.
2. At `RCPT TO`, it looks up the address directory through the Redis cache. A nonexistent address is rejected with `550` immediately instead of being accepted and bounced later. Any address outside our domains is rejected, so we never act as an open relay.
3. During `DATA` it streams the message (≤ 25 MB) while verifying SPF, DKIM, and DMARC. A DMARC failure under a `reject` policy gets a `5xx`.
4. The durability boundary: `PUT spool/{ingest_id}` to object storage, durable across AZs. Then write the `inbound` event `{ingest_id, rcpts[], auth_results, blob_key}` to Kafka with `acks=all` and `min.insync.replicas=2`. Then reply `250 OK`.
5. The Parser consumes `inbound`. It parses the MIME, writes the body to `body/{sha256}` and attachments to `att/{sha256}` (skipping any that already exist), scans for viruses, scores spam from content, authentication results, and sender reputation, and emits one `delivery` event per recipient, keyed by the recipient's `user_id`.
6. The Mailbox Writer consumes `delivery`. Events for one user land in one partition and are processed serially. It applies the user's filters and allowlist, chooses labels (INBOX or SPAM plus custom labels), computes `thread_id` (P2.1), and runs a single-user transaction:

```sql
BEGIN;
UPDATE mailboxes
   SET modseq = LAST_INSERT_ID(modseq + 1), used_bytes = used_bytes + :size
 WHERE user_id = :u;

INSERT INTO messages
  (user_id, message_id, thread_id, dedupe_key, internal_date, ..., is_read, modseq)
VALUES (:u, :mid, :tid, :dkey, :now, ..., 0, :modseq);
-- uk_dedupe (user_id, dedupe_key) conflict → already delivered: ROLLBACK, ack the event, stop

INSERT INTO message_labels (user_id, label_id, internal_date, message_id, is_read)
VALUES (:u, :label, :now, :mid, 0);                    -- one row per label
UPDATE labels SET total_count = total_count + 1, unread_count = unread_count + 1
 WHERE user_id = :u AND label_id IN (:labels);
INSERT INTO mailbox_changes (user_id, modseq, message_id, change_type, payload)
VALUES (:u, :modseq, :mid, 'ADDED', ...);
COMMIT;
```

7. After commit, CDC publishes the `mailbox_changes` row to `mailbox-events`. The Indexer indexes it, Push Fanout notifies devices, and another consumer writes `(blob_hash, user_id, message_id)` into `blob_refs`.

The `dedupe_key` is `hash(Message-ID)` when an RFC Message-ID exists and `hash(ingest_id)` otherwise. It covers two kinds of duplicates: SMTP-level resends when the peer never saw our `250`, and pipeline replays after a consumer crash. The unique index includes `user_id`, so delivering one message to both A and B is two legitimate deliveries and never collides.

### Pitfalls interviewers probe

- **When to send `250 OK`, the biggest trap.** Only after the spool write is durable and Kafka has acknowledged the event. Replying earlier loses mail whenever a node dies. If anything fails, reply `451`, not `5xx`. A `4xx` makes the peer retry, while a `5xx` makes it bounce the message back to the sender.
- **Why not write the Mailbox DB inside the SMTP session?** A message can have dozens of local recipients on dozens of shards. Any slow shard would stall the session, the peer would time out and resend, and we would get duplicates. The durability boundary should be a single, highly available write (blob plus Kafka), with the fan-out deferred to the asynchronous phase.
- **Why not put the raw message in Kafka?** A 25 MB message would crush Kafka, whose default message limit is 1 MB, and replication and page cache would suffer badly. Kafka carries only the reference. This is the claim-check pattern.
- **The blob write and the Kafka write are not atomic. What happens?** If the blob succeeds and Kafka fails, we reply `451` and the peer resends. The orphaned spool object is removed by the 7-day lifecycle rule. If Kafka succeeds but our `250` never reaches the peer, the peer resends and `dedupe_key` drops the duplicate. Any partial failure between the two writes is safe. This is the single most important point to explain clearly in this problem.
- **Reject as early as possible, at `RCPT` or `DATA`.** Once a message has been accepted and is then judged as spam, it can only go to the Spam label. It must not be bounced. Spam senders are usually forged, so a bounce hits an innocent third party (backscatter) and gets our IPs blocklisted.
- **Can an accepted message with a virus simply be dropped?** It can be quarantined or have its attachment stripped, with a notice left for the recipient and an audit record kept. Ordinary mail must never be silently discarded.
- **A newsletter for 5 million local users.** The body and attachments are stored once, through content addressing, and the message fans out to 5 million `delivery` events. Mailbox Writer throughput becomes the bottleneck, so bulk mail uses a separate low-priority `delivery` topic and never delays ordinary mail.

### Failure modes

<div class="table-scroll" role="region" aria-label="Receive failure modes" tabindex="0">

| Failure | Consequence | Handling |
| --- | --- | --- |
| Blob store or Kafka unavailable | Cannot persist | Reply `451` (temporary rejection). The peer retries for days. |
| SMTP Inbound crashes before replying `250` | Peer never sees `250` | The peer resends, and `dedupe_key` removes any duplicate |
| Malformed MIME crashes the Parser (poison message) | Partition stalls | Retry N times, then move to a DLQ. The spool copy remains and is replayed after a fix. The Parser runs in a sandbox with time and memory limits. |
| A mailbox shard is failing over | Deliveries to that shard fail | Failed events move to a per-shard retry topic so other users in the same partition are not blocked behind them |
| Virus scanning slows down | Backlog | Autoscale. Degrade by delivering the body first and showing attachments as "scanning" until they pass. |
| A regional disaster rolls the Mailbox DB back by seconds | Recent deliveries lost | Replay the last N hours from Kafka `inbound` and `delivery` plus the 7-day spool. `dedupe_key` keeps replay idempotent. |

</div>

### Scaling

- MX records point at several regions. SMTP Inbound is stateless apart from the connection itself and scales horizontally.
- The Parser scales with Kafka partitions. Scanning happens once per unique message, 350K/s at peak, not once per recipient.
- The Mailbox Writer handles 1M deliveries/s at peak, partitioned by `user_id` and scaled by consumer count.
- Hot mailboxes, such as a `support@` address receiving hundreds of messages per second, serialize on the `mailboxes` row lock. The Writer micro-batches per user and writes N messages in one transaction, cutting the number of transactions per second. Partitioning Kafka by `user_id` makes this batching straightforward.

## 8. P0.3 Browsing the mailbox

Opening the inbox is the most frequent read. It needs fast pagination, exact unread counts, quick message opens, and attachment downloads that never pass through API servers.

Unread counts come straight from the counters in `labels`, never from `COUNT`. Lists are range scans on the `message_labels` primary key with keyset cursors. Message detail is a primary-key lookup on `messages`, with the body fetched from the blob store. Attachments download directly from object storage or a CDN through short-lived signed URLs.

### Queries

The sidebar:

```sql
SELECT label_id, name, total_count, unread_count FROM labels WHERE user_id = :u;
```

Opening Inbox first checks `list:{user_id}:1` in Redis and returns it if the `modseq` matches. Otherwise it queries the shard:

```sql
SELECT ml.message_id, ml.thread_id, ml.is_read,
       m.from_name, m.subject, m.snippet, m.internal_date,
       m.attachments_json IS NOT NULL AS has_att
  FROM message_labels ml
  JOIN messages m ON m.user_id = ml.user_id AND m.message_id = ml.message_id
 WHERE ml.user_id = :u AND ml.label_id = :label
   AND (ml.internal_date < :cur_date
        OR (ml.internal_date = :cur_date AND ml.message_id < :cur_id))
 ORDER BY ml.internal_date DESC, ml.message_id DESC
 LIMIT 50;
-- unread only: add ml.is_read = 0 and use idx_unread
```

Opening a message:

```sql
SELECT * FROM messages WHERE user_id = :u AND message_id = :m AND state = 'ACTIVE';
```

The API then fetches the body by `body_blob_key`, sanitizes the HTML, and returns it. An attachment download first confirms that the message belongs to the caller, then redirects with `302` to a signed URL for `att/{sha256}` valid for 5 minutes.

### Pitfalls interviewers probe

- **`OFFSET` pagination.** Page 1,000 skips 50,000 rows, and new arrivals shift pages so items repeat or disappear. Use a keyset cursor on `(internal_date, message_id)`.
- **How the cursor predicate is written.** Tuple comparison `(a, b) < (x, y)` cannot use the composite index in some MySQL versions. Expand it to `a < x OR (a = x AND b < y)`.
- **Sort by `internal_date`, not the `Date` header.** Senders can forge the `Date` header, and bad clocks can skew it badly.
- **No `COUNT(*)` for unread counts.** It is O(N) for large mailboxes. Maintain counters in the same transaction instead.
- **Why join `messages` instead of copying subject, sender, and snippet into `message_labels`?** Fifty primary-key lookups on the same shard take well under a millisecond because recent messages sit in the buffer pool. Denormalizing would store the summary three times for a message with three labels, adding about 30% to metadata, and storage is this system's bottleneck. `is_read` is the only denormalized field because "unread only" needs it in the index. With a stricter latency target you could choose to denormalize, and that trade-off is worth stating explicitly.
- **Replicas and read-your-writes.** A user's own change must be visible immediately. Read from the primary by default, and use a replica only once it has applied the request's `min_modseq`.
- **Shared attachment keys.** Attachments are content addressed across users, so a download URL must be signed per request, short-lived, and issued only after checking that the message belongs to the caller. A permanent or guessable URL would leak other people's attachments.
- **HTML body safety.** Sanitize HTML before returning it to prevent XSS. Load external images through a proxy so tracking pixels cannot reveal the user's IP address and open time.

### Failure modes

<div class="table-scroll" role="region" aria-label="Browse failure modes" tabindex="0">

| Failure | Consequence | Handling |
| --- | --- | --- |
| Shard primary fails over (10–30 s) | Writes fail and reads may slow | Reads fall back to replicas (slightly stale lists are acceptable). Writes return `503` and clients back off and retry. |
| Redis fails | Every cache lookup misses | Go to the database, with per-shard rate limits and singleflight request coalescing to prevent a stampede |
| Blob read fails | Body cannot be opened | Retry another replica or region |

</div>

### Scaling

- Peak reads of about 1M QPS spread over tens of thousands of shards leave little load per shard. The real danger is a burst after mass cache invalidation.
- Inbox first pages and counts live in Redis Cluster, and attachments are served through a CDN with signed URLs.
- Huge mailboxes with tens of millions of messages are not special in SQL: a range scan on an ordered index does not depend on total size.

## 9. P0.4 Mailbox state and unread counts

Read and unread, star, adding and removing labels, archive, and delete must all work while a phone and a browser act at the same time. Unread counts must be exact, and bulk operations such as "mark all as read" and "empty trash" must not hurt the shard.

Each operation is one single-user local transaction. Conditional updates and incremental intents (add or remove a label) make operations idempotent and safe under concurrency. Counters change in the same transaction. Every transaction advances `modseq` and appends to `mailbox_changes`. Bulk operations become asynchronous chunked jobs.

### Flow

Marking a message read:

```sql
BEGIN;
-- Always lock the mailboxes row first.
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;

UPDATE messages SET is_read = 1, modseq = :modseq
 WHERE user_id = :u AND message_id = :m AND is_read = 0;
-- 0 rows changed: already read → ROLLBACK and return the current modseq
-- (idempotent, and no modseq is consumed)

UPDATE message_labels SET is_read = 1 WHERE user_id = :u AND message_id = :m;   -- idx_msg
UPDATE labels SET unread_count = unread_count - 1
 WHERE user_id = :u
   AND label_id IN (SELECT label_id FROM message_labels
                     WHERE user_id = :u AND message_id = :m);
INSERT INTO mailbox_changes VALUES (:u, :modseq, :m, 'FLAGS', '{"is_read":true}', NOW());
COMMIT;
```

Archiving, which removes the message from Inbox:

```sql
BEGIN;
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;
DELETE FROM message_labels
 WHERE user_id = :u AND label_id = 1 AND internal_date = :d AND message_id = :m;
-- only if exactly 1 row was deleted, adjust counters (idempotent)
UPDATE labels SET total_count = total_count - 1, unread_count = unread_count - :was_unread
 WHERE user_id = :u AND label_id = 1;
INSERT INTO mailbox_changes VALUES (:u, :modseq, :m, 'LABELS', '{"removed":[1]}', NOW());
COMMIT;
```

Deleting adds the TRASH label, removes the other labels (recording them in the payload so the message can be restored), and sets `trashed_at`. A purge job on each shard scans `idx_trash` for messages older than 30 days, deletes their rows, subtracts `used_bytes`, and writes a `REMOVED` change. Downstream consumers then delete the search document and the `blob_refs` reference.

### Pitfalls interviewers probe

- **Two devices at once.** The phone marks a message read while the browser moves it to another folder. Both transactions lock the `mailboxes` row first and therefore run serially, and both changes take effect (read and moved) instead of the later one overwriting the earlier. The key is that the API expresses incremental intent (`add_labels`, `remove_labels`, `is_read`) rather than "set labels to [...]". A full overwrite would lose updates.
- **Deadlocks.** If transactions for one user lock rows in `messages` and `labels` in different orders, they deadlock. Every transaction locks the `mailboxes` row first, which serializes all writes for a user and rules deadlocks out.
- **An offline device replays an old action.** The phone marks a message unread while offline and submits it later, after the browser has permanently deleted the message. The conditional update changes 0 rows or finds `state = PURGED`, so the API returns `404` or a no-op, and the client gets the current state through delta sync.
- **Unread count drift.** Every counter change is driven by the number of rows actually affected, so counts move only when state really changes. A low-frequency per-user check also runs: sampled verification, or a recount triggered when a counter goes negative.
- **No giant transaction for bulk operations.** "Mark all as read" may touch 200,000 messages. One transaction would hold the `mailboxes` lock for a long time, build an enormous undo log, and cause replication lag. Instead, create a mailbox job that walks an `(internal_date, message_id)` cursor in transactions of 500 rows. The UI updates optimistically, and a recount after the last chunk corrects the counters.
- **"Doesn't keeping counters in the transaction create a hotspot?"** Only within one user. A typical user writes a few times per second at most. Large mailboxes receiving hundreds of messages per second use the micro-batching from P0.2.

### Failure modes

<div class="table-scroll" role="region" aria-label="Mailbox state failure modes" tabindex="0">

| Failure | Consequence | Handling |
| --- | --- | --- |
| Transaction commits but the response is lost, and the client retries | Duplicate request | The conditional update changes 0 rows and returns the current state idempotently |
| Shard failover | Writes fail briefly | Semi-synchronous replication: at least one replica receives the binlog before commit, so acknowledged writes survive. During failover the API returns `503` and clients back off. |
| Bulk job crashes midway | Partially done | The job records its cursor and resumes from it. Every chunk is idempotent. |
| CDC lag | Search and push are slower | Correctness is unaffected. Monitor CDC lag and alert on it. |

</div>

### Scaling

- State changes peak at about 580K/s, which is low per shard across thousands of shards.
- When a shard grows too large or a user becomes too hot, move that user: set `migrating`, copy a snapshot, catch up by `modseq`, freeze writes briefly (under one second), switch `user_directory`, and finish. `modseq` makes catch-up simple, which is a major advantage of directory sharding over hash sharding.

## 10. P1.1 Search

Users search their own mail by sender, subject, body, attachment name, and date. The SQL shards are not built for full-text search.

Elasticsearch or OpenSearch serves as a separate search tier. Documents are routed by `user_id`, so a user's documents sit on one shard and each query touches one shard. Indexing is driven asynchronously by `mailbox-events`, with `modseq` as the external version so reordering and replay are safe. Elasticsearch returns only candidate `message_id`s, and the final result is filtered against the Mailbox DB.

<figure>
  <div role="region" aria-label="Multi-device state sync and externally versioned search indexing" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/sync-and-search-en.svg" title="Open full-size diagram"><img src="/images/system-design/email-system/sync-and-search-en.svg" width="1000" height="900" loading="lazy" decoding="async" style="min-width: 760px;" alt="A phone marks a message read and a laptop archives it at the same time. Both transactions lock the mailboxes row first, so they commit serially as modseq 88124 and 88125 and both changes take effect. CDC publishes the changes to mailbox-events partitioned by user_id. Push Fanout sends a mailbox_changed hint through the Push Gateway, and each device pulls changes since its last modseq. The Indexer writes Elasticsearch with version equal to modseq and version_type external, so a replayed older event with version 88120 is rejected. Search results are filtered against the Mailbox DB with state ACTIVE." /></a>
  </div>
  <figcaption>Figure 4. The same per-user <code>modseq</code> orders concurrent device writes, tells clients what to pull, and versions search documents. Push only carries a hint, and the database stays the source of truth for both sync and search results.</figcaption>
</figure>

### Indexing

The Indexer consumes `mailbox-events`, which are partitioned by `user_id`, so each user's events arrive in order.

- `ADDED`: read the `messages` row and the body blob, build the document, and write it with `version = modseq` and `version_type = external`.
- `LABELS`: partially update the `labels` field, also versioned.
- `FLAGS` (read, star): skip. These fields are not indexed.
- `REMOVED`: delete the document by version.

### Querying

```jsonc
GET mail-idx-0421/_search?routing=12345
{
  "query": { "bool": {
    "filter":   [ { "term": { "user_id": 12345 } },
                  { "term": { "from": "bob@x.com" } },
                  { "range": { "internal_date": { "gte": 1735689600000 } } } ],
    "must":     [ { "multi_match": { "query": "invoice",
                    "fields": ["subject^3", "body", "attachment_names"] } } ],
    "must_not": [ { "terms": { "labels": [4, 5] } } ]
  } },
  "sort": [ { "internal_date": "desc" }, { "message_id": "desc" } ],
  "search_after": [ ...cursor from the previous page... ],
  "size": 60,
  "_source": false
}
```

The candidate `message_id`s are then fetched and filtered in the Mailbox DB:

```sql
SELECT message_id, thread_id, from_name, subject, snippet, internal_date, is_read
  FROM messages
 WHERE user_id = :u AND message_id IN (:ids) AND state = 'ACTIVE';
```

For `is:unread`, filter on `is_read` at this step. Elasticsearch over-fetches (60 to return 50), and if too few survive, fetch again, up to three rounds.

### Pitfalls interviewers probe

- **Reordering and replay.** A `LABELS` event for a message can be processed before a replayed `ADDED`. With `modseq` as the external version, Elasticsearch only accepts a larger version and discards stale events automatically.
- **Resurrection after delete, which few people know about.** After deleting a document, Elasticsearch keeps its version tombstone only for `index.gc_deletes`, 60 seconds by default. An old `ADDED` replayed after that recreates the document. The defense is the `state = 'ACTIVE'` filter when results are joined back to the database, so deleted mail is never returned, plus periodic reconciliation that removes such stray documents.
- **Deleted mail must never be searchable.** This is a privacy issue, not only a user-experience issue. The join-back filter guarantees it even while the index is behind.
- **Why are read and starred flags not indexed?** Elasticsearch documents are immutable, so an update is a delete plus a full reindex. State changes peak at 580K/s, and indexing them would double index writes. Label changes (archive, delete) are also frequent, but filters such as `in:inbox` and "exclude Trash and Spam" must run in Elasticsearch, so labels stay in the document.
- **Why not dual-write Elasticsearch synchronously with the database?** A slow or failing Elasticsearch would drag down sending and receiving, and two writes can partially succeed. Search is an enhancement and should be a replayable asynchronous projection.
- **Fat shards for very large users.** A user with tens of millions of messages makes one shard much larger than others. `routing_partition_size` spreads one routing key over several shards.
- **Index cost.** At 29 PB per year: index only the first 100 KB of body text, skip Spam, and move indexes of users inactive for over a year to a frozen tier (searchable snapshots on object storage). Their first search is slower, but cost drops sharply.

### Failure modes

<div class="table-scroll" role="region" aria-label="Search failure modes" tabindex="0">

| Failure | Consequence | Handling |
| --- | --- | --- |
| Elasticsearch cluster down | Search unavailable | Return `503` with "search is temporarily unavailable". Sending, receiving, and browsing are unaffected. |
| Indexer backlog | New mail not searchable | Monitor consumer lag, scale out, and alert when the SLO is exceeded |
| Index lost or corrupted | Some mail permanently unsearchable | Rebuild per user from the database and blobs. Compare database and index document counts daily on a sample and rebuild any user that differs. |

</div>

### Scaling

- Peak indexing is over 1M documents/s. Split it across dozens of Elasticsearch clusters with the user-to-cluster mapping in the directory, use the bulk API, and set `refresh_interval` to 5 seconds as a balance between freshness and throughput.
- Queries peak at only 30K QPS and touch one shard each, so they are not the bottleneck. Index storage and write cost are.

## 11. P1.2 Anti-spam and anti-virus

Most SMTP traffic on the internet is spam. The goal is to stop it as early as possible while keeping the cost of misclassifying legitimate mail low. On the outbound side, the goal is to stop compromised accounts from mass mailing and damaging the reputation of every sender on the service.

The defense has three layers:

- **Connection layer, inside the SMTP session, where `5xx` rejection is allowed.** IP reputation, RBLs, per-IP rate limits, reverse DNS, and SPF, DKIM, and DMARC. It is the cheapest layer and stops most traffic.
- **Content layer, in the Parser after `250`.** An ML classifier over content, URLs, sender reputation, authentication results, and the user's own history, plus multi-engine virus scanning in a sandbox. The only possible verdicts are "move to Spam" or "quarantine". Bounces are not allowed.
- **User layer.** User filters and contact allowlists. "Report spam" and "not spam" feedback flows through `mailbox-events` into a feedback pipeline that updates models and sender reputation.

Outbound protection uses per-user rate limits, lower quotas for new accounts, outbound content scoring, anomaly detection (sudden volume spikes, high bounce rates) that freezes accounts automatically, and a separate IP pool for suspicious traffic.

The inbound path runs: connection checks, `RCPT` validation, authentication checks during `DATA`, `250` after persistence, then the Parser's virus scan and classifier score, then the Mailbox Writer's INBOX or SPAM decision with the user's rules, and finally user feedback into the feedback pipeline.

### Pitfalls

- **Errors cost different amounts.** Filing an important message as spam is far worse than letting one spam message through. An ML score therefore never causes a silent drop. At worst a message goes to Spam, where the user can still find it.
- **Scan once.** Scan each unique message once, not once per recipient. Cache verdicts by attachment `sha256`, so a repeated attachment reuses the earlier result.
- **Decompression bombs.** Limit decompressed size, nesting depth, and file count.

### Failure modes and scaling

Failure policies differ by component. If the classifier fails, fail open: deliver to Inbox, mark the message "not scanned", rescan after recovery, and move it to Spam if needed. Delaying legitimate mail costs more. If virus scanning fails, fail closed for attachments: deliver the body, but block attachment downloads until the scan passes. Letting a virus through costs more.

Scanning volume follows unique messages, about 350K/s at peak. The classifier is a separate inference cluster that scales on CPU or GPU. Because connection-layer filtering keeps most spam out entirely, every later stage carries much less load.

## 12. P1.3 Real-time push and multi-device sync

New mail should appear in real time, actions on one device should reach the others, and push messages can be lost.

Push is only a hint (a tickle) and carries no data. The database is the only source of truth. When a client receives a hint, or reconnects, it pulls the delta since the last `modseq` it saw. A lost push only means the user sees a change a little later, never an inconsistent state. The sync half of Figure 4 shows this loop.

### Flow

1. A transaction commits, CDC publishes to `mailbox-events`, and Push Fanout consumes it.
2. Push Fanout looks up `conn:{user_id}` in Redis, finds the Gateway nodes, and pushes `{"type":"mailbox_changed","modseq":N}` over WebSocket.
3. For mobile devices that are not connected, it sends APNs or FCM notifications only for new Inbox mail, coalesced and rate limited.
4. The client pulls the delta:

```sql
SELECT modseq, message_id, change_type, payload
  FROM mailbox_changes
 WHERE user_id = :u AND modseq > :since
 ORDER BY modseq
 LIMIT 500;
```

5. If `:since` is older than the 30-day retention window, the API returns `410` and the client resyncs fully: labels plus the first page of each folder.

### Pitfalls

- **What if a push is lost?** Push does not need to be reliable. Clients pull every 60 seconds as a fallback and again on every reconnect. Correctness rests entirely on `modseq` delta sync.
- **Coalescing.** One bulk operation can produce thousands of changes. Send at most one hint per user per second.
- **Why not push the new message content directly?** Then push would have to be reliable, ordered, and duplicate free, which moves the complexity into the push path. Multiple devices, offline periods, and reconnects would all cause divergent state.
- **Stale connection registry entries.** Gateway nodes renew TTLs with heartbeats, so entries for a dead node expire on their own.
- **Reconnect storms.** When a Gateway is redeployed or fails, many clients reconnect and pull deltas at once. Clients add random jitter to reconnects, and deploys drain connections gradually.

### Failure modes and scaling

- If a Gateway node dies, its connections drop, clients reconnect to other nodes and pull deltas, and nothing is lost.
- If the Redis registry fails, push stops temporarily and clients fall back to polling.
- At a peak of about 150M concurrent connections and 200K connections per node, the service needs about 750 Gateway nodes. Push events peak around 1.6M/s, and coalescing makes actual pushes far fewer.

## 13. P2.1 Threading

When the Mailbox Writer delivers a message, it hashes every Message-ID in `In-Reply-To` and `References` and looks them up in `thread_refs`, scoped to the user. A match joins that conversation. Otherwise a new conversation starts. The message's own Message-ID and every Message-ID in its `References` are then written to `thread_refs`. To avoid merging unrelated replies, the normalized subject (without `Re:` and `Fwd:`) must also be similar.

```sql
SELECT thread_id FROM thread_refs WHERE user_id = :u AND ref_hash IN (:ref_hashes) LIMIT 1;

-- open a conversation, using idx_thread
SELECT * FROM messages WHERE user_id = :u AND thread_id = :t ORDER BY internal_date;
```

A reply can arrive before the original. Because the reply's `References` already wrote the original's Message-ID into `thread_refs`, the original joins the same conversation when it arrives. That is why every reference is written, not only the message's own Message-ID. A message that references two existing conversations is rare. Pick one and do not merge afterward. Conversations longer than 100 messages split into a new conversation.

All of this happens on one shard in one transaction, so threading adds no new failure modes or scaling concerns. If the inbox is displayed by conversation, add a `thread_labels` table ordered by `(user_id, label_id, last_date)`.

## 14. P2.2 Undo send and scheduled send

Both reuse `outbound_messages.send_at`. Undo send sets `send_at = now + undo window`, and scheduled send sets `send_at` to the user's chosen time. Undo is one compare-and-set:

```sql
UPDATE outbound_messages SET status = 'CANCELLED'
 WHERE user_id = :u AND message_id = :m AND status = 'SCHEDULED';
-- 1 row changed: success; in the same transaction, move the Sent copy back to Drafts
-- 0 rows changed: the Scheduler dispatched first → 409 ALREADY_SENT
```

The undo window shown in the UI should be slightly shorter than the server's `send_at` to leave a buffer. Time comes from the database clock. A send scheduled months ahead stays in the database and never goes into Kafka, which has no delayed messages and does not retain data that long.

If the Scheduler goes down, mail goes out a little late once the standby takes over. Several Scheduler instances running at once are still safe, because the compare-and-set ensures each message is dispatched once. The `idx_due` scan is small and never a bottleneck.

## 15. Reliability and disaster recovery

<figure>
  <div role="region" aria-label="Multi-AZ and multi-region reliability with overload protection" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/reliability-en.svg" title="Open full-size diagram"><img src="/images/system-design/email-system/reliability-en.svg" width="1000" height="880" loading="lazy" decoding="async" style="min-width: 760px;" alt="Each region runs three availability zones. A mailbox shard has a primary and two replicas with semi-synchronous replication, Kafka uses replication factor 3 with min.insync.replicas 2, and blobs are erasure coded across zones. MX records point to several regions. Mail arriving outside a user's home region is persisted locally before 250 OK and forwarded through a cross-region inbound topic. If the home region fails, an asynchronous DR replica is promoted with an RPO of a few seconds, and lost deliveries are replayed from Kafka and the seven-day spool. Under overload SMTP Inbound returns 451 so senders buffer, and priorities run from interactive API through normal delivery and bulk delivery to reindexing." /></a>
  </div>
  <figcaption>Figure 5. Zone failures lose nothing that was acknowledged. A region failure can lose a few seconds of state changes but no accepted mail, because spool and Kafka events replay idempotently. Under overload, SMTP's own retries become backpressure.</figcaption>
</figure>

### Multiple availability zones

- A mailbox shard has one primary and two replicas across three AZs, with semi-synchronous replication: at least one replica receives the binlog before commit.
- Kafka runs across AZs with replication factor 3 and `min.insync.replicas = 2`.
- Blob erasure-coding stripes are spread across AZs.

### Region failure

- Each user has a home region, and MX records point at several regions.
- When mail arrives in a region that is not the recipient's home, that region persists it first (spool plus local Kafka), replies `250`, and forwards it to the home region through a cross-region replicated `inbound` topic.
- If the home region fails entirely, promote the asynchronously replicated DR replica (RPO of a few seconds). Deliveries lost in those seconds are replayed from `inbound` and `delivery` events and the 7-day spool, and `dedupe_key` keeps the replay idempotent. State changes made in those seconds, such as marking a message read, can be lost. That is an explicitly accepted trade-off.

### Overload protection

- **Inbound backpressure.** When the `delivery` backlog crosses a threshold, SMTP Inbound answers new connections with `451`. Sending servers across the internet buffer for us and retry later, which is SMTP's built-in backpressure.
- **Priorities.** Interactive API, then normal mail delivery, then bulk mail delivery, then reindexing. Under overload, search and bulk delivery degrade first.

### Deletion and privacy

- Permanent deletion or account closure deletes the shard rows, emits `REMOVED` events, and removes search documents and `blob_refs` entries. A blob is physically deleted only after it has had no references for a 7-day grace period. The grace period closes the race where a check finds no references just as a new delivery starts referencing the blob.
- Backups are handled with per-user data keys that encrypt metadata. Closing an account destroys the key (crypto-shredding), which makes the data in backups unreadable. Shared attachments use convergent encryption with content-derived keys, because per-user keys would make cross-user deduplication impossible.

## 16. Bottlenecks

<div class="table-scroll" role="region" aria-label="Bottleneck analysis" tabindex="0">

| Component | Bottleneck? | Cause | Response |
| --- | --- | --- | --- |
| Blob storage | Yes, the largest cost | About 650 PB of physical storage per year | Content-addressed dedupe, erasure coding, cold storage after one year |
| Search index | Yes, the second largest cost | One document per recipient, bigger than the metadata | Index only the first 100 KB of body, skip Spam, frozen tier |
| Mailbox DB | Storage capacity yes, QPS no | 15 PB of logical data per year | MyRocks compression, directory sharding, per-user migration |
| Mailbox Writer | During bursts | Fan-out of large newsletters | Priority topics and micro-batching |
| SMTP Outbound | Limited by peers | Rate limits and reputation at large domains | Per-domain sub-partitions, a global token bucket, IP pool isolation |
| Push Gateway | No, scales linearly | Memory grows with connections | Horizontal scaling and push coalescing |
| Kafka | No | Carries references only, about 3.6 GB/s at peak | Separate clusters per region and cell |
| Address directory | Read hotspot | Every `RCPT TO` looks it up | Global read replicas plus Redis |

</div>

## 17. How the design evolved

This design revises an earlier version of the same problem. The largest change moves the mailbox from denormalized NoSQL tables to SQL sharded by `user_id`.

<div class="table-scroll" role="region" aria-label="Design revisions" tabindex="0">

| Earlier design | This design | Reason |
| --- | --- | --- |
| Several denormalized NoSQL tables, separate read and unread tables, cross-table consistency through an outbox and a projector | SQL sharded by `user_id` with single-user local transactions, and `message_labels.is_read` denormalized into the index | Mailbox operations are naturally multi-row atomic, counts stay exact, tombstones disappear, and the bottleneck is storage rather than write QPS, so Cassandra's main advantage goes unused |
| The web server scans for spam and viruses synchronously when sending | Attachments are scanned at upload, and outbound scoring runs in the asynchronous Dispatcher | API latency stays stable regardless of scanner health |
| Sent is written only after delivery succeeds | Sent is written at request time, and delivery status is tracked separately | Sent is visible immediately, and undo and scheduled send fall out naturally |
| The incoming queue "must be durable" | `250` only after the blob and Kafka (`acks=all`) both succeed. Raw MIME uses claim-check and never enters Kafka. Failures return `451`. | The durability boundary is defined at the protocol level, and partial failure between the two writes is shown to be safe |
| Direct RPC push of content after the database write | Push only a `modseq` hint and let clients pull the delta | Lost pushes do not affect correctness, and devices converge naturally |
| Asynchronous Elasticsearch indexing with a join back to the database | Adds `modseq` external versions, the `gc_deletes` resurrection problem, unindexed read flags, and `routing = user_id` | Handles reordering and replay, limits index write amplification, and keeps each query on one shard |
| Attachments in object storage | Content-addressed dedupe, a `blob_refs` reference set, and grace-period reclamation | Large savings for newsletters and common attachments, with correct deletion |
| Hot users handled by adding a bucket to the partition key | Ordered SQL indexes have no wide-partition limit. A hot user only serializes its own writes, handled with micro-batching, and an oversized shard is solved by moving users. | The nature of the problem changed, so the remedy changed with it |

</div>

## 18. Staff and principal follow-ups

<div class="table-scroll" role="region" aria-label="Interviewer follow-ups" tabindex="0">

| Question | Answer |
| --- | --- |
| Why not Cassandra? | Every request stays within one user, so SQL's cross-shard weakness never applies. Mailbox operations need multi-row atomicity and exact counts. The bottleneck is storage density, and MyRocks already gives LSM-level compression. Cassandra also suffers from tombstones on Inbox. |
| Can you guarantee exactly-once delivery? | Not externally, because SMTP is at-least-once. A stable Message-ID lets the peer deduplicate. Inside the system, idempotency keys, `dedupe_key`, and compare-and-set state machines give an exactly-once effect. |
| When do you reply `250 OK`? | After the raw message is in object storage and Kafka has acknowledged the event with `acks=all`. Any failure returns `451`. |
| How do you keep unread counts exact? | Counters change in the same local transaction as the state, and only when a conditional update actually changed a row. Low-frequency reconciliation runs as a backstop. |
| Why is search eventually consistent, and can deleted mail show up? | The index is an asynchronous projection, so an Elasticsearch outage cannot affect mail flow. Every result is filtered against the database with `state = 'ACTIVE'`, so deleted mail is never returned. |
| What if a push is lost? | Push is only a hint. Clients pull deltas by `modseq` and also poll periodically as a fallback. |
| One message to 5 million local users? | Body and attachments are stored once, fan-out uses a low-priority `delivery` topic, and the Writer micro-batches. |
| Hot recipient domains such as `gmail.com`? | Split into sub-partitions by domain plus recipient hash, and respect the peer's limits with a global token bucket. |
| How do you reshard? | Directory sharding moves users one at a time: snapshot, catch up by `modseq`, freeze briefly, switch the directory. |
| How do you delete deduplicated attachments safely? | `blob_refs` stores a reference set rather than a counter, so operations are idempotent, and a blob is deleted only after 7 days without references. |
| Does a region failure lose mail? | Mail that received `250` is never lost. The spool and Kafka events survive, the DR replica is promoted, and replay is idempotent through `dedupe_key`. A few seconds of state changes can be lost. |
| How do you stop compromised accounts from mass mailing? | Per-user rate limits, new-account quotas, outbound scoring, anomaly detection with automatic freezing, and a separate IP pool for suspicious traffic. |
| Isn't serializing one user's writes too slow? | A typical user writes a few times per second at most. Large mailboxes micro-batch, and a user can be moved to a less loaded shard if needed. |

</div>

The difficulty of an email system lies in three places, none of them the feature list. The first is talking to an internet you do not control without losing or duplicating mail: inbound replies `250` only after the blob and Kafka writes are durable, Message-ID, `dedupe_key`, and idempotency keys deduplicate the whole path, and external delivery accepts at-least-once. The second is that a mailbox is a natural consistency unit: SQL sharded by `user_id` keeps state and unread counts correct with single-user local transactions, and one monotonic `modseq` drives cache validation, multi-device delta sync, search versioning, and user migration. The third is the cost of exabyte storage: large objects go to content-addressed object storage, metadata is compressed with MyRocks, and search is routed per user and tiered. Search, push, and anti-spam are asynchronous projections of the change log. They can be replayed and degraded, and their failures never stop mail from being received, sent, or read.
