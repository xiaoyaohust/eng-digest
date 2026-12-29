---
title: "酒店预订系统设计：供应接入、可订报价与订单确认"
description: "为每天 5000 万次搜索设计酒店搜索链路，通过对账同步供应数据，并用原子库存占用和持久化供应商工作流确认预订。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/hotel-booking-system.zh-CN.png"
  alt: "酒店预订系统设计。每天 5000 万次搜索，覆盖供应接入、可订报价与订单确认。"
  width: 1200
  height: 630
---

一位旅客在西雅图找酒店，希望看到一个价格，点进去就能预订。等他选定报价，酒店官网可能已经卖掉了最后一间大床房。提交预订后还有另一种不确定性。酒店可能已经创建了订单，但预订平台没有收到响应。

这三个问题各有自己的边界。**OpenSearch 负责召回候选酒店**，派生的库存与价格读链路负责生成报价，下单时再按事务库存和供应商的结果重新核验。**库存以 RoomType 为单位归入库存池**，例如 King Room（大床房）或 Double Queen Room（双大床房）。酒店物业管理系统（PMS）通常到入住时才分配 512 号房，独栋别墅或度假屋也可以沿用同一模型，设为 `capacity = 1`。**预订通过持久化的异步工作流提供同步快路径**。供应商及时确认就返回 `201 CONFIRMED`，响应迟迟不到或结果不明确时返回 `202 PENDING`，后台继续对账。

## 需求与边界

最远可订 **365 天**，单次最多入住 **30 晚**，因此 `RoomType × StayDate` 的数据规模有上界。如果预订窗口扩到 5 年，最近 365 天继续物化为日粒度库存，更远的日期保存为供应商规则或稀疏区间，临近窗口时再展开。

酒店 PMS、Marriott 和 Hilton 等连锁酒店、渠道管理系统及第三方供应商，对各自的供给数据拥有最终解释权。平台为酒店、房型、价格、可售量和取消条款保存一份运营副本，同时负责持久化用户的预订流程与审计记录。支付是外部依赖，只在工作流的相应节点处理预授权、扣款和撤销。

同一家酒店可能同时由 Supplier A、Supplier B 和连锁酒店的直连渠道供货。这些渠道可能都在卖同一个 PMS 库存池里的房间，因此每个报价保留自己的供应商和库存视图，每笔预订绑定一家供应商。

<div class="table-scroll" role="region" aria-label="功能需求" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0 | 通过 Push API 或 Webhook、Pull API、批量文件或 SFTP 接入供给数据，统一成标准 schema。按目的地、`check_in`、`check_out`、住客和房间数搜索，支持价格、星级、设施、物业类型和距离筛选。结合酒店元数据、库存和价格，按 `Hotel -> RoomType -> Supplier -> RatePlan` 组织报价。预订依次经过搜索、报价与重新核验、下单和供应商确认。防止平台自身重复订房，幂等处理重试，并解决供应商超时。 |
| P1 | 查询 `PENDING`、`CONFIRMED`、`FAILED` 或 `CANCELLED` 订单。根据取消政策、供应商能力和退款政策，通过 `CANCEL_PENDING`、`CANCELLED` 和 `CANCEL_FAILED` 执行取消。重新核验库存、房价、税费和政策，签发带 `expires_at` 的短期报价。定期将本地订单与供应商记录对账。 |
| P2 | 多币种、本地化、通知、用 `search_after` 分页、排序与排名、酒店详情与照片、备用供应商、预订历史和后台管理工具。 |
| P3 | 超出本设计范围。点评、会员计划、推荐、机酒套餐、动态定价引擎和欺诈检测。 |

</div>

<div class="table-scroll" role="region" aria-label="非功能目标" tabindex="0">

| 需求 | 目标 |
| --- | --- |
| 搜索延迟 | p99 < 500 ms |
| 酒店详情延迟 | p99 < 300 ms |
| 预订快路径 | 通常少于 3 到 5 秒 |
| 搜索可用性 | 99.99% |
| 预订可用性 | 99.95%+ |
| 搜索一致性 | 可以接受最终一致性 |
| 预订一致性 | 强一致 |
| 库存新鲜度 | 秒级到分钟级，取决于供应商 |
| 订单持久性 | 高 |
| 幂等性 | 必需 |
| 可审计性 | 必需 |

</div>

## 容量估算

按 **1000 万日活（10M DAU）**、**每人每天搜索 5 次**计算，平台每天处理 **5000 万次搜索（50M）**，平均约 **580 QPS**，峰值 **5K 到 6K QPS**。按 **1%** 转化率计算，每天有 **50 万笔预订（500K）**，平均约 **6 QPS**，峰值 **50 到 100 QPS**。搜索承担大部分流量，预订则需要一条边界清晰的事务链路。

按 **100 万家酒店（1M）× 5 种房型 × 365 天**计算，基础规模约 **18 亿条（1.8B）房型日库存**。平均每个房型有 **2 个 RatePlan**，对应约 **36 亿条（3.6B）日价格记录**。这两个估算都假定每家酒店的每种房型只有一个供给视图。接入更多供应商时，实际行数可能成倍增加。

每天 **50 万笔预订（500K）**，一年约 **1.82 亿笔（182M）**。如果每笔含索引约 **2 KB**，原始存储量约为 **360 GB/年**，未计入副本和备份。可以通过分区和分片摊开负载。

## 整体架构

<figure>
  <a href="/images/system-design/hotel-booking-system/architecture-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/architecture-zh.svg" width="540" height="824" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="三条链路。搜索同步读取 OpenSearch 和库存价格缓存。预订先提交酒店分片事务，再通过连接器调用供应商。接入层把归一化更新写入 Kafka，异步分发给目录库、库存库和搜索索引。" /></a>
  <figcaption>搜索读取走同步链路。预订先提交库存占用再调用供应商。供给更新通过 Kafka 异步分发。</figcaption>
</figure>

**搜索服务**解析目的地、从 OpenSearch 召回候选酒店，再筛库存、算价、排序和分页。OpenSearch 索引文本、地理位置、设施、星级和物业类型。库存和价格缓存提供独立的派生读模型。

**预订服务**校验报价、保证幂等、占用库存、推进订单状态机，并通过供应商连接器处理确认和取消。分片后的预订与库存 SQL 库保存价格和库存，原子提交库存占用、订单状态以及 Outbox 事件。持久化工作流可以在网关请求返回后继续执行。

**供应接入层**使用 `MarriottAdapter`、`HiltonAdapter`、`SmallHotelWebhookAdapter` 和 `ChannelManagerAdapter` 等适配器生成 `CanonicalHotelUpdate`、`CanonicalInventoryUpdate` 和 `CanonicalRateUpdate`。事件持久发布后，下游消费者各自更新目录库、库存库、库存缓存和搜索索引。

## 标准数据模型与事务存储

目录 SQL 库保存归一化的酒店、房型和供应商映射。比如 `RoomType` 可以是 `RT100`，一类配大床、`max_guests = 3` 的 Deluxe King。PMS 中可能有六间可以互换的 Deluxe King，具体房号留到入住时分配。搜索从 OpenSearch 读取索引后的元数据。

```text
Hotel
------------------------
hotel_id PK
name
address
latitude
longitude
city_id
timezone
star_rating
property_type
status
updated_at

RoomType
------------------------
room_type_id PK
hotel_id
name
max_adults
max_children
max_guests
bed_configuration
amenities
status

SupplierHotelMapping
------------------------
supplier_id
supplier_hotel_id
hotel_id

UNIQUE(supplier_id, supplier_hotel_id)

SupplierRoomTypeMapping
------------------------
supplier_id
supplier_room_type_id
room_type_id
```

日库存归属某家酒店、某个供应商和某种房型。日价格在此基础上增加 RatePlan。比如 King Room 共有 **5** 间，Flexible（可灵活取消）**$250** 和 Non-refundable（不可退款）**$200** 共用这 **5** 间。给每个 RatePlan 各设库存计数器，页面就会错报成 **10** 间。同样，Supplier A 和 Supplier B 可能各显示 **4** 间，实际来自同一个 PMS 池。保留两个报价和各自的供应商库存，绝不能合并成 **8** 间。平台只在所选供应商的库存池内做本地占用，跨供应商的重叠最终由供应商裁决。

<figure>
  <a href="/images/system-design/hotel-booking-system/data-model-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/data-model-zh.svg" width="540" height="668" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="外部酒店 ID 被映射到同一个 CanonicalHotel 及其 RoomType。供应商 A、供应商 B 和连锁直连各自保留报价。选定供应商后，可灵活取消和不可退款的 RateDay 共用一份 RoomInventoryDay 库存。" /></a>
  <figcaption>统一酒店身份便于集中展示报价。同一供应商的多个 RatePlan 共用库存，供应商之间分别维护。</figcaption>
</figure>

`RateDay.available` 表示某个价格方案在当晚是否可售，房间数量记录在 `RoomInventoryDay`。金额用最小货币单位存为整数，例如 $219.99 对应 `price_minor = 21999`，避免浮点舍入误差。

```text
RoomInventoryDay
--------------------------------
hotel_id
supplier_id
room_type_id
stay_date

total_inventory
held_inventory
booked_inventory

supplier_version
updated_at

PK(
  hotel_id,
  supplier_id,
  room_type_id,
  stay_date
)

available =
total_inventory
- held_inventory
- booked_inventory

RateDay
--------------------------------
hotel_id
supplier_id
room_type_id
rate_plan_id
stay_date

price_minor
currency
available
cancellation_policy_id
supplier_version

PK(
  hotel_id,
  supplier_id,
  room_type_id,
  rate_plan_id,
  stay_date
)
```

订单主表绑定供应商和入住区间，订单明细记录选定的房型、RatePlan 和数量。库存占用记录标记未决订单何时需要检查。Outbox 事件与库存和订单状态一起提交，服务崩溃时也能接上下一步。

```text
Reservation
--------------------------------
reservation_id PK

user_id
hotel_id
supplier_id

check_in
check_out

status

total_price_minor
currency

supplier_confirmation_id

idempotency_key

created_at
updated_at

ReservationItem
--------------------------------
reservation_id
room_type_id
rate_plan_id
quantity

PK(reservation_id, room_type_id)

InventoryHold
--------------------------------
hold_id
reservation_id
expires_at
status

Outbox
--------------------------------
event_id
aggregate_id
event_type
payload
created_at
published_at
```

<div class="table-scroll" role="region" aria-label="存储选型" tabindex="0">

| 查询或写入场景 | 存储 | 理由 |
| --- | --- | --- |
| 酒店目录 | Postgres 或 MySQL | 关系查询和唯一约束适合供应商映射。写入 QPS 适中，用 SQL 做后台查询和故障排查更直接。 |
| 库存与预订 | 按 `hotel_id` 分片的 Postgres 或 MySQL | 一笔预订在同一分片上用一个本地 ACID 事务更新所有入住日库存，并写入 Reservation、InventoryHold 和 Outbox。 |
| 搜索 | OpenSearch | 派生索引支持全文、地理搜索、拼写容错、分面、筛选及相关性排序。 |

</div>

DynamoDB 支持计数器条件更新、高可用和水平扩展。一次预订仍然需要原子修改 N 条日库存，加上订单、占用和 Outbox，所以事务约束及排障工具比计数器吞吐更重要。Cassandra 一类存储也需要明确设计原子性边界。以这里的预订 QPS，按酒店分片的 SQL 让事务和故障恢复更直接。

## 搜索与可订报价计算

`POST /v1/hotels/search` 接收目的地、日期、入住人数和筛选条件。退房当天不占库存。10 月 10 日到 13 日共占 10 日、11 日和 12 日三晚。`stay_date` 存酒店当地的日历日期，避免 UTC 转换或夏令时切换错挪入住日。

```json
{
  "destination": {
    "type": "CITY",
    "id": "seattle"
  },
  "check_in": "2026-10-10",
  "check_out": "2026-10-13",
  "rooms": [
    {
      "adults": 2,
      "children": []
    }
  ],
  "filters": {
    "min_star_rating": 4,
    "amenities": ["POOL"],
    "max_price": 40000
  },
  "sort": "RECOMMENDED",
  "cursor": null
}
```

一次宽泛的搜索可能涉及 **500 家候选酒店 × 5 种房型 × 3 晚 × 多个 RatePlan**。峰值按 **每秒 6K 次搜索**计算，如果都在预订主库执行这些 JOIN，搜索负载会拖慢预订。给搜索设独立的读取预算，使用派生的库存和价格数据。

<figure>
  <a href="/images/system-design/hotel-booking-system/search-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/search-zh.svg" width="540" height="696" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="OpenSearch 召回约 200 到 300 家候选酒店。第一阶段查 Redis 摘要，剩约 80 家。第二阶段精算报价，排出前 20 家。候选不足时在工作预算内读取下一批，并通过 search_after 分页。" /></a>
  <figcaption>先用低成本筛选限制精算范围，再按剩余预算扩充候选。</figcaption>
</figure>

**第一阶段召回并筛选候选。** 以西雅图、**4 星及以上**、有泳池为例，OpenSearch 返回约 **200 到 300 个**候选 `hotel_id`。批量读取 Redis 中类似 `avail_summary:{hotel_id}:2026-10` 的键，保留约 **80 家**有可能可订的酒店。每月摘要用紧凑的 bitmap（如 `111111001111...`）记录可用日期，并用 `min_price` 数组记录日最低价，例如 **1 日 $199**、**2 日 $219**。酒店粒度的摘要无法确认同一供应商、房型和 RatePlan 能覆盖每一晚，所以只用它做初筛。

**第二阶段对缩小后的集合精算报价。** 从读副本、缓存或物化读模型获取这些酒店的 `RoomInventoryDay` 和 `RateDay`。按供应商、房型和 RatePlan 分组，核对每晚都有记录且库存充足，然后排出前 **20**。例如 Bellevue 的 Hilton 报价可以是大床房，**$219**，含早餐，可免费取消，由 Hilton 直连供货。

以下查询展示如何检查入住日覆盖和每日库存。返回报价前还要计算入住人数限制、各夜 RatePlan 可售标记、币种、税费和取消条款。这里的 `stay_price` 是单间房各晚价格按最小货币单位相加的结果。

```sql
SELECT
    i.hotel_id,
    i.supplier_id,
    i.room_type_id,
    r.rate_plan_id,
    SUM(r.price_minor) AS stay_price
FROM RoomInventoryDay i
JOIN RateDay r
  ON i.hotel_id = r.hotel_id
 AND i.supplier_id = r.supplier_id
 AND i.room_type_id = r.room_type_id
 AND i.stay_date = r.stay_date
WHERE
    i.hotel_id IN (...)
    AND i.stay_date >= :check_in
    AND i.stay_date < :check_out
GROUP BY
    i.hotel_id,
    i.supplier_id,
    i.room_type_id,
    r.rate_plan_id
HAVING
    COUNT(*) = :number_of_nights
    AND MIN(
        i.total_inventory
        - i.held_inventory
        - i.booked_inventory
    ) >= :rooms_requested;
```

**渐进扩召回（Progressive Widening）** 适用于供应稀少的目的地或接近售罄的周末。如果候选 **1 到 200** 只找出 **8 家**可订酒店，就继续查 **201 到 400**。凑足结果后停止，例如每页 **20 家**时已找到 **24 家**，或者查询已用完工作预算。

**游标分页**通过 OpenSearch 的 `search_after`，带上 `query_hash`、`last_sort_values` 和 `search_generation`，避免 `offset=10000` 这样的深分页。翻页时保存最后一个已消费的候选边界。如果精算排序后可订酒店超出一页容量，在游标关联的状态里保留这批有上限的溢出结果，避免推进 OpenSearch 游标时把它们跳过。酒店售罄或价格变化时，允许结果稍有重排和变动。如果业务要求候选顺序稳定，可用 OpenSearch Point in Time（PIT）固定索引视图。实时报价仍须重新核验。

## 供应接入与对账

供应商可以发送 Webhook、REST 更新、定期 Pull API 响应，或通过 SFTP 提供 CSV、XML 批量文件。适配器归一化并校验数据，再持久发布到 Kafka。独立的消费者处理 `HotelUpdated`、`InventoryUpdated`、`RateUpdated` 和 `HotelDeleted` 等事件。OpenSearch 变慢只影响索引新鲜度，接入层仍能接收供给数据。

<figure>
  <a href="/images/system-design/hotel-booking-system/ingestion-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/ingestion-zh.svg" width="540" height="670" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="推送、拉取和 SFTP 数据通过适配器归一化，按供应商和酒店分区写入 Kafka。消费者按版本和水位线判定能否写入，索引多次失败进入死信队列，并定期用权威快照和物化状态对账。" /></a>
  <figcaption>实体内有序、版本检查和权威快照分别解决不同原因造成的数据漂移。</figcaption>
</figure>

本地视图保存 `external_version`、`supplier_version` 和 `last_synced_at`。Kafka 按 `supplier_id + supplier_hotel_id` 分区，若上游的顺序语义支持，也可以细化到供应商与房型。这样只需保证被更新实体的局部顺序。版本检查与行更新原子提交，消费者需要给副作用去重时使用 `event_id`。例如 `v100` 有 **4** 间，`v102` 有 **2** 间，随后迟到的 `v101` 有 **3** 间，最终库存仍是 **2** 间。

```text
if incoming_version > current_version:
    apply
else:
    ignore
```

供应商可以在 `00:00` 发送全量快照，`00:03` 将库存从 **5 改成 4**，`00:05` 再从 **4 改成 3**。使用 `snapshot_version`、Watermark（水位线）或供应商序列号记录快照覆盖到哪里。应用快照时保留边界之后的 Delta，只有快照明确覆盖的范围内缺少记录，才视为删除。供应商更新只修改由供应商维护的字段。平台的占用和已订计数由预订流程推进，适配器要识别已反映在供应商数字里的订单，避免重复扣减。

定期比较供应商的权威快照与本地物化状态，通过同一套版本检查修复差异。即使队列表面正常，对账也能发现漏推。监控事件积压及供应商上次更新时间，超出新鲜度上限时暂停展示其报价。OpenSearch 写入失败先重试，持续失败进死信队列（DLQ），必要时从标准数据重建索引。

酒店归一化会把 “The Westin Seattle”“Westin Seattle” 和 “Westin Seattle Downtown” 等供应商记录归入一个 `CanonicalHotel`。按地址、地理位置、电话和品牌匹配，有疑义的交给人工复核。归并后的酒店统一展示报价，各供应商的库存视图仍单独维护。

## 预订与供应商超时

用户在 `10:00:00` 搜到 **$219**，最后一间房可能在 `10:02` 就已售出。因此 `POST /v1/offers/{offer_id}/quote` 要重新核验库存、价格、税费和取消条款。短期 Quote 绑定报价、价格、版本和 `expires_at`，签名防止客户端篡改。下面的响应展示报价 ID 和核心字段。响应可以直接携带签名 token，也可以通过 ID 读取服务端保存的签名报价。

```json
{
  "quote_id": "Q123",
  "expires_at": "...",
  "price": {
    "amount_minor": 69900,
    "currency": "USD"
  },
  "availability": "AVAILABLE"
}
```

客户端带上 `Idempotency-Key` 调用 `POST /v1/reservations`。同一个 key 和相同内容重试时，返回原订单及其当前状态。用 `UNIQUE(user_id, idempotency_key)` 保证唯一，相同 key 带不同请求内容时拒绝。库存按酒店分片后，需要用持久化的 key 登记表，在开启占用事务前将 key 和请求身份绑定到唯一的酒店分片及订单 ID。若第一个 worker 在开启事务前崩溃，重试可沿已登记的记录接着做。

```text
POST /v1/reservations
Idempotency-Key: abc123
{
  "quote_id": "Q123",
  "guests": [...],
  "payment_token": "..."
}
```

<figure>
  <a href="/images/system-design/hotel-booking-system/reservation-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/reservation-zh.svg" width="540" height="862" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="签名报价和幂等键进入事务 1，按日期加锁，提交库存占用、待确认订单和 Outbox。提交后才做支付预授权并调用供应商。成功时把占用转为已订，拒绝时释放并撤销预授权，超时返回 202 后按客户引用后台对账。" /></a>
  <figcaption>供应商调用和两笔本地事务分开。结果不明的订单保持待确认，直到能和供应商对账。</figcaption>
</figure>

**事务 1 在本地占用库存。** 校验 Quote，按固定顺序用 `SELECT ... FOR UPDATE` 锁定匹配的库存行。比如预订 9 月 10、11、12 日的 **2 间**房，先锁 10 日，再锁 11 日和 12 日。确认每晚都有记录且 `available >= requested`，再把 `held_inventory` 增加 N，同时写入 `Reservation(PENDING)`、`InventoryHold(expires_at = now + 5 min)` 和 `Outbox`。提交后才调用支付和供应商。固定加锁顺序避免不同 worker 以相反顺序锁同一组日期。

**在 SQL 事务外做支付预授权并调用供应商。** Worker 推进持久化流程，API 可以短暂等待结果。供应商支持时，以 `our_reservation_id` 作为 `client_reference` 和幂等键，发送前先持久记录此次尝试。若先调用供应商，两个并发 worker 都可能去订最后一间房。若执行 RPC 时一直持有 SQL 锁，供应商延迟就会占住库存行，供应商故障还会导致数据库受拖累和事务超时。

<div class="table-scroll" role="region" aria-label="供应商返回结果" tabindex="0">

| 供应商结果 | 持久化状态转换 | 响应或后续处理 |
| --- | --- | --- |
| 确认，例如 `MARRIOTT-82931` | 事务 2 原子执行 `PENDING -> CONFIRMED`，占用库存减 N，已订库存加 N，保存 `supplier_confirmation_id`，写入 `Outbox(ReservationConfirmed)`。 | 供应商确认后由持久化工作流扣款。若在快路径内提交，例如 **2 秒**内，返回 `201 CONFIRMED`。 |
| 明确拒绝，例如 `SOLD_OUT` | 事务 2 执行 `PENDING -> FAILED` 并释放占用。 | 撤销支付预授权。 |
| 超时或结果不明 | 持久化 `PENDING_SUPPLIER_CONFIRMATION` 并保留占用。 | 返回 `202 PENDING`。按 `client_reference` 向供应商查询，查清原请求的结果。 |

</div>

`POST /book` 超时时，订单可能已经创建，只是响应包丢失。查到订单后，从未决状态幂等执行确认事务。如果供应商明确报告没有成单，且其保证允许安全重试，就用同一个引用重试。一次短暂或最终一致查询返回空结果，无法证明没有成单。供应商不支持安全幂等时，通过权威记录对账或人工修复。第一次结果还不明确时释放占用或换供应商，可能造成两笔订单。

本地占用能防止平台的并发请求超卖选定的库存池。Expedia、Booking.com、酒店官网和前台仍可能争抢同一份上游库存。有专属配额时，例如独占 **10** 间，平台可以对这部分库存拥有权威。共享库存以供应商确认结果为准。

过期清理 worker 检查 `expires_at`，仅释放已过期且供应商明确没有成单的占用。遇到结果不明确的请求，先对账再释放。带条件的状态更新可以保护确认、重试和过期处理之间的竞态。用户可通过 `GET /v1/reservations/R123` 查询最终状态，或接收推送和邮件。

`POST /v1/reservations/{id}/cancel` 检查取消政策，调用 Supplier Cancel API，在供应商确认取消后释放库存，并在适用时退款。用 `CANCEL_PENDING`、`CANCELLED` 和 `CANCEL_FAILED` 区分未决超时、已取消和取消遭拒。布尔值 `is_cancelled` 无法表达这些结果。

## 故障模式与恢复

<div class="table-scroll" role="region" aria-label="故障模式与恢复" tabindex="0">

| 链路 | 故障 | 恢复方式 |
| --- | --- | --- |
| 搜索 | OpenSearch 故障 | 使用跨 AZ 副本，必要时降级到缓存的热门搜索。需要时从标准数据重建派生索引。 |
| 搜索 | 库存缓存过期 | 报价可能在搜索到询价之间售罄。询价和下单时重新核验。 |
| 搜索 | 缓存不可用 | 缩小候选集，在严格预算内查询库存读副本，并通过负载卸载保护预订 SQL 库。 |
| 接入 | Kafka 消费者积压 | 跟踪事件延迟和供应商上次更新时间。报价超出新鲜度上限时暂停展示。 |
| 接入 | OpenSearch 写入失败 | 由消费者重试，持续失败进入 DLQ，再重放或重建。 |
| 接入 | 供应商漏推 | 比对供应商权威快照和本地物化状态，修复差异。 |
| 预订 | 数据库故障 | 使用多 AZ 同步复制、持久事务日志、备份和 PITR。 |
| 预订 | 占用库存后 worker 崩溃 | 从已提交的订单、库存占用和 Outbox 恢复。 |
| 预订 | 供应商确认后本地崩溃 | 按 `client_reference` 查询，将本地状态修复为 `CONFIRMED`。 |
| 预订 | Kafka 重复投递 | 消费者按需使用 `event_id` 和 `supplier_version` 实现幂等。 |
| 预订 | 支付成功但供应商拒绝 | 用 Saga 补偿撤销预授权，已经扣款则退款。 |

</div>

## 分片、酒店热点与跨区写入归属

搜索和供应接入承担主要扩容压力。水平扩展无状态搜索服务，为 OpenSearch 增设分片和副本，Redis 库存按 `hotel_id` 分区。可以缓存“这个周末的西雅图”、拉斯维加斯、纽约等热门查询的候选集。日期、人数和筛选条件的组合太多，整页结果缓存很难覆盖大部分搜索。

<figure>
  <a href="/images/system-design/hotel-booking-system/topology-zh.svg" title="查看原尺寸架构图"><img src="/images/system-design/hotel-booking-system/topology-zh.svg" width="540" height="696" loading="lazy" decoding="async" style="max-width: 100%; height: auto;" alt="每家酒店的所有入住日期、订单、占用和 Outbox 位于同一个分片。库存热点经准入控制和按键队列。搜索在两个区域 Active-Active，酒店 H123 的写入均路由到 us-west 主写区域。" /></a>
  <figcaption>按酒店分片实现本地 ACID 事务，每家酒店只设一个区域写入点。</figcaption>
</figure>

酒店 `H123` 在 9 月 10、11、12 日的库存行可以与订单、库存占用和 Outbox 一起落到分片 **37**。每笔订单对应一家酒店，因此不同酒店可以独立扩展。Taylor Swift 演唱会周末，许多人可能争抢最后一间房，全部竞争集中在同一个酒店、房型和入住日组合键。这个键上的决策仍需串行。让事务尽量短，在合适的场景做原子条件扣减，用准入控制限制进入分片的流量，按库存键排队，售罄后快速返回 `SOLD_OUT`。读副本解决不了同一库存的写竞争。

搜索支持 Active-Active，每个区域都部署 OpenSearch、Redis 和搜索服务。每家酒店的预订写入都路由到它的主区域。如果 `H123` 归 `us-west`，来自欧洲的请求也由 `us-west` 执行占用和状态转换。故障切换时先隔离旧写入端，再提升新写入端。单写者防止两个区域各卖一次同一间尾房，也避免在预订链路中使用跨区分布式事务。

## 一致性约定与工程检查清单

支付和库存正确性要求强一致。搜索与发现链路可以最终收敛，报价、本地预订事务和供应商确认则分别提供各自的保证。

<div class="table-scroll" role="region" aria-label="一致性约定" tabindex="0">

| 数据 | 一致性 |
| --- | --- |
| 酒店搜索元数据 | 最终一致 |
| 搜索索引 | 最终一致 |
| 库存缓存 | 最终一致 |
| 搜索展示价 | 最终一致或有时限的陈旧数据 |
| Quote | 重新核验最新数据 |
| 本地库存占用 | 强一致 |
| 订单状态 | 强一致 |
| Outbox 与订单 | 同一强一致事务 |
| 供应商 Feed | 最终通过对账收敛 |
| 供应商订单 | 外部权威 |

</div>

1. 把大范围搜索 JOIN 移出预订主库。
2. 用 OpenSearch 召回候选，用派生库存视图评估报价。
3. 按 RoomType 建模可售库存，具体房号交给 PMS 分配。
4. 同一房型的 RatePlan 共用库存池。
5. 上游房量可能重叠时，分开保存各供应商的库存。
6. 在报价和下单时重新核验搜索结果。
7. 提交库存变更之后再发起供应商 RPC。
8. 将供应商超时视为结果不明，等待对账。
9. 只有具备稳定引用及已证实的幂等保证，或通过权威对账确定重试安全时，才重试供应商调用。
10. 库存占用必须有 TTL，结果不明的订单只有在供应商结果已确定后才能释放占用。
11. 原子检查并应用供应商事件版本，避免迟到或重复事件覆盖新状态。
12. 把本地共享库存库当作运营副本，供应商掌握最终预订结果。
