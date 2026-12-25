---
title: "设计流式 AI 对话平台"
description: "面向流式大语言模型对话的系统设计：涵盖原子配额预留、安全重试、GPU 准入调度、取消传播与可选会话历史。"
socialTitle: "设计流式 AI 对话平台"
socialDescription: "打通幂等配额、SSE 终态事件、工作节点租约围栏、流式背压与对话历史存储，把每一次生成的归属说清。"
lang: zh-CN
draft: false
---

一位用户提交了提示词，看到回答刚吐出前几个字，随即点了“停止”。几乎同一时刻，手机端因为超时对同一条请求发起了重试；而后端推理节点其实早已受理了这次生成，只是确认回执还没回到配额服务。此刻系统必须立刻裁决：到底要不要继续生成、允不允许再发一条新请求，以及这位用户究竟花掉了一条消息配额还是两条。

这些状态边界对 AI 对话服务的影响，丝毫不亚于模型本身的吞吐量。我会先从支持流式输出、有界准入、消息配额、实时取消与明确失败语义的在线推理 API 起步；把单次请求生命周期理顺之后，再平滑叠加上会话历史存储。

本文是一套面向类 ChatGPT 文本对话产品的架构方案，并不描述任何具体厂商的内部实现或 API。模型训练、检索增强（RAG）、工具调用、语音与图像生成均不纳入首期范围。

## 1. 范围与服务契约

第一版接收已认证用户的提示词与客户端携带的上下文消息，返回流式响应或完整 JSON 响应。它暂不持久化对话正文供日后查阅历史，但依然必须维护权威的运行控制状态来掌管配额、请求唯一性与生成所有权。**不存对话历史，绝不等于不需要持久化控制状态。**

先将三类准入控制清晰拆开：

<div class="table-scroll" role="region" aria-label="AI 对话准入控制策略" tabindex="0">

| 控制类型 | 示意策略 | 设计目的 |
| --- | --- | --- |
| 产品配额 | 每位用户每 3 小时窗口至多 40 次获批生成 | 控制免费层权益边界与模型推理成本 |
| 突发限流 | 令牌桶容量 20，每 3 秒补充 1 枚请求令牌 | 吸收短时突发并抑制重试风暴 |
| 并发生成上限 | 每位用户至多 2 次同时活跃的生成 | 防止单个账号霸占过多 GPU 推理槽位 |

</div>

以上都是可配置示例。注意该令牌桶允许瞬时突发 20 次、长期维持每分钟 20 次，并不等价于“任意滑动 60 秒内严格不超过 20 次”。实际生产还应按需叠加 IP、账号风控、提示词长度与全局 token 预算限制。

本设计的消息配额采用**按 UTC 对齐的固定 3 小时窗口**。该策略允许用户在窗口边界前刚用完 40 次、跨过整点立刻再用 40 次；如果产品承诺的是严格滑动窗口，就必须保存带时间戳的准入记录或等效精确滑动统计，不能把固定计数器换个名字糊弄过去。即便某次生成跨过窗口边界才结束，其配额预留仍归属于发起时的原窗口。

配额消耗时刻也必须明文定义：当推理工作节点的受理确认完成持久化提交时，即视作消耗一条消息；在此之前被拒绝的请求释放预留；受理之后的用户取消或模型中途失败，在本示例策略下仍计为已消耗（若产品提供失败返还，则作为独立的幂等调账处理）。实际生成的 token 用量另行独立记账。

会话历史、服务端拼装上下文、历史列表与删除作为下一阶段扩展；重新生成与断点续传事件重放可再随后跟进。即便在第一版里，也必须对输入 token、输出 token、请求字节、生成总时长以及排队等待时长设硬上限。

## 2. 分别估算长连接、token 吞吐与存储规模

假设平台有 500 万日活跃用户，每人每天提交 10 条提示词：

```text
Generations per day:       5M × 10 = 50M
Average arrival rate:      50M / 86,400 ≈ 579/s
Illustrative peak:         rounded to 6,000 new generations/s
Mean generation duration:  30 seconds
Mean input size:           1,000 tokens
Mean output size:          600 tokens
```

在持续稳态峰值下，由利特尔法则（Little's Law）可得大致的并发活跃生成数：

```math
C = \lambda W = 6{,}000 \times 30 = 180{,}000
```

如果全部客户端都走流式传输，需按约 **180,000 条并发长连接流**规划容量，外加排队中连接与断线重连开销（不同流式占比与平均时长会改变这一估值）。事件驱动网关避免了“一连接一阻塞线程”，但依然实打实消耗文件描述符、TLS 会话状态、输出缓冲与网络带宽。

同一负载对应每秒 **600 万输入 token** 与每秒 **360 万输出 token**；分摊到 180,000 条并发序列上，恰好是每条序列每秒约 20 个输出 token。这些只是工作负载假设，而非推理基准测试：实际需要多少张 GPU，必须依据目标模型、硬件型号、量化精度、上下文长度、批处理策略与延迟目标实测得出，单看 HTTP QPS 算不出卡数。

若每条流预留上限 64 KiB 缓冲，180,000 条流未计连接开销潜在内存即达约 **11.8 GB**，因此缓冲应按需分配并叠加进程级总内存上限。按每个输出 token 6 字节估算，纯文本载荷约 21.6 MB/s，加上 JSON 封包、事件频率、TLS 与重传流量还会更高。

后续引入会话历史后，每天 5,000 万轮对话按每轮问答加元数据 6 KB 计，原始数据为 **300 GB/天**、**109.5 TB/年**；若每轮拆成一问一答两条消息，每天即新增约 1 亿条消息行，三副本未计索引和其他表前达 328.5 TB/年。第一版虽然避开了内容正文大库，但运行期控制账本仍需规划容量与留存期限。

## 3. 总体架构

```mermaid
flowchart TB
    Client["Web / 移动端客户端"] --> Edge["API 与流式网关<br/>鉴权 / 校验 / 长连接管理"]
    Edge --> Chat["对话编排器<br/>请求生命周期管理"]
    Edge --> Limits[("突发限流器<br/>短时计数器")]
    Chat --> Ledger[("控制存储<br/>请求 / 配额 / 所有权")]
    Chat --> Model["模型网关<br/>有界准入 / 路由"]
    Model --> Workers["推理计算池<br/>Prefill / Decode / KV 缓存"]
    Workers -. "流式输出事件" .-> Edge
    Chat -. "历史扩展" .-> History[("会话存储<br/>有序消息表")]
```

*图 1. 控制存储从第一版就必不可少，会话内容存储则按需扩展。箭头表示逻辑职责划分，token 推送始终受控于经授权的生成生命周期。*

网关负责身份认证、请求体大小校验、突发限流、代理超时以及异步长连接管理。对话编排器掌管请求唯一性、配额预留、生成状态、取消传播与终态落盘，并由服务端自行注入可信系统指令，绝不允许客户端消息越权或绕过模型访问策略；提示词与输出安全检查同样落在对应策略边界上。

模型网关负责将任务准入有界队列、挑选兼容推理副本，并将取消指令路由给当前生成持有者。推理计算池执行预填充（prefill）与自回归解码（decode）；一次运行中的尝试通常固定留在同一工作节点或协同节点组内，因为其活跃 KV 缓存正驻留在那里。

网关实例本身不独占任何用户持久化数据，但每条活跃套接字都携带着本地连接态：单台网关宕机会直接中断其上承载的流。水平多副本提升了整体接入能力，但并不会让单条 TCP 连接在节点崩溃时无感存活。

## 4. 一条生成流水线，两种响应模式

对外 API 保持紧凑聚焦：

```text
POST /v1/generations
GET  /v1/generations/{generation_id}
POST /v1/generations/{generation_id}/cancel
```

提交请求附带已认证主体、`Idempotency-Key` 请求头、模型别名以及受限长度的消息列表：

```json
{
  "model": "fast-text-model",
  "messages": [
    {"role": "user", "content": "Explain TCP congestion control."}
  ],
  "stream": true,
  "max_output_tokens": 1000
}
```

服务端将模型别名解析为具体模型版本，并与逻辑请求绑定存盘：同一请求重试时绝不会悄悄切到新版本模型。引入历史后，请求增加 `conversation_id` 与预期会话修订号，由服务端拼装上下文。每一次状态查询、取消与历史读取都必须校验归属权。

流式模式下，在完成参数校验、配额预留与队列准入之后，返回 `Content-Type: text/event-stream` 与 `Cache-Control: no-store`。由于浏览器原生 `EventSource` 不支持 POST 请求体与自定义鉴权头，前端通常通过 `fetch` 搭配流式读取器消费 POST 响应；另一种做法是先 POST 创建生成任务，再凭受权 GET 端点订阅事件流。

[WHATWG Server-Sent Events 规范](https://html.spec.whatwg.org/multipage/server-sent-events.html)定义了 UTF-8 文本、命名事件与空行分帧格式。读取端必须妥善处理跨网络分块切开的 UTF-8 字符与事件帧，一次网络读取并不保证正好是一条完整事件。以下事件名与载荷属于本应用协议（示例省略了中间片段，用量统计代表假设完整生成）：

```text
event: generation.created
data: {"generation_id":"gen_123","sequence":0,"status":"queued"}

event: generation.text.delta
data: {"generation_id":"gen_123","sequence":1,"index":0,"delta":"TCP"}

event: generation.text.delta
data: {"generation_id":"gen_123","sequence":2,"index":0,"delta":" congestion control"}

event: generation.completed
data: {"generation_id":"gen_123","sequence":200,"usage":{"input_tokens":1024,"output_tokens":531}}

```

每条 `delta` 只发增量文本，绝不在每个事件里反复重传此前累积的整段回答。`sequence` 序号用于在单次连接内识别重复推送，它本身并不提供断线重连或持久化重放；保留类型化事件结构，也方便日后扩展结构化输出或状态事件，而不必把所有事件硬塞进纯文本。

当 `stream: false` 时，服务端把同一套内部生成事件消费进有界结果缓冲区，完成后返回单份 JSON 文档：

```json
{
  "id": "gen_123",
  "status": "completed",
  "output": [
    {"type": "text", "text": "TCP congestion control adjusts the sender's transmission rate..."}
  ],
  "usage": {"input_tokens": 1024, "output_tokens": 531}
}
```

输出 token 上限与响应字节上限共同约束该缓冲区。流式与非流式两种模式完全复用同一套准入、所有权、配额与取消逻辑；非流式调用方则需配置足够覆盖生成总时长的超时时间。

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端
    participant A as 对话 API
    participant S as 控制存储
    participant M as 模型推理池
    C->>A: 携幂等键提交请求
    A->>S: 创建请求并预留配额
    S-->>A: 返回生成 ID
    A->>M: 申请队列准入
    alt 队列已满
        M-->>A: 拒绝准入
        A->>S: 单次释放预留
        A-->>C: 返回 HTTP 503
    else 队列受理请求
        A-->>C: 返回 HTTP 200 与 created 事件
        M->>S: 提交受理并扣减配额
        S-->>M: 下发尝试租约
        M->>M: 执行 Prefill 与 Decode
        loop 有界输出批次
            M-->>A: 推送文本增量
            A-->>C: 发送 SSE 事件
        end
        M->>S: 上报结果与用量
        M-->>A: 解码完成
        A->>S: 落盘终态状态
        S-->>A: 提交确认
        A-->>C: 发送 completed 终态事件
    end
```

*图 2. 队列准入发生在发送流式响应头之前；推理节点在开始计算前先提交受理确认；响应头一旦发出，后续故障只能通过连接内的应用事件传达。*

## 5. 错误响应必须明确告诉客户端下一步做什么

同一个 HTTP 状态码往往对应截然不同的产品原因。服务端应返回稳定的机器可读错误码，别让客户端去正则匹配人类提示语。HTTP 429 与 `Retry-After` 遵循标准语义，而“消息配额耗尽”与“突发限流”的区分则由本 API 错误码明确表达，参考 [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.html#section-4) 与 [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3)。

<div class="table-scroll" role="region" aria-label="AI 对话错误码与客户端重试行为" tabindex="0">

| 流式响应头之前的状态码 | 错误码 | 客户端应对动作 |
| --- | --- | --- |
| 400 | `invalid_request` | 修正请求体；切勿原样重试 |
| 401 / 403 | `unauthorized` / `model_not_allowed` | 重新认证或改用获批模型与请求 |
| 409 | `idempotency_conflict` | 同一幂等键被用于不同请求内容 |
| 409 | `generation_in_progress` | 查询既有生成状态；切勿新开重复生成 |
| 410 | `result_unavailable` | 已知生成的内容缓存已过期；需显式发起新请求重新生成 |
| 429 | `quota_exhausted` | 停止自动重试，并展示配额窗口重置时间 |
| 429 | `rate_limited` / `concurrency_limited` | 等待建议间隔，或等待一条活跃生成结束 |
| 503 | `capacity_exhausted` | 采用有界退避与随机抖动，并沿用同一逻辑请求幂等键重试 |
| 503 | `quota_service_unavailable` | 提示暂时无法准入，避免触发重试风暴 |
| 502 / 504 | `model_backend_error` / `generation_timeout` | 先查清当前请求权威状态，再决定是否重新生成 |

</div>

错误体示例如下：

```json
{
  "error": {
    "code": "quota_exhausted",
    "message": "Your current message allowance has been used.",
    "retryable": false,
    "request_id": "req_abc",
    "details": {
      "limit": 40,
      "remaining": 0,
      "reset_at": "2026-11-06T18:00:00Z"
    }
  }
}
```

这里 `retryable: false` 意味着在当前配额窗口内禁止自动重试；窗口重置后发起新提问必须生成新幂等键，旧键仍指向旧操作。客户端应把服务端建议退避时长作为下限，并叠加抖动与总重试预算。对于尚未获受理的失败请求，可按约定状态机复用原键重试；而已经进入终态的生成，绝不会被重放旧键重新拉起。

一旦发出 HTTP 200 流式响应头，工作节点崩溃就再也改不了 HTTP 状态码，此时只要连接仍可写就发送类型化错误事件：

```text
event: generation.error
data: {"generation_id":"gen_123","sequence":3,"code":"model_backend_error","action":"manual_regenerate","partial":true}

```

客户端只把 `generation.completed`、`generation.cancelled` 和 `generation.error` 认作终态事件。**没有收到终态事件就遇到 EOF，代表输出被中途打断。** 客户端应保留已收到的半截文本、标明未完成，并提供显式“重新生成”按钮（使用全新幂等键与全新配额决策），绝不要把一次新生成的随机回答悄悄拼接到旧残片后面。

## 6. 派发前将幂等性与配额预留绑定在一起

简单的先 `GET used` 再 `SET used + 1`，会让两条并发请求同时花掉最后一条消息配额。正确做法是在同一个权威事务里，条件校验 `used + reserved < limit` 并同时创建逻辑请求记录。

控制存储可采用按用户 ID 分区的区域权威事务存储：分片关系型数据库或支持事务的 DynamoDB 都能胜任，大规模本身并不排斥 SQL，关键在于能够跨请求、预留与计数记录执行原子条件变更。[DynamoDB 事务文档](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html)介绍了区域级原子写入，但其内置客户端令牌窗口只有 10 分钟，若应用承诺更长的幂等周期，必须自己维护持久化的请求记录。

<div class="table-scroll" role="region" aria-label="AI 对话控制面核心记录" tabindex="0">

| 记录表 | 主键与关键字段 | 正确性职责 |
| --- | --- | --- |
| Request（请求） | `(user_id, idempotency_key)`、请求指纹、生成 ID、解析后模型版本、状态、尝试纪元、终态时间 | 在留存窗口内守住唯一逻辑生成 |
| Quota window（配额窗口） | `(user_id, window_start)`、上限、已消耗 `used`、预留中 `reserved`、窗口结束时间 | 原子维护不变量 `used + reserved <= limit` |
| Reservation（预留） | 生成 ID、所属原配额窗口、状态、受理证据、对账截止时间 | 确保每笔预留至多被消耗或释放一次 |
| Worker ownership（节点所有权） | 生成 ID、尝试纪元、持有节点、租约截止时间、取消意图 | 授权唯一当前尝试并拒收过期上报 |
| Concurrency slots（并发槽位） | 用户 ID、槽位标识、持有生成、租约状态 | 跨配额窗口边界限制并发活跃生成数 |
| Usage record（用量记录） | 生成 ID 与尝试、实际输入/输出 token 数、终态原因、计量修订号 | 计量去重，且把算力消耗与消息配额解耦 |

</div>

请求指纹覆盖规范化语义输入与生成参数，计算后不把原始提示词打进通用日志（指纹本身仍属敏感运维元数据，需配齐访问与删除策略）。同一准入流程里同步占取用户级并发槽位（本设计保守地把排队中的请求也计入并发上限）；槽位独立于配额窗口，仅在满足下文“确认停止”条件后释放。

准入事务的逻辑可以概括为：

```text
If (user_id, key) already exists:
    compare the request fingerprint and return its existing identity/state
Otherwise, atomically:
    require used + reserved < limit
    create request with its generation_id
    create reservation in RESERVED state
    increment reserved
    acquire an available user concurrency slot
```

同键并发竞争中落败的事务命中唯一约束后直接读出胜者状态；不同键则仍须通过配额计数条件。推理节点受理确认落盘时，原子地把预留从 `RESERVED` 推进到 `CONSUMED`，同步减 `reserved`、加 `used` 并记录授权尝试（重复执行为幂等空操作）；若证实请求在受理前已被拒绝，则单次推进到 `RELEASED` 并减 `reserved`。

```mermaid
stateDiagram-v2
    direction LR
    [*] --> RESERVED: 原子准入预留
    RESERVED --> CONSUMED: 节点确认受理
    RESERVED --> RELEASED: 证实未启动
    RESERVED --> RECONCILE: 派发状态不明
    RECONCILE --> CONSUMED: 查明已受理
    RECONCILE --> RELEASED: 围栏隔离且未启动
    CONSUMED --> [*]
    RELEASED --> [*]
```

*图 3. 预留超时只是触发对账的信号，本身并不证明推理节点从未受理这次生成。*

**预留超时是对账触发器，而不是直接退款的通行证。** 只要派发有可能已经到达推理池，就必须维持预留状态，直到查明已被受理，或将旧尝试彻底围栏隔离并证明其再也无法启动。严禁在预留事务提交前派发推理任务；工作节点收到队列消息后，也必须先校验当前所有权并提交受理确认，绝不能凭一条滞留旧消息擅自开算。

底层存储 TTL 只适合后台垃圾回收：特别是 [DynamoDB TTL 删除是异步的](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html)，往往滞后数天。对账清理必须依据应用层截止时间与条件状态跃迁执行，删掉一行预留记录绝不能替代准确扣减 `reserved` 计数器；只要仍有未决预留引用某个旧窗口，就必须保留该窗口计数行。

请求幂等记录在终态后保留明文约定的周期（例如 24 小时），且绝不能仅因创建时间较久就把仍在运行中的活跃记录淘汰掉。留存期内，对进行中请求重试返回原生成 ID 与状态；对已完成请求，若临时内容尚在则返回缓存结果，已过期则返回 `result_unavailable` 而绝不重跑推理（元数据寿命可长于临时正文）。超出留存契约后，客户端不得假定服务端永远记得旧幂等键。

如果准入在派发模型之前失败，可将请求记入显式的可重试准入态：后续同键重试按当前窗口策略重新事务性申请预留，而绝不会复活一个已终态的生成。把这种区分落盘保存，远好过让客户端对着超时瞎猜。

## 7. 工作节点所有权、安全重试与中途取消

**还没收到第一个 token，绝不证明后端没开始推理。** 丢失一次确认回执就足以把正在跑的 Prefill 或 Decode 藏在暗处。传输层重试沿用同一 `generation_id`，推理侧对派发去重；想启动一次新尝试，必须先握有权威证据证明旧尝试从未启动，或已经停止且在旧纪元下无法继续。

使用绑定生成任务的租约以及单调递增的尝试纪元（attempt epoch）：受理任务、发布增量输出、上报用量与提交终态前逐一校验。推理节点本地监控租约到期，并在每轮解码迭代间检查取消信号；一旦续约失败立刻停算，即使旧进程事后重连，过期输出与用量也会被围栏挡在门外。当然，已经下发到 GPU 执行的核函数停下来需要一点时间，应实测这部分残余算力，而不是空口宣称“全球瞬时零重复计算”。

如果对接的外部模型服务商既不支持按生成 ID 去重，也无法确认取消生效，那道边界上就会残留结果不明问题：此时绝不要仅仅因为超时就自动发起第二次付费调用。这套所有权保证依赖于推理后端的协同配合。

```mermaid
stateDiagram-v2
    direction TB
    [*] --> QUEUED
    QUEUED --> GENERATING: 受理提交成功
    QUEUED --> FAILED: 被拒或超时
    QUEUED --> CANCEL_REQUESTED: 取消请求已受理
    GENERATING --> COMPLETED: 输出终态落盘
    GENERATING --> FAILED: 工作节点故障
    GENERATING --> CANCEL_REQUESTED: 取消请求已受理
    CANCEL_REQUESTED --> CANCELLED: 已确认停止并围栏
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

*图 4. “发起取消意图”与“确认已取消”是两个不同状态；终态跃迁采用条件提交，绝不会被迟到事件覆盖。*

`POST /cancel` 必须幂等：若生成正在进行，返回 **202 及 `cancel_requested`**，再经由编排器与模型网关向下游传播；只有收到推理侧已停算或完成围栏隔离的确认后，状态才转为 `cancelled`。如果完成提交恰好抢在取消前落盘，取消接口直接返回既有已完成状态；迟到的文本增量也绝不会把终态生成拨回运行中。

第一版在客户端断连后等待极短宽限期即主动取消，因为没有持久化历史消费端在等这份结果；后续做后台持续生成时，再在独立契约下继续生成并落盘。单在浏览器里停掉渲染循环而不通知后端，只会让 GPU 白白空转。

仅取消 RPC 同样不够，处理逻辑本身必须主动配合中止：[gRPC 取消指南](https://grpc.io/docs/guides/cancellation/)明确把服务端处理器的配合作为取消契约的一部分。推理节点要把该序列移出解码批次、释放 KV 缓存显存并回传停止确认；只有收到该确认或越过强制租约过期边界之后，才释放用户的并发槽位，绝不能一关客户端套接字就急着放行新并发。

## 8. 给流式缓冲与推理排队加上硬上限

```mermaid
flowchart TB
    Worker["推理工作节点"] --> Buffer["有界输出缓冲区"]
    Buffer --> Gateway["流式网关"]
    Gateway --> Client["客户端读取器"]
    Buffer -. "溢出截止线" .-> Cancel["取消控制器"]
    Gateway -. "断连 / 超时" .-> Cancel
    Client -. "点击停止" .-> Cancel
    Cancel -. "停止序列 / 确认释放" .-> Worker
```

*图 5. 慢消费者对内存和 GPU 算力的拖累必须有界；取消作为独立控制信号闭环传回推理节点。*

网关异步排空输出：短时缓冲用来吸收网络抖动，但持续卡顿的慢读者触达字节数或滞留时长上限后即触发取消。绝不能让一条卡死的套接字拖住整批 GPU 解码，必须及时摘除该序列让同批其他用户继续流畅输出。非流式请求也在相同输出上限下使用独立的有界聚合缓冲。

完整代理链路必须端到端验证增量送达：关闭沿途代理缓冲、设好空闲与总超时，并周期性发送 SSE 注释心跳（如 `: keep-alive` 加空行）。注意心跳只证明传输层活着，既不是生成出来的文本 token，也不代表推理还在推进；排队与生成总超时依然照常生效。

推理之前设死有界队列与容量感知准入，结合输入 token 数、最大输出预算、当前活跃序列、队列老化时间、KV 缓存压力、模型兼容性以及实测服务耗时估算负载：一条短提问与一条十万 token 长文档绝不该算成同等工作量。

Prefill 与 Decode 会争抢计算和显存资源，长输入的 Prefill 可能拖慢同卡其他用户的输出间隔。推理引擎可结合迭代级调度、分块预填充（chunked prefill）与连续批处理：[Orca（OSDI 2022）](https://www.usenix.org/conference/osdi22/presentation/yu)提出了迭代级调度，[PagedAttention（SOSP 2023）](https://arxiv.org/abs/2309.06180)解决了 KV 缓存显存碎片问题。这些研究为压测指明了方向，但不能直接替你的业务算出 GPU 数量。

使用可配置加权调度加最低保障份额，让付费队列与免费队列拥有清晰隔离策略；预计超出排队预算的请求直接返回 `capacity_exhausted`。15 秒最大排队上限是硬熔断底线，绝不代表在 p95 首 token 目标 2 秒的常规负载下允许排队吃满 15 秒。由于拉取权重和预热副本太慢，必须保留热备池并按 token 负载与队列延迟前瞻扩缩容。

## 9. 在不动摇生成所有权的前提下扩展会话历史

当需要持久化对话历史时，引入面向追加写入、支持有界范围读的消息存储：单个会话分区内按 `(conversation_id, sequence)` 存消息与响应状态，另建 `(user_id, updated_at, conversation_id)` 索引服务侧边栏列表；哪怕在单段会话内，分页与留存上限依然必不可少。

服务端鉴权该会话、读取权威最新修订号，并以条件更新追加新用户轮次；多端并发发送同一会话时，按明确产品规则串行化、报冲突或分叉分支。侧边栏列表允许最终一致，但下一轮拼装模型上下文时，绝不能漏掉用户刚刚提交的那条消息。

上下文拼装必须严格按 token 预算核算，且提前为生成输出预留空间：

```math
\begin{aligned}
T_{\mathrm{input}} &= T_{\mathrm{system}} + T_{\mathrm{history}} + T_{\mathrm{prompt}} \\
T_{\mathrm{input}} + T_{\mathrm{output}} + T_{\mathrm{overhead}} &\le T_{\mathrm{limit}}
\end{aligned}
```

必须使用目标模型对应的分词器，并把角色封装等协议开销算入 `T_overhead`；先预留出 `T_output`，再决定截断多少近期历史或改用带版本摘要。光凭“取最近 20 条消息”根本框不住上下文长度。

助手回复按有界分块或终态落盘，绝不为每个 token 写一次数据库。如果要向用户承诺“完整回答刷新页面不会丢”，就必须**先**持久化最终正文与完成标记，**再**发送 `generation.completed`：模型解码结束不等于产品级完成，落盘确认前已经推给前端的增量片段都属于暂定输出。若解码完成但落盘失败，保留待持久化状态并从可恢复缓冲重试，绝不在仅剩网关内存一份副本时谎称已持久完成。

token 用量由推理节点累计并携生成/尝试 ID 上报；中途取消时同样记录已生成的实际 token，并辅以有界的确认丢失对账策略。由于分词与计费规则因产品而异，务必把“请求上限、实际生成 token、送达文本与计费用量”分开记账，切忌混为一谈。

## 10. 故障域与跨区域恢复

<div class="table-scroll" role="region" aria-label="AI 对话故障处理策略" tabindex="0">

| 故障场景 | 必须遵守的系统行为 |
| --- | --- |
| 网关丢失客户端连接 | 标记输出未完成；按断连策略取消孤儿推理；不隐式承诺流重放 |
| 推理节点受理确认丢失 | 查询同一逻辑请求权威状态；保留不确定预留；绝不盲目开启新尝试 |
| 推理节点在生成中途崩溃 | 保留已收到的半截文本并暴露中断；需终态落定后由用户显式发起新生成 |
| 配额权威服务不可用 | 免费层准入默认拒绝（fail closed），或仅消耗预先划拨的有界应急额度 |
| 终态提交回执丢失 | 按生成 ID 幂等重复条件终态提交；绝不重复扣减或重复释放预留 |
| 会话历史存储不可用 | 报错受影响的历史读写；仅在产品策略允许时提供明确区隔的无状态会话 |
| 区域所有权状态不明 | 暂停新权威准入，直至旧主区域完成围栏隔离或安全移交确立 |

</div>

单区域内靠多可用区复制保护控制账本。突发限流可用 Redis 叠加保守的实例本地回退，但精确配额准入仍必须依赖权威存储；实例本地限流不是全局上限，回退额度必须结合集群规模折算或使用预先切分的份额。

单纯把流量切到另一个区域，并不会自动移交配额或生成所有权：异步跨区域副本可能滞后于刚刚受理的预留和幂等记录，让新区域对着陈旧副本放行会直接造成重复生成与超额消耗。跨区方案只能在三者间明确取舍：带受控切换停顿的单主围栏区域、承担跨区延迟与可用性代价的同步多数派权威，或互不相交且总和受控的分区域配额切分；绝不能拿各区独立计数、事后对账的方案去承诺严格全局配额。

会话历史可以采用与配额不同的恢复目标：产品或许能接受历史内容短暂不可用或声明的小范围 RPO 损失，同时对配额所有权维持更强一致性。把各存储的权衡单独写明，不要一刀切。

网关滚动发布时，先摘除新流接入、给在途流留出排空窗口，到期后在有界宽限内取消残余任务，并与负载均衡摘流和终止宽限期协同配置。[Kubernetes Pod 终止流程](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination-flow)提供了生命周期钩子，但应用层长连接平滑排空仍须自行实现并实测。

## 11. 度量真正可用的服务，而不只看 HTTP 状态码

以下指标为面试讨论用的拟议目标，并非实测成绩：

<div class="table-scroll" role="region" aria-label="AI 对话服务质量目标" tabindex="0">

| 指标 | 拟议目标或定义 | 关键限定说明 |
| --- | --- | --- |
| 准入协议响应 | 99.95% 的有界合法请求在 500 ms 内返回明确类型化决策 | 快速返回 503 满足协议响应，但不代表具备可用推理算力 |
| 合格准入可用率 | 在约定负载包络内至少 99.9% 获准进入 | 统计算力与配额服务拒绝；剔除真实额度耗尽与非法请求 |
| 首文本 token 延迟（TTFT） | 受支持负载下 p95 低于 2 秒 | 包含准入、排队与 Prefill；`created` 事件或心跳不算文本 token |
| 已受理生成完成率 | 已受理且非用户主动取消的生成中至少 99.5% 正常完成 | 仅剔除用户显式取消；断连清理、超时与节点崩溃一律算可见失败 |

</div>

把客户端观测的首 token 延迟与服务端边缘延迟分开统计，让网络开销清晰可见；同时监控队列老化时间、token 间隔延迟、总生成耗时、每秒输入输出 token、活跃序列数、GPU 显存、KV 缓存压力、批次构成以及慢消费者取消率。GPU 利用率打满且队列持续拉长，就是明确的过载信号。

配额正确性同样需要专属指标：预留滞留年龄、未决派发数、重复消耗尝试、超额准入数以及“扣了消息配额却无成功输出”的比例。看板里把 `quota_exhausted`、`rate_limited` 与 `capacity_exhausted` 彻底分开，笼统的 HTTP 429 总数掩盖了客户端和运维真正该采取的动作。

全链路用不透明 ID 串联准入、所有权、推理、取消与计量；严禁在普通基础设施日志中打印提示词正文、认证令牌或私有生成文本。合规删除与留存策略必须同时覆盖临时事件缓冲、待落盘缓冲、派生索引以及主历史表。

## 12. 50 分钟面试讲解节奏

前 5 分钟对齐纯文本对话、两种响应模式、配额规则与内容留存范围；接着 5 分钟算清并发流与 token 吞吐量；画完图 1 后讲清请求/SSE 事件契约以及客户端收到半截流时的处置。

中间 20 分钟集中深挖原子预留、幂等键、推理节点受理确认与取消传播，亲手走通“受理回执丢失”与“推理中途节点崩溃”两个场景；随后叠加会话历史、token 边界上下文与跨区域所有权；最后收束到容量拒绝、流式平滑排空，以及协议、准入、完成三类独立 SLI。

整套设计最终要做到：任何时刻从权威状态都能明确回答三个问题：这次请求对应哪一条逻辑生成、哪一次尝试当下仍有权继续算，以及它的消息配额预留此刻正处于占用、已消耗还是已释放。

## 延伸阅读

- [WHATWG: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)：SSE 分帧、事件类型、UTF-8 处理与重连字段规范。
- [RFC 6585, section 4](https://www.rfc-editor.org/rfc/rfc6585.html#section-4)：HTTP 429 限流状态码定义。
- [RFC 9110, Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3)：重试退避延迟响应头语义。
- [DynamoDB transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html)：区域原子事务与服务内置幂等窗口。
- [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html)：异步过期删除的行为边界。
- [Orca, OSDI 2022](https://www.usenix.org/conference/osdi22/presentation/yu)：面向生成式推理的迭代级调度。
- [PagedAttention, SOSP 2023](https://arxiv.org/abs/2309.06180)：大语言模型推理中的 KV 缓存显存分页管理。
- [gRPC cancellation](https://grpc.io/docs/guides/cancellation/)：取消信号传播与服务端处理器协作。
- [Kubernetes pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination-flow)：容器优雅停机与流量排空机制。
