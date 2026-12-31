---
title: "电商平台的商品管理系统设计"
description: "用条件写入、隔离的批量导入和权威状态校验管理 1 亿个商品，即使搜索索引有延迟，下架商品也无法继续成交。"
lang: zh-CN
draft: false
---

同一家店的两位运营人员同时打开一个商品。一位改了标题，另一位改了颜色。后来，卖家将商品下架，但搜索结果仍显示它在售。前一种情况需要在写入时检查版本，后一种情况需要在接受购买前核验权威状态。

这是一套电商平台商品目录的参考设计。Item 是类似 SKU 的可售条目，负责标题、描述、类目、属性、媒体引用、卖家和生命周期状态。库存数量、价格计算、订单和推荐由其他服务负责，通过 `item_id` 关联。本设计与任何特定公司的内部实现无关。

## 业务边界与需求

| 优先级 | 能力 | 要求 |
| --- | --- | --- |
| P0 | 创建与校验 | 核验卖家权限、类目是否存在、必填属性及其类型，以及标题和描述是否合法。笔记本电脑可以有 `brand`、`cpu` 和 `ram`。鞋可以有 `size`、`color` 和 `material`。 |
| P0 | 获取与列表 | 按 `item_id` 获取商品。列出已认证卖家的商品，按更新时间倒序，支持状态和类目过滤及 cursor 分页。 |
| P0 | 更新与状态转换 | 用乐观并发控制（OCC）防止更新丢失。支持 `DRAFT → ACTIVE → INACTIVE → ACTIVE`，任何未删除状态都可以删除。只有服务端命令可以更改状态。 |
| P1 | 批量导入、变更发布与审计 | 异步批量创建或更新。发布 `ItemCreated`、`ItemUpdated`、`ItemActivated`、`ItemDeactivated` 和 `ItemDeleted`。保留不可变的审计和版本历史。 |
| P2 | 搜索、恢复与媒体引用 | 用 OpenSearch 提供卖家后台全文搜索。将旧内容恢复为新版本。目录只存 `media_id`、URI 和元数据。即使一个 Item 有 10 张图片和 1 个视频，媒体二进制也放在对象存储中。 |
| P3 | 范围之外 | 库存、定价、推荐、评价与评分、促销、订单、本地化、重复商品检测和机器学习审核。激活时可以检查外部审核结果。 |

| 维度 | 目标或约束 |
| --- | --- |
| 可用性 | 读 99.99%。写 99.9%+。 |
| 延迟 | GET 有缓存时 p99 低于 100 ms，无缓存时低于 200 ms。PATCH p99 低于 300 ms。搜索 p99 低于 500 ms。 |
| 持久性 | 跨可用区复制、定期备份并支持时间点恢复（PITR）。 |
| 一致性 | 主数据库保证单 Item 强一致，并发写由条件写入控制。缓存、搜索和下游消费者异步收敛。审计记录最终持久化。 |
| 规模 | 支持 100M+ 个 Item，读峰值 250K QPS，Item 变更峰值 5K QPS。批量导入可能出现更高的突发流量。 |
| 安全与重试 | 认证调用者，执行租户隔离和权限检查，限制请求速率与大小，校验请求内容并记录操作者。卖家 A 无法修改卖家 B 的商品。创建和批量导入必须幂等。 |

## 容量估算

| 负载 | 估算 | 设计影响 |
| --- | --- | --- |
| 存储 | 100M 个活跃 Item × 约 4 KB ≈ 400 GB 原始数据。核心字段约 1 KB，属性约 2 KB，媒体引用约 0.5 KB，元数据约 0.5 KB。加上副本、索引和数据库开销，总计约 1 至 1.5 TB。 | 当前 Item 记录之外存放媒体二进制和历史版本。 |
| 读 | 平均 50K QPS，峰值 250K。单 Item GET 占 80%，卖家列表占 15%，管理请求占 5%。假设 Redis 有效命中率为 85%，平均数据库读量约为 50K × 15% ≈ 7.5K 次/秒。 | 容量规划时单独估算卖家索引读。列表绕过缓存或需要扇出查多个桶时，数据库负载可能高于此估算。 |
| 写 | 每日 15M 次变更 ÷ 86,400 ≈ 平均 174 次写入/秒。批量导入可突增到 5K 至 20K 次写入/秒。 | 按突发流量配置队列和准入控制，并给在线写入保留容量。 |
| 事件 | 每秒 5K 次变更 × 每条事件约 1 至 2 KB ≈ Kafka 每秒接入 5 至 10 MB。 | 此处按紧凑的事件信封估算。完整的前后镜像、复制和批量突发需要另行计算。 |

<figure>
  <a href="/images/system-design/item-management-system/capacity-zh.svg"><img src="/images/system-design/item-management-system/capacity-zh.svg" width="400" height="494" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="目录存储量、平均与峰值读流量、缓存后的数据库读取量、批量突发写入量和 Kafka 吞吐。" /></a>
  <figcaption>容量估算。批量写入的突发量和缓存未命中的流量分别决定不同链路的容量。</figcaption>
</figure>

## 整体架构

API Gateway 认证卖家和内部调用方，转发请求，并限制请求大小和速率。无状态的 Item Service 检查操作权限、校验请求，执行生命周期规则与乐观锁，并处理幂等。读取采用 cache-aside Redis，变更提交到作为权威数据源的主 Item DB。

变更数据捕获（CDC）读取已提交的变更并发布到 Kafka。Search Indexer 更新用于搜索的 OpenSearch，Audit Writer 将记录追加到对象存储或长期历史存储。Kafka 也向推荐、广告、库存、定价、Catalog Serving 和分析系统传递变更。卖家先把批量文件上传到对象存储，再提交任务。队列把任务交给独立的 worker 池，复用在线服务的授权、校验、状态转换和条件写入逻辑。

<figure>
  <a href="/images/system-design/item-management-system/architecture-zh.svg"><img src="/images/system-design/item-management-system/architecture-zh.svg" width="400" height="666" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="在线请求与队列中的批量任务共用 Item 写入规则并提交到同一个 Item DB。提交后由 CDC 和 Kafka 把变更送往搜索、审计和下游消费者。" /></a>
  <figcaption>整体架构。以主 Item DB 为界，在线请求同步提交，派生视图异步更新。</figcaption>
</figure>

## 存储、索引与类目 Schema

主要访问方式是按 ID 读取、更新单个 Item，以及列出一个卖家的商品。在此规模下，DynamoDB 风格的分布式 KV 和文档数据库提供灵活的 map、单 Item 条件写入、托管分区和变更流。索引需要围绕已知的访问方式来设计，唯一性约束和多 Item 事务也比 SQL 难表达。如果规模约为 10M 个 Item 和几千 QPS，优先选择 PostgreSQL 加 JSONB。SQL 约束更简单、查询灵活，事务也更成熟。两种方案都需要良好的键分布，取舍在于由谁管理物理分片、索引迁移和批量负载。MongoDB 同样适合文档模型，尤其是团队已经在运维它的情况下。

| 记录 | 键与字段 |
| --- | --- |
| `Items` | 主键 `item_id`。字段为 `seller_id`、`external_item_id`、`category_id`、`title`、`description`、`attributes`（map）、`media_refs`、`status`、`schema_version`、`version`、`created_at`、`updated_at`、`deleted_at`。 |
| 卖家 GSI | 分区键 `seller_id`，排序键 `updated_at#item_id`。 |
| 卖家状态 GSI | 分区键 `seller_id#status`，排序键 `updated_at#item_id`。 |
| `ExternalItemMapping` | 主键 `seller_id#external_item_id`，值为 `item_id`。 |
| `CategorySchema` | `category_id`、`version` 和 `attributes`，其中每个属性有类型和必填标记。 |

```json
{
  "item_id": "ITEM123",
  "seller_id": "SELLER100",
  "external_item_id": "SKU-ABC-123",
  "category_id": "LAPTOP",
  "title": "MacBook Pro 14",
  "description": "...",
  "attributes": { "brand": "Apple", "cpu": "M4", "memoryGB": 16 },
  "media_refs": ["MEDIA1", "MEDIA2"],
  "status": "ACTIVE",
  "schema_version": 8,
  "version": 17,
  "updated_at": "..."
}
```

```json
{
  "category_id": "LAPTOP",
  "version": 8,
  "attributes": {
    "brand": { "type": "STRING", "required": true },
    "memoryGB": { "type": "INTEGER", "required": true }
  }
}
```

`TransactWrite` 写入新 Item，并在键尚不存在时创建 `ExternalItemMapping`。针对同一卖家 SKU 的两次并发创建无法同时提交。类目 Schema 数据量小、集中维护且频繁读取，可以按类目和版本缓存。当前 Item 只保存最新状态。Kafka 将变更前后镜像送入只追加的审计历史。

主分区键使用分布均匀的 `item_id`，例如随机 UUID 或按哈希分布的 UUIDv7。如果按卖家分区，像示例中拥有 10M 个 Item 的 NIKE 就会集中在一个热点键上。卖家 GSI 仍可能遇到同样的问题。对大卖家，索引键可改用 `seller_id#bucket` 和 `seller_id#status#bucket`，示例中桶号为 `hash(item_id) % 16`。并行查 `NIKE#0` 到 `NIKE#15`，归并各桶的有序结果得到前 50 条。普通卖家用一个分片即可。大卖家可以用 16 或 64 个分片，也可以通过路由目录按需调整桶数。桶越多，写入越分散，列表查询的成本也越高。

<figure>
  <a href="/images/system-design/item-management-system/data-model-zh.svg"><img src="/images/system-design/item-management-system/data-model-zh.svg" width="400" height="612" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Item 文档、卖家 GSI、条件写入的卖家 SKU 映射、缓存的类目 Schema，以及从 16 个桶归并前 50 条结果。" /></a>
  <figcaption>数据模型与卖家索引。卖家索引分桶，单 Item 查询仍走 Item 主键。</figcaption>
</figure>

## API 契约

卖家身份来自认证主体。Gateway 验证 JWT 或 OAuth 令牌，传递经过认证的角色和权限范围。审核或运营等内部调用方使用服务身份和基于角色的权限，例如 `item:read`、`item:update` 或 `item:moderate`。Item Service 对每次请求都检查操作权限和租户。请求头中的 `internal=true` 不授予任何权限。

| 操作 | 契约 |
| --- | --- |
| 创建 | `POST /v1/items`，示例请求头为 `Idempotency-Key: 1234`。初始状态为 `DRAFT`，`version=1`。`seller_id` 来自认证主体。 |
| 获取 | `GET /v1/items/{itemId}` |
| 列表 | `GET /v1/items?status=&limit=&cursor=`。例如 `status=ACTIVE` 和 `limit=50`。接口也接受可选的类目过滤条件。 |
| 更新 | `PATCH /v1/items/{itemId}`，示例请求头为 `If-Match: 17`。预期版本不匹配时返回 `409 Conflict`。 |
| 激活 | `POST /v1/items/{itemId}:activate`。采用资源式 API 时，可用 `POST /v1/items/{itemId}/activation`。 |
| 下架 | `POST /v1/items/{itemId}:deactivate` |
| 删除 | `DELETE /v1/items/{itemId}` 将 Item 标记为已删除。 |
| 提交导入 | `POST /v1/item-imports`，传入已上传的文件引用，返回 `jobId` 和 `QUEUED`。 |
| 查询导入 | `GET /v1/item-imports/{jobId}` |

下面是创建请求和响应示例。必填属性由类目 Schema 决定。

```json
{
  "externalItemId": "SKU123",
  "categoryId": "LAPTOP",
  "title": "MacBook",
  "attributes": { "brand": "Apple", "memoryGB": 16 }
}
```

```json
{ "itemId": "I123", "status": "DRAFT", "version": 1 }
```

PATCH 采用 JSON Merge Patch。传入 `attributes` 对象时合并其中指定的键。`null` 表示删除成员，结果仍须通过 Schema 校验。例如只改 `color` 会保留尺码和材质。显式 field mask 也是可行的 API 契约。服务端拒绝直接修改 `status`。

```http
PATCH /v1/items/{itemId}
If-Match: 17
Content-Type: application/merge-patch+json
```

```json
{
  "title": "New Title",
  "attributes": { "memoryGB": 32 }
}
```

## 权威读写路径

### 创建与重试

先核验卖家权限，再按 `seller_id + idempotency_key` 查找此前的结果。将幂等键与请求内容绑定，使用同一键重试时如果内容变化就拒绝。对新请求，读取类目 Schema 并校验内容。在同一事务中写入 Item、满足条件的外部 SKU 映射和幂等结果。幂等结果保留 24 小时。这样可以避免 Item 已提交、用于响应重试的结果却未保存。

SKU 冲突属于业务错误。事务遇到暂时性故障时返回可重试的 5xx，不会留下部分写入。如果提交成功但响应丢失，使用同一个幂等键重试会返回原来的 Item ID 和版本。Kafka 不可用时，Item 仍可写入。Kafka 恢复后，CDC 会补发已提交的变更。

### 精确读取与卖家列表

管理端 GET 按键查找 Item，在返回前检查 `stored seller_id == authenticated seller_id`。查询参数或请求体中的卖家 ID 不可作为授权依据。适合走缓存的请求先读 Redis，未命中时从主数据库读取并回填。需要最新版本的管理读取和决定购买资格的读取可以走 Item 强一致读。承担同类业务判断的 serving 链路也须提供等价的当前状态校验。

卖家列表查询对应的全局二级索引（GSI），按 `updated_at#item_id` 倒序读取。时间戳相同时用 Item ID 决定顺序。将 `LastEvaluatedKey` 封装进与卖家和过滤条件绑定的不透明 cursor，下次作为 `ExclusiveStartKey`。在 GSI 上按类目过滤时，可能需要读取多批结果才能填满一页。应度量其读成本，如果类目过滤成为主要访问方式，再增加按类目建键的访问路径。分桶列表要记录各桶已经消费的位置，并保留还未返回的候选项供后续页使用。`OFFSET` 的开销随页深增加，而且当前页之前插入新记录会让位置偏移。cursor 可以减少这种偏移。排序键可变且 GSI 最终一致，记录仍可能在页面之间移动。

### 乐观更新与缓存失效

两位运营人员都读到版本 10。第一位将标题改为 “Nike Shoes”，提交为版本 11。第二位带着 `If-Match: 10` 提交描述修改。数据库拒绝 `version = 10`，API 返回 `409 Conflict`。客户端重新读取权威版本，合并原本要做的编辑后再试。Item Service 用类目 Schema 校验合并后的文档，类目发生变化时也一样。一次条件写入原子地检查预期版本并递增版本。数据库已经能将这些修改串行化，引入 Redis 或 ZooKeeper 锁会增加可用性依赖，还需要处理租约过期。很多写入争用同一个 Item 时，可以限流或合并相容的更新。

Cache-aside 采用 `item:{item_id}`，TTL 为 1 至 5 分钟。数据库条件写入提交后，尽力执行 Redis `DELETE`。删除失败时可由 CDC 重试失效操作。缓存故障不会让已经提交的变更在 API 层变成失败。提前更新 Redis 会把尚未提交的值暴露给读者。

一次正在进行的读取可能在 Redis 未命中后读到版本 5。此时另一个请求提交版本 6 并删除缓存，前一个读取随后尝试回填版本 5。短 TTL 限制旧值存留的时间。要在失效消息抵达 Redis 后阻止旧值复活，可以原子地记录最低允许版本并删掉缓存值。回填时同时检查该版本下限和已有缓存版本。版本下限的保留时间要覆盖在途回填。只与当前缓存值比较，键已删除时仍有竞态。也可以采用 `item:123:v6` 这样的版本化缓存键，前提是读取方通过可信指针找到当前版本。传播有延迟或无法确认缓存新鲜度时，关键读走主数据库。

### 生命周期命令

激活时检查必填字段、类目有效性、图片引用、Item 是否已删除、卖家是否有效，并在需要时验证审核决定。写入检查 `status IN [DRAFT, INACTIVE] AND version = expectedVersion`，通过后转为 `ACTIVE`。下架按同样的版本规则转为 `INACTIVE`。`DELETED → ACTIVE` 和 `BANNED → ACTIVE` 都是卖家无权执行的转换。

下架提交后，购买资格以当前 Item 状态为准。搜索仍可能返回旧的 `ACTIVE` 候选项。在返回关键结果前，Item Serving 会检查权威状态。接受购买前，购买链路也会检查。下架的缓存失效采用高优先级，serving 缓存使用较短 TTL。陈旧索引可能暂时多给或漏掉候选项，无法据此通过购买校验。

删除对任何未删除状态执行 soft delete。设置 `status=DELETED` 和 `deleted_at`，递增 `version`。重复删除保持已删除状态。审计、法律记录和历史订单引用应保留。保留任务约在 90 天后或依照策略物理清除当前记录，前提是所需历史和引用都已妥善保存。

<figure>
  <a href="/images/system-design/item-management-system/update-lifecycle-zh.svg"><img src="/images/system-design/item-management-system/update-lifecycle-zh.svg" width="400" height="620" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="条件更新遇到版本冲突时返回 409。提交后删除缓存并限制旧版本回填。显式命令在草稿、在售、下架和已删除状态之间转换。" /></a>
  <figcaption>乐观更新、cache-aside 和生命周期命令共用同一套版本规则。</figcaption>
</figure>

## 批量导入与公平调度

卖家申请上传 URL，再把 CSV 或 JSON 文件传到对象存储。`POST /v1/item-imports` 只接收已上传文件的引用。API 验证文件归属，固定本次任务使用的文件版本，并保证同一卖家的任务创建幂等。任务先持久化再派发。派发失败时，对仍处于排队状态的任务进行对账和补发。worker 从队列认领任务，流式读取文件。若把 100 万行放进一个 HTTP 请求体，处理就和请求生命周期绑定在一起。导入或更新 500K 行时循环同步调用 `POST /v1/items`，则会把批量流量挤进在线链路。

```json
{ "jobId": "JOB123", "status": "QUEUED" }
```

| `BulkJob` 字段 | 值 |
| --- | --- |
| 标识与输入 | `job_id`、`seller_id`、`file_uri` |
| 状态 | `QUEUED`、`RUNNING`、`COMPLETED`、`PARTIAL_FAILED`、`FAILED` |
| 进度 | `total_count`、`success_count`、`failure_count` |
| 时间戳 | `created_at`、`updated_at` |
| 错误报告列 | `row`、`external_item_id`、`error_code`、`reason` |

队列吸收突发流量并提供反压。worker 可以按队列深度扩容，但必须守住给批量任务划定的数据库写入预算。在线 Item API 使用独立的执行池、队列、配额和容量预算。按卖家限额或加权公平调度，可以防止一家卖家的 100M 行任务长时间挤占其他租户的处理机会。数据库限流时，采用带抖动的退避，并减少批量写入的准入量。

每一行都经过常规的 Item 授权、Schema 校验、幂等处理和条件写入。用 `job_id + row` 这样的稳定标识定位行，并在变更提交时持久化该行结果，避免 worker 重试重复写入或重复计数。进度以已持久化的行结果为准。单行原子提交，整个任务允许部分成功。一行无效时，其余 999,999 行仍可提交，卖家可以下载错误报告。`FAILED` 用于整体无法成功完成的任务，`PARTIAL_FAILED` 用于已完成且同时存在成功行和失败行的任务。

<figure>
  <a href="/images/system-design/item-management-system/bulk-zh.svg"><img src="/images/system-design/item-management-system/bulk-zh.svg" width="400" height="582" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="卖家用上传 URL 传文件，提交文件引用并查询进度。独立的 worker 在卖家配额和数据库写入预算内逐行处理。" /></a>
  <figcaption>批量导入。队列控制文件中的数据转成 Item 写入的速度。</figcaption>
</figure>

## CDC、搜索与审计

### 交付与重放

CDC 读取数据库已提交的变更流，使用 `item_id` 作为 Kafka 分区键。发布端保留同一 Item 的提交顺序，收到 Kafka 确认后才更新 checkpoint。Kafka 至少交付一次。转发重试、消费者重试或并行处理仍可能让消费者多次收到同一事件，或收到较旧的版本。物化视图只在 `event.version > stored.version` 时应用变更。删除时在 tombstone 上保留版本，防止迟到的更新复活已删除的文档。

```json
{
  "itemId": "ITEM123",
  "sellerId": "S1",
  "version": 18,
  "eventType": "ITEM_UPDATED",
  "timestamp": "..."
}
```

这层事件信封标识变更。派生视图的消费者需要足够的当前快照字段，或能够再去读取最新记录。版本 18 的颜色增量无法补齐版本 17 中丢失的变更。审计需要精确的前后镜像，以及 `item_id`、`version`、操作者、时间戳和 `request_id`。以 Item 和版本为键追加不可变记录，重试时去重。即使当前状态视图已经丢弃较旧的版本，审计仍可补存缺失的旧记录。

Kafka 宕机时，Item DB 继续接受写入。转发端保留 checkpoint，等 Kafka 恢复后追平。要规划和监控变更流的保留窗口。如果故障可能超过该窗口，应在变更流清理前保留精确的变更日志，例如在同一数据库事务中写入持久化 outbox。扫描当前状态可以修复搜索索引，但无法重建遗失的审计历史。Audit Writer 或其存储不可用时，Kafka 保留事件供重放。审计积压不阻塞卖家写入。

### 搜索与权威查询

DynamoDB 索引支持按卖家、状态和更新时间查询列表。“red Nike running shoes” 这样的查询还需要全文相关性，并组合属性、类目、状态和更新时间过滤。用 OpenSearch 执行这类查询，并限定到已认证的 `sellerId`。索引文档可以包含 `itemId`、`sellerId`、`title`、`categoryId`、`attributes`、`status` 和 `version`。从 OpenSearch 拿到候选 ID 后，通过 Item Serving 批量取数，在返回关键结果前核验租户和当前状态。

监控索引延迟。正常运行时，p99 索引延迟低于 5 秒可作为一个目标。如果数据库已经到版本 100，而 OpenSearch 只有版本 95，就跟踪这个差距，并定期与数据库快照对账。必要时重建索引，再从快照边界用 CDC 追平后续变更。OpenSearch 故障会让全文搜索降级，精确 GET 和卖家列表仍可使用。

<figure>
  <a href="/images/system-design/item-management-system/cdc-search-zh.svg"><img src="/images/system-design/item-management-system/cdc-search-zh.svg" width="400" height="612" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="已提交的变更通过 CDC 进入以 Item ID 为键的 Kafka 分区。搜索应用更高版本并返回候选 ID。Item Serving 核验当前状态，审计独立追加记录。" /></a>
  <figcaption>有序变更与搜索查询。OpenSearch 提供候选项，当前 Item 状态决定是否符合业务资格。</figcaption>
</figure>

### 恢复旧版本

当前 Item 为版本 20 时，如果要恢复版本 17，先读取历史快照，用现行的授权和校验规则应用其中可编辑的内容，再以版本 20 为条件提交版本 21。新的审计记录写入 `source_version=17`。恢复仍受显式生命周期命令约束，且消费者使用的版本水位继续递增。

## 一致性与故障恢复

| 组件 | 职责 | 保证 |
| --- | --- | --- |
| Item DB | 当前 Item 状态的权威数据源 | 强一致读取时保证单 Item 强一致。条件写入将并发更新串行化。卖家 GSI 最终一致。 |
| Redis | 读加速 | 最终一致。失效和版本下限限制旧值。 |
| OpenSearch | 发现商品 | 最终一致。关键决策需要检查当前状态。 |
| Kafka | 传播变更 | 至少交付一次，按 `item_id` 分区以保持单 Item 顺序。 |
| Audit Store | 不可变版本历史 | 最终持久化，按 Item ID 和版本重放与去重。 |

一次变更只向 Item DB 提交一次。避免同步双写 DB 与 Redis、DB 与 Kafka，或 DB 与 OpenSearch。提交后尽力让 Redis 缓存失效，漏掉的失效可以由 CDC 修复。事件发布和索引更新都跟随持久化的变更记录，写入确认无需等待下游恢复。

| 故障 | 隔离与恢复 |
| --- | --- |
| Item Service 实例宕机 | 在负载均衡器后跨可用区运行无状态实例。使用同一幂等键或同一预期版本到健康实例上重试。 |
| Redis 不可用 | 打开熔断器。按 Item 合并请求，对允许旧值的读取使用本地缓存，对回源请求限流，并在过载时拒绝部分请求。若放任峰值 250K QPS 全部打到数据库，可能引发级联故障。 |
| Item DB 限流 | 批量任务入队，对租户和机器人流量限流，扩展容量，并采用带抖动的退避。优先保护在线写入预算。 |
| Kafka 或审计消费者不可用 | 权威写入继续。对积压延迟告警，依赖恢复后从持久化的 checkpoint 重放。 |
| OpenSearch 不可用 | 降级全文搜索，保留精确 GET 和卖家列表。 |
| 消费者遇到重复或乱序事件 | 按 `item_id` 和 `version` 去重。如果派生视图已有版本 18，就忽略版本 17。审计仍检查那条旧记录是否缺失。 |

## 分片与区域写入归属

在 Kubernetes 或 ECS 上按 CPU、RPS 和延迟扩展无状态 Item Service。主数据按高基数的 `item_id` 分散，根据流量分布调整卖家索引的桶数。批量和在线链路独立扩容，避免排队导入消耗预留给在线编辑的数据库容量。

Redis Cluster 按 `hash(item_id)` 分片。读取允许短暂陈旧时，可用小型进程内缓存承接热点。从 128 至 512 个分区的范围开始评估 Kafka 容量，以 `item_id` 为键，并根据积压扩展消费者组。OpenSearch 同样按 Item ID 哈希分片。按卖家路由可以降低查询扇出，但把一个超大卖家的文档集中到单一分片可能让该分片过载。

每个 Item 或卖家有一个写入归属区域，其他区域读取副本。例如，卖家 A 可以在 `us-west-2` 写入。故障切换时先阻断旧写入方，再将写入权交给另一个区域。若采用允许多区域同时写入且由最后写入者胜出的 DynamoDB Global Tables 模式，两个区域可能各自接受 `version=10` 到 `version=11` 的转换。单写归属可在切换时维持 OCC，前提是新写入方从权威版本接手。区域副本承接允许陈旧的读取。关键读走写入归属区域或具备等价新鲜度的读取路径。

## 为什么保留当前状态

最常见的请求是读取当前 Item。以事件日志为权威数据源，会让这条路径多出事件重放、快照、事件 Schema 演进和排障成本。当前状态数据库提供按键直读和原子版本校验，派生的不可变历史则支持追溯和恢复。

实体属性值（EAV）模型可能将一个 Item 的 50 个属性拆成 50 行，让读取依赖更多索引和关联查询。核心的可搜索、可过滤字段单独定义。长尾类目属性存入 JSON 或 map 文档，按带版本的类目 Schema 校验，并将搜索所需的属性投影到索引。

可以依次用五个场景检验这套设计。先看两个编辑者使用同一版本时，是否只有一个条件写入能成功。再看批量突发能否在写入预算内排队，给在线请求留足容量。然后验证 Kafka 宕机时，每次提交是否仍留下可重放的变更。接着把大卖家的热点分散到二级索引的多个桶，单 Item 查询仍只用一个主键。最后，验证旧搜索结果或缓存值只会影响发现体验，而哪些商品可以编辑或购买仍取决于 Item 的权威状态。
