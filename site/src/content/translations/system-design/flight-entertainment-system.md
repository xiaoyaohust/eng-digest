---
title: "机上娱乐系统设计：在飞机边缘节点实现离线播放"
description: "为 300 个座位设计机上娱乐系统，支持本地 DRM、满舱媒体故障切换、签名版本原子发布，以及 30 分钟停靠窗口内的差分更新。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/flight-entertainment-system.zh-CN.png"
  alt: "机上娱乐系统设计。地面签名发布，机上 300 座离线播放。"
  width: 1200
  height: 630
---

客舱门关闭后，即使飞机全程与地面断网，乘客也应该能打开电影、跳到想看的片段，或在座椅屏重启后继续观看。到了下一站，航司有 30 分钟尽量多传一些新版内容。只下载了一半的版本绝不能出现在乘客的目录里。

把每架飞机当作由地面控制面管理、可自主运行的边缘单元。地面打包并签署完整版本，机上通过私有客舱网络提供目录、经授权的媒体、观看进度和机组公告。容量设计要盯住满舱故障切换时的 LAN 和 SSD 持续吞吐，以及停靠期间的传输窗口。互联网 API 的 QPS 居于次要位置。航电始终位于独立安全域，IFE 没有通往航电的控制路径。

## 需求与边界

首期服务 **300 台由航司统一管理的座椅终端**，假设停靠时有短时地面连接，且允许离线播放的授权已经装载。即使有卫星互联网，核心服务也能独立运行。批准使用的硬件、适航要求和 DRM 约束由航司与供应商确定。

| 优先级 | 能力 |
| --- | --- |
| P0.1 | 按类型、语言、分级浏览和搜索电影、剧集和音乐。查看详情，选择音轨和字幕，支持自适应码率（ABR）播放、暂停和跳转。 |
| P0.2 | 按机型、航线和授权窗口定向发布。支持差分下载续传、签名和完整性校验、原子激活以及安全回滚。 |
| P0.3 | 断网仍能播放，隔离单座位或服务器故障，客舱 LAN 拥塞时降低码率。 |
| P0.4 | 认证本地设备与会话，执行离线 DRM，隔离航电安全域。敏感操作的座位身份由服务端推导。 |
| P1.1 | 座位会话、语言、字幕、儿童模式和续播状态只属于当前航班及当前乘客。 |
| P1.2 | 使用预装地图和经批准的单向快照呈现航线、位置、高度、速度和 ETA。明确标记过期数据。 |
| P1.3 | 推送机组文字公告和状态提示，支持断线补拉并跟踪接收情况。认证的客舱安全广播仍走独立 PA 系统。 |
| P2.1 | 提供收藏、继续观看和地面预编排的推荐。 |
| P2.2 | 用心跳跟踪设备状态，帮助机组和地面人员排查故障，并缓冲遥测、批量上传。 |
| P3 | 范围之外包括 BYOD、互联网直播、机上零售和支付、座位间消息、在线多人游戏、跨航班账号或个性化，以及客舱服务或安全控制。BYOD 可后续扩展。其余运营能力由独立系统承担。 |

| 约束 | 设计目标 |
| --- | --- |
| 可用性 | 断地面网 12 到 16 小时，核心功能仍可用。单航班核心播放可用性目标为 99.9%，每 12 小时约有 43 秒故障预算。隔离单座故障，任一媒体节点都能服务满舱。双节点或全舱网络失效时，座椅只能播放合法的预装降级内容。 |
| 延迟和播放质量 | 目录/API p95 ≤200 ms，健康 LAN 下首次播放 p95 ≤2 s，卡顿时长占比 <0.5%，在线座位公告投递 p95 ≤2 s。航班快照目标每 5 秒刷新，受经批准的数据源约束。 |
| 一致性 | 每个航班固定一个已验证版本，按机上权威状态检查版本指针和授权。偏好和进度在会话内有序，暂未提交的 checkpoint 可补传。地图新鲜度按数据契约定义，已提交公告至少投递一次。 |
| 持久性 | 关键元数据本地事务提交。健康同步双副本对已确认写入的目标为 RPO=0，降级时明确暴露风险。客户端每 15 秒记录进度 checkpoint，可补传未提交更新。低优先级日志可以采样或丢弃。 |
| 安全与隐私 | 网络分区、最小权限、验签、保护离线密钥材料，并在会话交接时清理乘客数据。安全与版权默认 fail closed。飞行安全独立于 IFE。 |
| 运营 | 遵守机上供电、散热、重量和硬件约束。在 30 分钟停靠窗口内尽力更新，飞机运营不等待更新完成。回传健康状态、版本和校验结果。 |

## 单机容量与停靠窗口

### 机上网络和磁盘

以 300 座、12 小时航班为基准，常态峰值按 **180 路（60%）、每路 3 Mbps** 估算，即 **540 Mbps ≈ 67.5 MB/s**。为协议开销、突发和后台流量加 30% 余量后，需要 **702 Mbps**。1 GbE 骨干可以覆盖这个场景，但应付单节点承载满舱高码率播放时余量不足。

最坏情况为 **300 × 4.5 Mbps = 1.35 Gbps**。每路包括 4 Mbps 视频以及音频和其他开销的余量。乘同样的 1.3 系数后，**每个**媒体节点都按 **1.76 Gbps** 网络容量规划。采用 **10 GbE 级骨干**，按舱区规划接入链路，并在实际机型布线上实测吞吐。1.35 Gbps 的净载荷本身就需要约 169 MB/s 的磁盘读吞吐。每节点目标为**持续有效读取 ≥250 MB/s**，测试应覆盖并发随机读取、跳转、缓存未命中和 TLS 开销。机上直接分发预编码内容。

分片时长为 4 秒时，180 路产生每秒 45 个视频 GET，加上大约每秒 45 个音频 GET，合计约 90 次/s。满舱约 150 次/s。若 300 座在 10 秒内同步起播，则每秒建立 30 个播放会话，每个会话还有多次 manifest、license 和初始分片请求。压测要覆盖这种突发和随机跳转。同时，心跳为 300/30 = 10 次/s，进度为 180/15 = 12 次/s，航图轮询为 300/5 = 60 次/s。全舱同时打开首页还会带来约 90 次 API 请求/s（300/10 × 3）。控制面常态为数十到约 100 QPS，启动时几百 QPS。单个机上 SQL 实例即可承载，无须分片。

### 单机存储

1/2/4 Mbps 三档视频合计 7 Mbps，再为音频和辅助数据留 0.5 Mbps，估算按 7.5 Mbps。实际编码梯度由设备能力和内容类型决定。

| 内容 | 估算 |
| --- | --- |
| 电影 | 200 × 2 小时 × 7.5 Mbps ÷ 8 ≈ 1.35 TB |
| 剧集 | 300 × 45 分钟 × 7.5 Mbps ÷ 8 ≈ 0.76 TB |
| 其他资源 | 0.3 TB，用于音频、海报、地图和字幕 |
| 内容库 | 约 2.4 TB，按 3 TB 规划 |
| 每个媒体节点 | 8 TB 可用 SSD，含最多 3 TB 当前内容、最多 3 TB 待激活或回滚内容，其余为余量 |

每个节点有一份独立媒体副本。内容寻址让常见增量更小。RAID 可以承受磁盘故障，独立节点和备份覆盖不同故障。目录 2,000 条，每条 5 KB，总计约 10 MB，不含分片引用。每个标题只留最新 checkpoint，以 300 人 × 20 条 × 0.5 KB 计，每航班约 3 MB。仅原始心跳每航班就有 432 MB（300 座 × 1 KB × 12h/30s）。压缩和聚合后，把含其他事件的 spool 限制在每航班 0.5 到 1 GB，并为数个航班设总额，避免日志写满媒体盘。

### 机队分发

500 架飞机，每架更新 100 GB，每轮共下发 **50 TB**。每架活跃内容库 3 TB，机队活跃逻辑内容共 **1.5 PB**，两份副本为 **3 PB**，不含待激活内容。机场可缓存多架飞机共享的对象。

30 分钟传完 100 GB，需要约 **444 Mbps 有效吞吐**（100 GB × 8 ÷ 1,800 s）。若利用率为 70%，标称链路需约 **635 Mbps**。同样利用率下，200 Mbps 的机场链路在这个窗口只能传 **31.5 GB**。若 10 架飞机同时以较高速率更新，机场需要约 **6.35 Gbps**。提前把对象放到区域和机场缓存，按哈希、按优先级传输，并跨停靠点续传。播放容量按飞机扩展，分发和聚合在地面按机队规模扩展。

<figure>
  <a href="/images/system-design/flight-entertainment-system/capacity-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/capacity-zh.svg" width="420" height="727" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="常态和满舱媒体吞吐及余量、每节点 8 TB SSD 布局，以及 30 分钟传输 100 GB 所需带宽和 200 Mbps 链路仅能传输 31.5 GB 的对比。" /></a>
  <figcaption>图 1. 任一媒体节点都要能独自承载 1.76 Gbps 的规划吞吐。地面 200 Mbps 链路在一次停靠内传不完 100 GB，因此由机场缓存对象，下载跨停靠续传。</figcaption>
</figure>

## 地面到机上的整体架构

<figure>
  <a href="/images/system-design/flight-entertainment-system/architecture-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/architecture-zh.svg" width="420" height="957" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="地面 CMS、打包和发布服务将签名差分交给机上更新代理。座椅与机组请求同步访问应用后端或冗余媒体节点。本地持久队列驱动 SSE 和仅在地面运行的遥测上传。独立航电经单向网关提供经批准的数据。" /></a>
  <figcaption>图 2. 青色实线是同步请求，虚线是异步工作。座椅和机组只依赖机上服务，航电数据单向流出。</figcaption>
</figure>

| 组件 | 职责 |
| --- | --- |
| 地面 CMS、打包服务、发布服务 | 管理内容元数据、航线、版权和目标版本。离线编码，打包多音轨 HLS/CMAF，发布签名、不可变的 manifest。发布和定向元数据写入地面 SQL。 |
| 地面对象存储和 CDN | 提供按哈希寻址的对象和带版本的 manifest，支持 HTTP Range 和机场预缓存。飞机在地面时接收更新。 |
| 更新代理 | 认证地面对端、验证 manifest、下载缺失对象、校验双节点并安装本地目录。只在地面且无活跃乘客会话时激活。持久化 checkpoint 和安装报告。 |
| IFE 应用后端和本地许可服务 | 处理会话、搜索、播放授权、偏好、航图快照、公告和运维查询。关键状态提交到本地 SQL。 |
| 媒体节点 A/B | 从独立 SSD 副本分发不可变的加密对象、manifest 和字幕。执行本地访问控制，支持 HTTP Range、并发限制和健康路由。任一节点都能服务满舱。 |
| 本地 SQL 和持久队列 | 版本指针、会话、进度、公告和发布表使用同一个数据库。事务 outbox 和有配额的持久 spool 供事件分发器和遥测上传器消费。 |
| 座椅终端和机组控制台 | 受管座椅终端在本地缓存界面状态和媒体缓冲，负责解码及码率选择。控制台走独立的机组认证和路由，用于公告与诊断。 |
| 航班数据网关 | 从独立航电接收经批准、最小化的只读数据。校验时间戳和序号，向 IFE 提供最新有效快照。 |

应用和媒体服务可以部署在同一对边缘服务器上，各自承担独立的逻辑职责。每个媒体节点都有已验证的索引和对象字节。图中的发布数据库与本地 SQL 是同一个机上数据库里的不同表。地面更新与遥测上行走独立路径。

**同步请求**包括目录和详情查询、播放授权、媒体 GET、进度提交，以及创建公告的事务 ACK。媒体字节从节点直达终端。**异步工作**包括从 outbox 通过 SSE 推送公告、重连后读取持久化历史、停靠时经地面接收服务和持久队列批量回传到机队监控，以及大文件下载和安装报告。机上功能无须接入公网消息队列。

## 数据模型、缓存与一致性

### 地面控制面

地面 PostgreSQL 跟踪发布和机队状态，对象存储保存文件字节。飞机接收不可变的发布快照。下列表结构中，PK 为主键，FK 为外键，IDX 为查询索引。

```text
aircraft(aircraft_id PK, fleet_type, airport_id,
         installed_release_id, last_seen_at)
release(release_id PK, manifest_hash, signature,
        policy_id, valid_from, valid_until, status)
release_target(aircraft_id, release_id, status,
               updated_at, failure_reason)
  PK(aircraft_id, release_id)
  IDX(aircraft_id, updated_at DESC)
blob(blob_hash PK, byte_size, object_key)
release_blob(release_id, blob_hash)
  PK(release_id, blob_hash)
install_report(aircraft_id, attempt_id, release_id,
               status, received_at)
  PK(aircraft_id, attempt_id)
telemetry_receipt(aircraft_id, batch_id, received_at)
  PK(aircraft_id, batch_id)
```

不可变 manifest 包含 `release_item`、`content_text`、`track`、blob 引用和离线许可元数据。签名绑定 `release_id`、哈希集合、目标范围和有效期。对象以 SHA-256 哈希寻址。在一个事务里创建发布和目标，签名 manifest 和所有 blob 齐备后将发布标为 `READY`，后续变更发新版本。地面按 `(aircraft_id, attempt_id)` 对报告去重，并核对 `release_id` 和当前任务世代后，才条件更新 `release_target` 和 `aircraft.installed_release_id`。迟到的报告无法让地面状态倒退。飞机可以稍后再上报。

### 机上目录与发布状态

机上 PostgreSQL 保存目录、激活指针和对象校验状态。

```text
release(release_id PK, manifest_hash, valid_from,
        valid_until, status, verified_at)
local_config(config_id PK=1, active_release_id)
release_item(release_id, content_id, type, category,
             duration_ms, rating_level, featured_rank,
             manifest_hash, poster_hash, drm_policy_id)
  PK(release_id, content_id)
  IDX(release_id, type, category, featured_rank,
      content_id)
content_text(release_id, content_id, lang, title,
             description)
  PK(release_id, content_id, lang)
track(release_id, content_id, track_id, kind,
      lang, codec, bitrate, manifest_hash)
  PK(release_id, content_id, track_id)
drm_policy(release_id, drm_policy_id,
           valid_from, valid_until, policy_flags,
           offline_key_ref)
  PK(release_id, drm_policy_id)
release_blob(release_id, content_id, blob_hash)
  PK(release_id, content_id, blob_hash)
device_blob(node_id, blob_hash, byte_size, status,
            verified_at)
  PK(node_id, blob_hash)
flight(flight_id PK, release_id FK, state,
       started_at, expected_end_at)
install_job(release_id, node_id, blob_hash,
            downloaded_bytes, status, updated_at)
  PK(release_id, node_id, blob_hash)
```

`content_id` 跨版本保持稳定。每条 `release_item` 绑定一个内容版本，本地化标题和轨道分别保存在 `content_text` 与 `track`。媒体入口为 `manifest_hash`，其中引用的每个分片都必须是 `release_blob` 授权的哈希。Blob 保存在 SSD 上。签名后的 `drm_policy` 通过 `offline_key_ref` 引用受保护的离线授权材料。地图等公共资源按 `type='resource'` 打包并建立 blob 映射，乘客影音目录只查询可播放类型。

更新代理在 `install_job` 里保存下载 checkpoint，通过 `device_blob` 记录每个节点已校验的对象。激活事务更新 `local_config.active_release_id`。创建航班时把该指针复制到 `flight.release_id`，该航班上的所有终端始终使用这一版本直到航班结束。

### 会话、播放、公告与设备

```text
seat_session(session_id PK, flight_id FK, seat_id,
             device_id, state, lang, subtitle_lang,
             volume_cap, max_rating_level,
             settings_version, parent_pin_hash, created_at)
  UNIQUE(flight_id, seat_id) WHERE state='ACTIVE'
playback_state(session_id, content_id,
               play_epoch, last_seq, position_ms,
               completed, updated_at)
  PK(session_id, content_id)
  IDX(session_id, updated_at DESC, content_id)
playback_request(session_id, request_id,
                 content_id, play_epoch, grant_ref,
                 expires_at)
  PK(session_id, request_id)
watchlist(session_id, content_id, created_at)
  PK(session_id, content_id)
  IDX(session_id, created_at DESC, content_id)
announcement(flight_id, seq, announcement_id,
             request_id, severity, body, expires_at,
             created_at)
  PK(flight_id, seq)
  UNIQUE(flight_id, request_id)
announcement_ack(flight_id, seq, seat_id,
                 received_at)
  PK(flight_id, seq, seat_id)
flight_counter(flight_id PK, next_announcement_seq)
device(device_id PK, seat_id UNIQUE, cabin_zone,
       app_version, last_seen_at, health, error_code,
       heartbeat_epoch, heartbeat_seq)
  IDX(cabin_zone, last_seen_at)
outbox(event_id PK, event_type, flight_id, payload,
       created_at, status, attempts, next_retry_at)
  IDX(status, next_retry_at)
telemetry_spool(event_id PK, flight_id, device_id,
                payload, priority, created_at)
```

后端根据设备证书和当前航班分配座位会话，在换乘客时清除会话私有数据。每个新 grant 原子递增该会话和内容的 `play_epoch`，同时设 `last_seq=0`。只接受 epoch 匹配且序号递增的 checkpoint，因而支持向后跳转。公告使用航班内单调递增的序号，公告和 outbox 行在同一事务提交。`device` 持有最新健康快照，原始事件历史不进入业务热表。

### 缓存与对象模型

<div class="table-scroll" role="region" aria-label="缓存与对象模型" tabindex="0">

| 层 | 键、内容与权威来源 |
| --- | --- |
| 座椅终端 | 以 `catalog:flight_id:release_id:lang:settings_version` 缓存允许展示的目录元数据，海报走 `poster:blob_hash` LRU，偏好、进度和待提交写入使用 `session:session_id:preferences/progress`。获取初始片段后逐渐将媒体缓冲扩到 10 到 20 秒。换会话时清理上一位乘客的状态。 |
| 应用后端 | 按 `release_id` 缓存不可变元数据，按 `session_id` 缓存个人状态。写入后刷新或失效。`flight_status:{flight_id}` 保存最近有效快照及 `received_at`、`source_seq`、`source_time`。SQL 和签名 manifest 仍是权威来源。 |
| 媒体节点 | SSD 保存不可变的 `/blobs/{sha256}`，使用操作系统页缓存。按版本、内容和设备能力选取 manifest。预加载签名的版本与内容到 blob 的索引，启动时对照航班固定版本校验，每次 GET 在本地检查索引和 token。 |
| 授权 | 只缓存仍有效的 grant。执行有效期和航班范围约束，要求版本有签名。儿童模式变更时用 `settings_version` 更新授权版本。尽力撤销现有 grant，要求终端和节点执行当前策略，并以短 token TTL 限制残余访问。无法检查策略时暂停新授权。 |

</div>

### 存储和队列选型

| 决策 | 权衡 |
| --- | --- |
| 机上 PostgreSQL | 单关系库实例足以承载查询量。事务覆盖激活与航班固定版本、公告排序与 outbox、会话和进度的比较并交换（CAS）。组合索引和联接支持按版本、类型、分类、语言查询。同步备用节点支持受控写入故障切换，代价是维护复制和备用资源。 |
| SQLite 与本地 KV | SQLite 适合签名只读目录快照、终端进度 checkpoint，也适合单机服务带备份的写入模型。WAL 支持读写并发，但需处理单写者竞争、复制与切换。RocksDB 等嵌入式 KV 适合进度 upsert 和不可变对象点查。多条件过滤、唯一约束、排序和 outbox 事务则需要额外索引或协调。终端用 SQLite 保存 checkpoint，降级时用签名目录快照。 |
| 地面 SQL 和 Dynamo 风格 KV | 对 500 架飞机，SQL 适合按飞机、版本和状态调度，并可在事务中更新发布和目标数据。机队大得多、访问模式固定为按飞机查最新版时，KV 也是可行方案，但需多设计二级索引和条件写入。对象存储让大 blob 无须进入 SQL 的 WAL、备份和复制。 |
| 目录搜索 | 约 2,000 条内容可先预取固定版本目录，做归一化的前缀或包含搜索。多语言分词需要时，再用 PostgreSQL FTS、trigram 或本地搜索索引。 |
| 持久队列 | 本地 outbox 与公告、发布事件共用事务。有限 spool 可在断电后恢复并重试。机上部署 Kafka 或 RabbitMQ 会增加资源和维护成本。地面队列为 500 架飞机的上传解耦接收、重放与消费者扩容。 |

### 按操作划分的一致性

| 状态 | 保证与故障行为 |
| --- | --- |
| 发布与航班版本 | 双副本校验后执行机上事务激活。每个航班固定一个版本。地面目标与实际安装结果在机队范围内异步收敛。 |
| 授权、儿童模式、机组角色 | 权威检查和写入在机上保持一致。缓存授权有明确的撤销时限，许可和密钥有效期是硬约束。无法验证的新 grant 默认拒绝。 |
| 公告 | 航班内有序持久提交后才 ACK。至少一次投递，按序号去重和补拉。在线接收情况与提交状态分别观测，收到也无法证明乘客已读。 |
| 进度、偏好、收藏、航图、遥测 | 会话事务保证写入顺序，终端乐观更新与后端收敛。进度用 epoch 和序号，偏好用版本 CAS。航图展示最新有效快照并标明新鲜度。遥测异步收敛，允许丢弃低价值事件。 |

## 对外 API

机上请求使用 HTTPS。服务端按受管设备身份和会话 token 推导航班、座位和会话。目录使用不透明游标，绑定 `release_id`、筛选条件和最后一项排序元组。版本或策略不匹配时返回 409，客户端重新获取目录。`page_size` 上限为 50，重复 POST 用幂等键或业务序号处理。

```text
POST /v1/sessions
  -> {session_id, flight_id, release_id, token, settings,
      heartbeat_epoch}
GET /v1/catalog?type=movie&category=action&lang=zh&cursor=...
  -> {release_id, items[], next_cursor}
GET /v1/catalog/search?q=...&lang=zh&cursor=...
GET /v1/content/{content_id}
  -> {title, duration_ms, rating, tracks[], resume_ms}
POST /v1/playbacks
  {content_id, request_id, device_capabilities}
  -> {play_epoch, manifest_url, media_token,
      expires_at, license_challenge_url, resume_ms}
POST /v1/licenses {challenge, media_token}
  -> device-bound DRM license (offline valid)
GET /media/{release_id}/{content_id}/{blob_hash}
  Authorization: media_token; supports Range
PUT /v1/progress/{content_id}
  {play_epoch, seq, position_ms, completed}
  -> {accepted, last_seq}
PATCH /v1/preferences
  {settings_version, lang, subtitle_lang, kids_policy,
   parent_pin_proof}
  -> {new_version, settings}; 409 on conflict
GET /v1/continue-watching?cursor=...
GET /v1/watchlist?cursor=...
PUT /v1/watchlist/{content_id}
DELETE /v1/watchlist/{content_id}
GET /v1/flight/status
  -> {position, altitude, speed, eta, source_time,
      received_at, stale}
POST /v1/crew/announcements
  {request_id, severity, body, expires_at}
  -> {announcement_id, seq} (persisted)
GET /v1/announcements?after_seq=N
GET /v1/announcements/stream (SSE, Last-Event-ID)
PUT /v1/announcements/{seq}/ack
POST /v1/devices/heartbeat
  {app_version, health, error_code, heartbeat_epoch, seq}
POST /v1/devices/logs {events[]}
GET /v1/crew/devices?zone=...&status=...

Ground boundary: authenticated aircraft / admin
POST /v1/admin/releases {policy, content_refs}
  -> {release_id, status}; 202 accepted
GET /v1/aircraft/{aircraft_id}/target-release
GET /v1/releases/{release_id}/manifest
GET /v1/blobs/{blob_hash} (Range)
PUT /v1/aircraft/{aircraft_id}/install-reports/{attempt_id}
POST /v1/aircraft/{aircraft_id}/telemetry-batches
  {batch_id, events[]} -> durable ACK
```

`media_token` 授权获取指定范围内的加密对象。另行下发的 DRM license 允许可信播放器解密。终端通过支持健康节点切换的逻辑媒体入口主动拉取 VOD。小公告走 SSE。

## 播放、发布与故障处理

### P0.1 · 浏览、搜索和点播

地面预编码多码率 HLS/CMAF 及独立音轨和字幕。终端建立会话后，从固定的 `flight.release_id` 读取目录和详情，按分级、类型、分类、语言筛选。播放请求校验设备、会话、儿童模式和版权窗口，再借助 `playback_request` 幂等更新或插入 `playback_state` 并分配 epoch。客户端拿到本地媒体 URL 和 token，在机上完成 DRM challenge，再拉取主和变体 manifest、轨道和分片。播放和跳转使用 manifest 的时间索引，跳转可直接请求目标分片。

从会话和航班取得 `:r` 和 `:max_rating`。下面的 keyset 查询展示单语言情形。实际使用时用 `LEFT JOIN` 查询首选语言，再用 `COALESCE` 回退到默认语言，避免缺少翻译时目录漏项。

```sql
SELECT i.content_id, t.title, i.poster_hash
FROM release_item i JOIN content_text t
  ON (t.release_id,t.content_id) =
     (i.release_id,i.content_id)
WHERE i.release_id=:r AND i.type=:type
  AND i.category=:category AND t.lang=:lang
  AND i.rating_level<=:max_rating
  AND (i.featured_rank,i.content_id) > (:rank,:id)
ORDER BY i.featured_rank,i.content_id LIMIT 50;
```

搜索增加 `t.title ILIKE :normalized_pattern`，也可用本地搜索索引，保留版本、策略过滤和稳定的 rank/ID 游标。令 `featured_rank` 非空，为非推荐项设统一的较大值。详情按版本与内容主键查询，音轨和字幕由 `track WHERE release_id=:r AND content_id=:c` 取出。所有对象引用都要对照 `release_blob` 验证。

按客舱 LAN 的实测表现调整码率梯度和 ABR 反馈。起播先取 1 到 2 个短分片或更小的起播片段，具体由压测决定，随后充到 10 到 20 秒缓冲。若要求预缓冲 30 秒，就无法满足 2 秒起播目标。音轨、字幕和视频沿用同一时间轴。用端到端 HTTPS 实测网卡和 TLS 的 CPU 开销，并验证目标硬件是否能从 zero-copy 获益。固定版本配合 keyset 游标能保持发布切换前后的分页稳定。

分片超时或 404 时，限制退避重试次数，在健康节点请求同一哈希，必要时降码率。哈希不匹配时隔离问题副本并告警。授权服务中断时，已有合法 grant 的流可继续播放。取不到新 grant 时拒绝受保护内容或提供合法降级内容。用 watchdog 恢复故障座位。

按 1.35 Gbps 净载荷、N-1 模式每节点 1.76 Gbps 的网络容量规划。按舱区配置接入链路，对座位做并发限制和公平带宽分配，优先保证控制流量。热门分片走操作系统缓存，并压测同时播放不同内容时的随机 SSD 读。给起播和定时请求加抖动。可优先使用本舱区媒体节点，但应保留跨区切换能力。

### P0.2 · 先安装内容，再激活版本

<figure>
  <a href="/images/system-design/flight-entertainment-system/installation-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/installation-zh.svg" width="420" height="828" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="更新代理下载差集并校验、持久化双节点的对象，然后仅在地面通过 SQL 事务更换活跃版本。新航班固定版本，GC 保留仍被引用的对象。" /></a>
  <figcaption>图 3. 对象先在两个节点上持久化并通过校验，再由一行加锁的配置让新航班看到新版本。</figcaption>
</figure>

发布服务按机型、航线和版权窗口选择内容，完成编码、打包和哈希对象上传，并校验完整性。签署包含文件哈希、发布元数据和许可策略的 manifest 后，把不可变版本标为 `READY`，再分配目标飞机。停靠时，更新代理拉取目标版本，计算 manifest 中全部哈希（包括海报和字幕）与各节点已验证集合的差集。

```sql
SELECT DISTINCT rb.blob_hash
FROM release_blob rb LEFT JOIN device_blob b
  ON b.blob_hash=rb.blob_hash AND b.node_id=:node
     AND b.status='VERIFIED'
WHERE rb.release_id=:new_release AND b.blob_hash IS NULL;
```

按优先级下载缺失对象至临时文件，在 `install_job` 里按节点保存字节偏移量，用 HTTP Range 续传。完整校验 SHA-256 哈希，对文件执行 `fsync`，原子重命名到不可变路径，并持久化目录项，再标记 `device_blob=VERIFIED`。双副本覆盖全部引用且许可覆盖预计航程后，导入目录并将机上版本标为 `READY`。

在地面维护窗口，用 `FOR UPDATE` 锁定配置行。事务内要求版本 `READY`、签名和时间策略有效、两节点均无缺失对象，且当前无活跃航班或乘客会话。创建航班时用同一把锁，把指针复制到 `flight.release_id`。已下载完整但尚未激活的版本可以安全重跑。按 `attempt_id` 上报结果。

```sql
BEGIN;
SELECT active_release_id FROM local_config
WHERE config_id=1 FOR UPDATE;
-- Require READY, valid signature and policy, both replicas complete,
-- and no active flight or passenger session before changing the pointer.
UPDATE local_config SET active_release_id=:new_release WHERE config_id=1;
COMMIT;
```

SQL 事务无法原子提交 SSD 写入。先完成对象的持久化和校验，再让新版本可见。哈希校验确保文件符合 manifest。验签和防降级策略决定能否信任 manifest。用标记清扫回收无引用对象，保留当前、待激活、航班固定引用、正在使用和近期可回滚版本涉及的对象。回滚前重新检查目标版本的签名、版权和有效期。

掉电时保留旧的合法版本，从已保存的 checkpoint 续传。临时文件与 checkpoint 不符时，先截断或重验再续传。若文件已重命名而数据库写入未提交，就重算哈希并补齐记录。副本不全、校验错误、磁盘已满或版权无法覆盖航程时，阻止激活并告警。没有合法版本时只提供允许的降级内容。地面 ACK 丢失后幂等重试，机上激活指针不受影响。

有效带宽达到 444 Mbps 时，30 分钟可传完 100 GB。低速机场每次同样长度的停靠只能传 31.5 GB。提前把共享对象放进机场缓存，按哈希去重并设置带宽配额，根据内容重要性和到期时间跨多次停靠下载。加密对象须密文相同才可复用，重新加密可能让去重失效。按机场或区域排队分发，并给机上局域网和 SSD 设置更新预算。只激活完整版本。

### P0.3 · 离线运行与故障隔离

<figure>
  <a href="/images/system-design/flight-entertainment-system/failover-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/failover-zh.svg" width="420" height="905" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="座椅使用同一 grant 在 B 节点重试同一哈希。数据库旧主被 fencing 后才可提升备用节点。故障降级覆盖断地面网、媒体节点故障、SQL 停写和全舱断网。" /></a>
  <figcaption>图 4. 媒体读取可以立即切到任一健康副本，SQL 写入则要等旧主被 fencing 后才能切换。故障每升一级，保留的功能就少一些。</figcaption>
</figure>

每架飞机使用本地发现或固定的故障切换入口。分别检查双媒体节点健康度。A 失效时，客户端复用未过期的 grant 和航班固定版本，在 B 请求同一哈希。飞行中无须依赖公网 DNS、认证、许可服务、监控或队列。

SQL 采用单主写入、同步备用。只有独立的机上仲裁机制或硬件 fencing 能确认旧主无法再写，才提升备用节点。部署条件允许时，用第三个仲裁故障域辅助判定。只有两个节点且无法可靠 fencing 时，只要领导权不明就停写。一次心跳丢失不足以证明旧主已失效。

健康同步复制模式下，**已确认写入的 RPO=0**。隔离旧主后，如果预先定义的降级策略允许，唯一存活的写节点可以继续非发布写入，此时 RPO 为未复制窗口。对风险告警，恢复 HA 前完成对账和重新同步。激活仍要求两份已验证的完整副本。在认证硬件许可范围内避免共享 IFE 交换机、电源或网卡等单点。服务迁移时，部分正在进行的 TCP 请求仍需重试。

| 故障 | 乘客和机组体验 |
| --- | --- |
| 地面连接中断 | 已装载功能全部在机上继续运行。 |
| 一个媒体节点失效 | 路由到存活节点并重试同一哈希。局域网拥塞时降低码率，限制每座并发，优先保障控制请求，重试加入抖动。 |
| SQL 无法写入 | 提供签名只读目录快照。已有有效媒体和 DRM grant 可继续使用。本地持久化进度供补传。拒绝无法验证的新 grant，禁止激活和提交新公告。 |
| 双媒体节点或客舱 LAN 失效 | 在座椅展示合法预装短片和静态信息。完整 VOD 内容库不可用。 |

压测 300 座同时起播、任一节点满载、随机跳转和播放时同步发送公告。测量各舱区链路利用率、起播 p95、卡顿占比、分片 p99、磁盘和 TLS 负载、复制健康度和最老队列任务的等待时间。限制重试，压力过高时暂停推荐或日志，防止级联故障。

### P0.4 · 设备身份、离线版权与安全隔离

<figure>
  <a href="/images/system-design/flight-entertainment-system/security-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/security-zh.svg" width="420" height="794" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="四个隔离的网络域，以及设备证书认证、本地播放授权、媒体 token 的对象归属检查和独立离线 DRM 许可。" /></a>
  <figcaption>图 5. 媒体 token 决定座椅能获取哪些加密对象，DRM license 决定播放器能否解密。</figcaption>
</figure>

隔离乘客 IFE LAN、机组管理、地面更新网关和独立航电。航电仅经批准的单向出口提供必要的最小航班数据。TLS 和受限 token 控制加密对象的获取权限。DRM 管理可信播放器的解密权限，无法杜绝所有复制方式。

受管座椅出示预装证书来建立会话。服务端根据证书对应的设备映射推导座位和航班。颁发播放 grant 前，读取活跃航班并联接活跃 `seat_session`，核对设备及会话。按 `(release_id, content_id)` 查询 `release_item`，按 `(release_id, drm_policy_id)` 查询 `drm_policy`，检查分级、版权窗口、设备能力和受保护材料引用。

```sql
SELECT release_id FROM flight WHERE flight_id=:f AND state='ACTIVE';
```

签发 token 时，绑定版本、内容、会话、通过认证的设备、策略版本和有效期。`POST /v1/licenses` 由本地许可服务使用供应商支持的受保护离线材料响应设备 challenge，签发绑定设备、内容和合法播放窗口的 license。媒体节点校验本地 token、会话和策略缓存，并检查请求哈希是否属于 `release_blob` 授权集合。任意存储路径和其他内容的哈希都不可访问。地面发布签名密钥与机上解密材料分开存放。

在服务端对列表、详情和播放统一执行儿童模式策略。变更设置后递增策略版本并停止不合规的播放。用短期、设备绑定的 token 限制撤销窗口。若要保证即时撤销，必须实时向机上授权服务检查，刷新失败时拒绝。可信时间或授权材料无法确认时 fail closed，航班晚到也不能擅自延长版权期限。

终端被攻破或证书被吊销时，隔离设备、拒绝新 grant、限制请求速率，并与地面同步撤销信息。离线时依赖预装的撤销记录和机上隔离。许可到期或损坏时拒绝对应内容，仍可使用合法降级内容。保持数据路径单向，由航司及相关主管方审查实际隔离硬件和安装方案。

授权索引随媒体复制。节点在本地验证 token 签名，分片请求无须查库或访问地面 DRM。压测数百个起播控制请求的突发，并限制每座许可重试。用隔离和配额保障高优先级控制流量。

### P1.1 · 将进度和偏好限制在座位会话内

<figure>
  <a href="/images/system-design/flight-entertainment-system/state-flows-zh.svg" title="查看原图"><img src="/images/system-design/flight-entertainment-system/state-flows-zh.svg" width="420" height="813" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="播放进度按 epoch 和递增序号提交。公告与 outbox 同事务落库，并按序号补拉。遥测写本地 spool，地面持久接收并确认后才删除。" /></a>
  <figcaption>图 6. 进度按 epoch 和序号排序，公告按航班内序号排序并经 outbox 投递，遥测在地面持久 ACK 后才从机上删除。</figcaption>
</figure>

按航班内的 `session_id` 划分乘客状态。新航班或经授权的座位交接会建立新会话。普通应用重启则复用仍活跃的会话。新会话加载默认设置，交接时清除上一个会话的进度、偏好、收藏和缓存 token。终止的会话失去授权，旧 token 的有效期有明确上限。

在 `POST /v1/playbacks` 里，用持久化的 `playback_request` 记录把 `request_id` 映射到同一个 grant 和 epoch，重复请求沿用结果。首次播放插入 `playback_state`，后续播放锁定这一行并递增 epoch。授权事务内保存请求记录并更新播放状态。只保存指向受保护、可重新签署的授权数据的 `grant_ref`，并返回当前续播位置。

终端本地持久化位置和待发事件，每 15 秒或在暂停、退出时发出幂等 PUT。按 `duration_ms` 验证位置，用 epoch 与递增序号保证 checkpoint 有序，允许较新的记录向后跳转或在播完后重播。按会话和内容读取进度。`PATCH /v1/preferences` 用版本 CAS，在服务端验证家长 PIN，目录和播放授权都使用当前策略。

```sql
UPDATE playback_state
SET position_ms=:pos, last_seq=:seq,
    completed=:done, updated_at=now()
WHERE session_id=:s AND content_id=:c
  AND play_epoch=:epoch AND last_seq<:seq;
SELECT position_ms, completed FROM playback_state
WHERE session_id=:s AND content_id=:c;
```

服务端暂时无法写入时，终端按 epoch 在本地保留最新序号及其对应位置。服务端报告 epoch 过期或会话结束时，丢弃旧事件。座椅磁盘损坏可能造成未提交进度丢失。故障缓存或旧授权不得跨越策略变更或乘客交接。常态 checkpoint 写入约 12 次 upsert/s（180/15s），组合主键、合并写入和抖动已经足够。过期状态按航班清理。

### P1.2 · 从本地快照显示航班状态

地图随版本以 `type='resource'` 预装。在网关验证获准的字段、坐标范围、来源序号和新鲜度。例如经批准的数据契约允许时，超过 15 秒标记为过期。将最近的有效快照保存在 `flight_status:{flight_id}`，由 `GET /v1/flight/status` 返回来源时间和过期标记。在本地渲染位置和航线。ETA 采用获准字段，或明确标注为估算。

丢弃乱序和无效数据，处理时钟回拨。数据源断开时保留最近有效位置并标记过期，静态航线仍可展示。完全没有有效快照时隐藏位置和 ETA。VOD 独立运行。诊断历史可写入有配额的遥测 spool，位置查询只需读取内存快照。

300 座每 5 秒轮询一次，60 QPS 可用常数时间缓存读取承载。可以为轮询加抖动，也可以用轻量 SSE 广播快照。所有座位共享网关数据，座椅无须单独请求独立安全域。

### P1.3 · 机组公告先提交，再推送

认证机组角色，接收 `request_id`。一个事务内锁定 `flight_counter`，分配 `next_announcement_seq`，插入公告和 outbox，推进计数器，再提交并 ACK。分发器重试待发 outbox，并通知机上的 SSE 服务。座椅显示文字横幅或获准提示，可以确认收到。认证安全广播仍走独立 PA。

```sql
SELECT * FROM announcement
WHERE flight_id=:f AND seq>:last ORDER BY seq LIMIT :n;
```

先登记实时流，再查 `after_seq` 历史，消除订阅竞态。按序号合并实时和历史消息，去重并补拉缺口，直到游标连续。过期事件也要推进游标，例如返回明确的跳过标记或 tombstone。重连时使用 `Last-Event-ID`。按 `(flight_id, seq, seat_id)` 幂等 upsert ACK，给机组显示在册在线座椅的接收计数及缺失名单。

Outbox 保证公告提交后，即使分发器崩溃也可恢复投递。服务端按航班顺序分发，终端遇到乱序也能自行恢复。限制每个连接的发送缓冲，慢终端断开后补拉。SSE 写入反映传输活动，客户端 ACK 才代表收到。数据库无法提交时明确提示失败，引导机组使用独立广播系统。

每架约 300 个 SSE 连接，每条公告每连接 1 到 2 KB，整舱推送流量约 300 到 600 KB。限制机组写入速率和队列增长，让公告优先于争用带宽的媒体和积压遥测。实时推送全在机上完成。

### P2.1 · 对照当前版本筛选收藏和续播

CMS 预编排 `featured_rank`。收藏和继续观看留在乘客会话内。收藏 PUT 或 DELETE 以 `(session_id, content_id)` 幂等更新。读取两类列表时联接会话所在航班的固定版本，应用与目录相同的分级策略，过滤已下架内容。继续观看还要过滤播完和进度为零的内容。

```sql
SELECT p.content_id,p.position_ms,p.updated_at
FROM playback_state p JOIN release_item i
  ON i.content_id=p.content_id AND i.release_id=:r
WHERE p.session_id=:s AND NOT p.completed
  AND p.position_ms>0 AND i.rating_level<=:max_rating
ORDER BY p.updated_at DESC,p.content_id LIMIT 20;
```

收藏按 `watchlist.created_at DESC, content_id` 做稳定 keyset 分页。推荐查询按 `release_id=:r AND rating_level<=:max_rating` 筛选，用 `featured_rank, content_id` 排序，并加 `LIMIT :n`。私有缓存限制在会话内。跨航班保留画像需要额外用户同意及账号模型。

写入失败时提示部分功能受限，按操作顺序在本地暂存幂等收藏变更。公开推荐仍可使用目录缓存。会话索引可避免为取前 20 条而扫描整舱历史，到期后清理结束的会话。播放需要资源时可省略推荐。

### P2.2 · 本地诊断，停靠后上传遥测

终端每 30 秒发一次带抖动的心跳。重连时分配新的 `heartbeat_epoch`，同一 epoch 只接收更大的序号，拒绝旧 epoch。更新该座椅 `device` 行的 `last_seen_at`、`health`、`error_code`、`heartbeat_epoch` 和 `heartbeat_seq`。错误和播放质量事件聚合到有限的 `telemetry_spool`。机组看板按座位或舱区读取最新状态。

```sql
SELECT device_id,seat_id,last_seen_at,health,error_code
FROM device
WHERE cabin_zone=:z AND last_seen_at<now()-interval '90 seconds'
ORDER BY last_seen_at;
```

90 秒是漏过 3 次心跳的可配置示例，应考虑维护和启动状态。单座可按主键查 `device`。心跳缺失先标记为可疑，减少误判和整舱同步重启。

停靠时压缩并批量上传包含 `flight_id`、`device_id`、`event_id` 的事件。地面接收服务把批次持久写入队列或暂存，再记录幂等的 `telemetry_receipt` 后 ACK。回执不可先于数据持久化。机上收到持久 ACK 才删除对应事件。批次和事件 ID 确保重试安全，机队分析可以延后完成。

地面断网时，事件保留在有限 spool 里。优先聚合或丢弃低优先级数据，记录丢弃数。为关键故障预留独立配额，按停靠链路预算限制上传和更新。遥测排除 DRM 秘密和可识别乘客的行为，默认做匿名聚合。诊断功能没有航电权限。

每架飞机每秒 10 次心跳，500 架集中重连时，地面按飞机对队列分区、批量写入，并随机错开上传。接收服务与版本分发独立，监控 spool 等待时间、上传延迟、丢弃量和故障座位比例。

## 故障下仍必须成立的条件

1. **已起飞航班始终读取一个完整、校验通过且合法的版本。**
2. **新乘客无法读取或控制上一乘客的会话或其他座位。**
3. **媒体、地面连接或 IFE 失效时，独立飞行安全系统照常运行。**

| 验收场景 | 核查内容 |
| --- | --- |
| 播放负载和起播风暴 | 常态峰值 180 路、满舱 300 路，以及 300 座同时起播和跳转。测量起播 p95、卡顿、分片尾延迟和 N-1 吞吐。 |
| 离线和硬件故障 | 断开外部连接 12 到 16 小时，分别关闭媒体节点，再测试主库故障与双节点网络分区。核查降级、fencing、实测 RPO/RTO，以及任何时候只有一个写节点。 |
| 中断或非法安装 | 下载到一半时断电并重启。注入缺失对象、错误签名和过期许可。验证续传，确认指针不会暴露不完整或未授权的版本。 |
| 会话与公告重放 | 重复、乱序提交进度和公告，断线重连后再换乘客。验证 epoch 和序号条件、公告持久 ACK 与在线接收记录，以及座椅私有缓存清理。 |
| 积压与隔离 | 制造地面队列积压，将 spool 推到配额上限。核查存储能否保持有界、播放和公告能否继续，以及航电的单向隔离边界。 |

全球数据库会让机上的座位状态在断网时依赖跨区域 quorum，但飞机之间无须共享本航班热状态。同步直播更适合组播。点播时，每位乘客的进度、码率和轨道都可能不同，本地缓存配合单播更贴合这种访问模式。机上的 SQL、outbox 和静态文件服务足以承担负载，无须部署 Redis、Kafka 或大量服务。地面服务按飞机定向、分发和聚合的需要独立扩展。

发布版本决定飞机上有哪些可用内容，航班和会话决定谁可以访问。起飞后，客舱网络从冗余本地存储分发在机上完成授权的媒体，小型事务控制面维护关键状态。工程投入应集中在版本完整性、离线版权、可实测的故障切换和航电隔离上。
