---
title: "Google Drive System Design for Cloud Storage and Delta Sync"
description: "Design a cloud file service that uploads immutable chunks directly to object storage, publishes verified versions atomically, and keeps devices in sync through a durable change feed."
date: 2026-12-27
topic: "Data & Storage Systems"
level: [staff, principal]
tags: [system-design, cloud-storage, delta-sync, postgresql, object-storage, versioning]
featured: true
draft: false
socialImage:
  src: "/social/google-drive.png"
  alt: "Google Drive system design. Direct chunk transfer, atomic version publication, and a durable change feed."
  width: 1200
  height: 630
---

A laptop reconnects after editing a file offline. The phone has already published another revision, the desktop missed its notification, and one chunk of the laptop's upload is still missing. The phone's revision must remain readable. Once the laptop's upload is verified, the system must keep its edit and report the conflict. The desktop must catch up even if it never receives a push.

Separate the **control plane**, which commits directory entries, versions, ACLs, and the change log, from the **data plane**, which moves immutable content chunks. The client uses content-defined chunking (CDC) to build an ordered manifest and transfers missing chunks directly to object storage. Only a fully verified `READY` version can become `latest`. A durable change feed and cursor make synchronization reliable across missed notifications. Optimistic concurrency control (OCC) and idempotency preserve both edits without duplicating a commit. This is a proposed system design. It does not describe Google Drive's internal implementation.

## Requirements and boundaries

Support Web, desktop sync, and mobile clients, with arbitrary binary files up to **10 GiB** each. A stable `file_id` survives renames and moves. Personal storage and each shared workspace have independent namespaces. A single file can grant viewer or editor access. For desktop interoperability, `name_key` is unique among live siblings after a shared Unicode and case normalization policy. That is a naming rule for this design.

<div class="table-scroll" role="region" aria-label="Functional scope" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0.1 | Upload and download small files and files up to 10 GiB, with parallel transfers, resume, integrity checks, and reliable commit. Read the latest or a specified complete version. |
| P0.2 | Use CDC, strong hashes, and ordered manifests to transfer only missing chunks and safely reuse immutable bytes. |
| P0.3 | Synchronize create, update, rename, move, and delete through a durable change feed, cursors, wakeups, reconnect catch-up, and initial bootstrap. |
| P0.4 | Create and list folders, rename and move entries, enforce sibling uniqueness and acyclic directories, and preserve concurrent edits with OCC. |
| P0.5 | List version history, restore as a new revision, support Trash, and collect chunks only after their last protected reference is gone. |
| P1.1 | Support viewer and editor grants, shared workspaces, Shared with me, revocation, and sync of shared content. Prevent exposure of private files and chunk identities. |
| P1.2 | Persist offline operations and replay on reconnect. Support SSE, mobile push, and long polling, with duplicate hints and reconnect storms accounted for. |
| P2.1 | Search file names with pagination and current ACL filtering. |
| P2.2 | Archive and restore historical versions. Reconcile uploads, chunk references, and replicas, and audit operations outside interactive sync. |
| P3 | Out of scope: Google Docs style live collaboration with OT or CRDTs, anonymous public links, complex enterprise groups, arbitrary nested folder ACLs or denies, atomic moves across namespaces, full-text search or OCR, video preview transcoding, and cross-tenant plaintext deduplication. |

</div>

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Property | Target or rule |
| --- | --- |
| Durability | A regional commit ACK means content and metadata are durable across multiple failure domains in the region. Cross-region replication is asynchronous and leaves a nonzero potential recovery gap. Until commit, the client retains the upload. |
| Consistency | The latest pointer, directory, ACL, quota, version, change log, and idempotency result are governed by authoritative shard transactions. Critical reads go to the leader or use a linearizable read. Notifications, device replicas, Shared with me, search, and the cold tier converge asynchronously. |
| Availability | Target 99.95% monthly metadata read/write availability. Reject writes on loss of quorum to avoid two writers. Previously authorized immutable content can still be read if it can be verified. Signing requires confirmed permission. |
| Performance | Metadata p95 ≤200 ms. Online change discovery p95 ≤2 s, excluding file bytes. The assumed target for a small file is p95 ≤1 s from upload completion to commit. Large file time depends on network and size. |
| Security | Use TLS, encryption at rest, user and device authentication, short TTL signed URLs, and tenant isolation. Revocation cuts off new authorization. Issued URLs have a bounded lifetime, and downloaded local bytes cannot be recalled. |
| Cost | Use direct object transfer, chunk reuse, tiering, bounded version and log retention, and controlled GC. Limit orphans, retry storms, and tenant hotspots. |

</div>

## Capacity and operating limits

<figure>
  <a href="/images/system-design/google-drive/capacity-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/capacity-en.svg" width="400" height="654" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Request-rate comparison, logical and delta traffic, heavy-tail scenario, live storage and growth, and notification fan-out." /></a>
  <figcaption>Figure 1. Capacity envelope. Upload sessions, metadata reads and writes, the impact of the large-file tail, storage growth, and wakeup fan-out.</figcaption>
</figure>

### Request rates and transfer volume

Assume 50M registered users, 10M DAU, 10 GB of quota per user, 2 upload or version saves per DAU per day, 500 KB per save on average, and a 1:1 read/write ratio. Dividing 20M uploads/day by 86,400 seconds yields about 231 upload sessions/s on average and about 462/s at 2×. Provision for a 5× burst of roughly 1,160 uploads/s and 1,160 downloads/s. Chunk PUTs and GETs add requests within each session.

At 50 metadata operations per DAU per day, 500M operations/day yield about 5,787 QPS on average and 29K QPS at 5×. The 20M content commits and 20M directory or permission mutations per day produce about 463 authoritative writes/s on average and 2.3K/s at peak. Multi-table writes and indexes drive higher database IOPS.

Full logical uploads total 10 TB/day, with comparable download volume. One direction averages about 116 MB/s or 0.93 Gbps and peaks at about 4.6 Gbps at 5×. If deltas transfer 30% of the logical bytes, uploads fall to about 3 TB/day. If 1% of uploads are 100 MB each, that slice alone generates 20 TB/day and invalidates the 500 KB mean. Size for bytes/s, concurrent transfers, file-size and transfer-duration tails at P95/P99, and measure the actual delta ratio.

CDC uses a 1 MiB minimum, 4 MiB expected size, and 8 MiB maximum. Small files use one chunk. At 1.3 chunks per version, 26M manifest entries/day average about 301/s. A 10 GiB file has roughly 2,560 typical or 10,240 worst-case chunks. Each missing chunk brings transfer and verification work, so the service batches metadata lookups.

### Connections and fan-out

At 2 devices per DAU there are 20M devices/day. If 20% are online at peak, the connection layer carries 4M concurrent connections. At an assumed 25K connections per gateway, 160 gateways cover the base and about 240 cover a 50% margin. Load-test file descriptors, memory, TLS, and fan-out to validate the assumption.

A 45 s idle long poll at 4M connections generates about 89K poll cycles/s, so scale connection handling independently of the ordinary API. 40M mutations with 3 subscribing devices each imply about 120M wakeups/day, or 1.4K/s on average. A large workspace can skew the load. Coalesce high-water marks by scope and keep one durable record of each change.

### Storage and retention

50M users at 10 GB each imply 500 PB of theoretical logical quota. With 100 live files per registered user, there are 5B entries. At a separate live-file average of 2 MB, those account for roughly 10 PB of live data.

10 TB/day over 365 days adds 3.65 PB/year of logical bytes. If 50% of saves create new files, that is 3.65B new file entries/year and 7.3B versions/year across all saves. With 30% chunk reuse, growth is about 2.56 PB/year in unique bytes or 5.12 PB/year with two geographic copies, before internal object redundancy or deletions. Model retention and reuse using the workload's actual history and Trash behavior.

<div class="table-scroll" role="region" aria-label="Raw metadata sizing" tabindex="0">

| Raw metadata | Assumption | Size |
| --- | --- | --- |
| File entries | 5B × 1 KB | ≈5 TB |
| Versions | 7.3B/year × 300 B | ≈2.19 TB/year |
| Chunk references | 9.49B/year × 100 B | ≈0.95 TB/year |
| Change log | 40M/day × 90 days × 300 B | ≈1.08 TB |

</div>

Add the chunk index, ACLs, WAL, secondary indexes, and replicas to size SQL shards. Time-partition the change log and cap retention. Clients that fall behind retention bootstrap again. Storage growth, long-tail throughput, billions of metadata rows, millions of connections, and hot namespaces drive different parts of the architecture.

## Control plane and data plane

<figure>
  <a href="/images/system-design/google-drive/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/architecture-en.svg" width="400" height="1093" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Synchronous control transactions end at the sharded SQL datastore. The outbox feeds asynchronous notifications and workers. The client transfers bytes directly to object storage using signed requests." /></a>
  <figcaption>Figure 2. Synchronous control requests commit on the metadata shard. The outbox drives asynchronous work, and signed PUT and GET requests carry bytes through the data plane.</figcaption>
</figure>

The API Gateway authenticates users and devices, rate limits requests, carries `op_id`, and routes the namespace to its home shard. The Metadata, Sync, and Upload Service handles trees, ACLs, quota, versions, session transitions, conflicts, Trash, and change queries. A non-authoritative read cache speeds immutable manifests and noncritical directory reads.

Sharded SQL colocates a namespace's entries, versions, chunk references, permissions, quota, change log, and outbox. Auth, list and detail, upload preparation and verification status, seal and commit ACKs, and change reads use synchronous control requests. A creator can see their pending upload. Other clients see only a committed version.

The service issues scoped signed PUT and GET credentials. Clients call the multi-AZ object store directly over HTTPS, with parallel requests, ranges, and resume. The store provides checksums, encryption, replication, and lifecycle operations. Metadata owns the tree, version visibility, and authorization. An optional private transfer gateway or CDN can serve stricter authorization or weak-network clients. A Block Server can handle compatibility or processing without proxying every transfer.

The relay publishes the transactional outbox to a durable MQ. The Notify Gateway coalesces wakeups by namespace or file scope and sends SSE or mobile push. It sends hints without manifests or file bytes. Background workers verify objects, clean up orphans, run GC, update search and access projections, tier data, and reconcile replicas under rate limits. Object completion events prompt verification and reconciliation. Regional replication and cold storage are asynchronous, and the durable change log remains available independently of the message queue.

A client combines a filesystem watcher, local SQLite journal, `file_id` to path mapping, CDC, hash and manifest caches, parallel transfers, and cursors. It verifies complete content before replacing local files atomically.

## Data model and consistency

### Namespace, tree, versions, and quota

A namespace is the routing and transaction unit. A file is the stable identity. A version is a complete immutable snapshot with ordered references to immutable chunk generations. All authoritative tables keyed by `ns_id` share the namespace's shard and include it in their primary keys. A directory maps the namespace to home region, shard, and ownership epoch. Cross-namespace moves can use copy, verify, and delete without a cross-shard atomic move.

```text
namespace(ns_id PK,owner_id,home_region,
          quota_bytes,used_bytes,reserved_bytes,
          last_seq,ownership_epoch,state)
ns_member(ns_id,user_id,role,grant_epoch,state)
  PK(ns_id,user_id)
file_entry(ns_id,file_id,parent_id,name,name_key,type,
           state,latest_version_id,latest_size,
           meta_rev,row_rev,updated_at,deleted_at)
  PK(ns_id,file_id)
  UNIQUE(ns_id,parent_id,name_key) WHERE state='LIVE'
  IDX(ns_id,parent_id,state,name_key,file_id)
version(ns_id,version_id,file_id,base_version_id,
        version_no,state,manifest_digest,size_bytes,
        chunk_algo_id,chunk_count,created_at,
        created_by,conflict_against,retain_until)
  PK(ns_id,version_id)
  IDX(ns_id,file_id,state,version_no DESC)
  UNIQUE(ns_id,file_id,version_no) WHERE state='READY'
mutation_result(ns_id,actor_id,op_id,request_digest,
                result,expires_at)
  PK(ns_id,actor_id,op_id)
```

`file_entry.type` is `FILE` or `FOLDER`, with `parent_id=NULL` at the root. Entry states are `LIVE`, `TRASHED`, `PENDING`, and `PURGED`. The normalized `name_key` is unique among live siblings. Only the creator can see the initial `PENDING` entry. `latest_version_id` points only to a complete `READY` version.

`meta_rev` advances on structural changes such as rename and move. `row_rev` advances on visible content or metadata changes. Content commits compare `base_version_id`, so an independent rename can coexist with an edit. Commit still checks Trash on the file and its ancestors and checks current ACLs.

Quota counts logical bytes for retained current, historical, and conflict versions regardless of deduplication. Prepare atomically reserves the full declared size. Commit converts `reserved_bytes` into `used_bytes`. Session expiry releases the reservation, and logically deleting an expired version releases its used quota. Shared files charge the owner namespace.

### Uploads, ordered references, and chunks

```text
upload_session(ns_id,session_id,file_id,version_id,
               actor_id,base_version_id,state,
               declared_size,manifest_digest,
               expected_chunks,lease_until,
               reserved_bytes,committed_result)
  PK(ns_id,session_id)
  IDX(ns_id,state,lease_until)
  IDX(ns_id,version_id)
upload_part(ns_id,session_id,hash,size_bytes,
            upload_object_key,state,generation,updated_at)
  PK(ns_id,session_id,hash)
chunk(ns_id,hash,generation,object_key,
      size_bytes,state,tier,created_at,
      last_verified_at,deleting_at)
  PK(ns_id,hash,generation)
  UNIQUE(ns_id,hash) WHERE state='STORED'
version_chunk(ns_id,version_id,ordinal,hash,
              generation,size_bytes,byte_offset)
  PK(ns_id,version_id,ordinal)
  IDX(ns_id,hash,generation,version_id)
```

Prepare allocates a `version_id` in `STAGED` state. Manifest pages append `version_chunk` rows with `generation` initially `NULL`. Verification or authorized reuse binds a generation and pins it. Repeating an ordinal must supply identical content or return a conflict. Seal freezes the mappings. Several ordinals can use the same hash, with a single `upload_part` transfer. Hash a canonical encoding of the algorithm version and ordered hash, size, and offset tuples to compute `manifest_digest`.

The service allocates random immutable `object_key` addresses, indexed by namespace, hash, and generation. The system marks a chunk `STORED` only after trusted verification. A reference cannot bind a `DELETING` generation. Retransfer uses a fresh generation and key. Adoption of a verified `upload_object_key` and its part binding occur together. Unadopted objects qualify for orphan reconciliation.

Sessions progress through `OPEN`, `SEALED`, and terminal states `COMMITTED`, `CONFLICT`, `ABORTED`, or `EXPIRED`. Version states are `STAGED`, `READY`, `CONFLICT`, and `DELETED`. Chunk states are `STORED`, `DELETING`, and `DELETED`. At 10 GiB a file can need about 10K mappings. Stage and verify in batches. Seal checks ordinal coverage, total size, digest, and verified references. Publication changes the state and pointer without copying the mappings. Staged references for `OPEN` or `SEALED` sessions remain GC roots until formal termination, even after the lease clock runs out.

### ACLs, change feed, and queues

```text
file_grant(ns_id,file_id,principal_user_id,role,
           grant_epoch,state,granted_at)
  PK(ns_id,file_id,principal_user_id)
change_log(ns_id,seq,file_id,row_rev,event_type,
           version_id,parent_id,old_parent_id,
           payload,created_at)
  PK(ns_id,seq)
  IDX(ns_id,file_id,seq)
outbox(ns_id,event_id,seq,event_type,payload,
       state,next_retry_at)
  PK(ns_id,event_id)
  IDX(ns_id,state,next_retry_at)
device(user_id,device_id,platform,push_token,last_seen_at)
  PK(user_id,device_id)
access_index(user_id,ns_id,scope_type,scope_id,
             grant_epoch,role,state,updated_at)
  PK(user_id,ns_id,scope_type,scope_id)
  IDX(user_id,state,updated_at DESC)
```

`ns_member` and `file_grant` are authoritative. `access_index` is a rebuildable, eventually consistent projection sharded by `user_id` for Shared with me and subscription discovery. A monotonic `grant_epoch` prevents stale messages from overwriting newer grant state.

Each visible mutation locks and increments `namespace.last_seq` in a short transaction that also writes `change_log` and `outbox`. The lock orders commits within the namespace. Upload and verification do not hold it. Members can read the namespace feed. A single-file grant can read only the indexed file feed. Signed cursors bind user, namespace, scope, `grant_epoch`, and `last_scanned_seq` and conceal private files and paths.

### Client state and server caches

```text
local_entry(ns_id,file_id,local_path,applied_row_rev,
            local_version_id,meta_rev,dirty)
  PK(ns_id,file_id)
chunk_cache(ns_id,hash,local_path,size_bytes,last_used_at)
  PK(ns_id,hash)
sync_scope(ns_id,scope_type,scope_id,cursor,grant_epoch)
  PK(ns_id,scope_type,scope_id)
pending_op(op_id PK,ns_id,file_id,op_type,
           base_version_id,base_meta_rev,local_path,
           dependency_id,state,retries)
apply_journal(op_id PK,ns_id,file_id,version_id,
              target_path,temp_path,state)
```

SQLite commits the cursor with an apply journal. Filesystem changes use temporary files, atomic renames, and recovery on restart. The client can use an LRU chunk cache or rehash its local files to avoid retaining duplicate bytes indefinitely.

Server cache entries include immutable manifests by namespace, version, and digest, chunk locations by namespace, hash, and generation, and metadata by namespace, file, and `row_rev`. A cached location is a lookup hint. Pinning and GC require authoritative checks. Short TTLs are fine for noncritical listings, and version tags prevent stale fills from overwriting newer cache entries. Latest, ACL, quota, and write preconditions require strong reads. Invalidate-on-write alone cannot authorize access.

### Storage and queue choices

<div class="table-scroll" role="region" aria-label="Storage and queue trade-offs" tabindex="0">

| Choice | Trade-off |
| --- | --- |
| Sharded PostgreSQL-compatible SQL | Local namespace transactions cover latest CAS, quota, version state, change log, and outbox. Unique constraints, joins, and short locks support directory and membership invariants. Routing, rebalancing, failover, and moving large tenants are operational work. |
| Distributed SQL | Offers integrated sharding and transactions with equivalent constraints. Cross-partition consensus adds latency and cost. Keep namespace affinity even with this option. Billions of rows rule out a single database writer. |
| Dynamo-style transactional KV | Conditional writes support OCC. File lookups, parent to children, file to versions, and namespace to sequence can be modeled up front. Unique names, cycle prevention, quota and log transactions, secondary indexes, and transaction size limits require extra modeling. KV suits immutable manifest caches or large read indexes. Stage 10K references in batches with either database. |
| Object store or POSIX filesystem | Object storage provides immutable keys, HTTP concurrency, Range reads, signed URLs, and lifecycle operations. POSIX is suited to in-place random writes. Immutable snapshots with deduplication fit the object model. Assume regional read-after-write and trusted checksums. Neither store offers joint ACID across multiple objects and SQL. |
| SQL references or a manifest object | `version_chunk` is the authoritative, reverse-queryable reachability index. Export an immutable manifest object or cache if helpful. A manifest object plus a KV reverse index could save SQL rows at the cost of a more complex publication and GC protocol. Revisit with capacity evidence. |
| Transactional outbox and durable MQ | The outbox bridges the crash window between database commit and publish. The queue handles wakeups and derived work. Change-feed correctness survives queue retention, and Redis can accelerate reads without holding the sole latest pointer or ACL. |

</div>

### Regional ownership and recovery

Strong reads protect latest and `READY` state, directory uniqueness and cycle checks, ACLs, quota, idempotency, and change-log order. A read replica must meet an explicit read watermark to provide read-your-writes. Notifications, local device content, discovery, search, cold tiering, and cross-region replication converge eventually. Recheck authorization before exposing derived results.

Each namespace has one writable home region with synchronous multi-AZ SQL and redundant object storage within the region. For asynchronous disaster recovery, illustrative targets are RPO ≤5 min and RTO ≤30 min. Fence the old leader with the ownership epoch and verify that every `READY` chunk at the recovery frontier is present and readable. Flag recently acknowledged but unreplicated data as unavailable or degraded. A silent rollback of latest breaks the read contract.

Most operations touch one namespace. Global RPO=0 would require synchronous cross-region durability for SQL and objects, adding latency and cost while reducing write availability during partitions. Home-region ownership keeps those costs off the normal write path and makes the disaster-recovery boundary explicit.

## External APIs

Authenticate the actor and validate the namespace, file, or session scope on every request. IDs resolve to the namespace route. Idempotency keys are scoped to `(ns,actor,op_id)`. For an illustrative 90-day retry window, the same key and request digest return the original result. A different digest returns `409`. After the window, reconcile the session or resource before retrying. Cursors are opaque and signed.

### Uploads, downloads, directories, and versions

```http
POST /v1/namespaces/{ns}/uploads
  {file_id?,parent_id?,name?,base_version_id?,
   size_bytes,chunk_algo_id,manifest_digest,
   expected_chunks,op_id}
  -> {session_id,file_id,version_id,lease_until}
PUT /v1/uploads/{sid}/manifest-pages/{page}
  {entries:[{ordinal,hash,size_bytes,byte_offset}]}
  -> {accepted,missing_hashes[],signed_put_urls[]}
GET /v1/uploads/{sid} -> state,missing_parts,lease_until
POST /v1/uploads/{sid}/parts/{hash}:verify
POST /v1/uploads/{sid}:seal {manifest_digest}
POST /v1/uploads/{sid}:commit {base_version_id,op_id}
  -> 201 {file_id,version_id,row_rev,seq}
     409 {current_version_id,conflict_version_id}
POST /v1/uploads/{sid}:renew
POST /v1/uploads/{sid}:abort
GET /v1/files/{file}
  -> {file_id,name,parent_id,latest_version_id,
      meta_rev,row_rev,size_bytes}
GET /v1/files/{file}/versions/{version}/manifest?cursor=...
POST /v1/files/{file}/versions/{version}:download
  {chunk_ordinals:[]} -> {signed_get_urls[],expires_at}
GET /v1/namespaces/{ns}/children?parent_id=...&cursor=...
POST /v1/namespaces/{ns}/folders {parent_id,name,op_id}
PATCH /v1/files/{file}
  {new_parent_id?,new_name?,base_meta_rev,op_id}
DELETE /v1/files/{file} {expected_row_rev,op_id}
POST /v1/files/{file}:restore {op_id,target_parent_id?}
GET /v1/files/{file}/versions?cursor=...
POST /v1/files/{file}/versions/{v}:restore
  {base_version_id,op_id}
POST /v1/files/{file}/conflicts/{v}:resolve
  {action,base_version_id,op_id,new_name?}
```

A small-file fast path can combine init with manifest submission and verify with seal and commit, retaining the same one-chunk manifest and commit conditions. Large files use batches and resume. Signed PUTs and GETs are limited to specific objects and methods. A hash alone cannot authorize a GET.

### Sync, sharing, search, and cold restore

```http
GET /v1/sync/bootstrap?scope=...&page_cursor=...
  -> {snapshot_start_seq,entries[],next_page}
GET /v1/changes?scope=...&cursor=...&limit=500
  -> {events[],next_cursor,has_more}
     410 CURSOR_EXPIRED -> bootstrap again
GET /v1/notifications/stream
  SSE event={scope,hint_seq}
POST /v1/devices/{device}/push-token
POST /v1/files/{file}/grants {principal,role,op_id}
DELETE /v1/files/{file}/grants/{principal} {op_id}
GET /v1/files/{file}/grants
POST /v1/namespaces/{ns}/members {principal,role,op_id}
DELETE /v1/namespaces/{ns}/members/{principal} {op_id}
GET /v1/shared-with-me?cursor=...
GET /v1/search?q=...&scope=...&cursor=...
POST /v1/files/{file}/versions/{v}:request-restore
  -> 202 {restore_status}
```

## Upload, delta sync, and publication

### P0.1 Reliable upload and download

<figure>
  <a href="/images/system-design/google-drive/upload-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/upload-en.svg" width="400" height="781" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Prepare an upload and stage the manifest, transfer missing CDC chunks directly, verify and seal, then publish in one conditional SQL transaction." /></a>
  <figcaption>Figure 3. Reliable upload. Pin reusable chunks, verify missing bytes in object storage, seal the manifest, and publish with a single conditional commit.</figcaption>
</figure>

The client builds its CDC manifest, using one chunk for small files. `POST /uploads` checks authorization, reserves quota, and allocates the file and `STAGED` version. Paginated manifest submission looks up reusable `STORED` hashes and pins authorized generations. For missing chunks, the service issues signed PUTs for unique, non-overwritable keys. The client sends the chunks in parallel.

The Verify Worker checks actual size and a trusted checksum, or reads the object to compute SHA-256. Client completion claims and ordinary ETags are insufficient proof. In a transaction it adopts the verified generation and binds all matching ordinals. Seal checks contiguous ordinals, total size, digest, verified references, and active pins before freezing the manifest. If security scans are required for publication, seal includes their result.

During an update, the old latest remains readable. Commit rechecks ACL, quota reservation, `SEALED` status, session lease, and the file and ancestor states. It checks the base version and publishes with a single shard transaction.

```sql
BEGIN;
SELECT * FROM namespace WHERE ns_id=:ns FOR UPDATE;
SELECT * FROM upload_session
WHERE ns_id=:ns AND session_id=:sid FOR UPDATE;
-- check actor ACL, SEALED, lease, quota, ancestry
UPDATE file_entry
SET latest_version_id=:v,latest_size=:size,
    row_rev=row_rev+1,updated_at=now()
WHERE ns_id=:ns AND file_id=:f AND state='LIVE'
  AND latest_version_id=:base;
-- check affected rows=1; otherwise conflict (P0.4)
-- first publication: state=PENDING AND latest IS NULL;
-- update to LIVE with unique parent/name check
-- version READY + next version_no; quota; seq/log;
-- outbox, mutation_result, session COMMITTED
COMMIT;
```

The pseudocode represents one atomic transition. Recheck and return any recorded idempotency result before reapplying the mutation. Set `READY`, assign `version_no` from the current ready version plus 1 (first version 1), update the entry, move reserved quota into used quota, allocate the sequence, and write the change, outbox, and idempotency result before ACK. A `CONFLICT` revision need not have a formal version number. The session lock protects pins through commit. Keep object-store calls and the pre-staged 10K mappings outside this short transaction.

For download, authorize against the current ACL and pin the requested or latest `version_id` for the transfer. Page through its immutable manifest. Compare it with the chunk cache or existing local bytes and request signed GETs for missing ordinals. Fetch in parallel with Range resume, verify size and hash, assemble a temporary file in order, and rename atomically. Concurrent publication of another version does not change this download.

```sql
SELECT ordinal,hash,generation,size_bytes,byte_offset
FROM version_chunk
WHERE ns_id=:ns AND version_id=:v AND ordinal>:after
ORDER BY ordinal LIMIT 1000;
SELECT c.object_key,c.tier,c.size_bytes
FROM version_chunk vc JOIN chunk c
  ON (c.ns_id,c.hash,c.generation)=
     (vc.ns_id,vc.hash,vc.generation)
WHERE vc.ns_id=:ns AND vc.version_id=:v
  AND vc.ordinal IN (:requested_ordinals)
  AND c.state='STORED';
```

Before issuing a URL, verify that the version belongs to the file, the actor may read it, and each requested ordinal belongs to the version. A deleted version stops receiving new URLs. GC grace covers downloads already authorized. A signed PUT binds key, method, TTL, and checksum and size policy, using conditional creation or equivalent immutable protection so a repeated PUT cannot replace published bytes.

<div class="table-scroll" role="region" aria-label="Upload and download failure recovery" tabindex="0">

| Failure | Recovery |
| --- | --- |
| Partial or timed-out PUT, lost callback | Query session status for missing parts, retry idempotently, and explicitly verify or reconcile. A callback proves only that one object arrived. It cannot establish a complete manifest, current ACL, quota, or a successful base CAS. |
| Object written but no SQL binding | Verify on retry or reclaim the orphan after expiry. A background worker cannot publish just because all blocks exist. Any retry of commit requires the original actor and `op_id`, current ACL, and base CAS. |
| Commit failure or lost ACK | A failed transaction leaves latest intact. A committed retry returns the original result from `mutation_result` without creating another version. |
| Download 404 or hash failure | Retry within bounds, verify an available replica, and repair. Surface failure if no valid copy is available. |

</div>

At roughly 29K peak metadata QPS, batch hash lookups, manifest pages, and signing. Tune client transfer parallelism to the network and device, for example 4 to 8 requests, and keep bytes off the API tier. A Block Server proxy would add its bandwidth and failure domain to every transfer. Track throughput, pending age, verify latency, commit p99, and checksum failures.

### P0.2 Content-defined chunking and reuse

With fixed 4 MB chunks, append and equal-length overwrite are cheap, but inserting 1 byte at the beginning changes almost every subsequent hash. CDC computes a rolling fingerprint over a byte window, such as Rabin or buzhash. A fingerprint and mask match gives a cut after the minimum size, the maximum forces a cut, and the mask sets the statistical mean. SHA-256 identifies content independently of the boundary fingerprint.

Suppose `V1=[hA,hB,hC,hD]`. An insertion near `hB` can yield `V2=[hA,hB2,hC,hD]` once anchors realign. The service pins verified generations for A, C, and D and asks for `hB2`. After verify, seal, and base CAS, a recipient with A, C, and D only fetches `hB2` and rebuilds in manifest order. Chunks are immutable. A new order or a set of chunks describes a new file version without a per-block latest pointer.

```sql
SELECT hash,generation,size_bytes FROM chunk
WHERE ns_id=:ns AND state='STORED'
  AND hash IN (:batch_hashes);
```

Batch the `STORED` lookups, match hash and size, and check reuse authority. Acquire the chunk row lock, recheck state and session validity, and bind the generation to the staged reference as a pin. A missing or `DELETING` generation requires upload. Each repeated hash needs only one `upload_part`. Concurrent uploads of the same hash use locking and the unique `STORED` index to pick a canonical generation and mark surplus objects for reconciliation.

Compressed or encrypted formats can spread a local edit across many bytes. CDC adds CPU cost, so measure reuse on real files. Version `chunk_algo_id` and its size parameters so old manifests remain readable. Algorithm changes may require a full transfer. Stream CDC to avoid buffering 10 GiB in memory. An rsync-style protocol can discover matches across older fixed boundaries using weak checksums followed by strong verification, at greater protocol complexity.

Limit visible deduplication to the caller's read scope. A full namespace reader may look up all namespace chunks. A single-file editor can directly reuse only chunks from authorized versions of that file. For other hashes, require real uploads and trusted verification before any internal physical reuse. A hash hit can expose private content, and convergent encryption alone does not resolve that side channel. There is no download-by-hash API.

A Block Server can centralize cutting and scanning, but the client still uploads all bytes and the server pays the compute and bandwidth costs. Local cutting and direct PUT save uplink bandwidth. Web or legacy clients can use a full-object compatibility path with controlled streaming or later rechunking if it preserves the version model. A Block Server handles protocol and computation. Object storage holds the durable bytes.

Tune chunk size against object requests, metadata volume, and reuse granularity. Use batched lookups, paginated manifests, and bounded parallel transfers. Monitor delta and duplicate ratios, chunk sizes, client CPU and battery, and bytes saved. A hot hash-index cache can help lookups, with pin and GC decisions made on authoritative rows.

## Device sync, directory mutations, and conflicts

### P0.3 Durable change feed and bootstrap

<figure>
  <a href="/images/system-design/google-drive/sync-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/sync-en.svg" width="400" height="800" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The namespace transaction orders changes before asynchronous wakeups. Clients pull to a consistent high-water mark and journal applications. Bootstrap scans and replays past W0. Offline edits reconcile against their original base." /></a>
  <figcaption>Figure 4. Durable synchronization. A hint prompts a pull. Bootstrap uses a watermark and replay, and offline edits retain their original base after reconnect.</figcaption>
</figure>

When device A commits V2, the transaction writes the entry revision, change row, and outbox. The relay publishes to the queue, and the Notify Gateway sends `{scope,hint_seq}`. Device B pulls changes using its cursor. It records desired state idempotently by `file_id` and `row_rev`, fetches the V2 manifest and missing chunks, and verifies a temporary file before renaming. Renames and moves change the local path by `file_id`. Tombstones apply deletions.

SQLite stores `next_cursor` and the pending `apply_journal` in one transaction. The cursor means the change is durably recorded. File bytes can still be downloading. A filesystem operation completes the journal entry after atomic rename. On restart, resume or reconcile unfinished work, preserve dirty local files, and suppress watcher feedback from remote applies. Several changes can coalesce to the final desired version if path changes, tombstones, and dirty state are honored.

Verify the signed cursor and current `grant_epoch`. In a consistent read, capture the high-water mark `H=namespace.last_seq` and read the bounded range.

```sql
SELECT seq,file_id,row_rev,event_type,version_id,
       parent_id,old_parent_id,payload
FROM change_log
WHERE ns_id=:ns AND seq>:cursor AND seq<=:H
ORDER BY seq LIMIT 500;
```

A namespace feed requires membership. A file feed adds `AND file_id=:f` using the namespace, file, sequence index. Fetch limit plus 1 to detect another page. If one remains, the next cursor carries the last returned sequence. Otherwise advance to `H` even when the filter finds no events. The cursor conceals other objects. Apply permission events by `grant_epoch` even when `row_rev` is unchanged.

Bootstrap captures `W0` from `last_seq`, scans authorized live entries with stable `file_id` keyset pagination and `row_rev`, and replays `seq>W0`. Feed events reconcile creates, moves, deletes, and updates that occur during the scan. Older events cannot overwrite newer scanned rows. After a full reconcile, compare the seen server IDs, remove stale server entries, and surface any dirty drafts. This avoids holding an hours-long MVCC snapshot. Restart if `W0` expires mid-scan. Very large spaces can use a materialized snapshot plus log tail or a bounded retention lease.

A folder move or delete changes the root entry and emits a subtree reconcile event. The system avoids writing a full change for each descendant. A Trashed ancestor makes its descendants inaccessible. File grants recheck ancestry on each poll and authorization. Subtree invalidation can wake affected direct shares.

Timestamps can collide or drift. Ordinary SQL sequences can hand out a lower value to a transaction that commits after a higher one. A cursor that advanced past the higher value would skip the late commit. Kafka offsets describe queue positions with their own partitioning, filters, and retention. The namespace lock and transactional log define the user-visible commit order. The outbox closes the commit-to-notification crash window.

<div class="table-scroll" role="region" aria-label="Sync failure recovery" tabindex="0">

| Failure | Recovery |
| --- | --- |
| Lost or duplicated hint, MQ outage, relay crash | Periodic pull and reconnect recover from the cursor, and `row_rev` deduplicates replays. Queue outages delay wakeups while changes remain readable. The relay replays its outbox. |
| Expired cursor | Return `410`, then bootstrap plus log tail. |
| Disk full or permission error on the device | Keep the journal for retry and show failure. Preserve dirty bytes. |
| Grant revoked | Return `403`, clean up eligible local copies, and reconcile Shared with me. |

</div>

Use `PK(ns,seq)` range scans, time partitions, 90-day retention, batches of 500, compression, and single-flight pulls. For a hot workspace counter, shorten transactions, batch related operations, and isolate the shard. If needed, split a very large workspace into namespaces or partition the log with vector cursors and redesign cross-partition moves. A single total-order cursor requires a shared ordering mechanism. Coalesce fan-out by scope and measure change lag, pull QPS, and cursor expiry.

### P0.4 Directory tree, OCC, and conflict resolution

Use stable IDs and a `parent_id` adjacency list. List with a keyset cursor after checking parent and ancestor state and actor permissions. Resolve paths from the root through the sibling name index. A path can change while the file ID remains valid.

```sql
SELECT file_id,name,type,latest_version_id,meta_rev,row_rev
FROM file_entry
WHERE ns_id=:ns AND parent_id=:parent AND state='LIVE'
  AND (name_key,file_id)>(:last_name,:last_id)
ORDER BY name_key,file_id LIMIT 100;
```

For rename and move, compare `meta_rev` inside a transaction that first locks the namespace mutation counter. Check that the target parent is a live folder, that its ancestors are accessible, and that its ancestry excludes the moving node. Enforce sibling uniqueness with the live-name constraint. Write the change log, outbox, and idempotency result in the same transaction.

```sql
UPDATE file_entry
SET parent_id=:new_parent,name=:name,name_key=:key,
    meta_rev=meta_rev+1,row_rev=row_rev+1
WHERE ns_id=:ns AND file_id=:f AND state='LIVE'
  AND meta_rev=:base_meta;
```

The lock prevents simultaneous A into B and B into A moves from forming a cycle. A move changes only the moved folder's root `parent_id`, so the work is `O(depth)` for ancestry with a bounded maximum depth. Keyset pagination avoids walking offsets over millions of entries. Shard by namespace, isolate unusually large workspaces, and keep serialized writes short.

A and B both edit V1. A publishes V2. B seals V3 with base V1. When the CAS finds V2, keep V3 as `CONFLICT` with `conflict_against=V2`, preserve verified refs and quota, record the scoped conflict change and idempotency result, and return `409 {V2, V3}`. Latest stays on V2. A retry with the same `op_id` returns that conflict.

Users can download both versions. A user with directory creation permission can make a copy under a unique name and new `file_id`, charging quota for a `READY` version that reuses the chunks. An explicit overwrite or a three-way merge where the format supports it publishes V4 with V2 as the CAS base. Automatically replacing the base with the server's latest would erase another edit. General binary files have no common merge rule, so a CRDT supplies no resolution here.

An independent rename can survive a content commit because the commit updates latest and `row_rev` without writing back the old name. A lost rename ACK is resolved through `mutation_result`. A sibling collision returns `409` and allows a new name. Cycles and invalid parents are rejected. A deletion concurrent with offline edits keeps the unsent draft or sealed work for an explicit restore or copy. Coalesce unsent saves per file. Crossing a namespace boundary requires copy, verify, and delete across separate quota, authorization, and deduplication domains.

### P0.5 Version history, Trash, and chunk GC

<figure>
  <a href="/images/system-design/google-drive/lifecycle-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/lifecycle-en.svg" width="400" height="808" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The collector checks references and pins under a lock, waits through in-flight GET lifetimes, then deletes an exact generation key. Cold tiering checks live latest references and supports asynchronous restore." /></a>
  <figcaption>Figure 5. Version and chunk lifecycle. Recheck reachability before GC, wait for authorized downloads, and protect live latest chunks from cold migration.</figcaption>
</figure>

List `READY` history by descending version number. Restoring V1 copies its verified references into a new `STAGED` revision, pins and seals them, and publishes V4 with the current base CAS. Restored content becomes a new revision with monotonic history.

```sql
SELECT * FROM version
WHERE ns_id=:ns AND file_id=:f AND state='READY'
ORDER BY version_no DESC LIMIT :n;
```

Soft delete sets the entry to `TRASHED`, advances `row_rev`, sets `deleted_at`, and writes a tombstone. Trashing a folder hides descendants through ancestry, and a worker processes expired descendants in batches. Restore checks the destination parent and name. An example policy keeps Trash for 30 days and history for 90 days or the latest N versions, while retaining latest and protected upload, conflict, and restore references.

GC starts with reachable `READY` current, historical, and Trash versions, retained `CONFLICT` revisions, staged refs from `OPEN` or `SEALED` sessions, and restore pins. Keep already authorized downloads safe through their bounded TTL. Logically delete expired non-latest versions and release their used quota before scanning for unreachable chunks.

```sql
SELECT c.hash,c.generation,c.object_key FROM chunk c
WHERE c.ns_id=:ns AND c.state='STORED'
  AND c.created_at<:grace_cutoff
  AND NOT EXISTS (
    SELECT 1 FROM version_chunk vc JOIN version v
      ON (v.ns_id,v.version_id)=(vc.ns_id,vc.version_id)
    WHERE (vc.ns_id,vc.hash,vc.generation)=
          (c.ns_id,c.hash,c.generation)
      AND (v.state IN ('READY','CONFLICT') OR
        (v.state='STAGED' AND EXISTS (
          SELECT 1 FROM upload_session s
          WHERE s.ns_id=v.ns_id
            AND s.version_id=v.version_id
            AND s.state IN ('OPEN','SEALED')))));
```

The query selects candidates. Before deletion, lock the exact chunk row and recheck all reachable refs and restore pins. Prepare and restore create their pins under the same row lock. A session lock serializes expiration with commit. Wall-clock lease expiry alone does not remove a GC root. The expiry worker first commits `EXPIRED` and releases the reservation. Use a consistent lock order or retry deadlocks.

With no protected references, atomically mark `DELETING` and set `deleting_at`. Block new pins and wait through a grace period covering the maximum issued GET TTL and download deadline. Then delete the exact `object_key` and mark `DELETED`. A concurrent upload of the hash uses a fresh generation and key that an old deletion cannot reach.

A `ref_count` can narrow candidate scans. Authoritative reachability and a deletion-time barrier prevent a stale snapshot or missed counter update from causing data loss. Avoid blind TTL on a staging prefix: an uploaded key may have become canonical. Reconcile orphans against the chunk catalog, active sessions, and expired signed PUTs before reclaiming them.

If a worker crashes after marking, resume from `DELETING`. After a delete timeout, recheck the old generation's key. Halt and alert on an invalid candidate during grace, and repair damaged data from a verified replica when available. Expired sessions prepare again. Reconcile object inventory, `upload_part`, and the catalog periodically.

Scan by namespace, hash, and time using the reverse reference index. Mix incremental candidates with periodic mark and sweep, throttle IOPS and deletes, and track orphan bytes, GC backlog, dangling refs, 404s, and checksum failures. Retention policy controls PB-scale cost without a global synchronous refcount update on every edit.

## Sharing, revocation, and offline work

### P1.1 Authorization and sharing

<figure>
  <a href="/images/system-design/google-drive/sharing-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-drive/sharing-en.svg" width="400" height="702" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Compare workspace and file scopes, the authoritative ACL and derived discovery projection, and revocation of tokens and cursors." /></a>
  <figcaption>Figure 6. Sharing and revocation. Namespace membership and file grants define different feeds and reuse scopes. The authoritative ACL controls new access.</figcaption>
</figure>

`ns_member` governs whole-workspace access with a namespace feed and namespace-scoped reuse for readers. `file_grant` provides viewer or editor access to one file, with a file-scope feed that hides its real parent and path. An editor can update bytes. Directory management and resharing require their own permissions. Restrict visible chunk reuse to authorized versions to avoid cross-file hash leakage.

An owner or administrator creates a grant in the authority shard. The transaction verifies the file and caller, upserts role, state, and `grant_epoch`, and writes a change and outbox event. The recipient's shard updates `access_index` and triggers a wakeup. Shared with me queries the projection and batch rechecks current ACLs before exposing file details, manifests, download credentials, or a scoped subscription. An authorized editor can also prepare and commit. A workspace membership follows the same pattern.

```sql
SELECT role,grant_epoch,state FROM ns_member
WHERE ns_id=:ns AND user_id=:u;
SELECT role,grant_epoch,state FROM file_grant
WHERE ns_id=:ns AND file_id=:f AND principal_user_id=:u;
SELECT ns_id,scope_type,scope_id,role,grant_epoch
FROM access_index WHERE user_id=:u AND state='ACTIVE'
ORDER BY updated_at DESC,ns_id,scope_id LIMIT :n;
```

Always check file and ancestor state. A file grant includes retained versions by default. To limit access to post-share history, add `min_visible_version_no` and apply it to version, manifest, download, and restore endpoints. Before issuing a URL, check actor, version, file, and ordinal membership at the linearization point of an authoritative authorization read. Discovery, cache, search hits and snippets, and notification payloads must respect the same scope. Return only the necessary file events.

Revoke in one transaction by setting `REVOKED`, incrementing `grant_epoch`, and writing the outbox. Reject new credentials and commits, invalidate the old cursor, and update and wake the recipient asynchronously. A newly authorized subscription bootstraps again. Issued URLs can remain valid for their short TTL, for example 60 s. Immediate revocation requires a private gateway or introspection on each GET, with bandwidth and latency costs. Local bytes already downloaded cannot be recalled.

A lost grant notification is recoverable through outbox replay. If the projection lags, a known `file_id` can be checked on the authority shard. The projection uses an epoch CAS to discard stale grant events. If an editor is revoked mid-upload, commit fails the ACL check and the client retains its draft. Limit leaked URLs by object, method, and TTL, disable listing with those credentials, and keep credentials out of logs.

Colocate ACL and file rows for primary-key reads and batch authorization and signing. The authority does not depend on a Redis replica. Grant and revoke update the affected user projection. Fan-out uses coalesced scopes on connection shards and one durable change log.

### P1.2 Offline editing and notification channels

Debounce watcher events and persist a dirty checkpoint and `pending_op` with `file_id`, `local_version_id`, and `meta_rev`. On reconnect pull changes first, protecting local drafts if a remote edit arrived. Execute upload, move, and delete in dependency and per-file order using the original base. Remove work only after ACK. Unsent saves can coalesce to their final bytes with the first base. Once sent, an `op_id` must keep the same payload.

```sql
SELECT * FROM pending_op WHERE state IN ('PENDING','RETRY');
```

Each scope has its own cursor, committed with `apply_journal`. Reconcile SQLite and filesystem state after a crash. If local storage fails before the server ACK, the cloud cannot recover the unsent bytes. Treat a push as a hint to pull, never as evidence that the device applied a revision.

Use one-way SSE on desktop and Web, APNs or FCM on mobile, and long polling for compatibility. Subscribe first, then pull missed changes from the cursor. Bound buffers and coalesce hints for slow clients. Disconnects recover through the feed on any gateway. Mobile background execution limits wakeup timeliness.

On network or gateway failure, use exponential backoff, jitter, and single-flight reconnect. If 4M devices reconnect together, use server rate limits and `Retry-After`, randomized delays, and low-frequency polling. A full local disk surfaces a failed apply. An expired lease triggers a new prepare with authorized reuse. Revocation blocks server reads and writes, clears eligible cache, and preserves an unsent local draft with a visible notice.

Size the connection tier for TLS, file descriptors, memory, and online scopes independently of API traffic. Partition the scope-to-connection registry and rebuild subscriptions after a gateway crash. MQ backlog delays discovery while the durable feed stays correct. Measure connection churn, change lag, and pending client work.

## Filename search and storage operations

### P2.1 Filename search with authoritative filtering

For a small namespace, normalize the query and use SQL prefix search. For a large workspace or across scopes, a filename index can use inverted terms or n-grams. The outbox worker updates candidate IDs by namespace, file, and `row_rev`. The query path batch checks candidates against live status, ancestry, and current ACLs on the authority before returning current names and a page cursor.

```sql
SELECT file_id,name,latest_version_id FROM file_entry
WHERE ns_id=:ns AND state='LIVE'
  AND name_key LIKE :prefix
ORDER BY name_key,file_id LIMIT :n;
```

Use an index on namespace, state, `name_key`, and `file_id` with a suitable collation or operator class for prefixes. Contains queries and language segmentation use a dedicated index so wildcard searches avoid a full table scan. A file grant limits search to authorized IDs.

The asynchronous index may contain old names and deleted records. Filter before showing hits or snippets. Immediate read-your-writes is outside the search contract, although clients can overlay recent changes. If indexing lags or is unavailable, fall back to scoped SQL prefix search or show temporary unavailability. List and download continue. On outbox replay, use `row_rev` to reject older updates.

Partition the index by namespace, batch updates, and cap page size. Cached scope and query results still require authorization checks. A small namespace can use SQL without a separate search cluster.

### P2.2 Cold tiering, restore, and reconciliation

Only chunks reached exclusively by infrequently read history are cold-tier candidates. A generation referenced by any live latest version stays fast to read. Archival keeps the manifest, hash, and generation identity unchanged.

```sql
SELECT 1 FROM version_chunk vc
JOIN version v ON (v.ns_id,v.version_id)=
                  (vc.ns_id,vc.version_id)
JOIN file_entry f ON (f.ns_id,f.file_id)=
                     (v.ns_id,v.file_id)
WHERE vc.ns_id=:ns AND vc.hash=:hash
  AND vc.generation=:gen
  AND f.latest_version_id=v.version_id
  AND f.state='LIVE' LIMIT 1;
```

The query checks only live latest references. Check Trash policy, staged pins, restore pins, and active download leases separately. Recheck under a chunk or migration lock before switching the tier or location conditionally. Verify the destination, and keep the old copy through grace. Maintain a hot pin from seal through publication so tiering cannot move a chunk to cold storage while it is becoming latest.

A historical cold download calls `POST :request-restore` and receives `202` with pollable restore status. A worker restores and verifies bytes before normal signed GETs become available. If migration fails, retain the old verified location. If reconciliation finds corruption or a dangling reference, repair from verified copies and alert. In a regional failure, cross-check object replication with the SQL recovery frontier and serve only verified data. Surface unavailability where recent data did not make the frontier.

Batch PB-scale inventory, candidate checks, migrations, and reconciliation by namespace, hash, and time. Combine incremental work, sampling, and periodic full inventory under I/O budgets that protect interactive traffic. Base tiering on retention, observed read frequency, restore latency, and request cost. Measure tier usage, replication lag, and orphan bytes. Audit events exclude sensitive file bytes and full signed URLs.

## Invariants and verification

1. Latest always points to a complete, verified `READY` version.
2. Concurrent saves from one base preserve both edits and retries never create duplicate versions.
3. Metadata and change-log writes commit together. A missed notification can be replayed from the feed.
4. GC preserves every chunk generation reachable from live, historical, conflict, or active staging references, along with restore and download protections.
5. The authoritative ACL and file, version, and chunk membership govern every grant. Caches, indexes, deduplication, and signed URLs cannot expand its scope.

Exercise the invariants with fault injection and observe tail latency and recovery, even when average throughput looks healthy.

<div class="table-scroll" role="region" aria-label="Fault injection and metrics" tabindex="0">

| Boundary | Fault injection and assertions | Metrics |
| --- | --- | --- |
| Upload and commit | Drop the connection at 50%, lose callbacks or ACKs, repeat `op_id`, send a 10 GiB manifest out of order, supply an incorrect hash, and fail SQL after object write. Verify that only complete versions publish and retries recover the original result. | API and DB p95/p99, pending age, verify and commit latency, delta ratio, quota reservation leaks, checksum failures |
| Directory and conflict | Race two saves from the same base, move folders into each other, and delete a file during an offline edit. Assert no cycles, vanishing drafts, or duplicate versions. | Conflict rate, per-namespace hotspots |
| Sync and authorization | Create and delete entries during bootstrap, expire a cursor, race revocation against URL signing, and reconnect 4M devices against busy workspace fan-out. Check replay coverage, bounded grant behavior, and persistent local intent. | Change lag, notification churn, pull lag by scope |
| Storage and regional recovery | Race GC against seal and restore, and fail a region while replicas lag. Verify reachability protection and the recovery frontier before making versions readable. | Replica frontier lag, orphan and dangling chunks, download checksum failures, GC backlog |

</div>

The client can transfer immutable bytes at object-store scale while the namespace shard makes the consequential decisions: which version is latest, who can read it, and which changes devices can replay. Retained conflicts and rechecked GC roots protect data when those decisions race. Capacity planning then follows the actual bottlenecks: transfer bandwidth, metadata and retention volume, connection fan-out, and unusually busy shared namespaces.
