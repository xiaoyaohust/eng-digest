---
title: "多门店生鲜库存系统设计：预占与对账"
description: "为 10 亿个门店与 SKU 组合提供库存查询，通过按门店分片的 SQL 预占库存，并将拣货结果与零售商 Feed 对账，避免重复扣减。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/inventory-system.zh-CN.png"
  alt: "多门店生鲜库存系统设计。按门店分片的预占、拣货与零售商结算。"
  width: 1200
  height: 630
---

顾客结账时，平台按当前估计为他预占了最后一盒鸡蛋，拣货员到店时货架却可能已经空了。几秒前，进店的顾客或许刚买走它。履约之后还有另一类问题：平台知道拣货员拿走了两盒，随后零售商的 POS Feed 也计入这两盒。如果两边各自扣减，系统看到的库存就会偏低。

这套设计分别维护零售商的库存估计、平台的订单承诺和拣货员的实际消耗。浏览走低延迟的 CQRS 读模型。结账在按门店分片的权威 SQL 上做条件预占。拣货结果、零售商 Feed 和库存修正共用同一套事务模型。变更提交后，通过流水和事务型 Outbox 发布完整的变更后镜像（after-image）。本文以多门店生鲜电商平台为蓝本，不代表任何一家公司的内部实现。

## 业务范围与需求

每笔订单只属于一家门店，因此库存决策可以放进一笔本地事务。门店商品用 `(store_id, sku_id)` 标识。零售商的本地 SKU 通过映射转换为平台的标准 SKU。UPC 可以标识多家门店销售的同一种商品，不能代替门店库存键。

线下顾客、POS 销售、WMS 调整、补货和其他销售渠道都能改变实物库存。平台能保证并发的内部承诺不超出当前符合条件的可用估计。实物短缺仍可能发生，因此需要为过时或未知库存、部分履约、外部调整和已接受订单的短缺制定处置策略。

加入购物车不占库存。结账时才创建 10 分钟的临时 `HOLDING` 预占。订单正式接受后转为 `ALLOCATED`，承诺持续到履约或经确认的取消。临时预占的 TTL 只适用于 `HOLDING`。

| 优先级 | 能力 | 要求 |
| --- | --- | --- |
| P0.1 | 浏览库存 | 查询单个 SKU 或批量查询 20 至 60 个 SKU，返回 `IN_STOCK`、`LOW_STOCK`、`OUT_OF_STOCK` 或 `UNKNOWN`，并附数量区间、置信度和新鲜度。 |
| P0.2 | 结账预占 | 用门店内的本地事务支持整单预占或部分预占，命令幂等，订单行 ID 稳定。 |
| P0.3 | 预占生命周期与订单/支付 Saga | 为已接受订单分配库存，在取消、支付失败或临时预占过期时释放，完成或部分履约后关闭。重试不产生重复或泄漏的预占。 |
| P0.4 | 多源摄入 | 规范化并排序 POS、ERP、WMS、补货和人工输入。核验完整性与结算覆盖，去重并阻止旧数据覆盖新状态。 |
| P0.5 | 拣货履约 | 记录 `FOUND`、`NOT_FOUND` 和 `PARTIAL_FOUND`，实拣量只扣一次，释放未履约的预占，并根据观察更新置信度或临时抑制。 |
| P1.1 | 称重商品与替代品 | 按顾客同意的容差或上限预占，按实重和部分履约结果结算，取得同意后原子交换同店预占。 |
| P1.2 | 对账 | 用带覆盖水位的权威快照比对。检查预占、待覆盖扣减和流水。修复有证据的漂移，对大差异隔离复核。 |
| P2.1 | 热门门店与 SKU | 用有界回源和准入控制处理读流量突增、快照风暴、缓存击穿和写竞争，保护结账。 |
| P2.2 | 运维与审计 | 管理门店在售商品、来源质量和缓冲量，支持审计、回放、修复、指标与告警。 |
| P3 | 范围之外 | 搜索和排序、定价及完整支付网关、路径规划、跨店原子订单、采购和仓储优化，以及 ML 模型训练。预测结果可以作为置信度信号。 |

以下指标是设计目标。

| 维度 | 目标或约束 |
| --- | --- |
| 可用性 | 浏览 99.99%，有效的 `UNKNOWN` 计入可用响应，新鲜度和准确率另行统计。预占 99.9%+。Leader 失去 quorum 时停止新增预占，Redis 和过时副本不能授权预占。 |
| 延迟 | 单 SKU p99 ≤ 80 ms。20 至 60 个 SKU 的批量查询 p99 ≤ 150 ms。本地预占 p99 ≤ 250 至 300 ms，不含支付和订单 RPC。提交后的读投影以 p95 ≤ 2 s 为容量规划目标。 |
| 一致性 | 预占、库存头寸、流水和 Outbox 在门店内的同一事务提交。每个门店 SKU 的条件预占可线性化，订单所有行在一个本地事务内决策。浏览、通知和外部同步允许异步收敛。 |
| 新鲜度 | 健康 Feed 以一分钟内为目标，取决于来源频率，读投影目标为几秒。有缺口、观测过时或覆盖存疑时给出 `UNKNOWN` 或 `LOW_CONFIDENCE`。结账采用更严格的时效和质量门槛。处理时间不能替代实物观测时间。 |
| 持久性 | 区域内同步写入多 AZ，持久化后才确认。原始 Feed 和 Outbox 可按至少一次投递回放，靠幂等保证效果。为异步跨区恢复明确 RPO 和 RTO。 |
| 安全 | 顾客可读门店在售商品和可用性。订单、支付与拣货权限按订单或派单校验。认证零售商 Feed，校验门店允许列表和 schema。限制内部数量和供应数据的暴露。 |
| 成本与正确性 | 分开统计实物缺货和内部超额承诺。权威预占不能依赖过时的读结果。外部造成的缺口要显式处置，保留历史和订单承诺。 |

## 容量估算

以 50,000 家门店 × 每店 20,000 个活跃 SKU = **10 亿个门店与 SKU 组合**为基线，流量集中在少数热门门店和商品。

| 工作负载 | 日量与均值 | 峰值规划 |
| --- | --- | --- |
| 浏览 | 8M DAU × 每天 100 次查询 = 800M 次/天，约 9,259 次/s | 10× ≈ 93K/s。按 **100K 次商品查询/s** 规划，每批 20 个 SKU 时约 5K 请求/s。每批 60 个可减少请求数，商品吞吐量相同。缓存命中率为 90% 时，KV 约承担 10K 次查询/s。 |
| 预占 | 2M 单/天 × 15 行 = 30M 行/天，约 347 行/s 和 23 单/s | 20× ≈ 6.9K 行/s 和 463 个订单请求/s。写负载主要来自预占头、预占行、库存头寸、流水、Outbox 和索引，远多于 HTTP 请求数。 |
| 已接受的库存变更 | 200M 次/天，约 2,315 次/s，含预占活动与外部变更 | 10× ≈ 23K/s。给 after-image 投影预留 25 至 40K/s。原始 Feed 和拣货观察单独建模，30M 条预占行不再重复计入。 |
| 全量快照 | 每店 20K 行。每店每天一份全量快照，合计 1B 行/天，约 11.6K 原始行/s | 一个覆盖 1,000 家店的零售商同时推送 20M 行，10 分钟处理完约需 33K 原始行/s。 |

按 100K 条结果/s、每条约 100 B 计，可用性查询约返回 10 MB/s 的载荷，另算 REST/TLS 开销。每条事件 250 B 时，200M 条/天约为 50 GB/天，峰值 23K 条/s 约为 5.75 MB/s，另算复制、序列化和较大的 after-image。主要压力来自队列容量与数据库竞争。

| 数据 | 体量与保留 |
| --- | --- |
| KV 服务视图 | 1B × 300 B ≈ 300 GB 原始数据，含复制、索引和其他开销约为 1 至 2 TB。 |
| SQL `inventory_position` | 1B × 400 B ≈ 400 GB 原始数据，加上在售商品、索引和副本达到 TB 级。 |
| 流水 | 50 GB/天，30 天 1.5 TB，一年 18.25 TB 原始数据，另算索引、WAL、副本和 after-image。保留 30 至 90 天热数据，并归档检查点与可回放事件。 |
| Kafka | 7 天 350 GB 原始数据，3× 复制约 1.05 TB，另算开销。在清理热日志后，按需要继续保留接收回执和水位，防止旧消息被重新应用。 |
| 预占 | 2M 个预占头/天 × 250 B ≈ 0.5 GB/天，30M 条预占行/天 × 220 B ≈ 6.6 GB/天，30 天合计约 213 GB 原始数据。 |
| 活跃临时预占 | 若每个 hold 都持续到 TTL 上限，23 单/s × 600 s，平均约 13,800 个，20× 突发约 278K 个。已分配订单按拣货时长单独估算。过期索引独立于历史数据清理。 |

如果全量快照让每行都更新自己的游标或新鲜度，写入和投影可能逼近 1B 行/天。200M 是常态已接受变更量，全量快照需要单独预算。分块、控制推送频率和经过验证的覆盖水位可以减轻写放大。缓存全部失效时，100K 的浏览峰值也需要有界回源。

## 整体架构

<figure>
  <a href="/images/system-design/inventory-system/architecture-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/architecture-zh.svg" width="440" height="848" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="浏览链路读取 Redis 和 KV。结账、拣货及通过校验的零售商 Feed 共用 SQL 写入路径。Kafka 中的已提交事件驱动服务视图投影和对账。" /></a>
  <figcaption>图 1：CQRS 浏览、按门店分片的写入与零售商 Feed</figcaption>
</figure>

API Gateway 区分顾客、拣货员和合作方身份，按门店路由，并执行批大小限制、幂等键、截止时间和限流。Availability Service 通过 Redis MGET 和 KV BatchGet 读取商品 after-image，再结合门店 Feed 健康度生成结果。部分超时只让对应 SKU 返回 `UNKNOWN`。候选替代品复用同一套可用性查询。

Inventory Write Service 是预占、分配、释放、拣货确认、Feed 应用和人工修正的统一入口。它按门店路由，在一个事务里提交库存头寸、预占或消耗明细、流水、Outbox 与幂等结果。浏览和库存命令走同步调用。订单直接从写服务确认预占结果，无需等待读投影。Checkout/Order 在库存事务之外协调支付 RPC。

合作方摄入服务先认证并持久暂存原始消息或快照，再映射商品和单位，验证 epoch、顺序和覆盖。接收确认只表示原始输入已经持久化。规范化、缺口检测、DLQ、背压、对账、分析和回放均异步运行。过期扫描也异步运行，每一笔实际释放仍通过权威写路径提交。

Outbox Relay 按至少一次语义把已提交事件发到 Kafka。Projection Worker 通过带版本的完整 after-image 更新 KV，并刷新或失效 Redis 条目。原始 Feed 和已提交事件可共用 Kafka 集群，分别使用独立 topic 和消费者池。对账读取来源证据、SQL 库存头寸和流水，再通过 Inventory Write Service 提交修正。读投影故障期间，只要写分片健康，权威预占就可继续。

## 库存语义与数据模型

### 从来源数量到 ATP

所有数量采用统一整数单位。`EACH` 按件计数。`WEIGHT` 用克或称重精度要求的更小单位。转换、容差与舍入都由服务端在进入库存写入前统一处理。

<figure>
  <a href="/images/system-design/inventory-system/quantities-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/quantities-zh.svg" width="440" height="520" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="POS 确认覆盖后，来源库存从 10 降到 8，待覆盖扣减从 2 归零。预占 3、缓冲 1，ATP 始终为 4。" /></a>
  <figcaption>图 2：可承诺量与待覆盖扣减</figcaption>
</figure>

| 数量 | 含义 |
| --- | --- |
| `source_qty` | 根据最近一次有效的权威快照或增量得到的估计。 |
| `unreflected_qty` | 平台已经实际消耗、但尚无证据证明已计入 `source_qty` 的待覆盖扣减。 |
| `reserved_qty` | 临时和已分配预占中，所有开放行尚未结清的预占量，包括正在拣货的数量。 |
| `safety_buffer_qty` | 根据延迟、历史缺货观察和门店质量设定的非负缓冲量。 |

`on_hand_est = source_qty - unreflected_qty`，即使估计为负也保留该值作为证据。`ATP = max(0, on_hand_est - reserved_qty - safety_buffer_qty)` 表示可承诺量。新增预占还要求商品在售，且通过来源新鲜度、质量和可用性检查。

当 `source=10, unreflected=2, reserved=3, buffer=1` 时，ATP 为 4。一旦 POS 证明它已计入这两件商品，就在同一事务中把 `source` 改为 8、`unreflected` 改为 0，ATP 仍为 4。保留两笔扣减会低估库存，提前清除待覆盖扣减则可能超额承诺。外部销售或修正导致现有预占出现缺口时，保留缺口信号并把受影响订单交给短缺流程处理。

### 门店权威库存状态

```text
store_assortment(store_id,sku_id,active,category_id,
                 substitution_group_id,uom,unit_scale,
                 min_step_qty,min_order_qty,max_order_qty,
                 low_stock_threshold,default_tolerance_pct,
                 policy_version)
  PK(store_id,sku_id)
  IDX(store_id,substitution_group_id,active,sku_id)
inventory_position(store_id,sku_id,stream_id,
                   source_qty,unreflected_qty,reserved_qty,
                   safety_buffer_qty,source_epoch,
                   source_cursor,physical_as_of,
                   confidence, suppression_until,
                   version,updated_at)
  PK(store_id,sku_id)
feed_profile(store_id,stream_id,authority_mode,
             source_id,epoch,state,stale_after_sec,
             last_covered_cursor,last_seen_at,
             last_complete_snapshot_at,ownership_epoch,
             health_version)
  PK(store_id,stream_id)
ingest_receipt(store_id,stream_id,epoch,upstream_event_id,
               sku_id,payload_hash,decision,processed_at)
  PK(store_id,stream_id,epoch,upstream_event_id,sku_id)
snapshot_batch(store_id,stream_id,epoch,snapshot_id,
               as_of_cursor,as_of_ts,expected_parts,
               received_parts,state,manifest_ref)
  PK(store_id,stream_id,epoch,snapshot_id)
feed_ingest_job(store_id,ingest_id,stream_id,epoch,raw_ref,
                state,accepted_count,processed_count,
                quarantined_count,created_at,updated_at)
  PK(store_id,ingest_id)
```

同一时刻，每个门店 SKU 只有一个标准的实物库存来源。其他流只能提供观察或明确不重叠的事件。`INCLUSIVE` 来源计入平台销售，因此必须提供可核验的结算证据或游标覆盖。`EXCLUSIVE` 来源不含平台销售，要持续保留待覆盖扣减，直到完成有证据的基线交接。`UNVERIFIED` Feed 只能保守降级，无法证明结算覆盖。

`source_epoch` 在显式重建基线或切换权威来源时变化。`source_cursor` 按外部来源自己的合同定义事件顺序。`position.version` 则对每个门店 SKU 独立递增，预占、消耗、拣货反馈、来源数据应用和策略变更都会推进它。新鲜度取自已核验的实物观测 `as_of`，Kafka 的处理时间不能替代它。策略约束置信度和缓冲变化。即使 `suppression_until` 到期，判定有货仍须依靠新鲜来源证据。

`feed_profile.state` 可为 `HEALTHY`、`GAP`、`DEGRADED` 或 `DISABLED`。结账在同一个事务里检查权威门槛，并要求 epoch 一致。尚未初始化的 SKU 视为 `UNKNOWN`，不能接受强一致预占。状态或 epoch 变化时递增 `health_version`，写入独立的健康度 after-image，包含 `stream_id` 与 `health_version`，允许 `sku_id` 和 `position_version` 为空。健康度投影按 `quality_version` 做 CAS。`last_seen_at` 只反映连接。只有已核验的实物证据才能推进观测时间，例如明确覆盖当前 SKU 的完整快照或确认覆盖到指定游标的记录。

### 预占、消耗与幂等命令

```text
reservation(store_id,reservation_id,order_id,attempt_id,
            actor_id,state,expires_at,allocation_deadline,
            version,created_at,updated_at)
  PK(store_id,reservation_id)
  UNIQUE(store_id,order_id,attempt_id)
  UNIQUE(store_id,order_id)
    WHERE state IN ('HOLDING','ALLOCATED')
  IDX(store_id,state,expires_at,reservation_id)
  IDX(store_id,state,allocation_deadline)
reservation_line(store_id,reservation_id,line_id,sku_id,
                 requested_qty,min_acceptable_qty,
                 max_acceptable_qty,initial_reserved_qty,
                 held_qty,fulfilled_qty,disposition,
                 replacement_of_line_id,sale_ref,version)
  PK(store_id,reservation_id,line_id)
  IDX(store_id,sku_id,disposition)
  UNIQUE(store_id,sale_ref) WHERE sale_ref IS NOT NULL
consumption(store_id,sale_ref,sku_id,reservation_id,
            line_id,physical_qty,source_covered_qty,
            state,updated_at)
  PK(store_id,sale_ref)
  IDX(store_id,sku_id,state)
command_result(store_id,caller_id,op_id,
               request_digest,result,created_at)
  PK(store_id,caller_id,op_id)
```

预占从 `HOLDING` 转为 `ALLOCATED`，完整或部分履约后进入 `CLOSED`。实际拿走商品前取消，可进入 `CANCELLED`。临时预占到期则进入 `EXPIRED`。分配截止时间用于触发核查和补偿。已经发生实物消耗的订单进入终态时，保留实拣量和待覆盖扣减。

预占行状态包括 `OPEN`、`FULFILLED`、`PARTIAL`、`NOT_FOUND`、`RELEASED`、`UNAVAILABLE` 和 `REPLACED`。只有 `OPEN` 行可以有正的 `held_qty`。`initial_reserved_qty` 记录初始预占量，追加预占会修改 `held_qty` 并追加流水。确认拣货时清掉剩余预占，同时记录 `fulfilled_qty`。预占头和预占行在同一事务校验。稳定的 `line_id` 支持重复 SKU、替代品和重试。`UNIQUE(order_id,sku_id)` 会把不同的订单行误当成同一行。

每条消耗行预分配稳定的 `sale_ref`，供拣货端和零售商关联结算。POS 可以先创建一条 `physical_qty=NULL` 的消耗记录。`source_covered_qty` 是已证明计入标准来源的绝对数量，多次收到同一回执也不累加。已知实拣量时，该行的待覆盖扣减为 `max(0, physical_qty - source_covered_qty)`。覆盖量冲突时标记复核，缺少证据时保留扣减。消耗状态包括 `PENDING_COVERAGE`、`COVERED`、`REVIEW` 和 `REVERSED`。冲销需要明确证据。

`reserved_qty` 等于该 SKU 所有开放行的 `held_qty` 之和。`unreflected_qty` 等于已消耗但尚未覆盖的贡献量之和。预占、释放和来源变更由同一写入主体维护这两个汇总。按业务重试窗口保留 `command_result`，同时保留稳定的 order/attempt 结果，避免过期后把历史重放当成新命令。

数量字段和 `unit_scale` 使用整数，通常为 `BIGINT`。Order 单独用定点数处理金额。时间戳用 UTC，租约以数据库时间为准。置信度可用定点值或校准后的等级，不参与精确数量计算。统一锁序为按稳定键锁配置和 Profile 门槛，再锁预占头和行，随后按 `sku_id` 排序锁库存头寸，最后锁住同 SKU 下的消耗记录。Feed 写入不取预占头锁。即使生命周期命令不改变数量，也保留命令结果和审计事件，必要时写零变更量的流水。

Checkout/Order 在 Inventory DB 之外持久记录自己的尝试状态。

```text
checkout_attempt(order_id,attempt_id,store_id,
                 payment_auth_id,reservation_id,
                 state,version,last_error,updated_at)
  PK(order_id,attempt_id)
```

该记录跟踪支付授权、预占、订单持久化和分配、`PICKING`、`FULFILLED` 或 `CAPTURED`，以及补偿步骤。各个 RPC 靠稳定的操作键独立重试。

### 流水、Outbox 与回放

```text
inventory_ledger(store_id,sku_id,position_version,
                 event_id,event_type,op_id,
                 source_stream,source_epoch,source_cursor,
                 source_event_ts,ingested_at,
                 order_id,reservation_id,line_id,sale_ref,
                 source_delta,reserved_delta,debit_delta,
                 after_state,reason,actor)
  PK(store_id,sku_id,position_version)
  UNIQUE(store_id,event_id)
  IDX(store_id,sku_id,ingested_at)
inventory_outbox(store_id,event_id,sku_id,
                 position_version,payload,state,
                 next_retry_at,created_at)
  PK(store_id,event_id)
  IDX(store_id,state,next_retry_at)
inventory_checkpoint(store_id,sku_id,position_version,
                     state_ref,created_at)
  PK(store_id,sku_id,position_version)
```

每次接受的库存头寸变更都递增版本，同时写入含变更量和结果状态的流水，以及含完整 after-image 的 Outbox 条目。一笔事务涉及多行时，每个受影响 SKU 只发一份最终 after-image。稳定的事件 ID 支持重试。过时或重复的输入可记录接收回执，无需递增库存头寸版本。Relay 收到消息代理 ACK 后才标记已发送，因此中间崩溃可能造成可安全处理的重复投递。

检查点和流水水位支持审计和恢复。预占与消耗明细仍然是工作流的权威记录，单靠数量增减无法重建完整生命周期。回放要抑制线上副作用，并通过同一版本门槛，让 after-state 重建与持续写入安全合并。

### 服务视图与缓存

```text
store_sku_view (KV)
  PK = (store_id,sku_id) [hash of pair]
  active,substitution_group_id,uom,min_step_qty,
  low_stock_threshold,source_qty,unreflected_qty,
  reserved_qty,safety_buffer_qty,confidence,
  physical_as_of,suppression_until,stream_id,
  source_epoch,position_version,projected_at
store_feed_health_view (KV)
  PK=(store_id,stream_id)
  health_state,epoch,quality_version,observed_at
Redis: avail:{store_id}:{sku_id}
  value=after-image + position_version + cached_at
Redis: feed_health:{store_id}:{stream_id}
Redis: substitutes:{store_id}:{group_id}:{policy_version}
```

KV 存储最新 after-image。浏览在读取时结合在售状态、实物观测时间、置信度、健康度 epoch、抑制状态和 ATP 区间推导可用状态。Redis 保存原始时间戳和版本，让新鲜度可以随时间到期。顾客只看到状态、区间、置信度和观测时间，内部来源数量和预占量不对外暴露。

每个门店 SKU 单独缓存，使用 pipeline/MGET，并为库存少或新鲜度弱的数据设置短 TTL，配合抖动与 single-flight。批量结果由服务聚合，无需缓存所有 SKU 组合。KV 只接受更高的 `position_version`。Redis 原子比较版本或保留水位，防止晚到事件和旧回填让数据倒退。门店 Feed 健康视图较小，有独立版本和 epoch 校验。缺少健康证据时返回 `UNKNOWN`。

### 存储选型与区域写入归属

写库选择按 `store_id` 分片的 PostgreSQL 或 MySQL 兼容数据库，也可用按门店共置的分布式 SQL。典型订单的 15 行可以在一笔事务内维护预占、明细、约束、幂等、流水和 Outbox。SQL 便于固定锁序、原子失败和审计 JOIN。显式分片需要维护路由、再均衡、故障切换和热店迁移。分布式 SQL 可以统一扩容和运维，跨 range 或跨区域共识则可能增加 p99。先实现门店逻辑共置，再按压测和团队条件选型。

Dynamo 风格的事务型 KV 可以实现单 SKU 条件预占和有界的 15 项事务。多类状态记录、对账 JOIN、事务条数和体积限制、热点分区、TTL 清理则需要额外的访问模式和表。Cassandra LWT 支持逐行 CAS，普通批处理无法满足多分区原子要求。只涉及单 SKU 的业务适合考虑条件 KV。Redis Lua 可以原子修改计数器，但持久订单、流水、回放和外部水位仍需要权威正本。

读侧选择多副本的 Dynamo 风格 KV，支持组合键散列、BatchGet 与条件写入。Cassandra、Scylla 或 Bigtable 也适合 10 亿个点查键。如果用 Cassandra，需要有序的逐键单写者加回放 fencing，或使用 LWT 等 CAS。客户端时间戳不能代替版本门槛。按预期更新量压测 LWT。较小规模可以从 SQL 副本批量读取。到 100K 次商品查询/s 时，独立视图能隔离写负载，代价是投影延迟和额外存储。Kafka 或 Pulsar 支持分区顺序和回放。吞吐与回放满足要求时，也可以用托管持久队列。Outbox 补上数据库提交与消息发布之间的故障窗口。

每店只有一个归属区域的写入主体，区域内多 AZ 同步复制，并用 leader fencing 隔离旧主。失去 quorum 时停止新写入，读侧可安全降级。异步跨区恢复可设 RPO ≤ 5 分钟、RTO ≤ 30 分钟，具体要压测。提升新主前隔离旧主，核对已确认的供给和订单水位后再开放写入。全局 RPO=0 需要同步跨区持久化，会付出延迟和网络分区时可用性的代价。跨店购物篮可拆成子单，由 Saga 协调，超出单店原子事务范围。

## 外部 API

顾客读取、Checkout/Order、已派单拣货员、获得授权的零售商和运维使用不同权限。幂等范围为 `(store, caller, op_id)`。同一键用于不同载荷时返回冲突。服务端验证 TTL、数量、单位和操作者，并使用数据库时间。返回数量时注明 `canonical_uom`。

```text
GET /v1/stores/{s}/items/{sku}/availability
POST /v1/stores/{s}/availability:batchGet
  {sku_ids:[...]} max 60 (example)
  -> items[{sku_id,status,qty_bucket,confidence,
            physical_as_of,reason,view_version}]
POST /v1/stores/{s}/reservations
  {order_id,attempt_id,op_id,mode:PARTIAL|ALL_OR_NOTHING,
   items:[{line_id,sku_id,requested_qty,uom,
           min_acceptable_qty,max_acceptable_qty}]}
  -> {reservation_id,state,expires_at,version,
      reserved_lines:[...],unavailable_lines:[...]}
GET /v1/stores/{s}/reservations/{r}
POST /v1/stores/{s}/reservations/{r}:allocate
  {order_id,expected_version,op_id}
POST /v1/stores/{s}/reservations/{r}:release
  {line_ids?,reason,expected_version,op_id}
POST /v1/stores/{s}/reservations/{r}/pick-results
  {line_id,pick_op_id,expected_line_version,
   outcome:FOUND|PARTIAL_FOUND|NOT_FOUND,actual_qty,
   uom,finalize, sale_ref?}
POST /v1/stores/{s}/reservations/{r}:close
  {op_id,expected_version}
GET /v1/stores/{s}/items/{sku}/substitutes
POST /v1/stores/{s}/reservations/{r}:replace
  {original_line_id,new_line_id,new_sku_id,
   qty,uom,consent_ref,op_id,expected_version}
POST /v1/retailer/stores/{s}/events
  {stream_id,epoch,events:[{upstream_event_id,
   sku_id,kind,source_cursor,prev_cursor?,as_of,
   qty_delta?,sale_ref?,covered_qty?}]}
  -> 202 {ingest_id,accepted_count}
POST /v1/retailer/stores/{s}/snapshots
  {stream_id,epoch,snapshot_id,as_of_cursor,as_of,
   manifest_ref,expected_parts}
GET /v1/retailer/ingests/{id}
  -> RECEIVED|APPLIED|PARTIAL|QUARANTINED
POST /v1/ops/stores/{s}/reconcile
  {stream_id,snapshot_id,reason,op_id}
GET /v1/ops/stores/{s}/items/{sku}/position
  -> {source_qty,reserved_qty,unreflected_qty,
      ATP,source_cursor,confidence,version,drift}
```

`PARTIAL` 预占需要在结账时明确接受。释放被拒绝的已预占行，并报告不可用行。分配确认订单并延续预占。拣货确认记录实际消耗，同时释放未使用的预占量。关闭要求所有行已进入终态。摄入接口 HTTP 202 只确认持久暂存。快照合同明确覆盖范围与完整性，以及何时可把缺失商品视为零库存。

## 核心流程

### 浏览库存可用性

一个有 20 至 60 个 SKU 的页面按组合键批量读取缓存，未命中的项用有界的 KV BatchGet 回源，再按门店和来源流获取健康度。点查用完整的键，例如 `BatchGet([{store_id:123,sku_id:1},...])`。按请求顺序返回。宽列数据库同样用完整主键做有界并行查询。

按顺序判定状态。未在售商品返回 `OUT_OF_STOCK`，原因为 `INACTIVE`。数据未初始化、epoch 不匹配、Feed 缺口、观测过时或置信度不足时返回 `UNKNOWN`。可信的近期缺货可返回 `OUT_OF_STOCK` 或 `LOW_STOCK`，原因为 `RECENT_NOT_FOUND`。其余情况按 ATP 判断，零为 `OUT_OF_STOCK`，正数且不超过 `low_stock_threshold` 为 `LOW_STOCK`，更高则为 `IN_STOCK`。数量区间按 UOM 和最小步长划分。顾客请求 3 件时，结账仍会重新做权威判断。

```text
Update store_sku_view[(store_id,sku_id)]
  SET all fields = incoming_after_image
  IF attribute_not_exists(position_version)
     OR position_version < incoming.position_version
```

Kafka 可用 `(store,sku)` 作为已提交事件的键。完整 after-image 的版本 13 可以直接覆盖 11，之后晚到的 12 不会让库存回退。只做缓存失效时，延迟到达的旧回填可能污染缓存，通过版本校验可挡住它。分别跟踪实物观测年龄和投影延迟。用带版本的检查点或快照配合已提交事件尾部重建，期间写入可继续。

Redis 故障时合并重复请求并限制 KV 回源，优先保障购买和商品详情流程。KV 中单个商品超时只返回该项 `UNKNOWN`，批内其他商品正常返回。投影落后或观测过时会使信号降级。即使故障，100K 次商品查询/s 的峰值也不能转给权威 SQL。约 5K 批量请求/s、90% 命中率下，KV 约承担 10K 次读取/s。用短时本地缓存、single-flight 和门店间公平调度。延迟预算可暂按网关 10 至 20 ms、并行缓存和查询 30 至 80 ms、聚合 20 ms 估算。实际监测 p99、部分 `UNKNOWN`、命中率、延迟、过时结果及误报有货或缺货。

### 结账预占与部分预占

Checkout 使用稳定的订单、尝试和操作 ID，并持有有效的支付授权。Inventory 校验权限、在售状态、UOM 和数量，把重复 SKU 聚合计算，同时保留各自订单行 ID，再路由到门店 leader。发现旧命令时，先比对请求摘要，再返回已持久化的决策。活跃订单的唯一约束阻止第二笔并行尝试。

先锁权威配置门槛和预占头，再按 `sku_id` 排序锁库存头寸。校验新鲜度、置信度、抑制状态和 epoch，按固定的行顺序分配可承诺量。`ALL_OR_NOTHING` 模式下，只要有一行不满足，就持久化零预占的决定。`PARTIAL` 模式逐行在允许区间内选定明确数量，或标记为不可用。写入接受的预占行、递增版本，并同时提交 `HOLDING` 预占头、`RESERVE` 流水、Outbox 和命令结果。到期时间为数据库当前时间加 10 分钟。全部失败时也持久化零预占结果，可选用 `CANCELLED` 预占头记录。

```sql
BEGIN;
-- command_result and header: idempotency/unique order
-- check profile state, epoch, assortment and UOM
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id IN (:sku_ids)
ORDER BY sku_id FOR UPDATE;
-- validate all/partial plan before writing
UPDATE inventory_position
SET reserved_qty=reserved_qty+:q,
    version=version+1, updated_at=now()
WHERE store_id=:s AND sku_id=:sku
  AND source_epoch=:validated_epoch
  AND source_qty-unreflected_qty-reserved_qty
      -safety_buffer_qty >= :q;
-- affected rows=1, otherwise retry/UNAVAILABLE
-- INSERT reservation_line(held_qty=:q,...)
-- ledger+outbox after-image, command_result
COMMIT;
```

若 ATP=1，先读再无条件更新会让两个请求都看到同一件库存。排序加锁配合条件更新，让结账和 POS 写入按顺序执行。单 SKU 也可以直接用一条条件更新。配置和 Profile 更新需要兼容的锁或 epoch 门槛，防止用已失效的资格放行。

当 `source=8, unreflected=2, reserved=3, buffer=1` 时，ATP 为 2。A 预占 2，把 `reserved` 提高到 5，ATP 降到 0。B 再申请 1 件会失败。如果随后线下销售使来源数量降到 6，估计 on-hand 为 4，含缓冲的缺口为 2。保留 A 的承诺，把短缺转给订单处置。

加购物车就占库存，会让放弃结账的顾客长期占住稀缺品。Redis 锁加非事务写入可能在锁租约过期后失去互斥。Redis `DECR` 加异步 SQL 写入会让计数、持久订单和权威记录脱节。释放、拣货和替代都采用相同锁序。Feed 写入锁 SKU，无需回头获取预占头锁。

ACK 丢失时，用相同 `op_id` 返回持久结果。死锁或序列化冲突回滚整笔事务并有界退避。支付或订单停滞由生命周期处理。失去 quorum 时拒绝新增预占。过时或未知的来源可能返回 `UNAVAILABLE` 或 `UNKNOWN`，即使货架上还有库存。产品可推荐替代品，或提供明确无强库存保证的其他流程。约 463 个峰值订单/s × 15 行，需要规划潜在的 6.9K 行更新/s。缩短锁持有时间，预先规范化输入，批量写流水，对购物篮和重试设上限。极热 SKU 仍要在单行上串行处理，需通过准入控制保护。

### 预占生命周期与支付 Saga

<figure>
  <a href="/images/system-design/inventory-system/lifecycle-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/lifecycle-zh.svg" width="440" height="664" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="支付授权后建立 10 分钟临时预占。订单正式分配后，预占持续到履约或确认取消。过期释放只针对临时预占。" /></a>
  <figcaption>图 3：结账预占、预占状态与支付 Saga</figcaption>
</figure>

持久化结账尝试记录，在顾客同意的上限内做预估金额授权，申请预占，再确认购物篮或接受部分结果。以 `PENDING_INVENTORY` 创建订单，调用 `:allocate`，确认后标记 `ACCEPTED` 并进入 `PICKING`。确认拣货时记录实拣量并释放剩余预占。所有行进入终态后关闭预占，按实际金额扣款。先做支付授权可以容纳称重、替代和部分履约带来的金额变化。库存不足时撤销或调整授权，必要时在拣货前更新授权。先预占再授权也可行，可减少无货时的支付会话，代价是等待支付期间占用库存。

分配锁定预占头，检查幂等结果、`HOLDING`、`expires_at > DB now()`、`expected_version`、订单与尝试 ID。转为 `ALLOCATED`，实物库存和已预占量保持原值。确认分配成功后才接受订单。过期扫描和分配竞争同一个锁。若过期先完成，取消订单并撤销授权。若分配先完成，临时过期扫描就不能释放。分配响应丢失时，查询预占并重试同一操作。

释放时锁住预占头、验证操作，再按 SKU 排序锁库存头寸，释放选中的 `OPEN` 行。将 `held_qty` 清零并标记 `RELEASED`，保留实拣量和待覆盖扣减。消费前，预占头可进入 `CANCELLED` 或 `EXPIRED`。已有部分消耗时，须处理完其他行才能关闭，取消订单和退款由 Order 处理。

```sql
SELECT reservation_id FROM reservation
WHERE store_id=:s AND state='HOLDING'
  AND expires_at<=now()
ORDER BY expires_at LIMIT 200;
```

```sql
SELECT * FROM reservation WHERE store_id=:s
  AND reservation_id=:r FOR UPDATE;
-- verify HOLDING && expires_at<=DB now
SELECT line_id,sku_id,held_qty FROM reservation_line
WHERE store_id=:s AND reservation_id=:r
  AND disposition='OPEN' ORDER BY sku_id,line_id;
UPDATE inventory_position SET reserved_qty=reserved_qty-:h,
  version=version+1
WHERE store_id=:s AND sku_id=:sku AND reserved_qty>=:h;
-- set line held=0, RELEASED; header EXPIRED;
-- ledger/outbox and idempotent result in same tx
```

从时间索引选候选项，并在加锁事务中重新核验状态与数据库时间。扫描可用小批量的 `FOR UPDATE SKIP LOCKED` 或时间桶。分片内跨门店扫描可以加 `(state,expires_at,store_id,reservation_id)` 索引，或按分片归属用时间轮。Redis TTL 或直接删除记录都不能替系统减少 `reserved_qty`。`allocation_deadline` 监控任务检查权威订单和拣货状态，只有明确取消且未开始拣货才释放已分配量。拣货中或状态不明时升级处置。

| 故障 | 恢复 |
| --- | --- |
| 授权成功，预占失败 | 撤销授权。若顾客接受部分购物篮，按需要调整授权。 |
| 预占成功，订单创建失败 | 幂等释放，以临时过期作为兜底。 |
| 待确认订单分配失败 | 确认实际结果后取消订单并撤销授权。 |
| 网络分区或 RPC 响应丢失 | 查询持久状态，用同一个键重试，确保只有一笔订单和一笔预占。 |
| Saga Worker 故障或过期扫描落后 | 从 `checkout_attempt` 恢复，配合退避、Outbox 和对账。有界分批扫描。释放延迟只会暂时降低 ATP。 |
| 已消耗实物之后扣款失败 | 重试扣款、追缴款项或进入退货流程。只有经核验的退货或补货才能改变库存。 |

支付授权和扣款都是外部副作用，库存事务回滚无法撤销它们。Saga 不会把 Payment 纳入库存 SQL 事务。释放和关闭检查预期版本，并保留终态记录。每天 2M 笔订单、突发上界约 278K 个临时预占头时，部分索引和按时间桶分工的 Worker 能让正常分配和释放避开历史扫描。为各依赖设置截止时间、重试预算和熔断。监控孤儿预占、过期积压及年龄、分配逾期、补偿次数及授权和扣款差异。

### 多源 Feed、快照与结算覆盖

<figure>
  <a href="/images/system-design/inventory-system/feeds-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/feeds-zh.svg" width="440" height="622" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="先验证权威来源和 epoch，再检查增量连续性或快照完整覆盖。迟到的快照不能覆盖更新的外部游标。内部库存版本为已提交的 after-image 排序。" /></a>
  <figcaption>图 4：Feed 权威模式、快照与有序增量</figcaption>
</figure>

认证合作方并校验门店归属，再对已持久暂存的载荷返回 `202 RECEIVED`。规范化本地商品和单位，提取标准门店 SKU、UOM、来源、epoch、游标、观测时间和结算证据。若用整店序列，先校验门店流连续性，再推导每个 SKU 上一个相关游标。同一 SKU 两次事件的序号不连续可能完全合理，中间可能是其他 SKU 的事件。若来源提供逐 SKU 序列，则直接检查连续性。无法提供可靠顺序的 Feed 只能提供保守快照或观察信号。

应用增量时，通过 `ingest_receipt` 对相同载荷返回原决策，同一个上游 ID 携带不同内容时隔离。锁住权威来源门槛和库存头寸，应用新的连续增量，销售为负、补货为正，再推进游标。只有可信证据才能更新实物观测时间。没有新证据时保留原时间并降级质量。收到应用确认前，先提交回执、库存头寸版本、流水和 Outbox。若结算事件的数量已经覆盖，它仍可证明待覆盖扣减已计入来源，但不能再次应用增量。

```sql
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id=:sku FOR UPDATE;
-- source epoch must match feed_profile;
-- validate prev/relevant cursor, stable receipt
UPDATE inventory_position
SET source_qty=source_qty+:delta,
    source_cursor=:cursor,physical_as_of=:as_of,
    version=version+1
WHERE store_id=:s AND sku_id=:sku
  AND source_epoch=:epoch
  AND source_cursor=:expected_prev;
-- update receipt, consumption coverage if applicable,
-- ledger + outbox after-image atomically
```

快照需要签名或已验证清单，包含范围、分块、校验和检查、`as_of_cursor`、观测时间、全量或部分标识和覆盖规则。先暂存所有分块，再逐行将覆盖游标和当前游标比较。新快照只有在覆盖经过核验时才能更新 `source_qty`，同时保留活跃预占、未证实覆盖的扣减和近期抑制。只在同一事务中清除已验证覆盖的扣减。旧快照可以作为历史对账基线，随后回放已验证增量。只有明确声明全范围覆盖且缺失即为零时，才能把缺行按零处理。否则显示 `UNKNOWN`，或保留旧证据直到过时。

全店快照分 SKU 处理，让结账可在短事务之间继续。快照屏障期间缓冲后续增量，仅在水位能证明覆盖时跳过旧增量。各 SKU 可暂时有不同的观测时间。所有相关行已应用或核验后，才推进全店完整覆盖水位。发现缺口时把 Profile 设为 `GAP`，缓冲未来事件，并请求找回缺失消息或使用已验证快照重建基线。

当 `source_qty=10, reserved=2, unreflected=0` 时，履约两件会释放这笔预占，并把 `unreflected` 设为 2，估计 on-hand 为 8。POS 提交该笔销售并证明同一个 `sale_ref` 覆盖两件后，将 `source_qty` 设为 8，并原子清除已覆盖扣减。估计 on-hand 仍为 8。若保留旧扣减，估计会错误地变为 6。

在 SKU 锁内，只有增量已经应用或快照证明相应销售或游标已覆盖时，才记录绝对 `source_covered_qty`。把新旧贡献量之差计入待覆盖扣减，并原子提交来源数量、覆盖、扣减、版本、流水和 Outbox。POS 先到时，可在 `physical_qty` 为空的情况下先记录覆盖。若零售商的快照不列出销售引用，也可以用严格的 `sale_ref` 到游标映射以及快照确实覆盖至该游标的证据。仅靠时钟判定先后无法证明覆盖。覆盖不明时保留扣减并触发调查。`EXCLUSIVE` 来源必须保留待覆盖扣减，直至经过验证的交接或适用的结算合同生效。长期积累且没有可信修正来源时，需要降级或人工复核。

POS 和 WMS 的补货消息可能来自同一次实物操作。只有影响按合同明确不重叠的来源才可以叠加。早于拣货缺货观察的快照不能解除近期抑制。外部游标与内部版本各自独立。默认逐行记录覆盖，即使数量没有变化。跳过未变行写入需要证明同一截面的完整覆盖，增量门槛能使用已完成的水位，并且实物新鲜度可以安全推导。

对重复销售使用回执和游标门槛。乱序或缺口触发缓冲、回放或签名快照重建。来源长期中断后，信号会过时为 `UNKNOWN`，并停止接受新预占。重置来源时显式切换 epoch，验证基线后再开放预占。保留活跃预占和扣减，显式迁移结算覆盖。无效 schema、未映射商品或异常变更进入隔离。负库存估计保留为漂移证据，必要时暂停新增预占或进入复核。分别监控原始积压、DLQ 和实际应用延迟。

平时每天 200M 个已接受变更、峰值约 23K/s。另需支持 10 分钟内处理 20M 快照行，约 33K 原始行/s。需要顺序的原始和规范化事件按门店与来源分区，采用独立消费者池、零售商和门店配额、有界写入与批量差异查询。不同 SKU 和来源可以并行。20K 个 SKU 的快照拆成小事务处理。已提交 topic 按组合键分区，投影按版本校验。跟踪接收到应用的延迟、缺口、epoch 变化、过时比例、扣减未覆盖的时长和快照进度。

### 拣货反馈与实际消耗

<figure>
  <a href="/images/system-design/inventory-system/picking-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/picking-zh.svg" width="440" height="658" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="拣货先到时记入待覆盖扣减，POS 覆盖后清除。POS 先到时先保存覆盖证据，随后确认拣货。两条路径使用同一个 sale_ref 并收敛到相同结果。" /></a>
  <figcaption>图 5：拣货反馈与两种到达顺序下的 POS 覆盖</figcaption>
</figure>

扫码和 `FOUND`、`PARTIAL_FOUND`、`NOT_FOUND` 观察用于更新置信度与抑制状态。到拣货确认时，服务才记录实物拿走的数量。验证派单权限、`ALLOCATED` 预占头、`OPEN` 行、UOM、`pick_op_id` 和预期行版本。实际数量须符合顾客同意的范围和剩余预占，超出时先补充预占或减少实拣量。

依次锁预占头、行、库存头寸和稳定 `sale_ref` 对应的 `consumption` 记录。读取已验证覆盖并计算 `new = max(0, actual - covered)`。若此前只有覆盖记录，旧贡献量为零。`reserved_qty` 减去该行全部预占，`unreflected_qty` 增加 `new - old`。记录实物消耗量、消耗状态、零 `held_qty`、实拣的 `fulfilled_qty`，以及 `FULFILLED`、`PARTIAL` 或 `NOT_FOUND`。有证据时调整置信度和抑制，与版本、流水、Outbox 和命令结果一起提交。所有行进入终态后关闭，Order 按实际金额扣款。

```sql
SELECT * FROM reservation_line
WHERE store_id=:s AND reservation_id=:r AND line_id=:l
FOR UPDATE;
-- validate ALLOCATED, OPEN, expected_line_version
SELECT * FROM inventory_position
WHERE store_id=:s AND sku_id=:sku FOR UPDATE;
SELECT * FROM consumption
WHERE store_id=:s AND sale_ref=:sale FOR UPDATE;
-- compute :debit_change using verified source coverage
UPDATE inventory_position
SET reserved_qty=reserved_qty-:held,
    unreflected_qty=unreflected_qty+:debit_change,
    version=version+1
WHERE store_id=:s AND sku_id=:sku
  AND reserved_qty>=:held;
-- line held=0, fulfilled_qty=:actual, disposition;
-- consumption, ledger/outbox, idempotent result
```

当 `source=12, unreflected=0, reserved=5, buffer=1` 时，ATP 为 6。本单预占 3，另一单预占 2。拣货员只找到 2 件，确认后 `reserved=2`、`unreflected=2`，因释放未履约的 1 件，ATP 升为 7。POS 结算再把 `source` 设为 10、`unreflected` 设为 0，ATP 仍为 7。如果一件都没找到，释放本单的 3 件，降低置信度或暂时抑制，保留来源数量和其他订单的预占。

先收到拣货确认时，待覆盖扣减保留到 POS 覆盖抵达。POS 先到时，来源已扣，原预占仍在，可能临时让 ATP 偏低。之后的拣货确认释放该预占，仅增加未覆盖的扣减。两种顺序最终结果相同。重复确认返回第一次结果，终态行不能继续增加实拣量。取消与拣货确认竞争同一组预占头和行锁。

按不同订单和订单行记录可信的 `PICK_NOT_FOUND` 证据，使用 `(store,sku,ingested_at)` 索引或有界的异步时间窗。首次未找到可临时给出 `LOW_STOCK`、`UNKNOWN` 或抑制。多次未找到或经验证的盘点可支持提高缓冲量或封锁新增预占。获得权威证据后逐步恢复。扫码可以提高置信度，提高来源数量则需要可靠盘点。置信度是经过校准的信号，无须假设它是精确概率。

实物消耗后的取消或退款只释放剩余预占。经核验的实物退回可以修正尚未覆盖的净消耗，已覆盖后的退回则依赖可信的来源补货或对账。即使拣货超出授权，也要记录实取量和由此造成的缺口。离线拣货端持久化自己的操作 ID 和预期版本。结果未知时保持待处理并查询或重试，数据库故障时禁止未经验证的追加预占。修正保留审计轨迹。每天 30M 行、每秒数千笔峰值确认，采用单店短事务、固定锁序和批量结果。观察统计异步执行。监测找到率、部分履约率、超拣、缺口、未覆盖扣减年龄、重复命令，以及实际与计划数量差异。

## 称重、替代与对账

### 称重容差与原子替代

<figure>
  <a href="/images/system-design/inventory-system/repair-zh.svg" title="查看原尺寸图"><img src="/images/system-design/inventory-system/repair-zh.svg" width="440" height="568" loading="lazy" decoding="async" style="width: 540px; max-width: 100%; height: auto; margin-inline: auto;" alt="按顾客同意的重量上限预占，按实拣量扣减，并原子交换同店预占。用有明确覆盖范围的证据核对 SQL，按条件修正或隔离差异。" /></a>
  <figcaption>图 6：称重容差、原子替代与漂移修复</figcaption>
</figure>

`requested_qty` 表示顾客意图，可接受区间表示顾客授权，`held_qty` 表示承诺，`fulfilled_qty` 表示实拣量。统一整数转换和最小数量步长。例如顾客要 700 g 牛肉、可接受 600 至 800 g，则预占 800 g，按最小可售步长保守取整且不超过同意的上限。实拣 760 g 时，清掉 800 g 的预占，消耗 760 g，释放 40 g。Order 按实重计价。1.5 lb 请求约为 680 g，实拣 1.7 lb 约为 771 g，超出 10% 容差约 748 g 的上限。需要取得顾客同意并原子追加 ATP，或减少到授权数量。

追加预占沿用预占头、行和库存头寸锁。验证 `ALLOCATED`、`OPEN`、更新后的顾客同意和支付上限、额外量为正、来源符合资格且 `ATP >= extra`。增加预占量和该行的持有量，调整可接受上限，与流水和 Outbox 一起提交。超过授权的追加应在多取前拒绝。如果已经实际消耗，记录实物数量并处置缺口。

```sql
SELECT sku_id,uom,min_step_qty FROM store_assortment
WHERE store_id=:s AND substitution_group_id=:group
  AND active=true AND sku_id<>:original
ORDER BY sku_id LIMIT 20;
```

按同店在售商品分组找候选，再批量检查可用性，同时检查顾客偏好、价格、包装规格、单位和过敏限制。推荐本身不占库存。取得明确同意或有预授权策略后，锁原行和按 SKU 排序的两个库存头寸。验证原行开放、尚未消费，目标商品在售、满足来源门槛，单位和价格在授权内。目标 ATP 足够时，预占目标、释放原商品预占，将原行标记为 `REPLACED`，建立 `new_line_id` 和 `replacement_of_line_id` 关联，按需要分配新 `sale_ref`。两份 after-image、流水和幂等结果在同一事务提交。

如果目标售罄，替代事务两边都不生效。若确认原商品未找到，单独释放该预占并记录缺货。重试复用 `op_id`。重量或差价超出授权时，可能需要重新征得同意并做支付授权。支付失败走 Saga。件数 `EACH` 和标准克数分开处理，流水和支付采用实际履约量及其 UOM。其他门店的替代品超出本地事务范围。候选列表设上限，使用分组索引和批量缓存。追加预占和替代的频率较低，热门商品仍用同样的准入控制。监测替代接受率、重量偏差以及不可用和部分履约比例。

### 对账与漂移修复

对账涵盖外部库存估计、内部预占、待覆盖扣减和读投影。先验证快照的范围、游标和结算覆盖，再与流水中同一个游标的来源数量比较。如果快照较旧，先回放经过验证的后续增量到当前水位，再提出修正。用 `position.version`、`source_epoch` 和 `source_cursor` 做 CAS，应用 `RECONCILE`。保留活跃预占、近期可信抑制及缺乏覆盖证据的扣减。大差异、负库存估计或权威来源冲突进入隔离，按策略降低置信度或提高缓冲量。

核对内部汇总时，在库存头寸锁和同一一致性边界内重算，或用快照先算，应用时检查库存头寸版本是否仍相同。把下列明细汇总与库存头寸对比。

```sql
SELECT COALESCE(SUM(held_qty),0) AS expected_reserved
FROM reservation_line
WHERE store_id=:s AND sku_id=:sku
  AND disposition='OPEN';
SELECT COALESCE(SUM(
  CASE WHEN physical_qty IS NULL THEN 0
       ELSE GREATEST(0,physical_qty-source_covered_qty)
  END),0) AS expected_pending
FROM consumption
WHERE store_id=:s AND sku_id=:sku;
```

```sql
SELECT reserved_qty,unreflected_qty,source_qty,
       source_epoch,source_cursor,version
FROM inventory_position WHERE store_id=:s AND sku_id=:sku;
```

`physical_qty` 表示有证据的净实物消耗。冲销需要明确流水与覆盖证据，不能仅凭状态名称将贡献量归零。归档已覆盖行时保留结算回执、幂等信息和未结清扣减。为活跃或未覆盖数据建索引。修复汇总前先排查明细非法、重复或缺漏。明细可信时，追加带原因、新版本和 Outbox 事件的修正。明细本身冲突时冻结新预占并调查。按 `(store,sku,position_version)` 回放检查点和流水，核验 after-state。

对 KV 投影与 SQL 做抽样比对或分片核验。投影缺失或落后时，按原有版本规则重新发布权威的完整 after-image。版本相同但载荷不同是系统缺陷，先隔离并修复，再发布受控的新快照或版本。修正经 Write Service 提交，KV 不反写 SQL。

小差异可以按容差和连续证据判断，避免来回震荡。修正只追加流水，额外缓冲量是临时策略。来源证据缺失时，浏览可以降级到 `UNKNOWN` 并阻止新增预占。回放缺口或销售覆盖存在歧义时，保留待扣量。Worker 崩溃后用 `op_id` 和预期版本重试。版本冲突则重读并重算。误修复要新增一条审计事件，记录操作者、原因、修正前后值及证据。

面对 10 亿个门店 SKU 组合，优先处理热门或高漂移门店，并按零售商和来源质量分层。结合事件触发、增量候选和周期全量扫描。用快照分块、检查点、冷热存储与分片 I/O 限制控制负载。跟踪漂移幅度、覆盖积压、扣减年龄、预占泄漏、修正次数、误报缺货和拣货未找到率。对合作方设置 Feed 质量 SLO 和评分表。

## 热点、质量策略与运维

### 热门门店与稀缺 SKU

缓存副本、批量读取、single-flight 和低库存短 TTL 用于吸收读流量突增。读按门店 SKU 散列，写按门店路由。为热键设读预算，为稀缺 SKU 设准入限制、短队列和明确截止时间。串行 Actor 可以保护热行，同步预占最终仍由权威 SQL 条件更新和幂等结果决定。用流水或事件速率、锁等待、预占冲突与缓存 QPS 找热点。近期缺货可以帮助过滤试探流量，过时的缺货信号不能否决原本可买的请求。

缓存雪崩时限制 KV 回源。独立的 Redis 预占计数器或随机拆分同 SKU 写分片，如果没有协调额度，就会失去对总量的约束。极端秒杀可以从权威库存预分配互不重叠的 escrow 额度，代价是外部减量时需要协调回收，未用额度可能闲置，多 SKU 事务更复杂。生鲜库存持续变化，常规写入维持单一逻辑边界。必要时可用 ownership fencing 把热门门店迁到专用分片。按 SKU 拆分门店会失去单店多商品本地事务的原子性。

行锁超时后有界重试，或明确返回不可用。用配额、较低优先级和独立消费者隔离快照风暴。Feed 缺口使可用性降级。区域故障时可切换只读或暂停新预占，直到确认归属和现有承诺。分别规划 100K 次浏览商品查询/s 和约 7K 行预占/s。压测数千个请求争抢最后 1 件的场景，以及 20K 行快照和结账并发的场景。测量 p99 锁等待、最热分片吞吐、QPS、队列深度和资源隔离。

### 质量策略、审计与回放

根据历史未找到记录、Feed 年龄和错误、盘点差异以及品类新鲜度要求校准置信度与缓冲量。通过写服务对在售商品和库存头寸做带 `policy_version` 的变更。下架阻止新预占，保留已接受的承诺。Profile 进入 `GAP` 或 `DEGRADED` 时通知合作方和运维。授权人员用库存头寸 API 查看来源数量、预占、待覆盖扣减、ATP、游标和原因。人工修正必须有可信盘点证据，或符合有明确边界的保守策略。

```sql
SELECT position_version,event_type,source_stream,
       source_cursor,source_delta,reserved_delta,
       debit_delta,reason,actor
FROM inventory_ledger
WHERE store_id=:s AND sku_id=:sku
  AND position_version>:checkpoint
ORDER BY position_version LIMIT 1000;
```

从检查点到目标版本核验 after-state，并用它重建读模型。归档时仍保留回执和覆盖水位，避免热流水清理后旧消息再次被应用。避免为了掩盖缺货把整店都设成 `UNKNOWN`，同时监控误报有货和误报缺货。审计日志尽量精简，不记录支付秘密。策略和库存变更都要记录获得授权的操作者、证据和已提交的审计轨迹。

新策略按群组灰度，错误版本用新的 `POLICY` 事件回退。回放依靠检查点、限速和幂等版本检查恢复。Feed 质量崩溃时可触发门店级熔断并通知合作方。迁移热记录前验证检查点和归档。流水按门店和时间分区，保留 30 至 90 天热数据。已发布的 Outbox 按所需回放窗口清理。看板按零售商、门店、品类和热点 Top K 聚合以控制基数。

## 正确性不变量与故障注入

以下五个不变量把结账决策和最终货架结果连在一起。

1. `reserved_qty` 等于该 SKU 所有 `OPEN` 行的预占总和。每笔成功预占都必须在门店本地事务内满足可信 ATP 条件。
2. `unreflected_qty` 等于标准来源尚未覆盖的净实物消耗。从预占、拣货到 POS 结算，每个数量只计一次，覆盖有疑问时保留扣减。
3. `HOLDING`、`ALLOCATED` 与终态各有释放规则。过期通过显式事务处理，外部支付副作用通过 Saga 补偿，实物消耗需有证据才能冲销。
4. 每次权威变更原子提交流水、版本和 Outbox。after-image 投影使用版本门槛，重复或乱序投递都不能使状态回退。
5. 来源质量、新鲜度与外部变更必须可见。缺口交给运维和订单流程，修复需要可比的游标、覆盖证据和条件写入。

小规模部署可以用一张 SQL 表同时服务读写。在每秒 100K 次商品查询的场景，CQRS 隔离热门读取和订单写锁，代价是投影延迟和额外存储。先由 SQL 事务确认承诺，再把事件发给 Kafka。直接投影原始输入会让顾客看到的可用性与结账能授权的数量分叉。预占改变的是承诺，来源估计随外部证据更新，待覆盖扣减只随实物消耗或已证实的覆盖变化。跨系统用稳定事件 ID 和命令 ID、CAS、唯一约束、持久结果及 Outbox，让至少一次投递也能实现幂等业务效果。线下销售、损耗和过期都能独立改变货架，平台无法承诺实物零超卖。缓冲量、新鲜度门槛、拣货反馈和对账用于减少由此产生的缺货。

| 注入故障或竞态 | 要验证的业务结果 |
| --- | --- |
| 100 个并发结账争抢最后一件、反转多 SKU 输入顺序、重试超时的 `op_id` | ATP 为 1 时内部只成功一笔，锁序保持一致，每个命令只记录一个结果。 |
| 授权、预占、创建订单或分配前后崩溃，过期与分配竞争，分配状态持续超过 10 分钟 | Saga 最终得到明确确认或完成补偿，只有 `HOLDING` 会因 TTL 过期。 |
| 部分拣货、重量超容差、两个 A/B 替代争抢最后一件 | 实际消耗多少就记录多少，校验顾客同意，替代成功时两边一并提交。 |
| POS 销售先于或晚于拣货确认，随后重复投递销售 | 两种顺序得出相同的库存与待覆盖扣减，来源只扣一次，无预占泄漏。 |
| 快照晚到、游标缺口、epoch 重置、缺少覆盖证据或全量快照漏 SKU | 保留更新的状态，阻止不安全的预占，保留未证实扣减，只在已验证的缺行合同下补零。 |
| 外部造成缺口，以及对账与预占竞争 | 保留已接受的承诺，暴露缺口，CAS 冲突时重新计算修正。 |
| 投影重复、乱序或滞后，Redis 完全故障 | 版本单调，过时信号降级，KV 有界回源，SQL 结账路径独立运行。 |
| 跨区故障切换、检查点恢复与回放 | 隔离旧写入者，核对水位与承诺，恢复状态时不重复触发副作用。 |

监测浏览延迟、`UNKNOWN` 和误报缺货。结账和履约侧关注预占 p99 与按原因分类的结果、内部超额承诺、实物缺货、找到和部分履约比例、库存缺口、预占过期、分配逾期和停滞的 Saga。继续跟踪待覆盖扣减年龄、来源新鲜度、缺口和质量、数量漂移、投影水位、锁冲突、热点分片、Outbox 延迟和 DLQ 年龄。货架与系统估计不一致时，结账守住已有承诺，运维可以用留下的证据处置差异。
