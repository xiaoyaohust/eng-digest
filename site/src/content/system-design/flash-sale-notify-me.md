---
title: "Flash Sale Notify Me System Design: 10 Million Reminders Before the Sale Opens"
description: "How to deliver 10 million push, email, and SMS reminders before a flash sale opens when the providers set the sending speed: work backwards from the start time, claim every send with a conditional write, and sweep two tables against each other to find anyone who was missed."
date: 2026-12-24
topic: "Real-Time Systems"
level: [staff, principal]
tags: [system-design, notifications, flash-sale, dynamodb, postgresql, sqs, idempotency, scheduling]
featured: true
draft: false
socialImage:
  src: "/social/flash-sale-notify-me.png"
  alt: "Flash Sale Notify Me System Design. 10 million reminders delivered before the sale opens."
  width: 1200
  height: 630
---

A flash sale page has a "Notify me" button. A user taps it once, and before the sale opens the system reminds them by push, email, or SMS. They can cancel at any time. The largest sale has 10 million subscribers, and a reminder that arrives after the opening is worthless because the stock is already gone.

Writing down a subscription is easy. The hard part is that 10 million messages have to leave before a fixed moment, and the speed at which they leave is decided by APNs, FCM, and the SMS carriers. Adding machines does not help. Neither does a faster database.

This article covers the reminder only. What happens after the sale opens, when millions of people press Buy for the same few items, is covered in [Flash Sale System Design](/system-design/flash-sale-system/).

One division of labor runs through the whole design: **the subscriptions table decides who should be notified, the deliveries table decides who already was, and queues only move work around.** Queue messages may be duplicated or lost, because comparing the two tables is enough to repair either case.

1. Each channel starts early enough to finish inside its own provider quota: about 14 minutes ahead for push, 50 for SMS, and 90 for email.
2. Subscriptions are keyed by sale and user and spread over 256 buckets, so a double click is harmless, no partition runs hot, and the whole audience can be scanned in seconds.
3. Every change to a subscription carries a version, so an old request that arrives late cannot undo a newer one.
4. A conditional write on `deliveries` decides which sender may contact a user, and a sweep before the deadline finds anyone who was missed.
5. If a sender crashes after the provider accepted a message, push and email are sent again and SMS is not.

## Requirements and scope

### Functional priorities

<div class="table-scroll" role="region" aria-label="Functional priorities" tabindex="0">

| Priority | Capability | Scope |
| --- | --- | --- |
| P0.1 | Subscribe and cancel | The button subscribes or cancels and always shows the correct state. Double clicks, retries, and several devices never create two subscriptions. |
| P0.2 | Remind before the opening | Every active subscriber is notified before the sale opens, including in a sale with 10 million subscribers. |
| P0.3 | Reliable delivery | Nobody is missed, nobody is notified twice, and nobody is notified after canceling. Short provider failures are retried automatically. |
| P1.1 | Sale moved or canceled | Reminders follow the new time. Anyone who already received the old reminder receives a correction. |
| P1.2 | Channels and opt-out rules | Push, email, and SMS, with unsubscribe links, SMS STOP, bounces, and spam complaints. |
| P2.1 | Restock alerts | When stock is released after a sellout, notify people in batches sized to the stock. Never wake everyone at once. |
| P2.2 | Abuse prevention | Stop scripts from mass subscribing, subscribing strangers, or running up the SMS bill. |
| P3 | Out of scope | Price drop alerts, an in-app inbox, calendar integration, A/B tests on copy, showing how many people have signed up, and personalized send times. |

</div>

### Three assumptions that shape the design

<div class="table-scroll" role="region" aria-label="Assumptions that shape the design" tabindex="0">

| Question | Assumption here | If the answer is the opposite |
| --- | --- | --- |
| Should the reminder arrive before the opening or exactly at it? | Sending finishes at least 3 minutes before the opening, and the copy states an absolute time, "Opens at 10:00". | Server push cannot reach everyone in the same second. The app has to schedule a local notification in advance. |
| Should unsent reminders still go out after the opening? | No. They are recorded as `EXPIRED`. | Move `deadline_at` later and change the copy to "The sale is on now". |
| Which is worse, a missed reminder or a duplicate? | Push and email would rather repeat. SMS would rather miss. | If every channel must be exactly once, only providers that accept an idempotency key qualify. |

</div>

### Non-functional requirements

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Concern | Target |
| --- | --- |
| Timeliness | 99% of push notifications are handed to the provider 3 minutes before the opening, and 99.9% before the opening. |
| Subscribe latency | P99 100 ms. |
| Completeness | Every subscription that returned 200 has an outcome before the opening: sent, failed, or skipped, with the reason. |
| Duplicates | Below 0.01% for push and email. SMS is never repeated because of a system retry. |
| Cancellation | Once a cancel returns 200, any reminder not yet handed to the provider is not sent. |
| Availability | 99.95% for the subscribe API. The sending path may pause briefly, provided it catches up before the opening. |
| Durability | A subscription that returned 200 survives the loss of one availability zone. |
| Isolation | Sending load does not affect the subscribe API, and a large sale does not slow down small ones. |

</div>

## Capacity: the provider sets the pace

The planning day has 1,000 sales averaging 10,000 subscribers each, plus one sale with 10 million. That makes 20 million subscriptions per day.

In the large sale, 80% choose push, 30% choose email, and 2% choose SMS, and some people choose more than one channel. The push audience is 8 million people with 1.25 devices each, or 10 million devices split evenly between iOS and Android. Within 10 minutes of the announcement, 5 million people press the button.

### Subscription traffic

<div class="table-scroll" role="region" aria-label="Subscription traffic estimates" tabindex="0">

| Item | Calculation | Design target |
| --- | --- | --- |
| Subscription writes | 5M ÷ 600 s = 8.3K/s, with a 2.5× burst | 20K/s |
| Button state reads | 3 page opens each, 15M ÷ 600 s = 25K/s | 60K QPS |
| Daily average writes | 20M ÷ 86,400 s | About 230/s, so the peak is close to 100 times the average |

</div>

### How long sending takes

<div class="table-scroll" role="region" aria-label="Sending time by channel" tabindex="0">

| Channel | Volume | Rate limit | Time to finish |
| --- | --- | --- | --- |
| Android push | 5M devices | FCM allows 600,000 messages per minute per project by default. Use 9K/s to leave headroom. | 9.3 minutes |
| iOS push | 5M devices | APNs publishes no fixed limit. Follow the pace of the same user batches, about 9K/s. | 9.3 minutes |
| Email | 3M messages | Depends on the account. Assume a negotiated 1K/s. | 50 minutes |
| SMS | 200K messages | One US short code sends 100 per second. | 33 minutes |

</div>

FCM counts messages, not requests, so batching calls does not raise the limit. An ordinary quota increase adds at most 25%. A temporary quota for a large event has to be requested at least 15 days ahead and is available at most twice a year. The 100 per second for SMS is typical of a US short code, while a toll-free number gets 3 per second.

Scanning the subscriptions and filling the queue takes less than 20 seconds. Sending takes from 9 to 50 minutes. The bottleneck is the provider quota, so the sender fleet is sized to the quota and extra machines sit idle.

### Working backwards from the opening

A fixed start time would be wrong for almost every sale, so each channel computes its own:

```text
send_at = start_at - buffer - 1.2 * audience / rate

PUSH    buffer  3 min    1.2 *  9.3 min   ->  start at T-14 min
EMAIL   buffer 30 min    1.2 * 50   min   ->  start at T-90 min
SMS     buffer 10 min    1.2 * 33   min   ->  start at T-50 min
```

The buffer covers the network, the final sweep, and the time a person needs to react. Email is slow to land in an inbox, so it gets the largest one. A sale with 10,000 subscribers finishes in seconds and therefore starts around T-3 minutes.

### Storage and side costs

<div class="table-scroll" role="region" aria-label="Storage and cost estimates" tabindex="0">

| Item | Calculation | Result |
| --- | --- | --- |
| Subscriptions | 20M/day × 200 B, kept 30 days | 120 GB, plus one index |
| Delivery records | ~22M/day × 300 B, kept 30 days | 200 GB |
| Contacts | 100M users × 1 KB | 100 GB |
| Scanning the large sale | 10M × 200 B = 2 GB, strongly consistent | ~500K read units, under $0.10 |
| Push delivery writes | 8M people ÷ 9.3 minutes × 2 writes each | ~29K writes/s |
| Queue messages | 8M people ÷ 100 per message | 80,000 messages, ~144/s |

</div>

Two of these numbers steer the design. Scanning 10 million subscriptions is so cheap that a second scan to look for missing people is easy to justify. And with 100 people in each message, queue throughput stops being a concern.

## High-level architecture

A tap on the button waits for one database write and nothing else. Everything that sends a reminder runs in the background and has no user waiting on it.

<figure>
  <div role="region" aria-label="High-level Notify Me architecture with the synchronous and asynchronous boundary" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/architecture-en.svg" width="1000" height="1250" loading="lazy" decoding="async" style="min-width: 760px;" alt="Above a dashed line, the synchronous part: a client calls the API Gateway, which calls the Subscription Service, which reads and writes the DynamoDB tables subscriptions, contacts, and deliveries. Below the line, the asynchronous part: the Sale Service publishes to the Kafka topic sale-events, the Scheduler stores sales and jobs in PostgreSQL and starts due jobs, Fanout Workers scan subscriptions by bucket and put messages of 100 users into SQS queues for push, email, and SMS, and Senders take quota from Redis, claim deliveries, call APNs, FCM, the email provider, or the SMS provider, and record results. Provider webhooks return to the API Gateway. A separate line runs from the Subscription Service directly to SQS for people who subscribe after sending has started." /></a>
  </div>
  <figcaption>Figure 1. Double borders mark message queues. Solid teal arrows are synchronous and dashed orange arrows run in the background. The violet line is the exception: someone who subscribes after sending has started gets a one-user message written directly by the Subscription Service.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility | When it fails |
| --- | --- | --- |
| API Gateway | Authentication and per-user rate limits | Requests are rejected and the client retries. |
| Subscription Service | Writes subscriptions, returns button state, handles opt-outs and webhooks | New subscriptions stop. Existing ones are still sent. |
| DynamoDB | Subscriptions, contacts, and delivery records | Subscribing and sending both pause and resume on recovery. |
| Kafka `sale-events` | Sale created, moved, and canceled events from the flash sale system | A change of time takes effect later. |
| Scheduler and PostgreSQL | Compute when each channel starts, launch due jobs, record progress | Several instances run, so another one takes over. |
| Fanout Worker | Scans subscriptions by bucket and packs 100 users per message | Another worker continues from the last cursor. |
| SQS | Buffers batches, delays retries, holds the dead-letter queue (DLQ) | Duplicate messages are absorbed by `deliveries`. |
| Sender | Checks opt-outs, claims the send, respects the rate, calls the provider, records the result | The message becomes visible again and another instance handles it. |
| Redis | Per-provider send quota | Each machine falls back to a fixed rate. |

</div>

### Where synchronous ends

- **Synchronous:** click → Gateway → Subscription Service → successful DynamoDB write → 200. There is no queue, because one write takes a few milliseconds and the user expects the button to change immediately.
- **Asynchronous:** sale event → jobs → scan when due → enqueue → send → provider receipt. No user request waits on any of it.

The queue between the scan and the send exists because the two run at very different speeds. The scan ends in less than 20 seconds and push alone takes more than 9 minutes. Without a queue, the scanning process would have to wait on providers the whole time, and one slow batch would hold back everybody behind it.

## Data model

### Two kinds of data, two databases

<div class="table-scroll" role="region" aria-label="Task data and per-user data" tabindex="0">

| | Task data | Per-user data |
| --- | --- | --- |
| Content | Sales, send jobs, scan progress | Subscriptions, contacts, delivery records |
| Volume | A few thousand jobs per day | Tens of millions of rows per day |
| Writes | Moving a sale changes the sale and several jobs together | Each write touches one row |
| Reads | Due jobs, unfinished shards | By primary key, or a scan by sale bucket |
| Store | PostgreSQL | DynamoDB |

</div>

No transaction ever spans the two. The only links between them are `topic_id` and `job_id`.

### `subscriptions`: who should be notified

```text
subscriptions
  PK  topic_bucket   "sale:8841#137"     -- topic_id + '#' + hash(user_id) % 256
  SK  user_id        42
      topic_id       "sale:8841"         -- for the GSI
      status         ACTIVE | CANCELED | NOTIFIED
      channels       {"PUSH", "EMAIL"}
      version        3                   -- incremented on every change
      created_at, updated_at
      expire_at                          -- TTL, 30 days after the sale ends

GSI by_user:   PK user_id,  SK topic_id  -- the "my reminders" list
```

- **The primary key is the uniqueness rule.** One user has one row per sale, so repeated clicks cannot create a second subscription.
- **256 buckets spread the writes.** A single DynamoDB partition takes at most 1,000 writes and 3,000 reads per second. If 20,000 subscriptions per second landed on one key, most would be throttled. Across 256 buckets, each one gets about 80 per second.
- **Bucketing costs a single user nothing.** The bucket is computed from `user_id`, so reading a button state is still one primary key lookup.
- **Channels share one row.** The button is a single switch. With one row per channel, a cancel would touch three rows and need a plan for finishing only some of them.
- **Two topic types share the table.** `sale:{sale_id}` is an opening reminder and `restock:{sale_id}:{sku_id}` is a restock alert.

### `contacts`: where to reach a person

```text
contacts
  PK  user_id
      devices   { "d1": { token, platform, push_enabled, last_seen_at } }  -- up to 10
      email     { address, verified, status }      -- OK | BOUNCED | OPTED_OUT
      phone     { e164, verified, status, timezone }
      locale
```

The subscriptions table never stores a token, an address, or a phone number. People replace phones and change email addresses after subscribing, so the sender looks up the current value when it sends. Sensitive data also stays in one place. Keeping each user in a single row means one `BatchGetItem` covers 100 users, where a row per device would need a query for every user.

### `deliveries`: who already was

```text
deliveries
  PK  job_user         "sale:8841:push:start#42"    -- job_id + '#' + user_id
      status           SENDING | RETRY | SENT | FAILED | SKIPPED | UNKNOWN | EXPIRED
      reason           UNSUBSCRIBED | NO_CONTACT | OPTED_OUT | provider error code
      attempts         2
      lease_until                                   -- how long a claim is valid
      dests            { "d1": "SENT", "d2": "FAILED" }
      provider_ids     { "d1": "apns-id..." }
      provider_status  DELIVERED | BOUNCED | COMPLAINED   -- from webhooks
      expire_at

(no row) ---> SENDING ---> SENT
                |  ^  \
                |  |   +--> FAILED / SKIPPED / EXPIRED
                v  |
               RETRY           SMS only:  SENDING ---> UNKNOWN
```

The key can be computed from the job and the user, which removes the need for an index in three places: checking whether someone was already notified, matching a webhook to its record (the sender puts `job_user` in the provider metadata), and answering a support ticket that asks "why didn't I get it?"

### PostgreSQL: sales, jobs, and scan progress

```sql
CREATE TABLE sale_topics (
  topic_id       TEXT PRIMARY KEY,
  kind           TEXT NOT NULL,          -- SALE_START | RESTOCK
  sale_id        BIGINT NOT NULL,
  sku_id         BIGINT,
  title          TEXT NOT NULL,
  start_at       TIMESTAMPTZ,
  status         TEXT NOT NULL,          -- SCHEDULED | CANCELED | ENDED
  bucket_count   INT NOT NULL,           -- 256, never changed after creation
  source_version BIGINT NOT NULL         -- from the sale system, drops stale events
);

CREATE TABLE send_jobs (
  job_id          TEXT PRIMARY KEY,      -- topic_id : channel : notice_key
  topic_id        TEXT NOT NULL REFERENCES sale_topics,
  channel         TEXT NOT NULL,         -- PUSH | EMAIL | SMS
  notice_key      TEXT NOT NULL,         -- 'start', 'changed:v7', 'start:v7', 'restock:<id>'
  send_at         TIMESTAMPTZ NOT NULL,  -- computed backwards from the opening
  sweep_at        TIMESTAMPTZ,           -- when to look for missed people
  deadline_at     TIMESTAMPTZ NOT NULL,  -- nothing is sent after this
  audience_est    BIGINT,
  only_if_sent_in TEXT,                  -- only people who were sent this older job
  status          TEXT NOT NULL,         -- PLANNED | RUNNING | PAUSED | DONE | CANCELED
  UNIQUE (topic_id, channel, notice_key)
);
CREATE INDEX send_jobs_due ON send_jobs (send_at) WHERE status = 'PLANNED';

CREATE TABLE job_shards (
  job_id         TEXT NOT NULL REFERENCES send_jobs,
  pass           INT NOT NULL,           -- 1 scan, 2 sweep; wave number for restocks
  bucket         INT NOT NULL,
  cursor_user_id BIGINT NOT NULL DEFAULT 0,       -- how far the scan got
  emit_limit     INT,                    -- caps a restock wave, otherwise NULL
  emitted        INT NOT NULL DEFAULT 0,
  status         TEXT NOT NULL DEFAULT 'OPEN',    -- OPEN | DONE
  lease_until    TIMESTAMPTZ NOT NULL DEFAULT '-infinity',
  PRIMARY KEY (job_id, pass, bucket)
);
```

Each channel is its own job because each one starts at a different time. `job_shards` both hands out scan work and remembers where a scan stopped, so the Scheduler and the Fanout Workers need no queue between them.

### Redis keys

<div class="table-scroll" role="region" aria-label="Redis keys" tabindex="0">

| Key | Type | Content |
| --- | --- | --- |
| `rate:{provider}:{second}` | integer | Send quota already taken in this second, TTL 5 s |
| `subs_rate:{user_id}` | integer | Rate limit counter for the subscribe API, TTL 60 s |

</div>

Nothing in Redis is irreplaceable. Neither subscriptions nor deduplication depends on it.

## Technology choices and their costs

### Where subscriptions and deliveries live

All three options below can carry this system in production.

<div class="table-scroll" role="region" aria-label="Per-user store comparison" tabindex="0">

| | Sharded PostgreSQL | DynamoDB (chosen) | Cassandra |
| --- | --- | --- | --- |
| Preventing duplicate subscriptions | Primary key with `ON CONFLICT` | Primary key with a conditional write | The primary key overwrites by nature |
| Claiming a send | One SQL statement for 100 people | One conditional write per person | Lightweight transactions, several Paxos round trips |
| 29K writes/s | Yes, about 290 transactions/s at 100 people each | Yes, if warmed up in advance | Yes |
| Scanning 10M people | Index range scan | 256 buckets queried in parallel | 256 buckets read in parallel |
| Removing old data | Daily partitions and `DROP` | TTL | TTL, with tombstones to manage |
| Peak close to 100 times the average | Machines sized for the peak, idle otherwise | Pay per request | Machines sized for the peak |
| Main cost | You operate sharding, resizing, and vacuum | No batched conditional write, and you spread hot keys yourself | Slow conditional writes and a dedicated team |

</div>

**Throughput does not decide it.** PostgreSQL handles the load with batched transactions. DynamoDB wins here for two specific reasons.

- **The shape of the traffic.** Sending is concentrated in a few windows of about ten minutes each day. With on-demand pricing, the large sale produces 11.2 million delivery records and about 22.4 million writes, which is roughly $14 at $0.625 per million in US East. Outside those windows there is no throughput charge, while a sharded PostgreSQL cluster runs at peak size all day.
- **Relational features would go unused.** Every per-user write touches one row, with no joins and no constraint across rows. PostgreSQL's main strengths have nothing to do here, and the work of sharding and vacuuming remains.

**When to choose differently.** If the largest sale had around a million subscribers, everything could live in one PostgreSQL database. That is one less system to run, and batched claims are simpler to write. A company with an experienced Cassandra team can use the same bucket layout there and either pay for lightweight transactions on the claim or accept a very small number of duplicates.

DynamoDB needs two preparations. A new on-demand table can immediately absorb only 4,000 writes per second, so warm throughput has to be raised to 40K before a large sale. The default quota per table is also 40,000 writes per second, so two overlapping large sales need an increase in advance.

### Who keeps time

<div class="table-scroll" role="region" aria-label="Scheduling comparison" tabindex="0">

| | Polling PostgreSQL (chosen) | EventBridge Scheduler | Temporal |
| --- | --- | --- | --- |
| Precision | 1 second | Within 60 seconds | Seconds |
| Moving a sale | One transaction changes the sale and its jobs | A separate API call that can disagree with the database | A signal to the workflow |
| Resuming a scan | `job_shards.cursor_user_id` | Build it yourself | Built in through activity heartbeats |
| Operations | No new component | Managed | A Temporal cluster |

</div>

There are only about 3,000 jobs a day, so checking a partial index every second costs almost nothing. The deciding factor is a sale that moves: with the sale time and the send times in the same database, one transaction changes both. The 60-second precision of EventBridge Scheduler would be good enough for a job that starts 14 minutes early. Keeping two systems in agreement is what makes it a poor primary path.

If the company already runs Temporal, it is a good choice. Each job becomes a workflow, a timer does the waiting, a signal handles the move, and heartbeats hold the cursor, so the `send_jobs` polling and the shard leases both disappear. SQS delayed messages cannot do this job at all. Their maximum delay is 15 minutes and sales are created days ahead, so delays are useful only for retries.

### Why SQS carries the sends

<div class="table-scroll" role="region" aria-label="Send queue comparison" tabindex="0">

| | SQS (chosen) | Kafka |
| --- | --- | --- |
| 144 messages/s | Enough | Enough |
| Retrying one batch 10 seconds later | Built-in message delay | Needs a retry topic and its consumer |
| One very slow batch | Affects only that batch | Blocks the batches behind it in the partition |
| Adding consumers | Just add them | Limited by the partition count |
| Replaying history | Not supported | Supported |

</div>

Send batches have no order between them, they take very different amounts of time, and single batches often need to be retried after a delay. That is the SQS model. Kafka is good at ordering and replay, and neither helps here: when something has to be sent again, comparing `subscriptions` with `deliveries` is more accurate than replaying a log. A company that runs only Kafka can still use it and add a retry topic.

`sale-events` stays on Kafka. The flash sale system already publishes it, it has several consumers, and changes to one sale must be processed in order.

### Consistency by data type

<div class="table-scroll" role="region" aria-label="Consistency choices" tabindex="0">

| Data | Consistency | Reason |
| --- | --- | --- |
| Subscription writes and button state | Strong | A user who cancels and refreshes must not see "subscribed" again. |
| Subscription check before sending | Strongly consistent read | Nothing is sent after a cancel returned 200. |
| Claims in `deliveries` | Conditional write | Two senders must not contact the same person. |
| "My reminders" list | Eventual, through the GSI | A second or two of delay does no harm. |
| Contacts | Eventually consistent read | A new token that shows up a few milliseconds late has little effect. |
| Sales and jobs | One PostgreSQL transaction | A move must never be half applied. |

</div>

## External API

### Subscribe, cancel, and read state

```http
PUT /v1/sales/{sale_id}/notification
{ "channels": ["PUSH", "EMAIL"], "expected_version": 0 }     // 0 = never subscribed

200 { "status": "ACTIVE", "version": 1,
      "reachable": { "PUSH": false, "EMAIL": true },
      "hint": "PUSH_PERMISSION_OFF" }

DELETE /v1/sales/{sale_id}/notification?expected_version=1
200 { "status": "CANCELED", "version": 2 }

GET /v1/me/notifications/state?sale_ids=8841,8842            // button state on a page
200 { "8841": { "status": "ACTIVE", "version": 1 },
      "8842": { "status": "NONE",   "version": 0 } }

GET /v1/me/notifications?cursor=...                          // my reminders

PUT /v1/sales/{sale_id}/items/{sku_id}/restock-notification  // restock alert, same body
```

- **PUT, not POST.** The request says "I want to be subscribed", and repeating it gives the same result, so no separate idempotency key is needed.
- **No address and no `user_id` in the body.** Addresses come from verified contacts and `user_id` comes from the login session. Otherwise anyone could make the system text a stranger.
- **`reachable` gives the bad news early.** Finding out just before the opening that push permission is off is too late to do anything about it.
- **Restock alerts use the same shape.** The path names one item instead of the whole sale.

<div class="table-scroll" role="region" aria-label="Subscribe status codes" tabindex="0">

| Status | Meaning | What the client does |
| --- | --- | --- |
| 200 | The state is what the request asked for | Update the button with the returned `version` |
| 409 `VERSION_CONFLICT` | Another device changed it first | Show the latest state from the response |
| 409 `SALE_STARTED` | The sale is already open | Change the button to "Buy now" |
| 422 `NO_VERIFIED_CONTACT` | SMS was chosen without a verified phone number | Lead the user to verification |
| 429 | Too many requests or too many subscriptions | Back off |

</div>

### Devices, opt-outs, and provider callbacks

```http
PUT  /v1/me/devices/{device_id}        reported on every app launch
     { "token": "...", "platform": "IOS", "push_enabled": true }

POST /v1/unsubscribe/{signed_token}    one-click unsubscribe from an email, no login
POST /v1/webhooks/{provider}           provider callback, signature verified
```

## Subscribing and canceling

Writing one row is simple. Three things around it are not. Five million people press the button of the same sale within 10 minutes, retries and multiple devices deliver requests out of order, and some users believe they are subscribed when nothing can reach them.

### The write path

1. The sale page is static and served from a CDN. A logged-in client calls the state API for the button state and its `version`. With no record, the answer is `NONE` and version 0.
2. The user taps the button and the client sends a PUT with `expected_version = 0`.
3. The Subscription Service reads the sale from a 5-second local cache, confirms that it has not opened, and checks that the chosen channels have verified addresses.
4. It computes the bucket and performs one conditional write.

```text
UpdateItem subscriptions
Key:        topic_bucket = "sale:8841#137",  user_id = 42
Update:     SET status = ACTIVE, channels = :ch, topic_id = :topic, updated_at = :now,
                created_at = if_not_exists(created_at, :now),
                version    = if_not_exists(version, 0) + 1
Condition:  expected_version = 0  ->  attribute_not_exists(user_id)
            expected_version > 0  ->  version = :expected_version
```

5. If the condition fails, the service reads the current row. When the status and channels are already what the user asked for, it returns 200. Otherwise it returns 409 with the latest state.
6. If sending starts within 60 seconds or has already started, it also runs the late subscriber check described in the next section.
7. It returns 200 with `reachable`. If push permission is off, the app asks the user to turn it on or to choose email instead.

A cancel is the same conditional write with `status = CANCELED`. It never deletes the row.

### Why an idempotent PUT still needs a version

Idempotency handles the same request arriving twice. It does nothing about an old request arriving late. Suppose a user subscribes and the response is lost. They change their mind and cancel, which succeeds. Then the network retry of the first PUT arrives. Without a version, they would be subscribed again.

<div class="table-scroll" role="region" aria-label="A late retry after a cancel" tabindex="0">

| Order | Request | Row afterwards | Result |
| --- | --- | --- | --- |
| 1 | PUT, expected 0 | `ACTIVE`, version 1 | 200, but the response is lost |
| 2 | DELETE, expected 1 (learned from a refresh) | `CANCELED`, version 2 | 200 |
| 3 | Retry of request 1, expected 0 | Unchanged | 409, returns `CANCELED` |

</div>

This is also why a cancel keeps the row. Deleting it would delete the version too, and request 3 would look like a first subscription and succeed. The row also answers "when did this person cancel?", and TTL removes it 30 days after the sale ends.

### Reading the state back

The bucket comes from `user_id`, so the key can be assembled directly. A page that shows several sales reads them all in one strongly consistent call:

```text
BatchGetItem subscriptions, ConsistentRead = true
Keys: ("sale:8841#137", 42), ("sale:8842#137", 42)
```

The "my reminders" list queries the `by_user` index with `user_id = 42`, keeps rows with `status = ACTIVE`, and looks up titles and times by `topic_id`.

### Decisions around the write

- **The bucket count cannot change.** With a different count, the same user would map to a different bucket, miss the existing row, and possibly create a second one. `bucket_count` is therefore stored in `sale_topics` and fixed at creation. At 1,000 writes per second each, 256 buckets allow 256,000 per second, far more than needed.
- **Small sales scan 256 buckets too.** With 1,000 sales and 3 channels, that is about 770,000 mostly empty queries a day, at no more than one read unit each, or about $0.10 per pass. Varying the bucket count to save that is not worth the complexity.
- **No queue in front of the write.** Twenty thousand single-row writes per second is modest for DynamoDB, and there is no fragile single point to protect. With a queue, a user could tap, refresh, and see the old state, and the system would have to explain requests that were accepted and then failed.

### Failure modes and scaling

<div class="table-scroll" role="region" aria-label="Subscription failure modes" tabindex="0">

| Failure | Effect | Handling |
| --- | --- | --- |
| The write succeeds and the response is lost | The client does not know the result | Repeating the same PUT returns 200 |
| DynamoDB throttles | Some subscriptions fail | SDK retries with backoff. Warm up the `subscriptions` table before a large announcement. |
| Two services compute buckets differently | Users cannot read their own subscription | One shared library, verified with fixed test vectors |
| The sale cache is up to 5 seconds old | A sale that was just canceled still accepts subscriptions | Harmless. Its jobs are canceled, so nothing is sent. |

</div>

The service is stateless, and about 20 machines cover 20K writes and 60K reads per second. The table scales out by bucket. This path is not a bottleneck as long as the buckets and the warm-up are both in place. Using the sale ID alone as the partition key is the most common mistake here.

## Finishing before the sale opens

If the system waited until 10:00 to read the subscriptions, the last Android users would hear about a 10:00 sale at 10:09 under the default FCM quota. So every channel works backwards from the opening. The Scheduler starts a job when it is due, 256 buckets are scanned in parallel, everyone is packed into queue messages within seconds, and the senders drain the queue at the provider's pace.

### One sale, step by step

For a sale with 10 million subscribers that opens at 10:00:

<div class="table-scroll" role="region" aria-label="Timeline of a 10:00 sale" tabindex="0">

| Time | What happens |
| --- | --- |
| 08:00 | The Scheduler counts subscribers and computes `send_at` for each channel. At 09:30 it counts again and corrects any channel that has not started. |
| 08:30 | Email starts and takes about 50 minutes. |
| 09:10 | SMS starts and takes about 33 minutes. |
| 09:46 | Push starts, ramps up slowly during the first minute, and finishes around 09:56. |
| 09:57 | The push sweep looks for anyone who was missed. |
| 10:00 | Deadline. Anything unsent is recorded as `EXPIRED` and is not sent. |

</div>

<figure>
  <div role="region" aria-label="Send windows computed backwards from the opening, with provider quotas" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/send-timeline-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/send-timeline-en.svg" width="1000" height="920" loading="lazy" decoding="async" style="min-width: 760px;" alt="A timeline from 08:00 to 10:00. Subscribers are counted at 08:00 and again at 09:30. Email starts at 08:30, which is T minus 90 minutes, sends 3 million messages at 1K per second in 50 minutes, and keeps a 30 minute buffer. SMS starts at 09:10, T minus 50, sends 200 thousand messages at 100 per second in 33 minutes. Push starts at 09:46, T minus 14, sends to 10 million devices at about 9K per second for each platform in 9.3 minutes. A close-up of the last 14 minutes shows a one minute ramp, full speed until about 09:56, the sweep at 09:57, and the deadline at 10:00. A comparison at the bottom shows the scan taking less than 20 seconds while sending takes 9.3 to 50 minutes, so machines are sized to the quota." /></a>
  </div>
  <figcaption>Figure 2. Each channel gets its own start time from its own quota. The scan is over almost as soon as it begins, and the width of each bar is set by the provider.</figcaption>
</figure>

### From a sale event to a queue message

**Create the jobs.** When a sale is created, the Scheduler consumes `sale-events` and writes one `sale_topics` row and three `send_jobs` rows in a single transaction. `send_at` starts with a conservative default and is corrected two hours before the opening from the real audience.

**Count the audience.** The count queries all 256 buckets in parallel and adds up each channel in memory. Ten million people take less than 20 seconds and cost less than $0.10. A live counter would need 20,000 updates per second at the peak, which creates another hot spot, and retries and cancels would make it drift. The number is needed only shortly before the opening, so a scan is both more accurate and cheaper.

**Start what is due.** Every Scheduler instance runs this once per second, and running several at once is safe:

```sql
WITH due AS (
  SELECT job_id, topic_id FROM send_jobs
  WHERE status = 'PLANNED' AND send_at <= now()
  ORDER BY send_at LIMIT 50
  FOR UPDATE SKIP LOCKED
), started AS (
  UPDATE send_jobs j SET status = 'RUNNING'
  FROM due WHERE j.job_id = due.job_id
  RETURNING j.job_id, j.topic_id
)
INSERT INTO job_shards (job_id, pass, bucket)
SELECT s.job_id, 1, b
FROM started s JOIN sale_topics t USING (topic_id),
     generate_series(0, t.bucket_count - 1) AS b;
```

**Claim a shard.** Sixty-four Fanout Workers each claim one shard at a time, taking the job with the earliest deadline first:

```sql
UPDATE job_shards s SET lease_until = now() + INTERVAL '30 seconds'
FROM (
  SELECT s2.job_id, s2.pass, s2.bucket
  FROM job_shards s2 JOIN send_jobs j USING (job_id)
  WHERE s2.status = 'OPEN' AND s2.lease_until < now() AND j.status = 'RUNNING'
  ORDER BY j.deadline_at
  LIMIT 1
  FOR UPDATE OF s2 SKIP LOCKED
) pick
WHERE s.job_id = pick.job_id AND s.pass = pick.pass AND s.bucket = pick.bucket
RETURNING s.job_id, s.pass, s.bucket, s.cursor_user_id, s.emit_limit, s.lease_until;
```

**Scan and enqueue.** Each page is at most 1 MB, or about 5,000 people:

```text
Query subscriptions
Key:     topic_bucket = "sale:8841#137" AND user_id > :cursor_user_id
Filter:  status = ACTIVE AND contains(channels, "PUSH")
ConsistentRead = true

-> one SQS message per 100 people:
   { "job_id": "sale:8841:push:start", "user_ids": [ ...100 ] }
-> after the whole page is queued, advance cursor_user_id
   WHERE lease_until = :my_lease
```

The order matters: enqueue first, move the cursor second. If the worker crashes in between, the next one queues the same page again and `deliveries` blocks the duplicates. In the opposite order, a crash would lose people.

**Send at an even pace.** Every second, each sender takes a share of the quota from Redis, for example 300 messages for each of 30 machines. It takes quota first and pulls messages from SQS second.

### Someone subscribes after the scan has started

This is the least obvious hole in the design. The push scan starts at 09:46. A user subscribes at 09:50, and their bucket may already have been scanned. The fix is to give both sides a fixed order:

```text
Subscription Service                      Scheduler / Fanout Worker
1. write the subscription row             1. set job status = RUNNING, commit
2. then read job status (primary DB)      2. then scan the bucket (strong read)
   not PLANNED -> send 1-user message
```

Both sides write their own record first and read the other's second, so at least one of them always sees the other. A row written before the scan is found by the scan. A row written after it is followed by a read that is guaranteed to see `RUNNING`, and the Subscription Service then queues a message for that one user. When both see each other, the user is queued twice and `deliveries` removes the duplicate. If the Subscription Service checked the job first and wrote the subscription second, there would be an ordering in which neither side sees the other and nobody queues this user.

<figure>
  <div role="region" aria-label="Versioned subscription writes and the late subscriber handshake" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/subscribe-handshake-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/subscribe-handshake-en.svg" width="1000" height="1010" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: a versioned write. A PUT with expected version 0 creates version 1 as ACTIVE but its response is lost, a DELETE with expected version 1 writes CANCELED at version 2, and the late retry of the first PUT with expected version 0 fails its condition and gets 409. Middle: the handshake. The Subscription Service writes the subscription row and then reads the job status; the Scheduler commits RUNNING and then workers scan the bucket. If the row was written before the scan, the scan finds it. If it was written after the scan, the service reads RUNNING and queues a one-user message. If both happen, deliveries removes the duplicate. Bottom: the wrong order, where the service reads PLANNED first, the job starts and scans the bucket, and only then the row is written, so nobody queues this user." /></a>
  </div>
  <figcaption>Figure 3. A version rejects requests that arrive late, and a fixed order of write first and read second guarantees that a late subscriber is seen by at least one side.</figcaption>
</figure>

PostgreSQL does not have to be queried on every subscription. The cached sale includes `send_at`, and the check runs only when the current time is later than `send_at` minus 60 seconds. To keep a 5-second-old cache safe, a moved job can never get a `send_at` less than 60 seconds away. Once `RUNNING` has been read it can be cached, because a job never goes back to `PLANNED`.

A retried PUT that finds the row already `ACTIVE` has to run the same check before returning. The previous attempt may have crashed after writing the subscription and before queuing the message.

### Many sales at the same hour

If 200 sales open at 10:00, they share one FCM quota and cannot each compute a start time as if they were alone. The Scheduler adds up the devices of all sales in the same window and divides the total by the rate. Queues are split by size as well: jobs with more than 100,000 people go to a `large` queue and the rest to a `small` one, and senders always reserve 20% of the quota for `small`. Without that split, a sale with 10,000 subscribers would wait behind the 80,000 messages of the largest one.

### Alternatives that look simpler

- **Send at exactly 10:00.** The quota makes it impossible. FCM traffic also more than doubles on the hour, and Google advises staying at least 2 minutes away from :00, :15, :30, and :45 and ramping up from zero over at least 60 seconds. A start at 09:46 is still close to :45, so its first minute runs at a low rate. Ten million people opening the app in the same second would also add a spike to the flash sale system. Arriving in batches over the preceding minutes eases all three problems, and copy that says "Opens at 10:00" is correct whether it arrives early or late.
- **Broadcast through an FCM topic.** One call replaces the fanout, but reliable delivery is lost. Topic subscriptions are limited to 3,000 per second per project against the 20,000 needed, FCM decides how fast a broadcast goes out, and there is no per-person record and no way to skip someone who just canceled. Topics suit content pushes to a smaller audience that may arrive late.
- **Generate all 10 million send tasks in advance.** The scan takes seconds and is not the bottleneck, so there is nothing to gain. Tasks created hours early would then have to follow every cancel, new subscription, and change of time.
- **Let the phone set its own alarm.** The app can schedule a local notification at subscription time. It is the most punctual option and uses no provider quota. It also has four costs: a move or a cancel has to reach the phone, which fails when it is offline; the alarm is lost when the user switches phones or reinstalls; it covers only people with the app; and iOS allows at most 64 pending notifications per app. It is a good supplement for the largest sales, with server push still the main path.

Times are stored and computed in UTC and rendered in the user's time zone, so the same opening reads 1:00 PM in New York and 10:00 AM in Los Angeles.

### Failure modes and scaling

<div class="table-scroll" role="region" aria-label="Scheduling and fanout failure modes" tabindex="0">

| Failure | Effect | Handling |
| --- | --- | --- |
| Every Scheduler instance is down | Jobs start late | Run at least 3. `SKIP LOCKED` prevents double starts, and all overdue jobs start on recovery. |
| A Fanout Worker crashes mid-scan | One bucket stalls | The lease expires after 30 seconds and another worker continues from the cursor. |
| FCM returns 429 | Sending slows down | Wait for `retry-after`, halve the rate, and recover gradually. The 3-minute buffer absorbs it. |
| Redis is unavailable | No quota can be taken | Each machine uses a fixed rate: total quota × 80% ÷ machine count. |
| The job will not finish in time | The last users are missed | Project the finish time every 10 seconds from the current rate and alert when it passes the deadline. Users who also chose email usually have it already. |
| The PostgreSQL primary fails | No new job can start | Fail over to the synchronous replica, usually within a minute. Queued messages are still sent. |

</div>

- **Scanning.** Add workers to go faster, up to 256 buckets in parallel.
- **Queuing.** SQS carries 80,000 messages without effort.
- **Sending.** This is the bottleneck of the whole system, and it is outside our control. Four measures help: start earlier, request temporary FCM quota at least 15 days ahead, encourage app users to accept local notifications, and offer SMS only to people with no other channel.
- **Sender count.** At 18K messages per second and about 100 ms per call, roughly 1,800 requests are in flight. Thirty machines are enough.

## Reliable delivery

SQS can deliver a message twice, and a process can die at any moment. The worst moment is after the provider accepted a message and before the sender recorded it, because then nobody knows whether it was sent.

Three checks cover everything around that moment. The sender reads the subscription again with a strongly consistent read and skips anyone who canceled. It claims each user in `deliveries` with a conditional write, so only one sender can contact a given user for a given job. And a sweep before the deadline compares `subscriptions` with `deliveries` and fills in whatever is missing. The crash window itself cannot be removed, so each channel chooses which way to fail.

### Processing one message of 100 users

1. Check the job status, cached locally for 2 seconds, and the deadline. A canceled job drops the whole message. A passed deadline records `EXPIRED`.
2. Read `subscriptions` with a strongly consistent `BatchGetItem`. Anyone who is not `ACTIVE` is recorded as `SKIPPED (UNSUBSCRIBED)`.
3. Read `contacts` with `BatchGetItem`. Anyone without a usable address is recorded as `SKIPPED (NO_CONTACT)`.
4. Claim each remaining user.

```text
UpdateItem deliveries
Key:        job_user = "sale:8841:push:start#42"
Update:     SET status = SENDING, lease_until = now + 60s,
                attempts = if_not_exists(attempts, 0) + 1
Condition:  attribute_not_exists(job_user)
            OR status = RETRY
            OR (status = SENDING AND lease_until < now)     -- not for SMS
```

5. Call the provider for the users that were claimed. A push carries a collapse ID and an expiry, goes out as one request per device, and skips devices that already succeeded.
6. Write the result on the condition that `status = SENDING` and `attempts` still equals the value from this claim. A slow process whose lease expired then cannot overwrite a newer result.
7. Mark users who need a retry as `RETRY` and pack them into a new delayed message. Delete the original message only after everything has been written.

### A crash after the provider accepted

<div class="table-scroll" role="region" aria-label="What each channel does in the crash window" tabindex="0">

| Channel | Choice | Reason |
| --- | --- | --- |
| Push | Send again after 60 seconds | Both attempts use the same collapse ID, the system merges notifications with the same ID, and the user usually sees one. |
| Email | Send again after 60 seconds | One extra email does little harm. If the provider supports `Idempotency-Key`, passing `job_user` avoids even that. |
| SMS | Do not send again, record `UNKNOWN` | Every message costs money and a duplicate is intrusive. The provider's status callback settles it later, and the chance of a miss is very small. |

</div>

On iOS the collapse ID is `apns-collapse-id`, limited to 64 bytes, so the sender uses a hash of `topic_id`. On Android it is the notification `tag`, and a new notification with the same tag replaces the old one.

### The sweep that proves nobody was missed

At 09:57 the Scheduler inserts 256 shards with `pass = 2` for the running push job. Workers scan the same buckets with one extra step:

```text
page    = Query subscriptions (same query as the first scan)
found   = BatchGetItem deliveries, keys = job_id + "#" + user_id, 100 at a time
missing = users in page with no record,
          or status = RETRY,
          or status = SENDING with an expired lease
enqueue only the missing users
```

Both keys are computed from the sale and the user, so the comparison needs no join and no extra index. Checking 8 million people takes about 4.5 million read units, around two minutes, and less than $1. In an SMS job, an expired `SENDING` record is not queued again. It becomes `UNKNOWN`. Whether someone was missed because of a bug, a lost message, or a crash, the repair is the same.

<figure>
  <div role="region" aria-label="Reliable delivery: check, claim, crash window, and sweep" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/reliable-delivery-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/reliable-delivery-en.svg" width="1000" height="1060" loading="lazy" decoding="async" style="min-width: 760px;" alt="Top: the sender pipeline for one message of 100 users. Take quota from Redis, pull a message from SQS, check the job and the deadline, read subscriptions again with a strong read, read contacts, claim the user in deliveries with a conditional write, call the provider, and record the result. Middle: the crash window between the provider accepting a message and the sender recording it. Push is sent again after 60 seconds with the same collapse ID, email is sent again with an idempotency key where supported, and SMS is recorded as UNKNOWN and not sent again. Bottom: the pass 2 sweep compares subscriptions with deliveries. Users with a SENT record are done, while users with no record, a RETRY record, or an expired SENDING lease are queued again, except that SMS turns an expired SENDING into UNKNOWN." /></a>
  </div>
  <figcaption>Figure 4. The check, the claim, and the sweep remove every duplicate and every gap except one. In the crash window, push and email risk a duplicate and SMS risks a miss.</figcaption>
</figure>

### Which errors are retried

<div class="table-scroll" role="region" aria-label="Provider error handling" tabindex="0">

| Error | Handling |
| --- | --- |
| Timeout, 5xx | Retry from 10 seconds with exponential backoff and jitter until the deadline. For SMS, an ambiguous timeout is recorded as `UNKNOWN` instead. |
| 429 | Wait for `retry-after`, or at least 60 seconds without that header, and lower the global rate. |
| Invalid token (APNs 410, FCM `UNREGISTERED`) | Do not retry. Remove the token from `contacts`. |
| Unknown mailbox, invalid number | Do not retry. Mark `contacts.status`. |
| Malformed request (400) | Do not retry. Alert and pause the whole job, because the template is probably broken. |

</div>

Removing an invalid token has a trap of its own. Between the send and the error, the user may have opened the app and registered a new token. Deleting `devices.d1` outright would remove the new token, and that person would never receive a push again. The delete is therefore conditional on the token that failed:

```text
UpdateItem contacts,  Key: user_id = 42
Update:     REMOVE devices.d1
Condition:  devices.d1.token = :failed_token
```

### Decisions behind the flow

- **Exactly once is not available end to end.** The provider is an external system and its send is not part of our database transaction. What the design guarantees is one record per user per job on our side. Duplicates can occur only in the crash window, where a collapse ID or an idempotency key removes most of them.
- **Do not deduplicate with Redis `SET NX`.** A failover can lose keys that were just written, which causes duplicates at the busiest moment. `SET NX` also records only that someone started, so a process that dies after the `SET` and before the send loses that user for good. `deliveries` has to be stored anyway, and claiming through it adds no extra write.
- **A reminder can still arrive just after a cancel.** Once a cancel returns 200, anyone who has not reached step 2 is skipped. A call already in progress cannot be recalled, which leaves a window of a second or two. Checking only during the scan would not be enough, because a message can wait in the queue for 9 minutes.
- **The lease is 60 seconds and the visibility timeout is 90.** The lease must exceed the longest time a batch can take. FCM recommends a request timeout of at least 10 seconds, and 100 concurrent calls normally finish in 1 to 2 seconds and take about 20 at worst. When SQS shows the message again after 90 seconds, the lease has expired and the next sender can take over immediately.
- **Take quota first, then the message.** In the opposite order, messages wait in memory for quota, pass their visibility timeout, and are handed to another sender. The tighter the limit, the more duplicates, at the worst possible time.
- **Cancel, then subscribe again while sending.** The first check may have left a `SKIPPED (UNSUBSCRIBED)` record that would block the new message. The claim and the sweep should treat that one reason as claimable, which is safe because the claim always follows a strong read of the subscription.
- **`SENT` means the provider accepted it.** The phone may be offline, in a focus mode, or have notifications turned off. The push expiry is set to the opening time, which Apple describes as best effort. To measure real arrival, have the app report receipt. For email and SMS, use the `provider_status` written by webhooks.

### Failure modes and scaling

<div class="table-scroll" role="region" aria-label="Delivery failure modes" tabindex="0">

| Failure | Effect | Handling |
| --- | --- | --- |
| One bad message keeps failing | It occupies senders | After 5 receives it moves to the DLQ and raises an alert. Its users have no final record, so the sweep packs them again. |
| One user's data breaks a batch | 99 others are affected | Catch errors per user, record that one as `FAILED`, and continue. |
| A wrong template went out to 100,000 people | Users read incorrect content | Set the job to `PAUSED` and every sender stops within 2 seconds. Sending 1% first and watching for 30 seconds limits the damage. |
| A provider is completely down | That channel stops | Open the circuit breaker and leave messages in the queue. Email and SMS can switch to a backup provider. Push has no substitute, so notify people through the other channels they chose. |
| `deliveries` is throttled | Claims fail | Treat it as not claimed and retry later. Never send without a claim. |

</div>

`deliveries` takes about 29K writes per second, spread evenly by the hash of `job_user`, so there is no hot key. It can still become a limit, because a new table starts at 4K writes per second and the default quota is 40K. Raise warm throughput to 40K the day before a large sale and alert on quota usage. When two large sales overlap, the FCM quota is still the first limit they hit.

## When a sale moves or is canceled

A sale moves from 10:00 to 11:00. Its reminder may not have started, may be going out right now, or may already be finished, and each case needs something different. The worst result is that half the audience has read 10:00, the other half has read 11:00, and nobody is corrected.

Jobs that have not started get a new time. Jobs that have started or finished are canceled and replaced by two new ones: a correction for people who received the old reminder, and a fresh reminder for everyone shortly before the new time. New jobs have new `job_id` values, so old `deliveries` records do not block them.

### One transaction for the move

The Scheduler receives a `sale-events` message with version 7. Lead times differ by channel, so statements 2 to 4 run once for each channel, shown here for push:

```sql
BEGIN;
-- (1) a stale event updates 0 rows and stops here
UPDATE sale_topics SET start_at = :new_start, source_version = 7
WHERE topic_id = 'sale:8841' AND source_version < 7;

-- (2) not started: change the time, at least 60 seconds from now
UPDATE send_jobs
SET send_at = GREATEST(:new_send_at, now() + INTERVAL '60 seconds'),
    sweep_at = :new_sweep_at, deadline_at = :new_start
WHERE topic_id = 'sale:8841' AND channel = 'PUSH' AND status = 'PLANNED';

-- (3) started or finished: cancel
UPDATE send_jobs SET status = 'CANCELED'
WHERE topic_id = 'sale:8841' AND channel = 'PUSH' AND status IN ('RUNNING', 'DONE')
RETURNING job_id, channel;

-- (4) only if (3) returned a row: create a correction and a new reminder
INSERT INTO send_jobs (job_id, topic_id, channel, notice_key, send_at, sweep_at,
                       deadline_at, only_if_sent_in, status) VALUES
 ('sale:8841:push:changed:v7', 'sale:8841', 'PUSH', 'changed:v7',
  now(), NULL, :new_start, 'sale:8841:push:start', 'PLANNED'),
 ('sale:8841:push:start:v7', 'sale:8841', 'PUSH', 'start:v7',
  GREATEST(:new_send_at, now() + INTERVAL '60 seconds'), :new_sweep_at,
  :new_start, NULL, 'PLANNED');
COMMIT;
```

The sender of the correction job does one extra lookup. It builds the old `deliveries` key from `only_if_sent_in` and sends only when that record is `SENT`. People who never received the old time do not need a correction. When a sale is canceled, the same steps run without creating `start:v7`.

<figure>
  <div role="region" aria-label="What happens to each job when a sale moves" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/reschedule-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/reschedule-en.svg" width="1000" height="980" loading="lazy" decoding="async" style="min-width: 760px;" alt="A sale-events message with version 7 moves a sale from 10:00 to 11:00. One PostgreSQL transaction first updates sale_topics if source_version is lower than 7. A PLANNED job keeps its job ID and gets a new send time at least 60 seconds away. A RUNNING job and a DONE job are both set to CANCELED. For canceled jobs, two new jobs are created: changed:v7 sends a correction now, only to users whose old delivery is SENT, and start:v7 reminds everyone before 11:00. The bottom shows two users: one who received the 10:00 reminder gets a correction that replaces it through the same collapse ID and then the new reminder, and one who had received nothing gets only the new reminder." /></a>
  </div>
  <figcaption>Figure 5. Only the job status decides which path applies. The new job IDs start with an empty delivery history, and the shared collapse ID replaces the outdated notification on the phone.</figcaption>
</figure>

### Details that decide whether it works

- **Read the time when sending.** The time in the copy comes from `sale_topics` at the moment of sending and is never stored in a queue message. Otherwise messages already in the queue would still announce the old time.
- **Replace the old notification.** The correction uses the same collapse ID, derived from `topic_id`, so it takes the place of the old one and the user does not see two different times.
- **Run statement 2 before statement 3.** The Scheduler may start the job between them, but both sides need the same row lock. If the Scheduler commits first, statement 2 waits, finds that the job is no longer `PLANNED`, and skips it, and statement 3 then sees `RUNNING`. If statement 2 locks the row first, the Scheduler skips it through `SKIP LOCKED`.
- **A sale can move earlier.** Sending starts 60 seconds from now, reaches as many people as it can, and raises an alert. A product rule can also forbid moving a sale earlier within 2 hours of its opening.
- **A sale can move several times.** `source_version` makes sure that only the newest event applies, and statement 3 cancels an older correction that is still running. A person may then have received any of the earlier notices, so the correction has to check each earlier job and `only_if_sent_in` becomes a list.

Failing to consume `sale-events` is worse than missing a reminder, because the reminder goes out with the wrong time. Before starting a job, the Scheduler asks the flash sale system for the current `start_at`. If the two disagree, it holds the job and alerts. Moves happen a few times a day, so this path has no scaling concern.

## Channels and opt-outs

Push, email, and SMS differ in speed, cost, and rules, and a user can opt out from any of them. Each channel therefore has its own jobs, queue, and rate limit. Opting out has two levels: canceling one sale changes `subscriptions`, and leaving a whole channel changes `contacts.status`. The sender checks both before every send.

1. The user follows an unsubscribe link, replies STOP, or marks the email as spam.
2. The request reaches `/unsubscribe` or a webhook. After the signature is verified, `email.status` in `contacts` becomes `OPTED_OUT`.
3. Email for every later sale stops at the sender's contact check and is recorded as `SKIPPED (OPTED_OUT)`.
4. The next time the user taps Notify me, `reachable` returns `EMAIL: false` and the app offers to turn it back on.

- **Unsubscribe links need no login and must use POST.** Bulk marketing and subscription mail to Gmail has to support one-click unsubscribe, which the mailbox provider triggers with a POST. The link carries a signed token with the user and the channel, so it cannot be guessed. A GET would be triggered by mail security scanners that open every link.
- **Spam complaints affect the whole domain.** Gmail expects the complaint rate to stay below 0.3%. Reminder mail and order mail use different subdomains so that one cannot damage the other.
- **SMS has quiet hours.** The US restricts marketing texts to 8:00 to 21:00 in the recipient's local time. Whether prior consent lifts that limit is disputed and is a question for legal counsel. The conservative rule checks `phone.timezone` and uses the person's other channels outside those hours. A sale that opens at 9:00 in New York opens at 6:00 in Los Angeles.
- **Someone who chose push and email gets both.** They selected both. Only push is preselected, and if there is no usable device at that moment, the interface suggests adding email.

Webhooks arrive repeatedly and out of order, so `provider_status` only moves forward, and `DELIVERED` can never overwrite `COMPLAINED`. Webhook traffic peaks together with sending at about 1K per second. It goes through its own SQS queue before processing and is not a bottleneck.

## Restock alerts in waves

Some buyers never pay, and 100 units go back on sale while 10 million people are waiting for a restock. Notifying all of them would waste the trip for 99.99% and hit the flash sale system with another spike. So the alert goes out in waves of about 10 times the available stock, and the next wave is sent only if something is left.

1. The flash sale system publishes an event when an item goes from sold out to available. Releases within 60 seconds are merged, so a single returned order does not trigger its own alert.
2. The wave size is 100 units × 10 = 1,000 people. The Scheduler picks a starting bucket and, in one transaction, inserts a `send_jobs` row (`notice_key = restock:<event id>`, already `RUNNING`) and one `job_shards` row with `emit_limit = 1000`.
3. A Fanout Worker scans as usual and stops after queuing 1,000 people. After a successful send, the subscription changes from `ACTIVE` to `NOTIFIED`, so nobody is alerted again and again. Anyone who wants another alert taps the button again.
4. Two minutes later the Scheduler checks the stock. If some is left, it inserts `pass = 2` with the next bucket and twice as many people. If it is sold out, the job ends.

<figure>
  <div role="region" aria-label="Restock alerts sent in waves sized to the stock" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/restock-waves-en.svg" title="Open full-size diagram"><img src="/images/system-design/flash-sale-notify-me/restock-waves-en.svg" width="1000" height="880" loading="lazy" decoding="async" style="min-width: 760px;" alt="Stock releases within 60 seconds are merged into one event with 100 units. Wave 1 takes 1,000 people, ten times the stock, from one of the 256 buckets. Before each send the sender checks that stock is still available, and after the send the subscription becomes NOTIFIED. Two minutes later the stock is checked. If it is sold out the job stops. If units remain, wave 2 takes 2,000 people from the next bucket, and the check repeats. The whole job has a 10 minute deadline. A comparison shows that notifying all 10 million people for 100 units would disappoint 99.99 percent of them." /></a>
  </div>
  <figcaption>Figure 6. A wave is a sample from one bucket, sized to the stock. The job stops as soon as the item sells out and doubles the next wave when it does not.</figcaption>
</figure>

Buckets come from a hash of `user_id`, so picking one is close to picking people at random, and every restock starts from a different bucket. Rows inside a bucket are sorted by `user_id`, so the scan should also start from a random position, or the oldest accounts would always come first. This is a product choice. Serving people in the order they subscribed would need another index sorted by subscription time, and bots would be the first to subscribe.

Before each send, the sender checks once more that stock is available, because an alert that waited 30 seconds in the queue may already be out of date. The deadline for a restock job is 10 minutes. If a wave produces no buyers, the next one covers it, and at a few thousand people per wave there is no load to worry about.

## Abuse limits

Three attacks matter: scripts that subscribe in bulk, subscribing strangers, and running up the SMS bill with premium numbers. The first two mostly disappear because the API accepts no address and uses verified contacts only. SMS gets a budget of its own.

- **Subscribe side.** The Gateway allows 30 requests per minute per user, and a user can hold at most 200 active subscriptions.
- **SMS.** The phone number must be verified with a code, only countries where the business operates are enabled, and sending stops with an alert when the daily budget is reached.
- **Send side.** A cap such as "at most 3 messages per person per day" suits marketing. Here it would drop reminders the user asked for: someone who tapped the button on 5 sales and hears about 3 has been missed twice. Limit the number of subscriptions instead, and merge sales that open at the same moment into one notification.

If the Redis rate limiter is down, requests are allowed through and the limit of 200 still holds. Fake accounts inflate the send volume, so accounts with no active device in 90 days are skipped before sending, which also lowers the provider error rate.

## Bottlenecks, monitoring, and regions

### Where it can break

<div class="table-scroll" role="region" aria-label="Bottleneck summary" tabindex="0">

| Location | Bottleneck? | Prevention |
| --- | --- | --- |
| FCM, email, and SMS rates | Yes, the central one | Work backwards from the opening, request quota early, share the load with local notifications |
| `deliveries` writes | Possible | Warm up in advance, monitor quota usage |
| Subscription writes for a hot sale | Yes, without buckets | 256 buckets |
| Several sales in the same hour | Possible | Compute lead time together, separate `large` and `small` queues |
| Scanning subscriptions | No | Parallel scan, done in less than 20 seconds |
| SQS | No | 100 people per message |
| PostgreSQL | No | Only a few thousand jobs per day |

</div>

### What to watch, in order

1. **Projected finish time against the deadline,** per job.
2. **People found by the sweep.** This should be close to 0. A value that stays high points to a bug in the main path.
3. **429 ratio and error rate,** per provider.
4. **Delay from `send_at` to the provider,** as a distribution.
5. **SMS records in `UNKNOWN`,** and DLQ depth.
6. **Email complaint and bounce rates.**

### Several regions

Each sale has one home region that owns its scheduling and sending. The subscribe API accepts requests in the nearest region and writes them back to the home region, so there is only one place where a job can start and one `deliveries` table to claim from.

## Trade-offs worth defending

<div class="table-scroll" role="region" aria-label="Design trade-offs" tabindex="0">

| Decision | Alternative | Why this way |
| --- | --- | --- |
| Start each channel early, by its own quota | Send everything at the opening | At the default quota, the last Android users would hear 9 minutes late. |
| DynamoDB for per-user rows, PostgreSQL for jobs | One PostgreSQL database for everything | Traffic arrives in ten-minute peaks and touches one row at a time. With around a million subscribers, one PostgreSQL is simpler. |
| `expected_version` on every change | Plain idempotent PUT | A late retry would otherwise subscribe someone who canceled. |
| Scan when due, then handle late subscribers | Generate send tasks in advance | The scan takes seconds, and there is nothing to keep in sync with cancels and moves. |
| Claim in `deliveries` | Redis `SET NX` | The record survives failover and separates in progress, sent, and failed. |
| SQS for sends | Kafka | Batches need individual delays and no ordering. |
| SMS prefers a miss | Resend on every channel | A repeated text costs money and annoys people. Push and email can absorb a duplicate. |
| Correction plus new reminder after a move | Edit the running job | Old delivery records cannot block new jobs, and only people who saw the old time are corrected. |

</div>

The button is easy, and getting 10 million reminders out in time is the part that needs a design. Inside this system delivery is at least once: a conditional write decides who may send, and a sweep before the deadline finds anyone who was missed. The window between the provider accepting a message and the sender recording it stays open, and each channel has to choose its own failure there.

The price of the whole approach is that some people hear about the sale ten minutes early. If every phone had to ring in the same second, the answer would be local notifications scheduled by the app, with the server used only to correct them.
