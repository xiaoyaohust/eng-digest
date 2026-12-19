---
title: "数字钱包系统设计"
description: "用分片 PostgreSQL、持久化的 TCC 提交决策和在途资金账本，设计峰值每秒一百万笔转账的数字钱包，确保每一分钱都有账可查。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/digital-wallet.png"
  alt: "数字钱包系统设计。用 TCC 和账本处理每秒一百万笔跨分片转账。"
  width: 1200
  height: 630
---

钱包 A 有 100 美元，向钱包 B 转出 30 美元。A 所在分片提交了扣款，随后 B 所在分片不可用。状态接口仍返回处理中。此时 30 美元在哪里？处理程序恢复后可以安全地做什么？

答案取决于与扣款同一事务持久化的决策。做出决策之前，付款方可以释放冻结资金。提交决策之后，系统负有向收款方入账的义务，并用在途资金账本记录这笔款项。这一区别决定了存储模型、重试协议和审计记录。

## 1. 需求与一致性约定

<div class="table-scroll" role="region" aria-label="功能优先级" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0 | 内部钱包转账及资金冻结和恢复、当前余额、幂等提交及状态查询、可回放的不可变账本 |
| P1 | 分页查询交易历史、自动对账与恢复 |
| P2 | 通过推送或商户 Webhook 通知交易终态 |
| P3 | 银行充值和提现、外汇兑换、风控及反洗钱／KYC、定时转账、分账、费用、退款，各由独立系统处理 |

</div>

每笔转账只使用一种货币，金额以最小货币单位的正整数表示，不能向同一个钱包转账，也不允许透支。请求无需满足全局或单付款方的严格 FIFO 顺序，但每个钱包的余额变更必须串行化。

<div class="table-scroll" role="region" aria-label="跨钱包可见性约定" tabindex="0">

| 跨钱包可见性要求 | 设计 |
| --- | --- |
| 双方余额必须作为一次原子变更被观察到 | 支持跨分片 ACID 事务的分布式 SQL |
| 可以短暂处于处理中，但每一分钱都必须有账可查 | 分片 SQL、TCC（Try、Confirm、Cancel）和账本 |

</div>

本文采用第二种约定。读者可能先看到付款方扣款，随后才看到收款方入账。付款方无法再次花掉这部分资金，而在入账之前，系统一直负有完成这笔转账的义务。

<div class="table-scroll" role="region" aria-label="服务目标" tabindex="0">

| 指标 | 目标 |
| --- | --- |
| 峰值吞吐 | 1,000,000 笔转账／秒 |
| 可用性 | 99.99% |
| 请求接收 P99 延迟 | < 100 ms |
| 端到端 P99 延迟 | 正常峰值负载下 < 1 s |
| 余额查询 P99 延迟 | < 50 ms |
| 持久性 | 任一单节点或单可用区故障都不会丢失已接受的转账 |
| 正确性 | 单钱包强一致、业务效果恰好一次、结算全程资金守恒 |
| 运维 | 变更不可变、可追踪、可回放，支持水平扩展和自动恢复 |

</div>

分别衡量请求接收可用性、最终完成率和完成延迟。分片失去写入 quorum 后，让在途交易维持处理中，或拒绝新请求，直到可以安全写入。两个主节点同时写入会破坏余额一致性。

## 2. 容量与写放大

假设有 10 亿个注册钱包，峰值每秒 100 万笔转账，平均每秒 20 万笔。每笔转账平均查询两次状态，对应峰值每秒 200 万次状态查询，另有每秒 50 万次余额查询。按平均吞吐计算，每天约有 172.8 亿笔转账。若峰值持续一整天，平均流量和存储估算均要乘以五。

<div class="table-scroll" role="region" aria-label="数据库写放大" tabindex="0">

| 跨分片成功路径 | 本地事务数 | 估算行写入数 |
| --- | ---: | ---: |
| 接收请求并写入命令 | 1 | 2 |
| 付款方冻结资金 | 1 | 4 |
| 收款方准备接收 | 1 | 2 |
| 持久化决策并扣减付款方余额 | 1 | 4 |
| 收款方入账 | 1 | 4 |
| 标记成功并记录完成事件 | 1 | 2 |
| 合计 | 6 | 18 |

</div>

据此，峰值每秒需要 600 万次数据库事务和 1800 万次行变更，还未计入索引、WAL、复制、重试和 Outbox 清理。一笔业务转账涉及多次数据库提交。

<div class="table-scroll" role="region" aria-label="存储估算" tabindex="0">

| 保留数据 | 估算 |
| --- | ---: |
| 转账记录 | 250 B |
| 收款方参与者记录 | 150 B |
| 三条钱包事件 | 600 B |
| 每笔转账总计 | 1,000 B |
| 原始业务数据 | 17.28 TB／天 |
| 七天原始数据 | 121 TB |
| 一年原始数据 | 6.3 PB |
| 一年不可变钱包事件 | 约 3.8 PB |
| 七天热数据，计 1.5 倍开销和三份副本 | 约 544 TB，不含临时 Outbox 和 WAL |

</div>

在线保存当前余额及未完成的转账。已完成的记录和不可变历史经验证后归档至对象存储，Kafka 只短期保留消息。

<div class="table-scroll" role="region" aria-label="Kafka 载荷估算" tabindex="0">

| 每笔转账的 Kafka 载荷 | 数量 | 字节 |
| --- | ---: | ---: |
| 命令 | 1 | 200 |
| 钱包事件 | 3 | 600 |
| 完成事件 | 1 | 150 |
| 合计 | 5 | 950 |

</div>

峰值生产者载荷为 950 MB/s。复制因子为三时，集群写入约 2.85 GB/s，还未计入消费者读取。平均每天约有 16.4 TB 原始载荷，三份副本约 49 TB。用多个 Kafka 集群或业务单元分摊流量。

假设同步复制开启、满足目标 P99 时，单个主节点每秒可以持续处理 10,000 次本地事务。以 60% 利用率计算，需要约 `6,000,000 / (10,000 × 0.6) = 1,000` 个物理写分片。配置更多虚拟分片以便迁移和均衡。实际容量仍需用真实的事务组合和热点钱包分布验证。

## 3. 高层架构

付款方分片提交转账记录和命令 Outbox 后，同步请求结束。结算异步推进，每一步只执行短暂的本地数据库事务。

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
  flowchart:
    nodeSpacing: 20
    rankSpacing: 34
    padding: 8
    subGraphTitleMargin:
      bottom: 12
---
flowchart TB
    accTitle: 数字钱包高层架构
    accDescr: 网关与转账 API 持久化接收命令。Kafka 消费端跨 PostgreSQL 分片完成结算，下游服务读取已提交事件。
    subgraph accept["同步接收"]
        client["客户端"] --> gateway["API 网关"]
        gateway --> api["转账 API"]
        api -->|"提交后返回 HTTP 202"| a[("PostgreSQL 分片 A<br/>付款方与 Outbox")]
    end
    subgraph settle["异步执行与发布"]
        b[("PostgreSQL 分片 B<br/>收款方与 Outbox")]
        cdc["Debezium CDC"]
        commands["Kafka 命令主题"]
        events["Kafka 事件主题"]
        workers["转账处理程序"]
        recovery["对账与恢复"]
        a --> cdc
        b --> cdc
        cdc --> commands
        cdc --> events
        commands --> workers
        workers -->|"本地事务"| a
        workers -->|"本地事务"| b
        events --> recovery
        a -.->|"重试索引"| recovery
        recovery -.->|"恢复处理"| workers
    end
    events --> ledger["账本投影与回放"]
    ledger --> archive[("对象存储")]
    events --> notify["通知"]
```

*图 1. API 确认请求已可靠接收。转账处理程序负责结算，下游消费已提交变更所产生的事件。*

<div class="table-scroll" role="region" aria-label="架构组件" tabindex="0">

| 组件 | 职责 |
| --- | --- |
| API 网关和转账 API | 鉴权、校验、幂等创建，提供状态及余额查询 |
| 分片 PostgreSQL | 保存权威余额、协调者决策、参与者和不可变事件 |
| Transactional Outbox 和 Debezium | 通过变更数据捕获（CDC）发布已提交记录 |
| Kafka 命令主题 | 调度 `TransferRequested` 等待执行的工作 |
| Kafka 事件主题 | 广播 `FundsReserved`、`DebitPosted`、`CreditPosted`、`TransferSucceeded` 等已发生的事实 |
| 转账处理程序 | 跨分片执行受状态约束的迁移，并负责重试 |
| 审计、投影、通知和归档 | 独立完成对账、索引、快照、通知及历史保留 |

</div>

命令要求处理程序执行动作。事件描述已经发生的变化。消息重复、延迟或乱序时，写入仍须通过数据库的状态条件。

## 4. 数据模型与缓存

通过 `virtual_shard = hash(wallet_id) % VIRTUAL_SHARD_COUNT` 得到虚拟分片，再由 `shard_mapping[virtual_shard]` 找到物理分片。协调记录与 A 同分片，收款参与者与 B 同分片，各自的余额、账本和 Outbox 同样放在一起。每个分片可以原子更新自己的记录。

### 五张核心表

<div class="table-scroll" role="region" aria-label="核心表结构" tabindex="0">

| 表 | 主键 | 字段和约束 |
| --- | --- | --- |
| `wallets` | `wallet_id` | `owner_id`、`currency`、`status`、`posted_balance`、`reserved_balance`、`balance_seq`、`prepared_incoming`、`last_effective_at`。约束为 `0 <= reserved_balance <= posted_balance` 及 `prepared_incoming >= 0`。 |
| `transfers` | `(from_wallet_id, transfer_id)` | `to_wallet_id`、`amount`、`currency`、`request_hash`、`state`、`decision`、`failure_reason`、`created_at`、`updated_at`、`prepare_deadline`、`next_retry_at`。针对非终态记录索引 `next_retry_at`。 |
| `incoming_transfers` | `(to_wallet_id, from_wallet_id, transfer_id)` | `amount`、`currency`、`state`、`prepare_deadline`、`updated_at`。状态为 `PREPARED`、`CREDITED` 或 `CANCELED`。 |
| `wallet_events` | `(wallet_id, seq)` | `from_wallet_id`、`transfer_id`、`counterparty_id`、`event_type`、`currency`、`delta_posted`、`delta_reserved`、`delta_clearing`、`effective_at`、`schema_version`。索引 `(wallet_id, effective_at, seq)`。 |
| `outbox` | `outbox_id` | `topic`、`partition_key`、`payload`（JSONB）、`created_at`。重试沿用同一消息 ID。 |

</div>

余额、金额、增量及序列号都用 `BIGINT`。可用余额由账面余额减冻结余额得出。每次记账的余额变更都会推进 `balance_seq`。`prepared_incoming` 记录尚未结束的收款准备，关闭钱包时需等待这些记录处理完。协调记录归付款方所有，以便将冻结、扣款与相应决策原子提交。

<div class="table-scroll" role="region" aria-label="账本事件增量" tabindex="0">

| 事件 | Δ 账面 | Δ 冻结 | Δ 清算 |
| --- | ---: | ---: | ---: |
| `RESERVE` | 0 | +X | 0 |
| `RELEASE` | 0 | −X | 0 |
| `DEBIT_POSTED` | −X | −X | +X |
| `CREDIT_POSTED` | +X | 0 | −X |

</div>

清算头寸按 `(from_wallet_id, transfer_id)` 逻辑划分，因此无需共享清算行。每次正式资金变动满足 `Δ Posted + Δ Clearing = 0`。更完整的会计模型可以将两边拆成独立的分录。使用 `OPENING` 或历史资金来源事件建立期初余额。

### 快照与归档

`wallet_snapshots` 保存 `(wallet_id, snapshot_seq)`、账面和冻结余额及 `effective_at`，并索引 `(wallet_id, effective_at DESC, snapshot_seq DESC)`。将事件按钱包分桶和日期归档成 Parquet，文件内按 `(wallet_id, seq)` 排序。归档清单保存覆盖范围、校验和以及已核验的归档进度。

### PostgreSQL、分布式 SQL 与缓存

<div class="table-scroll" role="region" aria-label="数据库选项" tabindex="0">

| 方案 | 事务及查询模型 | 运维影响 |
| --- | --- | --- |
| 分片 PostgreSQL | 本地关系型 ACID、条件更新、带索引的审计查询 | 应用负责路由、参与者协议和恢复 |
| 分布式 SQL，例如 Spanner | 跨分片 ACID 和关系型索引 | 数据库协调事务。争用、数据布局和网络延迟影响吞吐及 P99。 |
| 事务型 KV，例如 FoundationDB | 基于有序键范围的分布式事务 | 应用需要构建审计索引并设计键访问模式 |

</div>

PostgreSQL 使用 `READ COMMITTED`，配合条件更新、行锁、唯一约束、状态条件和固定加锁顺序。发生并发更新时，PostgreSQL 根据当前行重新判断更新条件。若加入跨账户的每日共享限额等约束，则需额外协调或更强的隔离。

可以缓存钱包元数据、不可变的历史账本页或终态。处理中状态变化较快。Redis 可保存带版本号的余额用于展示，资金授权与强一致读取走 PostgreSQL。限定在一个哈希槽的 Redis Cluster 操作无法原子更新分属不同分片的两个钱包。

## 5. 外部 API

校验调用方是否有权操作付款钱包。客户端生成稳定的 `transfer_id`，例如 UUIDv7，并在每次重试时复用。金额为最小货币单位的整数。

```http
POST /v1/wallets/{from_wallet_id}/transfers

{"transfer_id":"019-trans-uuid","to_wallet_id":"wallet-B","amount_minor":3000,"currency":"USD"}

HTTP/1.1 202 Accepted

{"transfer_id":"019-trans-uuid","status":"PENDING"}
```

<div class="table-scroll" role="region" aria-label="转账 API 响应" tabindex="0">

| 响应 | 含义 |
| --- | --- |
| `400` | 金额或币种无效 |
| `403` | 调用方无权操作付款钱包 |
| `409` | 同一转账 ID 对应不同请求参数 |
| `429` | 接收请求受限流控制 |
| `503` | 无法可靠接收请求 |

</div>

余额不足属于异步业务失败，通过状态查询返回。对外只暴露 `PENDING`、`SUCCEEDED` 和 `FAILED`，协议内部状态保留在服务端。

```http
GET /v1/wallets/{from_wallet_id}/transfers/{transfer_id}

{"transfer_id":"019-trans-uuid","status":"SUCCEEDED","amount_minor":3000,"currency":"USD","updated_at":"2026-12-19T18:30:01Z"}

GET /v1/wallets/{wallet_id}/balance

{"wallet_id":"wallet-A","currency":"USD","posted_balance":10000,"reserved_balance":3000,"available_balance":7000,"balance_seq":128}

GET /v1/wallets/{wallet_id}/transactions?limit=50&cursor=opaque_cursor
GET /v1/wallets/{wallet_id}/balance?as_of=2026-12-01T00:00:00Z
```

交易历史使用游标分页，返回已入账的收入和支出。需授权的审计接口按业务生效时间计算余额，读取归档成本较高时可以返回异步任务。

## 6. P0.1 用 TCC 跨分片转账

Try 冻结付款方余额，并让收款方做好接收准备。付款方将 COMMIT 与扣款一同持久化后才能执行 Confirm。Cancel 以 COMMIT 之前的 ABORT 决策为起点，释放冻结额并结束收款方参与状态。COMMIT 之后，处理程序只能向前重试。

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
---
flowchart TB
    accTitle: 跨分片 TCC 转账流程
    accDescr: 付款方冻结资金，收款方做好准备。持久化提交时扣款并计入清算，收款方入账后冲销在途头寸。提交前选择中止可以释放冻结资金。
    start["分片 A 接收 T123"] --> reserve["A 冻结 30 美元"]
    reserve --> prep["分片 B 准备收款"]
    prep --> decide{"付款方决策"}
    decide -->|"COMMIT"| debit["A 扣款 30 美元<br/>清算 +30 美元"]
    debit --> transit["在途<br/>A 70 + B 50 + 清算 30 = 150 美元"]
    transit --> credit["B 入账 30 美元<br/>清算 −30 美元"]
    credit --> done["A 标记 SUCCEEDED<br/>A 70 + B 80 = 150 美元"]
    decide -->|"提交前 ABORT"| release["A 解冻 30 美元"]
    release --> cancel["B 取消或记录取消标记"]
    cancel --> failed["A 标记 FAILED<br/>A 100 + B 50 = 150 美元"]
```

*图 2. 付款方扣款会增加清算头寸，收款方入账会冲销相应金额。A 的账面余额、B 的账面余额和在途资金之和始终为 150 美元。*

<div class="table-scroll" role="region" aria-label="结算过程中的资金守恒" tabindex="0">

| 阶段 | A 账面／冻结 | A 可用 | 在途 | B 账面 | 总额 |
| --- | --- | ---: | ---: | ---: | ---: |
| 初始 | $100 / $0 | $100 | $0 | $50 | $150 |
| Try／`RESERVED` | $100 / $30 | $70 | $0 | $50 | $150 |
| COMMIT 并扣款 | $70 / $0 | $70 | $30 | $50 | $150 |
| 收款方已入账 | $70 / $0 | $70 | $0 | $80 | $150 |
| `SUCCEEDED` | $70 / $0 | $70 | $0 | $80 | $150 |

</div>

冻结资金包含在账面余额中，只计一次。以下每个编号对应一个本地事务。SQL 示例用简短代号表示 UUID，并展示状态条件与数据更新，相应的账本和 Outbox 写入在各自的提交边界内一并完成。

### 1. A 接收请求

一并写入转账与命令 Outbox，可靠提交后返回 `202`。第 8 节的幂等插入处理并发的 HTTP 重试。

```sql
BEGIN;
INSERT INTO transfers (
    from_wallet_id, transfer_id, to_wallet_id, amount, currency,
    request_hash, state, prepare_deadline, next_retry_at
) VALUES ('A', 'T123', 'B', 3000, 'USD', :request_hash,
          'ACCEPTED', :deadline, NOW());

INSERT INTO outbox (outbox_id, topic, partition_key, payload, created_at)
VALUES ('command:A:T123', 'transfer-commands', 'A:T123',
        '{"from_wallet_id":"A","transfer_id":"T123"}', NOW());
COMMIT;
```

### 2. A 冻结资金

锁定协调记录，仅在 `ACCEPTED` 状态继续。更新成功后在同一事务中切换到 `RESERVED`、追加 `RESERVE` 账本事件并写入 `FundsReserved` Outbox。若能确定业务拒绝且尚未开始收款方 Prepare，可以直接标记 `FAILED` 并写入完成事件。

```sql
SELECT state, decision FROM transfers
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE wallets
SET reserved_balance = reserved_balance + 3000,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'A' AND currency = 'USD' AND status = 'ACTIVE'
  AND posted_balance - reserved_balance >= 3000
RETURNING balance_seq, last_effective_at;
```

### 3. B 准备收款

校验 B 存在、币种一致且允许收款。Prepare 和 Cancel 按参与者主键串行执行。只在新增参与者时递增 `prepared_incoming`。重复 Prepare 返回既有结果，已有取消标记或首次 Prepare 已过期则拒绝。

```sql
INSERT INTO incoming_transfers (
    to_wallet_id, from_wallet_id, transfer_id, amount, currency,
    state, prepare_deadline
) VALUES ('B', 'A', 'T123', 3000, 'USD', 'PREPARED', :deadline)
ON CONFLICT (to_wallet_id, from_wallet_id, transfer_id)
DO NOTHING
RETURNING transfer_id;

-- Only when the insert returned a row.
UPDATE wallets SET prepared_incoming = prepared_incoming + 1
WHERE wallet_id = 'B';
```

Prepare 保证普通资格变更不会阻止后续 Confirm。关闭或删除钱包必须等待参与者结算，后续的冻结状态可以限制支出，同时仍允许入账。若产品限制钱包余额上限，也要预留收款额度。本设计要求金额类型能覆盖允许范围且不会溢出。

### 4. A 持久化 COMMIT 并扣款

锁定转账。要求当前为 `RESERVED`、尚未决策、已确认收款方准备成功且仍在决策窗口内。状态迁移、扣款、`DEBIT_POSTED` 事件及 Outbox 一同提交，任一必要更新失败则回滚。

```sql
SELECT state, decision FROM transfers
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE transfers
SET state = 'COMMITTED', decision = 'COMMIT', next_retry_at = NOW()
WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
  AND state = 'RESERVED' AND decision IS NULL;

UPDATE wallets
SET posted_balance = posted_balance - 3000,
    reserved_balance = reserved_balance - 3000,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'A';
```

事件的账面、冻结和清算增量分别为 `(-3000, -3000, +3000)`。即使所有处理程序都崩溃，A 此时也负有向 B 入账 30 美元的义务。

### 5. B 确认并入账

核验可信的持久化 COMMIT，然后锁定已有参与者。从 `PREPARED` 入账并切为 `CREDITED`，同一事务写入 `CREDIT_POSTED` 及 `FundsCredited`。已入账时返回原有结果。Confirm 无法创建参与者。

```sql
SELECT state, amount FROM incoming_transfers
WHERE to_wallet_id = 'B' AND from_wallet_id = 'A' AND transfer_id = 'T123'
FOR UPDATE;

UPDATE wallets
SET posted_balance = posted_balance + 3000,
    prepared_incoming = prepared_incoming - 1,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = 'B';

UPDATE incoming_transfers SET state = 'CREDITED'
WHERE to_wallet_id = 'B' AND from_wallet_id = 'A' AND transfer_id = 'T123'
  AND state = 'PREPARED';
```

事件增量为 `(+3000, 0, -3000)`。此时即使 A 仍报告 `PENDING`，B 也已能看到这笔入账。

### 6. A 更新终态

收到 B 的持久化入账确认后，更新 A 的状态，仅在状态实际变化时插入完成 Outbox。提交后状态查询才返回 `SUCCEEDED`。

```sql
WITH completed AS (
    UPDATE transfers SET state = 'SUCCEEDED', updated_at = NOW()
    WHERE from_wallet_id = 'A' AND transfer_id = 'T123'
      AND state = 'COMMITTED' AND decision = 'COMMIT'
    RETURNING transfer_id
)
INSERT INTO outbox (outbox_id, topic, partition_key, payload, created_at)
SELECT 'completion:A:T123', 'transfer-events', 'A:T123',
       '{"type":"TransferSucceeded","from_wallet_id":"A","transfer_id":"T123"}',
       NOW()
FROM completed;
```

### 状态机与取消

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
---
flowchart TB
    accTitle: 转账协调者和收款参与者状态
    accDescr: 协调者可以提前失败或在提交前中止。提交后收款方必须先入账，协调者才能标记成功。
    accepted["A · ACCEPTED"] --> reserved["A · RESERVED"]
    accepted -->|"提前拒绝"| failed["A · FAILED"]
    accepted -->|"Try 前取消"| aborting["A · ABORTING"]
    reserved -->|"ABORT 生效"| aborting
    aborting --> canceled["B · CANCELED<br/>参与者记录或取消标记"]
    canceled --> failed
    reserved -->|"COMMIT 生效"| committed["A · COMMITTED<br/>不可撤销"]
    committed -->|"重试 Confirm 直至入账持久化"| credited["B · CREDITED<br/>A 仍为 COMMITTED"]
    credited --> succeeded["A · SUCCEEDED"]
```

*图 3. `CREDITED` 和 `CANCELED` 是 B 的参与者状态。付款方从 `COMMITTED` 只能向前推进至 `SUCCEEDED`。*

在 COMMIT 之前，A 锁定协调记录，写入 ABORT，释放已冻结的金额，并在存在冻结时写入释放事件和 Outbox，然后进入 `ABORTING`。B 把 `PREPARED` 切换为 `CANCELED`，并且只递减一次计数。若 Prepare 尚未到达，B 插入 `CANCELED` 取消标记，防止空回滚后迟到的 Prepare 重新创建准备状态。B 确认取消后，A 标记 `FAILED` 并发出终态事件。达到截止时间时，B 必须读取可靠决策，不能自行取消既有准备状态。

<div class="table-scroll" role="region" aria-label="协调者状态与恢复" tabindex="0">

| 协调者状态 | 对外状态 | 后续动作 |
| --- | --- | --- |
| `ACCEPTED` | `PENDING` | 冻结、取消，或在 Prepare 前失败 |
| `RESERVED` | `PENDING` | 完成 Prepare，决定 COMMIT 或 ABORT |
| `ABORTING` | `PENDING` | 取消收款参与者并标记失败 |
| `COMMITTED` | `PENDING` | 重试收款方入账并标记成功 |
| `SUCCEEDED` | `SUCCEEDED` | 返回终态 |
| `FAILED` | `FAILED` | 返回终态 |

</div>

### 故障与扩展

<div class="table-scroll" role="region" aria-label="转账故障场景" tabindex="0">

| 故障 | 恢复方式 |
| --- | --- |
| 接收事务已提交，Kafka 还未收到命令 | CDC 从 Outbox 恢复发布 |
| 冻结后处理程序崩溃 | 从 `RESERVED` 继续 |
| 收款方已准备，响应超时 | 对同一参与者重试 Prepare |
| Prepare 超过决策窗口仍未完成 | 若尚未决策，在付款方锁内决定 ABORT |
| 付款方 COMMIT 响应超时 | 重新读取付款方持久化决策 |
| 扣款后收款方分片故障 | 保留清算头寸，恢复后重试入账 |
| 收款方入账后处理程序崩溃 | 重试并发现 `CREDITED`，再更新终态 |
| COMMIT 和 ABORT 并发 | 通过同一行锁及状态条件串行化，只持久化一个决策 |

</div>

超时代表调用方不知道结果。B 可能已经入账，此时向 A 退钱会凭空创造资金。已结算的退款使用新的 ID 和独立授权执行反向转账。采用 Saga 补偿，则需要 B 在资金可用之后仍持有足够的可退金额。TCC 先冻结再决策，提交之后把入账视为必须履行的义务。

协调记录留在付款方分片，控制本地事务时长，释放数据库锁后再做网络调用。限制每个分片的工作并发。两个钱包在同一物理分片时，用一个本地事务处理双方余额、账本和终态。收款分片异常时施加反压。Kafka 消费端可以并发执行，只有连续区间内的工作均已完成或可持久恢复，才推进消费位点。

## 7. P0.2 并发下的余额正确性

两个并发请求分别要转出 80 和 70 美元，无法同时从同一笔 100 美元余额中冻结成功。对钱包行做条件更新。若 80 美元先被冻结，PostgreSQL 会按剩余的 20 美元重新判断第二笔请求。

```sql
UPDATE wallets
SET reserved_balance = reserved_balance + :amount,
    balance_seq = balance_seq + 1,
    last_effective_at = GREATEST(last_effective_at, clock_timestamp())
WHERE wallet_id = :wallet_id AND status = 'ACTIVE'
  AND posted_balance - reserved_balance >= :amount;

SELECT posted_balance, reserved_balance,
       posted_balance - reserved_balance AS available_balance,
       currency, balance_seq
FROM wallets WHERE wallet_id = :wallet_id;
```

在主节点或等价的强一致路径上，从同一个已提交的行版本读取全部余额字段。按付款方划分 Kafka 分区无法串行化来自独立付款方的入账。命令按转账键分发，钱包事件按钱包 ID 分区。资金变更仍在钱包行上串行执行。

基于版本的 CAS 适合低争用场景，热点行上可能因冲突频繁失败。条件更新会让争用的写入在行上排队，协调者迁移则使用显式行锁。固定加锁顺序、对死锁做有界重试、在故障转移时隔离旧主节点，并始终使用最小货币单位的整数。

一个每秒收款 10 万笔的商户可能打满单个钱包行。可以批量入账并合并本地提交，同时为每笔转账保留独立参与者和账本事件。也可以用专用分片隔离排队。若商户能接受异步归集，可按转账 ID 将收款分散到多个子钱包。要提供跨桶的单一即时可支出余额，还需额外的资金分配和授权协议。

## 8. P0.3 端到端幂等性

至少一次投递配合受状态约束的数据库迁移，可以实现恰好一次的业务效果。每一层都有持久化标识。

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
---
flowchart TB
    accTitle: 事务型 Outbox 与端到端幂等
    accDescr: 通过稳定的转账 ID、事务内写入的 Outbox，以及数据库中的状态校验，让各层都能安全重试。
    request["HTTP 重试<br/>同一转账键"] --> insert["唯一键插入<br/>比较请求哈希"]
    insert -->|"哈希不同"| conflict["409 Conflict"]
    insert -->|"既有请求匹配"| existing["返回原状态"]
    insert -->|"新转账"| tx["本地提交<br/>业务状态、必要的账本及 Outbox"]
    tx --> cdc["CDC 读取已提交 Outbox"]
    cdc --> kafka["Kafka 可能重复投递"]
    kafka --> worker["处理程序校验状态和参与者键"]
    kafka --> projection["投影按事件 ID 或钱包序列去重"]
    worker -.->|"通过校验的新迁移"| tx
```

*图 4. Outbox 消除了数据库提交到消息发布之间的双写窗口。各接收端仍需要识别重复。*

<div class="table-scroll" role="region" aria-label="幂等保护机制" tabindex="0">

| 层级 | 标识 | 保护机制 |
| --- | --- | --- |
| API | `(from_wallet_id, transfer_id)` | 唯一键和 `request_hash` |
| 付款方 | 转账键及预期状态 | 行锁及带条件迁移 |
| 收款方 | `(to_wallet_id, from_wallet_id, transfer_id)` | 参与者唯一约束及状态迁移 |
| 钱包事件 | `(wallet_id, seq)` | 主键 |
| Outbox | `outbox_id` | 稳定消息 ID |
| 事件消费者 | 事件 ID 或钱包序列号 | Inbox 或原子更新的已应用序列 |

</div>

```sql
INSERT INTO transfers (...)
VALUES (...)
ON CONFLICT (from_wallet_id, transfer_id) DO NOTHING
RETURNING transfer_id;

SELECT request_hash, state, decision, failure_reason, updated_at
FROM transfers
WHERE from_wallet_id = :wallet_id AND transfer_id = :transfer_id;
```

只有新建转账才在插入事务内写命令。参数匹配的重复请求返回原有结果，金额、收款方或币种不同则返回 `409 Conflict`。状态接口按同一个键直接路由到付款方分片。

CDC 只读取已提交记录。发布成功但检查点未持久化，消息仍可能重发。消费端重新均衡也会重放未确认的记录。Kafka 的投递保证无法覆盖外部数据库的更新，因此去重数据与业务写入应在同一分片。

可以设置七天的新建请求窗口。创建时校验 UUIDv7 时间，拒绝用过期 ID 新建交易。既有历史交易走历史查询路径。未完成的记录保留至结算结束，拒绝过期的首次 Prepare，已准备的参与者则保留到决策明确。只有终态数据可靠归档且确认旧请求无法新建业务后，才清理幂等记录和取消标记。

## 9. P0.4 账本回放与历史余额

追加不可变事件和更新物化余额在同一事务内完成。余额用于资金授权，事件为审计与重建提供依据。未结算决策仍由协调记录和参与者状态保存。

<div class="table-scroll" role="region" aria-label="钱包回放示例" tabindex="0">

| 序列 | 事件 | Δ 账面 | Δ 冻结 | 账面 | 可用 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | `OPENING` | +100 | 0 | 100 | 100 |
| 2 | `RESERVE` | 0 | +30 | 100 | 70 |
| 3 | `DEBIT_POSTED` | −30 | −30 | 70 | 70 |
| 4 | `CREDIT_POSTED` | +20 | 0 | 90 | 90 |
| 5 | `RESERVE` | 0 | +10 | 90 | 80 |
| 6 | `RELEASE` | 0 | −10 | 90 | 90 |

</div>

序列 100000 的快照中，账面余额为 8000，冻结余额为 2000。恢复到序列 100100 只需回放之后的 100 条事件。一次读取钱包行及其序列号，即可获得一致的快照，无需长期持锁。

```sql
SELECT snapshot_seq, posted_balance, reserved_balance
FROM wallet_snapshots
WHERE wallet_id = :wallet_id AND effective_at <= :target_time
ORDER BY effective_at DESC, snapshot_seq DESC
LIMIT 1;

SELECT seq, delta_posted, delta_reserved
FROM wallet_events
WHERE wallet_id = :wallet_id AND seq > :snapshot_seq
  AND effective_at <= :target_time
ORDER BY seq;
```

分别将增量加到快照中的账面余额及冻结余额，再推导可用余额。没有快照时，从期初事件开始回放。按序列合并已验证的归档范围和在线事件。`effective_at` 是每个钱包单调推进的业务生效时间。若要求恢复某个实际时钟时点上数据库可见的状态，需要可靠的提交时间戳、日志位置映射和一致的跨分片快照。`balance_seq` 则明确给出单个钱包的变更顺序。

<div class="table-scroll" role="region" aria-label="序列缺口处理" tabindex="0">

| 已应用至序列 100 时收到的事件 | 处理方式 |
| --- | --- |
| 99 或 100 | 忽略过期或重复的投递 |
| 101 | 原子更新投影和检查点 |
| 105 | 先补齐从 101 开始的缺失区间，再推进 |

</div>

热历史由 SQL 索引提供。冷历史通过钱包分桶、有序文件和归档清单定位。Kafka 的一个分区可包含多个钱包，缺少按单钱包查历史的索引。清除在线数据前，验证归档校验和及序列覆盖。对活跃钱包按事件数做快照，对低频钱包按需或定期做快照，并以分区检查点加快恢复。

投影丢失后用快照加尾部回放重建。快照校验失败时退回上一个有效版本。Kafka 消息超过保留期后，从权威账本和归档恢复。保留按版本处理的回放逻辑，切换前比对影子投影。回放仅重建状态，不触发转账或通知。大规模全量回放在线下执行。

## 10. P1.1 交易历史

收入和支出历史都在钱包自身的分片上。按序列查询实际入账和扣款事件，跳过冻结与解冻。热点账户可以按入账事件类型建立部分索引。

```sql
SELECT from_wallet_id, transfer_id, counterparty_id, currency,
       delta_posted, effective_at, seq
FROM wallet_events
WHERE wallet_id = :wallet_id
  AND event_type IN ('DEBIT_POSTED', 'CREDIT_POSTED')
  AND seq < :cursor_seq
ORDER BY seq DESC
LIMIT 50;
```

若第一页结束在序列 951，第二页查询 `seq < 951`。需要跨页保持视图稳定时，固定第一页的高水位。高 OFFSET 会扫描更多数据，插入新记录时还可能改变分页边界。冷历史通过归档清单定位；投影滞后时可以查询本地权威账本。

一笔已记账的扣款说明 A 已发生资金变更。转账状态则说明 B 是否已完成结算。界面需要同时展示两者时，可以按转账键批量查询协调者状态。

## 11. P1.2 对账与恢复

对账独立核验账目。恢复程序根据持久化状态推进未完成的协议。将二者职责区分开，才能避免把终态标记当成资金正确的证据。

```mermaid
---
config:
  fontFamily: 'Arial, "Liberation Sans", "Build Noto Sans SC", "Noto Sans SC", "WenQuanYi Zen Hei", "Heiti SC", "Microsoft YaHei", sans-serif'
---
flowchart TB
    accTitle: 事件回放与三级对账
    accDescr: 用快照和事件重建余额，分别核对单钱包、单笔转账和全局资金。恢复程序依据权威状态继续未完成的转账并写入新事件。
    snapshots[("钱包快照")] --> replay["按钱包序列回放"]
    ledger[("热账本和已核验归档")] --> replay
    replay --> l1["一级 · 单钱包<br/>对比回放与存储余额"]
    ledger --> l2["二级 · 单笔转账<br/>扣款、入账、清算和状态"]
    l2 --> l3["三级 · 分币种汇总<br/>账面余额 + 在途资金"]
    l1 --> review["回查权威分片确认"]
    l2 --> review
    l3 --> review
    index[("分片重试索引")] --> recovery["恢复程序<br/>读取持久化决策"]
    review -->|"未完成转账"| recovery
    recovery -->|"按状态安全推进"| writes["本地事务"]
    writes --> ledger
```

*图 5. 回放重建余额供对账使用。恢复程序依据持久化转账状态推进，产生的新记录也接受相同的核验。*

### 一级：重建单钱包余额

从快照回放，按同一已提交序列对比重建余额与 `wallets` 的账面和冻结余额。再以一致的本地读取，将冻结余额与付款方所有 `RESERVED` 转账的金额之和比较。频繁对账可用按付款方和状态构建的部分索引。

```sql
SELECT COALESCE(SUM(amount), 0)
FROM transfers
WHERE from_wallet_id = :wallet_id AND state = 'RESERVED';
```

### 二级：关联单笔转账的两端

在事件流或归档中，按转账键聚合账面与清算增量。核实差异时回读两个权威分片的状态。利用水位、因果顺序和完整性检查，避免拿结算过程中两个不同时点的结果作比较。

```sql
SELECT from_wallet_id, transfer_id,
       SUM(delta_posted) AS net_wallet_change,
       SUM(delta_clearing) AS net_clearing_change
FROM wallet_events
WHERE event_type IN ('DEBIT_POSTED', 'CREDIT_POSTED')
GROUP BY from_wallet_id, transfer_id;
```

<div class="table-scroll" role="region" aria-label="跨分片对账" tabindex="0">

| 付款方 | 收款方 | 解释 |
| --- | --- | --- |
| `RESERVED` | `PREPARED` | 等待决策 |
| `COMMITTED` | `PREPARED` | 正常在途。示例中账面 −3000、清算 +3000。 |
| `COMMITTED` | `CREDITED` | 收款方已入账，协调者尚未更新终态 |
| `SUCCEEDED` | `CREDITED` | 已结算，账面与清算的净变更均为零 |
| `SUCCEEDED` | `PREPARED` | 核查不变量违规 |
| `FAILED` | `CREDITED` | 严重账务差异 |

</div>

### 三级：验证全局资金守恒

在封闭系统内，每种货币均满足 `SUM(Posted) + SUM(In Transit) = Initial Total Funds`。按一致的对账边界汇总，并计入未结清清算头寸的两端。贯穿全文的例子依次是 `100 + 50 + 0`、`70 + 50 + 30` 和 `70 + 80 + 0`，合计均为 150。冻结资金已计入账面余额。

### 从持久化状态恢复

```sql
SELECT from_wallet_id, transfer_id, state, decision
FROM transfers
WHERE next_retry_at <= NOW()
  AND state IN ('ACCEPTED', 'RESERVED', 'COMMITTED', 'ABORTING')
ORDER BY next_retry_at
LIMIT 1000
FOR UPDATE SKIP LOCKED;
```

领取任务时更新下次执行时间或设置短租约，释放锁后再调用另一分片。`ACCEPTED` 重试冻结，`RESERVED` 继续 Prepare 或决定 ABORT，`COMMITTED` 重试入账，`ABORTING` 重试取消。终态无需执行动作。即使 Kafka 命令缺失，索引扫描仍能找到待处理的转账。

每个分片独立做增量对账，按转账键聚合 Kafka 事件，并离线审计长期账本。监控处理中时长、冻结时长、在途金额、序列缺口、CDC 延迟、对账差异和完成率。发现差异时先查明实际资金义务，再通过可审计的恢复流程或独立调整交易修复。

## 12. P2.1 交易通知

完成事件由 Outbox 经 Kafka 发给通知处理程序，再交给推送或 Webhook 供应商。通知服务以 `(event_id, endpoint_id)` 为键，独立记录投递状态、尝试次数和下次重试时间。

超时后退避重试，用稳定事件 ID 做消费端及 Webhook 去重，供应商支持时传递幂等键。供应商可能已接收请求却未能返回响应，因此最终投递语义取决于供应商自身的能力。达到重试上限后送入独立的死信队列。批量发送，按商户和渠道限制并发，将重试与实时流量隔离。通知失败不会影响结算结果。

## 13. 可靠性与灾难恢复

<div class="table-scroll" role="region" aria-label="可用性与容灾" tabindex="0">

| 故障域 | 设计与代价 |
| --- | --- |
| 单可用区 | 每个分片跨至少三个可用区。同步持久化副本，核查候选节点日志完整性，安全选主并隔离旧主节点。单可用区故障时，已确认写入的目标为 RPO 0。 |
| 区域 | 每个钱包只有一个有权写入的归属区域，并保留异地副本与归档。异步复制在区域灾难时可能丢失已确认写入。区域级零丢失需要跨区域同步持久化或共识，并承担延迟、成本及可用性约束。 |
| 过载 | 每秒接收 100 万笔、完成 80 万笔时，每分钟会积压 1200 万笔。限制分片并发，单独限制热点钱包，根据 Kafka 延迟与处理中时长施加反压。优先处理已提交义务，减少新冻结。 |

</div>

## 14. 瓶颈与取舍

<div class="table-scroll" role="region" aria-label="扩展瓶颈" tabindex="0">

| 瓶颈 | 原因 | 应对 |
| --- | --- | --- |
| 数据库写入吞吐 | 正常跨分片路径需要六次本地提交 | 分片、批量处理和同分片快速路径 |
| 跨分片协调 | 多次网络往返 | 短事务、有界并发和数据布局 |
| 热点钱包 | 单行余额串行更新 | 热点隔离、批量入账，业务允许时拆分子钱包 |
| 状态查询 QPS | 频繁轮询 | 客户端退避、终态缓存和通知 |
| 账本存储 | 每天数十 TB | 压缩、冷热分层和对象存储 |
| 事件与恢复 | 高扇出，故障后重试激增 | Kafka 分区与业务单元、独立消费、重试预算和 COMMIT 优先级 |

</div>

<div class="table-scroll" role="region" aria-label="架构取舍" tabindex="0">

| 设计 | 主要收益 | 代价 |
| --- | --- | --- |
| 以 Redis 为中心的钱包 | 单哈希槽更新快 | 跨槽结算、持久化决策与回放需要额外协议 |
| 分布式 ACID | 原子可见性，数据库负责恢复 | 跨分区协调和争用影响尾延迟与成本 |
| 分片 SQL 与 TCC | 本地资金授权，对路由和恢复有明确控制 | 写放大，应用维护状态机，对外可观察到处理中状态 |
| 纯事件溯源 | 追加式历史事实和回放 | 跨分区决策与基于最新余额的授权仍需要协议 |

</div>

## 15. Staff／Principal 常见追问

<div class="table-scroll" role="region" aria-label="设计追问" tabindex="0">

| 问题 | 设计回答 |
| --- | --- |
| 什么情况下选分布式 SQL？ | 双方余额必须原子可见时。在目标负载下压测争用和网络成本。 |
| 为什么冻结资金，为什么收款方需要 Prepare？ | 冻结防止重复消费，决策前可释放。Prepare 确保 B 会履行已提交的入账义务。 |
| 付款方已扣款或入账响应丢失怎么办？ | 入账前在清算账中保留这笔义务。查询同一个参与者或幂等重试，直到结果明确。 |
| Cancel 先到怎么办？ | 在收款端持久化取消标记，拒绝迟到的 Prepare。 |
| Kafka 支持恰好一次处理，为什么还需要 Outbox？ | Outbox 让业务写入与发布意图原子提交。PostgreSQL 仍负责确保重复投递不会重复改变余额。 |
| Redis 或 Kafka 的顺序能否作为资金授权依据？ | 准确的授权必须在串行化更新的位置读取钱包的当前状态。 |
| 如何避免为一次审计查询回放完整历史？ | 从最近符合条件的钱包快照开始，通过 SQL 或归档清单读取后续序列。 |
| 如何处理热点商户？ | 先批量处理和隔离。只有支出约定允许时才拆分收款。 |
| 清算解释了什么？如何退款？ | 清算解释已扣款但尚未入账的资金。退款使用新的、独立授权的反向转账，并保留原有账目。 |

</div>

设计的关键边界是付款方持久化的 COMMIT。把决策、扣款、清算分录和发布意图放进一个本地事务，再让后续每一步都可以安全重试。这个方案保证单钱包正确性，但也带来短时跨钱包可见性差异、额外协调和写放大。能否达到每秒一百万笔转账，取决于实际负载下对这些开销的验证。
