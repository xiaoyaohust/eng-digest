---
title: "员工地址历史系统设计：时态区间、排斥约束与双时态查询"
description: "一个读多写少的时态数据服务：回答任意员工在任意时刻住在哪里，原子地记录搬家与历史更正，并用半开区间、员工级行锁和 PostgreSQL 排斥约束保证每条时间线都没有重叠。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/employee-address-history.zh-CN.png"
  alt: "员工地址历史系统设计。时态区间、排斥约束与双时态查询。"
  width: 1200
  height: 630
---

2026 年，一位 HR 管理员发现某位员工在 2015 到 2017 年之间其实住在别处。这次修正必须落在一段已有区间的中间，保持它前后的部分不变；在修改进行的过程中，任何一个询问“此人在 2016-03-01 住在哪里？”的薪酬任务，都不能看到两个答案，也不能一个答案都看不到。一分钟后，另一位在第一次修改之前就打开了同一条时间线的管理员，又提交了一个不同的修改。

很多人的第一反应是画一个数据平台：变更事件流、搜索索引、存历史的数据湖。这是误读了题目。1,000 万员工、每人平均 10 段区间，总共约 1 亿行；写入平均大约 8 秒一次。真正的难点在于每一个答案都必须在时间上正确：不能有重叠，不能有做了一半的更正，成功写入之后不能读到旧值，也不能悄悄丢掉别人做过的修改。

下面的设计把每位员工的时间线当作一个事务聚合（transactional aggregate）：

1. 区间在 PostgreSQL 中以半开区间 `[valid_from, valid_to)` 存储，相邻区间不会共享同一时刻；开放结尾表示“无上界”，而不是“截至今天”。
2. 时间点查询是在 B-tree 上做一次前驱（predecessor）查询，再做一次右边界检查。
3. 每次写入都先拿同一把员工级行锁，检查幂等 key 和 `If-Match` 版本，然后在一个本地事务里提交区间、版本、审计、幂等结果和 outbox 行。
4. 即使某条写路径绕过了这个协议，GiST 排斥约束（Exclusion Constraint）也会在数据库层拒绝重叠区间。
5. 变更通知通过事务性 outbox 发出；核心功能稳定后，再用双时态（Bitemporal）版本表回答“在版本 7 时我们认为地址是什么”。

## 1. 需求与时间语义

### 功能优先级

<div class="table-scroll" role="region" aria-label="功能优先级" tabindex="0">

| 优先级 | 能力 | 范围 |
| --- | --- | --- |
| P0.1 | 时间点查询 | 给定 `employee_id` 和时刻 `t`，返回 `t` 时刻唯一生效的地址；`t` 缺省为服务端当前时间。已知员工但没有区间覆盖 `t` 时，明确返回未知；服务从不推断过去或未来的地址。 |
| P0.2 | 录入地址或记录搬家 | 录入第一段或不冲突的历史区间，以及在指定生效时间记录一次搬家，必要时关闭前一段开放区间。支持未来已排定的搬家。 |
| P0.3 | 历史更正与补录 | 管理员覆盖一个明确的历史时间段。与之重叠的旧区间保留覆盖范围之外的残片，整个修改原子完成。补录缺失区间走同一路径。 |
| P0.4 | 并发修改与幂等重试 | 客户端超时重试不会把历史改两次；两位管理员不能覆盖对方尚未看到的版本；写入成功后立即可读。 |
| P1.1 | 时间线 | 按时间倒序分页列出员工的地址历史，可按时间窗口过滤；分页结果绝不混入两个版本的时间线。 |
| P1.2 | 审计与变更通知 | 记录谁、在何时、因何改了哪些区间；为有权限的 HR 下游提供可重试的变更通知，且不把消息传输放进写入延迟里。 |
| P2.1 | 双时态扩展 | 能回答“系统当时认为该员工在 `t` 的地址是什么”，而不只是今天更正后的事实。先支持按历史版本查询；只有在必须按墙上时间精确查询时，才增加提交时间索引。 |
| P3 | 不在范围内 | 同一地址多人居住、地址模糊搜索与地理编码、反向查询（例如“谁住在这个城市”）、跨员工的原子修改、完整的审批 UI、地图，以及跨地域 active-active 写入。 |

</div>

### 两种时间

这类系统的大部分 bug 来自把两只时钟混为一谈，所以在画任何表之前，先把语义定死。

- **有效时间（valid time）** 是地址在现实世界中成立的时间；**系统时间（system time，也叫事务时间 transaction time）** 是系统记录或得知这件事的时间。2026 年补录 2015 年的住址，`valid_from = 2015`，而不是 2026。
- 所有时刻都用 UTC 存成 `TIMESTAMPTZ`，API 使用带明确时区偏移的 ISO 8601。如果业务只关心“当地自然日”，就先确定业务时区并在边界处转换，或者把整列建模为 `DATE`。绝不在同一列里混用日期语义和时刻语义。
- 区间是半开的：`[valid_from, valid_to)`。`valid_to = NULL` 表示无上界，而不是“截至今天”，所以 2030 年才生效的搬家也能正确表示。`t = valid_to` 的时刻属于下一段；如果没有下一段，答案就是未知。

由此得到三个不变量，后面每一节都是为了守住它们。

- **I1.** 对同一员工，任意有效时刻最多只有一条地址生效。允许存在空洞（有些历史从未采集到），不强制连续覆盖。
- **I2.** 每一次成功的修改，其区间、版本递增、幂等结果和审计记录原子提交。
- **I3.** 对一位员工的每次成功修改都会让该员工的 `timeline_version` 加一。持有旧版本的客户端永远不能静默覆盖新版本。

一个小例子：`[2015, 2020)` Minneapolis，`[2020, +∞)` Seattle。查询 2020 年这个边界返回 Seattle；查询 2014 年返回未知。本文中只写年份是简写，真实输入都是明确的 UTC 时刻。

### 非功能需求

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 关注点 | 目标 |
| --- | --- |
| 正确性 | 不允许区间重叠、做了一半的修改，以及成功写入后读到旧地址。单员工读写具备线性一致（linearizable）的可见性：正常情况下从 leader 读取，故障切主需要 fencing 和耐久确认。 |
| 延迟 | 正常峰值下，时间点查询 p95 ≤ 50 ms、p99 ≤ 150 ms；普通写入 p95 ≤ 200 ms，小范围更正 p95 ≤ 500 ms。大批量导入异步分批执行。 |
| 可用性与持久性 | 读写 99.99%，这需要压测和多可用区演练，而不是单个数据库天然具备的属性。同地域内依靠同步耐久副本做到 RPO 0。整个地域灾难时，依靠异步备份与日志做到 RPO ≤ 5 分钟、RTO ≤ 60 分钟。没有安全的复制 quorum 时，服务宁可拒绝写入和强一致读，也不返回错误的事实。 |
| 隐私 | 家庭住址是 PII。按员工、角色和用途授权，传输与静态存储都加密，修改和读取都要审计。日志、事件和监控中绝不出现完整地址。保留期、删除和合规例外由业务与法务确定；“审计不可篡改”不等于永久保留 PII。 |
| 可扩展性 | 读多写少，以 `employee_id` 为边界分区。写冲突只局限在一个人的时间线内，永远不会变成全局锁。监控尾延迟、数据库饱和度、复制健康状况和异常长的时间线。 |

</div>

## 2. 容量估算

下面的数字是为了给设计施压而设定的假设，并非真实的 HR 流量。一个普通的内部 HR 系统需要的读 QPS 远低于此。如果实际规模更小，保留 schema，去掉缓存和分片即可。

### 流量

<div class="table-scroll" role="region" aria-label="流量估算" tabindex="0">

| 指标 | 假设 | 结果 |
| --- | --- | --- |
| 时间线规模 | 1,000 万员工 × 平均 10 段区间 | 约 1 亿条区间 |
| 读 | 平均 5,000 QPS，峰值 50,000 QPS（有很多依赖服务） | 约 4.32 亿次读/天 |
| 峰值读构成 | 95% 为时间点查询，5% 为时间线分页、每页约 10 条 | 4.75 万次时间点查询/秒 + 2,500 次时间线请求/秒 ≈ 7.25 万结果行/秒 |
| 峰值时间点响应量 | 每个时间点响应 0.5 KB | 约 24 MB/s，不含协议开销 |
| 写 | 每天 0.1% 的员工修改地址 | 每天 1 万次操作 ≈ 0.12 次/秒，导入时短时可达 100 次/秒 |

</div>

API 的写 QPS 低估了数据库的工作量。一次更正可能读写 `k` 段旧区间并产生左右残片，因此写成本要按触及的行数衡量，而不是按请求数。

### 存储

<div class="table-scroll" role="region" aria-label="存储估算" tabindex="0">

| 数据 | 估算 |
| --- | --- |
| `address_periods` | 每行逻辑大小 300–500 B × 1 亿 ≈ 30–50 GB。为 heap 与页开销、B-tree、GiST 索引和 MVCC 膨胀预留 2–3 倍：单份约 60–150 GB，之后用样本的 `pg_total_relation_size` 验证。 |
| 增长 | 如果每次写入净增一段区间，每年约新增 365 万段。 |
| `employee_address_state` | 1,000 万 × 约 100 B ≈ 1 GB 逻辑数据，另计索引和页开销。 |
| 变更审计 | 每天 1 万次变更 × 365 × 2–4 KB ≈ 每年 7–15 GB；按保留 7 年计约 51–102 GB。大量更正会放大这个数字。 |
| 幂等记录 | 保留 90 天 ≈ 90 万行。 |
| Outbox | 投递成功后保留 7 天 ≈ 7 万行，故障期间的积压另计。 |
| 访问审计 | 每天 4.32 亿次读 × 约 100 B 元数据 ≈ 每天 43 GB。 |

</div>

最后一行最容易被忽略。记录“谁读了哪个地址”的数据流，远大于地址本身。它进入一条独立的追加写管道，分区、压缩，并按合规要求保留，绝不写进每位员工的时间线表。

### 这些数字说明什么

单份几百 GB 完全在一个关系型集群的能力范围内。真正的难点是 5 万 QPS 的强一致读峰值、热点员工和正确性，而不是原始存储量。计划是先对单个 PostgreSQL 集群做压测，只有当 CPU、I/O、连接数或 p99 越过红线时，才按 `employee_id` 分片。以 16 个逻辑分片计，均匀峰值约为每分片 3,125 次读/秒。这不是吞吐承诺：偏斜、突发和降级时的余量仍需测试，物理节点也可以与逻辑分片解耦。副本、WAL 和备份另行规划容量。

## 3. 高层架构

架构里只有一条同步路径和一条异步路径。客户端需要等待的每一次读写，都从服务直接打到 PostgreSQL leader 上的单个员工分片。所有可以延迟的事情，例如通知 HR 系统或清理缓存条目，都在提交之后通过 outbox 进行。

<figure>
  <div role="region" aria-label="员工地址历史服务高层架构" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/architecture-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/employee-address-history/architecture-zh.svg" width="1000" height="848" loading="lazy" decoding="async" style="min-width: 760px;" alt="HR、员工和管理员客户端调用一个无状态的地址历史服务，服务内含鉴权、查询和变更模块。服务读写 PostgreSQL leader，其逻辑分片保存 employee_address_state、address_periods、address_outbox、address_change_log 和 address_idempotency；服务可选地查询按时间线版本命名的 Redis 缓存，leader 同步复制到其他可用区的备库。独立的访问审计管道记录读取行为。提交之后，Relay Worker 把 outbox 行发布到 Kafka，供 HR 下游系统和缓存清理消费。" /></a>
  </div>
  <figcaption>图 1. 实线是同步主路径。紫色虚线是可选缓存，始终要用 leader 上的版本校验。橙色虚线在提交之后运行，永远不在客户端的关键路径上。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 |
| --- | --- |
| 地址历史服务（Address History Service） | 无状态。按 `employee_id` 路由，统一认证并执行数据权限检查；执行时间点查询和时间线查询；写入时负责业务语义、幂等、行锁和区间切割算法。一个服务就够了，暂时没有理由拆成读写两个微服务。 |
| PostgreSQL leader | 唯一事实来源。每位员工的 state 行、区间、幂等记录、审计和 outbox 都位于同一个物理分片，所以一次修改就是一个本地事务。每个分片同步复制到另一个可用区。只有 leader，或满足强读条件的副本，才提供强一致读。 |
| Redis（MVP 不需要） | 缓存按员工和版本划分的完整时间线，而不是“某一天的地址”。默认强读直接查数据库；第 6 节的版本校验缓存只为热点员工而加。Redis 挂了不影响正确性。 |
| Relay Worker 与 Kafka/MQ | 读取已提交的 outbox 行并发布变更通知。客户端的响应从不等待 Kafka。消息队列不在查询或更正路径上，因此下游延迟永远不会让核心数据变旧。 |
| 访问审计管道 | 服务把读取记录发往独立的安全日志流，不进入核心数据流。如果政策要求敏感读取必须先持久审计才能返回，那么日志写入需要耐久确认，其吞吐和可用性都要纳入 SLO，日志不可用时读取 fail closed。 |

</div>

图里刻意省略了一些东西：网关、KMS、负载均衡和监控当然存在，但它们不改变本设计的任何决策。

## 4. 数据模型、存储选型与一致性

### 选择数据库

主查询是在一个 key（`employee_id` 加时间）上的有序查找，任何 B-tree 都能胜任。决定性因素在写入。一次更正不是简单的 KV put：它要为一位员工切割、删除、插入多行，以比较并设置（CAS）的语义递增版本，并写入审计和幂等记录，这些必须一起成功或一起失败。

<div class="table-scroll" role="region" aria-label="数据库选项" tabindex="0">

| 选项 | 适配点 | 代价 |
| --- | --- | --- |
| PostgreSQL（选用） | 本地事务、行锁和 GiST 排斥约束同时保证算法正确和数据库层的不变量。1 亿行、低写入量让关系型方案非常从容。 | leader 的读扩展、索引维护、WAL 和 VACUUM。负载增长后需要分片或读优化。 |
| MySQL / InnoDB | 同样的复合 B-tree 和员工级锁可以完成查询与原子更新，成熟的运维团队完全可以选它。 | 没有区间排斥约束。重叠检查完全依赖每个写入方遵守同一个加锁协议，而只锁已有区间保护不了空的范围。绕过协议的导入工具或后台任务可能造成重叠，因此写入口需要更严格的控制、测试和定期巡检。 |
| DynamoDB | `employee_id` 作为分区键、`valid_from` 作为排序键，降序 Query + Limit 1 即可找到前驱。预先创建 state item，用条件更新版本加 `TransactWriteItems` 原子写入有限数量的残片和日志。读吞吐容易扩展，也不用管理 leader。 | 多行更正会碰到事务的条目数与大小上限。不重叠只能依赖所有写入方遵守版本协议，没有数据库层的区间约束。大规模历史导入需要单独设计原子性。把整条时间线放进一个 item 再做版本 CAS，只在时间线一直很小时可行，item 大小、读写放大和热点 key 的问题会不断累积。 |
| 分布式 SQL | 当高写吞吐和多地域强一致已经是既定需求时值得考虑。自动分布和跨分区事务省去了手工分片。 | 每次写入都有共识延迟，运维更复杂，成本更高。并非所有产品都支持 PostgreSQL 的排斥约束，需要逐个验证，并且仍要让同一员工的写入串行化。这里用不着。 |

</div>

主查询不需要跨员工 JOIN，也不需要全文检索。它需要的是每位员工的多行事务加上不重叠不变量。所以设计从 PostgreSQL 起步，单个集群不够用时再按 `employee_id` 哈希分片。在这里加入 OpenSearch、Cassandra 或图数据库，只会增加运维负担，什么问题也解决不了。

### 时间线表

每位员工恰好有一行 `employee_address_state` 和任意多行 `address_periods`。state 行在员工进入系统时就预先创建，所以即使一个区间都没有，也有一行稳定的记录可以加锁。员工离职时不会物理删除历史。下面是简化版的核心 PostgreSQL schema；生产环境还会加上外键、权限和列级策略。

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE employee_address_state (
  employee_id BIGINT PRIMARY KEY,
  timeline_version BIGINT NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE address_periods (
  employee_id BIGINT NOT NULL REFERENCES
    employee_address_state(employee_id),
  period_id UUID NOT NULL,
  valid_from TIMESTAMPTZ NOT NULL,
  valid_to TIMESTAMPTZ NULL,
  address JSONB NOT NULL, -- validated structure
  source TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (employee_id, period_id),
  UNIQUE (employee_id, valid_from),
  CHECK (isfinite(valid_from)),
  CHECK (valid_to IS NULL OR
    (isfinite(valid_to) AND valid_to > valid_from)),
  EXCLUDE USING gist (
    employee_id WITH =,
    tstzrange(valid_from, valid_to, '[)') WITH &&
  )
);
```

`address` 是结构固定的 JSONB：`line1`、可空的 `line2`、`city`、可空的 `region`、按国家校验的 `postal_code`，以及 ISO 国家码 `country_code`。因为没有按城市搜索或聚合的需求，结构化 JSON 可以吸收各国地址字段的差异。服务端负责 schema 校验并限制长度。如果之后需要数据库层的字段约束或区域索引，再改成列式结构。PII 的字段规模和加密方式需要单独验证。

`period_id` 是内部标识。切割区间会生成新的 ID，残片不承诺继承旧 ID；新旧行之间的关系由审计记录建立。

### 两个索引，两份职责

- **索引 1：读路径。** `UNIQUE (employee_id, valid_from)` 会建立一棵 B-tree，同时拒绝两个起点相同的区间。PostgreSQL 可以反向扫描 B-tree，所以再建一个 `DESC` 索引是重复的。配合 `LIMIT 1` 就能找到任意时刻的前驱。
- **索引 2：正确性与写路径。** `EXCLUDE USING gist` 约束在 `employee_id` 相等且两个区间相交时拒绝写入。`NULL` 上界表示无界，半开区间允许相邻但禁止重叠。这个约束背后的 GiST 索引同时服务于第 7 节和第 8 节的重叠查询，因此不需要另建 `(employee_id, valid_to)` 索引。

`btree_gist` 扩展的作用，是让 `employee_id` 上的普通等值比较可以和区间运算符 `&&` 共用一个 GiST 索引。

### 幂等、审计与 Outbox 表

另外三张表也在同一个分片上。主键和唯一字段同时充当索引，字段类型是概念上的简写。

```sql
address_idempotency(
  employee_id BIGINT, idempotency_key TEXT,
  request_hash TEXT, actor_id TEXT,
  response_status INT, response_json JSONB,
  created_at TIMESTAMPTZ, expires_at TIMESTAMPTZ,
  PRIMARY KEY(employee_id, idempotency_key)
)

address_change_log(
  employee_id BIGINT, timeline_version BIGINT,
  action TEXT, actor_id TEXT, reason TEXT,
  idempotency_key TEXT, recorded_at TIMESTAMPTZ,
  before_periods JSONB, after_periods JSONB,
  PRIMARY KEY(employee_id, timeline_version)
)

address_outbox(
  employee_id BIGINT, timeline_version BIGINT,
  event_id UUID, event_type TEXT,
  created_at TIMESTAMPTZ, published_at TIMESTAMPTZ,
  next_attempt_at TIMESTAMPTZ, lease_until TIMESTAMPTZ,
  lease_token UUID, attempts INT,
  PRIMARY KEY(employee_id, timeline_version),
  UNIQUE(event_id)
)
-- relay index (partial index)
CREATE INDEX outbox_pending
ON address_outbox(next_attempt_at, event_id)
WHERE published_at IS NULL;
```

- **审计。** `address_change_log` 保存本次修改触及的完整新旧区间记录，包括 `period_id`、有效时间、地址和来源，而不是一行“更新成功”。`actor_id` 来自认证身份，更正操作必须填写 `reason`。`recorded_at` 是事务内的记录时间，不冒充准确的提交时间戳。只有受限角色可以读取审计，其保留和删除规则都是明确的。
- **幂等。** `response_json` 保存版本、变更 ID 与事件 ID，以及新建的区间 ID，而不是完整地址。`expires_at` 配合辅助索引和小批量删除，驱动后台清理。
- **Outbox。** 它是待投递状态，与不可篡改的审计分开存放，且不含地址 PII。部分索引（partial index）`outbox_pending` 只覆盖尚未发布的行，无论历史积累多少都保持很小。

### 隔离级别与强一致读

**写隔离。** `READ COMMITTED` 加上每位员工 state 行上的锁（`SELECT ... FOR UPDATE`）就够了，前提只有一个：所有写入口，包括导入和修复任务，都先拿同一把锁，再检查幂等和版本，然后才读取并修改区间。排斥约束是最后的兜底。普通读只有一条语句，天然得到一个快照；跨多条语句且需要与版本匹配的读，使用短的只读 `REPEATABLE READ` 事务。让所有写入都跑在 `SERIALIZABLE` 下只会增加重试，而且依然替代不了业务上的版本检查。

**强一致读。** 读请求默认走 leader。异步副本和 Redis 都不能直接返回刚写入的数据。这里的强一致指的是已提交的单员工版本，不承诺跨员工的全局原子快照。主备切换必须保证已确认的写不丢失，并且不会出现脑裂（split-brain）；只说一句“读主库”，配不上“强一致”这个词。

### 按版本命名的缓存

Redis key 是 `addr:timeline:{employee_id}:v{timeline_version}`，value 是来自同一个数据库快照的有序区间数组，上限约 200 段，更长的时间线不整体缓存。TTL 为 5–15 分钟并加随机抖动。value 可以表达缺失和空洞，所以不需要按天分桶。

强一致读先从 leader 读出 `timeline_version`，再去取这个确切的 key。未命中时，从一个一致快照中同时读出版本和区间，并以实际读到的版本写入缓存。它永远不读未经校验的“latest” key。版本读取仍然打到数据库，所以这个缓存主要帮助历史长或结构复杂的热点员工，并且只有在命中率和成本数据证明有收益时才加。

### 分片

按 `hash(employee_id)` 路由到固定的逻辑分片，让一位员工的所有表，以及所有唯一约束和排斥约束，都位于同一个数据库实例中。如果按 `valid_from` 分片，每次按员工查询都要 fan-out，更正会跨分区，约束也无法跨物理分片强制执行。审计数据之后可以迁到冷归档存储，但在线的审计和 outbox 行仍然在分片内原子提交。

## 5. 外部 API

API 只覆盖客户端到系统的调用，内部 worker 之间的 RPC 不属于这份契约。HTTP body 中所有时间都使用 ISO 8601。

### 鉴权与存在性

每个 endpoint 都认证调用方并检查员工级访问权限。响应不能让未授权的调用方得知某位员工是否存在：没有权限的调用方，无论该员工是否存在都得到相同的答复；只有对有权知道的调用方，才区分 403 和 404。

读取响应返回实际的 `timelineVersion`。写请求用 `If-Match` 作为该员工时间线版本的前置条件。这个版本刻意不用作省略 `at` 的时间点查询的 HTTP 强 `ETag`：时间自然向前推进时，当前地址可能改变却不产生新版本，例如一次已排定的搬家开始生效。

### 读取

```http
GET /v1/employees/{eid}/address?at=2020-01-01T00:00:00Z

200 { employeeId, at, timelineVersion: 7,
      period: { periodId, validFrom, validTo, address } }
200 { employeeId, at, timelineVersion: 7, period: null }
404  employee unknown (for authorized caller)
```

省略 `at` 时，服务端只解析一次“现在”。已知员工在 `at` 没有地址时返回 `200` 和 `period: null`，这与员工不存在是两回事。想要写入的客户端把版本原样带回：`If-Match: "7"`。HTTP 缓存和条件 GET 遵循各自的语义，与这个前置条件互相独立。

```http
GET /v1/employees/{eid}/addresses?from=&to=&limit=50&cursor=

200 { timelineVersion: 7, periods: [...], nextCursor: "..." }
```

`from` 和 `to` 可选，描述窗口 `[from, to)`。响应包含所有与窗口相交的完整原始区间，不按窗口裁切。单页最大 100 条。cursor 是不透明的，绑定员工、过滤条件、版本和最后一个 `valid_from`，客户端无法篡改。

### 一个写 endpoint，三种语义

```http
POST /v1/employees/{eid}/address-changes
Idempotency-Key: 0d7c...  (required)
If-Match: "7"            (required; first version is 0)

{
  "mode": "RECORD_MOVE" | "INSERT" | "CORRECT",
  "validFrom": "2020-01-01T00:00:00Z",
  "validTo": null,
  "address": {"line1":"...","city":"Seattle",
              "region":"WA","country_code":"US"},
  "reason": "historical correction"
}

200 { timelineVersion: 8, changeId: "event UUID",
      createdPeriodIds: [...] }
```

- **`RECORD_MOVE`** 只接受开放结尾（`validTo = null`）。没有历史时创建第一段；有历史时，只允许起点晚于最后一段开放区间的起点，并关闭那一段。如果已经排定了未来的搬家、最后一段不是开放区间，或者新起点早于最后一段的起点，它不做任何修改并返回 409，引导调用方改用 `INSERT` 或 `CORRECT`。普通的搬家永远不会误删已排定的未来区间。
- **`INSERT`** 严格插入 `[a, b)`，允许开放结尾，任何重叠都返回 409。适用于没有争议的补录和填空。
- **`CORRECT`** 用明确的覆盖区间 `[a, b)` 替换其中的事实，按需切割。`b = null` 表示有意覆盖从 `a` 开始直到无穷未来的一切，需要明确确认。只有授权管理员可以使用，并且必须填写 `reason`。

<div class="table-scroll" role="region" aria-label="写入状态码" tabindex="0">

| 状态码 | 含义 |
| --- | --- |
| 200 | 已生效，或是一次已成功请求的重放。即使时间线此后已经前进，重放也返回原来的 200。 |
| 400 | 非法的时间范围或地址。 |
| 403 | 调用方无权操作该员工或该模式。 |
| 404 | 员工未知（仅对有权知道的调用方）。 |
| 409 | 所选模式下的区间冲突，或同一个幂等 key 对应了不同的请求。 |
| 412 | `If-Match` 落后于当前版本。重新读取时间线，再明确地提交一个新请求。 |
| 428 | 缺少 `If-Match`。 |
| 429 | 配额或热点员工保护。 |
| 503 | 服务当前无法保证结果正确。用同一个 key 重试。 |

</div>

### P1 与 P2 扩展读取

- `GET /v1/employees/{eid}/address-changes?beforeVersion=&limit=50` 供有权限的审计人员按时间倒序翻阅变更记录，使用 keyset 分页。
- `GET /v1/employees/{eid}/address?at=...&asOfVersion=5` 是 P2 扩展：查询在历史版本 5 时，系统认为 `at` 时刻生效的是哪个地址。不具备该能力的部署返回明确的“feature not supported”错误，绝不忽略这个参数、悄悄返回今天的答案。

## 6. P0.1 时间点查询

不需要扫描完整历史。对于时刻 `t`，取 `valid_from ≤ t` 中最大的那一段，即前驱。如果它的 `valid_to` 已经过去，`t` 就没有地址。证明只需一句话：如果更早的某段也包含 `t`，它必然与前驱重叠，违反 I1。因为允许空洞，最后这一步检查不可省略。

流程是：认证与授权，按 `employee_id` 路由，解析 `t`，从 leader 读取 state 行和唯一的候选区间，检查右边界，返回地址或未知，并附上同一快照中的 `timeline_version`。

```sql
SELECT s.timeline_version, p.period_id, p.valid_from,
       p.valid_to, p.address
FROM employee_address_state s
LEFT JOIN LATERAL (
  SELECT period_id, valid_from, valid_to, address
  FROM address_periods
  WHERE employee_id = s.employee_id AND valid_from <= :t
  ORDER BY valid_from DESC
  LIMIT 1
) p ON (p.valid_to IS NULL OR :t < p.valid_to)
WHERE s.employee_id = :eid;
```

`s` 没有行表示员工未知；有行但 `p.period_id IS NULL` 表示已知员工在 `t` 没有地址。在 `(employee_id, valid_from)` 的 B-tree 上反向走到一个候选，通常是 O(log N) 的索引寻址加 O(1) 的检查。但这并不保证没有 heap 访问、I/O 或 MVCC 可见性检查的开销，所以要在真实统计信息和数据偏斜下用 `EXPLAIN ANALYZE` 验证执行计划。

不要把 `valid_to` 条件挪进带排序的 `LIMIT 1` 子查询。结果依然正确，但当 `t` 落在空洞里时，数据库会反向扫过许多不满足过滤条件的旧行才会放弃。把右边界检查放在 `LIMIT` 之外，工作量就被限制在一行。

<figure>
  <div role="region" aria-label="半开有效时间区间与前驱查询" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/valid-time-lookup-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/employee-address-history/valid-time-lookup-zh.svg" width="1000" height="760" loading="lazy" decoding="async" style="min-width: 760px;" alt="一位员工的时间线：2010 到 2014 年住 Austin，之后空洞到 2016 年，2016 到 2020 年住 Minneapolis，2020 到 2030 年住 Seattle，并已排定 2030 年起搬到 Denver 且无上界。查询 2009 年没有前驱，返回 null。查询 2015 年找到 Austin，但右边界检查失败，返回 null，因为空洞绝不补全。查询 2020 年返回 Seattle，因为边界属于后一段。查询 2026 年返回 Seattle，因为 Denver 尚未生效。查询 2031 年返回 Denver。" /></a>
  </div>
  <figcaption>图 2. 前驱是 t 之前（含 t）最大的起点。右边界检查把空洞变成明确的 null，而不是最近的旧地址；开放结尾的区间（Denver）在起点之前同样被排除。</figcaption>
</figure>

### 容易踩坑的边界情况

- 在 `t = 2020`，也就是搬家生效的那一刻，只返回新地址。
- 落在空洞里的答案是 `null`。用最近的旧地址去填补它是正确性 bug，不是什么便利。
- `valid_to = NULL` 是开放上界，不代表“现在”。排除尚未开始的区间靠的是 `valid_from`。
- “当前地址”同样是在 `now` 时刻的 as-of 查询。直接找 `valid_to IS NULL` 的那一行是错的，因为它可能要到未来才生效。

### 缓存路径（仅用于热点员工）

从 leader 读出 `s.timeline_version = v`，读取 `addr:timeline:{eid}:v{v}`，在有序数组里二分查找前驱，再做同样的右边界检查。未命中时，在一个只读 `REPEATABLE READ` 事务里读取 state 和区间，并以该快照实际的版本写入缓存。

每个缓存值都对应构建时已经提交的某个版本。如果某次写入在版本读取之后才提交，这次读可以线性化在它读到旧版本的那一刻。写入之后才开始的读会看到新版本，所以即使旧 key 还没被删除，也永远不会被命中。第 11 节的图 4 完整展示了这个时序。

### 失败模式

- **副本延迟。** 强一致读从不走异步副本。
- **缓存过期、Redis 超时或失效事件丢失。** 版本校验加 TTL 让它们无害。Redis 不可用时回退到 leader，并配合限流，避免回退本身引发雪崩。
- **粒度过粗的 key。** 类似 `(employee_id, day)` 的 key 在一天内时间线改了两次时会返回错误地址，所以 key 用的是版本。
- **数据库超时。** 有界重试并加抖动，然后返回 429 或 503。绝不把旧结果冒充为强一致读。

### 扩展

单节点上的成本主要是 B-tree 页与 heap I/O、连接数，以及对热点员工的重复读取。优先使用 prepared statement、连接池、合适的索引，并让热页常驻内存，然后再按员工水平分片。热点员工可以使用版本化的时间线缓存，并对同一版本的未命中做 single-flight 合并，但版本读取仍留在 leader 上。

如果真的要卸载强一致读，应使用带读屏障（read barrier）的线性一致只读副本，或一致的分布式 SQL，而不是 TTL 缓存。如果可以接受非功能需求上的降级，必须由客户端显式选择最终一致读，与默认的强一致读契约区分开。

## 7. P0.2 记录搬家与插入区间

正常的搬家是追加（append），补录是严格插入（strict insert）。两者都不允许变成任意覆盖。每条命令都先拿 state 行锁并检查版本，之后才读取或修改区间。

流程是：开启事务，锁住 `employee_address_state`，检查幂等和 `If-Match`（见第 9 节），然后读取起点最晚的那一段。注意它并不是“当前时刻的地址”。

```sql
SELECT period_id, valid_from, valid_to
FROM address_periods
WHERE employee_id = :eid
ORDER BY valid_from DESC LIMIT 1;
```

**`RECORD_MOVE`。** 没有任何行时，插入 `[a, NULL)`。否则要求最后一段 `valid_to = NULL` 且 `a > last.valid_from`，执行 `UPDATE address_periods SET valid_to = :a WHERE employee_id = :eid AND period_id = :last_id`，再插入新的 `[a, NULL)`。这两条语句与版本递增、审计、幂等记录和 outbox 行一起提交。

**`INSERT`。** 用下面的重叠查询检查冲突（第 8 节也复用它），没有任何重叠才插入。排斥约束是数据库层的最终检查。

```sql
SELECT period_id, valid_from, valid_to, address, source
FROM address_periods
WHERE employee_id = :eid
  AND tstzrange(valid_from, valid_to, '[)') &&
      tstzrange(CAST(:a AS TIMESTAMPTZ),
                CAST(:b AS TIMESTAMPTZ), '[)');
```

例子：旧时间线是 `[2015, +∞)` A，记录一次 2020 年搬到 B。结果是 `[2015, 2020)` A 加上 `[2020, +∞)` B。查询 2019 年返回 A，查询 2020 年返回 B。未来的搬家同理，今天读取仍然返回 A。

### 坑

- 如果开放区间是已排定的 `[2030, +∞)`，今天记录的搬家绝不能悄悄改写这个计划。它返回冲突，由管理员明确发起 `CORRECT`。
- 对 `INSERT` 来说，相邻边界合法，重叠不合法。
- 调用外部服务（例如地址标准化）时绝不能持有数据库行锁。先校验，再进入短事务。

### 失败模式

- **`UPDATE` 成功而 `INSERT` 超时，或进程崩溃。** 整个事务回滚。任何人都看不到“没有地址”的中间状态。
- **对空时间线的两个并发首次插入。** 稳定存在的 state 行让它们串行化。锁 `address_periods` 只会锁住零行，什么也保护不了。等待者醒来后重新检查版本，得到 412 或继续执行。
- **约束冲突** 映射为 409 并回滚。瞬时错误用原来的幂等 key 重试。

### 扩展

同一员工的写入几乎从不并发，行锁也只阻塞这位员工，所以不同员工可以并行。保持事务短小，并设置 lock timeout。对同一个人的频繁重复修改设置员工级配额。长时间运行的导入按员工分批，绝不在等待网络时跨多个员工持有锁。

## 8. P0.3 历史更正

一次更正把覆盖区间从每个与之相交的旧区间中减去，然后插入新区间。它在员工锁下一次性原子完成。它可以填补覆盖范围之内的缺失部分，但绝不填补范围之外的空洞。

流程：校验模式、权限和必填的 `reason`；锁 state 行并检查幂等和版本；用第 7 节的 GiST 重叠查询取出所有重叠区间（`k` 行）；计算残片；删除所有重叠行；插入左右残片和新区间；递增 `timeline_version`；写入审计的 before/after、幂等结果和 outbox 行；提交。

```text
new interval = [a, b)     -- b may be infinity
for each overlapping old [s, e):
    if s < a:
        retain [s, a) with old address/source
    if b is finite and (e is infinity or e > b):
        retain [b, e) with old address/source
    delete old row
insert all retained fragments
insert [a, b) with new address/source
```

实现上先删除所有重叠行，再插入残片和新区间。如果在父行删除之前就插入残片，会触发排斥约束，因为它在每条语句上立即检查。删除和插入在同一个事务中，所以其他事务永远看不到两者之间的那一刻。每个残片保留原来的地址和来源，并获得新的 `period_id` 和 `created_at`；审计的 before/after 记录了沿袭关系。相邻且地址相同的区间可以由后台任务择机合并，但这不是正确性的必要条件，并且不能丢掉来源信息。

```text
Before:   [2010----------------2020) A
Correct:        [2015---2017) B
After:    [2010-2015) A [2015-2017) B [2017-2020) A

Before:   [2010-2014) A   gap   [2016----+inf) C
Correct:       [2013-----------2018) B
After:    [2010-2013) A [2013-2018) B [2018-+inf) C
```

第一个例子保留了同一段区间的左右两侧。第二个例子覆盖了多段旧区间和它们之间的空洞。验证 2013 和 2018 这两个边界：每个都只返回一个地址。原来位于空洞中的 2015 现在明确是 B，而这次更正之外的所有未知时刻依然未知。如果 `b` 为 `NULL`，就没有右残片，更正会覆盖 `a` 之后所有已排定的未来地址，这正是它需要明确用户意图的原因。

<figure>
  <div role="region" aria-label="历史更正：在一个事务内切割区间" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/correction-split-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/employee-address-history/correction-split-zh.svg" width="1000" height="1000" loading="lazy" decoding="async" style="min-width: 760px;" alt="一次覆盖 2012 到 2018 年、地址为 B 的更正与 A、D、C 三段相交。A 保留 2011 到 2012 年的左残片，D 被完全吞没，覆盖范围内 2015 到 2016 年的空洞变为 B，C 保留从 2018 年开始且无上界的右残片，覆盖范围之外 2009 到 2011 年的空洞仍为未知。下方是事务的八个步骤：锁 state 行、检查幂等、检查 If-Match、执行 GiST 重叠查询、删除并插入、把 timeline_version 递增到 8、写入审计、幂等和 outbox 行，以及在排斥约束保护下提交。旁边列出复用 key 时的 409、If-Match 过期时的 412，以及崩溃时的回滚。" /></a>
  </div>
  <figcaption>图 3. 上：减去 [a, b) 后，每一侧最多留下一个残片，范围之内的一切被吞没，范围之外的空洞保持不变。下：整个修改是 state 行锁下的一个事务，排斥约束在提交前完成检查。</figcaption>
</figure>

### 坑 1：锁住不存在的行

重叠查询，或者对已有区间执行 `SELECT ... FOR UPDATE`，都锁不住一个没有任何行的范围。两个事务可能都看到“没有重叠”，然后同时插入。先锁 state 行，就把每位员工变成了一个事务聚合。排斥约束能拦住绕过协议的写入方，但它无法决定如何切割，也无法阻止管理员基于过期的视图覆盖历史。

### 坑 2：“最后写入者获胜”不是冲突策略

锁解决的是物理竞态；`If-Match` 解决的是意图冲突。管理员 A 和 B 都看到版本 7。A 提交了版本 8。随后 B 拿到锁，得到明确的 412，而不是悄悄覆盖 A 的修改。B 重新读取版本 8，确认之后，用新的幂等 key 和新版本再次提交。

### 坑 3：减去一毫秒

不要用“下一段起点减一毫秒”来伪造连续性。精度、微秒和时区都会让这个技巧失效。直接使用半开区间的边界。在应用层把无上界当作无穷大处理，而不是去和 `NULL` 比较。跨夏令时（DST）的日期转换要在明确指定的时区中进行，服务端从不默默转换当地日期。

### 失败模式

- **中途崩溃或约束冲突** 会原子回滚。
- **死锁或连接被杀** 会结束事务并释放锁。按错误类别有界重试，并保留同一个 key。
- **更正了错误的范围** 由 412、必填的 reason、对原始区间的审计、授权检查以及 UI 中的预览来拦截。撤销它是另一次更正，删除审计记录永远不是解决办法。
- **数据漂移。** 定期巡检重叠或非法的区间，以及 state 版本与审计轨迹之间的断档。绝不自动用最近的记录填补空洞。

### 扩展

GiST 索引把工作量限制在重叠集合内，成本随受影响的区间数 `k` 增长，另加索引寻址和每行的索引写入。因为区间互不重叠，覆盖范围的左右边界最多各产生一个非空残片，其余部分被完全覆盖；但最坏情况下仍要删除 `k` 行。

为同步操作设置重叠区间数的上限，例如 1,000 段，并根据压测调整。拒绝超出上限的请求，转交受控的维护任务处理。这个任务必须保持单员工原子性，例如在低峰期执行一个较大的事务；它不能把一次替换拆成多个对读者可见的部分提交。如果某位员工的历史变得极大，应升级到 P2 版本模型或设计新的可见性指针，而不是把一位员工拆到多个分片。普通员工大约只有 10 段区间，所以这很少成为瓶颈。随着增长，监控 `k`、锁等待、GiST 与 heap 膨胀以及 WAL 流量。

## 9. P0.4 幂等、并发与部分失败

幂等的含义是一次操作只产生一次业务效果，仅靠唯一的 `period_id` 保证不了这一点。修改本身、版本、原始响应、审计和待发布事件必须在同一个数据库事务中提交。HTTP 超时无法说明事务到底有没有提交。

```sql
BEGIN;
SELECT timeline_version FROM employee_address_state
WHERE employee_id=:eid FOR UPDATE;
-- 1. lookup address_idempotency by (eid, key)
--    match hash + actor -> return recorded result
--    different request -> 409
-- 2. compare timeline_version with If-Match -> 412
-- 3. execute INSERT / MOVE / CORRECT
-- 4. update state SET timeline_version=v+1, updated_at=...;
-- 5. insert audit + outbox (each keyed by eid, v+1)
-- 6. insert idempotency with original response
COMMIT;
-- respond only after successful COMMIT
```

`request_hash` 是对所有有语义的内容做的确定性哈希：模式、标准化后的请求体、员工 endpoint 与操作者，以及 `If-Match`。认证与授权先执行，所以同一个 key 下换了 payload 或换了操作者，都不可能重放别人的响应。

重放检查在版本检查之前执行，这个顺序很重要。假设原请求把版本从 7 推进到 8，但响应丢失了。客户端带着 `If-Match: 7` 和同一个 key 重试。因为先查 key，客户端拿到的是原来的版本 8 响应，而不是误导性的 412。不同 key 且版本过期的请求仍然得到 412。

<div class="table-scroll" role="region" aria-label="部分失败矩阵" tabindex="0">

| 情形 | 结果 |
| --- | --- |
| 提交之前失败 | 所有修改都不存在，重试即可。 |
| 提交成功但 HTTP 响应丢失 | 重试命中 key，拿到原始响应。 |
| 两个完全相同的请求同时到达 | state 行锁让它们串行化，第二个会查到幂等记录。 |
| 数据库故障，提交结果未知 | 返回 503，要求用原 key 重试；恢复后通过查询幂等表得到确定结果。 |
| 地址写入与审计或 outbox 分属不同事务 | 禁止。单一事务彻底消除“地址已提交，却没有审计或事件”的状态。 |

</div>

检测到重复请求时，绝不再次递增版本，也不会写第二条审计或第二个事件。90 天的幂等期内保证可以重放。过期之后无法再拿到原始响应，但单调递增的版本保证旧的 `If-Match` 无法再次应用一个已经成功过的修改。客户端不得用新的 key 和新的版本去盲目重试旧请求；那是一次新的操作。

**扩展。** 每次写入只查一条幂等主键、更新一行 state、写一条审计和一条 outbox，全部随员工分片扩展。按 `expires_at` 小批量清理，避免大的 `DELETE` 阻塞表；定期归档审计。锁等待只局限于单个员工，通常远低于读压力。

## 10. P1.1 时间线查询与稳定分页

按 B-tree 上的 `valid_from` 倒序做 keyset 分页（Keyset Pagination），不要用 `OFFSET`，后者翻得越深扫描越多。两次分页请求之间可能落下一次更正，造成重复或遗漏，所以 cursor 中携带 `timeline_version`。

流程是在只读 `REPEATABLE READ` 事务中读取 `state.timeline_version`。如果带了 cursor 且其版本已不匹配，服务返回 412，由客户端重新开始，而不是悄悄混合新旧版本。否则执行：

```sql
SELECT period_id, valid_from, valid_to, address
FROM address_periods
WHERE employee_id = :eid
  AND (:cursor_from IS NULL OR valid_from < :cursor_from)
  AND (:to IS NULL OR valid_from < :to)
  AND (:from IS NULL OR valid_to IS NULL OR valid_to > :from)
ORDER BY valid_from DESC
LIMIT :limit_plus_1;
```

- 窗口谓词是对 `[from, to)` 的相交判断。
- `valid_from` 在员工内唯一，所以下一页从最后一个 `valid_from` 之下开始；多取一行（`limit + 1`）即可判断是否还有下一页。
- 生产环境中，服务根据传入了哪些参数生成固定的 SQL 变体，因为可选的 `OR` 条件会误导查询规划器。
- 对于长时间线配窄窗口的情况，可以先按第 6 节的思路找到 `from` 的前驱，然后只扫描窗口内的起点，并在前驱确实覆盖 `from` 时把它加进来；或者利用现有的 GiST 重叠索引再排序。不要为每一种罕见组合都建索引。

**坑与失败。** cursor 经过签名，不能跨员工或跨过滤条件复用。并发修改会触发版本检查并要求重新开始；本设计既不长时间持有事务，也不承诺跨页快照。如果客户端确实需要在写入持续进行时读取一个固定的历史快照，应由 P2 版本表提供，而不是维持一个长时间的数据库事务。读取失败时返回重试或限流响应。

**扩展。** 单页大小和单员工的历史规模都是有界的。长历史和整条时间线导出改为异步任务。热点员工使用版本化的时间线缓存，高 QPS 靠分片路由解决。P1 查询拥有独立的并发配额，不能抢光 P0 查询的连接和 I/O。

## 11. P1.2 审计与变更通知

审计在写事务中同步持久化，通知是异步的。消息队列不需要恰好一次（exactly-once）投递；重要的是下游状态最终正确收敛，并且重试永远不会产生重复的副作用。

写入提交时，`address_change_log(eid, version)` 和 `address_outbox(eid, version, event_id)` 已经存在。Relay Worker 通过 pending 索引找到到期的行。它在一个短事务里执行 `SELECT ... FOR UPDATE SKIP LOCKED`，写入自己的租约和 token 后提交。然后以 `employee_id` 为分区 key 发布到 Kafka。broker 确认之后，只在 `lease_token` 仍然是自己的那一行上设置 `published_at`。失败或租约过期时，该行按退避策略重试。多个 Relay Worker 可以并行抢占。

```text
Event:
{eventId, employeeId, timelineVersion, eventType}
-- no address details / PII payload
```

事件不包含地址细节，也不含任何 PII。审计人员按版本倒序读取变更：

```sql
SELECT timeline_version, action, actor_id, reason,
       recorded_at, before_periods, after_periods
FROM address_change_log
WHERE employee_id=:eid AND timeline_version < :before_v
ORDER BY timeline_version DESC LIMIT :limit;
```

第一页省略 `before_v` 谓词。before/after 两列是被修改区间的差异（diff），不是完整快照。从当前状态逆推可以还原历史版本，但不适合高 QPS 的系统时间查询；P2 为此专门增加了版本表。

<figure>
  <div role="region" aria-label="按版本命名的缓存读取与 Outbox Relay" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/cache-and-outbox-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/employee-address-history/cache-and-outbox-zh.svg" width="1000" height="930" loading="lazy" decoding="async" style="min-width: 760px;" alt="上：管理员提交版本 8 之后，客户端的读请求到达服务，服务从 PostgreSQL leader 读到 timeline_version 为 8，在 Redis 上查询版本 8 的 key 未命中，读取包含版本和区间的可重复读快照，以 5 到 15 分钟的 TTL 回填版本 8 的 key，并返回带版本 8 的区间。过期的版本 7 key 永远不会被读取，latest key 不被允许。下：Relay Worker 用 SKIP LOCKED 和租约 token 抢占一行待发布的 outbox，以 employee_id 为 key 发布到 Kafka，收到 broker 确认后，只有仍持有租约时才标记为已发布。Kafka 供给按 eventId 去重的 HR 下游系统和缓存清理消费者。失败情形：ack 之后崩溃会重新发布同一个 eventId，过期 worker 的标记只更新 0 行，毒消息进入 DLQ，Kafka 故障只会让积压增长。" /></a>
  </div>
  <figcaption>图 4. 上：版本由 leader 决定，Redis 只回答这个确切版本，所以过期条目可以存在，却永远不会被读到。下：Outbox Relay 至少投递一次，租约 token 阻止过期 worker 标记别人的抢占，消费者按 eventId 去重。</figcaption>
</figure>

### 为什么是至少一次，以及消费者要做什么

如果发布成功后 worker 在标记之前崩溃，事件会被再次发送。如果先标记再发布，丢的就是事件。本设计选择至少一次（at-least-once）。`eventId` 对同一次已提交的修改永久不变，消费者在自己的事务中按 `eventId` 去重，或者对物化视图做按版本的幂等更新。

Kafka key 只能保证消息到达分区之后的顺序。多个 Relay 和重试并不能保证按数据库版本顺序发布。只需要最新状态的消费者把事件当作提示：通过服务强一致地重新读取完整的当前时间线（多页时校验版本），并且只在快照比本地版本更新时原子地应用。迟到的事件永远不会覆盖更新的版本。必须逐版本处理的消费者则要检测版本断档，先缓冲，再从审计或重放接口补齐缺失的版本。

### 失败模式

- **Kafka 宕机。** 地址修改照常成功，outbox 持续积累。按积压时长、磁盘和重试次数告警，积压超过安全阈值后限制非关键导入。
- **broker ack 丢失，或两个 worker 争抢同一租约。** 同一个 `eventId` 会再次发布。租约 token 阻止过期的 worker 标记别人的抢占，消费者负责去重。
- **毒消息（poison event）** 进入 DLQ 并告警，经人工或自动修复后回放。它永远不会被算作已投递。
- **审计插入失败。** 整个业务事务回滚。
- **消费者严重落后。** 从当前状态重建，或从版本日志补齐。不要把 Kafka 有限的保留期当作永久历史。

### 扩展

平均写入只有 0.12 次/秒，正常情况下 outbox 和事件流都不是瓶颈。历史导入的峰值和 broker 故障需要做容量与追赶速率规划：按分片并行 relay，按员工 key 分区，批量发布。原始审计只有具备相应权限才能读取，冷归档或合规删除也不能绕过审计政策。缓存清理消费者可以尽力删除旧版本的 key；强一致读从不依赖它是否及时。

## 12. P2.1 双时态扩展

有效时间说明地址在什么时候成立；系统版本说明系统是在哪一次修订中得知它的。当前的 `address_periods` 表加上 `updated_at` 无法还原系统当时的认知，因为一次更正会删除旧区间。审计日志足以支持偶尔的取证，但要高效地回答这类问题，必须把两个维度都存下来。

例子：系统版本 7 时，时间线上是 `[2010, 2020)` A。版本 8 补录了 `[2015, 2017)` B。查询 2016 年，在版本 7 下返回 A，在版本 8 下返回 B。拿 `valid_from` 去和 `recorded_at` 比较是概念错误，两个问题都回答不了。

<figure>
  <div role="region" aria-label="双时态模型：有效时间 × 系统版本" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/employee-address-history/bitemporal-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/employee-address-history/bitemporal-zh.svg" width="1000" height="800" loading="lazy" decoding="async" style="min-width: 760px;" alt="两行有效时间条。在版本 7 下，员工 2010 到 2020 年住在 A，所以 t 等于 2016 返回 A。在版本 8 下，时间线是 2010 到 2015 年 A、2015 到 2017 年 B、2017 到 2020 年 A，所以 t 等于 2016 返回 B。address_period_versions 表中 p1 的 sys_from 为 3、sys_to 为 8，p2、p3、p4 的 sys_from 为 8、sys_to 为 NULL。说明框解释了 P0.1 的前驱技巧为何不能跨版本使用，以及按墙上时间的 asKnownAt 查询需要可信的提交时间到版本映射。" /></a>
  </div>
  <figcaption>图 5. 每一行是某个系统版本眼中的有效时间线。同一个时刻得到不同答案，而且各自对所问的版本都正确。只有被这次更正触及的行才获得新的系统版本。</figcaption>
</figure>

扩展方案保留 `address_periods` 作为当前事实的快速读表，并在同一分片上增加 `address_period_versions`，在同一个事务中更新。上线时从已验证的当前状态初始化。除非迁移了审计，更早的版本明确标记为不可用；系统不能声称拥有它其实没有的完整历史。

```sql
address_period_versions(
  employee_id BIGINT, period_id UUID,
  valid_from TIMESTAMPTZ, valid_to TIMESTAMPTZ,
  address JSONB, source TEXT,
  sys_from_version BIGINT, sys_to_version BIGINT NULL,
  PRIMARY KEY(employee_id, period_id, sys_from_version)
)
-- closed/open system version range [sys_from, sys_to)
-- optional 2-dimensional exclusion on employee_id,
-- valid range && and int8range(system version) &&
-- index for typical point read:
-- (employee_id, valid_from DESC, sys_from_version DESC)
```

当一次修改把版本从 `v` 推进到 `v+1` 时，每个被删除或被修改区间对应的活跃版本行设置 `sys_to_version = v+1`。新的或修改后的区间写入 `sys_from_version = v+1`、`sys_to_version = NULL` 的行。未改变的区间不复制。`RECORD_MOVE` 截断旧的开放区间时，同样关闭旧版本行并新建截断后的版本。版本行与当前投影一起提交。I1 扩展为：对同一员工，在同一系统版本、同一有效时刻，最多只有一行生效。

```sql
SELECT period_id, valid_from, valid_to, address
FROM address_period_versions
WHERE employee_id=:eid
  AND valid_from <= :t
  AND (valid_to IS NULL OR :t < valid_to)
  AND sys_from_version <= :v
  AND (sys_to_version IS NULL OR :v < sys_to_version)
ORDER BY valid_from DESC LIMIT 1;
```

先确认 `v` 是保留期内的已知版本。不同系统版本中的旧事实可能在有效时间上重叠，所以 P0.1 那种“先找任意前驱再验证”的捷径不再成立：在 2016 年，所有版本中最大的 `valid_from` 属于一行在版本 7 时根本不存在的记录。在 `(employee_id, valid_from DESC, sys_from_version DESC)` 上建 B-tree 并按系统版本过滤是可行的，但历史很长时它会扫描大量失效版本。要做二维过滤，可以在 `employee_id`、`tstzrange(valid_from, valid_to, '[)')` 和 `int8range(sys_from_version, sys_to_version, '[)')` 上建 GiST 索引，用两个区间包含谓词检索；还可以选择加一个排斥约束，拒绝在两个维度上都重叠的行。

### 先做 `asOfVersion`，之后再谈 `asKnownAt`

按真实墙上时间查询（“2026-03-01 09:00 UTC 时我们认为地址是什么”）是更强的要求。它需要一个可信的、按每位员工提交顺序记录的“提交时间 → 版本”映射，以及明确定义的可见性边界和精度。事务开始时的 `now()` 和普通的 `updated_at` 都不是提交时间。如果存储引擎保留了提交时间戳，可以持久化这个映射；如果通过按提交顺序的 CDC 构建映射，服务要公布追赶水位线（watermark），只对已覆盖的时间范围返回确定的结果。API 以版本号作为明确契约，不承诺一个尚未实现的严格 `asKnownAt`。

### 失败模式与成本

- 如果版本表写入失败，主表随之一起回滚。
- 扩展上线之前发生的更正，无法仅凭当前区间还原。保留变更日志，并公布真正可用的历史范围。超出保留期时返回“history unavailable”，而不是默认使用当前地址。
- 大量更正会放大版本索引、审计存储和查询成本。按政策冷归档旧历史，对低频的历史查询限流，并测量二维索引的成本。普通的 HR 查询继续使用 P0.1 的当前事实表，永远不为双时态付出代价。

## 13. 扩展与可靠性

### 扩展路线

1. **单个 PostgreSQL leader**，配多个可用区的同步耐久副本、连接池和指标。压测时间点查询和时间线查询，并在热点员工上验证版本化缓存。
2. **逻辑分片。** 当 CPU、I/O、连接数或 p99 越过红线时，按 `hash(employee_id)` 建立逻辑分片，每个分片各自复制。
3. **带 fencing 的重新分片。** 迁移某位员工所在的逻辑分片时使用路由 epoch 和写入 fencing，并且必须把 state、区间、审计、幂等和 outbox 一起迁移。先复制，再通过 CDC 追赶，短暂停写、校验，然后切换到唯一的新写入者，确保永远不会有两个 leader 同时接受写入。正常请求始终只访问一个分片。

### 故障恢复

- leader 崩溃时，严格 fencing 之后晋升一个拥有所有已确认写入的副本。如果没有安全的候选者，就 fail closed。为了可用性强行提升一个落后节点，是用一次短暂的中断换来错误的答案。
- 保留 PITR 和加密备份，并定期演练恢复。恢复之后，用审计和版本检查验证一致性。重放未确认的 outbox 行时保持原 `eventId`，消费者保持幂等。
- 跨地域灾难恢复的目标与同地域故障切换的目标分开设定。它们是成本不同的两种承诺。

## 14. 可观测性与测试

### 监控什么

<div class="table-scroll" role="region" aria-label="关键指标" tabindex="0">

| 领域 | 指标 |
| --- | --- |
| API | 时间点查询、时间线分页和更正的 p95、p99 延迟与错误率。 |
| 数据库 | 查询计划、CPU、I/O、连接数、复制延迟和同步副本健康状况。 |
| 正确性 | 排斥约束冲突次数、412 与 409 比例、锁等待、每位员工的区间数，以及更正的重叠规模 `k`。 |
| 通知 | 最老的未发布 outbox 时长、待发布数量、消费者延迟和 DLQ 大小。 |
| 缓存 | 命中率和 leader 版本校验的 QPS。 |
| 安全 | 在独立安全日志中追踪异常访问模式。日志中永远不出现家庭住址。 |

</div>

### 测试清单

- **边界：** 相邻区间、空洞、开放结尾、已排定的未来搬家，以及跨越多段区间并留下左右残片的更正。
- **并发：** 对空时间线的两次首次插入、两个持有同一旧版本的更正、原请求的重复提交、原 key 换了 payload，以及提交后响应丢失。
- **投递与缓存：** Kafka ack 之后 worker 崩溃、缓存路径上的版本竞态，以及 leader 切换。
- **双时态：** 对同一个 `t` 分别按 v7 和 v8 查询，得到不同且正确的结果。
- **基于属性的测试（property-based testing）** 随机生成连续的修改序列，每一步之后检查不变量，最重要的是：任意 `t` 最多命中一个区间。

## 15. 值得坚持的取舍

<div class="table-scroll" role="region" aria-label="设计取舍" tabindex="0">

| 决策 | 替代方案 | 理由 |
| --- | --- | --- |
| 在 PostgreSQL 中按员工做事务聚合 | 事件溯源流水线或数据湖 | 规模完全放得进一个关系型集群；多行原子性和数据库强制的不重叠规则才是硬需求。 |
| 半开区间 `[valid_from, valid_to)`，`NULL` 表示无上界 | 闭区间或“减一毫秒”的结尾 | 边界只属于一段，相邻合法，未来的搬家也能表示。 |
| 锁 state 行 | 锁已有区间，或处处 `SERIALIZABLE` | 没有行的范围无法加锁，可串行化的重试也表达不了业务意图。 |
| 每次写入都带 `If-Match` 版本 | 最后写入者获胜 | 并发的管理员得到 412，而不是悄悄抹掉彼此的修改。 |
| 先查重放，再查版本 | 先查版本 | 响应丢失后重试的请求拿到原来的 200，而不是错误的 412。 |
| 按版本命名的缓存，版本由 leader 决定 | TTL 缓存或 `(employee_id, day)` key | 过期条目可以存在，但永远不会被当作更新的版本返回。 |
| 事务性 outbox，至少一次投递 | 在请求内直接发布到 Kafka | Kafka 故障不阻塞写入，也不存在没有事件的已提交修改。 |
| 先做 `asOfVersion`，再做 `asKnownAt` | 用 `now()` 作为墙上系统时间 | 版本号是精确的；按墙上时间查询需要一个刻意构建的可信提交时间映射。 |

</div>

这首先不是一个存储容量问题，而是一个读多写少的时态正确性问题。把每位员工的时间线做成事务聚合，在数据库中强制有效时间区间互不重叠，通过前驱索引回答时间点查询，按员工扩展，并且永远不拿正确性去换别的东西。
