---
title: "LLM Inference Serving System Design: GPU Scheduling, KV Cache, and Safe Retries"
description: "Design a streaming LLM service for 100,000 requests per second. Size it by tokens and KV memory, batch inside each GPU replica, and keep output correct through cancellations, retries, and crashes."
date: 2026-12-15T19:07:50Z
updated: 2026-12-28
topic: "AI Platforms & Security"
level: [senior, staff, principal]
tags: [system-design, llm, inference, streaming, gpu, reliability]
draft: false
socialImage:
  src: "/social/online-llm-inference-serving.png"
  alt: "LLM inference serving system design. Requests flow from a gateway to a model-aware router and a GPU replica that batches work and streams tokens back."
  width: 1200
  height: 630
---

A user starts a short generation while the same GPU is reading someone else's very long prompt. Their first token has a deadline. The users who are already receiving text expect it to keep flowing. If the worker crashes halfway through an answer, the client needs to know whether it can pick the stream up again or has to start over. An inference serving system has to handle all of this on the same hardware.

This design covers an online service that streams tokens as a large language model (LLM) produces them. Text generation is harder to serve than classification, embedding, or reranking, which usually finish in one pass. A generation has a prompt phase, a token by token phase, a cache that keeps growing in GPU memory, and a stream that stays open for seconds.

The peak load is **100,000 requests per second (RPS)**, sustained. A one-time backlog of 100,000 requests would be a different problem, sized by total work and the time allowed to drain it.

## The design in one picture

The service does not put requests into Kafka for GPUs to consume. It sends each request straight to a GPU replica that already has the model loaded. A scheduler inside that replica decides what runs next, once per iteration, and an iteration lasts from a few to a few tens of milliseconds. The hot path has four parts: gateway, model-aware router, GPU serving worker, and streaming response.

<figure>
  <a href="/images/system-design/online-llm-inference-serving/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/architecture-en.svg" width="420" height="854" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The hot path runs from the client to the Inference Gateway, the Model Router and admission, and a GPU Serving Replica that contains a tokenizer, a local scheduler, continuous batching, and a paged KV cache. Tokens stream back through the gateway to the client. The hot path has no Kafka and no database write per request. Below the boundary, the Control Plane publishes models and readiness, and an optional Idempotency KV and Result Store serves only endpoints that need it." /></a>
  <figcaption>Figure 1. Every request follows the solid path, and tokens return along the right side. The dashed paths carry model releases and optional records, so a problem there does not stop ordinary streaming.</figcaption>
</figure>

Three decisions shape everything that follows.

- **No database write per request.** The state of a live request stays in memory. A stored row would add latency to every request, and it could not bring back a half-finished generation, because the running state sits in GPU memory.
- **The GPU never sees a request ID.** It works on token tensors, a KV block table, and small integer slot indexes. The CPU side of the worker keeps the mapping from each slot to its `request_id`.
- **No promise of exactly-once GPU execution.** After work has been submitted to a GPU, a process or network failure can leave its outcome unknown. The service promises what it can enforce. A logical request has one valid attempt at a time, late results from an old batch are discarded, and the client never displays a token twice. When the outcome is uncertain, the service fails explicitly or reports `UNKNOWN_EXECUTION`. It does not rerun the request blindly.

## Requirements and boundaries

An inference request runs a model whose weights are already trained and fixed. Training, conversation history, and tool execution belong to other services.

<div class="table-scroll" role="region" aria-label="Functional scope" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0.1 Fast streaming inference | Return the first token quickly, then keep sending tokens until the generation finishes, fails, times out, or is canceled. Keep tail latency stable while many requests share a GPU. |
| P0.2 Correct attribution | Never send one request's output to another, and never render the same token twice, even when batches finish late or a stream reconnects. |
| P0.3 Defined failure behavior | State what happens on a crash, timeout, cancellation, disconnect, or client retry, and whether anything is persisted. |
| P0.4 Overload protection | Admit work by its real cost at 100,000 RPS, shed the rest early, and isolate unhealthy GPUs. |
| P1.1 Models and rollouts | Serve several models, revisions, adapters, and quantizations, with canary, warm-up, and rollback. |
| P1.2 Tenant fairness | Apply priorities and quotas in tokens and KV memory, so one tenant's long prompts cannot slow everyone else. |
| P1.3 Resume and observability | Let a client continue after a short disconnect, and show which stage made a request slow. |
| P2.1 Durable async inference | Accept long or expensive jobs whose results must survive a client disconnect. |
| P2.2 Prefix KV cache and response cache | Reuse work for shared system prompts, common document prefixes, or identical embedding requests. |
| P2.3 Multi-region recovery | Fail over across regions with regional idempotency and global traffic management. |
| P3 Later extensions | Speculative decoding, separate prefill and decode pools, spot GPUs, compiled CUDA graphs, advanced preemption, predictive autoscaling, prefix sharing across replicas, and placement across H100, B200, and MIG pools. |

</div>

### Service targets

<div class="table-scroll" role="region" aria-label="Latency targets" tabindex="0">

| Signal | Target and measurement |
| --- | --- |
| Time to first token (TTFT) | P95 below 150 ms and P99 below 300 ms, from request start until the client receives the first token |
| Inter-token latency (ITL) | P99 below 50 ms between consecutive tokens |
| Gateway overhead | P99 below 5 ms for the gateway's own work |
| GPU queue delay | Strictly bounded, and checked against each request's deadline |
| End-to-end latency (E2E) | Reported by output length, with no single target |
| Admission rejection rate | Reported next to latency, so shedding load cannot make a failed test look healthy |

</div>

E2E latency has no single target because 20 output tokens and 2,000 output tokens cannot take the same time. Time per output token (TPOT) is the average of the gaps within one request. ITL looks at the gaps themselves, so it catches a stall that the average hides.

These are design assumptions. Test them with realistic prompt lengths, output limits, and arrival bursts on the exact hardware and model you plan to run. If the transport packs several tokens into one frame, measure the token cadence at the worker and the delivery gaps at the client separately.

<div class="table-scroll" role="region" aria-label="Other non-functional requirements" tabindex="0">

| Property | Requirement |
| --- | --- |
| Availability | Losing one GPU or one worker must not take down the pool. |
| Correctness | No mixed requests, no duplicate rendering, and no silent change of model revision. |
| Consistency | Strong within one request's lifecycle and for model version configuration. Eventual for capacity metrics. |
| Scalability | Scale out by model pool, GPU replica, and region. |
| Isolation | Limits per tenant on quota, prompt length, output length, and concurrency. |
| Security | Tenant isolation, prompts not written to disk by default, and redacted logs. |
| Cost | GPUs dominate the bill, so both idle reservations and long queues waste money. |
| Observability | Time spent in the gateway, tokenizer, queue, prefill, and decode is visible separately, along with KV cache pressure. |

</div>

## How a GPU runs a language model

The scheduler, the capacity plan, and the retry rules all follow from how generation works on a GPU.

### Prefill reads the prompt, decode writes the answer

**Prefill** processes the whole prompt. The tokens are known in advance, so the GPU can compute on hundreds of them in parallel. Prefill fills the KV cache for the prompt and produces the first output token. It is usually limited by arithmetic, so it is called compute-bound, and it accounts for much of the TTFT.

**Decode** produces the rest of the answer one token at a time. Token 3 depends on token 2, which depends on token 1, so one sequence cannot skip ahead. Every step reads the full set of model weights and that sequence's cached context, then does a small amount of arithmetic for a single new token. Moving that data out of GPU memory takes longer than computing on it, so decode is usually memory-bandwidth-bound. Batching several sequences helps because they share one read of the weights.

<div class="table-scroll" role="region" aria-label="Prefill and decode compared" tabindex="0">

| | Prefill | Decode |
| --- | --- | --- |
| Work per step | Many prompt tokens from one or more requests | One new token for each active sequence |
| Parallelism | Across tokens and across sequences | Only across sequences |
| Usual bottleneck | GPU arithmetic | Memory bandwidth and KV capacity |
| Latency it drives | TTFT | ITL and TPOT |
| Typical problem | A long prompt holds up everything behind it | Too many active sequences slow every stream |

</div>

This is why one GPU group can prefill many more tokens per second than it can decode. The sizing example below assumes 10,000 prompt tokens per second against 2,000 generated tokens per second.

### What the KV cache stores

The KV cache has nothing to do with a key-value store such as Redis. In each attention layer, the model turns every token into three vectors:

- **Query (Q)** describes what the current token is looking for.
- **Key (K)** describes what a token can be matched on.
- **Value (V)** carries the content that a match contributes.

The current token compares its Q with the K of every earlier token, then takes a weighted sum of their V vectors. The K and V of an earlier token do not change once computed, so the model keeps them in GPU memory and reads them again at each step.

Take a 500-token prompt and a 100-token answer.

<div class="table-scroll" role="region" aria-label="Work with and without a KV cache" tabindex="0">

| Output token | Without a KV cache | With a KV cache |
| --- | --- | --- |
| Token 1 | Process 500 prompt tokens | Process 500 prompt tokens and store their K and V |
| Token 2 | Process 501 tokens again from the start | Process 1 new token and read 500 cached entries |
| Token 100 | Process 599 tokens again from the start | Process 1 new token and read 598 cached entries |
| Total tokens processed | 54,950 | 599 |

</div>

**Q is not cached** because it is used only once. Token 10 used its Q to look at the tokens up to its own position, and nothing asks for it again. When the model processes token 100, it needs the Q of token 100 and the K and V of the tokens before it.

The cache trades computation for memory. It grows with every token of every active sequence, so a GPU can run out of KV memory while it still has arithmetic to spare. That makes KV memory a hard limit on concurrency.

<figure>
  <a href="/images/system-design/online-llm-inference-serving/generation-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/generation-en.svg" width="420" height="1014" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Prefill processes many prompt tokens in parallel and is compute-bound. Decode produces one token after another and is memory-bandwidth-bound. The KV cache keeps K and V for earlier tokens, while the current token's Q is used once and dropped. For a 500-token prompt and a 100-token answer, the model processes 54,950 tokens without a cache and 599 with one. Static batching leaves slots idle until the longest request ends. Continuous batching fills freed slots at the next iteration and splits a long prefill into chunks." /></a>
  <figcaption>Figure 2. The two phases stress different parts of the GPU. The cache removes repeated work, and continuous batching removes the idle time that a fixed batch leaves behind.</figcaption>
</figure>

### Slots stand in for requests

A **slot** is a number the serving runtime gives to an active sequence. It is a software concept, with no fixed counterpart in the hardware. The GPU could not do anything useful with a string such as `req_7f3a9d91`, and carrying it would waste memory and bandwidth. A small integer works directly as an array index:

```text
sequence_length[slot_id]
kv_block_table[slot_id]
output_token[slot_id]
```

When the GPU reports that slot 27 produced token 1024, the CPU runtime looks up slot 27, finds the request, and sends the text to the right stream.

Slots are reused. Once request A finishes, its slot and KV blocks go to request B. If the slot changes hands too early, or a result is matched by slot number alone, A's leftover output can reach B's user. P0.2 covers how to prevent that.

### CUDA returns before the GPU is done

CUDA is NVIDIA's platform for running general computation on its GPUs. A **CUDA kernel** is a function that runs in parallel on the GPU. One decode step launches many of them, for matrix multiplication, attention, normalization, sampling, and KV cache writes.

The CPU submits kernels to a queue called a stream and usually gets control back immediately. The GPU runs them later, in order within that stream. So a successful launch call tells the CPU that the work was submitted, and says nothing about whether it has finished. The CPU learns that from a completion event. [CUDA asynchronous execution](https://docs.nvidia.com/cuda/cuda-programming-guide/02-basics/asynchronous-execution.html)

Two rules in this design come from that behavior:

- **A canceled slot cannot be reused right away.** The scheduler can stop submitting new steps, but a kernel already in the stream may still read or write that slot's memory.
- **After a failure, the caller may be unable to tell whether a kernel ran.** If the connection to the worker drops after submission, the work could be waiting, running, or finished.

## Capacity: tokens, then memory, then machines

Use this workload for sizing: 500 input tokens and 150 output tokens on average, a P95 input of 2,000 tokens, and a cap of 512 output tokens per request.

### Token rates and GPU groups

A replica group is one GPU, or several GPUs that hold one copy of the model together. Assume benchmarks at the target P99 latency show that one group sustains either 10,000 prompt tokens per second or 2,000 generated tokens per second when it runs only that phase.

<div class="table-scroll" role="region" aria-label="Token rates" tabindex="0">

| Quantity | Calculation | Result |
| --- | --- | --- |
| Prompt tokens | 100,000 × 500 | 50M/s |
| Generated tokens | 100,000 × 150 | 15M/s |
| Groups for prefill alone | 50M ÷ 10,000 | 5,000 |
| Groups for decode alone | 15M ÷ 2,000 | 7,500 |

</div>

Decode needs more groups, so it sets the floor. **7,500 groups, or 9,750 with 30% headroom, is a decode-only lower bound.** It assumes prefill costs nothing on the same GPUs, which is never true when both phases share them.

A fleet that runs both phases on every group needs a mixed-workload benchmark. The two single-phase rates tell you where its result should land. If the phases overlapped perfectly, decode would be the only limit. If they never overlapped, an average request would occupy a group for 0.05 seconds of prefill and 0.075 seconds of decode, which allows 8 requests per second.

<div class="table-scroll" role="region" aria-label="Fleet size under three assumptions" tabindex="0">

| Assumption | RPS per group | Groups | With 30% headroom |
| --- | --- | --- | --- |
| Decode only, perfect overlap | 13.3 | 7,500 | 9,750 |
| Mixed benchmark | 10 | 10,000 | 13,000 |
| No overlap at all | 8 | 12,500 | 16,250 |

</div>

**Plan with the mixed row: 10,000 groups, or 13,000 with headroom.** The 10 RPS figure is an example, and your own benchmark replaces it. It depends on the model, quantization, context length, GPU type, tensor parallel degree, and latency targets. Multiply by the GPUs in each group to get the device count, and add regional failover capacity separately. A token-generating service at 100,000 RPS can need anywhere from thousands to tens of thousands of GPUs.

The same rates also test the latency target. A 2,000-token prompt needs 200 ms of prefill at 10,000 tokens per second, even with the group to itself. Since 5% of prompts are at least that long, an overall TTFT P95 of 150 ms is out of reach at that rate. Either the group must prefill faster, or the target should be set separately for each range of prompt lengths.

### KV memory limits active sequences

For a decoder with uniform attention dimensions, the cache for one token takes:

```text
bytes_per_token = 2 × layers × KV_heads × head_dimension × bytes_per_value
                = 2 × 32 × 8 × 128 × 2
                = 131,072 bytes = 128 KiB
```

The first 2 counts K and V. The last one is the size of an FP16 value. A request with 2,000 input tokens and up to 512 output tokens reserves 2,512 × 128 KiB, or **about 314 MiB**. If 50 GiB remains for KV cache after the weights are loaded, one GPU holds at most 163 of these requests, before page rounding and safety margins.

Longer contexts change the answer quickly. A request with 20,000 input tokens and up to 4,000 output tokens reserves about 2.9 GiB, so the same GPU holds only 17. "Each GPU handles 1,000 requests" therefore means nothing without the token lengths. In a multi-GPU group, repeat the calculation for each device according to how the cache is sharded, because one device can fill up before the group total looks full.

### Live requests and optional storage

With an average stream of 3 seconds, 100,000 RPS means about **300,000 requests in flight**. Spread over 10,000 groups, that is 30 streams per group. Each one receives 50 tokens per second, so a group generates 1,500 tokens per second, within its decode limit of 2,000. For this average workload, token throughput runs out long before KV memory does. With long contexts, KV memory runs out first. Capacity is set by whichever of decode rate, prefill rate, KV memory, and concurrent sequences reaches its limit first.

At about 2 KB of host-side metadata each, the 300,000 live requests need 600 MB across the whole fleet. No database is needed for that.

Storing every output is another matter. At 1 KB per answer, the service would write 100 MB/s, or 8.64 TB per day at sustained peak, before replication and indexes. Persist prompts and outputs only where audit, replay, billing, or later retrieval requires it.

## Components and who decides what

### Inference Gateway

The gateway authenticates the caller, checks request size, requested output, and deadline, and applies the first level of tenant quota. It relays the token stream over gRPC or server-sent events (SSE), and handles idempotency for endpoints that offer it.

The gateway instance that accepts a request also **owns** it. The owner records which attempt is currently valid and passes on output only from that attempt. When a client supplies an idempotency key, gateways forward the request to an owner chosen by tenant and key, so a retry reaches the same place.

The gateway does not build batches, schedule GPUs, or write each token to storage.

### Model Router and admission

The router picks a replica group by model, revision, adapter or LoRA, and GPU type. Among the matching groups it compares free KV blocks, prefill backlog, decode backlog, queue age, worker health, tenant priority, and the request's deadline. Random choice, round robin, and request counts all ignore what a request costs.

Its view is always slightly out of date, so the router only makes a coarse choice. The replica has the final say on admission.

### GPU Serving Replica

This is the core of the system. Each replica contains a CPU tokenizer, local request state, a local scheduler, a paged KV cache manager, prefill and decode batch builders, the model runtime, and an output streamer. Paging lets a sequence grow block by block without reserving one contiguous range. [PagedAttention paper](https://arxiv.org/abs/2309.06180)

A request stays on the replica that accepted it because its KV cache is there. Sending each token to a different GPU would mean moving or rebuilding that cache every time.

### Control Plane

The control plane keeps the model registry, distributes weights, warms models up, runs canaries and rollouts, tracks health, drains workers, scales the fleet, and plans capacity. None of this happens on the request path. If the control plane goes down, replicas that are already loaded keep serving.

### Optional Idempotency KV and Result Store

These serve requests that need more than the default path: paid or high-value calls that must not be submitted twice, durable async jobs, resume, and audit or replay. Ordinary streaming requests never touch them.

## One streaming request, step by step

<figure>
  <a href="/images/system-design/online-llm-inference-serving/dataflow-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/dataflow-en.svg" width="420" height="1028" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Eight steps. 1, the client sends an idempotency_key and a deadline. 2, the gateway creates request_id and attempt_id and runs checks. 3, the router picks a replica by cost and KV blocks. 4, the worker CPU tokenizes, admits, and creates a RequestContext with slot 27 and epoch 11. Across the CPU and GPU boundary, 5, prefill, and 6, continuous decode run as asynchronous CUDA kernels on token tensors, a KV block table, and slot indexes. 7, the CPU maps slot 27 to the request and streams the token to the client. 8, the worker waits for GPU completion, frees KV blocks, and releases the slot." /></a>
  <figcaption>Figure 3. Request IDs and client connections stay on the CPU side. Only tensors, the KV block table, and slot indexes cross to the GPU, and only slot numbers and tokens come back.</figcaption>
</figure>

1. **The client calls `Generate`.** It sends an `idempotency_key`, the model, the prompt, decoding settings, an output limit, and a deadline. The gateway creates a server-side `request_id`. The key tells the server that two submissions are the same operation. The request ID connects logs, events, and state. Neither goes to the GPU.
2. **The gateway runs cheap checks.** It covers authentication, quota, prompt size, output limit, deadline, model availability, and a payload fingerprint. There is no synchronous SQL write. Endpoints with strict idempotency also claim the key in the KV store.
3. **The router picks a replica.** It estimates prefill cost, decode cost, KV blocks, and queue delay, and checks them against the deadline.
4. **The worker tokenizes and decides on admission.** The exact token count gives the KV reservation. If it fits, the worker creates a `RequestContext`, assigns a `slot_id` and an `epoch`, and queues the request.
5. **Prefill runs.** The GPU receives input IDs, positions, attention metadata, sequence lengths, the KV block table, and slot indexes. It might see that batch row 13 is slot 27, that slot 27 holds 512 tokens, and that its KV blocks are 4, 9, 12, and 18.
6. **Decode joins a continuous batch.** Each iteration produces one token, or a few, for every active sequence. Finished sequences leave and new ones join between iterations.
7. **The CPU maps results back.** The GPU returns pairs such as slot 27 and token 1024. The runtime checks that slot 27 still belongs to attempt 3 at epoch 11, then sends the text with its position in the output.
8. **The worker finishes and cleans up.** It sends a final event, waits for the CUDA completion event, frees the KV blocks, and only then releases the slot. Usage and audit records are written asynchronously.

The normal path through the state machine is short, and any stage can leave it.

```text
RECEIVED -> ADMITTED -> PREFILL_QUEUED -> PREFILL_RUNNING -> DECODE_ACTIVE -> COMPLETED

any stage -> CANCEL_REQUESTED | FAILED | REJECTED
```

## API

Internal clients use gRPC streaming. Browsers and simple HTTP clients get the same events over SSE.

```protobuf
service InferenceService {
  rpc Generate(GenerateRequest) returns (stream GenerateEvent);
  rpc Cancel(CancelRequest) returns (CancelResponse);
}

message GenerateRequest {
  string idempotency_key = 1;
  string model = 2;
  string requested_model_revision = 3;

  oneof input {
    string text = 4;
    TokenIds token_ids = 5;
  }

  DecodingConfig decoding = 6;
  int32 max_new_tokens = 7;
  int64 deadline_unix_ms = 8;
  bool require_durable_execution = 9;
}

message DecodingConfig {
  float temperature = 1;
  float top_p = 2;
  int64 seed = 3;
  bool stream = 4;
}

message GenerateEvent {
  enum EventType {
    TOKEN = 0;
    FINISH = 1;
    ERROR = 2;
  }

  string request_id = 1;
  int32 attempt_id = 2;
  string model_revision = 3;
  int64 output_offset = 4;
  repeated int32 token_ids = 5;
  string text_delta = 6;
  EventType type = 7;
  string finish_reason = 8;
  string error_code = 9;
}

message CancelRequest {
  string request_id = 1;
  int32 attempt_id = 2;
}
```

A token event looks like this in JSON:

```json
{
  "request_id": "req_abc",
  "attempt_id": 3,
  "output_offset": 17,
  "token_ids": [1024, 883],
  "text_delta": " the answer",
  "type": "TOKEN"
}
```

<div class="table-scroll" role="region" aria-label="API fields that carry the correctness rules" tabindex="0">

| Field | Rule |
| --- | --- |
| `idempotency_key` | Created by the client and reused on retry. The same key and payload map to the same logical request. The same key with a different payload returns `409 Conflict`. Keys expire after a TTL. |
| `request_id` | Created by the server for correlation. It cannot replace the idempotency key, because a client that never got a response does not know it. |
| `attempt_id` | Numbers the executions of one logical request. Attempt 1 may run on worker A and attempt 2 on worker B. Clients accept output only from the current attempt. |
| `output_offset` | The index of the first token in this event, counted from zero. The example covers positions 17 and 18, so the next offset is 19. |
| `deadline_unix_ms` | An absolute deadline passed to every hop, so any stage can stop work that is already too late. |
| `max_new_tokens` | Caps the output and therefore the KV reservation. Some public APIs call it `max_output_tokens`. |

</div>

Count offsets in tokens, not in chunks or bytes. One event may carry one token and the next may carry eight. A character can also span several tokens, so the text decoder may hold back an incomplete character and send an empty `text_delta`.

## State and storage

A synchronous request is not persisted by default. Its state lives in the owning gateway, the worker's memory, the local scheduler, and the GPU's KV cache.

<div class="table-scroll" role="region" aria-label="Where each kind of state lives" tabindex="0">

| Data | Storage | Consistency | On the hot path |
| --- | --- | --- | --- |
| Model registry | SQL or a strongly consistent config store | Strong | No |
| Worker health and capacity | In-memory metrics and service discovery | Eventual | Read only, no synchronous write |
| Active request state | GPU worker memory | Serialized within one worker | Yes |
| KV cache | GPU high-bandwidth memory (HBM) | Local | Yes |
| Idempotency state | Redis or a strongly consistent KV store | Atomic compare-and-set per key | Optional |
| Durable job metadata | SQL or a durable KV store | Strong | Async path only |
| Large results and audit records | Object storage | Eventual is acceptable | No |
| Usage and metrics | Kafka or a metrics backend | Eventual | Written asynchronously |

</div>

### Local RequestContext

```text
RequestContext {
  logicalRequestId
  idempotencyKeyHash

  activeAttemptId
  slotId
  slotEpoch
  nextOutputOffset

  state
  modelRevision
  tokenizerRevision
  decodingConfig
  deadline

  promptTokenCount
  maxNewTokens
  generatedTokenCount

  kvBlockIds
  clientStreamHandle
}
```

Four fields carry the correctness rules: `activeAttemptId`, `slotId`, `slotEpoch`, and `nextOutputOffset`.

### Optional idempotency record

```text
Key:   idem:{tenantId}:{idempotencyKey}

Value: {
  payload_hash
  logical_request_id
  state               IN_PROGRESS | COMPLETED | FAILED | UNKNOWN_EXECUTION
  active_attempt_id
  model_revision
  stream_owner
  final_result_pointer
  expires_at
}
```

The first submission claims the key with an atomic write such as Redis `SET` with `NX` and an expiry. A retry with the same payload attaches to the running stream or gets a resume position. If the request has finished and its result was kept, the retry gets that result. A different payload is a conflict.

This needs linearizable ownership for each key. It needs no transaction across requests and no global order. Redis replication is asynchronous by default, so a failover can lose a claim that was already acknowledged. Where a duplicate costs money, use a store that replicates before it acknowledges. [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)

## P0.1 Low latency and continuous batching

GPU throughput improves with bigger batches. Users want no waiting. A server that holds requests until a batch fills has poor TTFT, and one that runs each request alone wastes most of the GPU.

### Why fixed batches fail

With static batching, the server collects 32 requests, runs them together, and starts the next batch after the last one finishes. Requests wait for the batch to fill. Short generations finish early and leave their slots idle until the longest one ends. TTFT and P99 both suffer.

**Continuous batching** rebuilds the batch at every iteration. A finished sequence leaves, and a waiting one can take its place in the next step. [Orca on iteration-level scheduling](https://www.usenix.org/conference/osdi22/presentation/yu)

### The local scheduler loop

Each replica keeps a prefill queue and a set of active decode sequences.

```text
while true:
    apply cancellations
    process completed GPU steps
    reject queued requests that can no longer meet their deadline

    batch = next token for every active decode sequence
    while the iteration has token budget and KV blocks to spare:
        add a prefill chunk, earliest deadline first

    launch batch          # returns before the GPU finishes
```

Decode goes first, which protects ITL for streams already in progress. Prefill takes the remaining budget, with some capacity reserved so that new requests are not starved. A request enters only if its KV reservation fits.

A long prompt is the main threat to this loop. Processed in one step, it delays the next token of every active stream. **Chunked prefill** splits it into pieces that share iterations with decode. Large chunks still cause visible pauses, and very small ones stretch prefill and add overhead, so tune the size against the ITL target. [Sarathi-Serve on chunked prefill](https://www.usenix.org/conference/osdi24/presentation/agrawal)

### Why the scheduler must be local

The next batch depends on which sequences just finished, which KV blocks are free, and which cancellations have arrived. That changes every few milliseconds. A central scheduler would need a network round trip for each iteration of every replica, would act on stale state, and would become both a bottleneck and a single point of failure.

So the decision is split. The global router picks a replica group from approximate data. The local scheduler controls the exact queue, slots, KV blocks, and batch.

### Batch size and autoscaling

A bigger batch is not always better. It raises throughput until TTFT, ITL, or memory reaches its limit, so cap it by deadline and KV budget.

QPS alone is a poor autoscaling signal. A hundred requests of 10 tokens and a hundred requests of 20,000 tokens have the same QPS and almost nothing else in common. Scale on prompt tokens per second, generated tokens per second, KV block usage, queue delay, TTFT, and ITL. Include model load and warm-up time in the forecast, because a new replica is of no use until it is warm.

Add capacity by adding replicas. Use tensor parallelism when a model does not fit on one GPU. Be careful with pipeline parallelism under a strict TTFT, since it adds synchronization and idle gaps between stages. Dedicated prefill and decode pools remove the interference between phases, but they must move the KV cache between machines and add another way to fail. Start with chunked prefill and measure first. [DistServe on separating the phases](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)

<div class="table-scroll" role="region" aria-label="Latency failure modes" tabindex="0">

| Failure | Response |
| --- | --- |
| GPU memory runs out | Reserve KV blocks before admission, set a hard watermark, and reject or degrade above it. |
| A long prompt slows everyone | Chunk prefill, limit prompt length, and isolate a long-context pool. |
| The GPU runtime hangs | A watchdog marks the replica unhealthy, stops new admissions, and drains it. |
| Tokenizer CPU is saturated | Add worker or gateway CPU, use a faster tokenizer, and alert on tokenization latency. |
| The queue grows without limit | Bound the queue and reject by deadline. |

</div>

## P0.2 Correct results and no duplicate rendering

One request passes through many batches: one or more for prefill, then one for each token. In the meantime the client may retry, reconnect, cancel, or time out. A GPU callback may arrive late, a slot may change owners, and a retry may move to another worker. Every result has to be matched to the attempt that asked for it.

<figure>
  <a href="/images/system-design/online-llm-inference-serving/fencing-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/fencing-en.svg" width="420" height="846" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Without protection, slot 27 passes from canceled request A to request B while A's kernel is still running, so A's late token reaches B's user and A's kernel can overwrite B's KV blocks. With protection, the slot waits for A's kernel to finish, its epoch goes from 11 to 12, and a late callback carrying epoch 11 is dropped. On the client, an event at the expected offset 17 is rendered, offset 16 is dropped as a duplicate, offset 20 triggers a resume, and any event from the older attempt 2 is dropped." /></a>
  <figcaption>Figure 4. Three checks work together. Waiting for the kernel protects memory, the epoch protects the server's output, and the offset protects what the client displays.</figcaption>
</figure>

### Slot and epoch on the server

An **epoch** is a counter attached to each slot. It goes up every time the slot is reassigned. When the scheduler launches a batch, it records an immutable identity for each row: slot 27, epoch 11, attempt 3, and the step number. When a result comes back, the runtime accepts it only if slot 27 is still at epoch 11, attempt 3 is still active, and this is the expected step. Anything else is dropped. The step check also catches a callback delivered twice for the same attempt.

The slot number alone is not enough. Suppose request A uses slot 27 and is canceled, and the slot goes to request B. If A's last result is processed after that, slot 27 now points to B, and B's user sees A's token. With an epoch, A's result carries epoch 11, slot 27 is at epoch 12, and the result is discarded. Distributed systems call this kind of number a fencing token.

### Wait for the GPU before reusing memory

The epoch protects the output. It does not protect the memory. If A's kernel is still running when B receives A's KV blocks, the kernel can overwrite B's cache, and no check on the CPU will notice. Cancellation therefore follows a fixed order:

1. Mark the request as canceled and stop publishing its output.
2. Stop scheduling new decode steps for it.
3. Wait for completion events that cover every stream and device using its buffers.
4. Free the KV blocks and increase the slot's epoch.
5. Return the slot to the free list.

Both protections are necessary. Waiting for the GPU keeps memory safe. The epoch handles a CPU callback that was queued before the slot changed hands and processed after.

### Offsets on the client

The client keeps two values, `currentAttempt` and `expectedNextOffset`, and checks every token event.

```text
if attempt_id < currentAttempt:
    drop
if attempt_id > currentAttempt:
    clear the partial answer
    currentAttempt = attempt_id
    expectedNextOffset = 0

end = output_offset + number of token_ids
if end <= expectedNextOffset:
    drop                              # already rendered
else if output_offset == expectedNextOffset:
    render, then expectedNextOffset = end
else:
    resume from expectedNextOffset    # gap or partial overlap
```

The final event carries the total token count as its offset, so the client can check that nothing is missing.

**A request ID alone cannot remove duplicates.** It says which logical request an event belongs to. It cannot tell a late GPU result from a current one, a reused slot from its previous owner, a retransmitted chunk from a new one, or attempt 2 from attempt 3. Slot epochs, attempt IDs, and output offsets cover those cases.

<div class="table-scroll" role="region" aria-label="Attribution failure modes" tabindex="0">

| Failure | Response |
| --- | --- |
| An old batch completes late | The epoch check fails and the result is discarded. |
| The client retries | The idempotency key attaches it to the same logical request. |
| The network resends an event | The client drops it by offset. |
| A cancel races with a GPU callback | One scheduler loop applies both, in order. |
| A slot is about to be reused | Reuse waits for CUDA completion and a new epoch. |
| A worker restarts | Its in-memory state is gone, so its attempts are invalid and the client retries. |

</div>

None of this needs a central service or a global lock. In each replica, a single-threaded event loop owns the slot table. Network threads, cancellation handlers, and GPU callbacks only post events to it. The gateway owners are sharded in the same way.

## P0.3 Persistence, retries, and failure semantics

The default path does not write a request to Kafka, SQL, or any durable queue. Such a write adds a network round trip to TTFT and becomes expensive at 100,000 RPS. It also buys little recovery. A durable queue does not hold the KV cache, and a database transaction cannot roll back a kernel that has launched. An explicit failure helps the client more than an exactly-once promise the system cannot keep.

### Four states after a failure

<figure>
  <a href="/images/system-design/online-llm-inference-serving/failures-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/failures-en.svg" width="420" height="948" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Four states in order. A, never accepted, is safe to retry. B, accepted but not dispatched, can be canceled or rerouted. C, dispatched with an unknown outcome, must not be rerun blindly. D, completed, returns the result. The default synchronous API reports UNKNOWN_EXECUTION, and the high-value API keeps a durable record and commits the result. For worker failures, a failure before dispatch is retried, a process crash allows a new attempt if no output was sent, and a live worker with a kernel in flight means fence and wait." /></a>
  <figcaption>Figure 5. The right action depends on how far the request got and on what is known about the worker. Only state C calls for waiting.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Four request states" tabindex="0">

| State | Example | What is safe |
| --- | --- | --- |
| A. Never accepted | The gateway fails before validation and the client gets `UNAVAILABLE`. | Retry freely. |
| B. Accepted, not dispatched | The request waits in a queue when its worker is drained. | Cancel it or route it elsewhere. Nothing has run. |
| C. Dispatched, outcome unknown | The link to the worker drops, the client times out, or a response is lost after a kernel launched. | Keep the current attempt until its fate is known. Do not start a second one. |
| D. Completed | The final event was produced. | Return the result, or a stored pointer if the endpoint keeps one. |

</div>

State C is the hard one. If the service reruns the request immediately, attempts 1 and 2 may both be running. Under greedy decoding the two answers might match, and the second run is wasted GPU time. With `temperature` above 0 they can differ, and a client that receives parts of both sees an answer that no model produced.

### Two contracts

**The default synchronous API** allows at most one active attempt per logical request. Submission is at-least-once, because a client may send the same request again. It does not promise exactly-once execution across a worker crash. When the outcome cannot be determined, it returns `UNKNOWN_EXECUTION`, and the client retries with the same `idempotency_key`. While the owner still holds the record, that retry attaches to the existing attempt.

This guarantee has a limit. If both the owner and its record are lost, the key alone cannot show whether an earlier submission ran. A caller that cannot accept that needs the second contract.

**The high-value API** sets `require_durable_execution = true`. The service writes an idempotency record and a job record, runs the job, and commits the final result durably. That costs more, adds latency, complicates recovery, and makes a very low TTFT hard to reach. Use it for paid operations that must not be charged twice, and leave ordinary chat on the default path.

### Server retry rules

<div class="table-scroll" role="region" aria-label="Server retry rules" tabindex="0">

| What the server knows | Action |
| --- | --- |
| The worker failed before dispatch | Retry on another replica within the deadline and retry budget. |
| The GPU process crashed and its device context is gone | The old kernels will normally not continue. If no output has reached the client, start a new attempt. |
| A kernel was submitted and the worker is alive, but its status is unclear | Do not rerun yet. Fence the old attempt, stop future decode steps, and wait for completion or proof that the worker or device is dead. Then decide. |
| Some output already reached the client | Resume the same attempt if its output is still buffered. Otherwise end the stream with an error and let the client start a new generation. |
| The client reads too slowly | Bound the buffer for each stream, then cancel or apply the endpoint's resume policy. |

</div>

### What an idempotency key cannot do

An idempotency key removes duplicate submissions. It cannot tell you whether a kernel ran, make sampling repeatable, prove that the client received the output, or restore memory lost in a crash or a region failover. A fixed `seed` helps debugging, but small numerical differences between batches or hardware can still change the output, so recovery should not depend on it.

### Cancel when the client leaves

For ordinary streaming chat, a disconnect should cancel the request promptly. Nobody is reading the output, and the sequence still holds KV memory and takes a share of every iteration. An endpoint that offers resume can keep the request for a short grace period. Only a durable job should run to completion without a client.

Strict idempotency is enabled per tenant or endpoint and sharded by tenant and key. Results, usage, and audit records go through an asynchronous pipeline. A failure in any of those stores leaves the default path working.

## P0.4 Overload and admission control

A full GPU leaves two choices: queue the request or reject it. An online service should usually reject. In a queue without a limit, TTFT climbs until clients time out and retry, the retries add load, and the whole pool slows down.

<figure>
  <a href="/images/system-design/online-llm-inference-serving/admission-en.svg" title="Open full-size diagram"><img src="/images/system-design/online-llm-inference-serving/admission-en.svg" width="420" height="1064" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Two requests count as one each, but one costs 20 tokens and the other 24,000. Admission has three layers: tenant token quota at the edge, estimated KV blocks and time at the router, and an exact check at the replica. A replica admits a request only if its KV reservation stays below the watermark and it can meet the deadline, and otherwise returns 429 or 503. Under pressure, best-effort work is shed first and critical work last. Beside the core path are the P1 rollout with canary and drain, the P2 prefix KV cache, and the P2 durable async path with its own queue." /></a>
  <figcaption>Figure 6. Each layer checks with more exact information than the one before, and the replica decides. The P1 and P2 features sit beside this path and share its memory and token budgets where they use the same GPUs.</figcaption>
</figure>

### Two signals that mislead

**Request count.** One request may have 10 input tokens and 10 output tokens. Another may have 20,000 and 4,000. They count the same against a request limit, and their costs differ by orders of magnitude. Limit and bill by input tokens, expected output tokens, KV blocks, and active decode time.

**GPU utilization.** The common utilization metric reports how much of the time at least one kernel was running, so it can sit near 100% while the hardware is mostly waiting for memory. A high number does not mean the replica is healthy, because long prompts may already have filled its KV memory and pushed up tail latency. A low number does not mean there is room, because KV memory, the queue, or the tokenizer may be the limit. [NVIDIA's definition of GPU utilization](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

Watch KV block usage, active sequences, decode tokens per second, queue delay, TTFT, ITL, HBM usage, GPU errors, and tokenizer latency.

### Admission in layers

1. **At the edge**, the gateway applies each tenant's rate, token quota, and output limit.
2. **At the router**, groups without enough estimated KV blocks or time are skipped.
3. **At the replica**, the scheduler makes the final decision with exact numbers. It checks free KV blocks, including the output reservation, estimated prefill time, decode backlog, tenant quota, and deadline.

The deadline check is a simple comparison:

```text
if now + expected_wait + expected_prefill > first_token_deadline:
    reject with RESOURCE_EXHAUSTED or UNAVAILABLE   # HTTP 429 or 503
```

Here `first_token_deadline` is the earlier of the request deadline and the end of its TTFT budget. Rejecting before the stream opens is cheap for both sides. The client backs off with jitter and stays within a retry budget.

Reserving KV blocks for the full output limit makes admission predictable, but it ties up memory for requests that stop early. Reserving less fits more requests and needs a defined policy for a sequence that cannot grow, such as preempting it and recomputing its cache later. Start with full reservations and a watermark.

### Priorities without starvation

Requests can be `critical`, `premium`, `standard`, or `best-effort`. A plain priority queue would let a steady flow of premium work starve everything below it. Use weighted fair queuing or deficit round robin measured in tokens, with a token bucket, a KV budget, and an active sequence limit for each tenant. Under pressure, shed `best-effort` first, then lower output limits or send long prompts to a separate pool.

<div class="table-scroll" role="region" aria-label="Overload failure modes" tabindex="0">

| Failure | Response |
| --- | --- |
| Traffic burst | Edge rate limits, local admission, and warm spare capacity. |
| Retry storm | Fast rejection, client backoff, and idempotency keys. |
| Long contexts fill the GPU | A long-context pool, a hard token cap, and chunked prefill. |
| One tenant takes everything | Tenant quotas and weighted fairness. |
| Router metrics are stale | The router makes a coarse choice and the worker can still refuse. |

</div>

## P1.1 Models, versions, and rollouts

Every request is pinned at admission to a model ID, model revision, tokenizer revision, adapter version, and runtime config hash. A generation must never take its first 20 tokens from one revision and the next 20 from another. Retries of the same logical request keep the pinned set.

A rollout runs in this order:

1. The control plane publishes the new revision.
2. Workers download the weights, load them, and run warm-up requests or graph compilation.
3. A readiness check passes, and only then does the router see the replica.
4. A canary receives a small share of traffic. Compare quality, TTFT, ITL, and capacity with the old revision under similar load.
5. The share grows in steps, and rollback means routing back to the old revision.
6. Old replicas drain. They unload after their active streams finish or are explicitly ended.

<div class="table-scroll" role="region" aria-label="Rollout failure modes" tabindex="0">

| Failure | Response |
| --- | --- |
| A cold replica gets traffic | Readiness fails, so the router never lists it. |
| The new model is worse | The canary catches it and traffic returns to the old revision. |
| The old revision is unloaded early | Draining waits for active sequences. |
| Tokenizer and model do not match | Release both as one versioned pair. |
| Adapters are mixed up | Include the adapter revision in the pool or cache key. |

</div>

## P1.2 Tenant fairness and isolation

Fairness by request count favors whoever sends the largest requests. Measure each tenant's share by prompt tokens, generated tokens, KV reservation, and active decode time. Each tenant gets limits on RPS, prompt tokens per second, generated tokens per second, active sequences, and KV blocks, plus a priority weight and a burst allowance.

When high-priority work arrives at a full replica, preempt requests that have not been dispatched yet. An active decode sequence already holds a large KV cache, and stopping it usually means computing that cache again later. Preempt active work only when the gain is worth that cost.

## P1.3 Resume and observability

### Short disconnects

The simplest behavior is to cancel on disconnect and let the client retry. For a better experience, the server keeps recent output in a ring buffer for a short time, such as a few tens of seconds.

A reconnecting client sends its `request_id`, `attempt_id`, and last offset. The server checks it against the original tenant, request, and attempt, replays the original events from that position, and then switches to live output without leaving a gap. If the buffer has expired, the server returns `REPLAY_UNAVAILABLE`. Browser `EventSource` sends `Last-Event-ID` when it reconnects, while a client that streams a POST with Fetch has to send the offset itself. [HTML standard for server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

This does not make the request durable. If the worker crashes and the buffer is lost with it, the stream fails.

### Finding the slow stage

Write one summary for each request, asynchronously:

```text
request_id, logical_request_id, attempt_id, tenant, model_revision
prompt_tokens, max_new_tokens, kv_blocks, worker_id, gpu_group_id
queue_ms, tokenize_ms, prefill_ms, ttft_ms, decode_ms, itl_distribution
finish_reason, error_code
```

Never log each token synchronously. Aggregate token metrics, sample detailed traces, and collect GPU metrics separately.

<div class="table-scroll" role="region" aria-label="Signals and what they point to" tabindex="0">

| Signal | What a change points to |
| --- | --- |
| TTFT up, queue delay up | Not enough capacity, or admission is too loose |
| TTFT up, queue delay flat | Longer prompts, a slower tokenizer, or a cold replica |
| ITL or TPOT up | Too many active sequences, or prefill chunks that are too large |
| KV cache utilization near its watermark | Longer contexts, or canceled slots that are not being released |
| Queue depth and queue age up | The router is using stale data, or a replica is stuck |
| Preemption and abort rate up | KV reservations are too small, or clients are timing out |
| Rejection rate up | Offered load is above the token budget, or one tenant is bursting |

</div>

## P2.1 Durable async inference

Images, video, very long generations, batch jobs, and regulated records need a different product path. The client submits a job, gets a job ID, and collects the result later.

1. The API stores the job, its idempotency key, and an outbox row in one transaction, then acknowledges it.
2. A relay moves the outbox row to a durable queue. A crash between the commit and the publish loses nothing.
3. A worker takes the job under a fenced lease and writes its output to its own staging object.
4. A compare-and-set on the job record publishes the pointer to that object. The first valid attempt wins.

Queue delivery and GPU execution can both happen more than once. Readers follow only the committed pointer, so they see exactly one result. If charging must happen once per job, record it in an idempotent ledger. A restarted worker may have to generate everything again, because the job record saves the input and not the GPU state.

This is the right place for Kafka, retries, and long queues. Measure its latency separately from the streaming service.

## P2.2 Prefix KV cache

When many requests begin with the same system prompt, the KV blocks for that prefix can be computed once and shared. This saves prefill work and shortens TTFT. The cache key has to include everything that affects the blocks and everyone allowed to use them:

```text
model revision, tokenizer revision, adapter revision
quantization and runtime config
normalized input token IDs
position and RoPE config
tenant visibility scope
```

A missing field can return the wrong tensors, or reveal one tenant's prompt to another through a cache hit or a faster response. Keep private prompts within their tenant by default. Shared blocks also need reference counts and a place in the memory budget, or the cache will fill the HBM that active requests need.

Build ordinary paged KV management first. Add prefix caching for popular public prefixes once measured hit rates justify it. A response cache is simpler and suits deterministic work such as repeated embedding requests. [vLLM prefix caching design](https://docs.vllm.ai/en/latest/design/prefix_caching/)

## P2.3 More than one region

Each region runs its own gateways, routers, and GPU pools. Global routing sends new requests to a healthy region with enough capacity. A stream that was running in a failed region ends with an error, because its KV cache and output buffer are gone.

Keep idempotency records regional by default. If a key must stay unique across regions, the strict endpoint pays for a cross-region write. Reserve failover capacity ahead of time, because loading and warming new replicas takes too long once a region has already failed.

## Trade-offs

The system separates a low-latency synchronous path from a durable asynchronous one. Most of its choices follow from that split.

<div class="table-scroll" role="region" aria-label="Design trade-offs" tabindex="0">

| Decision | What it gives | What it costs |
| --- | --- | --- |
| No Kafka before the GPU | No extra hop, consumer polling, or rebalancing, and a clear rejection under load | Queued work is lost in a crash and the client must retry |
| No request persistence by default | Lower TTFT and no database limit at 100,000 RPS | A worker crash loses the stream |
| Local scheduling with a coarse global router | Exact control of slots and KV blocks at every iteration | Placement is not globally optimal, and a worker may refuse a routed request |
| Decode first, chunked prefill | Steady ITL for active streams | Long prompts take longer to reach their first token |
| Full KV reservation | Predictable admission and no eviction during a stream | Memory sits idle when outputs stop early |
| Early rejection | Accepted requests meet their targets | Some users see an error during a burst |
| Fence and wait when the outcome is unknown | No competing attempts and no mixed answers | Slower recovery, and sometimes an explicit `UNKNOWN_EXECUTION` |
| Separate durable endpoint | Recoverable, auditable results | A second system to run, with higher latency and cost |

</div>

## Choices to avoid

- **Kafka or SQS on the synchronous path.** They suit replayable, throughput-first work. They cannot save a KV cache or resume a kernel.
- **A synchronous database write for every request.** It raises TTFT and does little for recovery.
- **Admission by request count.** Use tokens and KV blocks.
- **GPU utilization as the only health signal.** Read it next to KV usage, queue delay, TTFT, and ITL.
- **Static batching.** Short requests wait for long ones and slots sit idle.
- **String request IDs on the GPU.** Keep them on the CPU and pass slot indexes.
- **Reusing a slot before its kernels complete.** An old kernel can write into the new owner's memory.
- **Rerunning a dispatched request because the client timed out.** The first attempt may still be running.
- **Removing duplicates by request ID alone.** Use the attempt, the epoch, and the offset.
- **Changing the GPU or model revision in the middle of a decode.** The KV cache is tied to both.
- **Persisting or logging every token synchronously.** Summarize and sample.
- **Treating "the user sees one answer" as "the GPU ran once".** The service can enforce the first. It cannot prove the second.

## Tests before launch

Run three tests against a real replica. First, replay peak traffic with long prompts mixed into short streams, and check TTFT and ITL together with the rejection rate. Second, cancel a request while its GPU work is in flight, reuse the slot, and then deliver the old callback. The new owner's stream must not change. Third, disconnect a client between events and in the middle of one. After it reconnects, it should hold one ordered answer or a clear error.

## Further reading

- [Orca: A Distributed Serving System for Transformer-Based Generative Models](https://www.usenix.org/conference/osdi22/presentation/yu), on iteration-level scheduling.
- [Efficient Memory Management for Large Language Model Serving with PagedAttention](https://arxiv.org/abs/2309.06180), on paged KV memory.
- [Sarathi-Serve](https://www.usenix.org/conference/osdi24/presentation/agrawal), on chunked prefill and the balance between throughput and latency.
- [DistServe](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin), on running prefill and decode in separate pools.
- [CUDA asynchronous execution](https://docs.nvidia.com/cuda/cuda-programming-guide/02-basics/asynchronous-execution.html), on streams and events.
