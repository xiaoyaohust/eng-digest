---
title: "Google Maps 系统设计：地图瓦片、路线规划与实时路况"
description: "为 10 亿日活用户设计地图与导航系统：矢量瓦片放在 CDN，路网常驻内存做多层算路，GPS 流在三分钟内更新道路速度。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/google-maps.zh-CN.png"
  alt: "Google Maps 系统设计。瓦片放 CDN，路网放内存，GPS 点经流处理变成实时道路速度。"
  width: 1200
  height: 630
---

一位司机在西雅图打开地图，查询去纽约的路线，然后出发。屏幕要在一瞬间铺满街道。路网有上亿条路段，路线仍要在 300 ms 内返回。到达时间要反映三分钟前刚形成的拥堵，而这份数据来自同一条路上的其他手机。

这是三个系统，瓶颈各不相同。**看地图是带宽问题，算路线是计算问题，收集路况是写入问题**。把它们塞进同一套服务和数据库，三件事都做不好。本文的设计遵循一条分工：瓦片放 CDN，路网放内存，GPS 点走流处理。GPS 点只有一个用途，就是变成路段的通行时间，因此从不写入在线数据库。

这是一套系统设计方案，不代表 Google Maps 的实际内部实现。

## 需求与边界

用户能浏览地图、规划驾车路线、边开边导航，路线和到达时间要反映实时路况。规模是 10 亿 DAU。

<div class="table-scroll" role="region" aria-label="功能范围" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0.1 浏览地图 | 用户拖动、缩放时，屏幕很快显示对应区域的地图。 |
| P0.2 规划路线 | 输入起点和终点，返回最多三条驾车路线、转弯指令和预计到达时间（ETA）。 |
| P0.3 实时路况 | 导航中的手机上传 GPS，系统算出每条路当前的速度，用于算路、算 ETA 和显示拥堵颜色。 |
| P1.1 导航刷新与重算 | 行驶途中持续更新 ETA，走错路时马上给出新路线，前方变堵时建议改道。 |
| P1.2 地点搜索 | 把“星巴克”或一个街道地址变成坐标。 |
| P2.1 地图数据发布 | 定期发布新修的路和改名的街道，出错能回滚。 |
| P2.2 事故与封路 | 接收用户或官方上报的封路，几分钟内让路线绕开。 |
| P3 不在范围内 | 公交与步行、街景、卫星图、商家评论、离线地图下载、多途经点、室内地图、位置历史时间线。 |

</div>

### 三个会改变设计的答案

<div class="table-scroll" role="region" aria-label="边界决策" tabindex="0">

| 问题 | 本文的假设 | 如果答案相反 |
| --- | --- | --- |
| 路线要反映实时路况吗？ | 要，延迟在几分钟内。 | 改用收缩层次（CH），查询更快，整条流处理链路也可以去掉。 |
| 要保存每个用户的位置历史吗？ | 不要，位置只用来计算路况。 | 增加一张按 `(user_id, day)` 分区的 Cassandra 表，见 P0.3。 |
| 底图用矢量还是图片？ | 道路底图用矢量瓦片。 | 用图片时，存储从 TB 级变成 PB 级，每种样式都要存一整份。 |

</div>

第二个答案同时省掉了一个高写入集群和一份隐私风险。第三个答案决定了存储是约 1 TB 的矢量瓦片，还是约 100 PB 的图片。

### 服务目标

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 属性 | 目标 |
| --- | --- |
| 地图加载 | CDN 命中时，单张瓦片 P95 100 ms |
| 算路延迟 | P95 300 ms，P99 1 s，跨国长途也一样 |
| 路况新鲜度 | 从车辆经过到影响算路，P95 3 分钟 |
| ETA 准确度 | 与实际用时相比，误差中位数在 10% 以内 |
| 可用性 | 看地图和算路 99.99%。路况链路 99.9%，中断时退回历史速度 |
| 持久性 | 地图数据不能丢。单个 GPS 点可以丢。 |
| 省电省流量 | 导航中每 15 秒最多上传一次 |
| 隐私 | 路况只使用匿名数据，任何对外结果都不能还原单个人的行程 |

</div>

ETA 误差和 99.99% 是本文自行设定的目标。按它们规划容量之前，先和产品负责人确认。

## 日活 10 亿时的容量

<figure>
  <a href="/images/system-design/google-maps/capacity-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/capacity-zh.svg" width="420" height="746" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="10 亿 DAU 的峰值负载。每秒 350 万次瓦片请求、88 GB/s 带宽，经 99% CDN 命中后源站只剩 35K/s。每秒 1,050 万个 GPS 点按 15 秒一批变成 700K 次上报。ETA 刷新 175K/s，是算路 35K/s 的 5 倍。矢量瓦片 1 TB，图片 100 PB。123 GB 路网装进 256 GB 单机，1 GB 全量权重每分钟只变 25 MB。" /></a>
  <figcaption>图 1. CDN 挡下 99% 的瓦片请求，批量上报让每 15 次位置写入减少 14 次，刷新 ETA 的次数是算路的 5 倍。全球驾车路网能装进一台机器。</figcaption>
</figure>

估算基于以下假设：

- 10 亿 DAU，平均每人每周导航 35 分钟，导航中每秒采一个 GPS 点。
- 每人每天算 1 次路线，另有 100 张瓦片未命中手机本地缓存，每张约 25 KB。
- 用户分布在全球各时区，峰值按平均值的 3 倍计算。

### 流量与带宽

<div class="table-scroll" role="region" aria-label="流量估算" tabindex="0">

| 项目 | 计算 | 平均 | 峰值 |
| --- | --- | --- | --- |
| GPS 点 | 10 亿 × 2,100 s ÷ 604,800 s | 3.5M/s | 10.5M/s |
| 位置上报 | 每 15 个点一批 | 230K/s | 700K/s |
| 同时导航人数 | 每人每秒一个点，因此等于点数 | 350 万 | 1,050 万 |
| 算路请求 | 10 亿 ÷ 86,400 s | 12K/s | 35K/s |
| 刷新 ETA | 同时导航人数 ÷ 60 s | 58K/s | 175K/s |
| 瓦片请求 | 1,000 亿 ÷ 86,400 s | 1.2M/s | 3.5M/s |
| 瓦片带宽 | 瓦片请求数 × 25 KB | 30 GB/s | 88 GB/s，约 700 Gbps |

</div>

瓦片占了绝大部分带宽，而看同一个地方的人需要的是同一份字节。这部分流量应该交给 CDN。命中率达到 99% 时，源站只剩 35K 请求/s。

刷新 ETA 的次数是算路的 5 倍。如果每次刷新都重新算路，算路集群要扩大到原来的 6 倍。因此刷新必须比算路便宜得多，P1.1 会说明做法。

### 存储

<div class="table-scroll" role="region" aria-label="存储估算" tabindex="0">

| 数据 | 计算 | 大小 |
| --- | --- | --- |
| 矢量底图 | OpenStreetMap 全球瓦片约 120 GB，数据更丰富，按 10 倍计算 | 约 1 TB |
| 图片底图（对比） | 按预渲染图片估算 | 约 100 PB |
| 全球路网 | 6,400 万 km × 2 个方向 ÷ 每段 250 m | 约 5 亿条有向路段 |
| 一份通行时间 | 5 亿 × 2 字节 | 1 GB |
| 每分钟路况增量 | 约 500 万条明显变化的路段 × 5 字节 | 25 MB |
| GPS 原始点 | 3.5M/s × 86,400 s × 约 30 字节 | 约 9 TB/天，只在 Kafka 保留 24 小时 |

</div>

矢量底图的体积以 Protomaps 全球文件为起点。它只存到 zoom 15，更深的级别由手机自己画。道路总长来自 CIA World Factbook。

路网比多数人想象的小。开源引擎 OSRM 加载全球驾车路网约需 123 GB 内存，一台 256 GB 的机器就能装下。算路时不必从远端存储拉取路网片段，P0.2 的整个设计都建立在这一点上。

## 架构与三条链路

<figure>
  <a href="/images/system-design/google-maps/architecture-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/architecture-zh.svg" width="420" height="890" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="三条链路。看地图从客户端到 CDN 和对象存储。算路与搜索经 API Gateway 到达带内存路网和 Redis 会话的 Routing Service，或 Search Service 与 OpenSearch。GPS 上报经 Location Ingest 跨过异步边界，进入 Kafka、Flink 和对象存储中的路况文件，再由 Routing Service 加载。每周运行的 Map Build Pipeline 读取 PostgreSQL，写出新版瓦片和路网。" /></a>
  <figcaption>图 2. 实线为同步，虚线为异步。GPS 上报只等到 Kafka 收下为止，边界以下的工作都在后台完成。</figcaption>
</figure>

- **看地图是同步链路**。手机请求 CDN，未命中时 CDN 再去对象存储取。这条路径上没有任何自建在线服务。
- **算路线是同步链路**。手机调用 API Gateway，Routing Service 在内存里算完返回，不查数据库。地点搜索经同一个网关到达 Search Service 和 OpenSearch。
- **收集路况是异步链路**。GPS 点从手机经 Location Ingest、Kafka 和 Flink 变成路况文件，再由 Routing Service 加载。用户从不等待这条链路。

每周运行一次的 Map Build Pipeline 读取道路数据和 PostgreSQL 中的真相数据，把新版瓦片和路网写入对象存储。

<div class="table-scroll" role="region" aria-label="组件职责" tabindex="0">

| 组件 | 职责 | 出错时 |
| --- | --- | --- |
| CDN | 缓存并分发瓦片 | 切换到备用 CDN，手机先显示本地缓存 |
| Object Storage | 存放瓦片、路网文件和每分钟的路况文件 | 已加载数据的机器继续工作，只是不再更新 |
| Routing Service | 把整个大区的路网常驻内存，计算路线和 ETA | 换一台机器重试，每台数据都相同 |
| Search Service 与 OpenSearch | 搜索地址和地点 | 无法搜索，用户仍可在地图上选点导航 |
| Redis | 保存进行中的导航会话 | 手机带着当前位置重新算一次 |
| Location Ingest | 校验、限流、写入 Kafka 并立即返回 | 丢掉部分 GPS 点，路况变稀疏 |
| Kafka `location-points` | 缓冲 GPS，按行程分区 | 路况延迟，手机端丢弃过旧的点 |
| Traffic Pipeline（Flink） | 把 GPS 点贴到路上，计算每条路段的速度 | 路况变旧，逐渐退回历史速度 |
| Map Build Pipeline | 每周生成新版瓦片和路网 | 继续使用旧版本 |
| PostgreSQL | 地点、事故和发布版本的唯一真相 | 无法修改，读路径不受影响 |

</div>

放一个 Kafka 有三个理由。高峰期 Flink 变慢时，不会拖住手机的上传。同一行程的点必须按顺序处理，分区正好提供顺序。同一份数据还要用于历史速度统计和新路发现。

## 数据模型与存储选型

先看数据，再选存储。

<div class="table-scroll" role="region" aria-label="数据集与存储" tabindex="0">

| 数据 | 大小 | 怎么读 | 放在哪里 |
| --- | --- | --- | --- |
| 底图瓦片 | 约 1 TB，每周更新 | 按坐标取一个文件 | 对象存储与 CDN |
| 路网 | 百 GB 级，每周更新 | 在图上随机访问，每次查询几千个点 | 文件，加载进内存 |
| 路况 | 每分钟一批 | 每台算路机器都需要全部 | 文件，加载进内存 |
| 地点 | 2 亿行，约 200 GB | 按文字和距离搜索 | PostgreSQL 与 OpenSearch |
| 导航会话 | 1,050 万 × 2 KB，约 20 GB | 按 ID 每分钟读一次 | Redis |
| 事故与发布版本 | 很小 | 按路段或状态查询 | PostgreSQL |

</div>

最大的两份数据都是生成一次、反复读取的文件，放进数据库没有任何好处。

### 对象存储里的文件

```text
tiles/{tileset_version}/{z}/{x}/{y}.mvt    vector tile, never modified after release

graph/{region}/{graph_version}/
  nodes.bin        node -> position of its first outgoing edge
  edges.bin        edge_idx -> to_node, length_m, road_class, segment_id
  cells.bin        cells each node belongs to, boundary nodes of each cell (P0.2)
  profiles.bin     segment_id -> free-flow speed, historical speed curve number
  geometry.bin     edge_idx -> polyline and road name, kept on local SSD
  snap_index.bin   spatial index: coordinate -> nearby edge_idx

traffic/{region}/{minute}.bin              changed segments only, full copy every 10 minutes
  segment_id, speed_kmh, confidence, flags(CLOSED)
```

- **`region` 是能开车连通的大区**，例如美洲、欧亚非、大洋洲。路线不会跨大区，一次算路只需要一台机器。
- **`segment_id` 是稳定编号，`edge_idx` 是数组下标**。每次重建路网，`edge_idx` 都会变，`segment_id` 尽量保持不变。路况、事故和会话都用 `segment_id` 引用道路，机器加载数据时再换成 `edge_idx`。
- **历史速度只存曲线编号**。一周有 2,016 个 5 分钟时段，5 亿条路段各存一条曲线约需 1 TB。许多曲线形状几乎相同，聚类成几万条典型曲线后，每段只存一个编号，约 2 GB。

### Routing Service 的内存结构

```text
edges[]            read-only, replaced with each graph_version
weight[edge_idx]   travel time, updated every minute
                   two copies in rotation, one in use and one being written
clique[cell]       shortest time from each entry to each exit of a cell
                   derived from weight, with the same two copies in rotation
```

### PostgreSQL 表

```sql
CREATE TABLE places (
  place_id      BIGINT PRIMARY KEY,
  name          TEXT,
  names         JSONB,            -- names in other languages and aliases
  address       TEXT,
  lat           DOUBLE PRECISION,
  lng           DOUBLE PRECISION,
  category      TEXT,
  popularity    REAL,
  status        TEXT,             -- OPEN | CLOSED
  updated_at    TIMESTAMPTZ
);

CREATE TABLE releases (
  kind          TEXT,             -- TILESET | GRAPH
  region        TEXT,             -- 'global' for TILESET
  version       TEXT,
  status        TEXT,             -- BUILDING | VALIDATED | CANARY | ACTIVE | RETIRED
  rollout_pct   INT,
  created_at    TIMESTAMPTZ,
  PRIMARY KEY (kind, region, version)
);
CREATE UNIQUE INDEX releases_one_active
  ON releases (kind, region) WHERE status = 'ACTIVE';

CREATE TABLE incidents (
  incident_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  region        TEXT,
  segment_id    BIGINT,           -- directed, so a two-way closure is two rows
  type          TEXT,             -- CLOSURE | ACCIDENT | HAZARD
  status        TEXT,             -- REPORTED | CONFIRMED | CLEARED
  source        TEXT,             -- USER | OFFICIAL
  created_at    TIMESTAMPTZ DEFAULT now(),
  updated_at    TIMESTAMPTZ DEFAULT now(),
  expires_at    TIMESTAMPTZ
);
CREATE UNIQUE INDEX incidents_open
  ON incidents (segment_id, type) WHERE status <> 'CLEARED';

CREATE TABLE incident_reports (
  incident_id   BIGINT,
  user_id       BIGINT,
  PRIMARY KEY (incident_id, user_id)
);
```

### Redis 会话与搜索索引

```text
Redis
  nav:{session_id}   hash, TTL 2 hours, renewed on every access
    region, graph_version, dest, eta
    segments         compressed list of segment_id, 1 to 2 KB

OpenSearch
  places             index sharded by place_id
    name (tokenized, with prefixes), address, category,
    location (geo_point), popularity, status
```

### 算路用什么算法

<div class="table-scroll" role="region" aria-label="算路算法对比" tabindex="0">

| | A* | CH（收缩层次） | MLD / CRP（选择） |
| --- | --- | --- | --- |
| 思路 | 朝终点方向搜索 | 预先加入捷径边 | 把路网切成 cell，预先算好穿过每个 cell 的时间 |
| 长途查询 | 要访问几百万个点，太慢 | 最快 | 毫秒级，约比 CH 慢 5 倍 |
| 路况更新 | 立即生效 | 要重新预处理，全球需几小时到十几小时 | 只重算权重，几秒到一分钟 |
| 内存 | 只有路网 | 路网加捷径 | 路网加少量 cell 数据 |

</div>

决定因素是路况每分钟都在变。CH 的捷径依赖当前权重，权重一变，捷径就要重做。多层 Dijkstra（MLD，论文中称为 CRP，即可定制路线规划）把“怎么切”和“每条边的代价”分开处理。切分只看路网形状，每周做一次。权重变化时，只需重算穿过各个 cell 的时间。

CRP 论文给出的数字是几秒处理完一套新权重，这一方法曾用于 Bing Maps。OSRM 维护者提到，更新北美路况约需 1 分钟，查询比 CH 慢约 5 倍。如果不需要实时路况，我会选 CH。

我写了一个小实现来核对这个判断。测试用 419 万个点、1,479 万条边的模拟路网，单线程，400 组随机起终点。MLD 与 Dijkstra 的结果全部一致。这些数字只用来说明数量级。

<div class="table-scroll" role="region" aria-label="算路实测" tabindex="0">

| 操作 | 平均耗时 | 访问的点 |
| --- | --- | --- |
| Dijkstra | 349 ms | 198 万 |
| A* | 134 ms | 70 万 |
| MLD | 4.7 ms | 3,700 |
| MLD，重算全部权重 | 6.7 s | 不适用 |
| MLD，只重算受影响的 cell（1% 的最小 cell 有变化） | 2.8 s | 不适用 |

</div>

### 路网常驻内存，还是按需拉取 routing tiles

<div class="table-scroll" role="region" aria-label="路网加载方式对比" tabindex="0">

| | 整个大区常驻内存（选择） | 路网切块，用到时从对象存储拉取 |
| --- | --- | --- |
| 单次算路 | 只访问内存 | 长途要拉几百块，第一次很慢 |
| P99 | 稳定 | 取决于缓存是否命中 |
| 每台机器 | 需要 256 GB 内存 | 内存小，便宜 |
| 启动 | 加载需要几分钟 | 很快 |
| 适合 | 请求量大的服务端 | 手机离线导航，或很少有人使用的地区 |

</div>

很多资料推荐按需加载，理由是全球路网装不进内存。按前面的存储估算，这个前提不成立。切块仍然适合发布和离线下载，在线算路用不上它。

### 实时路况放在哪里

<div class="table-scroll" role="region" aria-label="路况存储对比" tabindex="0">

| | 每分钟一个文件（选择） | Redis | Cassandra |
| --- | --- | --- | --- |
| 算路时怎么用 | 下载 25 MB，整体更新 | 每次算路查几千条边 | 每次算路查几千条边 |
| 每条路线的网络请求 | 0 | 几十次批量读 | 几十次批量读 |
| 更新的瞬间 | 整份切换，一条路线看到的数据一致 | 新旧值混在一起 | 新旧值混在一起 |
| 查一条路段的历史 | 扫描文件，慢 | 不支持 | 按路段和时间查，很快 |
| 运维 | 没有新组件 | 一套高吞吐集群 | 一套高写入集群 |

</div>

算法每次要访问几千条边，而且每台机器最终都需要全部路况，直接推送整份数据比逐条查询合适。Cassandra 适合另一种需求，例如在产品页面上展示一条路过去 24 小时的速度曲线。目前没有功能读取这份数据，所以不建这张表。

### 导航会话放在哪里

<div class="table-scroll" role="region" aria-label="会话存储对比" tabindex="0">

| | Redis（选择） | DynamoDB | 手机自己携带 |
| --- | --- | --- | --- |
| 175K 读/s | 轻松 | 能做到，按请求付费更贵 | 不需要 |
| 数据丢失 | 可能丢，重算一次即可 | 不丢 | 手机不丢就不丢 |
| 多设备、分享行程 | 支持 | 支持 | 不支持 |
| 每次刷新上传 | 一个 ID | 一个 ID | 1 到 2 KB 的路线 |

</div>

丢失会话的代价只是重算一次路线，不值得为持久性付费。如果没有分享行程和车机同步，我会选最后一列，让服务端完全无状态。

### 地点搜索用什么引擎

<div class="table-scroll" role="region" aria-label="搜索引擎对比" tabindex="0">

| | PostgreSQL（PostGIS 与 pg_trgm） | OpenSearch（选择） |
| --- | --- | --- |
| 附近的加油站 | 空间索引很好用 | 能做 |
| 边输入边提示、拼写容错 | trigram 能覆盖一部分 | 内置前缀、模糊和多语言分词 |
| 文字、距离、热度综合排序 | 先取大量候选，再在应用里打分 | 一次 `function_score` 查询完成 |
| 数据同步 | 没有 | 从 PostgreSQL 同步，延迟几秒 |

</div>

决定因素是综合排序和多语言分词。PostgreSQL 仍是地点的唯一真相，OpenSearch 索引随时可以据此重建。如果只有一个国家、几百万个地点，单用 PostgreSQL 就够了。

### 一致性边界

<div class="table-scroll" role="region" aria-label="一致性汇总" tabindex="0">

| 数据 | 一致性 | 原因 |
| --- | --- | --- |
| 一次算路用到的路网和权重 | 必须是同一版本 | 混用会算出断头路或错误时间 |
| 不同机器之间的路况 | 允许相差一分钟 | 用户感觉不到 |
| GPS 点 | 可以丢，也可以重复 | 它们汇成统计量，样本足够多 |
| 地图版本切换 | 一个 PostgreSQL 事务 | 同一时刻只能有一个生效版本 |
| 地点搜索 | 延迟几秒 | 新店晚几秒出现没有影响 |

</div>

## 外部 API

### 地图

```http
GET /v1/map/manifest                          (cached for 5 minutes)
200 { "tileset_version": "t2026w52",
      "tile_url": "https://tiles.example.com/t2026w52/{z}/{x}/{y}.mvt",
      "traffic_url": "https://tiles.example.com/traffic/{z}/{x}/{y}.mvt",
      "max_zoom": 15 }

GET https://tiles.example.com/t2026w52/12/656/1430.mvt    (CDN, cached for 1 year)
```

### 路线与导航

```http
POST /v1/routes
{ "origin": {"lat": 47.61, "lng": -122.33},
  "destination": {"place_id": 7712},
  "departure_time": "now", "avoid": ["TOLLS"] }
200 { "routes": [ {
        "duration_s": 1520, "distance_m": 18400, "polyline": "...",
        "steps": [ { "instruction": "RIGHT", "road": "Pine St", "distance_m": 320 } ],
        "route_token": "<signed: graph_version + segments>" } ] }

POST /v1/navigation-sessions
{ "route_token": "..." }
200 { "session_id": "n-81f3" }

GET /v1/navigation-sessions/n-81f3/eta?passed_segments=57
200 { "remaining_s": 940, "better_route": null, "next_refresh_s": 60 }

POST /v1/navigation-sessions/n-81f3/reroute
{ "location": {...}, "heading": 270 }
```

- **算路用 POST**。起终点是敏感信息，放进 URL 会被各层日志记录。算路结果也几乎无法缓存，P0.2 会解释原因。
- **`route_token` 携带整条路线**。其中是经过签名的 `graph_version` 和路段列表。用户看到三条路线只选一条，服务端没有必要提前把三条都存下来。签名可以防止客户端提交被篡改的路线。

### 位置、搜索与事故上报

```http
POST /v1/location-batches
{ "trip_id": "<random, new for every trip>", "seq": 41,
  "points": [ { "t": 0, "lat": ..., "lng": ..., "speed": 13.2, "heading": 88, "acc": 6 } ] }
202

POST /v1/places/search
{ "query": "starb", "near": {...}, "autocomplete": true }

POST /v1/incidents
{ "location": {...}, "heading": 90, "type": "CLOSURE" }
```

<div class="table-scroll" role="region" aria-label="状态码" tabindex="0">

| 状态码 | 含义 | 客户端动作 |
| --- | --- | --- |
| `202` | GPS 批次已收下，不保证处理 | 删除本地这一批 |
| `404 NO_ROUTE` | 两点之间开车无法到达 | 建议换一种交通方式 |
| `409 GRAPH_EXPIRED` | 会话使用的路网版本已下线 | 从当前位置重新算路 |
| `429` / `503` | 过载 | GPS 批次直接丢弃，算路请求退避重试 |

</div>

## P0.1 浏览地图

屏幕可以停在任何位置、任何缩放级别，组合无穷无尽。服务器按请求现画，既算不过来，也没法缓存。每秒 350 万次请求、700 Gbps 带宽，也不该由自己的机器来扛。

预先把世界切成固定网格的瓦片，每张有唯一编号 `(z, x, y)`。手机自己算出屏幕需要哪几张，直接向 CDN 取。瓦片里存的是道路和建筑的几何数据，由手机画出来。

<figure>
  <a href="/images/system-design/google-maps/tiles-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/tiles-zh.svg" width="420" height="864" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="瓦片 11/328/715 分成四张子瓦片，其中包括西雅图的 12/656/1430。子瓦片到达前，先放大上一级垫底。查找顺序为内存、磁盘、CDN、对象存储。底图缓存 1 年，路况图层缓存 60 秒。新版本按 1%、5%、20%、100% 分批切换，配合热门预热和 ETag 304。" /></a>
  <figcaption>图 3. 子瓦片加载期间由上一级瓦片垫底。底图和路况图层各有缓存时间，版本切换分批进行，源站不会一次承受全部流量。</figcaption>
</figure>

### 从坐标到瓦片

1. App 启动时取 manifest，得到当前的 `tileset_version` 和 URL 模板。
2. 手机根据中心点、缩放级别和屏幕大小，算出需要的瓦片，通常是 10 到 30 张：

```text
n = 2^z
x = floor( (lng + 180) / 360 * n )
y = floor( (1 - asinh(tan(lat)) / pi) / 2 * n )      -- lat in radians

Seattle (47.606, -122.332), z = 12   ->   x = 656, y = 1430
```

3. 依次查内存缓存、磁盘缓存和 CDN。CDN 未命中时，由 CDN 中间层合并相同请求，只向对象存储取一次。
4. 瓦片到达之前，手机把上一级瓦片 `(z-1, x/2, y/2)` 放大 2 倍显示。用户看到地图由模糊变清晰，不会看到白屏。
5. 拖动时，手机大约每 100 ms 重新计算一次瓦片集合。先取屏幕中间的瓦片，取消已移出屏幕的请求，并预取移动方向上的下一列。

查找瓦片不涉及任何数据库查询。URL 中的路径就是对象存储的 key。

### 矢量瓦片还是图片瓦片

<div class="table-scroll" role="region" aria-label="矢量与图片瓦片" tabindex="0">

| | 图片（PNG） | 矢量（选择） |
| --- | --- | --- |
| 全球存储 | 约 100 PB，每种样式一份 | 约 1 TB，所有样式共用 |
| 夜间模式、换语言 | 重新下载一套图片 | 切换本地样式文件 |
| 旋转、放大 | 会变糊 | 始终清晰 |
| 手机负担 | 低，只贴图 | 高，GPU 要画图形、排文字 |

</div>

差距来自两点。图片的每一级缩放都要单独存，级别每加 1，瓦片数量乘 4。矢量瓦片只存到 zoom 15，再往上由手机放大。卫星图无法矢量化，仍然用图片。

### 切换版本时避免缓存雪崩

版本号是 URL 的一部分，旧版本的瓦片永不修改。更新时只改 manifest 里的版本号，手机最多 5 分钟后开始请求新 URL。同一屏的瓦片来自同一版本，道路在瓦片边界不会错位。

这条规则带来一个陷阱。所有 URL 在同一瞬间改变，CDN 命中率降到零，每秒 350 万次请求全部打到源站，是平时的 100 倍。三项措施可以避免：

- **分批切换**。manifest 按用户哈希返回新版或旧版，依次放到 1%、5%、20%、100%，用一到两天完成。
- **提前预热**。根据访问日志找出最热的瓦片，切换前先推到 CDN。城市和主干道的少量瓦片覆盖了大部分请求。
- **没变的内容不重复传输**。ETag 是内容哈希。手机带上旧版同一张瓦片的 ETag，内容没变就收到 `304`。这一条节省用户流量，不会减少回源次数。

封路这类紧急变化不等瓦片发布，走路况图层，见 P2.2。

### 为什么网格用 z/x/y

`z/x/y` 网格与屏幕像素对齐，每放大一级，一张瓦片正好分成四张，上一级瓦片因此可以用来垫底。Geohash 每级分成 32 格，格子是比例不一的长方形。H3 的格子是六边形。两者都拼不成一块屏幕，更适合做“附近有什么”这类查询的索引。

### 拥堵颜色单独成层

拥堵颜色是独立的瓦片层 `traffic/{z}/{x}/{y}`，TTL 为 60 秒，由一个小服务根据最新的路况文件生成。如果和底图合成一张，底图的缓存时间也只能降到 60 秒。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="浏览地图的失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| CDN 某地区故障 | 该地区地图空白 | manifest 切换到备用 CDN 域名，手机重试时使用 |
| 源站被回源请求打满 | 新区域加载缓慢 | CDN 中间层合并请求，对象存储按前缀分散，回源限流 |
| 发布了错误版本 | 用户看到错误地图 | manifest 指回旧版本。旧瓦片还在，几分钟即可恢复 |
| 手机没有网络 | 看不到新区域 | 显示已缓存的瓦片，导航开始时预先下载沿途瓦片 |

</div>

读流量由 CDN 水平扩展，这里的约束是成本。省钱的办法是让手机本地命中更多，并减小瓦片体积。源站约承担 35K 请求/s。对象存储的每个分区前缀至少支持 5,500 次读/s，瓦片按 `z/x` 天然分散，十几个前缀就够。

## P0.2 规划路线

从西雅图开到纽约，要在上亿条路段里找出最快的一条，300 ms 内返回，而权重每分钟都在变。普通最短路搜索要访问几百万个路口，太慢。预先算好所有答案也行不通，路况一变就全部作废。

MLD 把路网切成多层 cell，预先算好从 cell 的每个入口到每个出口要多久。长途路线直接穿过中间的 cell，不看里面的小路。路况变化时，只重算受影响的 cell。

<figure>
  <a href="/images/system-design/google-maps/routing-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/routing-zh.svg" width="420" height="884" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="起点和终点附近在小 cell 内精细搜索，中间的大 cell 各查一次 clique 直接跨过。419 万点实测中 Dijkstra 349 ms，A* 134 ms，MLD 4.7 ms。路况更新写入备用的 weight 和 clique，再切换一个指针。实时速度权重 alpha 在 30 分钟内为 1，随后线性下降，90 分钟时降到 0。" /></a>
  <figcaption>图 4. 只有两端需要精细搜索。更新路况时先写好另一份权重和 clique，再一起切换。路段离现在越远，当前实时速度的占比越低。</figcaption>
</figure>

搜索在起点和终点附近逐条路进行，离两端越远，用的 cell 越大。人开车也是这样：先出小区，上高速，快到了再看小路。

### 切分、定制、查询

<div class="table-scroll" role="region" aria-label="MLD 三个阶段" tabindex="0">

| 阶段 | 做什么 | 多久一次 | 产物 |
| --- | --- | --- | --- |
| 切分 | 把路网切成 4 到 5 层 cell，尽量沿河流和铁路切，让跨越边界的路最少 | 每周，随新路网 | `cells.bin` |
| 定制 | 用当前 `weight` 算出入口到出口的时间，从小 cell 逐层算到大 cell | 每分钟，只算有变化的 cell | `clique[cell]` |
| 查询 | 从起点和终点同时搜索，直到两边相遇 | 每次请求 | 一条路线 |

</div>

### 一次算路请求

1. Gateway 按起点坐标选择大区，把请求转发给该大区任意一台 Routing Service。
2. **贴到路上**。用 `snap_index` 找出起点 50 米内的边，结合车头方向缩小到几个候选。终点同样处理。
3. **固定版本**。记下当前 `weight` 和 `clique` 的版本，整个查询只用这一份。
4. **搜索**。对每个点 `v`，先判断能用第几层。一个 cell 既不含起点也不含终点，就可以整个跨过。取满足条件的最高层：

```text
level(v) = max l such that  cell(v, l) != cell(start, l)
                       and  cell(v, l) != cell(end, l)

if level(v) == 0:
    for edge in out_edges(v):            relax(edge.to,  dist[v] + weight[edge])
else:
    c = cell(v, level(v))
    for exit in boundary(c):             relax(exit,     dist[v] + clique[c][v][exit])
    for edge in out_edges(v) leaving c:  relax(edge.to,  dist[v] + weight[edge])

stop when  forward_min + backward_min >= best_so_far
```

5. **展开**。在路线跨过的每个 cell 内部再搜一次，还原出具体的边。
6. **找备选路线**。双向搜索还会得到经过其他点的较短路线。去掉与最优路线重合超过 80% 的，或慢 25% 以上的，最多保留两条。
7. **计算 ETA**。对这三条路线，按到达每条路段的时刻重新估算时间，再排序。
8. 从 `geometry.bin` 读取折线和路名，合并成转弯指令后返回。

### 为什么 A* 不够

A* 排除了方向相反的路，仍要查看沿途每一条小路。在我的测试里，它访问的点约为 Dijkstra 的三分之一，MLD 约为千分之二。A* 适合同城短途。用它做主算法，P99 会由长途请求决定。

### 查询进行中如何切换权重

`weight` 和 `clique` 各有两份。后台任务把新路况写入备用的一份，重算其中的 clique，然后切换指针。已经在执行的查询继续用旧的一份，等最后一个查询结束后再回收。

**`weight` 和 `clique` 必须一起切换**。我试过只更新 `weight`、不重算 `clique` 的省事做法，40 次查询里有 21 次结果错误。

### 现在的路况不等于到达时的路况

两小时后才会到的那条路，现在可能很堵，到时已经畅通。把当前速度套用到整条路线，是 ETA 最常见的错误。30 分钟内到达的路段用实时速度，90 分钟以后到达的用历史曲线，中间按比例混合：

```text
t      = expected arrival at this segment - now
alpha  = 1                      if t <= 30 min
         (90 - t) / 60          if 30 < t < 90 min
         0                      if t >= 90 min
speed  = alpha * live_speed + (1 - alpha) * typical_speed(segment, arrival_time)
```

用模型预测更准。Google 公开介绍过一种做法：把相邻路段组成 supersegment，用图神经网络（GNN）结合实时与历史路况预测未来的通行时间。模型只给最后三条候选路线打分。它不能放进搜索，因为搜索要访问几千条边。

对于“明早 8 点出发”，用历史速度预先准备固定的权重：工作日和周末各 24 小时，共 48 套。每套几 GB，放在一组专用机器上。请求按出发时刻选一套，查询代码完全相同。

### 转弯限制与单行道

单行道就是只有一个方向的边。转弯限制不能只记在路口上，因为能否左转取决于从哪条路过来。解决办法是边图（edge-based graph）。每条有向的路变成一个点，每个允许的转向变成一条边。禁止的转弯没有对应的边，转弯耗时也可以加在其余的边上。图会大几倍，前面的 123 GB 已经包含了这部分。

### 为什么不缓存算路结果

命中率会很低。起终点是精确坐标，几乎不会重复，路况每分钟又会变。坐标取整能让命中率高一些，但起点可能落到马路对面，第一条指令就错了。算一次路只要 10 到 20 ms，缓存省不下多少。值得缓存的是地点搜索结果。

### 改道时避免来回振荡

如果所有人都被导到同一条小路，小路也会堵。车流随后来回摆动：A 堵了都去 B，B 堵了又都回 A。三项措施可以抑制振荡。至少能省 2 分钟或 5% 才建议改道。统计已被导航到某条路段的车辆数，接近通行能力时提高它的预计时间。给小区道路加一个固定惩罚，这也能减少过境车流扰民。

### 高架桥下的贴路

单个 GPS 点分不清桥上和桥下。导航过程中，用最近 30 秒的轨迹判断，方法与 P0.3 的贴路相同。刚打开 App 时没有轨迹，就保留几个候选同时作为起点，开出几十米后再纠正。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="算路的失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| 一台机器宕机 | 正在处理的请求失败 | Gateway 换一台重试。每台机器数据相同，也没有会话 |
| 新机器启动慢 | 扩容跟不上需求 | 把路网文件放进本地磁盘镜像，加载完并通过测试路线后才接流量 |
| 路况文件停止更新 | 用旧路况算路 | 超过 10 分钟后逐渐退回历史速度，并在响应中标记 |
| 路况文件损坏 | 全网算出离谱路线 | 加载前校验。平均速度变化超过 30% 就拒绝，保留上一份 |
| 新路网有断头路 | 某个地区无法到达 | 发布前用上万条测试路线对比新旧版本（P2.1） |
| 恶意的超长请求 | 占满 CPU | 限制访问的点数和时间，超过就返回失败 |

</div>

峰值时有 35K 次算路/s，另有约 12K 次重算/s。加上贴路、备选路线和展开，每次估计耗费 20 ms CPU，合计约 950 核。按 50% 利用率，约需 30 台 64 核机器，分散到各大区和可用区后约 60 台。

每台机器都是所在大区路网的完整副本，加机器就能线性扩展。限制在于内存和启动时间，路径上没有数据库。欧亚非的路网最大，如果继续变大，可以让同一台机器上的多个进程共享一份只读内存。

## P0.3 实时路况

峰值时，上千万台手机每秒产生 1,050 万个点。每个点都有几米到几十米的误差，点本身也不说明车在哪条路上。流水线要在 3 分钟内把它们变成每条路的当前速度。

手机每 15 秒上传一批，写入 Kafka。Flink 先用连续轨迹判断车走过哪些路段，再按路段和分钟汇总，每分钟写出一个文件。GPS 点只在 Kafka 中保留 24 小时，不会进入数据库。

<figure>
  <a href="/images/system-design/google-maps/traffic-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/traffic-zh.svg" width="420" height="1004" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="手机每 15 秒上报一批并收到 202。Kafka 按行程把点放进 512 个分区。Flink 用 HMM 和 Viterbi 贴路，按 1 分钟事件时间窗汇总并等待 30 秒迟到数据，再做平滑和隐私过滤，每分钟写出 25 MB 文件。延迟预算依次为 15、5、60、30、15、30 秒，最多约 2.6 分钟。" /></a>
  <figcaption>图 5. 原始点最终变成每分钟一个小文件。大部分延迟是有意安排的：窗口和等待迟到数据，换来足够多的车辆样本。</figcaption>
</figure>

### 从原始点到道路速度

**上传**。手机每秒采样，每 15 秒发送一批，带上 `trip_id` 和递增的 `seq`。Location Ingest 校验格式、限流，以 `key=trip_id`、`acks=1` 写入 Kafka，然后返回 `202`。

**贴路（map matching）**。Flink 按 `trip_id` 分组，保存每个行程最近的状态。对每个点找出 50 米内的候选路段，再选出整体最合理的一串：

```text
score of one candidate path =
    emission     each point should be close to its road
                 exp( -(distance / gps_error)^2 / 2 )
  * transition   consecutive points should be reachable from each other
                 exp( -| road_distance - straight_distance | / beta )

The Viterbi algorithm finds the sequence of segments with the highest score.
```

设想高速和辅路相距 15 米，单个点分不清在哪条路上。但从辅路跳到高速要绕行 2 公里才能上匝道，与 15 米的直线距离相差太远。这种跳变得分极低，整段轨迹会稳定在同一条路上。这就是 Newson 和 Krumm 提出的隐马尔可夫模型（HMM）方法。

**计算每段用时**。贴路后的轨迹给出车辆进入和离开每条路段的时刻，作业输出 `(segment_id, enter_time, length_m, travel_s, trip_id)`。

**汇总**。按 `segment_id` 重新分组，使用 1 分钟的事件时间窗口，迟到数据最多等 30 秒：

```sql
SELECT segment_id,
       SUM(length_m) / SUM(travel_s) * 3.6   AS observed_kmh,
       COUNT(DISTINCT trip_id)               AS n
FROM   traversals
GROUP  BY segment_id, TUMBLE(enter_time, INTERVAL '1' MINUTE)
HAVING COUNT(DISTINCT trip_id) >= 3

-- fewer cars, more trust in the historical speed
speed_kmh = (n * observed_kmh + 5 * typical_kmh) / (n + 5)
```

**发布与加载**。速度变化超过 10% 的路段写入 `traffic/{region}/{minute}.bin`。每台 Routing Service 每 10 秒检查一次新文件，下载后换成 `edge_idx`，更新备用的 `weight`，重算受影响 cell 的 `clique`，然后切换。

### 三分钟花在哪里

<div class="table-scroll" role="region" aria-label="新鲜度预算" tabindex="0">

| 环节 | 耗时 |
| --- | --- |
| 手机凑满一批 | 0 到 15 s |
| Kafka 与贴路 | 约 5 s |
| 1 分钟窗口 | 0 到 60 s |
| 等待迟到数据 | 30 s |
| 写文件与下载 | 约 15 s |
| 重算 clique 并切换 | 约 30 s |
| 合计 | 最多约 2.6 分钟 |

</div>

### 不建用户位置表

很多设计都有一张存用户位置的 Cassandra 表。先问谁来读它。重新算路时，手机会带上当前位置。计算路况时，作业读的是 Kafka。没有任何功能需要查询某个用户在哪里。这张表每秒要承受几十万次写入，却没有读者，还多了一个泄露隐私的途径。

如果产品要做位置历史时间线，那时再加上这张表：

```sql
-- Cassandra, only when a timeline feature needs it
CREATE TABLE location_history (
  user_id bigint,
  day     date,
  ts      timestamp,
  lat     double,
  lng     double,
  PRIMARY KEY ((user_id, day), ts)
) WITH CLUSTERING ORDER BY (ts DESC);
-- the user chooses the TTL
```

Cassandra 适合这个功能：写远多于读，每次只读一个人的一天，数据还需要 TTL。这三点都符合它的分区模型。

### 平均速度等于总距离除以总时间

两辆车经过同一条 1 公里的路。一辆时速 60 km/h，用 1 分钟。另一辆时速 20 km/h，用 3 分钟。直接平均速度得到 40 km/h。总距离除以总时间是 2 公里除以 4 分钟，即 30 km/h。用户想知道的是通过这段路要多久，平均用时 2 分钟，对应的正是 30 km/h。距离相等时，这就是调和平均。直接平均每次都会低估拥堵。

GPS 自带的瞬时速度会在另一处误导人。等红灯的车报告的速度是 0，但这条路并不堵。按进入和离开的时刻计算，等红灯的时间自然包含在内，这也是用户要花的时间。

### 没有车有两种可能

一条路没有数据，可能是畅通，也可能是封闭，因此不能把没有数据当作畅通。平时每分钟有 50 辆车的高速突然变成 0，很可能是封路。系统把它标记为可疑，交给 P2.2 确认。平时就少有车的小路用历史速度。因此每条路段还要保存该时段的正常车流量。

### 假堵车、摩托车与重复数据

2020 年，柏林一位艺术家用一辆小推车拉着 99 台手机，让 Google Maps 显示出一段拥堵。只要有一辆车正常开过，拥堵就消失了。防御措施由此而来。位置几乎重合、速度始终一致的一群设备只算一辆车。用传感器区分步行和驾车。只要有几辆车正常通过，就不判定为拥堵。新账号的权重更低，接入层可以用粗粒度的信任等级传递这一信息，无需附带 `user_id`。

摩托车能在停住的车流间穿行，混在一起会让拥堵显得很轻。按加速度和轨迹形状判断车型，汽车和摩托车分开统计。在摩托车多的国家，这一点尤其重要。

对于重复批次，Flink 为每个 `trip_id` 记住已处理的最大 `seq`，小于或等于它的直接丢弃。漏掉个别重复影响很小，因为统计的是不同 `trip_id` 的数量。选择 `acks=1` 也是同样的道理。broker 故障会丢几百毫秒的点，不影响平均速度，较低的确认级别则降低了延迟。

### 流水线中的隐私

每次导航随机生成一个 `trip_id`，`user_id` 不会和它一起写入 Kafka。每段行程去掉开头和结尾各 200 米，避免暴露住址。少于 3 个不同行程的路段不输出结果。

### 失败模式与扩展

<div class="table-scroll" role="region" aria-label="路况链路的失败模式" tabindex="0">

| 失败 | 后果 | 处理 |
| --- | --- | --- |
| Flink 处理不过来 | 路况越来越旧 | 新鲜度优先。积压超过 2 分钟时直接跳到最新位置，丢掉中间的点 |
| 手机重新联网后补传旧数据 | 旧速度混入当前路况 | 按事件时间归入窗口。迟到超过 2 分钟的数据只用于历史统计 |
| 手机重试风暴 | 入口被打满 | 上报失败不重试。丢弃这一批，15 秒后就有下一批 |
| 轨迹贴错路 | 平行道路的速度出错 | 置信度低的轨迹不参与统计 |
| 新路网改变了 `segment_id` | 路况对不上 | 发布时附带新旧 ID 对照表，切换期间两个版本都输出 |
| 整条链路中断 | 没有实时路况 | 算路退回历史速度，App 隐藏拥堵颜色 |

</div>

- **入口**每秒处理 700K 个请求，每批约 500 字节，合计约 350 MB/s。它没有状态，可以水平扩展。Kafka 用 512 个分区，每个不到 1 MB/s。
- **贴路是最耗 CPU 的一步**。按每核每秒 20,000 个点估算，峰值约需 525 核。
- **最有效的优化是让手机自己贴路**。导航中的手机已经有路线，没有偏航时就知道自己在哪条路段，可以直接上传路段、进入时刻和离开时刻。服务端只处理偏航和没有路线的行程。代价是必须校验手机上报的内容。
- **热点路段**在早晚高峰每分钟有几百辆车经过高速。先在贴路任务内局部汇总，再按 `segment_id` 合并，避免数据集中到一个节点。

## P1.1 导航中的刷新与重算

1,050 万人同时在导航，每人每分钟都需要新的 ETA。每次都重新算路，会带来 5 倍于普通算路的压力。另一方面，走错路的司机希望两三秒内拿到新路线。办法是分成三种操作，频率越高的越便宜。

<div class="table-scroll" role="region" aria-label="导航成本阶梯" tabindex="0">

| 操作 | 频率 | 做法 | 成本 |
| --- | --- | --- | --- |
| 判断偏航 | 每秒 | 在手机上完成，路线已经在手机里 | 服务端为 0 |
| 刷新 ETA | 每 60 秒 | 沿剩余路段累加 `weight` | 约 0.1 ms |
| 重新算路 | 偏航，或 ETA 变差超过 10% | 完整算路 | 约 20 ms |

</div>

<figure>
  <a href="/images/system-design/google-maps/navigation-zh.svg" title="查看原图"><img src="/images/system-design/google-maps/navigation-zh.svg" width="420" height="708" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="左侧是导航三种操作的频率与成本：每秒在本地判断偏航，服务端开销为 0。每 60 秒刷新 ETA，约 0.1 ms。偏航或变差超过 10% 时重新算路，约 20 ms。右侧是官方或三名用户确认的封路变成路况文件里的 CLOSED 标记，以及不可变地图版本通过 1 万条测试路线后，由一个 PostgreSQL 事务切换生效。" /></a>
  <figcaption>图 6. 左列是一部手机在行程中给服务端带来的成本。右列是同样会影响这些司机的两类较慢变化：封路经路况文件生效，地图发布经一个事务生效。</figcaption>
</figure>

1. 用户选定路线，手机发来 `route_token`，服务端把 `nav:{session_id}` 写入 Redis。
2. 手机每秒把自己的位置和路线比较。连续三个点偏离超过 30 米，并且方向不一致，就判定为偏航。
3. 手机每 60 秒调用一次 `/eta`，带上已走过的路段数。服务端从 Redis 读出剩余路段，在内存中累加：

```text
HMGET nav:n-81f3  graph_version segments eta

remaining = sum( weight[ edge_idx(seg) ]  for seg in segments[57:] )
if remaining > planned_remaining * 1.10:
    compute a new route, and return it in better_route if it is faster
```

4. 偏航后，手机带上位置和车头方向调用 `/reroute`。服务端返回新路线，并覆盖 Redis 里的 `segments`。

对于 30 分钟以后才会到达的路段，应沿用原 ETA 的 `alpha` 混合，这样刷新后的时间才能和计划时间比较。操作本身仍然只是沿剩余路段求和。

### 行驶途中的取舍

- **用轮询，不用推送**。每部手机每分钟一次轻量请求，合计 175K/s。推送要为 1,050 万人维持长连接，每次路况变化还要找出所有受影响的人。路上网络经常中断，轮询也更容易恢复。
- **隧道**。路线、指令和沿途瓦片在出发时已经下载。没有网络和 GPS 时，手机用车速和陀螺仪推算位置，出隧道后恢复。
- **每次重算都带车头方向**。否则新路线常常是“请掉头”。前方几秒内就会经过的路口也要排除，因为司机来不及转弯。
- **途中路网升级**。会话记录了 `graph_version`，旧版本再保留 2 小时。更早的会话会收到 `409`，手机从当前位置重新算路。
- **克制地给建议**。能省 2 分钟以上才提示改道，被拒绝的建议不再出现。

### 失败模式与扩展

Redis 丢失会话时，手机带着当前位置和终点重新算路，用户几乎没有感觉。风险在于一个 Redis 分片故障，会让几十万部手机同时重算。因此每部手机随机等待 0 到 10 秒，期间继续使用手机上已有的路线。刷新 ETA 需要的 CPU 很少，由算路机器顺带处理。

## P1.2 地点搜索

用户输入“starb”，想看到附近的星巴克，对一万公里外拼写更接近的店没有兴趣。PostgreSQL 保存真相，OpenSearch 把文字相关度、距离和热度合成一个分数。

手机在停止输入 150 ms 后才发出请求。Search Service 随后查询 OpenSearch：

```json
GET places/_search
{ "size": 10,
  "query": { "function_score": {
    "query": { "bool": {
      "must":   { "multi_match": { "query": "starb", "type": "bool_prefix",
                                   "fields": ["name^3", "address"] } },
      "filter": { "term": { "status": "OPEN" } } } },
    "functions": [
      { "gauss": { "location": { "origin": "47.61,-122.33", "scale": "5km" } } },
      { "field_value_factor": { "field": "popularity", "modifier": "log1p" } } ],
    "boost_mode": "multiply" } } }
```

用户选中结果后，算路请求只带 `place_id`。服务端从 PostgreSQL 或缓存读取坐标，客户端无法篡改。

- **人在西雅图，搜索纽约**。距离只降低分数，从不过滤结果。城市和机场热度很高，仍会排在前面。
- **没有收录的门牌号**。用道路两端已知的门牌号按比例插值，并告诉用户这是大致位置。
- **坐标落在楼中央的商场**。单独保存入口坐标，否则司机会被带到后门或高架桥上。
- **保持 OpenSearch 同步**。读取 PostgreSQL 的变更日志（CDC），再写入索引。如果由应用同时写两边，一边失败就会不一致。

OpenSearch 故障时，热门前缀的缓存结果仍然可用，其余用户会被提示在地图上选点。索引随时可以从 PostgreSQL 重建。搜索量和算路在同一量级，加副本就能扩展。

## P2.1 地图数据发布

一次错误的数据更新，可能让全国的路线都穿过一座不存在的桥。因此每个版本都是一组不可变文件。线上只切换当前版本，回滚就是切回去。

新版本依次经过以下步骤：

1. 生成文件。
2. 自动检查：路网连通，道路总长变化小于 1%。
3. 用新旧版本各算 10,000 条测试路线，差异大的交给人工检查。
4. 用 1% 的流量试运行。
5. 在一个事务中切换：

```sql
BEGIN;
UPDATE releases SET status = 'RETIRED'
WHERE kind = 'GRAPH' AND region = 'americas' AND status = 'ACTIVE';
UPDATE releases SET status = 'ACTIVE', rollout_pct = 100
WHERE kind = 'GRAPH' AND region = 'americas' AND version = 'g42' AND status = 'CANARY';
COMMIT;
```

唯一索引 `releases_one_active` 保证同一大区不会有两个生效版本。调用方还要确认第二条 `UPDATE` 恰好修改了一行，否则回滚，不然这个大区会没有任何生效版本。

瓦片和路网是两套文件，版本可能不同。用版本不匹配的数据画路线，路线会偏离道路。因此折线由服务端返回，手机不会拿 `segment_id` 去瓦片里查找。同一批源数据生成的两套文件应当一起发布。

加载新路网需要几分钟。机器按 10% 一批重启，切换期间两个版本同时提供服务。

## P2.2 事故与封路

把司机导进封闭的道路，是这个产品最糟糕的体验。随便相信一次上报，又会被人滥用。官方来源立即生效。用户上报需要三个人确认，或者与该路段车流突然消失相互印证。

上报先贴到路段，再在一个事务里记录：

```sql
BEGIN;
INSERT INTO incidents (region, segment_id, type, status, source, expires_at)
VALUES ('americas', 9001, 'CLOSURE', 'REPORTED', 'USER', now() + INTERVAL '2 hours')
ON CONFLICT (segment_id, type) WHERE status <> 'CLEARED'
DO UPDATE SET updated_at = now()
RETURNING incident_id;

INSERT INTO incident_reports VALUES (:incident_id, :user_id)
ON CONFLICT DO NOTHING;

UPDATE incidents SET status = 'CONFIRMED'
WHERE incident_id = :incident_id AND status = 'REPORTED'
  AND (SELECT count(*) FROM incident_reports
       WHERE incident_id = :incident_id) >= 3;
COMMIT;
```

Traffic Pipeline 每分钟读取 `CONFIRMED` 的封路，把 `CLOSED` 标记写进下一份路况文件。Routing Service 把这条边的权重设为无穷大，不需要第二套更新机制。

封路必须有过期时间，因为没人会记得去解除。发现有几辆车正常驶过时，也会自动解除。只封一个方向时，对向必须保持开放。

写入量很小，风险在于批量误报。每个用户每天最多上报 10 次，一次关闭的主干道超过一定数量时需要人工批准。

## 瓶颈与监控信号

<div class="table-scroll" role="region" aria-label="瓶颈汇总" tabindex="0">

| 位置 | 是瓶颈吗？ | 预防 |
| --- | --- | --- |
| 瓦片带宽 | 是，主要是成本 | CDN、手机缓存、矢量瓦片 |
| 长途算路的 CPU | 不分层时是 | MLD，只访问几千个点 |
| 贴路的 CPU | 是 | 手机自己贴路，高覆盖道路抽样 |
| 算路机器的内存与启动 | 可能 | 按大区拆分，路网文件放在本地磁盘 |
| 版本切换时的源站负载 | 会突然出现 | 分批切换与缓存预热 |
| GPS 写入 | 批量后不是 | 15 秒一批，增加 Kafka 分区 |
| 刷新 ETA | 不是 | 只累加剩余路段 |

</div>

按重要性依次关注这些信号：

1. **ETA 误差**。行程结束后，用实际用时对比出发时的预计，按城市和时段统计。
2. **路况新鲜度**。每台算路机器正在使用的路况文件是几分钟前的。
3. **算路 P99**，以及没有路线结果的请求比例。
4. **重新算路的频率**。突然升高说明路网有错，或贴路出了故障。
5. **CDN 命中率**与源站请求量。
6. **贴路置信度**与 Flink 积压。

### 与网约车派单系统的区别

Uber 这类派单系统要回答附近有哪些司机，所以按地理格子保存每位司机的最新位置。本文的设计只需要每条路的速度，从不查询某个人。两套系统收集的 GPS 流很相似，存下来的内容完全不同。

### 多 region 部署

在离用户近的地方算路，把路网文件复制到每个部署点。GPS 在车辆所在的大区处理。瓦片经 CDN 本来就覆盖全球。

## 最后的取舍

瓦片是预先生成的文件，放在 CDN 后面。手机自己算出需要哪几张，这条路径上没有任何自建服务器。算路把整个大区的路网放在内存里，用预先算好的通行时间跨过远处区域。横跨全国的路线只访问几千个点，普通搜索则要几百万个，权重仍然可以每分钟更新。路况以 15 秒一批到达，贴到路上，最后变成一个小文件，由每台算路机器加载。用户位置不写入数据库，因为没有功能读取它。

代价是新鲜度。路况影响路线时已经是大约三分钟前的数据，因为流水线要等足够多的车，数字才可信。如果实时路况不重要，收缩层次的查询会更快，整条流处理链路也可以去掉。

## 延伸阅读

- [Customizable Route Planning in Road Networks](https://doi.org/10.1287/trsc.2014.0579)，MLD 与 CRP 背后的论文。
- [Hidden Markov Map Matching Through Noise and Sparseness](https://doi.org/10.1145/1653771.1653818)，Newson 与 Krumm 的贴路方法。
- [ETA Prediction with Graph Neural Networks in Google Maps](https://arxiv.org/abs/2108.11482)，介绍 supersegment 与通行时间预测模型。
- [OSRM disk and memory requirements](https://github.com/Project-OSRM/osrm-backend/wiki/Disk-and-Memory-Requirements)，全球驾车路网的内存规模。
- [Protomaps basemap downloads](https://docs.protomaps.com/basemaps/downloads)，全球矢量瓦片的体积。
- [Amazon S3 performance guidelines](https://docs.aws.amazon.com/AmazonS3/latest/userguide/optimizing-performance.html)，每个前缀的请求速率。
