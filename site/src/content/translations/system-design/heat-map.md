---
title: "Heat Map 系统设计：H3 多层汇总、热点 Cell 与查询成本控制"
description: "把每天 100 亿条点事件变成 500 ms 内返回的热力图：Kafka 与 Flink 把数据汇总成四层 H3 表，Query Planner 从不扫描原始事件。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/heat-map.zh-CN.png"
  alt: "Heat Map 系统设计。每天 100 亿条事件汇总成四层 H3 cell 与时间桶，查询 P99 低于 500 ms。"
  width: 1200
  height: 630
---

热力图只回答一个问题：这段时间里，这个地方发生了多少事。产品团队想看过去一小时用户都点了哪里，运营团队想知道西雅图现在哪几个街区最忙。最后的答案只是几千个上了色的 cell。背后却是每天 100 亿条事件，峰值时每秒还有 60 万条新事件进来。

读和写的要求正好相反，所以要把两边拆开。**写入侧是一条写密集的事件流水线，读取侧是一条为查询优化的服务链路**。原始事件持久写入 Kafka 和对象存储，流式作业持续把它们汇总到分层的空间 cell 和时间桶里。交互式查询从不扫描原始事件，只根据视口、缩放级别和时间范围，选一份粒度合适的预聚合数据。

整个系统建立在一个数据结构上：

```text
(spatial cell, time bucket) -> aggregate
```

大部分工作都围绕这张映射表展开：某个 cell 每秒收到 10 万条事件时，它仍然要正确。用户把地图缩小到整个大陆时，读它仍然要便宜。

## 需求与边界

<div class="table-scroll" role="region" aria-label="功能范围" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0.1 写入点事件 | 高频接收事件，每条都带坐标和时间戳。 |
| P0.2 查询热力图 | 给定边界框和时间范围，返回聚合后的强度。 |
| P0.3 跟随缩放级别 | 按 zoom 返回合适的空间分辨率。 |
| P1.1 历史热力图 | 查询过去的时间段，包括与存储桶边界不对齐的范围。 |
| P1.2 权重与过滤 | 支持带权重的事件，以及少量预定义的低基数过滤条件。 |
| P1.3 Top-K 热点 | 列出一个区域内最热的 cell。 |
| P1.4 渲染 | 在浏览器或 App 的地图上把结果画出来。 |
| P2.1 迟到事件 | 事件迟到或乱序时，修正过去的桶。 |
| P2.2 回溯与重放 | 用原始事件重建历史汇总。 |
| P2.3 精确与离线导出 | 异步回答范围很大或条件任意的分析问题。 |
| P3 不在范围内 | 查询单条事件、按 `user_id` 这类任意高基数字段实时过滤、任意 ad hoc join，以及通过 WebSocket 推送更新。 |

</div>

### 事件模型

```text
HeatEvent
{
    event_id
    tenant_id
    metric_id

    latitude
    longitude

    timestamp

    weight

    event_type
    platform
}
```

`weight = 1` 时，地图显示的是次数。`weight = transaction_amount` 时，强度就是 `SUM(weight)`，同一条流水线画出的便是金额分布。因此每条汇总都同时保存次数和权重之和。

### 服务目标

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 属性 | 目标 |
| --- | --- |
| 写入可用性 | 99.99% |
| 查询可用性 | 99.99% |
| 事件持久性 | 已确认的事件不能丢 |
| 新鲜度 | 从事件发生到出现在地图上，2 到 10 秒 |
| 查询延迟 | P99 低于 500 ms，缓存未命中时低于 1 s |
| 一致性 | 最终一致 |
| 部署 | 多 region |
| 可扩展性 | 随事件量和地理范围水平扩展 |
| 成本 | 原始事件不长期放在昂贵的数据库里 |
| 查询保护 | 任何单次查询都不能扫描数十亿行 |

</div>

强一致在这里没有收益。某个 cell 此刻该显示 18,293 还是 18,301，没有人看得出来。用户会注意到的是少了一整个小时的数据。所以约定是**写入持久，汇总最终可见**：服务端一旦确认收到事件，几秒后它一定会出现在地图上。

## 每天 100 亿条事件的容量

<div class="table-scroll" role="region" aria-label="容量估算" tabindex="0">

| 项目 | 计算 | 结果 |
| --- | --- | --- |
| 平均事件速率 | 100 亿 ÷ 86,400 s | 约 116K 条/s |
| 峰值事件速率 | 平均值 × 5 | 约 600K 条/s |
| 峰值写入带宽 | 600K × 约 100 B 的 Protobuf | 约 60 MB/s |
| 峰值写入请求 | 600K ÷ 每批 100 条 | 约 6K 请求/s |
| 每天原始存储 | 100 亿 × 压缩后约 30 B | 约 300 GB |
| 每年原始存储 | 300 GB × 365 | 约 110 TB |
| 热力图查询峰值 | 假设 | 20K QPS |
| 每个视口的瓦片数 | 假设 | 10 到 20 |
| CDN 与 Redis 命中率 | 假设 | 80% 到 95% |

</div>

带宽不构成约束，60 MB/s 并不大。有 SDK 做批量，请求数也不构成约束。约束在于，没有哪个数据库应该每秒承受 60 万次单独的计数器更新。

原始事件一年 110 TB，应当以 Parquet 格式放进 S3 或 GCS。ClickHouse 只保存汇总结果。

读取侧，20K 个视口各需要 10 到 20 张瓦片，合计每秒 200K 到 400K 次瓦片查找。命中率 80% 时，有 40K 到 80K 次会落到数据库。命中率 95% 时只剩 10K 到 20K 次。命中率差几个百分点，集群规模就不一样，所以下文专门用一节讲缓存 key。

### 让设计成立的压缩比

取一个 H3 cell 的一分钟。它收到 10,000 条事件，最后只变成一行：

```text
cell_id      = 8b28308280a8fff
bucket_start = 10:31
count        = 10000
```

放到整个系统，每天 100 亿行原始数据会缩成几千万到几亿行汇总，具体取决于事件在地图上的分布。后面的每个决定都依赖这个压缩比。

## 架构：一条写入链路，一条读取链路

<figure>
  <a href="/images/system-design/heat-map/architecture-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/architecture-zh.svg" width="420" height="888" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="写入链路从客户端与 SDK 每批 100 条事件开始，经 Ingestion API 到 Kafka，同步部分到此结束。Flink 把汇总写入 ClickHouse，Raw Writer 把 Parquet 存进 S3。Spark 或 Trino 读取 S3，用于精确导出和重建 ClickHouse 分区。读取链路从 Web 与移动端经 CDN 和 API Gateway 到 Query Service，再到 Redis 瓦片缓存，未命中时经 Query Planner 查询 ClickHouse。" /></a>
  <figcaption>图 1. 实线为同步，虚线为异步。客户端只等 Kafka。交互式读取到 ClickHouse 为止，凡是需要原始事件的工作都走对象存储。</figcaption>
</figure>

**写入链路**到 Kafka 为止是同步的。SDK 把事件成批发给 Ingestion API，Kafka 完成副本写入后立即返回。之后有两个互不影响的消费者。Flink 汇总事件，把结果写入 ClickHouse。Raw Writer 把原始事件以 Parquet 格式存进 S3。

**读取链路**从 Web 或移动端出发，经 CDN 和 API Gateway 到 Query Service，再查 Redis。未命中时，Query Planner 选定一个汇总层级，向 ClickHouse 发出一条成本有上限的查询。

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 |
| --- | --- |
| Ingestion API | 鉴权、校验、解批、限流，然后发布到 Kafka。从不等待 Flink、ClickHouse 或 S3。 |
| Kafka | 持久的写入缓冲。吸收流量尖峰，把写入和聚合解耦。 |
| Flink Aggregator | 把坐标转换成 H3 cell，划分时间桶，聚合并生成各层汇总。同时处理 watermark、迟到事件、去重和 checkpoint。 |
| Raw Writer 与 S3 | 保存原始数据的真相源，用于重放、回溯、离线分析、审计和修复 bug。 |
| ClickHouse | 主要的查询数据库，只存预聚合后的 cell。 |
| CDN 与 Redis | 缓存固定地图瓦片的结果。 |
| Query Service 与 Planner | 把视口拆成瓦片，选择层级，估算成本，对过于昂贵的查询降级或拒绝。 |

</div>

如果 Ingestion API 要等分析侧，ClickHouse 每次合并变慢，都会变成客户端上传时的延迟。Kafka 这道边界把两边隔开了。

## 空间模型

<figure>
  <a href="/images/system-design/heat-map/spatial-rollup-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/spatial-rollup-zh.svg" width="420" height="850" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="左侧，视口拆成若干 XYZ 瓦片。瓦片 12/656/1583 转成边界框，按中心点计算覆盖 544 个 r9 cell。一个点属于某个 r11 cell，也属于它的 r9、r7、r5 父级，一个 r7 cell 有 49 个 r9 后代。右侧是四层汇总金字塔：L3 用 r5，1 天一桶，保留 2 年，对应 zoom 5 及以下。L2 用 r7，1 小时，180 天，zoom 6 到 9。L1 用 r9，5 分钟，14 天，zoom 10 到 12。L0 用 r11，1 分钟，48 小时，zoom 13 及以上。" /></a>
  <figcaption>图 2. 瓦片划分屏幕，H3 cell 划分数据，两者由边界框连接。图中的 cell 轮廓是真实的 H3 几何，子 cell 并不严格贴合父 cell 的边。</figcaption>
</figure>

### 点、边界框与瓦片

设计里有三个空间概念，很容易混在一起。

- **点**是 `(lat, lon)`。在每个分辨率下，它只属于一个 H3 cell。事件就是以点的形式进入系统的。
- **边界框**（BBOX）是地图上的一个矩形，写作 `(min_lon, min_lat, max_lon, max_lat)`，覆盖许多 H3 cell。例如西雅图市中心附近的一个边界框，经度从 -122.35 到 -122.25，纬度从 47.60 到 47.70。
- **XYZ 瓦片**是 `(z, x, y)`，即缩放级别、列号和行号。每组编号对应一个固定的矩形，因此任何瓦片都能转成 BBOX。

瓦片是客户端划分屏幕的方式，H3 cell 是后端划分数据的方式。以旧金山湾东侧的瓦片 `z=12, x=656, y=1583` 为例：

```text
user viewport
  -> several XYZ tiles, for example z=12, x=656, y=1583
  -> BBOX (-122.344, 37.719, -122.256, 37.788)
  -> H3 polyfill at r9: 544 cells whose centers fall inside
  -> one ClickHouse query for the intensity of those cells
```

Polyfill 按中心点判断：cell 的中心落在形状内才算覆盖。因此即使六边形跨过瓦片边界，相邻瓦片也不会重复返回同一个 cell。这里的 544 个 cell 有许多是水面，没有数据行。下文的计算按每张瓦片 300 个 cell 估算。

### 为什么用 H3，不用取整后的坐标

最容易想到的捷径是这样：

```sql
GROUP BY round(lat, 4), round(lon, 4)
```

离赤道越远，一度经度对应的地面距离越短，所以这些格子的大小会随纬度变化。它们也没有天然的层级，缩小地图时无从合并。H3 解决了这两个问题，还多带来一个好处：

1. **有层级**。每个 cell 都有父级，对 ID 做几次位运算，就能从 r11 汇总到 r9、r7 和 r5。
2. **面积接近均匀**。在密度图上，颜色相同的两个 cell 应当代表大致相同的密度。经纬度网格做不到这一点。
3. **形状容易转成 cell**。Polyfill 能把 BBOX 或多边形变成一组 ID，数据库可以直接查。

父子关系在索引上是精确的，在地面上是近似的，因为七个六边形拼不成一个更大的正六边形。计数仍然对得上，因为每个子 cell 只有一个父级。S2 和 Quadtree 同样提供层级，换成它们，架构也不用变。

### 四层汇总

只存一种分辨率，要么街道级看不清，要么世界级查不动。系统保存四层，每往上一层，空间和时间都更粗：

<div class="table-scroll" role="region" aria-label="汇总层级" tabindex="0">

| 层级 | H3 分辨率 | 平均 cell 面积 | 平均边长 | 大致相当于 | 时间桶 | 保留时间 |
| --- | --- | --- | --- | --- | --- | --- |
| `L0` | r11 | ~2,150 m² | ~29 m | 一栋楼或一小段街道 | 1 分钟 | 48 小时 |
| `L1` | r9 | ~0.105 km² | ~200 m | 几个街区 | 5 分钟 | 14 天 |
| `L2` | r7 | ~5.16 km² | ~1.4 km | 一个社区 | 1 小时 | 180 天 |
| `L3` | r5 | ~253 km² | ~9.9 km | 一座城市或大城区 | 1 天 | 2 年 |

</div>

分辨率数字越大，cell 越小。新数据保留细节，旧数据只保留轮廓。同一批流量在各层大致是这样：

```text
L0  (C11_A, 10:31)       count = 120
    (C11_A, 10:32)       count = 98
    (C11_A, 10:33)       count = 145
L1  (C9_X,  10:30)       count = 8,420
L2  (C7_X,  10:00)       count = 2,300,000
L3  (C5_X,  2026-08-20)  count = 83,000,000
```

假设要看过去一年整个美国的热力图。只有 `L0` 时，查询要读全国所有 r11 cell，每个 cell 有 365 天，每天 1,440 分钟。用 `L3` 时，cell 少得多，每个只有 365 个桶。两者相差好几个数量级，加什么索引都补不回来。

## 数据模型与存储选型

### 汇总表结构

```text
HeatmapRollup
------------------------------------------------
tenant_id
metric_id
segment_id

cell_id          H3 index of the cell
bucket_start     start of the time bucket

count
weight_sum
------------------------------------------------
```

每一层对应一张物理表：`heatmap_l0`、`heatmap_l1`、`heatmap_l2` 和 `heatmap_l3`。同一张表里，H3 分辨率、桶大小和保留时间都是固定的。把所有层塞进一张大表，每条查询都得记着按层过滤，反而更复杂。

**`segment_id` 表示这一行统计的是哪一部分流量**。切片需要预先定义：

```text
segment_id = 0  -> ALL
segment_id = 1  -> IOS
segment_id = 2  -> ANDROID
segment_id = 3  -> PURCHASE

cell_id = C123, bucket_start = 10:30
    segment_id = 0  -> count = 1000
    segment_id = 1  -> count = 600
    segment_id = 2  -> count = 400
```

查 iOS 的热力图，只需读 `WHERE segment_id = 1`，不必回到原始事件按平台过滤。Segment 之间可以重叠。一次 iOS 上的购买会同时计入 0、1 和 3，所以一条查询只读一个 segment，不会把几个加在一起。

**`bucket_start` 表示这一行覆盖哪个时间窗口**。在 `L1` 里，10:30:12、10:31:45 和 10:34:59 的事件都属于 10:30:00 开始的桶，让它的计数加 3。下一个桶从 10:35:00 开始。

### ClickHouse 表

```sql
CREATE TABLE heatmap_l1
(
    tenant_id      UInt64,
    metric_id      UInt32,
    segment_id     UInt32,

    cell_id        UInt64,
    bucket_start   DateTime,

    count          UInt64,
    weight_sum     Float64
)
ENGINE = SummingMergeTree
PARTITION BY toDate(bucket_start)
ORDER BY
(
    tenant_id,
    metric_id,
    segment_id,
    cell_id,
    bucket_start
);
```

- **`SummingMergeTree` 会合并排序键相同的行**，时机是后台合并 part 的时候。在那之前，同一个 key 可能有多行，所以每条查询都要用 `sum(count)` 配合 `GROUP BY`。带副本的集群应使用这个引擎的 Replicated 版本。
- **排序键与查询一致**。tenant、metric 和 segment 是等值过滤，放在最前面。父级相同的 H3 ID 前缀也相同，因此在固定分辨率下，一个父级的所有后代构成一段连续的 `cell_id`。地图上相邻的 cell，在磁盘上往往也相邻。
- **按天分区让过期和修复都很便宜**。数据过期时直接删掉整个分区，P2.2 则会替换整个分区。

### OLAP 数据库适合在线查询吗？

ClickHouse 是分析型数据库，放在面向用户的地图后面，看上去有些不对劲。混淆来自“在线查询”这个词，它指两种不同的负载。

<div class="table-scroll" role="region" aria-label="事务型与分析型在线查询" tabindex="0">

| | 事务型查询 | 热力图查询 |
| --- | --- | --- |
| 典型请求 | `GET /orders/{order_id}`，或更新余额 | 统计西雅图过去一小时每个 cell 的事件数 |
| 读取 | 点查 | 扫描 1K 到 100K 行汇总，过滤、`GROUP BY`、`SUM` |
| 写入 | 频繁的单行插入和随机更新 | 批量追加，基本不可变 |
| 一致性 | 强一致，事务型 | 最终一致 |
| 适合的系统 | MySQL、Postgres、DynamoDB、Cassandra、CockroachDB | ClickHouse |

</div>

热力图请求虽然有人在屏幕前等着，本质仍是分析查询。日志、指标、广告分析、反欺诈分析这类实时分析场景常用 ClickHouse，它们的共同点是数据持续到达，几秒内就要能查。它能在几十到几百毫秒内返回，靠的是三个条件同时成立：列式存储、批量追加，以及 Flink 已经把每秒 60 万条事件压缩成汇总行。

### ClickHouse 还是 Cassandra

Cassandra 擅长高写入，自然会成为候选。用 `cell_id` 做分区键，`bucket_start` 做聚簇键，然后查 500 个 cell、60 个桶：

<div class="table-scroll" role="region" aria-label="ClickHouse 与 Cassandra 对比" tabindex="0">

| | Cassandra | ClickHouse（选用） |
| --- | --- | --- |
| 应用发出的请求 | 500 次独立的分区范围读 | 一条分析查询 |
| fanout 发生在哪里 | Query Service，跨 Cassandra 节点 | 数据库内部，跨 shard |
| 读取的内容 | 每个分区的行 | 只读 `cell_id`、`bucket_start` 和 `count` 三列的压缩块，并跳过索引排除的数据 |
| 在哪里求和 | 应用层，等所有行到齐之后 | 先在每个 shard 本地做局部 `GROUP BY` 与 `SUM` |
| 经过网络的数据 | 最多 30,000 行 | 紧凑的局部聚合结果 |
| 擅长 | 快速访问一个已知分区 | 跨大量 key 扫描、过滤和聚合 |

</div>

ClickHouse 并没有免掉 fanout，两个系统读的是同样的 500 个 cell。Cassandra 把 fanout 暴露给应用层，表现为许多次分区读。ClickHouse 在内部把它当作一条分布式查询来执行：各 shard 扫描列数据，在本地聚合，最后只合并紧凑的结果。

### 为什么不用 Redis 计数器做主存储

每个 cell 一个 Redis 计数器，听起来更简单。问题在 key 的数量：

```text
cell × minute × metric × tenant × segment
```

这些数据全部要放在内存里，而内存是保存历史数据最贵的地方。读取时的 fanout 也很糟糕。500 个 cell 按一分钟粒度查一天，就是 500 × 1,440，一张地图要读 720,000 个 key。在这套设计里，Redis 只提供算好的瓦片，从不充当长期存储。

### 缓存固定瓦片，不缓存任意 BBOX

`bbox=47.602121,-122...` 这样的 key 几乎不会出现第二次，因为用户每拖动一下，它就变了。瓦片是固定的，两个人看同一片街区，请求的就是同一个 key：

```text
heatmap:{tenant}:{metric}:{segment}:{z}:{x}:{y}:{time_window}:{dataset_version}

heatmap:21:click:all:12:656:1583:last5m:v103
    -> compressed list of (cell_id, intensity)
```

`time_window` 在进入 key 之前必须归一化。如果每个客户端都把自己的当前时间当作 `end`，每个请求都独一无二，缓存永远无法复用。服务端要先把 `start` 和 `end` 对齐到桶边界。`dataset_version` 让回溯后的旧缓存不必逐条删除就能失效，P2.2 会说明。

## 对外 API

### 写入事件

```http
POST /v1/heatmap/events
```

```json
{
  "events": [
    {
      "event_id": "abc",
      "metric": "click",
      "lat": 47.61,
      "lon": -122.20,
      "timestamp": 1786779000,
      "weight": 1
    }
  ]
}
```

接口支持 Protobuf 和 gzip，也要求客户端批量发送。这里用 JSON 只是为了便于阅读。tenant 来自凭证，不从请求体读取。返回成功，表示 Kafka 已经完成这一批的副本写入。

### 查询瓦片

```http
GET /v1/heatmap/tiles/{z}/{x}/{y}
    ?metric=click
    &start=...
    &end=...
    &segment=ios
```

```json
{
  "resolution": 9,
  "bucket_size": "5m",
  "cells": [
    { "cell_id": "...", "value": 18293 }
  ]
}
```

地图更适合用瓦片 API，自由 BBOX 则差一些。瓦片让 CDN 和 Redis 有稳定的 key，查询自然归一化，相同的请求也容易合并。CDN 的 key 必须包含 tenant，避免一个客户拿到另一个客户的瓦片。有些客户端习惯按矩形查询，可以再提供一个接收 BBOX 的接口，在内部拆成瓦片：

```http
GET /v1/heatmap
    ?bbox=...
    &start=...
    &end=...
    &zoom=...
```

### 热点与导出

```http
GET /v1/heatmap/hotspots
    ?bbox=...
    &start=...
    &end=...
    &limit=20

POST /v1/heatmap/exports
```

导出是异步的，用于精确的历史分析、大范围查询和任意过滤条件。

<div class="table-scroll" role="region" aria-label="错误响应" tabindex="0">

| 状态码 | 含义 | 客户端动作 |
| --- | --- | --- |
| `422 QUERY_TOO_EXPENSIVE` | 降低分辨率后仍超出预算 | 缩小范围，或创建导出任务 |
| `429` | 触发限流 | 放慢速度 |
| `503` | Kafka 无法接收这一批 | 保留这一批，用指数退避加 jitter 重试 |

</div>

## P0.1 每秒写入 60 万条事件

最直接的做法是每来一条事件就更新一次数据库计数器。它有四个毛病：写入量巨大，热门 cell 变成争用的行，全是随机写，数据库一出故障就波及所有客户端。这条流水线把这些更新搬进了内存：

```text
client batch -> Ingestion API -> Kafka -> Flink aggregate -> ClickHouse
```

### 一条事件的完整路径

有人 10:31:23 在 Bellevue 点了一下。Flink 把 `(47.6101, -122.2015)` 转成 r11 cell，推出三个父级，并在每一层分配时间桶：

<div class="table-scroll" role="region" aria-label="一条事件在四层中的归属" tabindex="0">

| 层级 | H3 cell | 时间桶 |
| --- | --- | --- |
| `L0` | `8b28d5430855fff` | 10:31 |
| `L1` | `8928d543087ffff` | 10:30 |
| `L2` | `8728d5430ffffff` | 10:00 |
| `L3` | `8528d543fffffff` | 当天 |

</div>

每一层在 Flink state 里都有一个 key，事件累加到对应的 key 上：

```text
key = (tenant, metric, segment, level, cell, bucket)

count      += 1
weight_sum += weight
```

过一会儿，`L0` 的 state 大致如下。12,938 表示 cell C123 在 10:31 这一分钟收到了这么多条事件：

```text
(C123, 10:31) -> 12,938
(C124, 10:31) -> 8,201
(C125, 10:31) -> 2,914
(C126, 10:31) -> 41,002
```

Flink 不能等窗口关闭才写出。只等一分钟的桶，就已经达不到新鲜度目标。一天的桶更要等到午夜才有数据。所以它每隔几秒 flush 一次，每次只写上次之后新增的部分。ClickHouse 里的每一行因此都是**增量**，由 `SummingMergeTree` 负责相加。P2.1 的迟到事件也靠同一条约定处理。

### 热点 cell 需要两阶段聚合

<figure>
  <a href="/images/system-design/heat-map/hot-cell-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/hot-cell-zh.svg" width="420" height="836" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="使用 keyBy(cell_id) 时，时报广场每秒 10 万条事件全部落到一个 Flink task，其他 task 空闲。两阶段聚合用 64 个 salt，让第一阶段每个 task 每秒只处理约 1.6K 条，并按 1 小时或 24 小时 TTL 做 event_id 去重，第二阶段按 cell_id 合并 64 份局部计数。随后每次向 SummingMergeTree 写入 1 万到 10 万行汇总，避免产生大量小 part。" /></a>
  <figcaption>图 3. 只用一个 key 时，时报广场的全部流量落到一个 task。用 64 个 salt 后，每个 task 只分到一小份，第二阶段每次 flush 只合并 64 份局部计数。</figcaption>
</figure>

事件在地图上的分布并不均匀。时报广场的一个 cell 每秒可能收到 10 万条事件。使用 `keyBy(cell_id)`，它们全部进入同一个 Flink task。这个 task 跟不上，积压越来越多，加机器也没用，因为一个 key 拆不开。

**两阶段加盐聚合**能把它拆开：

```text
stage 1   key = (cell_id, salt), salt in 0..63
          TimesSquare:0, TimesSquare:1, ... TimesSquare:63
          each task keeps a local count

stage 2   key = cell_id
          add the 64 partial counts into the Times Square total
```

第一阶段每个 task 现在每秒只处理约 1,600 条事件。第二阶段每次 flush 收到 64 行局部结果，不必再面对每秒 10 万条事件。加法与顺序和分组方式无关，所以这样拆是安全的。

能否在生产环境站得住，取决于三个细节：

- **父级比子级更热**。覆盖纽约的 r5 cell 会收到其下所有 r11 cell 的流量。父级要用第一阶段的局部结果来算，避免原始事件单独按父级 cell 分组。
- **Kafka 有同样的问题**。`key = cell_id` 让一个 cell 固定在一个分区，方便聚合，直到这个分区过热。改用 `hash(cell_id, salt)` 做消息 key，合并留给第二阶段。
- **salt 从 `event_id` 得出**。对 `event_id` 做 hash，分散效果与随机数一样好，还能让同一事件的重试落到同一个 task，去重正需要这一点。

### 重复事件

客户端发出一批事件，Kafka 已经存下，响应却丢了。客户端重试，同样的事件便有了两份。影响有多大，要看地图的用途。

- **近似分析**可以接受极少量的重复，它不会改变地图上任何一个颜色。
- **要求计数准确时**，Flink 在有限时间内记住每个 `event_id`，TTL 设为 1 小时或 24 小时，重复的直接丢弃。生产端必须保证重试时 ID 不变。

不要承诺无限期的全局去重。按平均速率计算，一小时的 ID 就有约 4.17 亿个，一整天是 100 亿个。

### 批量写入 ClickHouse

Flink 绝不能每条事件插入一行，也不该每个 key 插入一行。每次插入都会在磁盘上生成一个 data part。成千上万个小 part 会让后台合并忙不过来，ClickHouse 随后开始变慢，甚至拒绝写入。Sink 每次攒够 **1 万到 10 万行汇总再写入**，这也是 ClickHouse 官方推荐的区间。

从 checkpoint 恢复时，可能会重放一批已经写入的数据。对一张会自动求和的表来说，这意味着计数翻倍。做法是先把每一批存进 checkpoint 再写入，并用该 checkpoint 和 task 为它命名。崩溃恢复后，Flink 会带着同一个 `insert_deduplication_token` 重发同一批，ClickHouse 会忽略重复的那次。

### 组件故障时

<div class="table-scroll" role="region" aria-label="写入链路故障" tabindex="0">

| 故障 | 行为 |
| --- | --- |
| Kafka 不可用 | API 返回 `503`，客户端用指数退避加 jitter 重试。绝不先返回 `200` 再把事件丢掉。 |
| Flink 宕机 | 写入继续，只要 Kafka 还有容量，积压就先存在那里。重启后，Flink 从最近的 checkpoint 恢复，重放积压。 |

</div>

Ingestion API 无状态，可以水平扩展。Kafka 靠分区扩展，Flink 靠消费并行度扩展。剩下的上限就是热点聚合 key，所以要最先处理它。

## P0.2 在固定成本内回答查询

<figure>
  <a href="/images/system-design/heat-map/query-planner-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/query-planner-zh.svg" width="420" height="852" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Planner 最多允许 2,000 个 cell 和 20,000 行预估扫描量。zoom 12 查 1 小时需要 3,600 行，走 L1。查 24 小时需要 86,400 行，降到 L2。都放不下时，API 返回 422 并引导到离线导出。精确范围 10:07 到 12:43 由 1 分钟、5 分钟和 1 小时的桶拼成，共 25 个。查 500 个 cell 时，Cassandra 要读 500 个分区再由应用层合并，ClickHouse 只执行一条查询，在各 shard 本地做局部 GROUP BY 与 SUM。" /></a>
  <figcaption>图 4. Planner 先估算成本再查询。精确范围由两端的小桶和中间的大桶拼成。ClickHouse 在内部完成 fanout，只返回紧凑的求和结果。</figcaption>
</figure>

### 一次请求

用户在 zoom 12 查看地图，请求过去一小时的数据。

1. **拆成瓦片**。视口覆盖瓦片 A、B、C、D 等。每张先查 CDN，再查 Redis，命中就直接返回。
2. **选择层级**。未命中时，planner 根据 zoom 12 和一小时的范围选择 `L1`，即 r9 cell 和 5 分钟的桶。
3. **估算成本**。瓦片里有 300 个 cell，60 分钟有 12 个桶，300 × 12 等于 3,600 行。如果读原始数据，就是几百万条事件。
4. **执行一条查询**，返回 cell 与强度的列表。

```sql
SELECT
    cell_id,
    sum(count)      AS event_count,
    sum(weight_sum) AS intensity
FROM heatmap_l1
WHERE tenant_id = ?
  AND metric_id = ?
  AND segment_id = ?
  AND cell_id IN (...)
  AND bucket_start >= ?
  AND bucket_start < ?
GROUP BY cell_id;
```

3,600 是匹配的行数。ClickHouse 默认按 8,192 行的 granule 整块读取，实际扫描量会更多。要把估算值与 ClickHouse 报告的 `read_rows` 对照，两者偏离时修正 planner 里的常数。

### 为什么还需要 1 分钟的桶

看过去一小时的静态地图，不需要一分钟的精度，用 `L1` 读的桶只有五分之一。但有五件事 5 分钟的桶做不到，`L0` 因此仍然值得存：

1. **短时间窗口**，例如最近 3 分钟或 10 分钟。
2. **逐分钟的变化**，例如把过去一小时做成动画，每分钟一帧。
3. **不对齐的边界**。查 10:07 到 10:43 时，一分钟的桶可以精确补上两端。
4. **最新的数据**。现在是 10:33 时，10:30 到 10:35 的桶还没结束，最新几分钟要从 `L0` 读。
5. **生成更粗的层级**。一分钟的行可以继续汇总成 5 分钟和 1 小时的行。

### 客户端不能指定分辨率

设想一个请求：`zoom = 20`，BBOX 覆盖整个美国，时间范围两年。如果服务端照办，就要扫描两年的 r11 cell，整个集群都可能被拖垮。客户端只能说明自己的 zoom，分辨率由服务端决定。Planner 对每条瓦片查询都执行这些上限：

```text
max_cells          target cells             <= 2,000
max_rows_scanned   estimated aggregate rows <= 20,000
max_buckets
max_response_size
```

估算超出预算时，planner 先换到更粗的层级。同一张 zoom 12 的瓦片如果查 24 小时，在 `L1` 需要 300 × 288，即 86,400 行，于是降到 `L2`。响应里的 `resolution` 和 `bucket_size` 会说明实际用了什么。如果哪一层都放不下，API 返回 `422 QUERY_TOO_EXPENSIVE`，并引导用户使用离线导出。

### ClickHouse 变慢时

缓存按 `stale-if-error` 策略返回上一版瓦片。展示 10 秒前的热力图，远比返回 `500` 好。热门瓦片过期时，single-flight 只让一个请求去重建，其他请求等待同一份结果。

Query Service 本身没多少工作，CPU 从来不是上限。上限是数据库扫描多少行、访问多少个 shard。三项措施共同把它压住：预聚合让行数变少，planner 给行数封顶，瓦片缓存则直接挡掉大部分查询。去掉任何一项，另外两项都保不住数据库。

## P0.3 分辨率跟随缩放级别

在西雅图市中心，r11 能看清一栋栋楼。放到整个国家，同样的 r11 cell 还不到一个像素。

<div class="table-scroll" role="region" aria-label="zoom 与分辨率的对应" tabindex="0">

| Zoom | H3 分辨率 |
| --- | --- |
| `zoom <= 5` | r5 |
| `zoom 6 to 9` | r7 |
| `zoom 10 to 12` | r9 |
| `zoom >= 13` | r11 |

</div>

具体边界由产品团队调整。用户从 14 缩小到 10 时，planner 从 `L0` 或 `L1` 换到 `L1` 或 `L2`，屏幕上的六边形随之变大。

### 为什么不只存 r11，查询时再合并？

结果是对的，但大部分 I/O 都浪费了。读 1,000 万行子级数据，得到 10 万行父级结果，成本是直接读这 10 万行的一百倍。存父级要多花磁盘空间，换来的是延迟。这是整个设计的核心取舍。

### 这张表只是起点

有两种情况不能只按 zoom 查表。

**每一段的低端可能超出预算**。zoom 10 的瓦片面积是 zoom 12 的十六倍，前面例子里的 544 个 cell 会变成约 9,000 个。最终以预算为准，planner 会把这张瓦片降到 r7。到了 zoom 5 及以下，已经没有更粗的层级可降。这样的瓦片全球只有 1,365 张，可以在交互链路之外定时重建，然后从缓存提供。

**大范围、短时间的查询会落在两层之间**。看整个大陆时，`L3` 的 cell 合适，但它的桶长达一天，显示不了过去一小时。这时 planner 选择桶大小仍然合适的最粗一层，再用 `h3ToParent` 合并。这正是上一节否定的查询时合并。对这几张人人共用的瓦片来说可以接受，因为结果会被缓存，供所有人复用。

## P1.1 历史查询与不对齐的边界

把一分钟的 r11 数据保存两年，成本月月上涨，却几乎没人用。保留时间因此跟着层级走：48 小时、14 天、180 天和 2 年。选择层级时，除了 zoom 和预算，还要看数据有多旧：

<div class="table-scroll" role="region" aria-label="层级选择示例" tabindex="0">

| 请求 | 层级 |
| --- | --- |
| 最近 30 分钟，zoom 14 | `L0` |
| 最近 90 天，zoom 8 | `L2` |
| 最近一年，世界视图 | `L3` |

</div>

### 与桶边界不对齐的范围

用户查询 10:07 到 12:43，而 `L2` 的桶是一小时。与这个范围重叠的三个桶覆盖 10:00 到 13:00，前面多出 7 分钟，后面多出 17 分钟。有两种诚实的处理方式。

**近似，用于交互式地图**。返回这三个桶，并如实说明：

```json
{
  "requested": { "start": "10:07", "end": "12:43" },
  "effective": { "start": "10:00", "end": "13:00" },
  "bucket_size": "1h"
}
```

**精确，用于确有需要的调用方**。中间用粗粒度，两端用细粒度（coarse middle + fine-grained edges）。Planner 在每一段里选用能完全对齐的最大的桶：

<div class="table-scroll" role="region" aria-label="精确边界拼接" tabindex="0">

| 时间段 | 数据来源 | 桶数 |
| --- | --- | --- |
| 10:07 到 10:10 | `L0`，1 分钟 | 3 |
| 10:10 到 11:00 | `L1`，5 分钟 | 10 |
| 11:00 到 12:00 | `L2`，1 小时 | 1 |
| 12:00 到 12:40 | `L1`，5 分钟 | 8 |
| 12:40 到 12:43 | `L0`，1 分钟 | 3 |

</div>

总共 25 个桶，逐分钟查则要 156 个。各层的 cell 大小也不同，所以相加之前，要先把更细的行统一归到这几层里最粗的 cell：

```sql
SELECT cell, sum(c) AS event_count
FROM
(
    SELECT h3ToParent(cell_id, 7) AS cell, sum(count) AS c
    FROM heatmap_l0
    WHERE ...   -- 10:07 to 10:10, and 12:40 to 12:43
    GROUP BY cell

    UNION ALL

    SELECT h3ToParent(cell_id, 7) AS cell, sum(count) AS c
    FROM heatmap_l1
    WHERE ...   -- 10:10 to 11:00, and 12:00 to 12:40
    GROUP BY cell

    UNION ALL

    SELECT cell_id AS cell, sum(count) AS c
    FROM heatmap_l2
    WHERE ...   -- 11:00 to 12:00
    GROUP BY cell
)
GROUP BY cell;
```

结果在时间上是精确的，空间粒度是 r7。如果要 r9 的精确地图，就不用 `L2`，中间一段也从 `L1` 读。保留时间是另一重限制。分钟级的边界只在 48 小时内可用，5 分钟级的边界只在 14 天内可用，更早的精确范围要走离线链路。汇总表靠放弃任意时间边界换来速度，只有更细的层级还在时，拼接才能把边界补回来。

## P1.2 过滤条件与基数爆炸

产品团队会先要只看 iOS，再要只看购买，然后是某个 campaign。每多一个维度，行数就再乘一次：

```text
country × platform × browser × user × campaign × merchant × ...
```

把每种组合都存下来，前面让系统负担得起的压缩比就没了。汇总表只支持**预定义的低基数 segment**。每来一条事件，Flink 更新总体汇总，以及它所属的每个受支持的 segment。表结构不变，带过滤的查询只是换一个 `segment_id`。

下面这种请求要换一种回答：

```text
platform = iOS AND campaign = 918237 AND user_age = 37
```

不要为它新增 segment。**任意高基数过滤属于离线分析链路**。如果某个组合常用到值得单独建一个 segment，先估算它会增加多少行。

## P1.3 Top-K 热点

“Bellevue 过去一小时最热的 20 个 cell”，用的是和地图相同的汇总表：

```sql
SELECT
    cell_id,
    sum(count) AS c
FROM heatmap_l1
WHERE ...
GROUP BY cell_id
ORDER BY c DESC
LIMIT 20;
```

几十到几百个 cell，这样就够了。全球排行每次都要扫描所有 cell，所以单独做一份汇总。对每个 `(coarse_region, time_bucket, metric)`，由作业提前存好前 100 个 cell，全球查询只需合并这些短列表。

只看一个桶时，前 100 名以内的合并结果是精确的，因为每个 cell 只属于一个区域。跨多个桶时，结果是估计值：某个 cell 可能每小时都排第 101，却能进入全天的榜单。要么在界面上标明是近似值，要么为产品提供的每种时间范围单独计算一份列表。

小区域在请求时聚合，超大区域提前物化。什么都预计算会浪费存储，什么都临时计算会拖累数据库。

## P1.4 渲染热力图

<figure>
  <a href="/images/system-design/heat-map/rendering-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/rendering-zh.svg" width="420" height="866" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="瓦片响应里，cell A 为 120，cell B 为 800，cell C 为 3,000。客户端 GPU 可以按冷暖色填充 H3 六边形，也可以在每个 cell 中心画模糊圆，叠加后再套用色带。两种画法用同一份数据。另一种方案在服务端生成 PNG 或 WebP 并由 CDN 缓存，客户端极简，但悬停查看和切换样式都很困难。" /></a>
  <figcaption>图 5. 同一份瓦片响应，可以画成六边形，也可以画成连续表面，两种画法都把数值留在浏览器里。服务端出图放弃了这一点，换来最简单的客户端和最容易的缓存。</figcaption>
</figure>

后端返回的是数字：cell A 是 120，cell B 是 800，cell C 是 3,000。把它们变成熟悉的红黄绿光晕，是渲染层的工作，有三种做法。

1. **H3 六边形**。客户端把每个 `cell_id` 转成多边形坐标，再按数值从冷色到暖色填充。Mapbox 和 deck.gl 都能很好地绘制，用户能看到一格一格的 cell。
2. **连续渐变表面**。客户端把每个 cell 转成中心点，以数值作为权重。GPU 在每个点周围画一个模糊圆，把重叠部分相加，再把总和映射到色带：低密度为蓝或绿，中密度为黄，高密度为红。
3. **服务端瓦片**。渲染服务把汇总变成 PNG 或 WebP 图片，例如 `GET /heatmap/12/656/1583.png`，CDN 像处理普通图片一样分发。

<div class="table-scroll" role="region" aria-label="渲染方案对比" tabindex="0">

| | H3 六边形 | GPU 渐变表面 | PNG 或 WebP 瓦片 |
| --- | --- | --- | --- |
| 由谁绘制 | 客户端 GPU | 客户端 GPU | 服务端 |
| 外观 | 分明的 cell | 平滑渐变 | 服务端画成什么样就是什么样 |
| 悬停查看数值 | 可以 | 通过 cell 数据查到 | 困难 |
| 更换颜色或样式 | 立即生效 | 立即生效 | 重新出图 |
| CDN 缓存 | 小体积数据瓦片 | 小体积数据瓦片 | 极好 |
| 客户端复杂度 | 中等 | 中等 | 很低 |

</div>

我会选择返回聚合后的矢量数据，由客户端 GPU 渲染。用户可以缩放、平移、悬停、切换指标和更改时间范围，服务端只需传输数字。嵌入式地图和性能很弱的设备，用服务端图片仍然合理。

一屏可能同时需要 12 张瓦片，由客户端拼成一张地图。这一步常见三个错误：

- **每张瓦片单独模糊，会留下明显的接缝**。先把所有瓦片的点合并到一个图层，再做模糊。
- **每张瓦片单独定色阶，会变成棋盘格**。颜色范围要按整个视口计算。
- **切换分辨率会改变计数**。一个 r9 cell 包含 49 个 r11 cell，活动量相同，计数却大得多。应按密度上色，或为每种分辨率单独设定范围。

后端决定每个地方有多热，前端决定怎么把它画出来。

## P2.1 迟到与乱序事件

<figure>
  <a href="/images/system-design/heat-map/correction-sharding-zh.svg" title="查看原图"><img src="/images/system-design/heat-map/correction-sharding-zh.svg" width="420" height="822" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="左侧，10:01 的事件在 10:15 才到达，已超过 5 分钟 watermark，于是追加一条增量 3，100 变成 103。更大的修复从 S3 原始事件经批处理、staging 表和校验，执行 REPLACE PARTITION，再把 dataset_version 加一。右侧，US-West、EU、Asia 各自运行接入、Kafka 和 Flink。汇总按 H3 父级 r4 与虚拟分片 salt 选择 shard。密集的曼哈顿分散到多个虚拟分片，西雅图的查询只访问自己区域的分片。" /></a>
  <figcaption>图 6. 小的修正以增量形式追加，大的修正替换整个分区。每个 region 在本地写入，之后每行汇总先按地理、再按 salt 路由到对应的 shard。</figcaption>
</figure>

手机在 10:01 记录了一条事件，随后断网，10:15 才上传。不管流水线此时处理到哪里，这条事件都属于 10:01。

Flink 按**事件时间**工作。Watermark 比如落后 5 分钟，用来判断一个窗口大概已经收齐，allowed lateness 再把 state 多留一会儿。Watermark 不会拖慢地图，因为局部结果每隔几秒就会 flush。它只决定 Flink 什么时候可以丢弃 state。

在那之后才到的事件，会变成一条**修正增量**。假设桶里已经是 100，又来了三条迟到事件：

```text
stored     cell A, bucket 10:01, count = 100
append     cell A, bucket 10:01, count = 3
query      SUM(count) = 103
```

对 `SummingMergeTree` 来说，这只是一次普通插入，不需要定位某一行，也不需要原地更新。同样三条事件还要在 `L1`、`L2` 和 `L3` 各追加一条增量，否则各层的数字会对不上。

### 缓存怎么办

当前窗口的瓦片 TTL 为 2 到 10 秒，到期自然失效。不要逐个 key 主动失效，失效消息的数量可能比读取还多。这个 TTL 与 Flink flush 共用同一份新鲜度预算，CDN 和 Redis 的 TTL 叠加，就等于花了两次。取值应当靠近下限。

历史桶关闭后，对应的瓦片可以用很长的 TTL，甚至视为不可变。对旧数据的零星修正，要等缓存过期才能看到。如果修正的量大到不能忽略，就按回溯处理。

## P2.2 回溯与重放

某次 Flink 发布带了 bug，好几天的汇总都算错了。原始事件还在 S3，汇总可以重建：

```text
S3 raw events
  -> Spark or Flink batch job
  -> staging rollup table
  -> validate against the raw counts
  -> REPLACE PARTITION
  -> dataset_version + 1
```

```sql
ALTER TABLE heatmap_l1
REPLACE PARTITION '2026-08-20' FROM heatmap_l1_staging;
```

绝不要用一连串的行更新来修复生产表。那样读到的数据会有几个小时处于半修正状态，作业中途失败就会一直停在那里。`REPLACE PARTITION` 在一张表上是原子的，查询看到的要么是旧分区，要么是新分区。

有两处边界要当心。原子性只在单个 shard 内成立，不跨所有 shard，所以要等每个 shard 都切换完，再提高 `dataset_version`。替换还会抹掉批处理作业读取输入之后追加的增量。要为作业记录一个截止点，切换后把之后的修正重新应用一遍。

`dataset_version` 一变，所有 Redis key 都跟着变，旧条目不再被读取，到期自然清除。CDN 看不到这个 key，所以要把版本号也放进瓦片 URL，或者清除受影响的路径。

## P2.3 精确与离线分析

交互链路承诺几百毫秒内返回。它无法同时承诺两年的 r11 cell、15 个过滤条件和精确边界。这类请求走另一条路：

```text
S3 Parquet -> Spark or Trino -> export file
```

在那里花几分钟甚至几十分钟都可以接受。重点是隔离：**分析师最大的作业，不能与地图共用计算资源**。两条链路读不同的存储，跑在不同的集群上。

## 跨区域与分片扩展

### 多个 region

先把单个 region 的设计做对，再把写入侧复制到 US-West、EU 和 Asia，每个 region 有自己的 Ingestion API、Kafka 和 Flink。事件在离用户近的地方进入系统。汇总结果再按较粗的 H3 父级（例如 r3 或 r4）发往对应的地理分片。

查询时把 BBOX 映射到这些粗粒度父级，只访问相关的 shard，并行查询后合并。看西雅图的地图，不会碰到存放欧洲数据的 shard。

### 选择分片键

<div class="table-scroll" role="region" aria-label="分片键对比" tabindex="0">

| 分片键 | 结果 |
| --- | --- |
| `hash(cell_id)` | 负载均匀，但西雅图的一个视口可能要访问所有 shard |
| 只按地理划分 | 一个视口只访问一个 shard，但曼哈顿会压垮自己的那个 |
| `(H3 parent r4, virtual shard salt)` | 一个视口只访问所在区域的几个虚拟分片，密集区域也被分散到多个分片 |

</div>

第三种是折中方案。Planner 知道西雅图属于区域 X，只查询 X 的几个虚拟分片。

这里的 salt 与 Flink 里的用途不同。数据到达 ClickHouse 时，时报广场和其他 cell 一样，每个桶只剩一小行。仍然热的是整个区域，活跃的 cell 多，读的人也多。这个 salt 应当由 `cell_id` 得出，让每个 cell 只落在一个 shard 上，本地求和与本地排名才是完整的。

## 投递语义与一致性

<div class="table-scroll" role="region" aria-label="投递语义" tabindex="0">

| 阶段 | 保证 | 机制 |
| --- | --- | --- |
| 写入 | 已确认的事件是持久的 | Kafka 完成副本写入后，API 才响应 |
| 流处理 | Effectively once | `event_id` 去重、Flink checkpoint 中的 Kafka offset，以及幂等的汇总批次 |
| 查询 | 最终一致，约落后 5 秒 | 频繁 flush 与短 TTL |
| 原始数据 | 重放的权威来源 | S3 |

</div>

从手机到像素做到绝对的 exactly-once，要增加大量机制，换来的差别没有人看得出来。上面的组合已经让重复非常少见，漏网的部分可以用 S3 重放来修复。

## 高写入下的瓶颈

<div class="table-scroll" role="region" aria-label="瓶颈汇总" tabindex="0">

| 瓶颈 | 原因 | 应对 |
| --- | --- | --- |
| 热点 H3 cell | 某个地点流量极高 | 两阶段加盐聚合 |
| Kafka 热点分区 | 分区键过于集中 | 给 key 加盐，增加分区 |
| Flink state 过大 | 活跃 cell × 窗口太多 | State TTL、RocksDB state、更粗的窗口 |
| ClickHouse 小 part | 频繁的小批量插入 | 攒成大批再写入 |
| 维度爆炸 | 物化任意过滤条件 | 只支持预定义 segment |
| 查询 fanout | BBOX 太大或分辨率太高 | Planner 成本上限与更粗的层级 |
| 缓存击穿 | 热门瓦片过期 | 用 single-flight 合并请求 |

</div>

Flink state 值得多说几句，因为它会悄悄变大。每个活跃 cell 在每个未关闭的窗口里，都有一份中间结果要记住。三个办法能限制它：

- **State TTL**。10:31 的窗口已经结束，allowed lateness 也过了，就删除它的 state。
- **RocksDB state**。通过 RocksDB backend 把大部分 state 放在本地 SSD 上，内存只作缓存，避免塞满 JVM heap。
- **更粗的窗口**。如果一分钟的窗口产生太多 key，部分指标可以直接从 5 分钟或 1 小时开始。

## 故障模式

<div class="table-scroll" role="region" aria-label="故障模式" tabindex="0">

| 故障 | 影响 | 恢复方式 |
| --- | --- | --- |
| Ingestion 节点崩溃 | 无感知 | 负载均衡切换到其他实例 |
| Kafka broker 崩溃 | 分区 leader 切换 | 副本 |
| Flink worker 崩溃 | 处理暂停 | 从 checkpoint 恢复 |
| Flink 全部宕机 | Kafka 积压增长 | 重启并重放 |
| S3 writer 失败 | 原始数据落盘滞后 | 从 Kafka 重放 |
| ClickHouse 副本故障 | 查询切换到另一个副本 | 副本 |
| ClickHouse 变慢 | 缓存未命中时耗时变长 | 返回旧瓦片，降低分辨率 |
| Redis 故障 | 缓存未命中激增 | 限流保护数据库，并启用降级 |
| 热门瓦片过期 | 数据库负载激增 | Single-flight |
| 错误的聚合版本上线 | 结果错误 | 重放原始事件，替换分区 |
| 迟到事件 | 近期计数短暂偏低 | 修正增量 |
| Region 故障 | 本地服务不可用 | DNS 或全局 failover |

</div>

这些恢复手段大多离不开 Kafka 和 S3。只要其中一处还有原始事件，任何汇总都能重建。

## 系统的上限在哪里

API 服务器是最容易的部分。决定这套设计能扩展多远的，是三件事。

**聚合热点 key**。一个 cell 收到的流量，可能超过单个 task 的处理能力。两阶段聚合把它分散开。

**汇总基数**。100 亿条事件并不可怕，更危险的是 `(metric × segment × cell × bucket)` 有多少种不同组合，因为每种组合都是一行存储。限制分辨率、segment 和保留时间，才能控制住它。

**查询 fanout**。超大的 BBOX、很高的分辨率、很长的时间范围，这样一条查询的成本可能超过其他所有流量之和。Planner 先估算成本，再降低分辨率，仍然放不下的就拒绝。

其余的设计来自几条规则。原始事件从不直接服务地图。空间索引要用 H3 这样有层级的结构。视野越大、历史越长，分辨率越粗。Kafka 吸收写入，Flink 压缩数据，ClickHouse 只接收成批的汇总。缓存保存固定瓦片。S3 保存真相，精确分析走自己的链路。

代价是精度。一年前的地图无法按分钟拆开，没有预先规划的过滤条件要等导出，最新的数字会晚几秒。换来的是，一张建立在每天 100 亿条事件之上的地图，每次只需读几千行。

## 延伸阅读

- [H3 cell statistics](https://h3geo.org/docs/core-library/restable/)，各分辨率的平均面积与边长。
- [H3 indexing](https://h3geo.org/docs/highlights/indexing/)，介绍父子关系与近似包含。
- [ClickHouse SummingMergeTree](https://clickhouse.com/docs/reference/engines/table-engines/mergetree-family/summingmergetree)，说明行在何时、如何相加。
- [ClickHouse insert strategy](https://clickhouse.com/docs/concepts/best-practices/selecting-an-insert-strategy)，官方推荐的批量大小。
- [ClickHouse partition operations](https://clickhouse.com/docs/reference/statements/alter/partition)，包括 `REPLACE PARTITION`。
- [Timely stream processing in Flink](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/)，介绍事件时间与 watermark。
- [deck.gl H3HexagonLayer](https://deck.gl/docs/api-reference/geo-layers/h3-hexagon-layer) 与 [HeatmapLayer](https://deck.gl/docs/api-reference/aggregation-layers/heatmap-layer)，对应两种客户端渲染方式。
