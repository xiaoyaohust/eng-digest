---
title: "Design a High-Throughput User Event Pipeline"
description: "Collect a million user events per second at peak with a mobile write-ahead log, replicated Kafka ingestion, independent consumers, and a verifiable archive for replay."
socialTitle: "Design a User Event Pipeline"
socialDescription: "Batch events on the device, acknowledge replicated writes, and replay verified history."
date: 2026-12-12T23:38:16Z
topic: "Streaming & Analytics"
level: [senior, staff, principal]
tags: [system-design, streaming, kafka, event-ingestion, data-engineering]
featured: true
draft: false
---

A viewer taps Play while their phone is offline. The app records the action locally and uploads it later. Kafka accepts the event, but the connection drops before the phone receives a response. The phone sends the same event again. Recommendation features still need a timely update, and an analyst should be able to replay the last month without counting that play twice.

The design gives each stage its own success condition. The SDK persists before upload. The API acknowledges after a replicated append. Each consumer checkpoints after its results are durable. The archive proves which portion of the log it has captured. These conditions determine what a retry can duplicate and where an outage can still cause loss.

## 1. Define the delivery contract

The platform collects app opens, page views, searches, and other product events from mobile and web clients. An SDK batches delivery and tolerates intermittent connectivity. Analytics, recommendations, and fraud detection can subscribe independently. A consumer can resume from Kafka or rebuild from the archive.

<div class="table-scroll" role="region" aria-label="Delivery contract" tabindex="0">

| Boundary | Initial contract |
| --- | --- |
| SDK | A locally persisted event is eligible for at-least-once upload while the queue entry survives and the client can reconnect |
| Ingestion | A successful per-event receipt means the event reached the replicated regional Kafka log |
| Consumers | Each sink defines its own freshness, deduplication, and checkpoint rules |
| Ordering | Kafka append order within a partition, with event time and installation sequence recorded separately |
| Replay | Three days in Kafka as a planning target, with longer history in the verified object-store archive |

</div>

Aim for 99.99% regional ingest availability and P99 below 300 ms for an admitted batch, measured from gateway receipt to the response. Budget seconds for connected devices and fast observers in steady state. That budget includes the SDK flush delay and the consumer's processing time. Offline time and replays produce separate freshness distributions. This design covers one region across three availability zones. A complete regional loss requires a separate recovery design and recovery point target.

## 2. Estimate the event and request rates

Assume 100 million daily active users and 200 events per user per day. That produces 20 billion events per day, about 231,000 per second on average. A fourfold peak is about 926,000 per second. Provision for roughly one million events per second before allowing for retries, skew, and catch-up traffic.

<div class="table-scroll" role="region" aria-label="Capacity estimates" tabindex="0">

| Quantity | Planning estimate |
| --- | --- |
| Uncompressed JSON at 800 bytes per event | 16 TB per day |
| Compressed payload at 250 bytes per event | 5 TB per day, about 250 MB/s at the rounded peak |
| HTTP traffic at an average of 50 events per request | 400 million requests per day, about 4,630/s average and 18,500/s at fourfold peak |
| Three days of Kafka payload, three replicas | 45 TB before metadata, filesystem overhead, and free space for recovery |
| One year of archived payload at the same estimated size | 1.83 PB before format and retention differences |
| Ten observers reading the full stream | About 50 TB/day of logical reads |

</div>

The compression ratio and batch fill are measurements to validate on real payloads. An average of ten events per request drives peak request volume above 90,000/s even if the event rate stays the same. Client HTTP compression and broker record-batch compression operate independently. Benchmark broker writes, replication, observer reads, and catch-up together to measure sustainable throughput per partition and broker.

## 3. Put Kafka at the end of the synchronous path

```mermaid
flowchart TB
    SDK["App and event SDK<br/>Local WAL and batching"] -->|"HTTPS batch"| Ingest["Regional gateway and ingest<br/>Authenticate, limit, validate"]
    Ingest -->|"Append"| Bus[("Kafka<br/>Replicated event log")]
    Ingest -.->|"202 after Kafka confirms"| SDK
    Bus --> Live["Independent consumer groups<br/>Recommendations, fraud, analytics"]
    Bus --> Writer["Archive writer"]
    Writer --> Store["Archive<br/>Parquet objects and manifest catalog"]
    Store --> Replay["Backfill into an isolated sink"]
```

*Figure 1. The receipt depends on Kafka. Observers and archival continue on independent asynchronous paths.*

The gateway enforces authentication and app-level admission limits. Stateless ingesters validate the envelope and payload, attach an ingest timestamp, and publish one Kafka record per event so different users in a single upload can go to different partitions. Keep enrichment and remote application lookups downstream. Cache registered schemas locally so the common ingest path can continue with known schemas during a registry outage. PostgreSQL can hold schema versions, subscription ownership, retention policies, and archive metadata. Event bodies live in the data plane.

An observer has its own consumer group and progress. Replicas of the recommendation observer share a group to divide partition ownership. Fraud reads through a different group and can fall behind independently. Groups still share broker resources. Put quotas on consumers and move common filtering into a router with derived topics when many subscribers need only a fraction of the root stream. Keep a separate group for the archive and prioritize its capacity.

## 4. Capture, encode, and acknowledge a batch

On capture, assign a stable `event_id` and an installation-scoped `sequence_no`. Persist the event and sequence advancement atomically in SQLite or an append-only write-ahead log (WAL). A background writer keeps interactive UI calls fast, with a loss window before the local commit. A reinstall or reset starts a new `client_instance_id`. A browser queue can use IndexedDB, subject to its storage policies, and a background flush is best effort.

Flush when the buffer reaches 50 events, 128 KiB before compression, or two seconds of age. Attempt a flush when the app goes to the background. Use Protobuf and compress the batch as a unit. Retain uploaded rows until there is a receipt. Bound the queue by age, bytes, and count. Record intentional eviction and use versioned local records so a new SDK can drain the previous version's queue.

```mermaid
flowchart LR
    Action["Action captured"] --> RAM["SDK memory"]
    RAM -->|"Local commit"| WAL[("Local queue")]
    WAL -->|"Count, bytes, or timer"| Batch["Protobuf batch<br/>One compressed request"]
    Batch -->|"Send or retry"| API["Ingest API"]
    API -->|"Matching receipt"| Remove["Retire settled rows"]
```

*Figure 2. The local commit is the first durability boundary. A retry carries the original event IDs.*

Use `POST /v1/event-batches` with `Content-Type: application/x-protobuf` and a supported `Content-Encoding`, such as `zstd`. Authenticate the application and scope the upload to its tenant. Use separate wire byte, decoded byte, event-count, and per-event limits, plus a decode deadline. A possible starting ceiling is 100 events, 256 KiB on the wire, and 1 MiB decoded. The wire format can use this envelope:

```text
EventBatch: batch_id, client_instance_id, events[]
Event: event_id, sequence_no, event_type, schema_version,
       event_time, session_id, optional pseudonymous actor, payload
Server adds: tenant_id, app_id, ingest_time
Archive adds: source cluster, topic identity, partition, offset
```

Look up each payload descriptor by app, event type, and version. Add new optional Protobuf fields using unused numbers and reserve deleted numbers. Roll out schema support before new devices send it. A cache miss during a registry outage is retryable. A payload that fails validation against a known schema can receive a terminal rejection. [Protocol Buffers language guide](https://protobuf.dev/programming-guides/proto3/)

Return `202 Accepted` only after all valid events in the request have confirmed Kafka appends. The example batch contains three records. `e3` is terminally rejected, and the other two are durably accepted according to the API contract.

```json
{
  "batch_id": "b100",
  "accepted_count": 2,
  "rejected": [{"event_id": "e3", "reason": "INVALID_SCHEMA"}]
}
```

For a matching `202`, settle the two successful records and record the terminal rejection of `e3`. If producing to multiple partitions only partly succeeds, return a retryable failure and allow the client to retry the same batch with the same IDs. A `429` or `503` can carry `Retry-After`. Use bounded exponential backoff with jitter and retain the batch on a timeout or lost response. A client splits an oversize batch while preserving event IDs.

Use Kafka `acks=all`, replication factor 3 across availability zones, `min.insync.replicas=2`, producer idempotence, and disable unclean leader election. The leader waits for the current in-sync replica set, with the required minimum, before acknowledging. A shortfall in replicas makes writes fail. This is a replicated-log guarantee under the stated failure model. Producer idempotence covers the Kafka client's send retries. Separate HTTP requests can still append separate records for the same logical event. [Apache Kafka producer configuration](https://kafka.apache.org/36/configuration/producer-configs/), [Apache Kafka broker configuration](https://kafka.apache.org/42/generated/kafka_config.html)

```mermaid
sequenceDiagram
    participant S as SDK with local WAL
    participant I as Regional ingest
    participant K as Kafka
    S->>I: Upload b100 with event e1
    I->>K: Append e1
    K-->>I: Replicated append confirmed
    I--xS: HTTP receipt lost
    S->>I: Retry b100 with the same e1
    I->>K: Append e1 again
    K-->>I: Replicated append confirmed
    I-->>S: 202 receipt
    Note over S,K: Two Kafka offsets can carry the same event ID
```

*Figure 3. After a lost receipt, the SDK cannot tell whether Kafka accepted the first request. Stable IDs let the sink recognize the retry.*

## 5. Keep ordering and side effects explicit

Partition by an app-scoped actor key, falling back to a device or session ID for anonymous traffic. Use a partition count chosen from a benchmark that includes skew and recovery. A repeated event gets a new offset when reappended. Multiple devices, delayed uploads, and retries can change the order in which events arrive. `event_time` describes when the device observed the action. `ingest_time` describes when the service accepted it for processing. `sequence_no` describes capture order within one installation. Use event-time watermarks and explicit late-data handling for analytics. A strict ordering requirement across partition-count changes needs a coordinated cutover because the key can move.

Checkpoint only after the side effect becomes durable. For a materialized event table, enforce a unique key such as `(tenant_id, app_id, event_id)` or an equivalent idempotent merge. For a counter that must never increment twice, insert a processed-event key and increment the count in one sink transaction. Size the deduplication horizon for late uploads and replay, or rebuild a separate projection when replaying beyond that horizon. For an external irreversible action, use a destination that honors an idempotency key or place the action behind a sink outbox and define its remaining failure semantics.

Analytics may query a compacted Iceberg table. A recent OLAP view can serve an app-scoped actor's recent activity or preaggregate counts by event type and minute. Each is a projection with its own progress marker. Financial transactions and security audit facts begin on the authoritative backend, where a transactional outbox commits alongside the business change.

## 6. Make the archive checkpoint verifiable

The archive stores Parquet files in object storage, organized for scans by ingest date and hour, with app-specific layout only where volume warrants it. Keep the event time, logical event ID, tenant, schema version, and original log coordinates in the records. Writers can buffer toward 128 to 512 MiB files with a maximum commit delay, and a query-friendly Iceberg projection can compact its small files independently. [Apache Iceberg table maintenance](https://iceberg.apache.org/docs/latest/maintenance/)

For the archive itself, make a durable manifest catalog the authority for file visibility. A manifest describes a half-open range `[start_offset, end_offset)` for each source partition represented in the file. It carries a record count for each range, a checksum for the file, and the offsets and reasons for any records sent to durable quarantine. Include cluster and topic identity so a recreated topic cannot reuse the same archive identity.

1. Read the next records from the committed archive cursor for each assigned partition. Stage immutable object outputs and verify that the writes completed.
2. In one catalog transaction, publish the manifest and advance the covered cursors. Compare each cursor with the intended start and reject a writer whose assignment token has been superseded.
3. Only then commit the Kafka group offsets. On reassignment, load the catalog cursor and seek there. Kafka group offsets are convenient for lag reporting, while the catalog decides which ranges are already archived.

```mermaid
flowchart TB
    Read["Read from committed archive cursor"] --> Files["Write and verify immutable Parquet"]
    Files --> Publish["Catalog transaction<br/>Publish manifest and advance cursor"]
    Publish --> Offset["Commit Kafka group offsets"]
    Files -.->|"Crash before publish"| Orphan["Unreferenced files<br/>Retry from old cursor"]
    Publish -.->|"Crash before offset commit"| Resume["Reload archive cursor<br/>Resume after committed range"]
```

*Figure 4. The files and their catalog entry have separate failure points. Only the catalog transaction makes an archive range visible for replay.*

A worker that loses its assignment may still finish an upload, but a stale token prevents publication. If the catalog response times out, read back the manifest and cursor before retrying. Garbage-collect unreferenced outputs after a grace period that exceeds active writes. Kafka offsets describe positions. A range of 10,000 offset values can contain fewer readable records. Compare tracked consumption against archived rows or documented exceptions, and use the half-open range to reconcile adjacent progress. Per-file min and max offsets alone cannot establish completeness when files combine partitions or records are filtered. [Apache Kafka consumer positions and commits](https://kafka.apache.org/44/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)

## 7. Replay by offset and monitor the retention boundary

A live observer resumes at its saved next offset if Kafka still has it. For older data, a backfill job chooses a cutover offset `H` per source partition inside Kafka's retained window. Process committed archive history below `H`, then consume Kafka from `H`. Before switching, verify that committed archive coverage reaches the cutover and that Kafka still retains the position. For long backfills, spool the live tail durably while processing history, or use a moving handoff with overlapping ranges and stable IDs. Rebuild into a separate sink or replay topic, especially when the live consumer has side effects.

```mermaid
flowchart LR
    History[("Verified archive")] -->|"Offsets below H"| Rebuild["Isolated rebuild"]
    Live[("Retained Kafka log")] -->|"Offsets at or above H"| Rebuild
    Cursor["One cutover H per partition<br/>Verify coverage and retention"] -.-> Rebuild
    Rebuild --> Candidate[("Rebuilt projection")]
```

*Figure 5. The archive and Kafka meet at an explicit per-partition offset. Keep live positions separate from replay progress.*

Monitor the oldest unarchived record's age and the broker's earliest retained offsets per partition. Alert while there is time to recover, and extend retention or add emergency durable capacity before the gap closes. If the earliest retained offset moves beyond the archive cursor, stop and record the gap. Set the archiver's offset reset policy to fail on an invalid position. Size any byte limit to cover the intended time window. Use broker append time for transport retention and preserve the device timestamp in the record. [Apache Kafka topic retention and timestamps](https://kafka.apache.org/39/configuration/topic-level-configs/)

A client sequence gap such as `101, 102, 104` is a reason to investigate after a late-arrival window. Retries can fill it, and the SDK may explicitly report an eviction. If the device never communicates again after `102`, the service cannot infer whether `103` was captured locally. At each sink, reconcile archived coverage, lag, rejection and eviction counters, and known canary IDs. Track the elapsed time from a canary's capture through Kafka, archive publication, and a designated downstream sink. Compare aggregate counts over the same partition ranges and account for retries and filtering. A healthy HTTP success rate measures only one boundary.

## 8. Decide what happens when a component fails

<div class="table-scroll" role="region" aria-label="Failure outcomes and recovery" tabindex="0">

| Failure | Record-level outcome | Recovery |
| --- | --- | --- |
| App stops before local commit | Memory-only records can vanish | Use a durable SDK capture option where justified, and emit business facts from the backend |
| Device stays offline or exceeds its queue budget | Delivery is delayed, or an eviction is recorded | Retry from the spool and report evictions when connectivity returns |
| Kafka falls below the replica minimum | The API cannot confirm the append | Return a retryable response and keep the batch |
| Receipt is lost after Kafka appended | A retry can produce a second offset for one event | Keep the event ID and deduplicate at the sink |
| Slow observer falls beyond Kafka retention | Kafka no longer holds the missing interval | Rebuild from verified archive coverage and hand off at a defined offset |
| Archive writer falls behind retention | Accepted data may expire before archival | Alert on the remaining recovery window, restore writer capacity, and expose any gap |

</div>

Govern the payload at the schema boundary. Allow only fields the event needs, scope identifiers to their app or tenant, encrypt transport and storage, and control which subscribers can read sensitive events. Apply retention and deletion to the archive, derived stores, and replay jobs. A replay must honor current deletion decisions. If a table snapshot or bucket version still references deleted data, rewriting the current table alone will not remove those older copies. [Apache Iceberg snapshot expiration](https://iceberg.apache.org/docs/latest/maintenance/#expire-snapshots)

For a design interview, trace the lost-receipt example from the device queue to the archive and one consumer. At each step, name the durable state that survives a crash, the identity used to retry, and the point at which the prior copy can be discarded.
