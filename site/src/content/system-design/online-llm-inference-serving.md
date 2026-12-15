---
title: "Design a Low Latency LLM Inference Serving System"
description: "Size an online generation fleet by tokens and KV memory, batch work inside each GPU replica, and keep streamed output correct through retries, cancellations, and failures."
socialTitle: "Online LLM Inference Serving"
socialDescription: "Token capacity, continuous batching, and safe streaming at 100,000 requests per second."
date: 2026-12-15T19:07:50Z
topic: "AI Platforms & Security"
level: [senior, staff, principal]
tags: [system-design, llm, inference, streaming, gpu, reliability]
draft: false
---

A user starts a short generation while the same GPU replica is reading a much longer prompt. Their first token has a deadline. Other users already receiving tokens also expect their streams to keep moving. If the worker crashes after part of an answer is visible, the client needs to know whether it can recover that stream or must start a new generation. Serving a trained model at scale means solving both problems with the same hardware and request lifetimes.

Give each request an owner for its stream and place its generation on a warm GPU replica. Let the replica admit work against local memory and time budgets, then rebuild the batch each iteration. Give asynchronous jobs a separate durable submission and result contract.

## 1. Define the workload and the latency target

Assume an online large language model (LLM) that produces text tokens on graphics processing units (GPUs). The client can request a stream or wait for the full result. Training, conversation history, and tool execution belong to other services. An inference request pins a model, tokenizer, adapter, and the settings used to generate tokens for the lifetime of an attempt. A retry belonging to the same logical request reuses that pinned configuration.

Treat **100,000 requests per second** as offered peak load. For the sizing exercise, assume the fleet must serve all of it for a sustained interval within the modeled traffic mix. A backlog of 100,000 requests instead calls for a volume and drain time calculation. The following targets are design assumptions. Benchmark them with realistic prompt lengths, output limits, arrival bursts, and a specified hardware and model setup.

<div class="table-scroll" role="region" aria-label="Inference serving latency targets" tabindex="0">

| Signal | Example target and measurement |
| --- | --- |
| Time to first token (TTFT) | P95 below 150 ms and P99 below 300 ms, from request start to the first generated token received by the client |
| Intertoken latency (ITL) | P99 below 50 ms between consecutive tokens on streaming responses |
| End to end completion | Measure by output length and include the final delivery event |
| Gateway overhead | P99 below 5 ms for the gateway's own work |
| Admission | Record accepted requests, completed requests within the targets, and rejections separately |

</div>

If the transport groups tokens into frames, measure generation cadence at the worker and delivery gaps at the client. When reporting percentiles, state how samples are weighted. Counting every gap gives long streams more weight. Track the success and rejection rates alongside latency so shedding work cannot make a failed capacity test look healthy.

## 2. Size the fleet by token work and resident memory

Assume an average of 500 input tokens and 150 generated tokens. An input at the 95th percentile has 2,000 tokens, and the product caps new output at 512 tokens per request. At the modeled peak, the service processes **50 million prompt tokens per second** and produces **15 million output tokens per second**.

Suppose separate illustrative benchmarks show a replica group can prefill 10,000 prompt tokens per second or decode 2,000 generated tokens per second when each phase is tested alone. Dividing the demand by these rates gives 5,000 groups for prefill and 7,500 for decode. These are phase specific lower bounds for this example. Both workloads compete for time and memory when combined. If a mixed workload test instead sustains 10 requests per second per group within the latency and rejection targets, the corresponding baseline is **10,000 groups**. Adding 30% above that baseline gives 13,000 groups before any additional regional failover requirement. Multiply by the number of GPUs per group to get the device count. Treat these rates as inputs for the sizing exercise.

GPU memory imposes another limit. The attention key and value (KV) cache stores previously computed tensors. For a decoder with uniform attention dimensions and full context, estimate the logical cache size from the dimensions of one token.

```text
bytes_per_token = 2 × layers × KV_heads × head_dimension × bytes_per_element
                = 2 × 32 × 8 × 128 × 2
                = 131,072 bytes = 128 KiB
```

The first factor of two counts the keys and values. Reserving space for a 2,000 token prompt and up to 512 generated tokens costs about **314 MiB** before allocator overhead. A single device with 50 GiB available for that cache can fit at most 163 such reservations under these assumptions, before page rounding and watermarks. In a group, compute the requirement on each device from its actual sharding or replication scheme. One device can run out of space before the group total looks full.

Little's law gives a separate concurrency estimate. At 100,000 requests per second and an average stream lifetime of three seconds in steady state, expect about **300,000 live streams**. That includes time outside the GPU. Size connections, buffers, and request metadata separately from the number of active decode sequences. Saving even 1 kB of output from every request for a full day at that rate would generate 8.64 TB before replication or indexes. Actual daily storage depends on the traffic curve and retention policy.

## 3. Route to a warm replica and admit work locally

```mermaid
flowchart TB
    C["Client"] <-->|"Generate and stream"| G["Gateway"]
    G <-->|"Route and relay"| O["Request owner shard"]
    O -->|"Choose a ready replica"| R["Model router"]
    O <-->|"Admit and stream"| W["Replica host and scheduler"]
    W <-->|"Batches and completions"| P["GPU group with KV cache"]
    M["Model control plane"] -.->|"Readiness and revisions"| R
    M -.->|"Load and drain"| W
```

*Figure 1. The router chooses a candidate. The replica owns admission and scheduling, and the request owner authorizes output to the client.*

The gateway authenticates the tenant, caps input bytes and requested output, applies an initial quota, and passes along the deadline. The request owner serializes decisions for each request, such as which attempt holds the right to publish. Shard owners by tenant and logical request, or by tenant and idempotency key when the client supplies one. A gateway can forward to the same owner after reconnecting.

The router chooses from groups ready for the pinned model revision. It can compare estimates of waiting time, prompt work, active decode load, and free KV blocks among eligible replicas. Advertisements can lag behind demand. The chosen replica tokenizes the prompt or validates pretokenized input, then checks its current budgets before accepting. It has the final say. A request stays with that group while its KV blocks are local. Moving it requires state transfer or reconstructing context, as well as coordinating which worker can publish.

Bound the local queue by workload and time. A request whose estimated wait plus prefill already exceeds its remaining first token budget should fail admission. Reserve KV blocks or enforce conservative incremental growth with a defined failure policy if the sequence cannot grow. A full reservation makes admission predictable but ties up capacity for requests that stop early. Keep per tenant limits on prompt tokens, generated tokens, active sequences, and KV blocks. Use weighted fairness and leave a budget for new prefill work while protecting decode cadence. Return a rate limit or temporary capacity error before the stream is established, and ask clients to back off with jitter and a retry budget.

The control plane registers versions, distributes weights, warms replacements, and advertises readiness. Expand a canary only after comparing quality, capacity, TTFT, and ITL under equivalent load. Pin requests to their selected model and adapter. Drain the old group until its active streams complete or are explicitly terminated before unloading it.

## 4. Build a new batch every iteration

**Prefill** processes the prompt tokens, writes their keys and values for each attention layer, and produces logits that can be used to sample the first output token. **Decode** consumes the latest sampled token, appends that token's keys and values, and computes logits for the next output. Tokens in one sequence depend on earlier ones. Several sequences can advance in parallel during the same iteration. Prefill often benefits from parallel arithmetic across many input tokens. Decode repeatedly reads model weights and the resident context, so memory bandwidth can limit it long before arithmetic units are saturated.

```mermaid
flowchart LR
    subgraph I1["Iteration 1"]
        A1["A decodes"]
        B1["B decodes and finishes"]
    end
    subgraph I2["Iteration 2"]
        A2["A decodes"]
        C2["C prefills"]
    end
    subgraph I3["Iteration 3"]
        A3["A decodes"]
        C3["C decodes"]
    end
    A1 --> A2 --> A3
    B1 -.->|"Capacity becomes available"| C2
    C2 --> C3
```

*Figure 2. B leaves once it finishes. C can use the released capacity while A continues generating. Iteration lengths depend on how many tokens each step processes.*

In a fixed group of requests, short generations can finish while the longest keeps the next group waiting. Continuous batching lets the scheduler remove completed sequences and fill capacity between iterations. Each iteration has a token budget and an estimate of its execution time. Give ongoing decode enough capacity to meet its delivery target. Split long prompts into prefill chunks and allow them to advance within the budget. Excessively large chunks delay decode, and overly small chunks can stretch prefill and add overhead. [Orca on iteration scheduling](https://www.usenix.org/conference/osdi22/presentation/yu) · [Sarathi Serve on chunked prefill](https://www.usenix.org/conference/osdi24/presentation/agrawal)

A paged KV allocator gives a sequence a logical list of blocks and maps those blocks to physical locations. A sequence can grow without reserving one contiguous range for its full context. Pages still have allocation granularity, and shared prefix blocks need reference tracking. For a first deployment, use the local allocator and benchmark saturation before separating the two phases. Dedicated prefill and decode pools can reduce interference, but the transfer of KV state adds latency, bandwidth demand, and a new failure boundary. [PagedAttention paper](https://arxiv.org/abs/2309.06180) · [DistServe on separating the phases](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)

## 5. Protect the output and the GPU resources separately

The host runtime maps a logical request and attempt to a compact slot. At each launch, it captures a mapping from batch row to `(slot, epoch, attempt, step)`. The GPU receives tensors, positions, sequence lengths, and KV block tables. The host keeps the external request identifier as batch rows change between iterations. The host uses the captured mapping to interpret returned rows. It checks the current slot epoch, active attempt, and expected step before accepting a completion. The step check also covers a duplicate callback for the same attempt. The request owner checks that the attempt still has publishing authority before it assigns a stream offset and hands the frame to transport.

Cancellation revokes publishing permission and stops new iterations. Already submitted kernels can still access cache or output memory. Keep those resources until all relevant device work and transfers have completed. On NVIDIA GPUs that can involve CUDA events, with dependencies covering all streams and devices that use the buffers. Once the memory is safe, free it and increment the slot epoch before reuse. A late host callback can still arrive after reuse, so keep the immutable launch identity for validation. [CUDA asynchronous execution and events](https://docs.nvidia.com/cuda/cuda-programming-guide/02-basics/asynchronous-execution.html)

```mermaid
sequenceDiagram
    participant H as Host scheduler
    participant D as GPU
    participant Q as Host callback queue
    H->>D: Launch work for slot 7, epoch 10
    Note over H: Cancel A and stop new work
    D-->>Q: Result available for epoch 10
    D-->>H: Completion barrier reached
    Note over H: Release memory and assign epoch 11 to B
    Q-->>H: Delayed callback from epoch 10
    Note over H: Discard the stale output
```

*Figure 3. Resource reuse follows device completion. A separate identity check rejects notifications from the previous slot owner.*

## 6. Make retries and replay part of the API

Offer a server streaming remote procedure call (gRPC) for internal clients and HTTP with server sent events (SSE) framing for web clients. A generate call carries the input, requested model, decoding settings, output cap, deadline, and optional idempotency key. The service returns a request identifier and the attempt and revision it authorized. Once a stream has started, provide a terminal finish or error event if the connection still works. A disconnected client that never saw a terminal event has an uncertain outcome.

Here is an example token event.

```json
{"request_id":"req_a","attempt":3,"offset":17,"token_count":2,"text_delta":" the answer"}
```

The offset is a zero based position in generated tokens. In this example the frame covers positions 17 and 18, and the next expected offset is 19. An incremental text decoder can hold incomplete characters across token boundaries, so text byte length is unsuitable for that cursor. An authenticated client tracks the authorized attempt and its next expected offset. It appends a frame only at that offset, ignores ranges already received, and resumes on a gap or partial overlap. A finish event carries the final offset so the client can check that it received the full output.

```mermaid
flowchart TB
    A["Receive frame for current attempt"] --> B{"Compare with next offset"}
    B -->|"Starts at cursor"| C["Append once and advance cursor"]
    B -->|"Entire range already seen"| D["Drop duplicate"]
    B -->|"Gap or partial overlap"| E["Resume at last verified boundary"]
    E --> F{"Owner still has the frames?"}
    F -->|"Yes"| G["Replay original frames"]
    F -->|"No"| H["Return replay unavailable"]
```

*Figure 4. The cursor tracks output positions so a retransmission can be recognized even when frames contain several tokens.*

By default, cancel on disconnect to free capacity. An endpoint that offers resume keeps a bounded grace window and an output ring buffer at the owner. Replay uses original frame boundaries and the same attempt. Serialize the handoff from replay to live output so nothing falls between them. Authenticate resumes against the tenant, request, and attempt. A missing owner, expired buffer, or evicted cursor yields an explicit outcome such as `REPLAY_UNAVAILABLE`. Browser `EventSource` can send `Last-Event-ID` when reconnecting to an event endpoint. Clients that stream a POST with Fetch can send a resume cursor explicitly. In either case the service supplies replay from its own retained state. [HTML standard for server sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

An owner can keep a bounded record keyed by `(tenant, idempotency_key)`, with a normalized payload fingerprint, logical request ID, pinned revision, current attempt, and expiration. A duplicate with the same fingerprint attaches to the existing result or progress within that scope. A different payload with the same key is a conflict. Limit the guarantee to the designated owner incarnation and retention window. When the client can present an earlier request handle, use it to route back to that owner or report a lost request. If ownership and the record were both lost, a bare key cannot establish whether an earlier submission ran. Use the durable job path for guarantees that survive that loss.

<div class="table-scroll" role="region" aria-label="Inference retry and failure semantics" tabindex="0">

| Observed state | Decision |
| --- | --- |
| Confirmed rejection or confirmed failure before dispatch | Retry within deadline and quota, or choose another ready replica |
| Dispatched with uncertain outcome | Keep the existing attempt authoritative while resolving status. If its outcome remains unknown, report `UNKNOWN_EXECUTION` when the protocol can respond |
| Confirmed worker stop before any output was passed to transport | The owner can fence the old attempt and authorize a replacement if time remains |
| Any output already passed to transport | Resume the same attempt if retained state permits, or terminate the incomplete stream and start a distinct generation at the client's request |
| GPU stalls or reports an allocation error | Remove the affected group from admission, drain or reset it, and isolate the failed streams |
| Client reads too slowly | Apply a bounded per stream buffer, then cancel or switch to the endpoint's explicit resume policy |

</div>

A lost acknowledgment is compatible with a kernel already running. One authorized publisher per request is enforceable at the owner. Device execution can still occur after an attempt loses permission to publish. Treat a disconnect and an explicit confirmation that execution stopped as different events. A reproducible seed can be useful for debugging, but the recovery contract relies on attempt fencing and retained output.

## 7. Offer durable jobs and measure where the time goes

Keep ordinary streaming admission in memory and emit usage summaries asynchronously. If a product requires retrieval after the client has gone away, accept a job on a separate endpoint and acknowledge it after persisting the job and idempotency key. Use an outbox or equivalent handoff so a committed job can reach the queue even if the process crashes between the write and publication.

```mermaid
flowchart LR
    A["Submit durable job"] --> B["Job record and outbox"]
    B --> Q["Durable queue"]
    Q --> W["Worker with fenced attempt"]
    W --> S["Staged result object"]
    S --> F["Atomic publish of result pointer"]
```

*Figure 5. Delivery can retry. The winning attempt commits one visible result pointer.*

Workers can retry from the pinned input and model. Give each attempt a fenced lease and write its result to its own staging location. Commit the pointer with a compare and set against the current job generation and unfinished state. Serve only the committed pointer and collect abandoned objects later. Use a separate idempotent ledger mechanism if charging must be applied once per job. The durable job record gives recovery a place to start, while a restarted worker may still need to regenerate. Measure durable admission and time to committed result separately from online stream latency.

For operations, trace intake, tokenization, owner routing, queue wait, prefill, decode, serialization, and network delivery. Track time to first token and delivery gaps by model and context length, plus queue age, KV block pressure, pending device work, lost attempts, and reasons for rejection. Prefer aggregate token metrics and sampled trace details over logging every token. Scale warm groups against forecasted prompt and decode volume, KV usage, and readiness delay. Protect short requests by isolating expensive context classes when benchmarks show interference.

Prefix reuse can save prefill work when prompts have common beginnings. Key shared blocks by the model, tokenizer, adapter, relevant runtime settings, tokens and positions, and the authorized sharing scope. Account for those blocks in the memory budget and default private data to tenant isolation. Use a regional recovery contract for streams. A new region can serve new requests, while resuming a running generation requires access to its output and state or a separately designed recovery mechanism. [vLLM prefix cache design](https://docs.vllm.ai/en/latest/design/prefix_caching/)

In a design review, run three tests before calling the service ready. Replay peak traffic with long prompts mixed into short streams. Cancel a request while its GPU work is in flight and deliver its host callback after slot reuse. Disconnect both between frames and in the middle of a frame and verify that replay or explicit failure leaves the client with one ordered prefix.
