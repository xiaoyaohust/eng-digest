---
title: "LLM Inference Serving 系统设计：GPU 调度、KV Cache 与安全重试"
description: "设计一个每秒 100,000 个请求的流式 LLM 推理服务。按 token 和 KV 显存估算容量，在 GPU 副本内做批处理，并在取消、重试和崩溃时保证输出正确。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/online-llm-inference-serving.zh-CN.png"
  alt: "LLM Inference Serving 系统设计。请求经 Gateway 和 Model-Aware Router 到达 GPU 副本，副本在本地做批处理，并把 token 流式返回。"
  width: 1200
  height: 630
---

一位用户提交了一个很短的生成请求，同一张 GPU 正在读另一位用户的超长 prompt。前者的首 token 有时限，已经在接收文字的用户也希望输出不要停顿。如果 worker 在回答到一半时崩溃，客户端还得知道能不能接着收，还是要重新开始。Inference serving 系统要在同一批硬件上处理好所有这些事。

本文设计一个在线服务，在大语言模型（LLM）生成 token 的同时把它们流式返回。文本生成比分类、embedding 和 rerank 更难做，后几种通常跑一遍模型就结束。一次生成包含处理 prompt 的阶段、逐 token 输出的阶段、一份在 GPU 显存里不断变大的缓存，以及一条要保持几秒的输出流。

峰值负载是持续的**每秒 100,000 个请求（100k RPS）**。如果是一次性积压了 100,000 个请求，那是另一个问题，要按总工作量和允许的清空时间来估算。

## 一张图看懂设计

这个服务不会把请求放进 Kafka 再让 GPU 消费。它把每个请求直接送到已经加载好模型的 GPU 副本，由副本内部的 scheduler 在每轮迭代决定接下来跑什么，一轮只有几毫秒到几十毫秒。热路径只有四段：Gateway、Model-Aware Router、GPU Serving Worker 和 Streaming Response。

<figure>
  <a href="/images/system-design/online-llm-inference-serving/architecture-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/architecture-zh.svg" width="420" height="854" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="热路径从客户端到 Inference Gateway，再到 Model Router / Admission 和 GPU Serving Replica。副本内有 Tokenizer、Local Scheduler、Continuous Batching 和 Paged KV Cache。token 经 Gateway 流式返回客户端。热路径上没有 Kafka，也没有每请求的数据库写入。边界之下，Control Plane 发布模型和就绪状态，可选的 Idempotency KV / Result Store 只服务需要它的接口。" /></a>
  <figcaption>图 1. 每个请求都走实线路径，token 沿右侧返回。虚线路径只负责模型发布和可选记录，那里出问题不会中断普通的流式请求。</figcaption>
</figure>

后面的内容都围绕三个决定展开。

- **不为每个请求写数据库**。在途请求的状态只放在内存里。写一行记录会增加每个请求的延迟，也救不回生成到一半的结果，因为运行状态在 GPU 显存里。
- **GPU 看不到 request ID**。它只处理 token tensor、KV block table 和很小的整数 slot index。每个 slot 对应哪个 `request_id`，由 worker 的 CPU 侧维护。
- **不承诺 exactly-once 的 GPU 执行**。工作提交到 GPU 之后，进程或网络故障可能让执行结果无从得知。服务只承诺自己能保证的事：同一个逻辑请求同一时刻只有一个有效 attempt，旧 batch 的迟到结果会被丢弃，客户端不会重复显示 token。结果不确定时，服务会明确报错，或返回 `UNKNOWN_EXECUTION`，不会盲目重跑。

## 需求与边界

Inference 请求使用的是已经训练好、参数固定的模型。训练、会话历史和工具调用由其他服务负责。

<div class="table-scroll" role="region" aria-label="功能范围" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0.1 低延迟流式 inference | 尽快返回首 token，然后持续发送，直到生成完成、失败、超时或取消。多个请求共用 GPU 时，tail latency 保持稳定。 |
| P0.2 结果归属正确 | 不把一个请求的输出发给另一个请求，也不重复渲染同一个 token，batch 迟到或输出流重连时也一样。 |
| P0.3 明确的故障语义 | 说清楚崩溃、超时、取消、断线和客户端重试时会发生什么，以及哪些内容会持久化。 |
| P0.4 过载保护 | 在 100k RPS 下按真实成本准入，尽早拒绝多余的请求，并隔离异常的 GPU。 |
| P1.1 多模型与版本发布 | 支持多个模型、版本、adapter 和量化方式，具备 canary、预热和回滚能力。 |
| P1.2 租户公平性 | 按 token 和 KV 显存设置优先级与配额，避免一个租户的长 prompt 拖慢所有人。 |
| P1.3 Resume 与可观测性 | 短暂断线后客户端可以接着收，并且能看出请求慢在哪个阶段。 |
| P2.1 Durable async inference | 接收耗时长或成本高的任务，客户端断线后结果仍要保留。 |
| P2.2 Prefix KV cache 与 response cache | 复用相同的 system prompt、文档前缀或 embedding 请求的计算。 |
| P2.3 多区域容灾 | 支持跨区域 failover，幂等按区域管理，流量在全局调度。 |
| P3 后续扩展 | Speculative decoding、prefill 与 decode 分池、spot GPU、CUDA graph 编译、高级抢占、预测式扩缩容、跨副本共享前缀，以及在 H100、B200 和 MIG 池之间做放置。 |

</div>

### 服务目标

<div class="table-scroll" role="region" aria-label="延迟目标" tabindex="0">

| 指标 | 目标与测量方式 |
| --- | --- |
| Time to first token（TTFT） | P95 低于 150 ms，P99 低于 300 ms，从请求开始算到客户端收到首 token |
| Inter-token latency（ITL） | 相邻 token 的间隔，P99 低于 50 ms |
| Gateway 开销 | Gateway 自身处理耗时的 P99 低于 5 ms |
| GPU 排队时间 | 严格设上限，并对照每个请求的 deadline 检查 |
| 端到端延迟（E2E） | 按输出长度分组统计，不设统一目标 |
| 准入拒绝率 | 和延迟一起报告，避免靠丢弃请求让失败的压测显得正常 |

</div>

E2E 延迟没有统一目标，因为生成 20 个 token 和 2,000 个 token 的耗时不可能一样。TPOT（time per output token）是一个请求内各个间隔的平均值。ITL 看的是每一个间隔，所以能发现被平均值掩盖的停顿。

这些数字是设计假设。请在计划使用的硬件和模型上，用真实的 prompt 长度、输出上限和突发流量来压测。如果传输层把几个 token 合成一帧，就分别测量 worker 的生成节奏和客户端的接收间隔。

<div class="table-scroll" role="region" aria-label="其他非功能需求" tabindex="0">

| 属性 | 要求 |
| --- | --- |
| 可用性 | 坏掉一张 GPU 或一个 worker，不能拖垮整个 pool。 |
| 正确性 | 不串请求，不重复渲染，不悄悄切换模型版本。 |
| 一致性 | 单个请求的生命周期内强一致，模型版本配置强一致，容量指标最终一致。 |
| 可扩展性 | 按模型池、GPU 副本和区域横向扩展。 |
| 隔离 | 按租户限制配额、prompt 长度、输出长度和并发。 |
| 安全 | 租户隔离，prompt 默认不落盘，日志脱敏。 |
| 成本 | GPU 是主要成本，预留过多和排队过长都会浪费钱。 |
| 可观测性 | 能分别看到 Gateway、tokenizer、排队、prefill 和 decode 的耗时，以及 KV cache 的压力。 |

</div>

## GPU 如何运行大语言模型

调度方式、容量规划和重试规则，都取决于文本生成在 GPU 上的执行过程。

### Prefill 读 prompt，Decode 写答案

**Prefill** 处理整个 prompt。这些 token 事先都已知，GPU 可以并行计算其中几百个。Prefill 会为 prompt 填好 KV cache，并产出第一个输出 token。它的瓶颈通常在算力，也就是 compute-bound，TTFT 有很大一部分花在这里。

**Decode** 逐个 token 生成答案的其余部分。第 3 个 token 依赖第 2 个，第 2 个依赖第 1 个，所以单个序列无法跳步。每一步都要读取全部模型权重和这个序列已有的缓存，却只为一个新 token 做少量计算。从 GPU 显存搬运这些数据比计算更慢，因此 decode 通常是 memory-bandwidth-bound，瓶颈在显存带宽。把多个序列合成一个 batch 有帮助，因为它们可以共用一次权重读取。

<div class="table-scroll" role="region" aria-label="Prefill 与 Decode 对比" tabindex="0">

| | Prefill | Decode |
| --- | --- | --- |
| 每步工作量 | 一个或多个请求的大量 prompt token | 每个活跃序列一个新 token |
| 并行方式 | token 之间和序列之间都可并行 | 只能在序列之间并行 |
| 常见瓶颈 | GPU 算力 | 显存带宽和 KV 容量 |
| 主要影响的延迟 | TTFT | ITL 和 TPOT |
| 典型问题 | 一个长 prompt 挡住后面所有请求 | 活跃序列太多，每条流都变慢 |

</div>

所以同一组 GPU 每秒能 prefill 的 token 数，远高于能 decode 的 token 数。后面的估算假设是每秒 10,000 个 prompt token 对 2,000 个生成 token。

### KV cache 存了什么

这里的 KV cache 和 Redis 那类 key-value 存储没有关系。在每个 attention 层，模型把每个 token 转成三个向量：

- **Query（Q）** 表示当前 token 想找什么信息。
- **Key（K）** 表示一个 token 可以凭什么被匹配到。
- **Value（V）** 是匹配之后提供的内容。

当前 token 用自己的 Q 和前面每个 token 的 K 比较，再对它们的 V 加权求和。历史 token 的 K 和 V 算出来之后不再变化，所以模型把它们留在 GPU 显存里，每一步重新读取。

以 500 个 token 的 prompt 和 100 个 token 的回答为例。

<div class="table-scroll" role="region" aria-label="有无 KV cache 的计算量对比" tabindex="0">

| 输出 token | 没有 KV cache | 有 KV cache |
| --- | --- | --- |
| 第 1 个 | 处理 500 个 prompt token | 处理 500 个 prompt token，并保存它们的 K 和 V |
| 第 2 个 | 从头处理 501 个 token | 处理 1 个新 token，读取 500 条缓存 |
| 第 100 个 | 从头处理 599 个 token | 处理 1 个新 token，读取 598 条缓存 |
| 处理的 token 总数 | 54,950 | 599 |

</div>

**Q 不需要缓存**，因为它只用一次。第 10 个 token 用自己的 Q 查看截至自身位置的内容，之后再也没有谁需要这个 Q。模型处理第 100 个 token 时，需要的是第 100 个 token 的 Q，以及它之前各个 token 的 K 和 V。

KV cache 用显存换计算。每个活跃序列每多一个 token，缓存就变大一点，所以 GPU 可能算力还有富余，KV 显存却已经用完。KV 显存因此成了并发数的硬上限。

<figure>
  <a href="/images/system-design/online-llm-inference-serving/generation-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/generation-zh.svg" width="420" height="1014" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Prefill 并行处理大量 prompt token，瓶颈在算力。Decode 逐个生成 token，瓶颈在显存带宽。KV cache 保留历史 token 的 K 和 V，当前 token 的 Q 只用一次，不保留。500 个 token 的 prompt 加 100 个 token 的回答，没有缓存要处理 54,950 个 token，有缓存只要 599 个。Static batching 的 slot 要空等最长的请求结束。Continuous batching 在下一轮迭代就补上空位，并把长 prefill 切成小块。" /></a>
  <figcaption>图 2. 两个阶段的瓶颈在 GPU 的不同部位。缓存省掉重复计算，continuous batching 省掉固定批次留下的空转时间。</figcaption>
</figure>

### 用 slot 代表请求

**Slot** 是 serving runtime 给活跃序列分配的编号。它是软件里的概念，硬件上没有固定的对应物。像 `req_7f3a9d91` 这样的字符串对 GPU 没有任何用处，带着它只会浪费显存和带宽。小整数则可以直接当数组下标：

```text
sequence_length[slot_id]
kv_block_table[slot_id]
output_token[slot_id]
```

当 GPU 返回 slot 27 生成了 token 1024，CPU runtime 就查 slot 27，找到对应的请求，再把文字发到正确的输出流。

Slot 会被复用。请求 A 结束后，它的 slot 和 KV block 会分给请求 B。如果 slot 换手太早，或者只凭 slot 编号匹配结果，A 残留的输出就可能发到 B 的用户那里，也就是串台。P0.2 会说明怎样避免。

### CUDA 返回时，GPU 还没做完

CUDA 是 NVIDIA 在自家 GPU 上运行通用计算的平台。**CUDA kernel** 是在 GPU 上并行执行的一段函数。一次 decode 会启动很多个 kernel，分别做矩阵乘法、attention、normalization、sampling 和 KV cache 写入。

CPU 把 kernel 提交到一个叫 stream 的队列，通常立刻就能继续做别的事。GPU 稍后执行，同一个 stream 里按顺序进行。所以启动调用成功返回，只说明工作已经提交，不说明它是否完成。CPU 要靠 completion event 才知道结果好了。[CUDA 异步执行](https://docs.nvidia.com/cuda/cuda-programming-guide/02-basics/asynchronous-execution.html)

这个特性带来了两条规则：

- **取消后不能马上复用 slot**。Scheduler 可以停止提交后续步骤，但已经进入 stream 的 kernel 仍可能读写这个 slot 的显存。
- **故障之后，调用方可能无法判断 kernel 有没有跑过**。如果提交后与 worker 的连接断开，这项工作可能在排队、在执行，也可能已经完成。

## 容量估算：先算 token，再算显存，最后算机器

估算用的负载是：平均输入 500 个 token，平均输出 150 个 token，输入 P95 为 2,000 个 token，每个请求最多输出 512 个 token。

### Token 速率与 GPU 组数

一个 replica group 是一张 GPU，或者共同持有一份模型的几张 GPU。假设压测显示，在满足 P99 延迟目标、且只跑单一阶段时，一个组每秒能稳定处理 10,000 个 prompt token，或者生成 2,000 个 token。

<div class="table-scroll" role="region" aria-label="Token 速率" tabindex="0">

| 数量 | 计算 | 结果 |
| --- | --- | --- |
| Prompt token | 100,000 × 500 | 50M/s |
| 生成 token | 100,000 × 150 | 15M/s |
| 只跑 prefill 的组数 | 50M ÷ 10,000 | 5,000 |
| 只跑 decode 的组数 | 15M ÷ 2,000 | 7,500 |

</div>

Decode 需要的组更多，所以由它决定下限。**7,500 组，加 30% 余量后是 9,750 组，这是只算 decode 的下界**。它假设同一批 GPU 上的 prefill 不花任何成本，而两个阶段共用 GPU 时，这个假设不可能成立。

如果每个组都同时跑两个阶段，就需要用混合负载做压测。两个单阶段速率可以推出压测结果应该落在什么范围。如果两个阶段完全重叠，瓶颈就只有 decode。如果完全不重叠，平均每个请求要占用一个组 0.05 秒做 prefill、0.075 秒做 decode，也就是每秒 8 个请求。

<div class="table-scroll" role="region" aria-label="三种假设下的集群规模" tabindex="0">

| 假设 | 每组 RPS | 组数 | 加 30% 余量 |
| --- | --- | --- | --- |
| 只算 decode，完全重叠 | 13.3 | 7,500 | 9,750 |
| 混合负载压测 | 10 | 10,000 | 13,000 |
| 完全不重叠 | 8 | 12,500 | 16,250 |

</div>

**规划时用混合负载那一行：10,000 组，加余量后 13,000 组**。每组 10 RPS 只是示例，要换成自己的压测结果。它取决于模型、量化方式、上下文长度、GPU 型号、tensor parallel 度和延迟目标。再乘以每组的 GPU 数，就得到设备总数，跨区域 failover 的容量另外计算。一个 100k RPS 的 token 生成服务，需要几千到几万张 GPU 都有可能。

同样的速率还可以检验延迟目标。按每秒 10,000 个 token 计算，2,000 个 token 的 prompt 光 prefill 就要 200 ms，哪怕整个组只服务它一个。至少有 5% 的 prompt 达到这个长度，所以在这个速率下，整体 TTFT P95 不可能做到 150 ms。要么让每组的 prefill 更快，要么按 prompt 长度分段设定目标。

### KV 显存限制活跃序列数

如果 decoder 各层的 attention 维度一致，一个 token 的缓存大小是：

```text
bytes_per_token = 2 × layers × KV_heads × head_dimension × bytes_per_value
                = 2 × 32 × 8 × 128 × 2
                = 131,072 bytes = 128 KiB
```

第一个 2 代表 K 和 V 两份，最后一个 2 是 FP16 数值的字节数。一个请求如果有 2,000 个输入 token、最多 512 个输出 token，就要预留 2,512 × 128 KiB，**约 314 MiB**。如果加载权重后还剩 50 GiB 给 KV cache，一张 GPU 最多容纳 163 个这样的请求，这还没算分页取整和安全余量。

上下文变长，结论很快就变了。20,000 个输入 token 加最多 4,000 个输出 token 的请求要预留约 2.9 GiB，同一张 GPU 只能放 17 个。所以不给出 token 长度，“每张 GPU 能处理 1,000 个请求”这句话就没有意义。一个组有多张 GPU 时，要按缓存的切分方式逐张计算，因为整组看起来还有空间时，某一张可能已经满了。

### 在途请求与可选存储

每条流平均持续 3 秒，100k RPS 就意味着约 **300,000 个在途请求**。分到 10,000 个组，每组 30 条流。每条流每秒收到 50 个 token，一个组每秒生成 1,500 个 token，低于 2,000 的 decode 上限。对这种平均负载来说，token 吞吐会远早于 KV 显存达到上限。上下文很长时，先用完的是 KV 显存。Decode 速率、prefill 速率、KV 显存和并发序列数，哪个先到上限，容量就由哪个决定。

每个请求在主机侧的元数据约 2 KB，300,000 个在途请求在整个集群里只占 600 MB，不需要为此引入数据库。

保存每个输出就完全不同了。每个回答按 1 KB 算，服务每秒要写 100 MB，持续峰值下每天 8.64 TB，还不包括副本和索引。只有审计、重放、计费或事后查询需要时，才持久化 prompt 和输出。

## 组件与决策权

### Inference Gateway

Gateway 负责鉴权，检查请求大小、输出上限和 deadline，并执行第一层租户配额。它通过 gRPC 或 server-sent events（SSE）转发 token 流，并为需要的接口处理幂等。

接收请求的 Gateway 实例同时也是这个请求的 **owner**。Owner 记录当前哪个 attempt 有效，只转发来自这个 attempt 的输出。客户端提供 idempotency key 时，各个 Gateway 会按租户和 key 把请求转给固定的 owner，这样重试也会回到同一个地方。

Gateway 不组 batch，不调度 GPU，也不把每个 token 写进存储。

### Model Router / Admission

Router 按模型、版本、adapter 或 LoRA、GPU 型号选择 replica group。在符合条件的组之间，它比较可用 KV block、prefill 积压、decode 积压、排队时长、worker 健康状况、租户优先级和请求的 deadline。随机选择、轮询和按请求数分配，都忽略了请求的实际成本。

Router 看到的信息总会稍微滞后，所以它只做粗粒度的选择，是否接受由副本最后决定。

### GPU Serving Replica

这是系统的核心。每个副本包含 CPU tokenizer、本地请求状态、local scheduler、分页的 KV cache manager、prefill 和 decode 的 batch builder、model runtime 以及 output streamer。分页让序列可以按 block 逐步增长，不必预留一整段连续空间。[PagedAttention 论文](https://arxiv.org/abs/2309.06180)

请求会一直留在接受它的副本上，因为 KV cache 就在那里。如果每个 token 都换一张 GPU，每次都要搬运或重建这份缓存。

### Control Plane

Control Plane 维护模型注册表，分发权重，预热模型，执行 canary 和发布，跟踪健康状态，drain worker，扩缩集群并规划容量。这些都不在请求路径上。即使 Control Plane 挂了，已经加载好模型的副本仍能继续服务。

### 可选的 Idempotency KV 与 Result Store

它们服务于默认路径满足不了的请求：不能重复提交的付费或高价值调用、durable async 任务、resume，以及审计或重放。普通的流式请求不会用到它们。

## 一次流式请求的完整路径

<figure>
  <a href="/images/system-design/online-llm-inference-serving/dataflow-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/dataflow-zh.svg" width="420" height="1028" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="8 个步骤。1，客户端发送 idempotency_key 和 deadline。2，Gateway 生成 request_id 和 attempt_id 并做校验。3，Router 按成本和 KV block 选择副本。4，worker 的 CPU 侧分词、准入，创建 RequestContext，分配 slot 27 和 epoch 11。跨过 CPU 与 GPU 边界后，5，Prefill，6，Continuous Decode 以异步 CUDA kernel 执行，只处理 token tensor、KV block table 和 slot index。7，CPU 把 slot 27 映射回请求，并把 token 流式发给客户端。8，worker 等 GPU 完成后释放 KV block，再归还 slot。" /></a>
  <figcaption>图 3. Request ID 和客户端连接都留在 CPU 侧。跨到 GPU 的只有 tensor、KV block table 和 slot index，返回的只有 slot 编号和 token。</figcaption>
</figure>

1. **客户端调用 `Generate`**。它发送 `idempotency_key`、模型、prompt、decoding 配置、输出上限和 deadline。Gateway 生成服务端的 `request_id`。Idempotency key 告诉服务端两次提交是同一个操作，request ID 用来关联日志、事件和状态。两者都不会发给 GPU。
2. **Gateway 做轻量校验**。包括鉴权、配额、prompt 大小、输出上限、deadline、模型是否可用和 payload fingerprint。这里没有同步的 SQL 写入。要求严格幂等的接口还会在 KV 存储里占用这个 key。
3. **Router 选择副本**。它估算 prefill 成本、decode 成本、KV block 和排队时间，再和 deadline 对照。
4. **Worker 分词并决定是否接受**。准确的 token 数决定要预留多少 KV。放得下就创建 `RequestContext`，分配 `slot_id` 和 `epoch`，然后让请求排队。
5. **执行 Prefill**。GPU 收到的是 input ID、position、attention metadata、序列长度、KV block table 和 slot index。它可能看到 batch 第 13 行对应 slot 27，slot 27 当前有 512 个 token，KV block 是 4、9、12 和 18。
6. **Decode 加入 continuous batch**。每轮迭代为每个活跃序列生成一个或几个 token。完成的序列在迭代之间离开，新的序列在迭代之间加入。
7. **CPU 把结果映射回请求**。GPU 返回的是 slot 27 与 token 1024 这样的配对。Runtime 确认 slot 27 仍属于 epoch 11 的 attempt 3，再把文字连同它在输出中的位置一起发出。
8. **Worker 收尾并清理**。它发送最终事件，等待 CUDA completion event，释放 KV block，最后才归还 slot。用量和审计记录异步写入。

状态机的正常路径很短，任何阶段都可能退出。

```text
RECEIVED -> ADMITTED -> PREFILL_QUEUED -> PREFILL_RUNNING -> DECODE_ACTIVE -> COMPLETED

any stage -> CANCEL_REQUESTED | FAILED | REJECTED
```

## API

内部客户端使用 gRPC streaming。浏览器和简单的 HTTP 客户端通过 SSE 接收同样的事件。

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

一个 token 事件用 JSON 表示如下：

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

<div class="table-scroll" role="region" aria-label="承载正确性规则的 API 字段" tabindex="0">

| 字段 | 规则 |
| --- | --- |
| `idempotency_key` | 由客户端生成，重试时沿用。相同 key 和相同 payload 对应同一个逻辑请求，相同 key 但 payload 不同则返回 `409 Conflict`。Key 有 TTL，到期失效。 |
| `request_id` | 由服务端生成，用于关联。它不能代替 idempotency key，因为没收到响应的客户端根本不知道它。 |
| `attempt_id` | 标记同一个逻辑请求的第几次执行。Attempt 1 可能在 worker A 上，attempt 2 可能在 worker B 上。客户端只接受当前 attempt 的输出。 |
| `output_offset` | 本事件第一个 token 的下标，从 0 开始。示例覆盖位置 17 和 18，下一个 offset 是 19。 |
| `deadline_unix_ms` | 绝对时间的 deadline，会传给每一跳，任何阶段都能停掉已经来不及的工作。 |
| `max_new_tokens` | 限制输出长度，也就限制了 KV 预留量。有些公开 API 把它叫作 `max_output_tokens`。 |

</div>

Offset 按 token 计数，不按 chunk 或字节计数。一个事件可能带 1 个 token，下一个可能带 8 个。一个字符也可能跨越几个 token，所以文本解码器会先留住不完整的字符，此时 `text_delta` 为空。

## 状态与存储

同步请求默认不持久化。它的状态只存在于 owner Gateway、worker 内存、local scheduler 和 GPU 的 KV cache 里。

<div class="table-scroll" role="region" aria-label="各类状态的存放位置" tabindex="0">

| 数据 | 存储 | 一致性 | 是否在热路径 |
| --- | --- | --- | --- |
| Model registry | SQL 或强一致的配置存储 | 强一致 | 否 |
| Worker 健康与容量 | 内存指标和服务发现 | 最终一致 | 只读，不做同步写 |
| 活跃请求状态 | GPU worker 内存 | 单个 worker 内串行一致 | 是 |
| KV cache | GPU 高带宽显存（HBM） | 本地 | 是 |
| 幂等状态 | Redis 或强一致 KV 存储 | 每个 key 原子 compare-and-set | 可选 |
| Durable job 元数据 | SQL 或持久化 KV 存储 | 强一致 | 只在 async 路径 |
| 大结果与审计记录 | 对象存储 | 可接受最终一致 | 否 |
| 用量与指标 | Kafka 或指标后端 | 最终一致 | 异步写入 |

</div>

### 本地 RequestContext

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

正确性规则依靠其中四个字段：`activeAttemptId`、`slotId`、`slotEpoch` 和 `nextOutputOffset`。

### 可选的幂等记录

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

第一次提交通过原子写入占用 key，例如带 `NX` 和过期时间的 Redis `SET`。Payload 相同的重试会接到正在进行的流上，或者拿到一个 resume 位置。如果请求已经完成且结果还保留着，就直接返回结果。Payload 不同则视为冲突。

这里只要求每个 key 的归属是 linearizable 的，不需要跨请求的事务，也不需要全局顺序。Redis 复制默认是异步的，failover 可能丢掉已经确认的占用记录。如果重复执行会造成资金损失，就选用先完成复制再确认的存储。[Redis 复制机制](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)

## P0.1 低延迟与 Continuous Batching

Batch 越大，GPU 吞吐越高，而用户希望不用等待。攒满一个 batch 再跑，TTFT 会很差。每个请求单独跑，GPU 的大部分能力又被浪费。

### 固定批次的问题

Static batching 会凑齐 32 个请求一起跑，等最后一个结束才开始下一批。请求要等 batch 凑满，短请求提前结束后，slot 一直空到最长的请求完成。TTFT 和 P99 都会受影响。

**Continuous batching** 在每轮迭代重新组 batch。完成的序列离开，等待的序列下一步就能补上。[Orca 的迭代级调度](https://www.usenix.org/conference/osdi22/presentation/yu)

### 本地调度循环

每个副本维护一个 prefill 队列和一组活跃的 decode 序列。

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

Decode 优先，保护已经在输出的流的 ITL。Prefill 使用剩下的预算，同时留出一部分容量，免得新请求一直等不到。只有 KV 预留放得下，请求才能进入。

这个循环最怕长 prompt。如果一步处理完，所有活跃流的下一个 token 都会推迟。**Chunked prefill** 把它切成小块，和 decode 共用迭代。块太大仍会造成明显停顿，块太小会拉长 prefill 并增加开销，所以要对照 ITL 目标来调整。[Sarathi-Serve 的 chunked prefill](https://www.usenix.org/conference/osdi24/presentation/agrawal)

### 为什么 scheduler 必须在本地

下一个 batch 怎么组，取决于哪些序列刚完成、哪些 KV block 空闲、哪些取消刚到。这些信息每隔几毫秒就变一次。中央 scheduler 要为每个副本的每轮迭代付出一次网络往返，依据的还是过期状态，并且会成为瓶颈和单点故障。

因此决策分成两层。全局 Router 根据近似数据选择 replica group，local scheduler 精确控制队列、slot、KV block 和 batch。

### Batch 大小与自动扩缩容

Batch 并非越大越好。它能提高吞吐，直到 TTFT、ITL 或显存到达上限，所以要用 deadline 和 KV 预算来限制。

只看 QPS 做扩缩容并不可靠。100 个 10 token 的请求和 100 个 20,000 token 的请求，QPS 相同，负载却几乎没有共同点。应该依据每秒 prompt token 数、每秒生成 token 数、KV block 使用率、排队时间、TTFT 和 ITL。预测时还要算上模型加载和预热的时间，因为新副本在预热完成之前帮不上忙。

扩容首选增加副本。一张 GPU 放不下模型时，使用 tensor parallelism。TTFT 要求严格时要谨慎使用 pipeline parallelism，它会增加同步，并在各级之间产生空闲。把 prefill 和 decode 分到不同的池可以消除两者的干扰，但需要在机器之间传输 KV cache，也多了一种故障方式。先用 chunked prefill，测量之后再决定。[DistServe 的两阶段分离](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)

<div class="table-scroll" role="region" aria-label="延迟相关的故障模式" tabindex="0">

| 故障 | 处理 |
| --- | --- |
| GPU 显存耗尽 | 准入前预留 KV block，设置硬水位，超过后拒绝或降级。 |
| 长 prompt 拖慢所有人 | 使用 chunked prefill，限制 prompt 长度，单独设置长上下文池。 |
| GPU runtime 卡死 | Watchdog 标记副本不健康，停止接收新请求并 drain。 |
| Tokenizer CPU 饱和 | 扩容 worker 或 Gateway 的 CPU，换更快的 tokenizer，并对分词延迟告警。 |
| 队列无限增长 | 队列设上限，按 deadline 拒绝。 |

</div>

## P0.2 结果归属正确，不重复渲染

一个请求会经过很多个 batch：prefill 一个或几个，之后每个 token 一个。在此期间，客户端可能重试、重连、取消或超时。GPU 回调可能迟到，slot 可能换了主人，重试也可能转到另一个 worker。每个结果都必须对应到发起它的那个 attempt。

<figure>
  <a href="/images/system-design/online-llm-inference-serving/fencing-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/fencing-zh.svg" width="420" height="846" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="没有防护时，请求 A 取消后 slot 27 立刻交给请求 B，而 A 的 kernel 还在运行，于是 A 的迟到 token 发给了 B 的用户，A 的 kernel 还可能改写 B 的 KV block。有防护时，slot 等 A 的 kernel 结束，epoch 从 11 变为 12，带着 epoch 11 的迟到回调被丢弃。客户端收到期望的 offset 17 就渲染，offset 16 是重复，丢弃，offset 20 触发 resume，来自旧 attempt 2 的事件一律丢弃。" /></a>
  <figcaption>图 4. 三道检查互相配合。等待 kernel 保护显存，epoch 保护服务端的输出，offset 保护客户端显示的内容。</figcaption>
</figure>

### 服务端的 slot 与 epoch

**Epoch** 是每个 slot 自带的计数器，slot 每重新分配一次就加一。Scheduler 启动 batch 时，为每一行记录一份不可变的标识：slot 27、epoch 11、attempt 3 和步骤编号。结果返回时，只有 slot 27 仍是 epoch 11、attempt 3 仍然有效，而且正好是期望的步骤，runtime 才接受。其余一律丢弃。检查步骤编号还能发现同一个 attempt 的重复回调。

只看 slot 编号不够。假设请求 A 用着 slot 27，被取消后 slot 分给了请求 B。如果 A 的最后一个结果在这之后才被处理，slot 27 已经指向 B，B 的用户就会看到 A 的 token。有了 epoch，A 的结果带着 epoch 11，而 slot 27 已经是 epoch 12，结果会被丢弃。在分布式系统里，这种编号叫 fencing token。

### 等 GPU 完成后再复用显存

Epoch 保护的是输出，保护不了显存。如果 B 拿到 A 的 KV block 时 A 的 kernel 还在运行，它就可能改写 B 的缓存，CPU 上的任何检查都发现不了。所以取消必须按固定顺序进行：

1. 把请求标记为已取消，停止发布它的输出。
2. 不再为它安排新的 decode 步骤。
3. 等待 completion event，覆盖所有使用其缓冲区的 stream 和设备。
4. 释放 KV block，并把 slot 的 epoch 加一。
5. 把 slot 放回空闲列表。

两层防护缺一不可。等待 GPU 完成保证显存安全。Epoch 处理的是另一种情况：CPU 回调在 slot 换手之前就已入队，换手之后才被处理。

### 客户端的 offset

客户端维护 `currentAttempt` 和 `expectedNextOffset` 两个值，并检查每个 token 事件。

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

最终事件的 offset 是 token 总数，客户端可以据此确认没有遗漏。

**只靠 request ID 无法去重**。它只说明事件属于哪个逻辑请求，分不清迟到的 GPU 结果和当前结果，分不清复用后的 slot 和它的前任，分不清重传的 chunk 和新的 chunk，也分不清 attempt 2 和 attempt 3。这些情况要靠 slot epoch、attempt ID 和 output offset。

<div class="table-scroll" role="region" aria-label="结果归属的故障模式" tabindex="0">

| 故障 | 处理 |
| --- | --- |
| 旧 batch 迟到 | Epoch 检查不通过，丢弃结果。 |
| 客户端重试 | 通过 idempotency key 接到同一个逻辑请求。 |
| 网络重发事件 | 客户端按 offset 丢弃。 |
| 取消和 GPU 回调同时发生 | 由同一个 scheduler 循环依次处理。 |
| Slot 即将复用 | 等 CUDA 完成并换上新 epoch 之后才复用。 |
| Worker 重启 | 内存状态丢失，它的 attempt 全部失效，由客户端重试。 |

</div>

这些都不需要中央服务或全局锁。每个副本里有一个单线程的事件循环独占 slot 表，网络线程、取消处理和 GPU 回调只向它投递事件。Gateway 的 owner 也用同样的方式分片。

## P0.3 持久化、重试与故障语义

默认路径不会把请求写进 Kafka、SQL 或任何持久化队列。这样的写入会给 TTFT 增加一次网络往返，在 100k RPS 下也很贵，换来的恢复能力却很有限。持久化队列里没有 KV cache，数据库事务也无法回滚已经启动的 kernel。对客户端来说，明确的失败比系统兑现不了的 exactly-once 承诺更有用。

### 故障后的四种状态

<figure>
  <a href="/images/system-design/online-llm-inference-serving/failures-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/failures-zh.svg" width="420" height="948" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="四种状态依次为：A 从未接受，可以放心重试。B 已接受但未 dispatch，可以取消或改派。C 已 dispatch 但结果未知，不能盲目重跑。D 明确完成，返回结果。默认同步 API 会返回 UNKNOWN_EXECUTION，高价值 API 则持久化记录并提交结果。worker 故障分三种：dispatch 前失败可以重试，进程崩溃且尚未输出时可以新建 attempt，worker 存活而 kernel 在途时先 fence 再等待。" /></a>
  <figcaption>图 5. 该怎么处理，取决于请求走到了哪一步，以及对 worker 的状态了解多少。只有状态 C 需要等待。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="请求的四种状态" tabindex="0">

| 状态 | 例子 | 可以做什么 |
| --- | --- | --- |
| A. 从未接受 | Gateway 在校验前故障，客户端收到 `UNAVAILABLE`。 | 放心重试。 |
| B. 已接受，未 dispatch | 请求还在排队，所在 worker 正被 drain。 | 取消或改派到别处，GPU 上什么都没跑。 |
| C. 已 dispatch，结果未知 | 与 worker 的连接断开、客户端超时，或 kernel 启动后响应丢失。 | 在弄清结果之前保留当前 attempt，不要启动第二个。 |
| D. 明确完成 | 最终事件已经产生。 | 返回结果。如果接口保存了结果，也可以返回指针。 |

</div>

最难的是状态 C。如果服务立刻重跑，attempt 1 和 attempt 2 可能同时在运行。使用 greedy decoding 时，两次答案也许一样，第二次只是白白占用 GPU。`temperature` 大于 0 时，两次结果可能不同，客户端如果各收到一部分，就会看到一个模型从未生成过的答案。

### 两种 API 语义

**默认的同步 API** 保证每个逻辑请求最多只有一个活跃 attempt。提交是 at-least-once 的，因为客户端可能再次发送同一个请求。它不承诺跨 worker 崩溃的 exactly-once 执行。无法确定结果时返回 `UNKNOWN_EXECUTION`，客户端用相同的 `idempotency_key` 重试。只要 owner 还保留着记录，重试就会接到已有的 attempt 上。

这个保证有边界。如果 owner 和它的记录都丢了，光凭 key 无法判断之前那次提交有没有跑过。不能接受这一点的调用方，需要第二种语义。

**高价值 API** 设置 `require_durable_execution = true`。服务先写幂等记录和 job 记录，再执行任务，最后持久化提交结果。这样成本更高，延迟更长，恢复更复杂，也很难做到极低的 TTFT。它适合绝不能重复扣费的付费操作，普通聊天留在默认路径上。

### 服务端重试规则

<div class="table-scroll" role="region" aria-label="服务端重试规则" tabindex="0">

| 服务端掌握的信息 | 动作 |
| --- | --- |
| Worker 在 dispatch 前失败 | 在 deadline 和重试预算之内，换一个副本重试。 |
| GPU 进程崩溃，device context 已销毁 | 原来的 kernel 通常不会继续执行。如果客户端还没收到任何输出，就新建 attempt。 |
| Kernel 已提交，worker 仍存活，但状态不明 | 先不要重跑。Fence 旧 attempt，停止后续 decode，等待完成，或等到确认 worker 或设备已死，再做决定。 |
| 部分输出已经到达客户端 | 如果输出还在缓冲区，就继续同一个 attempt。否则以错误结束这条流，由客户端发起新的生成。 |
| 客户端读取太慢 | 给每条流的缓冲区设上限，超过后取消，或执行接口规定的 resume 策略。 |

</div>

### Idempotency key 做不到的事

Idempotency key 能去掉重复提交。它无法告诉你 kernel 有没有跑过，无法让 sampling 可重复，无法证明客户端收到了输出，也无法恢复崩溃或区域 failover 时丢失的内存状态。固定 `seed` 有助于调试，但 batch 或硬件不同带来的微小数值差异仍可能改变输出，所以恢复逻辑不能依赖它。

### 客户端离开就取消

对普通的流式聊天，断线后应该尽快取消请求。输出已经没人看，这个序列却还占着 KV 显存，每轮迭代都要分走一份算力。支持 resume 的接口可以把请求多保留一小段时间。只有 durable job 才应该在没有客户端的情况下跑完。

严格幂等按租户或接口开启，并按租户和 key 分片。结果、用量和审计记录走异步管道。这些存储中的任何一个出故障，默认路径都照常工作。

## P0.4 过载与准入控制

GPU 满了以后只有两个选择：排队或拒绝。在线服务通常应该拒绝。队列没有上限时，TTFT 会一直上升，直到客户端超时重试，重试又增加负载，最后整个池都变慢。

<figure>
  <a href="/images/system-design/online-llm-inference-serving/admission-zh.svg" title="打开原尺寸图"><img src="/images/system-design/online-llm-inference-serving/admission-zh.svg" width="420" height="1064" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="两个请求在计数上都是 1，成本却分别是 20 个 token 和 24,000 个 token。准入分三层：入口检查租户 token 配额，Router 估算 KV block 和时间，副本做精确检查。只有 KV 预留低于水位且赶得上 deadline 时才接受，否则返回 429 或 503。压力大时先丢弃 best-effort，最后才动 critical。核心路径旁边还有 P1 的 canary 与 drain 发布流程、P2 的 Prefix KV Cache，以及自带队列的 P2 Durable Async 路径。" /></a>
  <figcaption>图 6. 每一层掌握的信息都比上一层更精确，最后由副本决定。P1 和 P2 功能位于这条路径旁边，与它共用 GPU 时，也共用显存和 token 预算。</figcaption>
</figure>

### 两个会误导人的信号

**请求数**。一个请求可能是 10 个输入 token 加 10 个输出 token，另一个可能是 20,000 加 4,000。在请求数限流里它们一样，实际成本却差几个数量级。应该按输入 token、预期输出 token、KV block 和活跃 decode 时长来限流和计费。

**GPU 利用率**。常用的利用率指标统计的是至少有一个 kernel 在运行的时间占比，所以硬件大部分时间在等显存时，它也可能接近 100%。数值高不代表副本健康，因为长 prompt 可能已经占满 KV 显存，并推高了 tail latency。数值低也不代表还有余量，因为瓶颈可能在 KV 显存、队列或 tokenizer。[NVIDIA 对 GPU 利用率的定义](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

应该关注 KV block 使用率、活跃序列数、每秒 decode token 数、排队时间、TTFT、ITL、HBM 使用量、GPU 错误和分词延迟。

### 分层准入

1. **在入口**，Gateway 检查每个租户的速率、token 配额和输出上限。
2. **在 Router**，估算 KV block 或时间不够的组会被跳过。
3. **在副本**，scheduler 用精确数字做最后决定。它检查包括输出预留在内的空闲 KV block、预计 prefill 时间、decode 积压、租户配额和 deadline。

Deadline 检查只是一次比较：

```text
if now + expected_wait + expected_prefill > first_token_deadline:
    reject with RESOURCE_EXHAUSTED or UNAVAILABLE   # HTTP 429 or 503
```

这里的 `first_token_deadline` 取请求 deadline 和 TTFT 预算截止时间中较早的一个。在输出流建立之前拒绝，双方的代价都很小。客户端带抖动退避，并遵守重试预算。

按输出上限预留全部 KV block，准入结果容易预测，但提前结束的请求会占着用不到的显存。少预留一些可以容纳更多请求，代价是要规定序列无法继续增长时怎么办，例如抢占它，以后再重算缓存。建议先采用完整预留加水位线。

### 有优先级，也不饿死低优先级

请求可以分成 `critical`、`premium`、`standard` 和 `best-effort`。如果只用一个简单的优先级队列，源源不断的 premium 请求会让后面的请求永远轮不到。应该用以 token 计量的 weighted fair queuing 或 deficit round robin，再给每个租户设置 token bucket、KV 预算和活跃序列上限。压力变大时，先丢弃 `best-effort`，再降低输出上限，或者把长 prompt 转到单独的池。

<div class="table-scroll" role="region" aria-label="过载相关的故障模式" tabindex="0">

| 故障 | 处理 |
| --- | --- |
| 突发流量 | 入口限流、本地准入，加上已预热的备用容量。 |
| 重试风暴 | 快速拒绝、客户端退避和 idempotency key。 |
| 长上下文占满 GPU | 长上下文池、硬性 token 上限和 chunked prefill。 |
| 一个租户占用全部资源 | 租户配额和加权公平调度。 |
| Router 的指标过期 | Router 只做粗选，worker 仍可拒绝。 |

</div>

## P1.1 多模型、多版本与发布

每个请求在准入时固定 model ID、model revision、tokenizer revision、adapter 版本和 runtime config hash。一次生成绝不能前 20 个 token 来自一个版本，后 20 个来自另一个版本。同一个逻辑请求重试时，沿用这组固定值。

发布按以下顺序进行：

1. Control Plane 发布新版本。
2. Worker 下载并加载权重，运行预热请求或 graph 编译。
3. Readiness check 通过之后，Router 才能看到这个副本。
4. Canary 接收少量流量。在相近的负载下，与旧版本比较质量、TTFT、ITL 和容量。
5. 分步扩大流量比例。回滚就是把流量切回旧版本。
6. 旧副本 drain，等活跃的流结束或被明确终止之后再卸载。

<div class="table-scroll" role="region" aria-label="发布相关的故障模式" tabindex="0">

| 故障 | 处理 |
| --- | --- |
| 没预热的副本收到流量 | Readiness 不通过，Router 不会列出它。 |
| 新模型质量更差 | Canary 发现问题，流量切回旧版本。 |
| 旧版本过早卸载 | Drain 会等待活跃序列结束。 |
| Tokenizer 与模型不匹配 | 两者作为一个版本一起发布。 |
| Adapter 混用 | 在 pool 或 cache key 中加入 adapter revision。 |

</div>

## P1.2 租户公平性与隔离

按请求数算公平，会偏向发送大请求的租户。应该用 prompt token、生成 token、KV 预留和活跃 decode 时长来衡量每个租户的份额。每个租户都有 RPS、每秒 prompt token 数、每秒生成 token 数、活跃序列数和 KV block 的上限，另有优先级权重和突发额度。

高优先级请求到达已满的副本时，先抢占尚未 dispatch 的请求。活跃的 decode 序列已经持有大量 KV cache，停掉它往往意味着以后要重新计算。只有收益值得这个代价时，才抢占活跃序列。

## P1.3 Resume 与可观测性

### 短暂断线

最简单的做法是断线就取消，由客户端重试。想要更好的体验，服务端可以用 ring buffer 把最近的输出保留一小段时间，例如几十秒。

客户端重连时带上 `request_id`、`attempt_id` 和最后的 offset。服务端核对原来的租户、请求和 attempt，从该位置重放原始事件，再无缝切换到实时输出。如果缓冲区已经过期，就返回 `REPLAY_UNAVAILABLE`。浏览器的 `EventSource` 重连时会发送 `Last-Event-ID`，用 Fetch 以流式方式读取 POST 响应的客户端则要自己发送 offset。[HTML 标准中的 server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)

这并不等于请求被持久化了。如果 worker 崩溃，缓冲区也一起丢失，这条流就只能失败。

### 找出慢在哪里

每个请求异步写一条汇总：

```text
request_id, logical_request_id, attempt_id, tenant, model_revision
prompt_tokens, max_new_tokens, kv_blocks, worker_id, gpu_group_id
queue_ms, tokenize_ms, prefill_ms, ttft_ms, decode_ms, itl_distribution
finish_reason, error_code
```

不要同步记录每个 token。Token 指标做聚合，详细 trace 做采样，GPU 指标单独采集。

<div class="table-scroll" role="region" aria-label="信号与可能的原因" tabindex="0">

| 信号 | 可能的原因 |
| --- | --- |
| TTFT 上升，排队时间上升 | 容量不足，或准入过松 |
| TTFT 上升，排队时间不变 | Prompt 变长、tokenizer 变慢，或副本没预热 |
| ITL 或 TPOT 上升 | 活跃序列过多，或 prefill chunk 太大 |
| KV cache 利用率接近水位线 | 上下文变长，或取消后的 slot 没有释放 |
| 队列深度和排队时长上升 | Router 使用了过期数据，或某个副本卡住 |
| 抢占率和 abort 率上升 | KV 预留太小，或客户端在超时 |
| 拒绝率上升 | 负载超过 token 预算，或某个租户突发 |

</div>

## P2.1 Durable async inference

图像、视频、超长生成、批量任务和合规留档需要另一条产品路径。客户端提交任务，拿到 job ID，稍后再取结果。

1. API 在一个事务里写入 job、idempotency key 和 outbox 记录，然后确认。
2. Relay 把 outbox 记录送进持久化队列。在提交和发布之间崩溃，也不会丢任务。
3. Worker 凭带 fencing 的租约领取任务，把输出写到自己的暂存对象。
4. 对 job 记录做 compare-and-set，发布指向该对象的指针。第一个有效的 attempt 胜出。

队列投递和 GPU 执行都可能发生多次。读者只跟随已提交的指针，所以只会看到一个结果。如果每个任务只能扣费一次，就把扣费记到幂等的账本里。Worker 重启后可能要全部重新生成，因为 job 记录保存的是输入，没有保存 GPU 状态。

Kafka、重试和长队列适合放在这里。它的延迟要和流式服务分开测量。

## P2.2 Prefix KV cache

很多请求以相同的 system prompt 开头时，这段前缀的 KV block 可以只算一次，然后共享。这样能省下 prefill 的计算，并缩短 TTFT。Cache key 必须包含所有会影响这些 block 的因素，以及谁有权使用它们：

```text
model revision, tokenizer revision, adapter revision
quantization and runtime config
normalized input token IDs
position and RoPE config
tenant visibility scope
```

漏掉一个字段，就可能返回错误的 tensor，或者通过缓存命中、响应变快，把一个租户的 prompt 泄露给另一个租户。私有 prompt 默认只在本租户内共享。共享的 block 还需要引用计数，并计入显存预算，否则缓存会占满活跃请求所需的 HBM。

先做好普通的分页 KV 管理。等实测命中率证明值得，再为热门的公共前缀加上 prefix cache。Response cache 更简单，适合重复的 embedding 请求这类确定性任务。[vLLM 的 prefix caching 设计](https://docs.vllm.ai/en/latest/design/prefix_caching/)

## P2.3 多区域部署

每个区域有自己的 Gateway、Router 和 GPU 池。全局路由把新请求送到健康且容量充足的区域。故障区域里正在进行的流会以错误结束，因为 KV cache 和输出缓冲区都没了。

幂等记录默认只在区域内有效。如果一个 key 必须跨区域唯一，严格接口就要承担跨区域写入的代价。Failover 容量要提前预留，因为等到区域已经故障再加载和预热新副本，就来不及了。

## 核心取舍

系统把低延迟的同步路径和持久化的异步路径分开，大部分选择都由此而来。

<div class="table-scroll" role="region" aria-label="设计取舍" tabindex="0">

| 决定 | 得到什么 | 付出什么 |
| --- | --- | --- |
| GPU 前面不放 Kafka | 没有额外的一跳、consumer poll 和 rebalance，过载时能明确拒绝 | 崩溃会丢失排队中的请求，客户端必须重试 |
| 默认不持久化请求 | TTFT 更低，100k RPS 下不受数据库限制 | Worker 崩溃会丢失这条流 |
| 本地调度加全局粗粒度路由 | 每轮迭代都能精确控制 slot 和 KV block | 放置不是全局最优，worker 可能拒绝已路由的请求 |
| Decode 优先加 chunked prefill | 活跃流的 ITL 稳定 | 长 prompt 要更久才能出首 token |
| 完整预留 KV | 准入可预测，流进行中不会被驱逐 | 输出提前结束时显存闲置 |
| 尽早拒绝 | 已接受的请求能达到目标 | 突发时部分用户会看到错误 |
| 结果未知时先 fence 再等待 | 没有互相竞争的 attempt，答案不会混在一起 | 恢复更慢，有时要明确返回 `UNKNOWN_EXECUTION` |
| 单独的 durable 接口 | 结果可恢复、可审计 | 多维护一套系统，延迟和成本更高 |

</div>

## 应该避免的做法

- **在同步路径上放 Kafka 或 SQS**。它们适合可重放、吞吐优先的任务，保存不了 KV cache，也恢复不了 kernel。
- **每个请求都同步写数据库**。它会拉高 TTFT，对恢复帮助很小。
- **按请求数做准入**。应该用 token 和 KV block。
- **只用 GPU 利用率判断健康**。要和 KV 使用率、排队时间、TTFT、ITL 一起看。
- **使用 static batching**。短请求要等长请求，slot 会空转。
- **把字符串 request ID 放到 GPU 上**。它应该留在 CPU 侧，只传 slot index。
- **在 kernel 完成前复用 slot**。旧 kernel 可能写进新主人的显存。
- **客户端一超时就重跑已 dispatch 的请求**。第一个 attempt 可能还在运行。
- **只靠 request ID 去重**。要同时使用 attempt、epoch 和 offset。
- **在 decode 中途更换 GPU 或模型版本**。KV cache 与两者都绑定。
- **同步持久化或记录每个 token**。应该做汇总和采样。
- **把“用户只看到一个答案”当成“GPU 只跑了一次”**。前者服务可以保证，后者无法证明。

## 上线前的测试

在真实副本上做三个测试。第一，重放峰值流量，把长 prompt 混进短请求里，同时检查 TTFT、ITL 和拒绝率。第二，在 GPU 工作还在途时取消请求，复用 slot，再投递旧的回调，新主人的输出流不能有任何变化。第三，分别在两个事件之间和一个事件中途断开客户端，重连之后，它应该得到一份顺序正确的答案，或者一个明确的错误。

## 延伸阅读

- [Orca: A Distributed Serving System for Transformer-Based Generative Models](https://www.usenix.org/conference/osdi22/presentation/yu)，讲迭代级调度。
- [Efficient Memory Management for Large Language Model Serving with PagedAttention](https://arxiv.org/abs/2309.06180)，讲分页的 KV 显存管理。
- [Sarathi-Serve](https://www.usenix.org/conference/osdi24/presentation/agrawal)，讲 chunked prefill 以及吞吐与延迟的平衡。
- [DistServe](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)，讲把 prefill 和 decode 放到不同的池。
- [CUDA 异步执行](https://docs.nvidia.com/cuda/cuda-programming-guide/02-basics/asynchronous-execution.html)，讲 stream 与 event。
