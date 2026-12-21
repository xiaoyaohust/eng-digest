---
title: "邮件系统设计：按用户分片的邮箱、SMTP 250 OK 持久化边界与 EB 级存储"
description: "为 10 亿用户、每天 400 亿次投递设计一个 Gmail 规模的邮件服务：SMTP 250 OK 的持久化边界、单用户 SQL 事务、由 modseq 驱动的多端同步，以及内容寻址的 Blob 存储。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/email-system.zh-CN.png"
  alt: "邮件系统设计。按用户分片的邮箱、SMTP 250 OK 持久化边界与 EB 级存储。"
  width: 1200
  height: 630
---

一台外部邮件服务器把一封邮件完整地发给我们，收到 `250 OK`，随即删掉了自己的副本。一秒钟后，回复 250 的那台入站节点断电了。如果这封信只存在于那台节点的内存里，它就彻底消失了。发件方认为已经投递成功，收件人永远看不到这封信，任何日志都不会记录这次丢失。

邮件服务的大部分功能看上去只是对文件夹和标记的增删改查。真正的难点藏在下面，这道题实际考察的是四件事：

1. 和不受控制的互联网打交道。SMTP 对端会超时、重试、重发，所以系统绝不能丢失已经接收的邮件，重试必须安全，处理必须幂等。
2. EB 级规模的存储。去重、冷热分层和成本对设计的影响，比请求量更大。
3. 把一个用户的邮箱当作一个一致性单元，让已读标记、标签和未读数在多台设备并发操作时依然正确。
4. 划清主链路（收信、发信、读信）和异步增强链路（搜索、推送、反垃圾）之间的边界。

下面的设计把每个用户的邮箱放在以 `user_id` 为分片键的 SQL 分片中，因此每一次邮箱变更都是单分片本地事务。设计还明确了入站 `250 OK` 背后的持久化边界，用每个邮箱唯一的单调递增 `modseq` 同时支撑同步、缓存、搜索版本号和用户迁移，并安全地回收去重后的附件。第 17 节解释了为什么用它替换早先基于反范式 NoSQL 表的设计。

## 1. 需求与范围

### 功能优先级

<div class="table-scroll" role="region" aria-label="功能优先级" tabindex="0">

| 优先级 | 能力 | 范围 |
| --- | --- | --- |
| P0.1 | 发送 | 填写 To、Cc、Bcc、正文和附件，投递给站内和外部域名的收件人。重复点击或网络重试不会重复发送。邮件立即出现在 Sent 中。 |
| P0.2 | 接收 | 通过 SMTP 接收互联网来信和站内来信，写入每个收件人的邮箱。一旦回复 `250 OK`，这封信绝不能丢。 |
| P0.3 | 浏览 | 标签和文件夹列表及未读数，文件夹内按时间倒序分页，邮件详情，附件下载。 |
| P0.4 | 邮箱状态 | 已读和未读、星标、移动和打标签、归档、删除到 Trash 并在 30 天后清除。多设备并发操作结果正确，未读数准确。 |
| P1.1 | 搜索 | 按发件人、主题、正文、附件名和时间范围搜索自己的邮件。 |
| P1.2 | 反垃圾与反病毒 | 入站过滤垃圾邮件、钓鱼邮件和恶意软件。防止被盗账号群发，保护发信 IP 信誉。 |
| P1.3 | 实时推送与多设备同步 | 新邮件实时出现在在线客户端上。在一台设备上的操作几秒内同步到其他设备。 |
| P2.1 | 会话视图 | 把同一话题的往来邮件聚合成一个会话。 |
| P2.2 | 撤销发送与定时发送 | 在短暂的窗口内撤销，或在指定时间发送。 |
| P3 | 不在范围内 | IMAP、POP3 和 Exchange 接入，联系人和日历，邮件列表，S/MIME 和 PGP，企业自定义域名和管理后台，eDiscovery 和法律保留，配额计费，AI 摘要和智能回复，邮箱导入导出。 |

</div>

### 决定架构的三个问题

这里日活用户数没那么重要，真正值得澄清的是下面三个问题。每个答案都会排除一整类设计。

<div class="table-scroll" role="region" aria-label="澄清问题" tabindex="0">

| 问题 | 回答 | 影响 |
| --- | --- | --- |
| 是否通过 SMTP 与互联网其他部分互通，还是一个封闭系统？ | 需要互通 | 外部依赖不受控制。需要重试队列和退信，对其他服务商不可能做到 exactly-once 投递。 |
| 一旦接收了入站邮件，丢失是否可以接受？ | 绝不可以 | 只有在邮件持久化之后才能回复 `250 OK`。 |
| 搜索和其他设备需要多新鲜？ | 用户自己的操作要立刻可见（read-your-writes），搜索和其他设备可以落后几秒。 | 这决定了哪些写入主事务，哪些可以异步投影。 |

</div>

其他假设：

- 10 亿注册用户，5 亿日活用户。邮件永久保留，直到用户删除。单封邮件上限 25 MB，更大的文件走网盘链接。
- 每个用户有一个 home region，邮箱数据在该 region 主写。
- 邮箱采用标签模型，和 Gmail 一样。Inbox、Sent、Drafts、Spam、Trash 是系统标签。“文件夹”就是互斥的标签，一封邮件可以带多个标签。

### 非功能需求

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 指标 | 目标 |
| --- | --- |
| 持久性 | 入站回复 `250 OK` 后零丢失。发送请求返回 `202` 后零丢失。 |
| 可用性 | Mail API 99.99%。SMTP 入站 99.99%，短暂的 `4xx` 不会丢信，因为对端会重试。 |
| 列表和详情延迟 | 列表 P99 < 200 ms。打开邮件 P99 < 300 ms。 |
| 发送受理延迟 | `POST send` P99 < 500 ms。响应只承诺邮件已持久化并已排队。 |
| 投递延迟 | 站内 P50 < 1 s、P99 < 5 s。外部投递尽力而为，取决于对端。 |
| 搜索 | 查询 P99 < 1 s。新邮件在 P99 10 s 内可被搜到。 |
| 一致性 | 单用户邮箱强一致，满足 read-your-writes 且计数准确。搜索、推送和其他设备最终一致。 |
| 投递语义 | 系统内部通过幂等实现 exactly-once 业务效果。对外 SMTP 为 at-least-once，并使用稳定的 Message-ID。 |
| 规模 | 每天 400 亿次邮箱投递，多年累积 EB 级附件，可水平扩展。 |
| 安全 | 传输 TLS、静态加密、租户隔离，SPF、DKIM、DMARC，HTML 净化防 XSS。 |
| 成本 | 存储是第一大成本，用去重、压缩、纠删码和冷热分层控制。 |

</div>

邮件系统的可用性和持久性是不对称的。入站 SMTP 宁可返回临时的 `4xx` 让对端重试，也不能给出一个无法兑现的成功。SMTP 本身就是存储转发协议，发件服务器通常会持续重试数天。这种自带的重试，就是系统能用到的最好的背压机制。

## 2. 容量估算

### 流量

假设 10 亿用户、5 亿日活。每个用户每天收到 40 封邮件，这已经扣除了在 SMTP 边缘直接拒收的明显垃圾邮件。每个活跃用户每天发 5 封，平均 2.5 个收件人。用户行为类峰值取平均值的 2.5 倍，入站峰值取 2 倍。

<div class="table-scroll" role="region" aria-label="流量估算" tabindex="0">

| 操作 | 计算 | 平均 | 峰值 |
| --- | --- | ---: | ---: |
| 邮箱投递，每个收件人一份 | 1B × 40 = 400 亿/天 | 463K/s | ~1M/s |
| 唯一入站邮件内容 | ~150 亿/天，因为一封信常投给多个站内收件人，订阅邮件也会扇出 | 175K/s | 350K/s |
| 发送请求 | 500M × 5 = 25 亿/天 | 29K/s | 72K/s |
| 打开收件箱或列表 | 500M × 20 = 100 亿/天 | 116K/s | 290K/s |
| 打开邮件详情 | 500M × 30 = 150 亿/天 | 174K/s | 435K/s |
| 状态修改（已读、移动、删除） | ~200 亿/天 | 231K/s | 580K/s |
| 搜索 | 500M × 2 = 10 亿/天 | 12K/s | 30K/s |

</div>

用户 API 读请求峰值约 1M QPS。邮箱写入（投递加状态修改）峰值约 160 万事务/秒。这不是一个读多写少的系统，它读得多，写得也多。

### 存储

<div class="table-scroll" role="region" aria-label="存储估算" tabindex="0">

| 数据 | 单位大小 | 每天 | 每年（逻辑） |
| --- | ---: | ---: | ---: |
| 每个收件人一份的邮箱元数据：`messages` 行、标签行、变更日志 | ~1 KB | 40 TB | 14.6 PB |
| 正文，按唯一内容去重并压缩 | ~15 KB | 225 TB | 82 PB |
| 附件：20% 的唯一邮件带附件，平均 500 KB，内容寻址去重约省 30% | — | ~1 PB | ~380 PB |
| 搜索索引，每个收件人一份文档 | ~2 KB | 80 TB | 29 PB |
| 入站原始邮件 spool，保留 7 天用于重放 | ~115 KB | 1.7 PB | 滚动 ~12 PB |

</div>

换算成物理存储：

- Blob（正文和附件）使用约 1.4 倍的纠删码：每年约 650 PB。
- 元数据：14.6 PB × 1.3（二级索引）× 3 副本 ÷ 2（MyRocks 压缩）≈ 每年 28 PB。
- 搜索索引：29 PB × 2（主分片和副本）≈ 每年 58 PB。

由此得到三个结论。正文和附件占了 90% 以上的字节，必须放进对象存储，数据库只存引用。搜索索引比元数据库还大，因为它每个收件人一份文档，是第二大成本。每年新增 15 PB 逻辑元数据，放进任何数据库都意味着数千个分片。

### 带宽与 Kafka

入站流量为 150 亿封唯一邮件 × 115 KB ≈ 每天 1.7 PB，平均 20 GB/s，峰值 40 GB/s，分散到多个 region 的 MX 节点上。

Kafka 只传引用和元数据，每个事件约 1 KB，从不传邮件正文。每次投递大约产生三个事件（`inbound`、`delivery`、`mailbox-events`），再加上状态修改。峰值约为 1M × 3 + 0.6M ≈ 360 万事件/秒，即 3.6 GB/s 的写入，三副本后约 11 GB/s 落盘。按 region 和 cell 拆成多个集群。

### Mailbox DB 分片

- 写入：峰值 1M 投递/秒 × 约 5 行 + 0.6M 状态修改/秒 × 约 4 行 ≈ 每秒 740 万行写入。
- 存储：每年约 19 PB 逻辑数据（含索引）。单分片按 3 TB 计，每年新增约 6,300 个分片，每个分片 3 副本。
- 仅按第一年的 6,300 个分片计算，单分片峰值约为每秒 1,200 行写入。之后每年都会增加分片，单分片写入速率持续下降。

Mailbox DB 的瓶颈是存储容量，而不是写 QPS。数据库选型应该由存储密度和单用户事务决定，而不是原始写吞吐。第 4 节以此为基础展开。

## 3. 高层架构

设计分成三条通道。交互式读取、状态修改和发送落库由 Mail API 直接访问存储。所有慢的、需要扇出的、依赖外部世界的工作，都经过 Kafka 交给 Worker。入站 SMTP 有一条独立的、很短的同步路径，终点就是持久化边界。

<figure>
  <div role="region" aria-label="邮件系统高层架构" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/architecture-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/email-system/architecture-zh.svg" width="1000" height="876" loading="lazy" decoding="async" style="min-width: 760px;" alt="客户端调用 API Gateway 和 Mail API，Mail API 同步读写按用户分片的 Mailbox DB、Redis、全局目录和 Blob 存储。外部 MTA 连接 SMTP Inbound，SMTP Inbound 先把原始 MIME 写入 Blob、把事件写入 Kafka，之后才回复 250 OK。Kafka 驱动投递流水线、发送调度器、SMTP 出站发送器、索引器和推送扇出。Mailbox DB 的 CDC 发布邮箱事件，驱动搜索和推送网关。" /></a>
  </div>
  <figcaption>图 1. 实线箭头是主链路上的同步调用，虚线箭头是由 Kafka 驱动的异步工作。Mailbox DB 是邮箱状态的唯一事实来源，其右侧的一切都是可重放的投影。</figcaption>
</figure>

读图要点：

- **左侧通道。** 用户的读取、状态修改和发送落库，都是 Mail API 对存储层的同步调用，不经过 Kafka。
- **中间通道。** 所有慢的、扇出的、依赖外部的工作，都经过 Kafka 交给异步 Worker。
- **右侧通道。** SMTP Inbound 先把原始邮件写进 Blob 存储，再向 Kafka 写入一个事件。两步都成功后才回复 `250 OK`。
- **变更流。** Mailbox DB 的每次提交，都通过 CDC 读取 binlog 中的 `mailbox_changes` 行，进入 Kafka 的 `mailbox-events` topic。这条流驱动搜索索引和推送。

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 |
| --- | --- |
| Mail API | 鉴权、参数校验、限流，邮箱读写事务，发送落库，搜索查询编排，生成附件签名 URL |
| Push Gateway | 维护 WebSocket 长连接，在 Redis 中登记每个用户连在哪个节点，向客户端推送变更通知 |
| SMTP Inbound（MX） | SMTP 协议和 TLS，边缘反垃圾（IP 信誉、SPF、DKIM、DMARC），校验收件人，持久化之后才回复 `250` |
| Kafka | `inbound`（每封唯一邮件一条，只放引用）、`delivery`（每个收件人一条，key 为 `user_id`）、`mailbox-events`（CDC，key 为 `user_id`）、`outbound-smtp`（key 为收件域名）及其重试 topic |
| Delivery Pipeline | Parser 对每封唯一邮件只处理一次：解析 MIME、拆出附件、病毒扫描、反垃圾打分、按收件人扇出。Mailbox Writer 对每个收件人执行一次单用户事务。 |
| Send Scheduler 与 Dispatcher | 找出到期的发送任务（支持撤销和定时发送），生成 MIME 并签 DKIM，站内收件人走内部投递，外部收件人按域名入队 |
| SMTP Outbound Sender | MX 查询、按域名的连接池和限速、退避重试、退信（DSN） |
| Indexer | 消费 `mailbox-events`，带外部版本号写入 Elasticsearch |
| Push Fanout | 消费 `mailbox-events`，合并通知，转发到 Push Gateway 或 APNs、FCM |
| Mailbox DB | 按 `user_id` 分片的 SQL（MySQL + MyRocks，由 Vitess 管理），邮箱状态的唯一事实来源 |
| Blob Store | S3 类对象存储，存放正文、内容寻址的附件和入站 spool |
| Search（Elasticsearch 或 OpenSearch） | 按用户路由的倒排索引，最终一致 |
| Redis | 收件箱首页和标签计数缓存、连接注册表、限流计数、地址目录缓存 |
| Directory | 全局小表：邮箱地址 → `user_id`，`user_id` → 分片和 home region |

</div>

### 同步与异步的边界

<div class="table-scroll" role="region" aria-label="同步与异步路径" tabindex="0">

| 路径 | 方式 | 原因 |
| --- | --- | --- |
| Client → Mail API → Mailbox DB（读取、修改状态、发送落库） | 同步 | 用户需要立即确认，并要求 read-your-writes |
| Client → Mail API → Elasticsearch → Mailbox DB（搜索） | 同步 | 查询本身是同步的，索引不是 |
| SMTP Inbound → Blob + Kafka | 同步，在 `250` 之前 | 这就是持久化边界 |
| `inbound` → Parser → `delivery` → Mailbox Writer → DB | 异步 | 一封信要扇出到多个分片，扫描很慢，这些都不能占住 SMTP 会话 |
| Mailbox DB → CDC → `mailbox-events` | 异步 | Outbox 模式：提交即事实，对应的事件一定会发出 |
| `mailbox-events` → Indexer → Elasticsearch | 异步 | 搜索允许落后几秒，Elasticsearch 故障不能影响收发 |
| `mailbox-events` → Push Fanout → Push Gateway | 异步 | 推送只是一个提示（tickle），丢了靠拉取补齐 |
| Scheduler → `outbound-smtp` → SMTP Outbound → 外部 MTA | 异步 | 外部依赖慢且不可靠，可能需要重试数天 |

</div>

## 4. 数据模型与缓存

所有邮箱表的主键都以 `user_id` 开头。一个用户的全部数据都在同一个分片上，所以每个用户请求都是单分片的本地事务，永远不需要跨分片事务。

分片采用目录式 `user_directory(user_id → shard_id)`，而不是 `hash(user_id) % N`。目录式分片可以在某个分片过大或某个用户过热时单独迁移用户，不必整体重新分片。少量全局表单独部署：`address_directory`（邮箱地址 → `user_id`）和 `blob_refs`（按 blob hash 分区）。

<figure>
  <div role="region" aria-label="邮箱分片事务、Blob 去重与 modseq 缓存校验" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/mailbox-storage-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/email-system/mailbox-storage-zh.svg" width="1000" height="900" loading="lazy" decoding="async" style="min-width: 760px;" alt="目录把每个用户映射到一个 MySQL MyRocks 分片。分片内一个本地事务先锁 mailboxes 行并递增 modseq，再写 messages、message_labels、标签计数和一行 mailbox_changes。正文和附件以 SHA-256 为 key 只存一份，blob_refs 为每个 hash 保存引用集合，并在删除前保留 7 天宽限期。Redis 缓存带着生成时的 modseq，比 mseq 或客户端的 min_modseq 旧时会被绕过。" /></a>
  </div>
  <figcaption>图 2. 一个用户、一个分片、一个本地事务。mailboxes 行上的 <code>modseq</code> 为每次变更排序，去重后的内容在 Blob 存储中只存一份并由引用集合管理，缓存只有在 <code>modseq</code> 最新时才被信任。</figcaption>
</figure>

### 全局目录表

这些是部署在独立小集群上的小表，每个 region 都有只读副本，前面再加一层 Redis 缓存。

```sql
CREATE TABLE address_directory (
  email_address  VARCHAR(320) PRIMARY KEY,  -- 规范化（小写）后的地址
  user_id        BIGINT NOT NULL,
  status         TINYINT NOT NULL           -- ACTIVE / SUSPENDED / DELETED
);

CREATE TABLE user_directory (
  user_id      BIGINT PRIMARY KEY,
  shard_id     INT NOT NULL,
  home_region  VARCHAR(16) NOT NULL,
  migrating    BOOLEAN NOT NULL DEFAULT FALSE
);
```

### Mailbox 分片内的表

```sql
-- 每个用户一行。单调递增的 modseq 是整个设计的“脊柱”。
CREATE TABLE mailboxes (
  user_id      BIGINT PRIMARY KEY,
  modseq       BIGINT NOT NULL,   -- 每次邮箱变更 +1
  quota_bytes  BIGINT NOT NULL,
  used_bytes   BIGINT NOT NULL
);

CREATE TABLE labels (
  user_id       BIGINT,
  label_id      INT,              -- 1 INBOX, 2 SENT, 3 DRAFT, 4 SPAM, 5 TRASH, >=100 自定义
  name          VARCHAR(255),
  total_count   INT NOT NULL,
  unread_count  INT NOT NULL,
  PRIMARY KEY (user_id, label_id)
);

-- 邮件元数据，每个收件人一份。正文和附件只存引用。
CREATE TABLE messages (
  user_id          BIGINT,
  message_id       BIGINT,              -- Snowflake：全局唯一且按时间有序
  thread_id        BIGINT NOT NULL,
  dedupe_key       BINARY(16) NOT NULL, -- hash(RFC Message-ID)，没有则 hash(ingest_id)
  internal_date    BIGINT NOT NULL,     -- 进入本邮箱的时间，用于排序
  from_addr        VARCHAR(320),
  from_name        VARCHAR(255),
  recipients_json  JSON,                -- To/Cc（发件人自己的副本还包含 Bcc）
  subject          VARCHAR(998),
  snippet          VARCHAR(200),        -- 列表预览
  body_blob_key    VARCHAR(80) NOT NULL,  -- body/{sha256}
  headers_blob_key VARCHAR(80),           -- 原始 header，用于“显示原始邮件”
  attachments_json JSON,                -- [{att_id, name, mime, size, blob_key}]
  size_bytes       INT NOT NULL,
  is_read          BOOLEAN NOT NULL,
  is_starred       BOOLEAN NOT NULL,
  spam_score       SMALLINT,
  state            TINYINT NOT NULL,    -- ACTIVE / PURGED
  trashed_at       BIGINT NULL,
  modseq           BIGINT NOT NULL,
  PRIMARY KEY (user_id, message_id),
  UNIQUE KEY uk_dedupe (user_id, dedupe_key),
  KEY idx_thread (user_id, thread_id, internal_date),
  KEY idx_trash (state, trashed_at)     -- 30 天清除任务使用
);

-- 标签 → 邮件的有序索引，列表页的主力。
CREATE TABLE message_labels (
  user_id        BIGINT,
  label_id       INT,
  internal_date  BIGINT,
  message_id     BIGINT,
  is_read        BOOLEAN NOT NULL,      -- 唯一冗余的可变字段，用于“只看未读”
  PRIMARY KEY (user_id, label_id, internal_date, message_id),
  KEY idx_unread (user_id, label_id, is_read, internal_date, message_id),
  KEY idx_msg (user_id, message_id)     -- 修改状态时找到这封邮件的所有标签行
);

-- 变更日志：既是 Transactional Outbox，也是多设备增量同步的数据源。
CREATE TABLE mailbox_changes (
  user_id      BIGINT,
  modseq       BIGINT,
  message_id   BIGINT,
  change_type  TINYINT,     -- ADDED / FLAGS / LABELS / REMOVED
  payload      JSON,        -- 变更后的 labels、is_read 等
  created_at   TIMESTAMP,
  PRIMARY KEY (user_id, modseq)
);  -- 保留 30 天；CDC 读取 binlog 发布到 Kafka mailbox-events

-- 发送：Idempotency-Key 与业务行写在同一个事务里。
CREATE TABLE outbound_messages (
  user_id               BIGINT,
  message_id            BIGINT,          -- 发件人 Sent 标签下的那封邮件
  idempotency_key       VARCHAR(64) NOT NULL,
  rfc_message_id        VARCHAR(255) NOT NULL,  -- <snowflake@mail.example.com>，重试时不变
  status                TINYINT NOT NULL,     -- SCHEDULED / DISPATCHING / DISPATCHED / CANCELLED
  send_at               BIGINT NOT NULL,  -- now + 撤销窗口，或用户指定的时间
  dispatch_lease_until  BIGINT NULL,
  PRIMARY KEY (user_id, message_id),
  UNIQUE KEY uk_idem (user_id, idempotency_key),
  KEY idx_due (status, send_at)           -- 分片内调度器扫描使用
);

CREATE TABLE outbound_recipients (
  user_id     BIGINT,
  message_id  BIGINT,
  rcpt_addr   VARCHAR(320),
  rcpt_type   TINYINT,       -- TO / CC / BCC
  is_internal BOOLEAN,
  status      TINYINT,       -- PENDING / DELIVERED / DEFERRED / BOUNCED
  attempts    INT,
  last_code   VARCHAR(64),   -- 最后一次 SMTP 返回码
  PRIMARY KEY (user_id, message_id, rcpt_addr)
);

-- P2：会话
CREATE TABLE threads (
  user_id       BIGINT,
  thread_id     BIGINT,
  subject_norm  VARCHAR(255),
  last_date     BIGINT,
  msg_count     INT,
  unread_count  INT,
  PRIMARY KEY (user_id, thread_id)
);

CREATE TABLE thread_refs (
  user_id    BIGINT,
  ref_hash   BINARY(16),     -- 某个 Message-ID 的 hash
  thread_id  BIGINT,
  PRIMARY KEY (user_id, ref_hash)
);
```

### Blob 存储布局

<div class="table-scroll" role="region" aria-label="Blob 存储布局" tabindex="0">

| Key | 内容 | 特性 |
| --- | --- | --- |
| `spool/{ingest_id}` | 入站原始 MIME | 只写一次，7 天生命周期规则自动删除，用于故障后重放 |
| `body/{sha256}` | 压缩后的纯文本和 HTML 正文 | 内容寻址，同一封订阅邮件的正文只存一份 |
| `att/{sha256}` | 附件 | 内容寻址去重，纠删码，一年后转入冷存储 |

</div>

正文和附件在用户之间共享，因此需要基于引用的回收。一张全局的 `blob_refs` 表放在宽列存储中，按 blob hash 分区：

```text
blob_refs:
  PARTITION KEY  (blob_hash)
  CLUSTERING KEY (user_id, message_id)
```

它存的是引用集合，而不是计数器。插入和删除都是幂等的，重试永远不会算错。这张表只有单 key 访问，不需要事务，所以宽列存储很合适。后面的数据库对比会说明为什么邮箱主库本身不用它。

### 搜索文档

```jsonc
{
  "user_id": 12345,            // 同时作为 routing key
  "message_id": 7301,
  "thread_id": 7299,
  "from": "bob@x.com", "to": ["..."], "cc": ["..."],
  "subject": "...",
  "body": "...",               // 正文前 100 KB 的纯文本
  "attachment_names": ["invoice.pdf"],
  "labels": [1, 101],
  "has_attachment": true,
  "internal_date": 1734567890000
}
// 写入时 version = modseq，version_type = external。
// is_read 和 is_starred 不进索引（见 P1.1）。
```

### Redis

<div class="table-scroll" role="region" aria-label="Redis key" tabindex="0">

| Key | 内容 | 用途 |
| --- | --- | --- |
| `mseq:{user_id}` | 当前 `modseq` | 缓存版本号。写入方在提交后更新，Lua 比较后写入，只增不减。 |
| `list:{user_id}:{label_id}` | 首页 50 封邮件摘要，以及生成时的 `modseq` | 打开收件箱，最热的路径 |
| `lbl:{user_id}` | 各标签计数和 `modseq` | 左侧栏的未读数 |
| `conn:{user_id}` | 该用户连接所在的 Gateway 节点集合，带 TTL | 推送路由 |
| `rl:send:{user_id}` | 发送频率计数 | 防止群发 |
| `addr:{email}` | `user_id` 和分片 | 入站收件人校验，最高频的全局读取 |

</div>

每个缓存值都带着生成时的 `modseq`，只有当它等于 `mseq:{user_id}` 时才算命中。每次写入都会把新的 `modseq` 返回给客户端，客户端的下一次读请求把它作为 `min_modseq` 带上。如果缓存中的 `modseq` 更旧，这次读取就绕过缓存，直接读主库。这样可以精确保证 read-your-writes，而不必依赖“写后删缓存”。后者在删除 key 和并发读请求用旧数据回填缓存之间，存在经典的竞态。

### 邮箱数据库选型

Mailbox DB 使用按 `user_id` 分片的 SQL：MySQL 配合 MyRocks 存储引擎，由 Vitess 负责分片路由和迁移。几个真正可行的方案对比如下。

<div class="table-scroll" role="region" aria-label="数据库对比" tabindex="0">

| 维度 | Sharded SQL（MySQL + MyRocks / Vitess）✅ | 宽列存储（Cassandra、Bigtable、Scylla） | 分布式 SQL（Spanner、TiDB、CockroachDB） | DynamoDB |
| --- | --- | --- | --- | --- |
| 单用户多行原子更新 | 本地事务，天然支持 | 只在单个分区内原子。跨分区的 logged batch 没有隔离，counter 不能和普通表放进同一个 batch。 | 支持，同一 key range 内一阶段提交 | `TransactWriteItems` 最多 100 个 item，写成本翻倍 |
| 多种访问路径（按标签和时间、按会话、按 Message-ID 去重、只看未读） | 同一分片内的本地二级索引，在同一事务中维护 | 每种访问路径一张反范式表，写放大，一致性要自己管理 | 二级索引是全局的，写入要跨节点 | GSI 异步，最终一致 |
| 存储密度（本题的瓶颈） | MyRocks 是带压缩的 LSM，空间约为 InnoDB 的一半 | LSM，压缩最好 | 中等 | 托管服务，按 GB 计费，最贵 |
| 写吞吐 | 增加分片。本题单分片 QPS 很低。 | 线性扩展，最强 | 自动 split | 自动 |
| 频繁删除和移动 | 没有特殊问题 | 墓碑问题：归档不断从 Inbox 删除数据，读 Inbox 要扫过大量墓碑 | 没有特殊问题 | 没有特殊问题 |
| 重新分片与运维 | 需要 Vitess 之类的工具。目录式分片可以按用户迁移。 | 加节点后自动 rebalance | 自动 | 完全托管 |
| 成本与锁定 | 开源 | 开源 | Spanner 绑定 GCP。TiDB、CockroachDB 在数百 PB 规模的公开案例很少。 | 这个规模下最贵 |

</div>

在这里选择分片 SQL 的理由：

- **每个请求都限定在单个用户内。** SQL 真正的弱点是跨分片 join 和事务，而这种访问模式永远不会触发它。剩下的正是 SQL 最大的优点：单分片 ACID 和二级索引。
- **邮箱操作天然是多行原子的。** 移动一封邮件要删除一行 `message_labels`、插入一行、修改两个标签计数、推进 `modseq`、追加一行变更日志。在 SQL 里这是一个本地事务。在 Cassandra 里，要么接受未读数漂移（counter 自增不幂等，重试就会多算），要么自己搭建 outbox、projector 和对账，复杂度高得多。
- **瓶颈是存储密度而不是写 QPS（见第 2 节）。** Cassandra 的主要优势是写吞吐，这道题用不上。MyRocks 让 SQL 也拥有 LSM 级别的压缩。Facebook 把用户数据库从 InnoDB 迁移到 MyRocks，就是节省空间的公开生产案例。
- **Cassandra 的墓碑问题在邮件场景中是真实存在的。** Inbox 既是读得最多的分区，也是删得最多的分区，因为归档、删除和移动都会从 Inbox 删除一行。墓碑累积会让最热的读取越来越慢。
- **什么时候换选择。** 如果在 GCP 上，以 `user_id` 为根的 interleaved 表让 Spanner 同时提供单用户事务和自动分片，还能省掉 Vitess 的运维负担。对于只追加和读取、不需要精确计数的场景，例如合规归档库，Cassandra 或 Bigtable 更便宜。

<div class="table-scroll" role="region" aria-label="其他组件选型" tabindex="0">

| 组件 | 选择 | 比较过的替代方案 | 理由 |
| --- | --- | --- | --- |
| 搜索 | Elasticsearch 或 OpenSearch，`routing = user_id` | ① 分片内全文索引，如 MySQL `FULLTEXT` 或 Postgres GIN。② 自研每用户 Lucene 段，存在对象存储中按需加载。 | ① 强一致，也少一个系统，但中文分词和相关性较弱。索引维护会和 OLTP 争抢 IO 和 buffer pool，而且索引（每年 29 PB）比元数据还大，会让最贵的一层承受翻倍的存储瓶颈。② 最便宜，冷用户的索引不占内存和 SSD，但研发成本高，适合作为 10 倍规模后的演进方向。 |
| 消息队列 | Kafka | SQS、RabbitMQ | 需要按 `user_id` 保序（搜索版本号、推送），需要可重放（重建索引、灾难恢复），吞吐高。Kafka 没有原生延迟消息，所以 SMTP 重试使用分级重试 topic（1m、10m、1h、6h），撤销和定时发送使用数据库调度。 |
| 大对象 | S3 类对象存储加纠删码 | 存进数据库的 `BLOB` 列、HDFS | 数据库存 BLOB 会让最贵的一层存最多的字节，复制和备份都被放大。对象存储天然多副本、便宜、可分层。 |
| 缓存 | Redis | Memcached | 需要 Set（连接注册表）、TTL 和 Lua 原子比较写入 |
| `blob_refs` | 宽列存储（Cassandra 等） | 放进 Mailbox DB | 它按 `blob_hash` 访问，和用户分片的维度不一致，只需要幂等的集合插入和删除，不需要事务 |

</div>

### 各类数据的一致性

<div class="table-scroll" role="region" aria-label="一致性选择" tabindex="0">

| 数据 | 一致性 | 实现 |
| --- | --- | --- |
| 邮箱元数据和标签计数 | 单用户强一致 | 单主分片，半同步复制到另一个 AZ。用户请求默认读主库，或读已经追上 `min_modseq` 的副本。 |
| 发送幂等记录 | 强一致 | 唯一索引，与业务行在同一个事务中写入 |
| 搜索索引 | 最终一致，P99 < 10 s | CDC → Kafka → Indexer，带外部版本号 |
| 推送 | 尽力而为 | 只推送 `modseq` 提示，客户端拉取增量 |
| Blob | 写一次、不可变 | 内容寻址，写入后立即可读 |
| 地址目录 | 读多写少，最终一致 | 全局只读副本加缓存。新账号先写入目录，再开始接收邮件。 |
| 对外投递 | At-least-once | 稳定的 Message-ID，便于对端去重 |

</div>

## 5. 外部 API

所有接口都使用 OAuth Bearer Token。`user_id` 一律从 token 中获取，从不出现在 URL 里，防止有人改一下路径就读到别人的邮箱。分页使用不透明游标，每个写操作的响应都返回最新的 `modseq`。

附件先于发送上传：

```http
POST /v1/attachments
{ "filename": "invoice.pdf", "mime": "application/pdf", "size": 812345, "sha256": "..." }

→ 201 { "attachment_id": "att_9f1", "upload_url": "<预签名 URL，15 分钟有效>" }
```

客户端用 `PUT` 直接上传到对象存储。上传完成后异步进行病毒扫描，只有扫描通过的附件才能被发送引用。

发送：

```http
POST /v1/messages:send
Idempotency-Key: 6c0e...-uuid
{
  "to": ["a@x.com"], "cc": [], "bcc": ["c@y.com"],
  "subject": "Q4 plan", "body_html": "...", "body_text": "...",
  "attachment_ids": ["att_9f1"],
  "in_reply_to": "msg_123",          // 可选，用于会话
  "send_at": null                    // 可选，定时发送
}

→ 202 { "message_id": "msg_456", "status": "SCHEDULED",
        "undo_until": "...", "modseq": 88123 }

POST /v1/messages/{id}:cancelSend
→ 200 { "status": "CANCELLED" }  |  409 { "error": "ALREADY_SENT" }
```

浏览：

```http
GET /v1/labels
→ 200 { "labels": [ { "label_id": 1, "name": "INBOX", "total": 1520, "unread": 12 } ],
        "modseq": 88123 }

GET /v1/messages?label_id=1&unread_only=false&limit=50&cursor=<opaque>
→ 200 { "messages": [ { "message_id", "thread_id", "from_name", "subject", "snippet",
                        "internal_date", "is_read", "has_attachment" } ],
        "next_cursor": "...", "modseq": 88123 }

GET /v1/messages/{id}
→ 200 { "headers": {...}, "body_html": "<净化后的 HTML>",
        "attachments": [ { "att_id", "name", "size", "mime" } ],
        "labels": [1], "is_read": true }

GET /v1/messages/{id}/attachments/{att_id}
→ 302 Location: <签名 URL，5 分钟有效>
```

状态修改：

```http
PATCH /v1/messages/{id}
{ "add_labels": [101], "remove_labels": [1], "is_read": true }    // 增量意图，不是整体覆盖
→ 200 { "modseq": 88124 }

POST /v1/messages:batchModify
{ "message_ids": [...最多 1000 个], "add_labels": [], "remove_labels": [1], "is_read": true }
→ 200 { "modseq": 88130 }

POST /v1/mailbox/jobs       // 例如“全部标记为已读”或“清空垃圾箱”
{ "type": "MARK_ALL_READ", "label_id": 1 }
→ 202 { "job_id": "job_77" }

DELETE /v1/messages/{id}                    // 移入 Trash
DELETE /v1/messages/{id}?permanent=true     // 只允许对已在 Trash 中的邮件执行
```

搜索与同步：

```http
GET /v1/search?q=from:bob invoice after:2026/01/01&limit=50&cursor=...
→ 200 { "messages": [ ...摘要... ], "next_cursor": "..." }

GET /v1/mailbox/changes?since_modseq=88100&limit=500
→ 200 { "changes": [ { "modseq", "message_id", "type", "payload" } ],
        "modseq": 88124, "has_more": false }
→ 410 Gone  // since_modseq 早于保留窗口，客户端需全量重新同步

WS  /v1/stream   // 服务器推送：{ "type": "mailbox_changed", "modseq": 88124 }
```

## 6. P0.1 发送邮件

一次发送同时有五个要求：点一次只发一次，API 快速返回，外部投递可能失败或延迟数天，站内收件人要在几秒内收到，邮件要立即出现在 Sent 中。

API 只负责持久化和排队。它在发件人分片上用一个本地事务写入 Sent 副本和发送任务，然后返回 `202`。实际投递由 Send Scheduler 和 SMTP Outbound 异步完成。对外投递是 at-least-once，并使用稳定的 Message-ID。站内收件人不走 SMTP，复用入站流水线的 Mailbox Writer。

图 3 展示了两个方向的投递。本节沿着出站的一半展开，第 7 节沿着入站的一半展开。

<figure>
  <div role="region" aria-label="入站与出站邮件投递流程" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/delivery-flows-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/email-system/delivery-flows-zh.svg" width="1000" height="1020" loading="lazy" decoding="async" style="min-width: 760px;" alt="出站：客户端带 Idempotency-Key 提交发送，发件人分片上的一个事务写入 Sent 副本和发送任务，API 返回 202。调度器用 CAS 抢占到期任务，站内收件人进入 delivery topic 和 Mailbox Writer，外部收件人进入按域名划分的 SMTP 队列，按 1m、10m、1h、6h 重试最长 5 天，之后退信。入站：SMTP Inbound 检查连接、校验收件人、把原始 MIME 写入 spool、用 acks=all 把事件写入 Kafka，之后才回复 250 OK，在此之前的任何失败都返回 451。Parser 扫描并按收件人扇出，Mailbox Writer 在单用户事务中用 dedupe_key 去重。" /></a>
  </div>
  <figcaption>图 3. 出站方向的持久化点是返回 <code>202</code> 之前的发件人分片提交，入站方向是回复 <code>250 OK</code> 之前的 spool 加 Kafka。这两个点之后的一切都可以重试，并且幂等。</figcaption>
</figure>

### 流程

1. 客户端已经通过 `POST /v1/attachments` 把附件直传到对象存储，并且病毒扫描已通过。
2. `POST /v1/messages:send` 带着 `Idempotency-Key` 到达 Mail API。API 完成鉴权，校验收件人数量（≤ 500）和配额，并用 Redis 做发送频率限制。
3. 正文写入 Blob 存储的 `body/{sha256}`，这一步是幂等的。
4. 在发件人分片上执行一个本地事务：

```sql
BEGIN;
-- 固定第一步先锁 mailboxes 行，拿到新的 modseq（避免死锁，见 P0.4）。
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;

INSERT INTO outbound_messages
  (user_id, message_id, idempotency_key, rfc_message_id, status, send_at)
VALUES (:u, :mid, :idem, :rfc_id, 'SCHEDULED', :now + 10000);
-- uk_idem 冲突 → ROLLBACK，查出已存在的 message_id 原样返回

INSERT INTO messages (user_id, message_id, ..., is_read, modseq)
VALUES (:u, :mid, ..., 1, :modseq);
INSERT INTO message_labels (user_id, label_id, internal_date, message_id, is_read)
VALUES (:u, 2 /* SENT */, :now, :mid, 1);
INSERT INTO outbound_recipients (...) VALUES (...);   -- 每个收件人一行
UPDATE labels SET total_count = total_count + 1 WHERE user_id = :u AND label_id = 2;
INSERT INTO mailbox_changes (user_id, modseq, message_id, change_type, payload)
VALUES (:u, :modseq, :mid, 'ADDED', ...);
COMMIT;
```

5. API 返回 `202`，包含 `message_id`、`status: SCHEDULED`、`undo_until` 和 `modseq`。
6. 每个分片运行一个 Send Scheduler，通过主备选举产生。它大约每 200 ms 扫描一次到期任务，并用 CAS 逐个抢占，这也是它和撤销发送竞争的方式：

```sql
SELECT user_id, message_id FROM outbound_messages
 WHERE status = 'SCHEDULED' AND send_at <= :now
 ORDER BY send_at LIMIT 500;

UPDATE outbound_messages
   SET status = 'DISPATCHING', dispatch_lease_until = :now + 60000
 WHERE user_id = :u AND message_id = :m AND status = 'SCHEDULED';
-- 只有恰好影响 1 行才继续
```

7. Dispatcher 生成不含 Bcc 头的 MIME，并签上 DKIM。站内收件人变成以收件人 `user_id` 为 key 的 `delivery` 事件，直接进入 Mailbox Writer。外部收件人按域名分组，写入以域名为 key 的 `outbound-smtp`。全部写入成功后，任务变为 `DISPATCHED`。
8. SMTP Outbound Sender 查询 MX 记录（有缓存），建立 TLS 连接，按域名复用连接池并限速。同一域名的多个收件人在一次 SMTP 事务中投递。
   - `2xx`：收件人变为 `DELIVERED`。
   - `4xx`，包括灰名单：变为 `DEFERRED`，进入 1m、10m、1h、6h 等分级重试 topic，最长 5 天。
   - `5xx`，或 5 天后仍然失败：变为 `BOUNCED`，生成一封退信（DSN）投递到发件人的 Inbox。
9. 投递状态通过单分片的幂等更新写回 `outbound_recipients`。

### 面试官容易挖的坑

- **“能保证 exactly-once 投递吗？”** 不能。如果在 `DATA` 之后、`250` 到达之前连接断开，我们无法知道对方是否已经收下这封信，只能重试，对方就可能收到两封。每次重试都复用同一个 `rfc_message_id`，主流邮件服务（包括我们自己的入站链路）都会按 Message-ID 去重。在系统内部，`Idempotency-Key` 加上 CAS 状态机实现了 exactly-once 的业务效果。
- **`Idempotency-Key` 存在哪里？** 存在 `outbound_messages` 的唯一索引中，和业务数据在同一个事务里写入。不存在“key 记录了但业务没写”或者反过来的窗口。如果放在 Redis 里，恰恰会出现这个窗口。它和 Sent 邮件同生命周期，体量很小，不需要 TTL。
- **Bcc 泄漏。** 发给 To 和 Cc 收件人的 MIME 里绝不能有 Bcc 头。Bcc 只出现在 SMTP 信封的 `RCPT TO` 中。发件人自己的 Sent 副本保留 Bcc 列表。
- **为什么在请求时就写 Sent，而不是投递成功之后再写？** 用户期望点完发送立刻在 Sent 中看到邮件，而投递可能需要数天。投递状态单独记录在 `outbound_recipients` 中，UI 可以显示“已发送”或“部分退信”。这也让撤销发送变得很自然（P2.2）。
- **为什么不在 API 中同步做反垃圾扫描或 SMTP 投递？** 外部 MX 可能几十秒才响应，同步调用会耗尽 API 线程池。附件在上传时扫描，出站反垃圾打分放在 Dispatcher 中。
- **为什么站内收件人不走 SMTP？** 跳过 SMTP 可以省掉一次 TLS 握手和一次 MIME 解析，降低延迟。但站内投递必须复用同一个 Mailbox Writer，保证收件人一侧的过滤规则、反垃圾处理和去重行为完全一致。
- **按域名分区会让 `gmail.com` 成为热点。** 一个大域名可能占出站流量的 30%，超出单个 partition 的承载能力。大域名用 `domain + hash(recipient) % K` 作为 key 拆成子分区，对端要求的每域名并发上限由 Redis 中的全局令牌桶保证。
- **发信 IP 信誉。** 新账号和可疑账号使用单独的 IP 池，避免一个被盗账号让全站 IP 被列入黑名单。

### 失败模式

<div class="table-scroll" role="region" aria-label="发送失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| 事务提交后 API 崩溃，客户端超时并重试 | 重复请求 | 同一个 `Idempotency-Key` 命中唯一索引，返回已存在的 `message_id` |
| Dispatcher 写完 Kafka，在标记 `DISPATCHED` 之前崩溃 | 重复派发 | 下游按 `(message_id, 收件人)` 幂等：站内靠 `dedupe_key`，外部在发送前检查该收件人是否已经 `DELIVERED` |
| Dispatcher 崩溃，任务停留在 `DISPATCHING` | 邮件没有发出 | 租约过期后由 Scheduler 重新拾取 |
| 对端返回 `4xx` 或启用灰名单 | 延迟 | 指数退避，最长 5 天，然后退信 |
| 某个收件域名整体故障 | 该域名积压 | 按域名分区加熔断，其他域名不受影响 |
| 发信 IP 被列入黑名单 | 大面积退信 | 监控退信率和投诉率，切换 IP 池，封禁可疑账号 |

</div>

### 扩展

- Mail API 无状态，水平扩展。
- Scheduler 的负载很小：峰值每秒 72K 次发送分摊到数千个分片上，每个分片每秒只有个位数到几十个，扫描 `idx_due` 几乎没有成本。
- SMTP Outbound 按域名分区扩展消费者。瓶颈通常是对端的限速而不是我们自己的机器，所以出站需要按域名做流量整形。

## 7. P0.2 接收邮件

外部 MTA 通过 SMTP 投递。我们回复 `250 OK` 的那一刻，这封信的责任就从发件方转移到了我们身上。之后我们要过滤、解析、分类，写入每个收件人的邮箱，并对重复投递去重。

设计分为两个阶段，对应图 3 的入站部分：

- **阶段 A，在 SMTP 会话内同步执行。** 边缘检查，然后把原始 MIME 写入 Blob spool，再用 `acks=all` 把事件写入 Kafka，之后才回复 `250 OK`。任何一步失败都返回 `451`，让对端稍后重试。
- **阶段 B，异步执行。** Parser 对每封唯一邮件只处理一次：解析 MIME，把附件放进内容寻址存储，病毒扫描，反垃圾打分，然后按收件人扇出。Mailbox Writer 对每个收件人执行一次：应用用户的过滤规则，决定标签，用一个单用户事务写入。

### 流程

1. 外部 MTA 连接运行 SMTP Inbound 的 MX 主机。SMTP Inbound 检查 IP 信誉、实时黑名单（RBL）和连接速率限制，并协商 STARTTLS。
2. 在 `RCPT TO` 阶段，通过 Redis 缓存查询地址目录。不存在的地址直接以 `550` 拒收，而不是先收下再退信。不属于本系统域名的地址一律拒收，确保我们永远不会成为开放中继（open relay）。
3. 在 `DATA` 阶段流式接收邮件（≤ 25 MB），同时校验 SPF、DKIM 和 DMARC。DMARC 策略为 `reject` 且校验失败的，直接返回 `5xx`。
4. 持久化边界：`PUT spool/{ingest_id}` 到对象存储，跨 AZ 持久。然后用 `acks=all` 和 `min.insync.replicas=2` 把 `inbound` 事件 `{ingest_id, rcpts[], auth_results, blob_key}` 写入 Kafka。最后回复 `250 OK`。
5. Parser 消费 `inbound`。它解析 MIME，把正文写入 `body/{sha256}`、附件写入 `att/{sha256}`（已存在的直接跳过），做病毒扫描，根据内容、认证结果和发件人信誉做反垃圾打分，然后为每个收件人产生一条以收件人 `user_id` 为 key 的 `delivery` 事件。
6. Mailbox Writer 消费 `delivery`。同一用户的事件落在同一个 partition，串行处理。它应用用户的过滤规则和白名单，决定标签（INBOX 或 SPAM，以及自定义标签），计算 `thread_id`（P2.1），然后执行一个单用户事务：

```sql
BEGIN;
UPDATE mailboxes
   SET modseq = LAST_INSERT_ID(modseq + 1), used_bytes = used_bytes + :size
 WHERE user_id = :u;

INSERT INTO messages
  (user_id, message_id, thread_id, dedupe_key, internal_date, ..., is_read, modseq)
VALUES (:u, :mid, :tid, :dkey, :now, ..., 0, :modseq);
-- uk_dedupe (user_id, dedupe_key) 冲突 → 已经投递过：ROLLBACK，确认事件，结束

INSERT INTO message_labels (user_id, label_id, internal_date, message_id, is_read)
VALUES (:u, :label, :now, :mid, 0);                    -- 每个标签一行
UPDATE labels SET total_count = total_count + 1, unread_count = unread_count + 1
 WHERE user_id = :u AND label_id IN (:labels);
INSERT INTO mailbox_changes (user_id, modseq, message_id, change_type, payload)
VALUES (:u, :modseq, :mid, 'ADDED', ...);
COMMIT;
```

7. 提交之后，CDC 把 `mailbox_changes` 行发布到 `mailbox-events`。Indexer 建立索引，Push Fanout 通知设备，另一个消费者把 `(blob_hash, user_id, message_id)` 写入 `blob_refs`。

有 RFC Message-ID 时，`dedupe_key` 取 `hash(Message-ID)`，否则取 `hash(ingest_id)`。它覆盖两类重复：对端没收到我们的 `250` 而在 SMTP 层重发，以及 consumer 崩溃后的流水线重放。唯一索引包含 `user_id`，所以同一封信投给 A 和 B 是两次合法投递，永远不会互相冲突。

### 面试官容易挖的坑

- **什么时候回复 `250 OK`，这是最大的坑。** 必须在 spool 写入已持久化、并且 Kafka 已确认事件之后。提前回复，节点一挂就会丢信。如果任何一步失败，要回 `451` 而不是 `5xx`。`4xx` 会让对端重试，`5xx` 会让对端直接把邮件退回给发件人。
- **为什么不在 SMTP 会话里直接写 Mailbox DB？** 一封信可能有几十个站内收件人，分布在几十个分片上。任何一个分片变慢都会拖住会话，对端超时后会重发，我们就会得到重复邮件。持久化边界应该是一次单一的、高可用的写入（Blob 加 Kafka），扇出放到异步阶段。
- **为什么不把原始邮件直接放进 Kafka？** 25 MB 的消息会压垮 Kafka，它默认的消息上限是 1 MB，副本复制和 page cache 也会严重受累。Kafka 只承载引用，这就是 claim-check 模式。
- **Blob 写入和 Kafka 写入不是原子的，会发生什么？** 如果 Blob 成功、Kafka 失败，我们回复 `451`，对端会重发，留在 spool 中的孤儿对象由 7 天生命周期规则清理。如果 Kafka 成功、但 `250` 没有送达对端，对端会重发，`dedupe_key` 会丢弃这个重复。两次写入之间的任何部分失败都是安全的。这是这道题中最值得讲清楚的一点。
- **尽量在 `RCPT` 或 `DATA` 阶段拒收。** 邮件一旦被接收后才被判定为垃圾，就只能放进 Spam 标签，不能退信。垃圾邮件的发件人通常是伪造的，退信会打到无辜的第三方（backscatter），我们的 IP 也会被列入黑名单。
- **接收后发现带毒，可以直接丢掉吗？** 可以隔离邮件或剥离附件，给收件人留下说明，并保留审计记录。普通邮件绝不能被静默丢弃。
- **一封订阅邮件发给 500 万个站内用户。** 通过内容寻址，正文和附件只存一份，这封信扇出为 500 万条 `delivery` 事件。Mailbox Writer 的吞吐会成为瓶颈，所以批量邮件走单独的低优先级 `delivery` topic，永远不会拖慢普通邮件。

### 失败模式

<div class="table-scroll" role="region" aria-label="接收失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| Blob 存储或 Kafka 不可用 | 无法持久化 | 回复 `451`（临时拒收），对端会重试数天 |
| SMTP Inbound 在回复 `250` 之前崩溃 | 对端没有收到 `250` | 对端重发，`dedupe_key` 去掉可能的重复 |
| 畸形 MIME 导致 Parser 崩溃（毒丸消息） | partition 被卡住 | 重试 N 次后转入 DLQ。spool 中的原件仍在，修复后重放。Parser 在沙箱中运行，有时间和内存上限。 |
| 某个 Mailbox 分片正在 failover | 投递到该分片的事件失败 | 失败事件转入按分片划分的重试 topic，同一 partition 中的其他用户不会被阻塞在它后面 |
| 病毒扫描变慢 | 积压 | 自动扩容。降级时先投递正文，附件显示“正在扫描”，扫描通过前不能下载。 |
| Region 灾难导致 Mailbox DB 回滚了几秒数据 | 最近的投递丢失 | 从 Kafka `inbound`、`delivery` 和 7 天的 spool 重放最近 N 小时。`dedupe_key` 保证重放幂等。 |

</div>

### 扩展

- MX 记录指向多个 region。SMTP Inbound 除了连接本身之外无状态，水平扩展。
- Parser 随 Kafka partition 扩展。扫描对每封唯一邮件只做一次，峰值每秒 350K，而不是每个收件人一次。
- Mailbox Writer 峰值处理每秒 1M 次投递，按 `user_id` 分区，按消费者数量扩展。
- 热点邮箱，例如每秒收到几百封邮件的 `support@` 地址，会在 `mailboxes` 行锁上串行化。Writer 对同一用户做 micro-batch，一个事务写入 N 封邮件，降低每秒事务数。Kafka 按 `user_id` 分区让这种批处理非常直接。

## 8. P0.3 浏览邮箱

打开收件箱是最高频的读取。它需要快速分页、准确的未读数、快速打开邮件，而且附件下载永远不经过 API 服务器。

未读数直接读取 `labels` 中的计数器，从不使用 `COUNT`。列表是 `message_labels` 主键上的范围扫描，使用 keyset 游标。邮件详情是 `messages` 的主键点查，正文从 Blob 存储读取。附件通过短期有效的签名 URL，直接从对象存储或 CDN 下载。

### 查询

左侧栏：

```sql
SELECT label_id, name, total_count, unread_count FROM labels WHERE user_id = :u;
```

打开 Inbox 时，先检查 Redis 中的 `list:{user_id}:1`，如果 `modseq` 匹配就直接返回。否则查询分片：

```sql
SELECT ml.message_id, ml.thread_id, ml.is_read,
       m.from_name, m.subject, m.snippet, m.internal_date,
       m.attachments_json IS NOT NULL AS has_att
  FROM message_labels ml
  JOIN messages m ON m.user_id = ml.user_id AND m.message_id = ml.message_id
 WHERE ml.user_id = :u AND ml.label_id = :label
   AND (ml.internal_date < :cur_date
        OR (ml.internal_date = :cur_date AND ml.message_id < :cur_id))
 ORDER BY ml.internal_date DESC, ml.message_id DESC
 LIMIT 50;
-- 只看未读：加上 ml.is_read = 0，走 idx_unread
```

打开一封邮件：

```sql
SELECT * FROM messages WHERE user_id = :u AND message_id = :m AND state = 'ACTIVE';
```

API 随后用 `body_blob_key` 读取正文，净化 HTML 后返回。下载附件时，先确认这封邮件属于调用者，然后以 `302` 重定向到 `att/{sha256}` 的签名 URL，有效期 5 分钟。

### 面试官容易挖的坑

- **`OFFSET` 分页。** 翻到第 1,000 页要跳过 5 万行，新邮件到达还会让翻页时出现重复或遗漏。应该使用 `(internal_date, message_id)` 上的 keyset 游标。
- **游标条件的写法。** 元组比较 `(a, b) < (x, y)` 在一些 MySQL 版本中用不上复合索引，要展开成 `a < x OR (a = x AND b < y)`。
- **按 `internal_date` 排序，而不是 `Date` 头。** 发件人可以伪造 `Date` 头，时钟错误也可能让它偏差很大。
- **未读数不能用 `COUNT(*)`。** 对大邮箱来说它是 O(N) 的。应该在同一个事务里维护计数器。
- **为什么列表要 join `messages`，而不是把主题、发件人和摘要冗余进 `message_labels`？** 同一分片内 50 次主键点查远低于一毫秒，因为最近的邮件都在 buffer pool 中。冗余会让一封带 3 个标签的邮件把摘要存 3 份，元数据增加约 30%，而存储正是这个系统的瓶颈。`is_read` 是唯一冗余的字段，因为“只看未读”需要它进入索引。如果延迟目标更苛刻，也可以反过来选择冗余，这个取舍值得明确讲出来。
- **副本与 read-your-writes。** 用户自己的修改必须立刻可见。默认读主库，只有当副本已经应用了请求带来的 `min_modseq` 时才读副本。
- **共享的附件 key。** 附件在用户之间内容寻址，所以下载 URL 必须每次请求单独签名、短期有效，并且只在确认这封邮件属于调用者之后才签发。永久 URL 或可猜测的 URL 会泄漏别人的附件。
- **HTML 正文的安全。** 返回前净化 HTML，防止 XSS。外部图片通过代理加载，避免追踪像素暴露用户的 IP 地址和打开时间。

### 失败模式

<div class="table-scroll" role="region" aria-label="浏览失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| 分片主库 failover（10–30 秒） | 写入失败，读取可能变慢 | 读取降级到副本（列表略旧可以接受）。写入返回 `503`，客户端退避重试。 |
| Redis 故障 | 所有缓存查询都未命中 | 回源数据库，按分片限流并用 singleflight 合并相同请求，防止击穿 |
| Blob 读取失败 | 正文无法打开 | 重试其他副本或其他 region |

</div>

### 扩展

- 峰值约 1M 读 QPS，分摊到数万个分片后，单分片压力很小。真正要防范的是大面积缓存失效引发的瞬时尖峰。
- 收件箱首页和计数缓存在 Redis Cluster 中，附件通过 CDN 加签名 URL 提供。
- 千万封邮件级别的大邮箱在 SQL 中没有特殊问题：有序索引上的范围扫描不受总量影响。

## 9. P0.4 邮箱状态与未读数

已读和未读、星标、增删标签、归档和删除，都必须在手机和浏览器同时操作时正确工作。未读数必须准确，“全部标记为已读”和“清空垃圾箱”这样的批量操作也不能拖垮分片。

每个操作都是一个单用户本地事务。条件更新和增量意图（增加或去掉某个标签）让操作幂等，并在并发下保持正确。计数器在同一个事务中修改。每个事务都推进 `modseq`，并追加到 `mailbox_changes`。批量操作变成异步的分块任务。

### 流程

标记已读：

```sql
BEGIN;
-- 固定第一步先锁 mailboxes 行。
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;

UPDATE messages SET is_read = 1, modseq = :modseq
 WHERE user_id = :u AND message_id = :m AND is_read = 0;
-- 影响 0 行：本来就是已读 → ROLLBACK，返回当前 modseq
-- （幂等，也不会浪费 modseq）

UPDATE message_labels SET is_read = 1 WHERE user_id = :u AND message_id = :m;   -- idx_msg
UPDATE labels SET unread_count = unread_count - 1
 WHERE user_id = :u
   AND label_id IN (SELECT label_id FROM message_labels
                     WHERE user_id = :u AND message_id = :m);
INSERT INTO mailbox_changes VALUES (:u, :modseq, :m, 'FLAGS', '{"is_read":true}', NOW());
COMMIT;
```

归档，即把邮件移出 Inbox：

```sql
BEGIN;
UPDATE mailboxes SET modseq = LAST_INSERT_ID(modseq + 1) WHERE user_id = :u;
DELETE FROM message_labels
 WHERE user_id = :u AND label_id = 1 AND internal_date = :d AND message_id = :m;
-- 只有恰好删除了 1 行，才调整计数器（幂等）
UPDATE labels SET total_count = total_count - 1, unread_count = unread_count - :was_unread
 WHERE user_id = :u AND label_id = 1;
INSERT INTO mailbox_changes VALUES (:u, :modseq, :m, 'LABELS', '{"removed":[1]}', NOW());
COMMIT;
```

删除会加上 TRASH 标签，去掉其他标签（原标签记录在 payload 中，便于恢复），并设置 `trashed_at`。每个分片上的清除任务扫描 `idx_trash`，找出超过 30 天的邮件，删除对应的行，扣减 `used_bytes`，写入 `REMOVED` 变更。下游消费者随后删除搜索文档和 `blob_refs` 中的引用。

### 面试官容易挖的坑

- **两台设备同时操作。** 手机把一封邮件标为已读，浏览器同时把它移到另一个文件夹。两个事务都先锁 `mailboxes` 行，因此串行执行，两个修改都会生效（已读且已移动），而不是后写覆盖先写。关键在于 API 表达的是增量意图（`add_labels`、`remove_labels`、`is_read`），而不是“把标签设置为 [...]”。整体覆盖会丢失更新。
- **死锁。** 如果同一用户的多个事务以不同顺序锁 `messages` 和 `labels` 中的行，就会死锁。每个事务第一步都先锁 `mailboxes` 行，这让同一用户的所有写入串行化，从根本上排除了死锁。
- **离线设备回放旧操作。** 手机离线时把邮件标为未读，上线后才提交，而浏览器已经永久删除了这封邮件。条件更新影响 0 行，或发现 `state = PURGED`，于是 API 返回 `404` 或空操作，客户端随后通过增量同步拿到最新状态。
- **未读数漂移。** 每一次计数变化都由实际影响的行数驱动，只有状态真的改变时计数才会变化。另外还有低频的按用户校验：抽样核对，或在计数变成负数时触发重算。
- **批量操作不能用一个大事务。** “全部标记为已读”可能涉及 20 万封邮件。一个大事务会长时间持有 `mailboxes` 锁，产生巨大的 undo log，并造成复制延迟。正确的做法是创建一个邮箱任务，按 `(internal_date, message_id)` 游标每 500 行一个事务分块推进。UI 先乐观更新，最后一块完成后用一次重算校正计数器。
- **“计数器和数据在同一个事务里，会不会成为热点？”** 只会在同一个用户内串行。普通用户每秒最多只有几次写入。每秒收到几百封邮件的大邮箱，用 P0.2 中的 micro-batch 解决。

### 失败模式

<div class="table-scroll" role="region" aria-label="邮箱状态失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| 事务已提交但响应丢失，客户端重试 | 重复请求 | 条件更新影响 0 行，幂等地返回当前状态 |
| 分片 failover | 写入短暂失败 | 半同步复制：提交前至少一个副本收到 binlog，已确认的写入不会丢失。failover 期间 API 返回 `503`，客户端退避重试。 |
| 批量任务中途崩溃 | 部分完成 | 任务记录游标位置，从断点续做。每一块都是幂等的。 |
| CDC 延迟 | 搜索和推送变慢 | 不影响正确性。监控 CDC 延迟并告警。 |

</div>

### 扩展

- 状态修改峰值约每秒 580K，分摊到数千个分片后，单分片很低。
- 分片过大或用户过热时，迁移该用户：设置 `migrating`，复制快照，按 `modseq` 追增量，短暂冻结写入（小于一秒），切换 `user_directory`，完成。`modseq` 让追增量变得非常简单，这是目录式分片相对 hash 分片的一大优势。

## 10. P1.1 搜索

用户按发件人、主题、正文、附件名和时间搜索自己的邮件。SQL 分片并不是为全文检索设计的。

Elasticsearch 或 OpenSearch 作为独立的搜索层。文档按 `user_id` 路由，一个用户的文档都在同一个 shard 上，每次查询只命中一个 shard。索引由 `mailbox-events` 异步驱动，以 `modseq` 作为外部版本号，保证乱序和重放都是安全的。Elasticsearch 只返回候选 `message_id`，最终结果回到 Mailbox DB 过滤。

<figure>
  <div role="region" aria-label="多设备状态同步与外部版本号搜索索引" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/sync-and-search-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/email-system/sync-and-search-zh.svg" width="1000" height="900" loading="lazy" decoding="async" style="min-width: 760px;" alt="手机把一封邮件标为已读，同时笔记本把它归档。两个事务都先锁 mailboxes 行，因此按 modseq 88124 和 88125 串行提交，两个修改都生效。CDC 把变更发布到按 user_id 分区的 mailbox-events。Push Fanout 通过 Push Gateway 发送 mailbox_changed 提示，每台设备从自己上次的 modseq 拉取变更。Indexer 以 version 等于 modseq、version_type 为 external 写入 Elasticsearch，所以版本为 88120 的重放旧事件会被拒绝。搜索结果回到 Mailbox DB 按 state ACTIVE 过滤。" /></a>
  </div>
  <figcaption>图 4. 同一个按用户递增的 <code>modseq</code> 为并发的设备写入排序，告诉客户端该拉取什么，也为搜索文档定版本。推送只携带提示，数据库始终是同步和搜索结果的唯一事实来源。</figcaption>
</figure>

### 建索引

Indexer 消费按 `user_id` 分区的 `mailbox-events`，所以每个用户的事件都按顺序到达。

- `ADDED`：读取 `messages` 行和正文 Blob，构造文档，以 `version = modseq`、`version_type = external` 写入。
- `LABELS`：对 `labels` 字段做部分更新，同样带版本号。
- `FLAGS`（已读、星标）：跳过，这些字段不进索引。
- `REMOVED`：按版本号删除文档。

### 查询

```jsonc
GET mail-idx-0421/_search?routing=12345
{
  "query": { "bool": {
    "filter":   [ { "term": { "user_id": 12345 } },
                  { "term": { "from": "bob@x.com" } },
                  { "range": { "internal_date": { "gte": 1735689600000 } } } ],
    "must":     [ { "multi_match": { "query": "invoice",
                    "fields": ["subject^3", "body", "attachment_names"] } } ],
    "must_not": [ { "terms": { "labels": [4, 5] } } ]
  } },
  "sort": [ { "internal_date": "desc" }, { "message_id": "desc" } ],
  "search_after": [ ...上一页的游标... ],
  "size": 60,
  "_source": false
}
```

随后在 Mailbox DB 中取出候选 `message_id` 并过滤：

```sql
SELECT message_id, thread_id, from_name, subject, snippet, internal_date, is_read
  FROM messages
 WHERE user_id = :u AND message_id IN (:ids) AND state = 'ACTIVE';
```

对于 `is:unread`，在这一步按 `is_read` 过滤。Elasticsearch 多取一些（取 60 条返回 50 条），如果过滤后不够，就再取一轮，最多三轮。

### 面试官容易挖的坑

- **乱序和重放。** 一封邮件的 `LABELS` 事件可能先于一次重放的 `ADDED` 被处理。以 `modseq` 作为外部版本号，Elasticsearch 只接受更大的版本，旧事件会被自动丢弃。
- **删除后“复活”，很少有人知道。** Elasticsearch 删除文档后，版本号墓碑只保留 `index.gc_deletes` 这么久，默认 60 秒。之后再重放一个旧的 `ADDED`，文档就会被重新创建。防线是查询结果回表时的 `state = 'ACTIVE'` 过滤，已删除的邮件永远不会被返回，再加上定期对账清理这类脏文档。
- **已删除的邮件绝不能被搜到。** 这是隐私问题，不只是体验问题。回表过滤保证即使索引滞后，也不会返回已删除的邮件。
- **为什么已读和星标不进索引？** Elasticsearch 的文档不可变，更新等于删除后重新索引整篇文档。状态修改峰值每秒 580K，如果都进索引，索引写入量会翻倍。标签变化（归档、删除）也很频繁，但 `in:inbox`、“排除 Trash 和 Spam”这类过滤必须在 Elasticsearch 中完成，所以标签字段保留在文档中。
- **为什么不在写数据库时同步双写 Elasticsearch？** Elasticsearch 变慢或故障会拖垮收信和发信，两次写入还可能部分成功。搜索是增强功能，应该是可重放的异步投影。
- **大用户的胖 shard。** 一个有千万封邮件的用户会让某个 shard 远大于其他 shard。`routing_partition_size` 可以把一个 routing key 分散到多个 shard 上。
- **索引成本。** 每年 29 PB：正文只索引前 100 KB 纯文本，Spam 不建索引，一年以上不活跃用户的索引转入 frozen tier（基于对象存储的 searchable snapshot）。他们的第一次搜索会慢一些，但成本大幅下降。

### 失败模式

<div class="table-scroll" role="region" aria-label="搜索失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| Elasticsearch 集群故障 | 搜索不可用 | 返回 `503` 并提示“搜索暂时不可用”。收信、发信和浏览不受影响。 |
| Indexer 积压 | 新邮件搜不到 | 监控 consumer lag，扩容，超过 SLO 时告警 |
| 索引丢失或损坏 | 部分邮件永久搜不到 | 按用户从数据库和 Blob 重建。每天抽样比较数据库和索引的文档数，发现差异就重建该用户。 |

</div>

### 扩展

- 索引写入峰值超过每秒 1M 篇文档。拆分到几十个 Elasticsearch 集群，用户到集群的映射放在目录中，使用 bulk API，并把 `refresh_interval` 设为 5 秒，在新鲜度和吞吐之间取得平衡。
- 查询峰值只有 30K QPS，而且每次只命中一个 shard，不是瓶颈。真正的瓶颈是索引的存储和写入成本。

## 11. P1.2 反垃圾与反病毒

互联网上的大部分 SMTP 流量都是垃圾邮件。目标是尽可能早地把它拦住，同时把误判正常邮件的代价降到最低。在出站方向，目标是防止被盗账号群发，拖累服务上所有发件人的信誉。

防线分为三层：

- **连接层，在 SMTP 会话内，可以用 `5xx` 拒收。** IP 信誉、RBL、按 IP 限速、反向 DNS，以及 SPF、DKIM、DMARC。这一层成本最低，能挡掉大部分流量。
- **内容层，在 `250` 之后的 Parser 中。** 基于内容、URL、发件人信誉、认证结果和该用户自身历史的 ML 分类器，加上在沙箱中运行的多引擎病毒扫描。判定结果只能是“放进 Spam”或“隔离”，不允许退信。
- **用户层。** 用户的过滤规则和联系人白名单。“举报垃圾”和“不是垃圾”的反馈通过 `mailbox-events` 进入反馈管线，用于更新模型和发件人信誉。

出站保护包括按用户限速、新账号更低的额度、出站内容打分、异常检测（发送量突增、退信率过高）后自动冻结账号，以及为可疑流量使用单独的 IP 池。

入站路径依次是：连接检查，`RCPT` 校验，`DATA` 阶段的认证校验，持久化后回复 `250`，然后是 Parser 的病毒扫描和分类器打分，再由 Mailbox Writer 结合用户规则决定 INBOX 还是 SPAM，最后用户反馈进入反馈管线。

### 坑

- **两类错误的代价不同。** 把重要邮件误判为垃圾，比漏掉一封垃圾邮件严重得多。所以 ML 分数永远不会导致静默丢弃。最坏的情况是邮件进入 Spam，用户仍然可以找回。
- **只扫描一次。** 每封唯一邮件扫描一次，而不是每个收件人扫描一次。按附件的 `sha256` 缓存判定结果，同一个附件再次出现时直接复用。
- **压缩炸弹。** 限制解压后的大小、嵌套深度和文件数量。

### 失败模式与扩展

不同组件的失败策略不同。分类器故障时 fail-open：照常投递到 Inbox，标记为“未扫描”，恢复后重新扫描，必要时再移到 Spam，因为延迟正常邮件的代价更大。病毒扫描故障时对附件 fail-closed：正文照常投递，但在扫描通过之前阻止附件下载，因为放过病毒的代价更大。

扫描量跟随唯一邮件数量，峰值约每秒 350K。分类器是独立的推理集群，按 CPU 或 GPU 扩展。由于连接层过滤把大部分垃圾邮件完全挡在门外，后面每一个环节的负载都大幅降低。

## 12. P1.3 实时推送与多设备同步

新邮件应该实时出现，一台设备上的操作应该同步到其他设备，而推送消息可能会丢失。

推送只是一个提示（tickle），不携带数据。数据库是唯一的事实来源。客户端收到提示，或者重新连接后，拉取自己上次见到的 `modseq` 之后的增量。推送丢失只意味着用户晚一点看到变化，永远不会出现不一致的状态。图 4 的同步部分展示了这个循环。

### 流程

1. 事务提交，CDC 发布到 `mailbox-events`，Push Fanout 消费它。
2. Push Fanout 在 Redis 中查找 `conn:{user_id}`，找到对应的 Gateway 节点，通过 WebSocket 推送 `{"type":"mailbox_changed","modseq":N}`。
3. 对于没有连接的移动设备，只为 Inbox 中的新邮件发送 APNs 或 FCM 通知，并做合并和限速。
4. 客户端拉取增量：

```sql
SELECT modseq, message_id, change_type, payload
  FROM mailbox_changes
 WHERE user_id = :u AND modseq > :since
 ORDER BY modseq
 LIMIT 500;
```

5. 如果 `:since` 早于 30 天的保留窗口，API 返回 `410`，客户端全量重新同步：标签加上各文件夹的首页。

### 坑

- **推送丢了怎么办？** 推送不需要可靠。客户端每 60 秒兜底拉取一次，每次重连时也拉取。正确性完全由 `modseq` 增量同步保证。
- **通知合并。** 一次批量操作可能产生上千条变更。对同一用户每秒最多推送一次提示。
- **为什么不直接把新邮件内容推给客户端？** 那样推送就必须可靠、有序、不重复，复杂度会转移到推送链路上。多设备、离线和重连都会造成状态分叉。
- **连接注册表中的过期条目。** Gateway 节点通过心跳续期 TTL，节点宕机后，它的条目会自然过期。
- **重连风暴。** Gateway 发布或宕机时，大量客户端会同时重连并拉取增量。客户端重连要加入随机抖动，发布时逐步排空连接。

### 失败模式与扩展

- Gateway 节点宕机时，其上的连接断开，客户端重连到其他节点并拉取增量，不会丢失任何数据。
- Redis 注册表故障时，推送暂时失效，客户端降级为轮询。
- 峰值约 1.5 亿并发连接，每个节点承载 20 万连接，需要约 750 个 Gateway 节点。推送事件峰值约每秒 160 万，合并后的实际推送量要少得多。

## 13. P2.1 会话视图

Mailbox Writer 投递一封邮件时，会对 `In-Reply-To` 和 `References` 中的每个 Message-ID 计算 hash，在用户范围内查询 `thread_refs`。找到就加入那个会话，找不到就新建一个会话。随后把这封邮件自己的 Message-ID，以及它 `References` 中的所有 Message-ID 都写入 `thread_refs`。为了避免把不相关的回复并进来，还要求规范化后的主题（去掉 `Re:` 和 `Fwd:`）相近。

```sql
SELECT thread_id FROM thread_refs WHERE user_id = :u AND ref_hash IN (:ref_hashes) LIMIT 1;

-- 打开会话，走 idx_thread
SELECT * FROM messages WHERE user_id = :u AND thread_id = :t ORDER BY internal_date;
```

回复可能比原信先到。由于回复的 `References` 已经把原信的 Message-ID 写进了 `thread_refs`，原信到达时自然会并入同一个会话。这就是为什么要写入全部引用，而不只是这封邮件自己的 Message-ID。一封邮件同时引用了两个已有会话的情况很少见，选其中一个即可，事后不做合并。超过 100 封邮件的会话拆分为新会话。

这些操作全部在同一分片的同一事务中完成，所以会话视图不会带来新的失败模式或扩展问题。如果收件箱要按会话展示，可以增加一张按 `(user_id, label_id, last_date)` 排序的 `thread_labels` 表。

## 14. P2.2 撤销发送与定时发送

两者都复用 `outbound_messages.send_at`。撤销发送设置 `send_at = now + 撤销窗口`，定时发送把 `send_at` 设为用户选定的时间。撤销就是一次 CAS：

```sql
UPDATE outbound_messages SET status = 'CANCELLED'
 WHERE user_id = :u AND message_id = :m AND status = 'SCHEDULED';
-- 影响 1 行：成功，并在同一事务中把 Sent 副本移回 Drafts
-- 影响 0 行：Scheduler 已经抢先派发 → 409 ALREADY_SENT
```

UI 上显示的撤销窗口应该比服务端的 `send_at` 略短，留出缓冲。时间以数据库时钟为准。几个月后的定时发送留在数据库中，永远不放进 Kafka，因为 Kafka 没有延迟消息，也不会保留那么久的数据。

Scheduler 宕机时，备节点接管后邮件只是稍晚发出。多个 Scheduler 实例同时运行也是安全的，因为 CAS 保证每封邮件只派发一次。`idx_due` 的扫描量很小，永远不会成为瓶颈。

## 15. 可靠性与灾难恢复

<figure>
  <div role="region" aria-label="多可用区与多 region 可靠性及过载保护" tabindex="0" style="overflow-x: auto;">
    <a href="/images/system-design/email-system/reliability-zh.svg" title="打开完整尺寸的图"><img src="/images/system-design/email-system/reliability-zh.svg" width="1000" height="880" loading="lazy" decoding="async" style="min-width: 760px;" alt="每个 region 部署三个可用区。邮箱分片一主两从并半同步复制，Kafka 使用三副本和 min.insync.replicas 2，Blob 跨可用区纠删码存储。MX 记录指向多个 region。到达非 home region 的邮件先在当地持久化再回 250 OK，然后通过跨 region 的 inbound topic 转发。Home region 故障时，提升异步 DR 副本，RPO 为几秒，丢失的投递从 Kafka 和 7 天 spool 重放。过载时 SMTP Inbound 返回 451 让发件方缓冲，优先级从交互式 API、普通投递、批量投递到重建索引依次降低。" /></a>
  </div>
  <figcaption>图 5. 可用区故障不会丢失任何已确认的数据。Region 故障可能丢失几秒内的状态修改，但不会丢失已接收的邮件，因为 spool 和 Kafka 事件可以幂等重放。过载时，SMTP 自带的重试变成了背压。</figcaption>
</figure>

### 多可用区

- 一个邮箱分片在三个 AZ 中一主两从，半同步复制：提交前至少一个副本收到 binlog。
- Kafka 跨 AZ 部署，副本数为 3，`min.insync.replicas = 2`。
- Blob 的纠删码条带分布在多个 AZ 上。

### Region 故障

- 每个用户有一个 home region，MX 记录指向多个 region。
- 当邮件到达的 region 不是收件人的 home region 时，该 region 先在本地持久化（spool 加本地 Kafka），回复 `250`，再通过跨 region 复制的 `inbound` topic 转发到 home region。
- 如果 home region 整体故障，就把异步复制的 DR 副本提升为主库（RPO 约几秒）。这几秒内丢失的投递，从 `inbound` 和 `delivery` 事件以及 7 天的 spool 重放补回，`dedupe_key` 保证重放幂等。这几秒内的状态修改，例如标记已读，可能会丢失。这是明确接受的取舍。

### 过载保护

- **入站背压。** 当 `delivery` 积压超过阈值时，SMTP Inbound 对新连接回复 `451`。互联网上的发件服务器会替我们缓冲并稍后重试，这就是 SMTP 天然的背压机制。
- **优先级。** 交互式 API 高于普通邮件投递，高于批量邮件投递，高于重建索引。过载时，搜索和批量投递最先降级。

### 删除与隐私

- 永久删除或注销账号时，删除分片中的行，发出 `REMOVED` 事件，并删除搜索文档和 `blob_refs` 中的条目。一个 blob 只有在 7 天宽限期内都没有任何引用时，才会被真正删除。宽限期用于消除这样的竞态：刚检查完没有引用，恰好有一封新投递开始引用这个 blob。
- 备份通过按用户的数据密钥处理，元数据用该密钥加密。注销账号时销毁密钥（crypto-shredding），备份中的数据随之无法读取。共享附件使用由内容派生密钥的收敛加密（convergent encryption），因为按用户的密钥会让跨用户去重无法进行。

## 16. 瓶颈分析

<div class="table-scroll" role="region" aria-label="瓶颈分析" tabindex="0">

| 组件 | 是否瓶颈 | 原因 | 对策 |
| --- | --- | --- | --- |
| Blob 存储 | 是，第一大成本 | 每年约 650 PB 物理存储 | 内容寻址去重、纠删码、一年后转冷存储 |
| 搜索索引 | 是，第二大成本 | 每个收件人一份文档，比元数据还大 | 只索引正文前 100 KB、不索引 Spam、frozen tier |
| Mailbox DB | 存储容量是，QPS 不是 | 每年 15 PB 逻辑数据 | MyRocks 压缩、目录式分片、按用户迁移 |
| Mailbox Writer | 突发时是 | 大型订阅邮件的扇出 | 优先级 topic 和 micro-batch |
| SMTP Outbound | 受对端限制 | 大域名的限速和信誉 | 按域名拆子分区、全局令牌桶、IP 池隔离 |
| Push Gateway | 否，线性扩展 | 内存随连接数增长 | 水平扩展和推送合并 |
| Kafka | 否 | 只传引用，峰值约 3.6 GB/s | 按 region 和 cell 拆分集群 |
| 地址目录 | 读热点 | 每次 `RCPT TO` 都要查询 | 全局只读副本加 Redis |

</div>

## 17. 设计如何演进

本设计是对同一道题早期版本的修订。最大的变化，是把邮箱从反范式的 NoSQL 表改为按 `user_id` 分片的 SQL。

<div class="table-scroll" role="region" aria-label="设计修订" tabindex="0">

| 早期设计 | 本设计 | 理由 |
| --- | --- | --- |
| 多张反范式 NoSQL 表，已读和未读分成两张表，跨表一致性依靠 outbox 和 projector | 按 `user_id` 分片的 SQL，单用户本地事务，`message_labels.is_read` 冗余并进入索引 | 邮箱操作天然是多行原子的，计数准确，没有墓碑问题，而且瓶颈是存储而不是写 QPS，Cassandra 的主要优势用不上 |
| 发信时 Web Server 同步做反垃圾和反病毒扫描 | 附件在上传时扫描，出站打分放在异步的 Dispatcher 中 | API 延迟保持稳定，不受扫描服务健康状况影响 |
| 投递成功后才写 Sent | 请求时就写 Sent，投递状态单独记录 | Sent 立即可见，撤销发送和定时发送顺理成章 |
| 入站队列“必须是持久的” | Blob 和 Kafka（`acks=all`）都成功后才回 `250`。原始 MIME 使用 claim-check，从不进入 Kafka。失败时回 `451`。 | 在协议层面定义了持久化边界，并说明两次写入之间的部分失败为什么是安全的 |
| 写库后直接用 RPC 推送内容 | 只推送 `modseq` 提示，由客户端拉取增量 | 推送丢失不影响正确性，多设备自然收敛 |
| Elasticsearch 异步索引加回表 | 增加 `modseq` 外部版本号，处理 `gc_deletes` 复活问题，已读标记不进索引，`routing = user_id` | 解决乱序和重放，控制索引写放大，每次查询只打一个 shard |
| 附件放在对象存储中 | 内容寻址去重、`blob_refs` 引用集合和宽限期回收 | 订阅邮件和常见附件节省大量存储，同时保证删除正确 |
| 热点用户通过在分区键中加 bucket 处理 | SQL 有序索引没有宽分区的限制。热点用户只会让自己的写入串行化，用 micro-batch 处理；分片过大则通过迁移用户解决。 | 问题的本质变了，对策也随之改变 |

</div>

## 18. Staff 与 Principal 常见追问

<div class="table-scroll" role="region" aria-label="面试官追问" tabindex="0">

| 问题 | 回答 |
| --- | --- |
| 为什么不用 Cassandra？ | 每个请求都限定在单个用户内，SQL 的跨分片弱点永远不会被触发。邮箱操作需要多行原子和精确计数。瓶颈是存储密度，而 MyRocks 已经提供了 LSM 级别的压缩。Cassandra 在 Inbox 上还有墓碑问题。 |
| 能保证 exactly-once 投递吗？ | 对外不能，因为 SMTP 是 at-least-once。稳定的 Message-ID 让对端可以去重。在系统内部，幂等键、`dedupe_key` 和 CAS 状态机实现了 exactly-once 的效果。 |
| 什么时候回复 `250 OK`？ | 原始邮件已写入对象存储，并且 Kafka 以 `acks=all` 确认了事件之后。任何失败都回复 `451`。 |
| 未读数如何保证准确？ | 计数器和状态在同一个本地事务中修改，并且只在条件更新真的改变了行时才变化。低频对账作为兜底。 |
| 搜索为什么是最终一致的？已删除的邮件会被搜到吗？ | 索引是异步投影，Elasticsearch 故障不能影响邮件收发。所有结果都会回到数据库按 `state = 'ACTIVE'` 过滤，所以已删除的邮件永远不会被返回。 |
| 推送丢了怎么办？ | 推送只是提示。客户端按 `modseq` 拉取增量，并定期轮询兜底。 |
| 一封信发给 500 万个站内用户？ | 正文和附件只存一份，扇出走低优先级的 `delivery` topic，Writer 做 micro-batch。 |
| `gmail.com` 这样的热点收件域名？ | 按域名加收件人 hash 拆分子分区，并用全局令牌桶遵守对端的限速。 |
| 如何重新分片？ | 目录式分片逐个迁移用户：快照、按 `modseq` 追增量、短暂冻结、切换目录。 |
| 去重后的附件如何安全删除？ | `blob_refs` 存的是引用集合而不是计数器，所以操作是幂等的，blob 只有在 7 天都没有引用后才删除。 |
| Region 故障会丢信吗？ | 已回复 `250` 的邮件永远不会丢失。spool 和 Kafka 事件都还在，提升 DR 副本后重放，`dedupe_key` 保证幂等。几秒内的状态修改可能丢失。 |
| 如何防止被盗账号群发？ | 按用户限速、新账号额度、出站打分、异常检测后自动冻结，以及为可疑流量使用独立的 IP 池。 |
| 同一用户的写入串行化会不会太慢？ | 普通用户每秒最多几次写入。大邮箱做 micro-batch，必要时把用户迁移到负载更低的分片。 |

</div>

邮件系统的难点在三个地方，没有一个在功能清单上。第一，是在和不受控制的互联网打交道时既不丢信也不重复：入站在 Blob 和 Kafka 写入都持久化之后才回复 `250`，Message-ID、`dedupe_key` 和幂等键在整条链路上去重，对外投递接受 at-least-once。第二，邮箱是天然的一致性单元：按 `user_id` 分片的 SQL 用单用户本地事务保证状态和未读数正确，一个单调递增的 `modseq` 同时驱动缓存校验、多设备增量同步、搜索版本号和用户迁移。第三，是 EB 级存储的成本：大对象进入内容寻址的对象存储，元数据用 MyRocks 压缩，搜索按用户路由并分层。搜索、推送和反垃圾都是从变更日志异步投影出来的，可以重放、可以降级，它们出故障时永远不会阻止邮件被接收、发送或阅读。
