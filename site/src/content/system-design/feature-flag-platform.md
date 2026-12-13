---
title: "Design a Feature Flag Platform"
description: "Evaluate flags inside the application, publish immutable releases, and roll back without letting late updates reactivate a bad configuration."
socialTitle: "Design a Feature Flag Platform"
socialDescription: "Local evaluation, stable rollouts, and versioned rollback."
date: 2026-12-13T23:00:00Z
topic: "Infrastructure & Developer Platforms"
level: [senior, staff, principal]
tags: [system-design, feature-flags, configuration, rollout, experimentation]
featured: true
draft: false
---

A checkout team enables a new payment flow for 10% of accounts. Errors rise, so an operator rolls back. Some application instances have already applied the new rules. Others are still downloading them. A late update must never turn the broken flow back on after an instance has rolled back.

Build the platform around two operations. The control plane publishes an immutable configuration for an environment. The SDK evaluates flags in the application process using its current copy of that configuration. A control plane outage can delay the next change while application instances with a valid cached snapshot can keep serving requests.

## 1. Define the contract and size the system

Support typed flags, ordered targeting rules, percentage rollouts, and independent dev, staging, and production environments. An operator can edit a draft, preview its effect on sample contexts, seek approval, publish several related changes together, and roll back. Record who approved and applied each production change.

For the interview, aim for local evaluation below 1 ms at P99 on a bounded rule set and publication to active, connected SDKs below 5 seconds at P99 under normal conditions. Measure propagation from the commit that makes a release current to the SDK's verified installation. Polling clients usually converge on the order of their 30 to 60 second poll interval, plus download and processing time. An offline process has no fixed convergence deadline. A release is atomic within an environment at publication and within each SDK at installation. Different SDKs can temporarily use different releases.

<div class="table-scroll" role="region" aria-label="Feature flag capacity estimates" tabindex="0">

| Assumption | Design implication |
| --- | --- |
| 10 million peak application requests per second, four evaluations per request | 40 million evaluations per second execute in application processes |
| 6,000 environments, 500 active flags per environment, 1 KB per compiled flag | About 3 GB of uncompressed current configuration before replication and client views |
| 200,000 connected SDKs, two releases per second on average, 20 at peak | Provision delivery for concurrent streams and bursts in large environments |
| 100,000 SDKs in a large environment, a 3 KB patch | About 300 MB of aggregate client download per release, or 60 MB/s averaged across five seconds |
| Two releases per second, 3 KB per patch, 90 days of retention | About 47 GB for patches, plus full snapshots and metadata |

</div>

The update payload and recipient count determine the bandwidth. A 200 KB compressed full bundle for the same large environment would generate 20 GB of aggregate downloads. Begin with full snapshots and measure manifest and payload traffic by environment. Introduce deltas when repeated full downloads put the propagation target or delivery budget at risk.

## 2. Separate publication, delivery, and evaluation

```mermaid
flowchart TB
    Operator["Operator or CI"] --> Control["Control plane<br/>Approve and publish"]
    Control --> SQL[("SQL<br/>Release and outbox")]
    Control --> Bundle[("Immutable bundles")]
    SQL --> Delivery["Regional delivery<br/>SSE and polling"]
    Bundle --> Delivery
    Delivery -->|"Background refresh"| SDK["SDK in each process<br/>Immutable snapshot"]
    Request["Application request"] -->|"Local evaluation"| SDK
```

*Figure 1. The application request ends at the in-process SDK. Configuration delivery runs in the background.*

SQL is authoritative for drafts, approvals, the current release pointer, and audit events. The compiler validates and compiles a complete environment configuration. Object storage holds immutable bundles, and regional delivery serves manifests and bundles. Server-sent events (SSE) notify SDKs that a release is available. The SDK still fetches and verifies the content. A relay can handle that upstream work once per environment and audience for a cluster and serve the same content over the local network. [WHATWG specification for server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

Keep three representations distinct. A **release** is a row with an environment, an increasing sequence, and a reference to a manifest. A **bundle** is the serialized rules identified by a content digest. A **snapshot** is the immutable, parsed form in an application process. When two releases use the same rules, they can point to the same bundle while still having different sequences.

## 3. Publish an environment release

Use a revision and an ETag on each draft. A draft update carries `If-Match`, and a mismatch returns `412 Precondition Failed`. Treat an approval as approval of specific draft revisions and a specific base release. A new edit or a changed base can require a new approval. [RFC 9110 on If-Match](https://www.rfc-editor.org/rfc/rfc9110.html#name-if-match)

The compiler checks types, variants, rule limits, missing prerequisites, and cycles. It also checks that a public client view never depends on a private rule. Upload the compiled bundles under content digests before changing the environment pointer. The release carries a signed manifest for each delivery audience, binding the environment, sequence, schema version, and bundle digest to each other.

```mermaid
sequenceDiagram
    participant A as Admin
    participant P as Publisher
    participant B as Bundle store
    participant S as SQL
    participant D as Delivery
    A->>P: Publish approved draft revisions
    P->>B: Upload immutable bundles
    P->>S: Check base and commit release, audit, outbox
    S-->>P: Commit release 812
    P-->>A: Release 812 committed
    S-->>D: Outbox relay announces 812
```

*Figure 2. Publish only after the bundles exist. The release pointer, audit row, and notification record commit together.*

Use a single write authority per environment. Lock the environment row in the transaction, check that the reviewed base is still current, and allocate the next sequence. If a competing publication wins, return a conflict and recompile against the new base before publishing. An idempotency key scoped to the environment and the request payload lets the publisher recover the same result after a lost response. Compilation or upload failure leaves the pointer alone. A failed SQL commit can leave an unreferenced bundle, which can be collected after a grace period once no in-flight publish or retained release references it.

Write an outbox row in the same transaction as the release. A worker retries delivery from the outbox, so a crash after commit cannot silently lose the notification. Consumers tolerate duplicate notifications and advance their regional pointer monotonically. Regional caches keep serving the last committed manifest they know about if SQL is unavailable. Archive audit records to a retention protected store for longer term review.

```text
Control plane
PATCH /v1/environments/{env}/flags/{key}/draft
  If-Match: "revision-17"
POST  /v1/environments/{env}/releases
  Idempotency-Key: publish-812
  { baseSeq: 811, drafts: [...], approvalId: "...", reason: "..." }
POST  /v1/environments/{env}/rollbacks
  { expectedCurrentSeq: 812, targetSeq: 811, reason: "..." }

Configuration delivery
GET   /sdk/v2/manifest           # Credential scopes environment and audience
  If-None-Match: "prod-server-812"
GET   /sdk/v2/stream             # SSE advertises the latest release sequence
GET   <authorized bundle URL>   # Immutable bytes, addressed by digest
```

A scheduled rollout submits the same idempotent release operation at the specified time. If the reviewed base changed in the meantime, pause the schedule for review. A common clock for publishing does not align every client's installation time.

## 4. Install verified snapshots and roll back forward

Start from a verified copy of the last known good bundle on disk, when one exists. On a cold start with no valid cache, use explicit typed defaults or hold readiness for a service that cannot operate without an initial configuration. Fetch the current manifest and connect to the stream in the background. A notification is a hint. On reconnect and on periodic reconciliation, query the current manifest even if no event arrived. Use a conditional GET with an ETag and retry with backoff and jitter. [RFC 9110 on If-None-Match](https://www.rfc-editor.org/rfc/rfc9110.html#name-if-none-match)

```mermaid
flowchart TB
    Notice["Stream hint or poll"] --> Manifest["Fetch current manifest"]
    Manifest --> Newer{"Newer release?"}
    Newer -->|"Yes"| Verify["Verify bundle and compile"]
    Newer -->|"No"| Keep["Keep current snapshot"]
    Verify -->|"Valid and still newer"| Install["Persist and atomically install"]
    Verify -->|"Invalid or superseded"| Keep
```

*Figure 3. Every delivery mechanism uses the same verification and installation path.*

Authenticate the manifest, check its environment and audience, verify the bundle digest, and validate version compatibility before installing. Stage a delta only when its base digest matches exactly. Reconstruct the target bytes, verify them against the full signed target digest, and fetch the full bundle if any check fails. Reject invalid data and keep serving the current snapshot. On disk, replace the verified cache atomically. In memory, swap a single reference under a serialized installation step and compare sequences again before swapping. That second comparison prevents a slow download of release 812 from overwriting 813.

When an operator rolls back 812 to the content of 811, publish **813** with the old bundle digest and a new signed manifest. The sequence reflects the order of publication. The digest identifies the rule content. Check compatibility with current applications and preserve the underlying bundle for the rollback window. A targeted emergency disable can be preferable if rolling back the whole environment would also revert unrelated fixes.

For a large environment, coalesce fetches by digest at the relay, keep long lived streams at regional gateways, and spread reconnects with jitter. Prioritize emergency updates within the delivery capacity budget. When the last known configuration is too old for a risky operation, enforce a defined safe behavior on the server. A kill switch cannot reach an offline client on demand. A stale UI must be safe to display even when the server has already stopped admitting the operation.

## 5. Evaluate locally and keep cohorts stable

Read one snapshot at the start of the request. Evaluate prerequisites and all related flags against that snapshot. In a request that reads `checkout_backend_v2` and `new_checkout_ui`, a background refresh cannot change the configuration between those reads. Requests across different services may still observe different sequences. Deploy a compatible backend before enabling the UI.

Use predictable precedence. A missing flag, type mismatch, or evaluation error returns the caller's typed default and an error reason. An explicitly disabled flag or an unmet prerequisite returns the configured off variation. Then check individual overrides and the first matching targeting rule. If no rule matches, use the configured fallthrough. For a percentage rule with a missing bucketing key, apply a documented fallback and record the reason. Bound prerequisite depth and rule evaluation cost. The application-facing API can follow the typed evaluation and default conventions in OpenFeature. [OpenFeature Flag Evaluation API](https://openfeature.dev/specification/sections/flag-evaluation/)

```mermaid
flowchart LR
    Subject["Account ID"] --> Hash["Versioned hash<br/>Stable flag salt"]
    Hash --> Bucket["Bucket 0 to 99,999"]
    Bucket -->|"Below 10,000"| On["On"]
    Bucket -->|"10,000 and above"| Off["Off"]
```

*Figure 4. A 10% ramp selects a contiguous slice of a stable bucket range.*

Choose the rollout unit to match the product boundary. For checkout behavior shared by a company, hash the account ID so its users move together. Encode the project, environment, immutable flag ID, stable salt, subject kind, and subject key as length-prefixed UTF-8 fields, with each length an unsigned 32-bit big-endian byte count. For this design, take SHA-256 over those bytes, interpret the digest as an unsigned big-endian integer, and reduce modulo 100,000. Choose weights as integer widths that sum to 100,000 and use half-open ranges. Ship cross-language test vectors and version the algorithm. Keep the release sequence out of the hash. Raising the on threshold from 5,000 to 10,000 then retains the original 5% and adds the next 5%, assuming the same eligibility rules, salt, and identity.

For multiple variations, changing weights or order can move existing participants between groups. If an experiment needs sticky assignments through weight changes, freeze assignment for that cohort or store it explicitly. Document whether a login switches anonymous users to a new identity or keeps the assignment from before login.

## 6. Distribute only rules a client may inspect

Use separate scopes for administrative access, server SDKs, public clients, and relays. Production publish rights require an authenticated operator and the environment's approval policy. Server SDK credentials authorize reads for a specific environment and audience. A relay receives only the scopes needed to serve its workloads. Support overlapping keys during rotation and revoke old credentials after migration. Keep restricted bundles behind authorization on every delivery path, including cache hits.

Compile a public bundle from an explicit allowlist. Assume the user can read every byte the browser or mobile app receives and change any locally computed value. A sensitive rule or a large account segment can be evaluated by a trusted application backend, which returns only the resolved value it is willing to expose. Prefer the data already in the server request or an asynchronously refreshed membership index. If a separate evaluator is needed for those flags, bound its time budget and define its fallback. Authentication, entitlements, and admission checks remain authoritative on the server.

## 7. Record exposure after the feature is used

A request may evaluate the checkout flag and return before it ever displays the new screen. Return evaluation details such as the variation, experiment ID, and release sequence, then have the app record exposure at the agreed product boundary. Preserve the details from that decision even if the SDK refreshes before the exposure is emitted.

```mermaid
flowchart LR
    SDK["SDK decision"] --> Use["Feature shown or used"]
    Use --> Queue["Bounded event queue"]
    Queue -->|"Async batches"| Ingest["Event ingest"]
    Ingest --> Store["Deduplication and analysis"]
```

*Figure 5. Emit an exposure when the feature is used. Send it asynchronously.*

Include a stable event ID for deduplicating retries, a pseudonymous experiment subject, the experiment and variant IDs, the release sequence, and the exposure time. Define separately how the experiment counts repeat exposures from one subject. Restrict events to experiments that need them. Recording a 200 byte event for every evaluation at the 40 million per second peak would generate 8 GB/s, equivalent to about 691 TB over a full day at that rate. Batch and compress uploads, bound the queue, and monitor dropped events and coverage by variant. A delivery outage can reduce analytical confidence while evaluation continues.

## 8. Test the failure modes before ramping up

<div class="table-scroll" role="region" aria-label="Feature flag failure scenarios" tabindex="0">

| Failure | Expected behavior and signal |
| --- | --- |
| Publish response is lost after commit | The same idempotency key returns the committed release. Outbox lag measures time until notification |
| Stream is partitioned or sends an old event | Polling reconciles the latest manifest, and the installed sequence stays monotonic |
| A new bundle cannot be verified or decoded | Keep the last known good bundle and alert on verification failures and age |
| A replica starts without a valid cache | Apply typed defaults or stay unready if an initial snapshot is required |
| An emergency disable is delayed | Track lag by region and SDK cohort. Server admission applies the required stop independently |
| A rollout increases errors | Compare error rates by variant and release. Publish a narrower disable or a new release with the previous content |

</div>

Track evaluation latency and fallback reasons alongside rollout metrics. Count installed sequences and snapshot age by environment and region, and report connected, lagging, and unknown SDKs separately. Measure cold starts under an origin outage and simultaneous reconnects after a gateway restart. During the interview, reserve time to walk through a lost publish response and a late download after rollback. The first tests the transaction that establishes the next release. The second tests the snapshot reference that decides what an application request sees.
