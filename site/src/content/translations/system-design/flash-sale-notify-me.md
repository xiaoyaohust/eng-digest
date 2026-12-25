---
title: "秒杀开售提醒（Notify Me）系统设计：开售前发完 1000 万条提醒"
description: "发送速度由 provider 决定时，如何在秒杀开售前发完 1000 万条 push、email 和 SMS 提醒：从开售时间倒推开始时间，用条件写抢占每一次发送，再用补扫对比两张表，找出所有漏掉的人。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/flash-sale-notify-me.zh-CN.png"
  alt: "秒杀开售提醒系统设计。开售前发完 1000 万条提醒。"
  width: 1200
  height: 630
---

秒杀活动页上有一个“Notify me”（开售提醒）按钮。用户点一下，系统就在开售前通过 push、email 或 SMS 提醒他，而且随时可以取消。最大的活动有 1000 万人订阅。开售之后才到的提醒没有用，因为商品早就卖完了。

记下一条订阅很容易。难的是 1000 万条消息必须赶在一个固定时刻之前发出去，而发送速度由 APNs、FCM 和短信运营商决定。加机器没有帮助，换更快的数据库也没有帮助。

本文只讲提醒。开售之后几百万人同时抢少量商品的问题，见[秒杀系统设计](/zh/system-design/flash-sale-system/)。

有一条分工贯穿全文：**subscriptions 表决定该通知谁，deliveries 表记录已经通知过谁，队列只负责搬运。** 队列里的消息可以重复，也可以丢失，因为只要对比这两张表，两种情况都能修复。

1. 每个渠道都提前足够的时间开始，在自己的 provider 配额内发完：push 提前约 14 分钟，SMS 提前 50 分钟，email 提前 90 分钟。
2. 订阅以活动和用户为主键，分散到 256 个 bucket。这样重复点击没有副作用，没有哪个 partition 会过热，全部订阅者十几秒就能扫完。
3. 订阅的每次变更都带 version，晚到的旧请求无法推翻更新的操作。
4. 在 `deliveries` 上用条件写决定由哪个 Sender 联系用户，deadline 之前再补扫一次，找出漏掉的人。
5. 如果 provider 已经收下消息，Sender 却在记录之前崩溃，push 和 email 会重发，SMS 不重发。

## 需求与范围

### 功能优先级

<div class="table-scroll" role="region" aria-label="功能优先级" tabindex="0">

| 优先级 | 能力 | 范围 |
| --- | --- | --- |
| P0.1 | 订阅与取消 | 点按钮即可订阅或取消，按钮始终显示正确状态。连点、重试和多设备操作都不会产生两条订阅。 |
| P0.2 | 开售前提醒 | 开售前通知到每一位有效订阅者，1000 万人订阅的活动也不例外。 |
| P0.3 | 可靠投递 | 不漏发，不重发，取消后不再发。provider 短暂故障时自动重试。 |
| P1.1 | 活动改期或取消 | 提醒跟着新时间走。已经收到旧提醒的人会收到更正。 |
| P1.2 | 多渠道与退订规则 | 支持 push、email 和 SMS，处理退订链接、短信 STOP、退信和垃圾邮件投诉。 |
| P2.1 | 补货提醒 | 售罄后有库存释放时，按库存量分批通知，绝不一次叫醒所有人。 |
| P2.2 | 防滥用 | 防止脚本批量订阅、替陌生人订阅，以及刷高短信费用。 |
| P3 | 不在范围内 | 降价提醒、站内信、日历集成、文案 A/B 测试、展示预约人数，以及个性化发送时间。 |

</div>

### 决定设计走向的三个假设

<div class="table-scroll" role="region" aria-label="决定设计走向的假设" tabindex="0">

| 问题 | 本文的假设 | 如果答案相反 |
| --- | --- | --- |
| 提醒应该在开售前到，还是在开售那一刻到？ | 至少在开售前 3 分钟发完，文案写绝对时间“10:00 开抢”。 | 服务端 push 无法让所有人在同一秒收到，只能由 App 预先设置本地通知。 |
| 开售之后，没发出去的提醒还要发吗？ | 不发，记为 `EXPIRED`。 | 把 `deadline_at` 往后移，文案改成“正在开抢”。 |
| 漏发和重发，哪个更不能接受？ | push 和 email 宁可重发，SMS 宁可漏发。 | 如果每个渠道都要恰好一次，就只能选支持幂等键的 provider。 |

</div>

### 非功能需求

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 关注点 | 目标 |
| --- | --- |
| 准时 | 99% 的 push 在开售前 3 分钟交给 provider，99.9% 在开售前交出。 |
| 订阅延迟 | P99 100 ms。 |
| 不漏 | 返回 200 的订阅，在开售前一定有一条结果：已发送、失败或跳过，并写明原因。 |
| 重复率 | push 和 email 低于 0.01%。SMS 绝不因系统重试而重复。 |
| 取消生效 | 取消接口返回 200 之后，还没交给 provider 的提醒不再发出。 |
| 可用性 | 订阅接口 99.95%。发送链路允许短暂停顿，但必须能在开售前追上。 |
| 持久性 | 返回 200 的订阅，损失一个可用区也不丢。 |
| 隔离 | 发送压力不影响订阅接口，大活动不拖慢小活动。 |

</div>

## 容量：节奏由 provider 决定

规划场景是一天 1,000 场活动，平均每场 1 万人订阅，另有一场 1000 万人的大活动，合计每天 2000 万条订阅。

大活动中，80% 的人选 push，30% 选 email，2% 选 SMS，有些人选了多个渠道。push 用户有 800 万，平均每人 1.25 台设备，共 1000 万台，iOS 和 Android 各半。活动公布后 10 分钟内，有 500 万人点按钮。

### 订阅流量

<div class="table-scroll" role="region" aria-label="订阅流量估算" tabindex="0">

| 项目 | 计算 | 设计目标 |
| --- | --- | --- |
| 订阅写入 | 5M ÷ 600 秒 = 8.3K/秒，突发按 2.5 倍计 | 20K/秒 |
| 按钮状态读取 | 每人打开页面 3 次，15M ÷ 600 秒 = 25K/秒 | 60K QPS |
| 日均写入 | 20M ÷ 86,400 秒 | 约 230/秒，峰值接近平均值的 100 倍 |

</div>

### 发送需要多久

<div class="table-scroll" role="region" aria-label="各渠道的发送时间" tabindex="0">

| 渠道 | 数量 | 速率上限 | 发完需要 |
| --- | --- | --- | --- |
| Android push | 500 万台设备 | FCM 默认每个项目每分钟 60 万条。留出余量，按 9K/秒使用。 | 9.3 分钟 |
| iOS push | 500 万台设备 | APNs 没有公布固定上限。跟随同一批用户的节奏，约 9K/秒。 | 9.3 分钟 |
| Email | 300 万封 | 取决于账号额度，假设谈到 1K/秒。 | 50 分钟 |
| SMS | 20 万条 | 一个美国 short code 每秒发 100 条。 | 33 分钟 |

</div>

FCM 按消息数计算配额，不按请求数，所以合并调用不能提高上限。常规提额最多增加 25%。大型活动可以申请临时配额，但至少要提前 15 天，一年最多两次。SMS 每秒 100 条是美国 short code（短号码）的常见值，免费电话号码只有每秒 3 条。

扫描订阅并写满队列用不了 20 秒，发送却要 9 到 50 分钟。瓶颈是 provider 配额，所以 Sender 的机器数按配额配，多出来的机器只会闲着。

### 从开售时间倒推

固定的开始时间几乎对每场活动都不合适，所以每个渠道各自计算：

```text
send_at = start_at - buffer - 1.2 * audience / rate

PUSH    buffer  3 min    1.2 *  9.3 min   ->  start at T-14 min
EMAIL   buffer 30 min    1.2 * 50   min   ->  start at T-90 min
SMS     buffer 10 min    1.2 * 33   min   ->  start at T-50 min
```

buffer 留给网络、最后的补扫，以及用户做出反应的时间。email 进入收件箱较慢，所以留得最多。1 万人订阅的活动几秒就能发完，因此大约在 T-3 分钟才开始。

### 存储与附带成本

<div class="table-scroll" role="region" aria-label="存储与成本估算" tabindex="0">

| 项目 | 计算 | 结果 |
| --- | --- | --- |
| 订阅 | 20M/天 × 200 B，保留 30 天 | 120 GB，另加一个索引 |
| 发送记录 | 约 22M/天 × 300 B，保留 30 天 | 200 GB |
| 联系方式 | 100M 用户 × 1 KB | 100 GB |
| 扫描大活动 | 10M × 200 B = 2 GB，强一致读 | 约 50 万个读单位，不到 0.10 美元 |
| push 发送记录写入 | 800 万人 ÷ 9.3 分钟 × 每人写 2 次 | 约 29K 次写/秒 |
| 队列消息 | 800 万人 ÷ 每条消息 100 人 | 8 万条，约 144 条/秒 |

</div>

其中两个数字左右了设计。扫描 1000 万条订阅非常便宜，所以为了查漏再扫一遍，完全值得。一条消息装 100 人之后，队列吞吐也不再是问题。

## 高层架构

点一下按钮，只需要等一次数据库写入。发送提醒的所有工作都在后台完成，没有用户在等它。

<figure>
  <div role="region" aria-label="Notify Me 高层架构与同步异步分界" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/architecture-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/architecture-zh.svg" width="1000" height="1250" loading="lazy" decoding="async" style="min-width: 760px;" alt="虚线以上是同步部分：客户端调用 API Gateway，再到 Subscription Service，由它读写 DynamoDB 的 subscriptions、contacts 和 deliveries 三张表。虚线以下是异步部分：Sale Service 把事件发布到 Kafka 的 sale-events，Scheduler 把活动和任务存入 PostgreSQL 并启动到点的任务，Fanout Worker 按 bucket 扫描订阅，把每 100 个用户打包成一条消息写入 push、email、sms 三个 SQS 队列，Sender 从 Redis 领取额度，在 deliveries 上抢占，调用 APNs、FCM、邮件或短信 provider，并记录结果。provider 的 webhook 回到 API Gateway。另有一条线从 Subscription Service 直接连到 SQS，用于发送开始后才订阅的人。" /></a>
  </div>
  <figcaption>图 1. 双线框表示消息队列。青色实线是同步调用，橙色虚线在后台运行。紫线是例外：发送开始后才订阅的人，由 Subscription Service 直接写入一条单用户消息。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 | 出错时的影响 |
| --- | --- | --- |
| API Gateway | 登录校验、按用户限流 | 请求被拒绝，由客户端重试。 |
| Subscription Service | 写订阅、返回按钮状态、处理退订和 webhook | 暂时不能新增订阅，已有订阅照常发送。 |
| DynamoDB | 订阅、联系方式和发送记录 | 订阅和发送都暂停，恢复后继续。 |
| Kafka `sale-events` | 来自秒杀系统的活动创建、改期和取消事件 | 改期生效变慢。 |
| Scheduler 与 PostgreSQL | 算出每个渠道何时开始，启动到点的任务，记录进度 | 多实例运行，由其他实例接手。 |
| Fanout Worker | 按 bucket 扫描订阅，每 100 个用户打包成一条消息 | 其他 Worker 从上次的 cursor 继续。 |
| SQS | 缓冲批次、延迟重试、存放死信队列（DLQ） | 重复消息由 `deliveries` 吸收。 |
| Sender | 检查退订、抢占发送权、遵守速率、调用 provider、记录结果 | 消息重新可见，由其他实例处理。 |
| Redis | 各 provider 的发送额度 | 每台机器退回到固定速率。 |

</div>

### 同步到哪里为止

- **同步：** 点击 → Gateway → Subscription Service → DynamoDB 写成功 → 200。这里没有队列，因为一次写入只要几毫秒，而用户希望按钮马上变化。
- **异步：** 活动事件 → 生成任务 → 到点扫描 → 入队 → 发送 → provider 回执。没有任何用户请求在等这条链路。

扫描和发送之间需要队列，是因为两者速度相差很大。扫描不到 20 秒就结束，光是 push 就要发 9 分钟以上。没有队列，扫描进程就得一直等 provider，一个慢批次会拖住后面所有人。

## 数据模型

### 两类数据，两种数据库

<div class="table-scroll" role="region" aria-label="任务数据与用户级数据" tabindex="0">

| | 任务数据 | 用户级数据 |
| --- | --- | --- |
| 内容 | 活动、发送任务、扫描进度 | 订阅、联系方式、发送记录 |
| 数量 | 每天几千个任务 | 每天几千万行 |
| 写入 | 改期要同时修改活动和多个任务 | 每次只写一行 |
| 读取 | 到点的任务、未完成的分片 | 按主键读取，或按活动的 bucket 扫描 |
| 存储 | PostgreSQL | DynamoDB |

</div>

没有任何事务会跨越这两边。连接它们的只有 `topic_id` 和 `job_id`。

### `subscriptions`：该通知谁

```text
subscriptions
  PK  topic_bucket   "sale:8841#137"     -- topic_id + '#' + hash(user_id) % 256
  SK  user_id        42
      topic_id       "sale:8841"         -- for the GSI
      status         ACTIVE | CANCELED | NOTIFIED
      channels       {"PUSH", "EMAIL"}
      version        3                   -- incremented on every change
      created_at, updated_at
      expire_at                          -- TTL, 30 days after the sale ends

GSI by_user:   PK user_id,  SK topic_id  -- the "my reminders" list
```

- **主键就是唯一约束。** 一个用户对一场活动只有一行，重复点击不可能产生第二条订阅。
- **256 个 bucket 打散写入。** DynamoDB 单个 partition 每秒最多 1,000 次写、3,000 次读。如果每秒 2 万次订阅都落在同一个 key 上，大部分会被限流。分到 256 个 bucket 之后，每个约 80 次/秒。
- **分桶不增加单个用户的成本。** bucket 由 `user_id` 算出，所以读按钮状态仍然是一次主键查询。
- **多个渠道放在同一行。** 按钮是一个开关。如果每个渠道一行，取消一次要改三行，还得处理只改完一部分的情况。
- **两类 topic 共用这张表。** `sale:{sale_id}` 是开售提醒，`restock:{sale_id}:{sku_id}` 是补货提醒。

### `contacts`：怎么联系到人

```text
contacts
  PK  user_id
      devices   { "d1": { token, platform, push_enabled, last_seen_at } }  -- up to 10
      email     { address, verified, status }      -- OK | BOUNCED | OPTED_OUT
      phone     { e164, verified, status, timezone }
      locale
```

订阅表从不保存 token、邮箱或手机号。用户订阅之后可能换手机、改邮箱，所以 Sender 在发送时才查当前值，敏感信息也只存在一处。每个用户一行，一次 `BatchGetItem` 就能取 100 个用户；如果每台设备一行，就要对每个用户单独查询。

### `deliveries`：已经通知过谁

```text
deliveries
  PK  job_user         "sale:8841:push:start#42"    -- job_id + '#' + user_id
      status           SENDING | RETRY | SENT | FAILED | SKIPPED | UNKNOWN | EXPIRED
      reason           UNSUBSCRIBED | NO_CONTACT | OPTED_OUT | provider error code
      attempts         2
      lease_until                                   -- how long a claim is valid
      dests            { "d1": "SENT", "d2": "FAILED" }
      provider_ids     { "d1": "apns-id..." }
      provider_status  DELIVERED | BOUNCED | COMPLAINED   -- from webhooks
      expire_at

(no row) ---> SENDING ---> SENT
                |  ^  \
                |  |   +--> FAILED / SKIPPED / EXPIRED
                v  |
               RETRY           SMS only:  SENDING ---> UNKNOWN
```

主键可以由任务和用户直接算出，所以有三件事都不需要索引：检查某人是否已经通知过，把 webhook 对应到发送记录（Sender 把 `job_user` 放进 provider 的 metadata），以及回答客服工单里的“我为什么没收到”。

### PostgreSQL：活动、任务与扫描进度

```sql
CREATE TABLE sale_topics (
  topic_id       TEXT PRIMARY KEY,
  kind           TEXT NOT NULL,          -- SALE_START | RESTOCK
  sale_id        BIGINT NOT NULL,
  sku_id         BIGINT,
  title          TEXT NOT NULL,
  start_at       TIMESTAMPTZ,
  status         TEXT NOT NULL,          -- SCHEDULED | CANCELED | ENDED
  bucket_count   INT NOT NULL,           -- 256, never changed after creation
  source_version BIGINT NOT NULL         -- from the sale system, drops stale events
);

CREATE TABLE send_jobs (
  job_id          TEXT PRIMARY KEY,      -- topic_id : channel : notice_key
  topic_id        TEXT NOT NULL REFERENCES sale_topics,
  channel         TEXT NOT NULL,         -- PUSH | EMAIL | SMS
  notice_key      TEXT NOT NULL,         -- 'start', 'changed:v7', 'start:v7', 'restock:<id>'
  send_at         TIMESTAMPTZ NOT NULL,  -- computed backwards from the opening
  sweep_at        TIMESTAMPTZ,           -- when to look for missed people
  deadline_at     TIMESTAMPTZ NOT NULL,  -- nothing is sent after this
  audience_est    BIGINT,
  only_if_sent_in TEXT,                  -- only people who were sent this older job
  status          TEXT NOT NULL,         -- PLANNED | RUNNING | PAUSED | DONE | CANCELED
  UNIQUE (topic_id, channel, notice_key)
);
CREATE INDEX send_jobs_due ON send_jobs (send_at) WHERE status = 'PLANNED';

CREATE TABLE job_shards (
  job_id         TEXT NOT NULL REFERENCES send_jobs,
  pass           INT NOT NULL,           -- 1 scan, 2 sweep; wave number for restocks
  bucket         INT NOT NULL,
  cursor_user_id BIGINT NOT NULL DEFAULT 0,       -- how far the scan got
  emit_limit     INT,                    -- caps a restock wave, otherwise NULL
  emitted        INT NOT NULL DEFAULT 0,
  status         TEXT NOT NULL DEFAULT 'OPEN',    -- OPEN | DONE
  lease_until    TIMESTAMPTZ NOT NULL DEFAULT '-infinity',
  PRIMARY KEY (job_id, pass, bucket)
);
```

每个渠道单独一个 job，因为它们的开始时间不同。`job_shards` 既分发扫描工作，又记住扫描停在哪里，所以 Scheduler 和 Fanout Worker 之间不需要再加队列。

### Redis key

<div class="table-scroll" role="region" aria-label="Redis key" tabindex="0">

| Key | 类型 | 内容 |
| --- | --- | --- |
| `rate:{provider}:{second}` | integer | 这一秒已经领走的发送额度，TTL 5 秒 |
| `subs_rate:{user_id}` | integer | 订阅接口的限流计数，TTL 60 秒 |

</div>

Redis 里没有任何不能丢的数据。订阅和去重都不依赖它。

## 技术选型及其代价

### 订阅和发送记录放在哪里

下面三个选项都能在生产环境支撑这套系统。

<div class="table-scroll" role="region" aria-label="用户级存储对比" tabindex="0">

| | PostgreSQL 分片 | DynamoDB（选用） | Cassandra |
| --- | --- | --- | --- |
| 防止重复订阅 | 主键加 `ON CONFLICT` | 主键加条件写 | 主键天然覆盖写 |
| 抢占发送权 | 一条 SQL 处理 100 人 | 每人一次条件写 | 轻量事务，多轮 Paxos 往返 |
| 29K 次写/秒 | 能做到，每个事务 100 人，约 290 个事务/秒 | 能做到，需要提前预热 | 能做到 |
| 扫描 1000 万人 | 索引范围扫描 | 256 个 bucket 并行 Query | 256 个 bucket 并行读 |
| 清理旧数据 | 按天分区后 `DROP` | TTL | TTL，但要管理 tombstone |
| 峰值接近平均值的 100 倍 | 机器按峰值准备，平时空闲 | 按请求付费 | 机器按峰值准备 |
| 主要代价 | 自己运维分片、扩容和 vacuum | 没有批量条件写，热点 key 要自己打散 | 条件写慢，需要专门的团队 |

</div>

**吞吐不是决定因素。** PostgreSQL 用批量事务也扛得住这个负载。这里选 DynamoDB，有两个具体原因。

- **流量的形状。** 发送集中在每天几个约十分钟的窗口里。按需计费时，大活动产生 1,120 万条发送记录，约 2,240 万次写入，按美东每百万次 0.625 美元计算，约 14 美元。窗口之外不产生吞吐费用，而 PostgreSQL 分片集群要全天按峰值规模运行。
- **用不到关系能力。** 用户级数据的每次写入只涉及一行，没有 join，也没有跨行约束。PostgreSQL 的主要优势在这里派不上用场，分片和 vacuum 的运维工作却一样不少。

**什么时候换一种选择。** 如果最大的活动只有百万级订阅者，可以把所有数据放进一个 PostgreSQL。这样少运维一套系统，批量抢占也更好写。如果公司有成熟的 Cassandra 团队，可以沿用同样的分桶方式，代价是抢占时使用轻量事务，或者接受极少量重复。

DynamoDB 需要提前做两件事。新建的按需表一开始只能立即承受每秒 4,000 次写，所以大活动之前要把 warm throughput（预热吞吐）提高到 40K。每张表的默认配额也是每秒 40,000 次写，两场大活动重叠时，需要提前申请提额。

### 谁来定时

<div class="table-scroll" role="region" aria-label="定时方案对比" tabindex="0">

| | 轮询 PostgreSQL（选用） | EventBridge Scheduler | Temporal |
| --- | --- | --- | --- |
| 精度 | 1 秒 | 60 秒以内 | 秒级 |
| 活动改期 | 一个事务同时修改活动和任务 | 要另外调用 API，可能与数据库不一致 | 给 workflow 发 signal |
| 断点续扫 | `job_shards.cursor_user_id` | 需要自己实现 | activity heartbeat 自带 |
| 运维 | 没有新组件 | 托管 | 一套 Temporal 集群 |

</div>

一天只有约 3,000 个 job，每秒查一次 partial index（部分索引）几乎没有成本。决定因素是改期：活动时间和发送时间在同一个数据库里，一个事务就能同时修改。对提前 14 分钟开始的任务来说，EventBridge Scheduler 的 60 秒精度已经够用，它不适合做主路径，是因为要让两个系统始终保持一致。

如果公司已经在用 Temporal，它是很好的选择。每个 job 变成一个 workflow，由 timer 等待，signal 处理改期，heartbeat 保存 cursor，`send_jobs` 的轮询和分片 lease 都可以去掉。SQS 的延迟消息完全做不了这件事：它最长只能延迟 15 分钟，而活动往往提前几天创建，所以延迟消息只适合做重试。

### 为什么用 SQS 承载发送

<div class="table-scroll" role="region" aria-label="发送队列对比" tabindex="0">

| | SQS（选用） | Kafka |
| --- | --- | --- |
| 144 条消息/秒 | 足够 | 足够 |
| 10 秒后重试某一批 | 自带消息延迟 | 需要 retry topic 和对应的消费者 |
| 某一批特别慢 | 只影响这一批 | 堵住同一 partition 后面的批次 |
| 增加消费者 | 直接加 | 受 partition 数限制 |
| 重放历史 | 不支持 | 支持 |

</div>

发送批次之间没有顺序要求，耗时差别很大，单个批次还经常需要延迟重试，这正是 SQS 的模型。Kafka 擅长有序和重放，在这里都帮不上忙：需要重发时，对比 `subscriptions` 和 `deliveries` 比重放日志更准确。只有 Kafka 的公司也可以用它，再加一个 retry topic 即可。

`sale-events` 仍然使用 Kafka。秒杀系统已经在发布它，它有多个消费者，而且同一场活动的变更必须按顺序处理。

### 各类数据的一致性

<div class="table-scroll" role="region" aria-label="一致性选择" tabindex="0">

| 数据 | 一致性 | 原因 |
| --- | --- | --- |
| 订阅写入和按钮状态 | 强一致 | 用户取消后刷新页面，不能又看到“已订阅”。 |
| 发送前复查订阅 | 强一致读 | 取消返回 200 之后不能再发。 |
| `deliveries` 抢占 | 条件写 | 两个 Sender 不能同时联系同一个人。 |
| “我的提醒”列表 | 最终一致，走 GSI | 晚一两秒没有影响。 |
| 联系方式 | 最终一致读 | 新 token 晚几毫秒可见，影响很小。 |
| 活动和任务 | 一个 PostgreSQL 事务 | 改期绝不能只改一半。 |

</div>

## 外部 API

### 订阅、取消与查询状态

```http
PUT /v1/sales/{sale_id}/notification
{ "channels": ["PUSH", "EMAIL"], "expected_version": 0 }     // 0 = never subscribed

200 { "status": "ACTIVE", "version": 1,
      "reachable": { "PUSH": false, "EMAIL": true },
      "hint": "PUSH_PERMISSION_OFF" }

DELETE /v1/sales/{sale_id}/notification?expected_version=1
200 { "status": "CANCELED", "version": 2 }

GET /v1/me/notifications/state?sale_ids=8841,8842            // button state on a page
200 { "8841": { "status": "ACTIVE", "version": 1 },
      "8842": { "status": "NONE",   "version": 0 } }

GET /v1/me/notifications?cursor=...                          // my reminders

PUT /v1/sales/{sale_id}/items/{sku_id}/restock-notification  // restock alert, same body
```

- **用 PUT，不用 POST。** 请求表达的是“我要处于已订阅状态”，重复执行结果相同，所以不需要另外的幂等键。
- **body 里没有地址，也没有 `user_id`。** 地址来自已验证的联系方式，`user_id` 来自登录态。否则任何人都能让系统给陌生人发短信。
- **`reachable` 当场说明能不能收到。** 等到临近开售才发现用户关了推送权限，就来不及补救了。
- **补货提醒的接口形式相同。** 路径指向单个商品，不再是整场活动。

<div class="table-scroll" role="region" aria-label="订阅状态码" tabindex="0">

| 状态码 | 含义 | 客户端动作 |
| --- | --- | --- |
| 200 | 状态已经是请求要的样子 | 用返回的 `version` 更新按钮 |
| 409 `VERSION_CONFLICT` | 别的设备已经先改过 | 显示响应里的最新状态 |
| 409 `SALE_STARTED` | 活动已经开售 | 按钮改为“立即抢购” |
| 422 `NO_VERIFIED_CONTACT` | 选了 SMS，但手机号没有验证 | 引导用户去验证 |
| 429 | 请求过快，或订阅数超限 | 退避 |

</div>

### 设备、退订与 provider 回调

```http
PUT  /v1/me/devices/{device_id}        reported on every app launch
     { "token": "...", "platform": "IOS", "push_enabled": true }

POST /v1/unsubscribe/{signed_token}    one-click unsubscribe from an email, no login
POST /v1/webhooks/{provider}           provider callback, signature verified
```

## 订阅与取消

写一行数据很简单，难的是围绕它的三件事。500 万人在 10 分钟内点同一场活动的按钮；重试和多设备会让请求乱序到达；还有些用户以为自己订阅了，实际上什么都收不到。

### 写入路径

1. 活动页是静态页，由 CDN 提供。已登录的客户端调用状态接口，拿到按钮状态和 `version`。没有记录时，返回 `NONE` 和 version 0。
2. 用户点击按钮，客户端发送 PUT，带上 `expected_version = 0`。
3. Subscription Service 从 5 秒的本地缓存读取活动，确认还没开售，并检查所选渠道都有已验证的地址。
4. 它算出 bucket，执行一次条件写。

```text
UpdateItem subscriptions
Key:        topic_bucket = "sale:8841#137",  user_id = 42
Update:     SET status = ACTIVE, channels = :ch, topic_id = :topic, updated_at = :now,
                created_at = if_not_exists(created_at, :now),
                version    = if_not_exists(version, 0) + 1
Condition:  expected_version = 0  ->  attribute_not_exists(user_id)
            expected_version > 0  ->  version = :expected_version
```

5. 如果条件不满足，服务读出当前行。状态和渠道已经是用户想要的，就返回 200；否则返回 409 和最新状态。
6. 如果距离发送开始不到 60 秒，或者发送已经开始，还要执行下一节介绍的晚到订阅者检查。
7. 返回 200，附上 `reachable`。如果推送权限没开，App 会引导用户打开，或者改选 email。

取消是同样的条件写，把状态改为 `status = CANCELED`，绝不删除这一行。

### PUT 已经幂等，为什么还要 version

幂等解决的是同一个请求到达两次，对旧请求晚到无能为力。假设用户点了订阅，响应丢了。他改了主意，点取消，成功了。这时第一个 PUT 的网络重试才到达。没有 version，他就又被订阅了。

<div class="table-scroll" role="region" aria-label="取消之后晚到的重试" tabindex="0">

| 顺序 | 请求 | 之后的行 | 结果 |
| --- | --- | --- | --- |
| 1 | PUT，expected 0 | `ACTIVE`，version 1 | 200，但响应丢失 |
| 2 | DELETE，expected 1（刷新后得知） | `CANCELED`，version 2 | 200 |
| 3 | 请求 1 的重试，expected 0 | 不变 | 409，返回 `CANCELED` |

</div>

取消时保留这一行，也是出于同样的原因。如果删除，version 也跟着没了，请求 3 看起来就像首次订阅，会写入成功。保留的行还能回答“他是什么时候取消的”，活动结束 30 天后由 TTL 清理。

### 把状态读回来

bucket 由 `user_id` 算出，所以可以直接拼出主键。一个页面有多场活动时，用一次强一致调用全部读出：

```text
BatchGetItem subscriptions, ConsistentRead = true
Keys: ("sale:8841#137", 42), ("sale:8842#137", 42)
```

“我的提醒”列表查询 `by_user` 索引，条件是 `user_id = 42`，只保留 `status = ACTIVE` 的行，再按 `topic_id` 取标题和时间。

### 围绕写入的几个决定

- **bucket 数不能改。** 换一个数量，同一个用户就会算出不同的 bucket，读不到已有的行，还可能写出第二行。所以 `bucket_count` 存在 `sale_topics` 里，创建后固定不变。每个 bucket 每秒 1,000 次写，256 个就是每秒 256,000 次，远高于需要。
- **小活动也扫 256 个 bucket。** 1,000 场活动、3 个渠道，每天约 77 万次查询，大多为空，每次最多一个读单位，每轮约 0.10 美元。为了省这点钱让 bucket 数动态变化，不值得增加复杂度。
- **写入前面不加队列。** 每秒 2 万次单行写入对 DynamoDB 不算高，也没有脆弱的单点需要保护。加了队列，用户点完刷新可能看到旧状态，系统还要解释那些已受理却写失败的请求。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="订阅失败模式" tabindex="0">

| 失败 | 影响 | 处理 |
| --- | --- | --- |
| 写成功但响应丢失 | 客户端不知道结果 | 重复同一个 PUT，返回 200 |
| DynamoDB 限流 | 部分订阅失败 | SDK 带退避重试。大活动公布之前预热 `subscriptions` 表。 |
| 两个服务的 bucket 算法不一致 | 用户读不到自己的订阅 | 使用同一个共享库，用固定测试向量校验 |
| 活动缓存最多旧 5 秒 | 刚取消的活动仍能接受订阅 | 没有危害。它的任务已经取消，不会发送。 |

</div>

服务是无状态的，约 20 台机器就能承担每秒 20K 次写和 60K 次读。表按 bucket 水平扩展。只要分桶和预热都做了，这条路径就不是瓶颈。只用活动 ID 做 partition key，是这里最常见的错误。

## 在开售前发完

如果等到 10:00 才去读订阅，按 FCM 的默认配额，最后一批 Android 用户要到 10:09 才知道 10:00 的活动。所以每个渠道都从开售时间倒推。Scheduler 到点启动任务，256 个 bucket 并行扫描，十几秒内把所有人打包成队列消息，再由 Sender 按 provider 的速度发完。

### 一场活动的全过程

以 10:00 开售、1000 万人订阅的活动为例：

<div class="table-scroll" role="region" aria-label="10:00 开售活动的时间线" tabindex="0">

| 时间 | 发生什么 |
| --- | --- |
| 08:00 | Scheduler 数一遍订阅人数，算出各渠道的 `send_at`。09:30 再数一次，修正还没开始的渠道。 |
| 08:30 | email 开始，约 50 分钟发完。 |
| 09:10 | SMS 开始，约 33 分钟发完。 |
| 09:46 | push 开始，第一分钟低速爬坡，09:56 前后发完。 |
| 09:57 | push 补扫，找出漏掉的人。 |
| 10:00 | deadline。没发出去的记为 `EXPIRED`，不再发送。 |

</div>

<figure>
  <div role="region" aria-label="从开售时间倒推的发送窗口与 provider 配额" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/send-timeline-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/send-timeline-zh.svg" width="1000" height="920" loading="lazy" decoding="async" style="min-width: 760px;" alt="从 08:00 到 10:00 的时间线。08:00 数一次人数，09:30 再数一次。email 在 08:30 开始，即 T-90 分钟，以每秒 1K 封的速度用 50 分钟发完 300 万封，并留出 30 分钟 buffer。SMS 在 09:10 开始，即 T-50 分钟，以每秒 100 条的速度用 33 分钟发完 20 万条。push 在 09:46 开始，即 T-14 分钟，以每个平台约每秒 9K 条的速度用 9.3 分钟发到 1000 万台设备。最后 14 分钟的放大图展示一分钟爬坡、满速发送到约 09:56、09:57 补扫和 10:00 的 deadline。底部对比显示扫描不到 20 秒，发送却要 9.3 到 50 分钟，所以机器数按配额配。" /></a>
  </div>
  <figcaption>图 2. 每个渠道根据自己的配额得到自己的开始时间。扫描几乎一开始就结束，而每个色块的宽度由 provider 决定。</figcaption>
</figure>

### 从活动事件到队列消息

**创建任务。** 活动创建时，Scheduler 消费 `sale-events`，在一个事务里写入一行 `sale_topics` 和三行 `send_jobs`。`send_at` 先用保守的默认值，开售前两小时再按实际人数修正。

**数人数。** 并行查询全部 256 个 bucket，在内存里按渠道累加。1000 万人用不了 20 秒，成本不到 0.10 美元。如果维护一个实时计数器，高峰时每秒要更新 2 万次，这又是一个热点，而且重试和取消会让它逐渐不准。这个数字只在临近开售时用到，所以扫一遍既更准，也更便宜。

**启动到点的任务。** 每个 Scheduler 实例每秒执行一次，多个实例同时运行也安全：

```sql
WITH due AS (
  SELECT job_id, topic_id FROM send_jobs
  WHERE status = 'PLANNED' AND send_at <= now()
  ORDER BY send_at LIMIT 50
  FOR UPDATE SKIP LOCKED
), started AS (
  UPDATE send_jobs j SET status = 'RUNNING'
  FROM due WHERE j.job_id = due.job_id
  RETURNING j.job_id, j.topic_id
)
INSERT INTO job_shards (job_id, pass, bucket)
SELECT s.job_id, 1, b
FROM started s JOIN sale_topics t USING (topic_id),
     generate_series(0, t.bucket_count - 1) AS b;
```

**领取分片。** 64 个 Fanout Worker 每次各领一个分片，deadline 最早的任务优先：

```sql
UPDATE job_shards s SET lease_until = now() + INTERVAL '30 seconds'
FROM (
  SELECT s2.job_id, s2.pass, s2.bucket
  FROM job_shards s2 JOIN send_jobs j USING (job_id)
  WHERE s2.status = 'OPEN' AND s2.lease_until < now() AND j.status = 'RUNNING'
  ORDER BY j.deadline_at
  LIMIT 1
  FOR UPDATE OF s2 SKIP LOCKED
) pick
WHERE s.job_id = pick.job_id AND s.pass = pick.pass AND s.bucket = pick.bucket
RETURNING s.job_id, s.pass, s.bucket, s.cursor_user_id, s.emit_limit, s.lease_until;
```

**扫描并入队。** 每页最多 1 MB，约 5,000 人：

```text
Query subscriptions
Key:     topic_bucket = "sale:8841#137" AND user_id > :cursor_user_id
Filter:  status = ACTIVE AND contains(channels, "PUSH")
ConsistentRead = true

-> one SQS message per 100 people:
   { "job_id": "sale:8841:push:start", "user_ids": [ ...100 ] }
-> after the whole page is queued, advance cursor_user_id
   WHERE lease_until = :my_lease
```

顺序很重要：先入队，后推进 cursor。如果 Worker 在中间崩溃，接手的 Worker 会把同一页再入队一次，重复由 `deliveries` 挡住。如果顺序反过来，崩溃就会漏人。

**匀速发送。** 每个 Sender 每秒向 Redis 领取一份额度，例如 30 台机器各领 300 条。先拿到额度，再从 SQS 取消息。

### 扫描开始之后才订阅的人

这是整个设计里最不明显的漏洞。push 扫描在 09:46 开始，一个用户在 09:50 订阅，而他的 bucket 可能已经扫过了。解决办法是给两边规定固定的顺序：

```text
Subscription Service                      Scheduler / Fanout Worker
1. write the subscription row             1. set job status = RUNNING, commit
2. then read job status (primary DB)      2. then scan the bucket (strong read)
   not PLANNED -> send 1-user message
```

两边都先写自己的记录，再读对方的，所以至少有一方总能看到另一方。扫描之前写入的行，会被扫描读到。扫描之后写入的行，紧接着的那次读取一定能看到 `RUNNING`，于是 Subscription Service 会为这一个用户补发一条队列消息。两边都看到对方时，用户会入队两次，由 `deliveries` 去重。如果 Subscription Service 先查任务、后写订阅，就存在一种顺序，两边都看不到对方，没有人为这个用户入队。

<figure>
  <div role="region" aria-label="带版本的订阅条件写与晚到订阅者握手" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/subscribe-handshake-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/subscribe-handshake-zh.svg" width="1000" height="1010" loading="lazy" decoding="async" style="min-width: 760px;" alt="上部：带版本的条件写。expected version 为 0 的 PUT 写入 version 1、状态 ACTIVE，但响应丢失；expected version 为 1 的 DELETE 写入 version 2、状态 CANCELED；第一个 PUT 的重试晚到，仍带着 expected version 0，条件不满足，得到 409。中部：握手。Subscription Service 先写订阅行，再读任务状态；Scheduler 先提交 RUNNING，再由 Worker 扫描 bucket。扫描前写入的行会被扫描读到；扫描后写入的，服务会读到 RUNNING 并发一条单用户消息；两者都发生时由 deliveries 去重。下部：错误顺序。服务先读到 PLANNED，随后任务启动并扫完 bucket，最后才写入订阅行，没有人为这个用户入队。" /></a>
  </div>
  <figcaption>图 3. version 拒绝晚到的请求。固定“先写后读”的顺序，保证晚到的订阅者至少被一方看到。</figcaption>
</figure>

不必每次订阅都查 PostgreSQL。缓存的活动信息里有 `send_at`，只有当前时间晚于 `send_at` 减 60 秒时才检查。为了让 5 秒的旧缓存也安全，改期后任务的 `send_at` 绝不会早于 60 秒之后。读到 `RUNNING` 之后可以缓存，因为任务不会退回 `PLANNED`。

重试的 PUT 发现该行已经是 `ACTIVE` 时，返回之前也必须执行同样的检查。上一次请求可能在写完订阅之后、发出队列消息之前崩溃了。

### 同一整点的多场活动

如果 200 场活动都在 10:00 开售，它们共用一份 FCM 配额，不能各自当作独占配额来计算开始时间。Scheduler 把同一时段所有活动的设备数加起来，再除以速率。队列也按大小分开：超过 10 万人的任务进 `large` 队列，其余进 `small` 队列，Sender 始终给 `small` 保留 20% 的额度。如果不分开，1 万人订阅的活动就要排在最大活动的 8 万条消息后面。

### 看起来更简单的方案

- **10:00 整点发送。** 配额决定了这做不到。FCM 的流量在整点还会翻倍以上，Google 建议避开 :00、:15、:30 和 :45 前后至少 2 分钟，并用至少 60 秒从零爬升到满速。09:46 开始仍然靠近 :45，所以第一分钟低速运行。1000 万人在同一秒打开 App，也会给秒杀系统再加一个尖峰。在开售前的十几分钟里分批到达，三个问题都能缓解；文案写“10:00 开抢”，早到晚到都正确。
- **用 FCM topic 群发。** 一次调用就能代替 fanout，但失去了可靠投递。订阅 topic 的速率限制是每个项目每秒 3,000 次，而这里需要 2 万次；群发速度由 FCM 决定；没有逐人记录，也无法跳过刚取消的人。topic 适合受众较小、允许迟到的内容推送。
- **提前生成全部 1000 万条发送任务。** 扫描只要十几秒，不是瓶颈，所以没有收益。提前几小时生成的任务，还得跟着每一次取消、新订阅和改期变化。
- **让手机自己定闹钟。** 用户订阅时，App 可以预先设置一个本地通知。这是最准时的方案，也不占 provider 配额。代价有四个：改期或取消要通知到手机，手机离线就改不了；换手机或重装后闹钟会丢；只覆盖装了 App 的人；iOS 每个 App 最多 64 个待触发通知。它适合作为超大活动的补充，服务端 push 仍是主路径。

时间以 UTC 存储和计算，显示时换成用户所在时区，所以同一个开售时间，在纽约显示为 1:00 PM，在洛杉矶显示为 10:00 AM。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="调度与 fanout 失败模式" tabindex="0">

| 失败 | 影响 | 处理 |
| --- | --- | --- |
| Scheduler 全部宕机 | 任务启动变晚 | 至少运行 3 个实例。`SKIP LOCKED` 防止重复启动，恢复后立即启动所有过期任务。 |
| Fanout Worker 扫描中途崩溃 | 一个 bucket 停住 | 30 秒后 lease 过期，其他 Worker 从 cursor 继续。 |
| FCM 返回 429 | 发送变慢 | 按 `retry-after` 等待，速率减半，再逐步恢复。3 分钟的 buffer 能吸收影响。 |
| Redis 不可用 | 领不到额度 | 每台机器使用固定速率：总配额 × 80% ÷ 机器数。 |
| 任务预计发不完 | 末尾的用户收不到 | 每 10 秒按当前速率推算完成时间，超过 deadline 就报警。同时选了 email 的用户通常已经收到。 |
| PostgreSQL 主库故障 | 不能启动新任务 | 切换到同步副本，通常在一分钟内完成。已入队的消息照常发送。 |

</div>

- **扫描。** 加 Worker 就能更快，最多 256 个 bucket 并行。
- **入队。** 8 万条消息对 SQS 没有压力。
- **发送。** 这是整个系统的瓶颈，而且不在我们的控制之内。有四个办法：更早开始；至少提前 15 天申请 FCM 临时配额；鼓励 App 用户接受本地通知；只对没有其他渠道的人开放 SMS。
- **Sender 数量。** 每秒 18K 条消息，每次调用约 100 ms，同时在途约 1,800 个请求，30 台机器足够。

## 可靠投递

SQS 可能重复投递，进程可能在任何时刻崩溃。最糟的时刻是 provider 已经收下消息，Sender 还没来得及记录，这时谁也不知道到底发没发。

围绕这一刻的其他情况，由三道检查覆盖。Sender 用强一致读再查一次订阅，跳过已取消的人。它在 `deliveries` 上用条件写逐个抢占用户，所以同一个任务里，一个用户只会由一个 Sender 联系。deadline 之前再补扫一次，对比 `subscriptions` 和 `deliveries`，缺谁补谁。崩溃窗口本身无法消除，所以每个渠道要选择往哪边出错。

### 处理一条 100 个用户的消息

1. 检查任务状态（本地缓存 2 秒）和 deadline。任务已取消，就丢弃整条消息；已过 deadline，就记为 `EXPIRED`。
2. 用强一致的 `BatchGetItem` 读 `subscriptions`。不是 `ACTIVE` 的记为 `SKIPPED (UNSUBSCRIBED)`。
3. 用 `BatchGetItem` 读 `contacts`。没有可用地址的记为 `SKIPPED (NO_CONTACT)`。
4. 逐个抢占剩下的用户。

```text
UpdateItem deliveries
Key:        job_user = "sale:8841:push:start#42"
Update:     SET status = SENDING, lease_until = now + 60s,
                attempts = if_not_exists(attempts, 0) + 1
Condition:  attribute_not_exists(job_user)
            OR status = RETRY
            OR (status = SENDING AND lease_until < now)     -- not for SMS
```

5. 为抢到的用户调用 provider。push 带上 collapse id（折叠标识）和过期时间，每台设备一次请求，已经成功的设备跳过。
6. 写入结果，条件是 `status = SENDING`，且 `attempts` 仍等于这次抢占时的值。这样，lease 已过期的慢进程就无法覆盖更新的结果。
7. 需要重试的用户标记为 `RETRY`，重新打包成一条延迟消息。全部写完之后，才删除原消息。

### provider 收下之后崩溃

<div class="table-scroll" role="region" aria-label="各渠道在崩溃窗口里的选择" tabindex="0">

| 渠道 | 选择 | 原因 |
| --- | --- | --- |
| Push | 60 秒后重发 | 两次使用同一个 collapse id，系统会合并相同 id 的通知，用户通常只看到一条。 |
| Email | 60 秒后重发 | 多收一封影响很小。provider 支持 `Idempotency-Key` 时，传入 `job_user` 连这一封也能避免。 |
| SMS | 不重发，记为 `UNKNOWN` | 每条都要花钱，重复很打扰人。之后由 provider 的状态回调确认，漏发的概率极低。 |

</div>

iOS 上的 collapse id 是 `apns-collapse-id`，最长 64 字节，所以 Sender 使用 `topic_id` 的哈希值。Android 上对应的是通知的 `tag`，相同 tag 的新通知会替换旧通知。

### 用补扫证明没有漏人

09:57，Scheduler 为正在运行的 push 任务插入 256 个 `pass = 2` 的分片。Worker 扫描同样的 bucket，只多一步：

```text
page    = Query subscriptions (same query as the first scan)
found   = BatchGetItem deliveries, keys = job_id + "#" + user_id, 100 at a time
missing = users in page with no record,
          or status = RETRY,
          or status = SENDING with an expired lease
enqueue only the missing users
```

两边的主键都由活动和用户算出，所以这个对比不需要 join，也不需要额外的索引。检查 800 万人约需 450 万个读单位，两分钟左右，不到 1 美元。在 SMS 任务里，lease 过期的 `SENDING` 记录不再入队，而是改为 `UNKNOWN`。无论漏发的原因是 bug、消息丢失还是崩溃，修复方式都一样。

<figure>
  <div role="region" aria-label="可靠投递：复查、抢占、崩溃窗口与补扫" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/reliable-delivery-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/reliable-delivery-zh.svg" width="1000" height="1060" loading="lazy" decoding="async" style="min-width: 760px;" alt="上部：Sender 处理一条 100 个用户的消息。先从 Redis 领取额度，再从 SQS 取消息，检查任务和 deadline，强一致复查订阅，读取联系方式，在 deliveries 上用条件写抢占用户，调用 provider，最后记录结果。中部：provider 收下消息到 Sender 记录之间的崩溃窗口。push 在 60 秒后用相同的 collapse id 重发，email 在支持时带幂等键重发，SMS 记为 UNKNOWN，不重发。下部：pass 2 补扫对比 subscriptions 和 deliveries。已有 SENT 记录的人已完成；没有记录、状态为 RETRY 或 SENDING lease 已过期的人重新入队，但 SMS 会把过期的 SENDING 改为 UNKNOWN。" /></a>
  </div>
  <figcaption>图 4. 复查、抢占和补扫能消除几乎所有重复和遗漏，只剩一个例外：在崩溃窗口里，push 和 email 冒重复的风险，SMS 冒漏发的风险。</figcaption>
</figure>

### 哪些错误要重试

<div class="table-scroll" role="region" aria-label="provider 错误处理" tabindex="0">

| 错误 | 处理 |
| --- | --- |
| 超时、5xx | 从 10 秒开始重试，指数退避加 jitter，直到 deadline。对 SMS，结果不明的超时改记为 `UNKNOWN`。 |
| 429 | 按 `retry-after` 等待，没有这个头时至少等 60 秒，并降低全局速率。 |
| token 无效（APNs 410、FCM `UNREGISTERED`） | 不重试，从 `contacts` 删除该 token。 |
| 邮箱不存在、号码无效 | 不重试，标记 `contacts.status`。 |
| 请求格式错误（400） | 不重试。报警并暂停整个任务，因为多半是模板有问题。 |

</div>

删除无效 token 还有一个坑。在发送和收到错误之间，用户可能刚打开 App，注册了新的 token。直接删除 `devices.d1` 会删掉新 token，这个人从此再也收不到 push。所以删除要以失败的那个 token 为条件：

```text
UpdateItem contacts,  Key: user_id = 42
Update:     REMOVE devices.d1
Condition:  devices.d1.token = :failed_token
```

### 流程背后的决定

- **端到端做不到 exactly once（恰好一次）。** provider 是外部系统，它的发送不在我们的数据库事务里。这个设计能保证的是，我们这边每个用户、每个任务只有一条记录。重复只可能发生在崩溃窗口，其中大部分再由 collapse id 或幂等键消除。
- **不要用 Redis `SET NX` 去重。** 主从切换可能丢掉刚写入的 key，在最忙的时候造成重复。`SET NX` 也只记录了“有人开始处理”，进程在 `SET` 之后、发送之前崩溃，这个用户就永远漏了。`deliveries` 本来就要存，用它抢占不会多花一次写入。
- **刚取消之后仍可能收到提醒。** 取消返回 200 之后，还没走到第 2 步的人都会被跳过。已经在进行的调用无法撤回，所以会留下一两秒的窗口。只在扫描时检查是不够的，因为消息可能在队列里等 9 分钟。
- **lease 是 60 秒，visibility timeout 是 90 秒。** lease 必须长于一个批次的最长处理时间。FCM 建议请求超时至少设为 10 秒，100 个并发调用通常 1 到 2 秒完成，最坏约 20 秒。SQS 在 90 秒后让消息重新可见时，lease 已经过期，下一个 Sender 可以立即接手。
- **先拿额度，再取消息。** 顺序反过来，消息就会在内存里等额度，超过 visibility timeout 后又被交给别的 Sender。限流越紧，重复越多，而且偏偏发生在最忙的时候。
- **发送期间取消，又重新订阅。** 第一次检查可能留下一条 `SKIPPED (UNSUBSCRIBED)` 记录，挡住新的消息。抢占和补扫都应该把这一种原因视为可以抢占。这样做是安全的，因为抢占之前总有一次对订阅的强一致读。
- **`SENT` 表示 provider 已收下。** 手机可能离线、处于专注模式，或者关掉了通知。push 的过期时间设为开售时间，但 Apple 说明这只是尽力而为。想知道真实到达率，要让 App 上报收到通知。email 和 SMS 则看 webhook 写入的 `provider_status`。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="投递失败模式" tabindex="0">

| 失败 | 影响 | 处理 |
| --- | --- | --- |
| 一条坏消息反复失败 | 占用 Sender | 收到 5 次后进入 DLQ 并报警。其中的用户没有终态记录，补扫会重新打包。 |
| 一个用户的数据弄坏整批 | 另外 99 人受牵连 | 按用户捕获异常，把这一个记为 `FAILED`，其余继续。 |
| 错误的模板已发给 10 万人 | 用户看到错误内容 | 把任务设为 `PAUSED`，所有 Sender 在 2 秒内停止。先发 1% 并观察 30 秒，可以减小影响。 |
| 某个 provider 完全故障 | 该渠道停发 | 打开熔断器，消息留在队列。email 和 SMS 可以切到备用 provider。push 没有替代品，就通过用户选的其他渠道通知。 |
| `deliveries` 被限流 | 抢占失败 | 视为没有抢到，稍后重试。没有抢占成功，绝不发送。 |

</div>

`deliveries` 每秒约 29K 次写，按 `job_user` 的哈希均匀分布，没有热点 key。它仍可能成为瓶颈，因为新表起步只有每秒 4K 次写，默认配额是 40K。大活动前一天要把 warm throughput 提高到 40K，并对配额使用率设置报警。两场大活动重叠时，最先碰到的上限仍然是 FCM 配额。

## 活动改期或取消

一场活动从 10:00 改到 11:00。它的提醒可能还没开始，可能正在发，也可能已经发完，三种情况要做的事各不相同。最糟的结果是，一半人看到 10:00，另一半人看到 11:00，而且没有人收到更正。

还没开始的任务，直接改时间。已经开始或发完的任务作废，由两个新任务代替：一个给收过旧提醒的人发更正，一个在新时间之前重新提醒所有人。新任务有新的 `job_id`，所以旧的 `deliveries` 记录不会挡住它们。

### 用一个事务完成改期

Scheduler 收到一条 version 为 7 的 `sale-events` 消息。各渠道的提前量不同，所以第 2 到第 4 条语句对每个渠道各执行一次，这里以 push 为例：

```sql
BEGIN;
-- (1) a stale event updates 0 rows and stops here
UPDATE sale_topics SET start_at = :new_start, source_version = 7
WHERE topic_id = 'sale:8841' AND source_version < 7;

-- (2) not started: change the time, at least 60 seconds from now
UPDATE send_jobs
SET send_at = GREATEST(:new_send_at, now() + INTERVAL '60 seconds'),
    sweep_at = :new_sweep_at, deadline_at = :new_start
WHERE topic_id = 'sale:8841' AND channel = 'PUSH' AND status = 'PLANNED';

-- (3) started or finished: cancel
UPDATE send_jobs SET status = 'CANCELED'
WHERE topic_id = 'sale:8841' AND channel = 'PUSH' AND status IN ('RUNNING', 'DONE')
RETURNING job_id, channel;

-- (4) only if (3) returned a row: create a correction and a new reminder
INSERT INTO send_jobs (job_id, topic_id, channel, notice_key, send_at, sweep_at,
                       deadline_at, only_if_sent_in, status) VALUES
 ('sale:8841:push:changed:v7', 'sale:8841', 'PUSH', 'changed:v7',
  now(), NULL, :new_start, 'sale:8841:push:start', 'PLANNED'),
 ('sale:8841:push:start:v7', 'sale:8841', 'PUSH', 'start:v7',
  GREATEST(:new_send_at, now() + INTERVAL '60 seconds'), :new_sweep_at,
  :new_start, NULL, 'PLANNED');
COMMIT;
```

更正任务的 Sender 会多查一次。它用 `only_if_sent_in` 拼出旧的 `deliveries` 主键，只有记录为 `SENT` 时才发送。从没收到过旧时间的人不需要更正。活动取消时执行同样的步骤，只是不创建 `start:v7`。

<figure>
  <div role="region" aria-label="活动改期时每个任务的处理" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/reschedule-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/reschedule-zh.svg" width="1000" height="980" loading="lazy" decoding="async" style="min-width: 760px;" alt="一条 version 为 7 的 sale-events 消息把活动从 10:00 改到 11:00。一个 PostgreSQL 事务先在 source_version 小于 7 时更新 sale_topics。PLANNED 任务保留 job_id，新的发送时间至少在 60 秒之后。RUNNING 和 DONE 任务都改为 CANCELED。对作废的任务新建两个任务：changed:v7 立即发送更正，只发给旧 deliveries 为 SENT 的用户；start:v7 在 11:00 之前提醒所有人。底部展示两个用户：收过 10:00 提醒的人，会收到用同一个 collapse id 替换旧通知的更正，之后再收到新提醒；什么都没收到过的人，只收到新提醒。" /></a>
  </div>
  <figcaption>图 5. 走哪条路径只取决于任务状态。新的 job_id 没有任何发送记录，而相同的 collapse id 会替换手机上过时的通知。</figcaption>
</figure>

### 决定成败的细节

- **发送时才读时间。** 文案里的时间在发送那一刻从 `sale_topics` 读取，绝不存进队列消息。否则已经在队列里的消息仍会发出旧时间。
- **替换旧通知。** 更正使用同一个由 `topic_id` 生成的 collapse id，所以会占据旧通知的位置，用户不会同时看到两个时间。
- **先执行第 2 条语句，再执行第 3 条。** Scheduler 可能恰好在两者之间启动任务，但双方都要拿同一把行锁。如果 Scheduler 先提交，第 2 条语句等到锁之后，发现任务已不是 `PLANNED`，于是跳过，第 3 条语句随后能看到 `RUNNING`。如果第 2 条语句先锁住这一行，Scheduler 会通过 `SKIP LOCKED` 跳过它。
- **活动可能提前。** 从 60 秒之后开始发送，能发多少发多少，同时报警。也可以在产品上规定，开售前 2 小时内不允许提前。
- **活动可能连续改期。** `source_version` 保证只有最新的事件生效，第 3 条语句会作废仍在运行的旧更正任务。这时一个人可能收到过之前的任何一条通知，所以更正任务要逐个检查之前的任务，`only_if_sent_in` 也要变成一个列表。

`sale-events` 消费失败比漏发更糟，因为提醒会带着错误的时间发出去。所以 Scheduler 在启动任务之前，会向秒杀系统查询当前的 `start_at`，两边不一致就暂不启动，并且报警。改期一天只有几次，这条路径没有扩展问题。

## 多渠道与退订

push、email 和 SMS 的速度、成本和规则都不同，用户可能从任何一处退订。因此每个渠道都有自己的任务、队列和限速。退订分两层：取消某场活动，修改 `subscriptions`；退出整个渠道，修改 `contacts.status`。Sender 每次发送之前两层都查。

1. 用户点退订链接、回复 STOP，或者把邮件标记为垃圾邮件。
2. 请求到达 `/unsubscribe` 或 webhook。验签通过之后，`contacts` 里的 `email.status` 改为 `OPTED_OUT`。
3. 之后所有活动的 email 都会停在 Sender 的联系方式检查，记为 `SKIPPED (OPTED_OUT)`。
4. 用户下次点 Notify me 时，`reachable` 返回 `EMAIL: false`，App 会提示重新开启。

- **退订链接不需要登录，而且必须用 POST。** 大量发往 Gmail 的营销和订阅类邮件必须支持一键退订，由邮箱服务商用 POST 触发。链接里是签名 token，包含用户和渠道，猜不出来。如果用 GET，会打开每个链接的邮件安全扫描器就会误触发退订。
- **垃圾邮件投诉影响整个域名。** Gmail 要求投诉率低于 0.3%。提醒邮件和订单邮件使用不同的子域名，避免互相拖累。
- **短信有静默时段。** 美国限制营销短信只能在收件人当地时间 8:00 到 21:00 发送。用户事先同意能否解除这一限制存在争议，要由法务判断。保守的做法是检查 `phone.timezone`，不在时段内就改用他的其他渠道。纽约 9:00 开售的活动，在洛杉矶是早上 6:00。
- **同时选了 push 和 email 的人，两个都会收到。** 两个渠道都是他自己选的。默认只勾选 push；如果当时没有可用设备，界面会建议加选 email。

webhook 会重复到达，也会乱序到达，所以 `provider_status` 只能向前推进，`DELIVERED` 绝不能覆盖 `COMPLAINED`。webhook 流量与发送同时达到高峰，约每秒 1K 条，先写入自己的 SQS 队列再处理，不是瓶颈。

## 分波发送补货提醒

有些买家始终没付款，100 件商品重新开卖，而等待补货的有 1000 万人。全部通知，99.99% 的人会白跑一趟，秒杀系统还要再承受一次尖峰。所以提醒要分波发出，每波约为可用库存的 10 倍，还有剩余才发下一波。

1. 商品从售罄变为有货时，秒杀系统发布一个事件。60 秒内的多次释放合并处理，避免每退一单就触发一次提醒。
2. 这一波的人数是 100 件 × 10 = 1,000 人。Scheduler 选一个起始 bucket，在一个事务里插入一行 `send_jobs`（`notice_key = restock:<event id>`，直接为 `RUNNING`）和一行 `job_shards`，并设 `emit_limit = 1000`。
3. Fanout Worker 照常扫描，入队 1,000 人后停止。发送成功后，订阅从 `ACTIVE` 改为 `NOTIFIED`，所以不会有人反复收到提醒。想再收一次的人，重新点一次按钮即可。
4. 两分钟后，Scheduler 查询库存。还有剩余，就插入 `pass = 2`，换下一个 bucket，人数加倍。已经卖完，任务就结束。

<figure>
  <div role="region" aria-label="按库存分波发送的补货提醒" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/flash-sale-notify-me/restock-waves-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/flash-sale-notify-me/restock-waves-zh.svg" width="1000" height="880" loading="lazy" decoding="async" style="min-width: 760px;" alt="60 秒内释放的库存合并为一个事件，共 100 件。第 1 波从 256 个 bucket 中的一个抽取 1,000 人，即库存的 10 倍。每次发送之前，Sender 检查是否还有货；发送成功后，订阅改为 NOTIFIED。两分钟后查询库存：卖完就停止；还有剩余，就从下一个 bucket 抽取 2,000 人作为第 2 波，然后再次检查。整个任务的 deadline 是 10 分钟。底部对比说明，为 100 件商品通知全部 1000 万人，会让 99.99% 的人失望。" /></a>
  </div>
  <figcaption>图 6. 一波就是从一个 bucket 里抽取的样本，大小由库存决定。商品卖完，任务立即停止；没卖完，下一波人数加倍。</figcaption>
</figure>

bucket 来自 `user_id` 的哈希，所以选一个 bucket 接近随机选人，而且每次补货都从不同的 bucket 开始。bucket 内部的行按 `user_id` 排序，所以扫描也应该从随机位置开始，否则总是最老的账号优先。这是产品选择。如果要按订阅先后通知，就需要另一个按订阅时间排序的索引，而且最先订阅的会是机器人。

每次发送之前，Sender 会再查一次是否有货，因为在队列里等了 30 秒的提醒可能已经过时。补货任务的 deadline 是 10 分钟。如果某一波没有人买，由下一波补上。每波只有几千人，负载不需要担心。

## 防滥用

需要防范三种攻击：用脚本批量订阅、替陌生人订阅，以及用高价号码刷短信费。接口不接受地址，只使用已验证的联系方式，前两种就基本消失了。SMS 另设独立预算。

- **订阅侧。** Gateway 限制每个用户每分钟 30 次请求，每个用户最多持有 200 个有效订阅。
- **SMS。** 手机号必须通过验证码验证，只开放业务所在的国家，达到每日预算后停止发送并报警。
- **发送侧。** “每人每天最多 3 条”之类的上限适合营销推送，放在这里会丢掉用户主动要的提醒：一个人点了 5 场活动的按钮，只收到 3 场，就等于漏发了两次。应该限制订阅数量，并把同一时刻开售的活动合并成一条通知。

如果限流用的 Redis 不可用，就放行请求，200 个订阅的上限仍然有效。假账号会抬高发送量，所以发送之前会跳过 90 天内没有活跃设备的账号，这也能降低 provider 的错误率。

## 瓶颈、监控与多 region

### 可能出问题的地方

<div class="table-scroll" role="region" aria-label="瓶颈汇总" tabindex="0">

| 位置 | 是否瓶颈 | 预防 |
| --- | --- | --- |
| FCM、email 和 SMS 的速率 | 是，最核心的一个 | 从开售时间倒推，提前申请配额，用本地通知分担 |
| `deliveries` 写入 | 可能 | 提前预热，监控配额使用率 |
| 热门活动的订阅写入 | 不分桶时是 | 256 个 bucket |
| 同一整点的多场活动 | 可能 | 合并计算提前量，分开 `large` 和 `small` 队列 |
| 扫描订阅 | 否 | 并行扫描，不到 20 秒完成 |
| SQS | 否 | 每条消息 100 人 |
| PostgreSQL | 否 | 每天只有几千个任务 |

</div>

### 监控什么，按重要性排序

1. **预计完成时间与 deadline 的差距，** 按任务统计。
2. **补扫找到的人数。** 正常应接近 0，持续偏高说明主路径有 bug。
3. **429 比例和错误率，** 按 provider 统计。
4. **从 `send_at` 到交给 provider 的延迟，** 看分布。
5. **处于 `UNKNOWN` 的 SMS 记录数，** 以及 DLQ 深度。
6. **email 投诉率和退信率。**

### 多 region

每场活动有一个 home region，负责它的调度和发送。订阅 API 在最近的 region 接收请求，再写回 home region，所以任务只会在一个地方启动，也只有一张 `deliveries` 表用来抢占。

## 值得坚持的取舍

<div class="table-scroll" role="region" aria-label="设计取舍" tabindex="0">

| 决定 | 替代方案 | 为什么这样选 |
| --- | --- | --- |
| 每个渠道按自己的配额提前开始 | 开售时一起发送 | 按默认配额，最后一批 Android 用户要晚 9 分钟才收到。 |
| 用户级数据用 DynamoDB，任务用 PostgreSQL | 全部放进一个 PostgreSQL | 流量集中在十分钟的高峰里，每次只涉及一行。订阅者在百万级时，单个 PostgreSQL 更简单。 |
| 每次变更都带 `expected_version` | 普通的幂等 PUT | 否则晚到的重试会把已取消的人重新订上。 |
| 到点扫描，再处理晚到的订阅者 | 提前生成发送任务 | 扫描只要十几秒，也不需要跟着取消和改期同步。 |
| 在 `deliveries` 上抢占 | Redis `SET NX` | 记录在故障切换后仍然存在，并能区分发送中、已发送和失败。 |
| 用 SQS 发送 | Kafka | 批次需要各自延迟，不需要顺序。 |
| SMS 宁可漏发 | 所有渠道都重发 | 重复短信既花钱又惹人烦，push 和 email 承受得起一次重复。 |
| 改期后发更正，再发新提醒 | 修改正在运行的任务 | 旧的发送记录不会挡住新任务，而且只有看过旧时间的人才收到更正。 |

</div>

按钮本身很简单，需要设计的是如何把 1000 万条提醒按时发出去。在系统内部，投递是 at least once（至少一次）：条件写决定谁可以发送，deadline 之前的补扫找出漏掉的人。从 provider 收下消息到 Sender 完成记录，这个窗口始终存在，每个渠道都要选择自己在这里怎样出错。

整套方案的代价是，有些人会提前十分钟知道开售。如果每部手机都必须在同一秒响起，答案就是由 App 设置本地通知，服务端只负责更正。
