---
title: "秒杀系统设计：流量漏斗、Redis 闸门与热点行批量提交"
description: "如何让 250 万人同时抢 1 万件商品而绝不超卖：用无状态的各层拒绝 1M RPS 峰值中约 98% 的请求，用 Redis Lua 闸门放行剩下的少数，再由批量提交的 PostgreSQL 事务判定谁真正买到。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/flash-sale-system.zh-CN.png"
  alt: "秒杀系统设计。流量漏斗、Redis 闸门与热点行批量提交。"
  width: 1200
  height: 630
---

秒杀开始的那一刻，点击量约为每秒 100 万次（1M RPS），而最热门的商品只有 1 万件。几百万人在同样的几秒里按下同一个按钮。系统绝不能卖出第 10,001 件，必须守住每个人的限购，必须给每位抢到的人留十分钟付款，还必须把没付款的库存重新放出来卖，同时绝不能误放已经付过款的商品。

面对这个问题，有两种直觉，方向正好相反。一种是把每次点击都直接写进数据库，但一行库存每秒只能处理几百个事务，而且连接池会先被打满。另一种是让 Redis 决定一切，它又快又原子，直到第一次主从切换：已经确认过的扣减消失了，新的主节点会把同样的库存再卖一遍。

下面的设计用便宜的无状态层拒绝约 98% 的请求，把保证正确性的代价只花在剩下的少数请求上。有一条分工贯穿全文：**Redis 负责快速拒绝，PostgreSQL 负责判定谁买到。** 如果 Redis 出错，最多是多放几个人通过闸门，数据库会拦住他们。对这些用户来说体验有点尴尬，但绝不会超卖。

1. CDN、waiting room（排队等候室）和无状态的 Gateway 校验，在碰到任何有状态组件之前，把 1M RPS 压到最多 50K RPS。
2. Redis Lua 脚本放行的件数大致等于库存，其余的人一次往返就被拒绝。
3. Kafka 按 SKU 分区，让 Worker 只更新一次库存行就能提交约 200 单，把单个 SKU 的吞吐从每秒几百单提高到几千单。
4. 库存、限购额度、订单和 outbox 的行位于同一个分片，一个本地事务就能全部覆盖。
5. 支付和过期通过对同一行订单做条件更新来竞争，只有一方会赢；而且只有支付赢了之后才真正扣款。

## 1. 需求与范围

### 功能优先级

<div class="table-scroll" role="region" aria-label="功能优先级" tabindex="0">

| 优先级 | 能力 | 范围 |
| --- | --- | --- |
| P0.1 | 抢购下单，不超卖 | 用户点击“抢购”后，系统占住库存并创建一张待支付订单。任何时刻，已占加已售都不能超过总库存。 |
| P0.2 | 每人限购与幂等 | 每个用户对每个 SKU 最多买 `L` 件，例如 2 件。连点、多设备和重试都不能突破限购，也不能产生第二张订单。 |
| P0.3 | 限时支付与释放 | 必须在 10 分钟内付款。未付款的库存重新可卖，已付款的订单绝不会被误释放。 |
| P1.1 | 公平的 waiting room | 控制用户进入抢购路径的速率，让网速和点击次数都无法提高任何人的机会。 |
| P1.2 | 活动页与库存展示 | 展示价格、倒计时，以及三种库存状态之一：有货、暂时售罄、已售罄。 |
| P2.1 | 防刷与反欺诈 | 拦截脚本和批量注册的账号。 |
| P2.2 | 运营控制 | 活动配置、预热、暂停和追加库存。 |
| P3 | 不在范围内 | 优惠券叠加、购物车合并结算、退货、物流、开售提醒，以及多仓库存分配。 |

</div>

### 三个会改变设计的问题

大多数澄清问题只是调整一个数字，而下面这三个会决定需要哪些组件。

<div class="table-scroll" role="region" aria-label="会改变设计的问题" tabindex="0">

| 问题 | 本文的假设 | 如果答案相反 |
| --- | --- | --- |
| 可以少量超卖再补偿吗？ | 不可以，卖的是实物商品。 | 如果卖虚拟券，可以让 Redis 直接充当库存真相，省掉队列和批量写库。 |
| 限购按 SKU 还是按整场活动？ | 按 SKU。 | 按整场活动限购时，额度和库存不再位于同一分片，需要跨分片协调（第 8 节）。 |
| 用户能接受 1 到 3 秒的“处理中”吗？ | 能。 | 如果不能，就去掉队列，改为同步写库，并把库存拆成多行（第 5 节）。 |

</div>

### 非功能需求

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 关注点 | 目标 |
| --- | --- |
| 正确性 | `available + reserved + sold = total` 恒成立，限购不可突破。 |
| 峰值流量 | 1M RPS 抢购点击，持续约 10 秒。 |
| 抢购接口延迟 | P99 200 ms 内回答“已受理”或“没抢到”。 |
| 最终结果延迟 | 已受理的请求 P99 在 3 秒内知道是否买到。 |
| 少卖容忍度 | 允许短暂少卖。未付款的库存在过期后 2 分钟内重新可卖。 |
| 可用性 | 活动页和 waiting room 99.99%。抢购路径一致性优先，数据库不可用时停止受理订单。 |
| 持久性 | 已经告知用户“抢到”的订单，在损失一个可用区时也不丢。 |
| 隔离 | 秒杀使用独立的 Redis、Kafka topic 和数据库，不会拖慢主站的正常下单。 |

</div>

## 2. 容量：一个漏斗和一个热点行

规划场景是一场活动 100 个 SKU，每个 1 万件，共 100 万件。500 万人参与，开抢后前 10 秒平均每人点击两次。最热的 SKU 吸引了其中 250 万人，占全部流量的一半。

### 流量漏斗

<div class="table-scroll" role="region" aria-label="流量漏斗估算" tabindex="0">

| 层 | 计算 | 峰值 |
| --- | --- | --- |
| 活动页读取 | 500 万用户 × 10 次刷新 / 300 秒，峰值系数取 5 倍 | 约 1M QPS，全部由 CDN 承担 |
| 抢购点击 | 500 万 × 2 / 10 秒 | 1M RPS，其中最热 SKU 占 500K |
| 准入后到达 Purchase API | 每个 SKU 限 10K/秒，全场限 50K/秒 | 50K RPS |
| 通过 Redis 闸门 | 总数大致等于库存 | 全场共约 1M 次 |
| 写入数据库 | 约 60 秒内卖完 100 万件 | 平均 17K 单/秒，按 40K 单/秒设计 |

</div>

从 1M RPS 到每秒 17K 单，意味着约 98% 的流量必须在到达有状态组件之前被拒绝。

### 热点行才是真正的瓶颈

一个 SKU 的库存是一行。一次更新持有行锁的时间，等于事务内的往返加上一次跨可用区同步复制的提交，合计约 2 到 5 ms。因此逐单提交时，一个 SKU 的上限只有每秒 200 到 500 个事务。1 万件要卖 20 到 50 秒，远远达不到 3 秒的目标。

如果一个事务处理 200 单、耗时约 20 ms，理论速率是每秒 10K 单。本设计按它的一半来规划，即每个 SKU 每秒 5K 单。

本文的表结构和 SQL 也在一台 2 核测试机上计时过。这些结果只能说明数量级，上线前必须在生产硬件和同步复制下重新测量。

<div class="table-scroll" role="region" aria-label="单个 SKU 的实测吞吐" tabindex="0">

| 方式 | 单个 SKU 的吞吐 |
| --- | --- |
| 逐单事务，提交额外延迟 3 ms，20 个并发客户端 | 约 190 单/秒 |
| 每个事务 200 单，单个 Worker | 约 14,500 单/秒 |
| Redis 闸门 Lua 脚本，单个 key | 约 120,000 次/秒 |

</div>

加机器解决不了必须串行更新的单行，批量提交可以。这是本设计引入队列的首要原因，削峰排在第二。

<figure>
  <div role="region" aria-label="流量漏斗与热点行批量提交流水线" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/traffic-funnel-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-system/traffic-funnel-zh.svg" width="1000" height="1010" loading="lazy" decoding="async" style="min-width: 760px;" alt="上部：漏斗从 1M RPS 的抢购点击，收窄到 Gateway 和 waiting room 之后的 50K RPS，再到全场约 1M 次通过 Redis 闸门，最后是跨 8 个分片每秒写入 17K 到 40K 单；约 98% 的流量在有状态组件之前被拒绝。中部：逐单提交每秒只有 190 到 500 单，因为每次提交都要持有行锁 2 到 5 ms；200 单一批规划为 5K，实测约 14.5K。下部：Order Worker 锁住库存行、过滤重投的订单、读取用户额度、按 offset 顺序在内存中判定并用 unnest 写回，提交事务，写结果键，最后才提交 Kafka offset。" /></a>
  </div>
  <figcaption>图 1. 无状态层去掉约 98% 的流量。剩下的部分受限于每个 SKU 的一把行锁，所以 Worker 把一次同步提交的成本分摊到 200 单上。</figcaption>
</figure>

### 存储与机器

<div class="table-scroll" role="region" aria-label="存储与机器估算" tabindex="0">

| 项目 | 计算 | 结果 |
| --- | --- | --- |
| 一场活动的数据 | 100 万单 × 约 1 KB（订单、额度、支付、outbox） | 1 GB，算上索引和三副本约 6 GB |
| 数据库分片 | 40K 单/秒 ÷ 每分片 5K 单/秒 | 8 个主库 |
| Kafka 写入 | 50K/秒 × 300 B | 15 MB/s，很小 |
| Redis 内存 | 100 万单 × 2 条记录 × 约 100 B | 200 MB |
| 结果轮询 | 最坏情况 50K/秒 × 3 秒在途 × 每秒轮询 1 次 | 150K QPS，由 Redis 承担 |
| API Gateway | 1M RPS ÷ 单机 20K，再留一倍余量 | 约 100 台 |

</div>

存储不是约束。设计的其余部分都围绕漏斗和那一行库存展开。

## 3. 高层架构

一次抢购只需要等到 Kafka 确认请求已经持久化为止。之后的一切都在后台完成，客户端通过轮询获得结果。支付走另一条路，同步写入数据库。

<figure>
  <div role="region" aria-label="秒杀系统高层架构与同步异步分界" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/architecture-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-system/architecture-zh.svg" width="1000" height="1190" loading="lazy" decoding="async" style="min-width: 760px;" alt="客户端从 CDN 读取静态页和准入 JSON，并把被放行的抢购请求发给 API Gateway，由它做鉴权、限流和无状态的 ticket 校验。Purchase API 调用 Redis 闸门，然后写入 Kafka 的 purchase-request topic，同步部分到此结束。Order Worker 每批读取 200 单，用一个事务写入按活动和 SKU 分片的 PostgreSQL，其中包含 sale_items、inventory、user_quota、orders、payments 和 outbox。CDC 把变更发布到 Kafka 的 order-events topic，供归还 Redis 闸门名额、履约、通知和“我的订单”视图消费。右侧，Payment Service 与支付服务商交互并同步写入 PostgreSQL，Expiry Worker 释放未付款的库存。" /></a>
  </div>
  <figcaption>图 2. 青色实线是同步调用。Kafka 确认写入之后，抢购路径转为异步；右侧的支付路径则一直同步到数据库。橙色虚线在后台运行。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 | 出错时的影响 |
| --- | --- | --- |
| CDN / Edge | 静态页、商品状态 JSON 和准入阈值文件 | 展示变旧，不影响正确性。 |
| API Gateway | 鉴权、按用户限流、无状态校验 ticket | 请求被直接拒绝。 |
| Purchase API | 调用闸门、写 Kafka、返回 202、提供轮询 | 客户端用同一个幂等键重试。 |
| Redis 闸门 | 每个 SKU 剩余的放行名额，快速拒绝 | 可能多放或少放，但不会造成超卖。 |
| Kafka `purchase-request` | 按 SKU 分区，把并发请求变成可以批量处理的有序流 | 积压消化期间，用户等待变长。 |
| Order Worker | 一个事务处理一批，判定谁买到 | 重启后重放，靠 `order_id` 去重。 |
| PostgreSQL | 库存、额度、订单和支付的唯一真相 | 系统停止受理新的抢购。 |
| Payment Service | 创建支付、处理 PSP webhook、把订单推进为已支付 | 由 webhook 重试或主动查询补齐。 |
| Expiry Worker | 找出过期未付的订单，释放库存和额度 | 释放变慢，短暂少卖。 |
| Kafka `order-events` | 由 outbox 产生，归还闸门名额并驱动下游系统 | 下游变慢，订单不受影响。 |

</div>

### 同步到哪里为止

- **同步：** 点击 → Gateway → Redis 闸门 → Kafka 写入成功（`acks=all`）→ 202。如果闸门已空，客户端在这里就会得到 `SOLD_OUT`。
- **异步：** Worker 批量写入数据库，客户端轮询，通常需要 1 到 2 秒。
- **同步：** 支付 webhook 直接写数据库，从不进入 `purchase-request` 队列。每个 SKU 的支付频率只有每秒几十笔，没有热点行问题需要解决，直接写还能省掉一段延迟。
- **异步：** 归还闸门名额、履约、通知和“我的订单”视图，全部由 outbox 事件驱动。

### 为什么用两个 topic

`purchase-request` 承载的是命令：“请处理这个请求”，只有 Order Worker 消费它。`order-events` 承载的是事实：“这件事已经发生”，有很多消费者。两者需要不同的保留时间、不同的分区数和不同的积压告警，共用一个 topic 会让每项配置都变成折中。

## 4. 数据模型

### 按 SKU 分片，因为争用就在那里

一次抢购要扣库存、占额度、建订单、写 outbox，这四件事必须一起成功或一起失败。按 `(sale_id, sku_id)` 分片时，四张表的相关行都在同一个分片上，一个本地 ACID 事务就够了。

```text
vshard   = hash(sale_id, sku_id) % 1024
order_id = 'v' + vshard + '-'
           + hash128(sale_id, sku_id, user_id, idempotency_key)
```

- **ID 自带路由。** 轮询和支付只凭 `order_id` 就能找到分片，不用广播，也不用查映射表。
- **ID 由幂等键推导。** 重试的请求会得到同一个 ID，重复请求由主键去掉。
- **可以手动摆放。** 从 `vshard` 到物理数据库的映射是一张由我们控制的表。活动商品提前已知，所以可以把 100 个 SKU 均匀摆到 8 个数据库上，两个爆款绝不会碰巧落在一起。

代价是“我的订单”这种按 `user_id` 的查询会触及所有分片。解决办法是由 `order-events` 流写入主站的订单视图，该视图按 `user_id` 分片，允许延迟几秒。

如果改为按 `user_id` 分片，限购会变得很容易，但每次扣库存都变成跨分片事务，而且它们仍然全部争抢同一行库存。热点在哪一侧，事务边界就应该放在哪一侧。

### `sale_items`：活动配置

```sql
CREATE TABLE sale_items (
  sale_id        BIGINT,
  sku_id         BIGINT,
  price_minor    BIGINT NOT NULL,       -- smallest currency unit
  currency       CHAR(3) NOT NULL,
  per_user_limit INT NOT NULL,
  start_at       TIMESTAMPTZ NOT NULL,
  end_at         TIMESTAMPTZ NOT NULL,
  status         TEXT NOT NULL,         -- SCHEDULED | LIVE | PAUSED | ENDED
  version        BIGINT NOT NULL DEFAULT 0,
  PRIMARY KEY (sale_id, sku_id)
);
```

它与 `inventory` 分成两张表，因为活动期间 Worker 几乎一直持有库存行的锁。如果 `status` 也放在那一行，运营按下“暂停”时，就要排在他们想要停掉的流量后面等锁。

### `inventory`：库存真相

```sql
CREATE TABLE inventory (
  sale_id   BIGINT,
  sku_id    BIGINT,
  total     INT NOT NULL,
  available INT NOT NULL,               -- can be sold
  reserved  INT NOT NULL,               -- held, awaiting payment
  sold      INT NOT NULL,               -- paid
  PRIMARY KEY (sale_id, sku_id),
  CHECK (available >= 0 AND reserved >= 0 AND sold >= 0),
  CHECK (available + reserved + sold = total)
);
```

两个 `CHECK` 约束是最后一道防线。即使应用代码有 bug，数据库也会拒绝提交超卖的事务。

### `user_quota`：限购

```sql
CREATE TABLE user_quota (
  sale_id  BIGINT,
  sku_id   BIGINT,
  user_id  BIGINT,
  held_qty INT NOT NULL CHECK (held_qty >= 0),  -- unpaid + paid
  PRIMARY KEY (sale_id, sku_id, user_id)
);
```

在 `orders` 上加 `UNIQUE (sku_id, user_id)` 约束看起来更简单，但有两处行不通。限购 2 件时，用户可以分两单各买 1 件，这个约束不允许；订单过期后用户应该可以再抢一次，这个约束也会挡住他。

### `orders` 与 `payments`

```sql
CREATE TABLE orders (
  order_id        TEXT PRIMARY KEY,
  sale_id         BIGINT NOT NULL,
  sku_id          BIGINT NOT NULL,
  user_id         BIGINT NOT NULL,
  qty             INT NOT NULL,
  amount_minor    BIGINT NOT NULL,      -- price snapshot at order time
  status          TEXT NOT NULL,
  reject_reason   TEXT,                 -- SOLD_OUT | LIMIT_REACHED | PAUSED
  created_at      TIMESTAMPTZ NOT NULL,
  expires_at      TIMESTAMPTZ,          -- database write time + 10 minutes
  paid_payment_id TEXT,                 -- which payment won
  paid_at         TIMESTAMPTZ
);
CREATE INDEX orders_expiry ON orders (sale_id, sku_id, expires_at)
  WHERE status = 'PENDING_PAYMENT';

CREATE TABLE payments (
  payment_id    TEXT PRIMARY KEY,       -- same vshard prefix as the order
  order_id      TEXT NOT NULL,
  psp_ref       TEXT UNIQUE,
  amount_minor  BIGINT NOT NULL,
  status        TEXT NOT NULL,
  next_retry_at TIMESTAMPTZ
);
CREATE INDEX payments_retry ON payments (next_retry_at)
  WHERE status IN ('INITIATED', 'CAPTURE_PENDING',
                   'VOID_PENDING', 'REFUND_PENDING');
```

```text
orders:    (new) ---> REJECTED
             |
             v
       PENDING_PAYMENT ---> EXPIRED       (timeout, stock released)
             |
             v
            PAID ---------> CANCELED      (capture failed for good)

payments:  INITIATED ---> CAPTURE_PENDING ---> CAPTURED
             |
             +----------> VOID_PENDING -----> VOIDED
             |
             +----------> REFUND_PENDING ---> REFUNDED
```

`orders_expiry` 是 partial index（部分索引），只包含待支付订单。订单一旦支付或过期就离开索引，所以索引大小跟随在途订单数，不会随历史增长。`payments_retry` 对仍需处理的支付做同样的事。

被拒绝的请求也会写一行 `REJECTED`，这样轮询总能从数据库得到确定的答案。行数不会失控，因为闸门已经把能到达这里的请求限制在大致等于库存的量级。

### `outbox`

```sql
CREATE TABLE outbox (
  event_id      TEXT PRIMARY KEY,       -- 'released:' + order_id; repeats conflict
  event_type    TEXT NOT NULL,          -- OrderCreated | OrderRejected | OrderPaid | StockReleased
  partition_key TEXT NOT NULL,          -- sku_id
  payload       JSONB NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL
);
```

事件 ID 由事件类型和订单 ID 拼成，所以同一事件写两次会违反主键，而不会产生第二个事件。

### Redis key

<div class="table-scroll" role="region" aria-label="Redis key" tabindex="0">

| Key | 类型 | 内容 |
| --- | --- | --- |
| `gate:{sale:sku}` | integer | 还能放行多少件 |
| `held:{sale:sku}` | hash | `user_id` → 已放行件数 |
| `seen:{sale:sku}` | hash | `order_id` → 件数，归还后改为 `R` |
| `result:{order_id}` | string | `PROCESSING`（TTL 60 秒）或最终结果（TTL 5 秒） |

</div>

花括号是 Redis Cluster 的 hash tag。它让前三个 key 落在同一个 slot，一个 Lua 脚本才能同时操作它们。

## 5. 技术选型及其代价

### 库存真相放在哪里

下面四个选项都能支撑一套可用的秒杀系统，区别在于各自要付出什么代价。

<div class="table-scroll" role="region" aria-label="库存存储对比" tabindex="0">

| | Redis 当真相 | PostgreSQL 按 SKU 分片（选用） | DynamoDB | Spanner / CockroachDB |
| --- | --- | --- | --- | --- |
| 单个 SKU 的吞吐 | 约 100K/秒 | 逐单几百，批量约 5K/秒 | 每个事务最多 100 个动作，约 49 单一批，可达几千/秒 | 逐单更低，也需要批量 |
| 四项修改原子完成 | Lua 内可以，但订单不在 Redis 里 | 一个本地事务 | `TransactWriteItems` | 一个事务，可以跨分片 |
| 主节点故障 | 可能丢失已确认的扣减 | 同步复制，不丢 | 不丢 | 不丢 |
| 查找过期订单 | ZSET | Partial index | 需要 GSI，最终一致 | 二级索引 |
| 按 SKU 对账 | 需要单独写程序 | 一条 SQL，一个快照 | 需要导出或扫描 | 一条 SQL |
| 主要代价 | 超卖风险 | 自己管理分片 | 热点 item 上的冲突会取消整批 | 提交延迟和价格更高 |

</div>

**为什么 Redis 不当真相。** Redis 够快，也够原子，问题出在故障切换。复制是异步的，主节点可能确认了扣减、还没复制出去就宕机，被提升的副本会带着更大的数字继续卖。Redis 官方文档明确说明，Redis Cluster 不保证强一致，`WAIT` 也不能把它变成强一致存储。按每秒放行 1 万件、复制延迟 100 ms 计算，一次切换可能超卖约 1,000 件。

**为什么选 PostgreSQL 而不是 DynamoDB。** DynamoDB 能达到吞吐目标。在这里决定不选它，有两个原因。

- 支付和过期也会更新同一行库存。DynamoDB 事务遇到并发修改会整体取消，所以一笔支付就可能让 49 单的批次重来。PostgreSQL 的行锁让后来的事务等几毫秒再继续，不会浪费已经做完的工作。
- 核心不变量是“库存行等于订单行之和”。PostgreSQL 用 `CHECK` 约束和一条 `GROUP BY` 就能在同一快照里验证，DynamoDB 则要靠应用代码和离线扫描。

如果团队没有数据库运维能力，或者活动规模波动极大，DynamoDB 是更好的选择，代价是接受更复杂的重试和对账。

**什么时候换成 Spanner 或 CockroachDB。** 有两种需求值得这样做：限购要跨 SKU，例如整场活动限 2 件；或者库存必须由多个地域同时写入。这时跨分片提交的延迟不可避免，而数据库自带的事务比手写的 TCC 协议更可靠。

### 一定需要队列吗

<div class="table-scroll" role="region" aria-label="同步写库与批量队列对比" tabindex="0">

| | 同步写库 | Kafka 加批量 Worker（选用） |
| --- | --- | --- |
| 用户体验 | 一次响应就给出最终结果 | 先返回 202，再轮询 1 到 2 秒 |
| 如何突破单行瓶颈 | 把库存拆成 20 到 50 行 | 把 200 单合并成一次行更新 |
| 该办法的代价 | 尾货碎片：每行只剩 1 件时，买 2 件的请求会失败，要逐行去找 | 多一个组件，多一段延迟 |
| 突发流量 | 占住 API 线程和数据库连接 | 堆积在 Kafka，数据库负载保持平稳 |
| 最适合 | 单个 SKU 库存在几百件以内 | 单个 SKU 1 万件以上，且多个爆款同时开售 |

</div>

如果库存只有 300 件，逐单提交一两秒也就卖完了。这种情况下应该去掉 Kafka，直接同步写库。

### 为什么是 Kafka

<div class="table-scroll" role="region" aria-label="队列对比" tabindex="0">

| | Kafka（选用） | SQS FIFO | Redis Streams |
| --- | --- | --- | --- |
| 同一 SKU 内有序 | Partition | Message group | 每个 SKU 一个 stream |
| 一次能取同一 SKU 多少条 | 几百条 | 最多 10 条 | 几百条 |
| 确认之后是否会丢 | `acks=all` 加 `min.insync.replicas=2`，单个 broker 故障不丢 | 不丢 | 会和闸门一起丢 |
| 运维 | 较重 | 最轻 | 轻 |

</div>

批量大小直接决定单个 SKU 的吞吐。SQS FIFO 一次最多返回 10 条消息，而且同组的当前批次处理完之前，不会给出下一批。按每批 15 ms 计算，大约是每秒 700 单，1 万件需要 15 秒。Kafka 一次能交出 200 条，2 到 3 秒就能完成。如果可以接受 20 秒出结果，SQS 会是更好的选择，因为不需要运维集群。

### 各类数据的一致性

<div class="table-scroll" role="region" aria-label="一致性选择" tabindex="0">

| 数据 | 一致性 | 原因 |
| --- | --- | --- |
| 库存、额度、订单状态 | 强一致：`READ COMMITTED` 加行锁 | 这里出错就是超卖或重复扣款。 |
| Redis 闸门 | 近似值，允许偏差 | 数据库会再判定一次。 |
| 页面上的库存状态 | 延迟 1 到 2 秒 | 只影响展示。 |
| 我的订单、通知 | 最终一致 | outbox 保证最终送达。 |

</div>

## 6. 外部 API

### 商品与活动状态

```http
GET /v1/sales/{sale_id}/items/{sku_id}          CDN, TTL 1s

200 { "price_minor": 1999, "currency": "USD", "per_user_limit": 2,
      "start_at": "...", "server_time": "...",
      "stock_state": "AVAILABLE" }   // AVAILABLE | HELD_OUT | SOLD_OUT
```

`HELD_OUT` 表示全部库存都被占住，但还有人没付款，所以值得等。`SOLD_OUT` 表示 `sold = total`，用户可以离开了。

### Waiting room

```http
POST /v1/sales/{sale_id}/items/{sku_id}/ticket       before the sale, login required
200 { "ticket": "<signed: sale, sku, user_id, issued_at>" }

GET  /v1/sales/{sale_id}/items/{sku_id}/admission    CDN, TTL 1s, same body for everyone
200 { "seed": "...", "threshold": 0.0042,
      "state": "OPEN", "next_poll_ms": 3000 }
```

### 抢购

```http
POST /v1/sales/{sale_id}/items/{sku_id}/orders
Idempotency-Key: 7f3c...
X-Sale-Ticket: <ticket>
{ "qty": 1 }

202 { "order_id": "v0417-9ab2...", "status": "PROCESSING",
      "poll_after_ms": 500 }
```

`user_id` 从登录态取，绝不从 body 取，否则任何人都可以替别人消耗额度。

<div class="table-scroll" role="region" aria-label="抢购状态码" tabindex="0">

| 状态码 | 含义 | 客户端动作 |
| --- | --- | --- |
| 202 | 已受理，还没有买到 | 轮询 |
| 200 | 同一幂等键的重复请求，结果已出 | 展示结果 |
| 403 `NOT_ADMITTED` | 还没轮到该用户 | 等待 `next_poll_ms` |
| 409 `SOLD_OUT` / `LIMIT_REACHED` | 没有库存，或已达限购 | 停止 |
| 429 | 请求过多 | 退避 |
| 503 | 闸门或 Kafka 不可用 | 用同一个幂等键重试 |

</div>

### 订单状态与支付

```http
GET  /v1/orders/{order_id}
200 { "status": "PENDING_PAYMENT", "amount_minor": 1999, "expires_at": "..." }
200 { "status": "REJECTED", "reason": "SOLD_OUT" }

POST /v1/orders/{order_id}/payments
201 { "payment_id": "v0417-c01d...", "psp_client_secret": "..." }

POST /v1/webhooks/psp                                called by the PSP, signature verified
```

卡号由客户端直接交给支付服务商（PSP），绝不经过这些服务。

## 7. P0.1 抢购下单，不超卖

250 万人抢 1 万件。把每个请求都写进数据库会耗尽连接池，只依赖 Redis 又会在故障切换时丢失扣减。所以判定要做两次。Redis 脚本把几百万请求筛到约 1 万个；随后 Order Worker 每次取 200 条消息，在一个事务里锁住库存行、判定、写订单、扣库存。不超卖的保证来自第二步的行锁和 `CHECK` 约束，与 Redis 是否正确无关。

### 第 1 步：无状态拒绝

Gateway 校验登录和 ticket，每个用户每秒只允许 1 次请求，每个 SKU 总计限 10K/秒。被拒绝的请求不会碰到 Redis。

### 第 2 步：Redis 闸门

```lua
-- KEYS: gate, held, seen     ARGV: order_id, user_id, qty, limit
if redis.call('HEXISTS', KEYS[3], ARGV[1]) == 1 then return 'DUP' end
local left = redis.call('GET', KEYS[1])
if not left then return 'NOT_READY' end
local qty  = tonumber(ARGV[3])
local held = tonumber(redis.call('HGET', KEYS[2], ARGV[2]) or '0')
if held + qty > tonumber(ARGV[4]) then return 'LIMIT' end
if tonumber(left) < qty then return 'SOLD_OUT' end
redis.call('DECRBY', KEYS[1], qty)
redis.call('HINCRBY', KEYS[2], ARGV[2], qty)
redis.call('HSET', KEYS[3], ARGV[1], qty)
return 'OK'
```

一种诱人的简化写法是先 `DECR`，结果为负再 `INCR` 加回来。它有两个漏洞。如果进程在两条命令之间崩溃，计数会永久偏低，造成少卖。而且售罄之后，大量请求会把计数压到很深的负数，这时归还 1 件，计数仍然是负的，谁也买不到这一件。上面的脚本先检查再扣减，计数永远不会变负。

### 第 3 步：写 Kafka，再返回 202

操作顺序是固定的：先用 `SET NX` 写入 `result:{order_id} = PROCESSING`，再以 `key = sku_id`、`acks=all` 写入 Kafka，Kafka 确认之后才返回 202。

`PROCESSING` 必须先写。没有它，每次轮询仍在队列里的订单都会在 Redis 落空，进而打到数据库。它还必须使用 `NX`，并且先于 produce，否则动作快的 Worker 可能已经写好最终结果，又被 API 用 `PROCESSING` 覆盖掉。

### 第 4 步：一批一个事务

一个 SKU 只存在于一个 partition，Worker 按 offset 顺序处理一批消息。

```sql
BEGIN;                                  -- READ COMMITTED

-- (1) lock this SKU and read its configuration
SELECT i.available, s.status, s.per_user_limit, s.price_minor
FROM inventory i JOIN sale_items s USING (sale_id, sku_id)
WHERE i.sale_id = :sale AND i.sku_id = :sku
FOR UPDATE OF i;

-- (2) messages redelivered by Kafka: skip orders that already exist
SELECT order_id FROM orders WHERE order_id = ANY(:order_ids);

-- (3) quota already held by the users in this batch
SELECT user_id, held_qty FROM user_quota
WHERE sale_id = :sale AND sku_id = :sku AND user_id = ANY(:user_ids);

-- decide in memory, in offset order:
--   order_id already seen in this batch  -> skip
--   status is not LIVE                   -> REJECTED (PAUSED)
--   held + qty > limit                   -> REJECTED (LIMIT_REACHED)
--   available < qty                      -> REJECTED (SOLD_OUT)
--   otherwise accept, and update held and available in memory

-- (4) write everything back in bulk
INSERT INTO orders (order_id, sale_id, sku_id, user_id, qty, amount_minor,
                    status, reject_reason, created_at, expires_at)
SELECT d.order_id, :sale, :sku, d.user_id, d.qty, d.amount_minor,
       d.status, d.reject_reason, now(),
       CASE WHEN d.status = 'PENDING_PAYMENT'
            THEN now() + INTERVAL '10 minutes' END
FROM unnest(:d_order_ids, :d_user_ids, :d_qtys, :d_amounts,
            :d_statuses, :d_reasons)
  AS d(order_id, user_id, qty, amount_minor, status, reject_reason);

INSERT INTO user_quota (sale_id, sku_id, user_id, held_qty)
SELECT :sale, :sku, t.u, t.q
FROM unnest(:users, :user_qtys) AS t(u, q)            -- merged per user
ON CONFLICT (sale_id, sku_id, user_id)
DO UPDATE SET held_qty = user_quota.held_qty + EXCLUDED.held_qty;

UPDATE inventory
SET available = available - :taken, reserved = reserved + :taken
WHERE sale_id = :sale AND sku_id = :sku;

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
SELECT e.event_id, e.event_type, CAST(:sku AS TEXT), e.payload, now()
FROM unnest(:event_ids, :event_types, :payloads)
  AS e(event_id, event_type, payload);

COMMIT;
```

提交之后，Worker 写入 `result:{order_id}`，最后才提交 Kafka offset。如果顺序反过来，中间崩溃会丢消息。按现在的顺序，最坏情况只是重放，而重放是幂等的。

### 第 5 步：轮询

`GET /v1/orders/{order_id}` 先从 Redis 读取 `result:{order_id}`。如果 key 不存在，就根据 ID 里的 `vshard` 找到对应分片，用主键读取：

```sql
SELECT status, reject_reason, amount_minor, expires_at
FROM orders
WHERE order_id = :order_id AND user_id = :login_user;
```

如果两处都没有记录，API 返回 404，客户端用原来的幂等键重新 POST。

202 不等于买到。只有数据库里已提交的 `PENDING_PAYMENT` 才表示用户抢到了商品。在此之前，界面显示“正在确认订单”，绝不能显示“恭喜”。当闸门和数据库不一致时，少数用户会从 `PROCESSING` 变成 `REJECTED`，产品文案必须考虑到这种结果。

### 闸门扣了，Kafka 却没有收到

如果 produce 调用失败，或者 API 进程在 Lua 脚本执行后立刻崩溃，名额已经被占，却没有对应的订单。有两种机制兜底。

- **客户端重试。** 它没有收到 202，所以会用同一个幂等键重复请求。`order_id` 相同，脚本返回 `DUP`。API 看到 `DUP` 且还没有最终结果时，就再写一次 Kafka。如果第一条消息其实已经到达，Worker 的第 (2) 步会过滤掉重复。
- **客户端放弃。** 由校准任务修复泄漏。当某个 SKU 的 consumer lag 连续两次为 0，且闸门与数据库的 `available` 不相等时，任务执行 `SET gate = available`。那一瞬间可能多放几个请求，数据库会拦住它们。

容易犯的错误是把 `DUP` 当作成功直接返回。那样消息就永远丢了，用户会一直看到“处理中”。

<figure>
  <div role="region" aria-label="Redis 闸门的原子性、故障恢复与名额归还" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/redis-gate-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-system/redis-gate-zh.svg" width="1000" height="1090" loading="lazy" decoding="async" style="min-width: 760px;" alt="上部：gate、held 和 seen 三个 key 共用一个 hash tag，因此位于同一个 Redis Cluster slot。Lua 脚本在扣减之前依次检查重复、预热、限购和库存，计数永远不会变负。中部：API 用 SET NX 写入 PROCESSING，以 acks=all 写入 Kafka，再返回 202；如果 produce 失败，客户端用同一个幂等键重试，脚本返回 DUP，由于没有最终结果，API 再写一次 Kafka。下部：StockReleased 和 OrderRejected 事件触发归还脚本，把 seen 标记为 R；过期、超限和暂停的订单会加回名额，因售罄被拒的不加。校准任务在 consumer lag 连续两次为 0 后，把闸门设为数据库的 available。" /></a>
  </div>
  <figcaption>图 3. 闸门允许有偏差，而每种偏差都有修复办法：DUP 重试找回丢失的消息，归还脚本靠 R 标记保证幂等，校准任务在队列清空后用数据库重置计数。</figcaption>
</figure>

### 为什么数据库仍然需要 `FOR UPDATE`

Kafka 会把一个 partition 分配给组内的一个 consumer，但在 rebalance 期间，旧的 consumer 可能还没停下，两个进程会处理同一批消息。行锁让第二个事务等待。它拿到锁之后，第 (2) 步能看到前一个事务写入的订单，于是跳过。

`READ COMMITTED` 就够了，因为所有修改库存或额度的事务都先拿 `inventory` 行锁，同一 SKU 上的工作本来就是串行的。每条语句都取新的快照，所以拿到锁之后发出的读取一定能看到最新提交。如果使用 `REPEATABLE READ`，快照可能在等锁结束之前就已确定，事务随后会报序列化错误。在热点行上，这会变成不断重试。

### 失败模式

<div class="table-scroll" role="region" aria-label="抢购失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| Redis 主从切换丢失部分扣减 | 闸门多放 | 数据库回答 `SOLD_OUT`，不超卖。 |
| Redis 完全不可用 | 无法放行任何人 | 返回 503，停止受理。恢复时等 lag 归零，再从 `inventory`、`user_quota` 和 `orders` 重建三个 key。 |
| Worker 提交后、写结果前崩溃 | 轮询暂时找不到结果 | 重放的消息跳过写库并补写结果。`PROCESSING` 也会在 60 秒后过期，轮询随之回到数据库。 |
| 一条坏消息让整批失败 | 该 SKU 卡住 | 对整批做二分重试，直到定位到那一条消息，把它送入 DLQ，并把它的结果键写为失败。 |
| 数据库主库故障 | Worker 暂停 | Kafka 保留消息，切到同步副本后继续，用户等待变长。 |
| Kafka 不可用 | 无法受理抢购 | 返回 503。不要降级为直接写库，否则突发流量会压垮数据库。 |

</div>

### 扩展

- **单个 SKU。** 上限是 `inventory` 行。先把批量从 200 提高到 500，再把 Worker 放到与数据库相同的可用区，缩短往返。单个 SKU 超过约每秒 10K 单时，把库存拆成 4 到 8 行，每行一个 partition，并接受尾货需要合并。
- **多个 SKU。** 增加 partition 和分片即可线性扩展。不要使用默认的哈希分区器，应把 100 个 SKU 显式映射到 100 个 partition，避免两个爆款互相拖累。
- **Redis。** 单个 key 每秒约能处理 100K 次操作，而准入把每个 SKU 限制在 10K/秒，所以它不是瓶颈。如果准入控制失效，每个 API 实例在本地缓存 `SOLD_OUT` 1 秒，避免售罄后的流量继续打到 Redis。不能缓存更久，因为释放的库存会回来。

## 8. P0.2 限购与幂等

这两件事经常被混为一谈。幂等是指同一个请求发送多次，只算一次。限购是指同一个人的不同请求，加起来最多 `L` 件。前者由 `order_id` 主键提供，后者由 `user_quota.held_qty` 提供。两者都在第 7 节的事务里判定，Redis 的 `seen` 和 `held` 只负责提前拒绝。

限购 2 件，用户已经持有 1 件待支付时：

<div class="table-scroll" role="region" aria-label="限购与幂等场景" tabindex="0">

| 请求 | 幂等键 | 数量 | 结果 |
| --- | --- | --- | --- |
| 手机重试上一单 | K1（旧） | 1 | `order_id` 相同，返回原订单 |
| 电脑再买 1 件 | K2（新） | 1 | `held` 从 1 变为 2，接受 |
| 平板再买 1 件 | K3（新） | 1 | 2 + 1 > 2，`LIMIT_REACHED` |
| 第一单过期后再买 | K4（新） | 1 | 过期已把 `held` 减回 1，接受 |

</div>

这些判定用到的查询，就是批量事务的第 (3) 步，走 `user_quota` 主键。下面的查询用来核对计数是否正确：

```sql
SELECT q.user_id, q.held_qty, COALESCE(SUM(o.qty), 0) AS actual
FROM user_quota q
LEFT JOIN orders o
  ON  o.sale_id = q.sale_id AND o.sku_id = q.sku_id
  AND o.user_id = q.user_id
  AND o.status IN ('PENDING_PAYMENT', 'PAID')
WHERE q.sale_id = :sale AND q.sku_id = :sku
GROUP BY q.user_id, q.held_qty
HAVING q.held_qty <> COALESCE(SUM(o.qty), 0);   -- should return 0 rows
```

### 简单写法会出错的细节

- **同一批里有同一用户的两个请求。** 要在内存里按顺序累加 `held`，写库前按用户合并。PostgreSQL 不允许一条 `INSERT ... ON CONFLICT DO UPDATE` 两次更新同一行，它会报错，导致整批失败。
- **先读额度再写额度。** 单独来看，这是竞态。这里安全，是因为 `inventory` 行已经被锁住，同一 SKU 的额度读写全部串行。代码库里的规则是：任何修改 `user_quota` 的事务都必须先持有对应的 `inventory` 行锁，过期释放也遵守这条规则。
- **同一个键，数量不同。** `order_id` 相同，所以返回第一次的结果，数量不变。更严格的 API 会比较 `qty`，不一致时返回 409。
- **订单过期后使用旧键。** 客户端拿到的是那张 `EXPIRED` 订单，它不会复活。重新点击“抢购”必须生成新的键。归还名额时，`seen` 里的记录改为 `R`，而不是删除。如果删除，用旧键重试会再占一个闸门名额，而 Worker 因为订单已存在会跳过这条消息，名额就泄漏了。

### 整场活动限购

如果每个用户在所有 SKU 上总共只能买 2 件，额度就要按 `user_id` 分片，不再与库存同分片。做法是先占额度，再占库存，库存失败则归还额度，两步都用 `order_id` 去重。先占额度能让最坏情况保持温和：用户暂时少一个额度，不会超卖。如果这类规则越来越多，就换用支持跨分片事务的数据库。

### 失败模式与扩展

- 如果 Redis 丢失 `held`，用户可能多通过几次闸门。数据库会以 `LIMIT_REACHED` 拒绝，并通过 `OrderRejected` 事件归还名额。
- “订单已过期但额度没有减少”不会单独发生，因为两项修改在同一个事务里。上面的核对查询仍然每分钟运行一次，作为兜底。
- `user_quota` 随 SKU 分片，每场活动约增加 100 万行，活动结束后归档，不是瓶颈。

## 9. P0.3 限时支付与库存释放

支付在第三方完成，结果可能几分钟后才到。最难的时刻是第 10 分钟：用户付款成功，恰好与系统释放库存同时发生。处理不好，系统要么把已付款的商品卖给别人，要么扣了用户的钱却没有货。

因此，双方都对同一行订单做条件更新，并要求 `status = 'PENDING_PAYMENT'`。行锁只让其中一方成功。支付采用 authorize（授权）和 capture（扣款）两个独立步骤：先冻结资金，抢到订单状态之后才扣款。输掉的一方取消授权，用户从未被扣钱。

### Flow A：支付

1. 客户端调用 `POST /payments`。服务检查订单仍是 `PENDING_PAYMENT` 且 `now() < expires_at`，写入一条 `INITIATED` 的支付记录，并在 PSP 创建只授权的支付。它把 `payment_id` 用作幂等键，同时放进 PSP metadata。
2. 用户在 PSP 页面完成授权。
3. PSP 发送 webhook。服务验证签名，从 metadata 读取 `payment_id`，按 `vshard` 路由，然后执行这个事务：

```sql
BEGIN;
UPDATE orders
SET status = 'PAID', paid_payment_id = :payment_id, paid_at = now()
WHERE order_id = :order_id AND status = 'PENDING_PAYMENT'
RETURNING sale_id, sku_id, qty;

-- 1 row updated: payment won
UPDATE inventory
SET reserved = reserved - :qty, sold = sold + :qty
WHERE sale_id = :sale AND sku_id = :sku;

UPDATE payments
SET status = 'CAPTURE_PENDING', next_retry_at = now()
WHERE payment_id = :payment_id AND status = 'INITIATED';

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
VALUES ('paid:' || :order_id, 'OrderPaid', CAST(:sku AS TEXT), :payload, now());
COMMIT;
```

4. 提交之后，服务在 PSP 调用 capture，并把支付改为 `CAPTURED`，履约从这里开始。失败的 capture 通过 `payments_retry` 索引找出来重试。

如果第一条 `UPDATE` 更新了 0 行，就读一次订单，再分情况处理：

<div class="table-scroll" role="region" aria-label="没有更新到行时的支付处理" tabindex="0">

| 订单现状 | 发生了什么 | 动作 |
| --- | --- | --- |
| `PAID`，且 `paid_payment_id` 是本次支付 | Webhook 重复 | 返回 200，什么都不做 |
| `PAID`，且 `paid_payment_id` 是另一笔支付 | 用户开了两个页面，付了两次 | 把本次支付设为 `VOID_PENDING` |
| `EXPIRED` | 过期赢了 | 把本次支付设为 `VOID_PENDING`，并告知用户没有被扣款 |

</div>

### Flow B：过期释放

Expiry Worker 每秒对每个 SKU 运行一次：

```sql
BEGIN;
WITH due AS (
  SELECT order_id FROM orders
  WHERE sale_id = :sale AND sku_id = :sku
    AND status = 'PENDING_PAYMENT'
    AND expires_at <= now() - INTERVAL '60 seconds'   -- grace period
  ORDER BY expires_at
  LIMIT 500
  FOR UPDATE SKIP LOCKED
)
UPDATE orders o SET status = 'EXPIRED'
FROM due WHERE o.order_id = due.order_id
RETURNING o.order_id, o.user_id, o.qty;

UPDATE inventory
SET available = available + :sum, reserved = reserved - :sum
WHERE sale_id = :sale AND sku_id = :sku;

UPDATE user_quota q SET held_qty = q.held_qty - t.n
FROM unnest(:users, :sums) AS t(user_id, n)           -- merged per user
WHERE q.sale_id = :sale AND q.sku_id = :sku AND q.user_id = t.user_id;

INSERT INTO outbox (event_id, event_type, partition_key, payload, created_at)
SELECT 'released:' || e.order_id, 'StockReleased', CAST(:sku AS TEXT),
       e.payload, now()
FROM unnest(:expired_ids, :payloads) AS e(order_id, payload);
COMMIT;
```

扫描使用 `orders_expiry`，其中只有待支付订单，所以没有到期订单时几乎零成本。随后 `StockReleased` 经 CDC 进入 `order-events`，由消费者归还闸门名额：

```lua
-- KEYS: gate, held, seen     ARGV: order_id, user_id, give_back
local q = redis.call('HGET', KEYS[3], ARGV[1])
if not q or q == 'R' then return 0 end   -- already returned, or lost in a failover
redis.call('HSET', KEYS[3], ARGV[1], 'R')
redis.call('HINCRBY', KEYS[2], ARGV[2], -tonumber(q))
if ARGV[3] == '1' then redis.call('INCRBY', KEYS[1], q) end
return 1
```

被数据库以 `SOLD_OUT` 拒绝的订单，传入 `give_back = 0`。数据库已经没有库存，把名额加回去只会让更多人白跑一趟。以 `LIMIT_REACHED` 或 `PAUSED` 拒绝的订单，与过期订单一样，传入 `give_back = 1`。

### 把竞态走一遍

<div class="table-scroll" role="region" aria-label="支付与过期的竞态时间线" tabindex="0">

| 时刻 | 支付事务 | 过期事务 |
| --- | --- | --- |
| T1 | `UPDATE orders ...` 锁住该行 | |
| T2 | | `SELECT ... SKIP LOCKED` 跳过该行 |
| T3 | 提交，订单变为 `PAID` | |
| T4 | | 下一轮扫描在索引里已找不到该行 |

</div>

反过来，过期事务先锁住该行，支付事务等待。支付拿到锁之后，PostgreSQL 用该行的最新版本重新计算 `WHERE` 条件，发现状态是 `EXPIRED`，于是更新 0 行，支付随后走取消授权的路径。

<figure>
  <div role="region" aria-label="订单与支付状态机以及第 10 分钟的竞态" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/payment-race-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-system/payment-race-zh.svg" width="1000" height="1040" loading="lazy" decoding="async" style="min-width: 760px;" alt="左侧：订单状态机从新请求变为 REJECTED 或 PENDING_PAYMENT，再变为 PAID 或 EXPIRED；扣款最终失败时从 PAID 变为 CANCELED。支付状态机从 INITIATED 走向 CAPTURE_PENDING 和 CAPTURED，或 VOID_PENDING 和 VOIDED，或 REFUND_PENDING 和 REFUNDED。右侧：第 10 分钟前后的两条时间线。支付先锁住订单行时，过期事务跳过该行，支付被扣款。过期先锁住时，支付等待，匹配到 0 行，取消授权，用户没有被扣款。下部：加锁顺序是 orders、inventory、user_quota，过期任务在 expires_at 之后还会等待 60 秒宽限期。" /></a>
  </div>
  <figcaption>图 4. 两个事务都要求同一行处于 PENDING_PAYMENT，所以总有一方找不到可更新的行。只有订单变为 PAID 之后才会扣款，因此输掉的付款会被取消授权，绝不会被扣钱。</figcaption>
</figure>

### 流程背后的设计决策

- **为什么不用 Redis TTL？** TTL 到期只会删除一个 key。它不会把库存加回去，也不知道用户是否已经付款。释放必须检查订单，并同时修改库存和额度，这是一个数据库事务。Redis 的过期通知还是 fire-and-forget 的，断线的消费者会错过它们。
- **为什么轮询，而不用延迟队列？** 延迟队列能准时触发，但触发后仍要执行同样的条件更新，还需要一个扫描来兜底丢失的消息。每个 SKU 每秒一次索引查询，全场只有 100 QPS，所以一套机制就够了。如果有几百万个 SKU 需要扫描，延迟队列才更合适。
- **加锁顺序。** 事务以不同顺序锁行时会出现死锁。约定的顺序是：已存在的订单行，然后是 `inventory` 行，最后是 `user_quota` 行。支付和过期都遵守它。Order Worker 先锁 `inventory` 再插入新订单，但提交之前别人看不到这些订单，所以不会成环。每个过期事务只处理一个 SKU，因此两个 Worker 不会以不同顺序锁住多行库存。
- **10 分钟从什么时候开始算。** `expires_at` 在 Worker 写入订单时计算，使用数据库时钟。如果从点击时刻算起，排队延迟会吃掉用户的付款时间。
- **授权能保留多久。** Capture 在几秒内就会执行，余量很充足。以 Stripe 为例，多数卡组织的线上卡支付授权默认有效期为 7 天。如果 capture 最终失败，订单从 `PAID` 变为 `CANCELED`，同一个事务减少 `sold`、增加 `available`，并归还额度。
- **不支持单独 capture 的支付方式。** 部分钱包和银行转账会立即扣款。这时，过期之后才到达的付款进入 `REFUND_PENDING`，自动退款并通知用户。宽限期能减少这种情况，但无法消除。
- **丢失的 webhook。** 只靠 webhook 不够。支付任务通过 `payments_retry` 找出停留在 `INITIATED` 的记录，主动向 PSP 查询。如果发现已经授权，就执行同样的条件更新。
- **从故障中恢复。** 数据库或 PSP 宕机 5 分钟之后，大批订单会同时超时，而 Expiry Worker 会把它们全部释放，尽管这些用户一直在尝试付款。因此恢复流程是先停掉 Expiry Worker，把受影响订单的 `expires_at` 延长与故障相同的时长，然后再启动它。

### 失败模式

<div class="table-scroll" role="region" aria-label="支付与过期失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| 所有 Expiry Worker 都停止 | 库存不释放，造成少卖 | 运行多个实例，`SKIP LOCKED` 让它们不会互相等待。对最老的过期未处理订单的年龄设置告警。 |
| `StockReleased` 延迟 | 数据库有库存，闸门仍为 0 | Outbox 重试，加上 lag 为 0 时的校准 |
| `StockReleased` 重复投递 | 闸门会被加两次 | `seen` 已经是 `R`，第二次调用返回 0 |
| Capture 成功但响应超时 | 不知道用户是否已被扣款 | 以 `payment_id` 作为幂等键重试，不会重复扣款 |
| 库存与订单对不上 | 存在 bug | 下面的对账查询触发告警，并暂停该 SKU |

</div>

对账查询是一条语句，因此也就是一个快照，活动进行中也不会误报：

```sql
SELECT i.sku_id, i.reserved, i.sold, o.pending_qty, o.paid_qty
FROM inventory i
LEFT JOIN (
  SELECT sale_id, sku_id,
         SUM(qty) FILTER (WHERE status = 'PENDING_PAYMENT') AS pending_qty,
         SUM(qty) FILTER (WHERE status = 'PAID')            AS paid_qty
  FROM orders WHERE sale_id = :sale
  GROUP BY sale_id, sku_id
) o USING (sale_id, sku_id)
WHERE i.sale_id = :sale
  AND (i.reserved <> COALESCE(o.pending_qty, 0)
    OR i.sold     <> COALESCE(o.paid_qty, 0));   -- should return 0 rows
```

### 扩展

- **支付。** 如果 70% 的订单在 5 分钟内付款，全场约每秒 2.3K 笔，分到 8 个分片，每个约每秒 300 笔。真正需要提前协商的是 PSP 给你的 QPS 上限。
- **释放。** 集中创建的订单也会集中过期。30 万单在一分钟内到期约为每秒 5K 单，每批 500 单，分散到各个 SKU 后很轻松。
- **第二波抢购。** 释放的库存会引来新一轮抢购。归还的名额仍然通过 waiting room 按受控速率放出，绝不会同时通知所有人。

## 10. P1.1 公平的 waiting room

先到先得会奖励网速快的人和脚本，并把所有流量压进同一秒。在 Gateway 随机丢弃请求能保护系统，但点得越多，机会就越大。

更好的做法是，开售前到达的所有人进入同一个池子，再以受控速率按随机顺序放行。名次由 `user_id` 算出，任何机器都能独立计算，不需要一个中心化队列来保存 500 万人的位置。

```text
issued before start:  rank = hash(seed, user_id) / 2^64          -- in [0, 1)
issued after start:   rank = 1 + seconds_after_start / 3600      -- behind the pool
admitted when:        rank < threshold
```

### 流程

1. 从开售前 30 分钟起，用户登录并领取签名 ticket。服务只签名，不存储，只统计 ticket 数量得到 `pool_size`。
2. 开售时刻公布 `seed`，客户端和 Gateway 各自计算名次。
3. Admission Controller 每秒更新一次 CDN 上的准入文件，把 `threshold` 提高“这一秒要放行的人数 ÷ `pool_size`”。最热的 SKU 每秒从 250 万人的池子里放行 1 万人，所以每秒提高 0.004。
4. 客户端每隔 `next_poll_ms` 读取一次该文件，一旦 `rank < threshold` 就自动提交抢购。
5. Gateway 用内存里的 `seed` 和 `threshold` 重新检查一遍，不信任客户端。
6. 控制器根据三个信号决定下一秒放行多少：闸门剩余名额、Kafka lag 和数据库的 `available`。lag 超过 2 秒时停止放行；`available` 归零时，把 `state` 改为 `HELD_OUT` 或 `SOLD_OUT`。

到底是哪一种，由库存行直接回答：

```sql
SELECT CASE WHEN available > 0 THEN 'AVAILABLE'
            WHEN reserved  > 0 THEN 'HELD_OUT'
            ELSE 'SOLD_OUT' END AS stock_state
FROM inventory
WHERE sale_id = :sale AND sku_id = :sku;
```

<figure>
  <div role="region" aria-label="无状态 waiting room 与 commit-reveal 准入循环" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-system/waiting-room-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-system/waiting-room-zh.svg" width="1000" height="1000" loading="lazy" decoding="async" style="min-width: 760px;" alt="上部：一条时间线。开售前 30 分钟，用户领取签名 ticket，同时公布 seed 的哈希。开售时公布 seed 原值，客户端和 Gateway 用 seed 与 user_id 的哈希除以 2 的 64 次方算出名次；之后领取的 ticket，名次为 1 加上开售后秒数除以 3600。中部：一条从 0 延伸到 1 以外的数轴，上升的 threshold 先放行名次小的人，迟到者排在整个池子后面。下部：Admission Controller 每秒读取闸门剩余名额、Kafka lag 和数据库 available，更新 CDN 文件里的 threshold 以及 AVAILABLE、HELD_OUT 或 SOLD_OUT 状态，客户端轮询该文件，Gateway 再次验证名次。" /></a>
  </div>
  <figcaption>图 5. 名次是 seed 和 user_id 的纯函数，所以没有任何服务器需要保存队列。开售前公布 seed 的哈希，开售时公布 seed 原值，任何人都能验证顺序没有被操纵。</figcaption>
</figure>

### 容易踩的坑

- **seed 不能提前泄露。** 知道 seed 的人可以批量注册账号，只留下名次靠前的。开售前只公布 seed 的哈希，开售时再公布原值。这个 commit-reveal（先承诺后公开）步骤让任何人都能验证，没有人事先挑选赢家。
- **名次绑定 `user_id`，而不是 ticket ID。** 否则领取多张 ticket 就等于多次抽签。
- **被放行不等于有库存。** 有些被放行的人不会购买，所以放行人数按剩余库存的约 1.5 倍控制。文案写“轮到你了，正在抢购”。
- **Gateway 的 threshold 可能比客户端旧 1 秒。** 它有时会拒绝符合条件的用户，所以 `NOT_ADMITTED` 必须可以重试。

### 失败模式与扩展

- 如果 Admission Controller 宕机，`threshold` 不再上升，系统停在安全状态。通过 leader election 保持一主多备，threshold 存在数据库里，接替者从同一个值继续。
- 如果 CDN 文件更新失败，客户端看到旧的 threshold，继续等待，不会涌入。
- 500 万人每 10 秒读取一次该文件，就是对一个几百字节的对象产生 500K QPS，CDN 能够承担。离放行还远的用户会得到更大的 `next_poll_ms`。

如果没有时间实现 waiting room，最低配置是在 Gateway 按每个 SKU 10K/秒限流，其余返回 429。系统依然安全，但不公平。

## 11. P1.2 活动页与库存展示

读流量在开售前最后几分钟达到峰值，所有人都在刷新同一个页面。页面本身是静态的，由 CDN 提供。只有价格和库存状态放在一个 TTL 为 1 秒的小 JSON 文件里，由后台生成，所以用户请求永远不会触发数据库查询。

发布任务每秒运行一次第 10 节的 `stock_state` 查询，与 `sale_items` 里的价格和时间合并，再把结果写到 CDN 源站。每个分片一条查询，全场只有 8 QPS。配合 Origin Shield（源站保护层）和 Request Collapsing（请求合并），CDN 对每个 SKU 每秒最多回源一次，100 个 SKU 约为 100 QPS。

- **不要显示精确数量。** 用户看到时，这个数字已经过期 1 到 2 秒，还会促使他们疯狂刷新。三种状态足以做出决定。
- **用 `server_time` 校准倒计时。** 客户端时钟可能差几分钟。能不能抢购取决于服务端的 `start_at`，与倒计时无关。
- **区分两种“没货”。** 如果商品只是被还没付款的人占住，页面却写着“已售罄”，用户就会离开，10 分钟后释放的库存就没人买了。

如果发布任务停止，CDN 会通过 `stale-while-revalidate` 继续提供旧内容，抢购路径仍会给出正确答案。读流量随 CDN 水平扩展。

## 12. P2.1 防刷与反欺诈

限购是按 `user_id` 计算的，拥有一万个账号的攻击者可以轻松绕过。昂贵的检查应该放在开售之前发放 ticket 时，确认性的检查放在付款之后、发货之前。开售前后的那几秒，只运行无状态检查。

- **领取 ticket 时：** 检查账号年龄、手机验证、设备指纹和行为评分，可疑用户需要完成 CAPTCHA。这一段有 30 分钟，可以慢慢做。
- **抢购时：** Gateway 只检查签名和请求频率。
- **付款之后、发货之前：** 查找使用同一地址、同一张卡或同一设备的订单聚集。命中则取消订单并释放库存。

聚集查询在离线风控数据库里运行，数据来自 `OrderPaid` 事件。本设计的 `orders` 表既不存地址也不存设备，两者都由风控服务从用户资料中补充。

只按 IP 限流是行不通的。运营商 NAT 和办公网络会让上千个正常用户共用一个地址，所以 IP 只是评分的一个输入，硬限制放在 `user_id` 上。在开售瞬间弹出 CAPTCHA 也是错误的，因为验证服务自己会成为瓶颈。

如果风控服务不可用，领票降级为只要求登录加频率限制。发货前的检查照常运行，所以还有第二次机会发现滥用。

## 13. P2.2 运营控制

价格配错或系统异常时，活动必须在几秒内停下来。状态存放在 `sale_items.status` 中，并在两个地方执行。Gateway 每秒拉取一次配置，拒绝新请求；Order Worker 在事务里再检查一次状态，拦住已经进入 Kafka 的请求。

```sql
UPDATE sale_items
SET status = 'PAUSED', version = version + 1
WHERE sale_id = :sale AND sku_id = :sku AND version = :expected;
```

- **预热。** 开售前 10 分钟，从 `inventory.available` 加载 `gate`。如果 key 不存在，闸门返回 `NOT_READY`，所以漏掉预热不会放行任何人。
- **暂停。** 更新 `status` 和 `version`。Worker 把剩余消息判为 `REJECTED (PAUSED)`，已经存在的订单仍然可以付款。
- **追加库存。** 在一个事务里给 `total` 和 `available` 各加 `n`，由校准任务同步闸门。
- **修正价格。** 已有订单保留创建时的 `amount_minor`，修改 `sale_items` 不会影响它们。是否作废由业务决定，任何人都不能悄悄改金额。配置变更需要双人审批，并留下审计记录。

如果 Gateway 拉取不到配置，它会沿用旧值，但 Worker 里的检查仍然生效，所以暂停最终一定会起作用。这些操作很少发生，没有扩展方面的顾虑。

## 14. 瓶颈、监控与多地域

### 可能出问题的地方

<div class="table-scroll" role="region" aria-label="瓶颈一览" tabindex="0">

| 位置 | 是不是瓶颈 | 预防 |
| --- | --- | --- |
| `inventory` 单行 | 是，最核心的一个 | 批量提交，再不够就拆行 |
| 入口处的 1M RPS | 是 | CDN、waiting room、Gateway 无状态拒绝 |
| 同一分片上有多个爆款 | 可能 | 活动前手动摆放 SKU |
| 结果轮询 | 可能 | `PROCESSING` 占位，退避加 jitter |
| PSP 限额 | 可能 | 提前申请提高限额，并按相应速率放行 |
| Redis 单个 key | 不是，前提是准入有效 | 准入失效时在本地缓存 `SOLD_OUT` |
| 存储量 | 不是 | 活动结束后归档 |

</div>

### 监控什么，按重要性排序

1. **对账差异。** 应该始终为 0。一旦不为 0，立即暂停该 SKU。
2. **`purchase-request` 的 consumer lag，** 按 SKU 统计。
3. **闸门与 `available` 的偏差。**
4. **最老的过期未释放订单的年龄。**
5. **处于 `CAPTURE_PENDING`、`VOID_PENDING` 或 `REFUND_PENDING` 的最长时间。**

### 多地域

每个 SKU 有唯一的 home region 负责写入。静态页和 waiting room 在全球边缘节点运行，因为除了一个小文件之外，它们不需要任何共享状态。离 home region 较远的用户，在抢购和轮询调用上要承担跨地域延迟，而这些调用的数量已经被准入限制住了。

## 15. 值得坚持的取舍

<div class="table-scroll" role="region" aria-label="设计取舍" tabindex="0">

| 决策 | 替代方案 | 为什么这样选 |
| --- | --- | --- |
| Redis 当闸门，PostgreSQL 当真相 | 由 Redis 独自判定 | 异步复制在一次切换中可能丢失约 1,000 次扣减。闸门可以有偏差，行锁不可以。 |
| Kafka 加 200 单一批 | 在拆分的多行上同步写库 | 一次提交承担 200 单，尾货也不会碎片化。单个 SKU 在几百件以内时，同步版本更好。 |
| 按 `(sale_id, sku_id)` 分片 | 按 `user_id` 分片 | 热点行以及必须与它一起提交的一切，都留在一个本地事务里。“我的订单”变成异步视图。 |
| 由幂等键推导 `order_id` | 随机 ID 加去重表 | 重试在主键上冲突，而且 ID 自带路由。 |
| `user_quota` 计数 | `orders` 上的 `UNIQUE (sku_id, user_id)` | 大于 1 的限购和过期后重新购买都能支持。 |
| 条件更新加 authorize 与 capture | 分布式锁，或先扣款再退款 | 订单行上只有一方会赢，输的一方从未被扣款。 |
| 确定性名次加 commit-reveal | 保存 500 万个位置的中心化队列 | 任何机器都能计算，事后任何人都能验证。 |
| 短暂少卖 | 激进地释放库存 | 过期释放和校准会在几分钟内找回库存，而超卖无法收回。 |

</div>

这里叠加了两个问题：一个漏斗和一个热点行。漏斗靠不保存状态的各层解决，热点行靠让每次提交承载更多订单解决。代价是买家要等一两秒才能得到确定的结果。如果每种商品只有几百件，这个代价就不值得，正确的设计是完全不要队列，直接同步写库。
