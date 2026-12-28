---
title: "Google Drive 系统设计：云盘存储与增量同步"
description: "设计一套云盘服务，让客户端直传不可变内容块，原子发布已验证版本，并用持久化变更流同步多台设备。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/google-drive.zh-CN.png"
  alt: "Google Drive 系统设计。内容块直传、版本原子发布和持久化变更流。"
  width: 1200
  height: 630
---

一台笔记本离线编辑文件后刚刚联网。手机已经发布了另一版，台式机漏掉了通知，笔记本的上传还差一个内容块。手机发布的版本必须始终可读。笔记本的上传通过校验后，系统要保存这次编辑并提示冲突。台式机即使始终收不到推送，也要能追上最新变更。

把提交目录、版本、ACL 和变更日志的 **Control Plane（控制面）**，与传输不可变内容块的 **Data Plane（数据面）** 分开。客户端用内容定义分块（CDC）生成有序 manifest，只将缺失的块直传对象存储。只有完全校验的 `READY` 版本才可以成为 `latest`。持久化变更流与游标保证漏掉通知时仍能同步。用乐观并发控制（OCC）和幂等语义保住两份修改，同一次提交也不会生成重复版本。这是一套系统设计方案，不代表 Google Drive 的实际内部实现。

## 需求与边界

支持 Web、桌面同步和移动端，文件可以是任意二进制格式，单文件最大 **10 GiB**。改名或移动后，`file_id` 保持不变。个人空间和每个共享 workspace 各有独立的 namespace。单个文件可授予 viewer 或 editor 权限。为了让不同桌面端的同步行为一致，同一目录下的有效条目按统一的 Unicode 和大小写规则生成 `name_key`，并要求它唯一。这是本文方案的命名约定。

<div class="table-scroll" role="region" aria-label="功能范围" tabindex="0">

| 优先级 | 范围 |
| --- | --- |
| P0.1 | 支持小文件和最大 10 GiB 文件的上传下载、并行传输、断点续传、完整性校验和可靠提交。可读最新版或指定的完整版本。 |
| P0.2 | 用 CDC、强哈希和有序 manifest 只传缺失块，安全复用不可变内容。 |
| P0.3 | 通过持久化变更流、游标、唤醒通知、重连补拉和首次 bootstrap，同步创建、更新、改名、移动和删除。 |
| P0.4 | 创建和列出目录、改名和移动条目，保证同级名称唯一且目录无环，用 OCC 保留并发编辑。 |
| P0.5 | 浏览版本历史、恢复为新修订版、支持 Trash，并在最后一个受保护引用解除后才回收内容块。 |
| P1.1 | 支持 viewer 和 editor 授权、共享 workspace、Shared with me、撤销权限及共享内容同步。保护私有文件及其内容块身份。 |
| P1.2 | 持久化离线操作并在重连后重放。支持 SSE、移动推送和长轮询，处理重复提示和重连风暴。 |
| P2.1 | 支持按文件名搜索、分页和现行 ACL 过滤。 |
| P2.2 | 归档并恢复历史版本。在交互式同步链路之外对账上传、块引用和副本，并记录审计事件。 |
| P3 | 范围之外：Google Docs 式的 OT 或 CRDT 实时协作、匿名公开链接、复杂企业组、任意嵌套目录 ACL 或 deny 规则、跨 namespace 原子移动、全文或 OCR、视频预览转码和跨租户明文去重。 |

</div>

<div class="table-scroll" role="region" aria-label="非功能需求" tabindex="0">

| 属性 | 目标或规则 |
| --- | --- |
| 持久性 | 区域提交 ACK 表明内容和元数据已在区域内多个故障域持久化。跨区异步复制保留了潜在的数据恢复缺口。提交前由客户端保留上传内容。 |
| 一致性 | 最新指针、目录、ACL、配额、版本、变更日志和幂等结果由权威分片事务保证。关键读走 leader 或线性一致读。通知、设备副本、Shared with me、搜索和冷层最终一致。 |
| 可用性 | 元数据读写月可用性目标为 99.95%。失去 quorum 时拒绝写入，避免双主。已经获授权且可校验的不可变内容仍可读。签发 URL 前必须确认权限。 |
| 性能 | 元数据 p95 ≤200 ms。在线设备发现变更 p95 ≤2 s，不计下载文件字节的时间。小文件从上传完成到提交的假设目标为 p95 ≤1 s。大文件用时取决于网络和大小。 |
| 安全 | 使用 TLS、静态加密、用户与设备认证、短 TTL 签名 URL 和租户隔离。撤销会阻止新授权。已签 URL 的有效期有限，已下载到本地的字节无法收回。 |
| 成本 | 采用对象直传、块复用、分层、有限的版本和日志保留期，以及受控 GC。限制孤儿对象、重试风暴和租户热点。 |

</div>

## 容量与运行上限

<figure>
  <a href="/images/system-design/google-drive/capacity-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/capacity-zh.svg" width="400" height="654" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="对比请求量、逻辑与增量带宽、长尾场景、在线存储及增长和通知扇出。" /></a>
  <figcaption>图 1. 容量规划：上传会话、元数据读写、大文件长尾、存储增长和唤醒扇出。</figcaption>
</figure>

### 请求量与传输量

假设 50M 注册用户、10M DAU、每用户 10 GB 配额、每 DAU 每天 2 次上传或版本保存、平均每次 500 KB，读写次数比为 1:1。20M 次上传按每天 86,400 秒计算，平均约 231 个会话/s，按 2× 约为 462/s。按 5× 突发预留约 1,160 次上传/s 和 1,160 次下载/s。每个会话还会产生块 PUT 和 GET。

每 DAU 每天执行 50 次元数据操作，合计 500M 次每天，平均约 5,787 QPS，5× 时约 29K QPS。每天 20M 次内容提交加 20M 次目录或权限变更，对应平均约 463 次权威写入/s，峰值约 2.3K/s。多表与索引更新会带来更高的数据库 IOPS。

逻辑全量上传是 10 TB/day，下载同量级。单向平均约 116 MB/s 或 0.93 Gbps，5× 峰值约 4.6 Gbps。如果增量只传逻辑字节的 30%，上传量约为 3 TB/day。如果 1% 的上传各有 100 MB，仅这部分便是 20 TB/day，原先的 500 KB 均值就需要重估。容量规划要看字节吞吐、并发传输、文件大小与传输时长的 P95/P99 长尾，并测量实际增量比例。

CDC 最小块为 1 MiB、期望值为 4 MiB、最大块为 8 MiB。小文件只用一块。按每版本 1.3 块计算，每天 26M 条 manifest 记录，平均约 301 条/s。10 GiB 文件典型约有 2,560 块，最坏约 10,240 块。每个缺失块都涉及传输和校验，服务端需要批量查询元数据。

### 连接与扇出

每 DAU 关联 2 台设备，每天共 20M 台。若峰值同时在线 20%，连接层需承载 4M 条并发连接。假设每个 gateway 承载 25K 条连接，基础需要 160 台，再预留 50% 余量，共约 240 台。对文件描述符、内存、TLS 和扇出做压测来验证这一假设。

4M 条连接若采用 45 s 的空闲长轮询，会产生约 89K 轮询周期/s，因此连接层需独立于常规 API 扩容。40M 次变更平均影响 3 台订阅设备，即每天约 120M 次唤醒，平均约 1.4K/s。大型 workspace 可能造成负载偏斜。按 scope 合并高水位，每次变更只需保留一份持久记录。

### 存储与保留

50M 用户每人 10 GB，理论逻辑配额为 500 PB。若每个注册用户有 100 个现存文件，共计 5B 条记录。现存文件按另一组假设平均 2 MB，对应约 10 PB 在线数据。

10 TB/day 乘以 365 天，每年新增 3.65 PB 逻辑字节。若 50% 的保存创建新文件，每年新增 3.65B 条文件记录，所有保存合计 7.3B 个版本。若块复用率为 30%，则每年新增约 2.56 PB 唯一字节，两份地理副本为 5.12 PB/year，尚未计入对象存储内部冗余或删除。按实际业务的历史版本和 Trash 使用情况修正保留量与复用率。

<div class="table-scroll" role="region" aria-label="原始元数据容量" tabindex="0">

| 原始元数据 | 假设 | 大小 |
| --- | --- | --- |
| 文件记录 | 5B × 1 KB | ≈5 TB |
| 版本 | 7.3B/year × 300 B | ≈2.19 TB/year |
| 块引用 | 9.49B/year × 100 B | ≈0.95 TB/year |
| 变更日志 | 40M/day × 90 天 × 300 B | ≈1.08 TB |

</div>

SQL 分片还需计入块索引、ACL、WAL、二级索引和副本。变更日志按时间分区并限制保留期，落后超过保留期的客户端重新 bootstrap。存储增长、长尾吞吐、数十亿行元数据、数百万条连接和 namespace 热点影响的是架构的不同部分。

## 控制面与数据面

<figure>
  <a href="/images/system-design/google-drive/architecture-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/architecture-zh.svg" width="400" height="1093" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="同步控制事务在分片 SQL 提交。Outbox 驱动异步通知和后台 Worker。客户端用签名请求直传对象存储。" /></a>
  <figcaption>图 2. 同步控制请求在元数据分片提交，outbox 驱动异步任务，签名 PUT 和 GET 经数据面传输文件字节。</figcaption>
</figure>

API Gateway 负责用户和设备认证、限流、传递 `op_id`，并把请求路由到 namespace 的 home shard。元数据、同步和上传服务负责目录、ACL、配额、版本、会话状态推进、冲突、Trash 与变更查询。非权威读缓存加速不可变 manifest 和非关键目录读取。

分片 SQL 将同一 namespace 的目录项、版本、块引用、权限、配额、变更日志和 outbox 放在同一分片。鉴权、列表和详情、上传准备与校验状态、seal 和 commit 的 ACK，以及变更读取使用同步控制请求。创建者能看到自己的待处理上传，其他客户端只看到已提交的版本。

服务签发限定范围的 PUT 和 GET 凭证。客户端通过 HTTPS 直接访问多 AZ 对象存储，支持并行请求、Range 和断点续传。对象存储负责校验和、加密、复制与生命周期，元数据服务决定文件树、版本可见性和授权。可选的私有传输网关或 CDN 能满足更严格的鉴权或改善弱网传输。Block Server 可用来处理兼容或计算任务，无需代理每次传输。

Relay 将事务 outbox 发布到持久化 MQ。通知网关按 namespace 或文件 scope 合并唤醒，通过 SSE 或移动推送发提示，消息不带 manifest 或文件字节。后台 Worker 限速执行对象校验、孤儿清理、GC、搜索和访问投影更新、分层及副本对账。对象写入完成事件触发校验与对账。跨区复制和冷存异步完成，持久化变更日志独立于消息队列提供读取。

客户端组合使用文件系统 watcher、本地 SQLite journal、`file_id` 到路径的映射、CDC、哈希和 manifest 缓存、并行传输与游标。校验完整内容后再原子替换本地文件。

## 数据模型与一致性

### Namespace、目录树、版本与配额

Namespace 是路由和事务单元。文件是稳定身份，版本是包含有序引用的完整不可变快照，每条引用指向不可变块的一个 generation。所有以 `ns_id` 为键的权威表都位于该 namespace 的同一分片，主键均包含 `ns_id`。路由目录维护 home region、分片和 ownership epoch。跨 namespace 移动可分解为复制、校验、删除，分别在各自分片执行。

```text
namespace(ns_id PK,owner_id,home_region,
          quota_bytes,used_bytes,reserved_bytes,
          last_seq,ownership_epoch,state)
ns_member(ns_id,user_id,role,grant_epoch,state)
  PK(ns_id,user_id)
file_entry(ns_id,file_id,parent_id,name,name_key,type,
           state,latest_version_id,latest_size,
           meta_rev,row_rev,updated_at,deleted_at)
  PK(ns_id,file_id)
  UNIQUE(ns_id,parent_id,name_key) WHERE state='LIVE'
  IDX(ns_id,parent_id,state,name_key,file_id)
version(ns_id,version_id,file_id,base_version_id,
        version_no,state,manifest_digest,size_bytes,
        chunk_algo_id,chunk_count,created_at,
        created_by,conflict_against,retain_until)
  PK(ns_id,version_id)
  IDX(ns_id,file_id,state,version_no DESC)
  UNIQUE(ns_id,file_id,version_no) WHERE state='READY'
mutation_result(ns_id,actor_id,op_id,request_digest,
                result,expires_at)
  PK(ns_id,actor_id,op_id)
```

`file_entry.type` 是 `FILE` 或 `FOLDER`，根节点的 `parent_id=NULL`。目录项状态为 `LIVE`、`TRASHED`、`PENDING`、`PURGED`。规范化后的 `name_key` 在同级有效条目中唯一。初次上传的 `PENDING` 条目仅创建者可见。`latest_version_id` 永远指向完整的 `READY` 版本。

`meta_rev` 随改名、移动等结构变化递增，`row_rev` 随可见内容或元数据的变化递增。内容提交比较 `base_version_id`，独立改名可以和内容编辑并存。提交仍要检查文件及祖先的 Trash 状态和当前 ACL。

配额按保留中的当前、历史和冲突版本计算逻辑字节，去重不改变计费。Prepare 原子预留申报的全量大小。Commit 将 `reserved_bytes` 转为 `used_bytes`。会话过期时释放预留，过期版本被逻辑删除时释放已用配额。共享文件由所有者的 namespace 支付配额。

### 上传、有序引用与内容块

```text
upload_session(ns_id,session_id,file_id,version_id,
               actor_id,base_version_id,state,
               declared_size,manifest_digest,
               expected_chunks,lease_until,
               reserved_bytes,committed_result)
  PK(ns_id,session_id)
  IDX(ns_id,state,lease_until)
  IDX(ns_id,version_id)
upload_part(ns_id,session_id,hash,size_bytes,
            upload_object_key,state,generation,updated_at)
  PK(ns_id,session_id,hash)
chunk(ns_id,hash,generation,object_key,
      size_bytes,state,tier,created_at,
      last_verified_at,deleting_at)
  PK(ns_id,hash,generation)
  UNIQUE(ns_id,hash) WHERE state='STORED'
version_chunk(ns_id,version_id,ordinal,hash,
              generation,size_bytes,byte_offset)
  PK(ns_id,version_id,ordinal)
  IDX(ns_id,hash,generation,version_id)
```

Prepare 预分配状态为 `STAGED` 的 `version_id`。每个 manifest 页写入多条 `version_chunk`，初始 `generation` 为 `NULL`。校验或确认可复用后，绑定 generation 并生成保护引用（pin）。同一 ordinal 的重试必须提供相同内容，否则返回冲突。Seal 后映射被冻结。同一哈希可出现在多个 ordinal 中，用一个 `upload_part` 传输即可。对算法版本和按顺序排列的哈希、大小、偏移量做规范编码与强哈希，得到 `manifest_digest`。

服务分配随机且不可覆盖的 `object_key`，按 namespace、哈希和 generation 建索引。只有可信校验完成后，块才会标为 `STORED`。新引用不能绑定 `DELETING` 的 generation。重新传输要用新的 generation 和 key。采用已验证的 `upload_object_key` 时，同一事务记录 part 的绑定。未采用的对象进入孤儿对账。

会话从 `OPEN` 进入 `SEALED`，终态为 `COMMITTED`、`CONFLICT`、`ABORTED` 或 `EXPIRED`。版本状态是 `STAGED`、`READY`、`CONFLICT`、`DELETED`。块状态是 `STORED`、`DELETING`、`DELETED`。10 GiB 文件可能需要约 10K 条映射。分批写入和校验，seal 检查 ordinal 齐全、大小之和、digest 与已校验引用。发布只改状态与指针，无需复制映射。`OPEN` 或 `SEALED` 会话的 staged 引用在正式终止前都是 GC roots，即使租约已过期也一样。

### ACL、变更流与队列

```text
file_grant(ns_id,file_id,principal_user_id,role,
           grant_epoch,state,granted_at)
  PK(ns_id,file_id,principal_user_id)
change_log(ns_id,seq,file_id,row_rev,event_type,
           version_id,parent_id,old_parent_id,
           payload,created_at)
  PK(ns_id,seq)
  IDX(ns_id,file_id,seq)
outbox(ns_id,event_id,seq,event_type,payload,
       state,next_retry_at)
  PK(ns_id,event_id)
  IDX(ns_id,state,next_retry_at)
device(user_id,device_id,platform,push_token,last_seen_at)
  PK(user_id,device_id)
access_index(user_id,ns_id,scope_type,scope_id,
             grant_epoch,role,state,updated_at)
  PK(user_id,ns_id,scope_type,scope_id)
  IDX(user_id,state,updated_at DESC)
```

`ns_member` 和 `file_grant` 是权威记录。`access_index` 是按 `user_id` 分片、可重建的最终一致投影，用于 Shared with me 和发现订阅。单调递增的 `grant_epoch` 防止迟到消息覆盖较新的授权状态。

每次可见变更都在短事务内锁定并递增 `namespace.last_seq`，同时写入 `change_log` 与 `outbox`。锁确定 namespace 内的提交顺序。上传和校验期间不持有它。成员可读整个 namespace 的变更流，单文件授权只能读带索引的文件流。签名游标绑定用户、namespace、scope、`grant_epoch` 和 `last_scanned_seq`，隐藏私有文件和路径。

### 客户端状态与服务端缓存

```text
local_entry(ns_id,file_id,local_path,applied_row_rev,
            local_version_id,meta_rev,dirty)
  PK(ns_id,file_id)
chunk_cache(ns_id,hash,local_path,size_bytes,last_used_at)
  PK(ns_id,hash)
sync_scope(ns_id,scope_type,scope_id,cursor,grant_epoch)
  PK(ns_id,scope_type,scope_id)
pending_op(op_id PK,ns_id,file_id,op_type,
           base_version_id,base_meta_rev,local_path,
           dependency_id,state,retries)
apply_journal(op_id PK,ns_id,file_id,version_id,
              target_path,temp_path,state)
```

SQLite 将游标与 apply journal 一起提交。文件系统通过临时文件、原子 rename 和重启恢复应用改动。客户端可使用 LRU 块缓存，也可对本地文件重新计算哈希，避免长期存两份内容。

服务端缓存的不可变 manifest 以 namespace、版本和 digest 标识。块位置以 namespace、哈希和 generation 标识，元数据以 namespace、文件和 `row_rev` 标识。缓存的块位置仅供定位。Pin 和 GC 要查权威记录。非关键列表可以用短 TTL，版本标签能防止迟到数据回填覆盖新条目。Latest、ACL、配额和写入前提走强一致读。单靠写时失效机制无法授权。

### 存储与队列选型

<div class="table-scroll" role="region" aria-label="存储与队列选型" tabindex="0">

| 选型 | 取舍 |
| --- | --- |
| 分片 PostgreSQL 兼容 SQL | 一个 namespace 的本地事务覆盖 latest CAS、配额、版本状态、变更日志与 outbox。唯一约束、JOIN 和短锁支持目录及成员关系的不变量。需要自行运营路由、再均衡、故障切换和大租户迁移。 |
| 分布式 SQL | 提供一体化分片与事务及等价约束。跨分区共识会增加延迟和成本。仍应把同一 namespace 的记录放在一起。数十亿行排除了单数据库 writer。 |
| Dynamo 风格的事务 KV | 条件写支持 OCC。可预建文件点查、父目录到子项、文件到版本、namespace 到序号等访问路径。唯一命名、防环、配额和日志事务、二级索引及事务大小上限需要额外建模。KV 适合不可变 manifest 缓存或大型只读索引。不论数据库选型，10K 条引用都分批暂存。 |
| 对象存储或 POSIX 文件系统 | 对象存储提供不可变 key、HTTP 并行访问、Range 读取、签名 URL 和生命周期。POSIX 擅长原地随机写。去重后的不可变快照适合对象模型。假设对象存储有区域内 read-after-write 一致性和可信校验和。多个对象和 SQL 之间没有共同的 ACID 事务。 |
| SQL 引用或 manifest 对象 | `version_chunk` 是可反查的权威可达性索引。需要时可导出不可变 manifest 对象或缓存。若用 manifest 对象加 KV 反向索引，可节省 SQL 行数，但发布与 GC 协议会更复杂，等容量数据支持再考虑。 |
| 事务 outbox 与持久化 MQ | Outbox 衔接数据库提交和消息发布之间的崩溃窗口。队列负责唤醒和派生任务。变更流的正确性不受消息保留期影响，Redis 可加速读，但不独占 latest 指针或 ACL。 |

</div>

### 区域所有权与灾备

强一致读保护 latest 与 `READY` 状态、目录唯一性和防环、ACL、配额、幂等及变更日志顺序。读副本达到指定的 read watermark 才能保证读到自己的写入。通知、本地内容、共享发现、搜索、冷层与跨区复制最终一致。派生结果对外展示前复核权限。

每个 namespace 有一个可写的 home region，区域内 SQL 同步跨 AZ，对象存储也有区域内冗余。异步灾备的示例目标为 RPO ≤5 min、RTO ≤30 min。故障切换时用 ownership epoch 对旧 leader 做 fencing，确认恢复前沿上的每个 `READY` 块已经复制且可读。最近确认但还没复制的数据应明确标为不可用或降级。静默回滚 latest 会破坏读契约。

大部分操作只涉及一个 namespace。全球 RPO=0 需要 SQL 和对象都实现同步跨区持久化，增加延迟和成本，并降低网络分区时的写可用性。由 home region 独占写入权，让正常写路径无需负担上述成本，并明确了灾备边界。

## 对外 API

每个请求都对 actor 认证，并检查 namespace、文件或会话的 scope。通过 ID 找到 namespace 路由。幂等键的作用域为 `(ns,actor,op_id)`。在示例 90 天重试窗口内，相同键和请求 digest 返回原结果，digest 不同返回 `409`。超出窗口先对账会话或资源，再考虑重试。游标不透明且带签名。

### 上传、下载、目录与版本

```http
POST /v1/namespaces/{ns}/uploads
  {file_id?,parent_id?,name?,base_version_id?,
   size_bytes,chunk_algo_id,manifest_digest,
   expected_chunks,op_id}
  -> {session_id,file_id,version_id,lease_until}
PUT /v1/uploads/{sid}/manifest-pages/{page}
  {entries:[{ordinal,hash,size_bytes,byte_offset}]}
  -> {accepted,missing_hashes[],signed_put_urls[]}
GET /v1/uploads/{sid} -> state,missing_parts,lease_until
POST /v1/uploads/{sid}/parts/{hash}:verify
POST /v1/uploads/{sid}:seal {manifest_digest}
POST /v1/uploads/{sid}:commit {base_version_id,op_id}
  -> 201 {file_id,version_id,row_rev,seq}
     409 {current_version_id,conflict_version_id}
POST /v1/uploads/{sid}:renew
POST /v1/uploads/{sid}:abort
GET /v1/files/{file}
  -> {file_id,name,parent_id,latest_version_id,
      meta_rev,row_rev,size_bytes}
GET /v1/files/{file}/versions/{version}/manifest?cursor=...
POST /v1/files/{file}/versions/{version}:download
  {chunk_ordinals:[]} -> {signed_get_urls[],expires_at}
GET /v1/namespaces/{ns}/children?parent_id=...&cursor=...
POST /v1/namespaces/{ns}/folders {parent_id,name,op_id}
PATCH /v1/files/{file}
  {new_parent_id?,new_name?,base_meta_rev,op_id}
DELETE /v1/files/{file} {expected_row_rev,op_id}
POST /v1/files/{file}:restore {op_id,target_parent_id?}
GET /v1/files/{file}/versions?cursor=...
POST /v1/files/{file}/versions/{v}:restore
  {base_version_id,op_id}
POST /v1/files/{file}/conflicts/{v}:resolve
  {action,base_version_id,op_id,new_name?}
```

小文件的快路径可把 init 和提交 manifest 合并，再把 verify、seal 和 commit 合并，沿用单块 manifest 和相同的提交条件。大文件使用分批请求和续传。签名 PUT 和 GET 仅限指定对象与方法。哈希本身不能授权 GET。

### 同步、分享、搜索与冷档恢复

```http
GET /v1/sync/bootstrap?scope=...&page_cursor=...
  -> {snapshot_start_seq,entries[],next_page}
GET /v1/changes?scope=...&cursor=...&limit=500
  -> {events[],next_cursor,has_more}
     410 CURSOR_EXPIRED -> bootstrap again
GET /v1/notifications/stream
  SSE event={scope,hint_seq}
POST /v1/devices/{device}/push-token
POST /v1/files/{file}/grants {principal,role,op_id}
DELETE /v1/files/{file}/grants/{principal} {op_id}
GET /v1/files/{file}/grants
POST /v1/namespaces/{ns}/members {principal,role,op_id}
DELETE /v1/namespaces/{ns}/members/{principal} {op_id}
GET /v1/shared-with-me?cursor=...
GET /v1/search?q=...&scope=...&cursor=...
POST /v1/files/{file}/versions/{v}:request-restore
  -> 202 {restore_status}
```

## 上传、增量同步与发布

### P0.1 可靠上传与下载

<figure>
  <a href="/images/system-design/google-drive/upload-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/upload-zh.svg" width="400" height="781" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="准备会话并暂存 manifest，直传缺失的 CDC 内容块，完成校验和 seal，最后在单个 SQL 条件事务中发布。" /></a>
  <figcaption>图 3. 可靠上传：保护可复用块，校验直传对象存储的缺失内容，封存 manifest，再用单个条件事务发布。</figcaption>
</figure>

客户端构建 CDC manifest，小文件只用一块。`POST /uploads` 验权、预留配额并分配文件和 `STAGED` 版本。分页提交 manifest 时，服务查找可复用的 `STORED` 哈希并 pin 住有权复用的 generation。对缺失块签发唯一、不可覆盖 key 的 PUT 凭证。客户端并行直传。

Verify Worker 校验实际大小与可信校验和，或读取对象计算 SHA-256。客户端自报成功和普通 ETag 都不能作为充分证据。Worker 在事务中采用已验证的 generation 并绑定所有匹配的 ordinal。Seal 检查 ordinal 连续性、总大小、digest、已验证引用和有效 pin，再冻结 manifest。若发布前必须通过安全扫描，seal 也要检查扫描结果。

上传更新时，旧 latest 继续可读。Commit 复查 ACL、配额预留、`SEALED` 状态、会话租约、文件和祖先的状态，并检查 base version，在单分片事务中发布新版本。

```sql
BEGIN;
SELECT * FROM namespace WHERE ns_id=:ns FOR UPDATE;
SELECT * FROM upload_session
WHERE ns_id=:ns AND session_id=:sid FOR UPDATE;
-- check actor ACL, SEALED, lease, quota, ancestry
UPDATE file_entry
SET latest_version_id=:v,latest_size=:size,
    row_rev=row_rev+1,updated_at=now()
WHERE ns_id=:ns AND file_id=:f AND state='LIVE'
  AND latest_version_id=:base;
-- check affected rows=1; otherwise conflict (P0.4)
-- first publication: state=PENDING AND latest IS NULL;
-- update to LIVE with unique parent/name check
-- version READY + next version_no; quota; seq/log;
-- outbox, mutation_result, session COMMITTED
COMMIT;
```

这段伪代码代表一次原子状态转换。重新执行变更前，先检查并返回已记录的幂等结果。设为 `READY`，用当前 ready 版本加 1 分配 `version_no`（首版为 1），更新条目，把预留额度转为已用额度，再分配序号并写入变更、outbox 和幂等结果，最后 ACK。`CONFLICT` 修订可以没有正式版本号。会话锁保护 pin 直到提交。短事务内无需请求对象存储或复制已暂存的 10K 条映射。

下载时先查当前 ACL，并为这次传输固定指定的或最新的 `version_id`。分页获取不可变 manifest，与块缓存或本地原有内容比对，只为缺失的 ordinal 请求签名 GET。并行下载，支持 Range 续传，核对大小与哈希，按顺序拼装临时文件，再原子 rename。并发发布的新版本不会改变本次下载。

```sql
SELECT ordinal,hash,generation,size_bytes,byte_offset
FROM version_chunk
WHERE ns_id=:ns AND version_id=:v AND ordinal>:after
ORDER BY ordinal LIMIT 1000;
SELECT c.object_key,c.tier,c.size_bytes
FROM version_chunk vc JOIN chunk c
  ON (c.ns_id,c.hash,c.generation)=
     (vc.ns_id,vc.hash,vc.generation)
WHERE vc.ns_id=:ns AND vc.version_id=:v
  AND vc.ordinal IN (:requested_ordinals)
  AND c.state='STORED';
```

签发 URL 前要确认版本属于文件、actor 有读权限且每个请求的 ordinal 都属于这个版本。删除版本后不再续签，GC 宽限期覆盖已授权下载。签名 PUT 绑定 key、方法、TTL、校验和及大小限制，使用条件创建或等效的不可变保护，防止重复 PUT 替换已发布字节。

<div class="table-scroll" role="region" aria-label="上传下载故障恢复" tabindex="0">

| 故障 | 恢复 |
| --- | --- |
| 部分 PUT 成功或超时，回调丢失 | 查询会话状态找出缺失 part，幂等补传，再主动校验或对账。回调只证明一个对象到达，无法确认整个 manifest 齐全、当前 ACL、配额或 base CAS 成功。 |
| 对象已写入但 SQL 尚未绑定 | 重试时继续校验，或到期后回收孤儿对象。后台 Worker 发现块齐全也不能直接发布。Commit 重试仍需原 actor 和 `op_id`、当前 ACL 及 base CAS。 |
| 提交失败或 ACK 丢失 | 事务失败时 latest 不动。已经提交的请求重试时由 `mutation_result` 返回原结果，不再创建版本。 |
| 下载 404 或哈希失败 | 有界重试，验证可用副本后修复。若没有正确副本则明确报错。 |

</div>

元数据峰值约 29K QPS，哈希查询、manifest 页和签名操作都要分批。客户端按网络和设备调节并发，例如 4 到 8 个请求，文件字节直接走对象存储。若 Block Server 转发全部内容，每次传输都会受其带宽和故障域影响。监控吞吐、待处理时长、校验延迟、commit p99 和校验和失败率。

### P0.2 内容定义分块与复用

固定 4 MB 分块适合追加和等长覆盖，但在文件头插入 1 byte 几乎会改变后面所有块的哈希。CDC 在滑动字节窗口计算 rolling fingerprint，例如 Rabin 或 buzhash。达到最小大小后，fingerprint 与 mask 条件匹配就切块。到最大大小则强制切块，mask 控制统计均值。SHA-256 单独用于标识块内容。

假设 `V1=[hA,hB,hC,hD]`。在 `hB` 附近插入一段内容后，锚点重新对齐时可能得到 `V2=[hA,hB2,hC,hD]`。服务 pin 住 A、C 和 D 的已验证 generation，只要求上传 `hB2`。Verify、seal 和 base CAS 完成后，已有 A、C 和 D 的另一台设备只需下载 `hB2`，按 manifest 顺序重组。块保持不可变。块的顺序或集合改变就生成新的完整文件版本，块本身没有 latest 指针。

```sql
SELECT hash,generation,size_bytes FROM chunk
WHERE ns_id=:ns AND state='STORED'
  AND hash IN (:batch_hashes);
```

批量查询 `STORED`，比对哈希与大小并检查复用权限。获取块的行锁后，重查块状态及会话有效性，把 generation 绑定到 staged 引用以建立 pin。缺失块或 `DELETING` generation 需要上传。重复哈希只需一个 `upload_part`。并发上传同一哈希时，用锁和 `STORED` 唯一索引选出 canonical generation，将多余对象加入对账清单。

压缩或加密格式可能把局部编辑扩散到大量字节。CDC 会消耗 CPU，收益要用实际文件衡量。为 `chunk_algo_id` 和大小参数做版本管理，使旧 manifest 始终可读。更换算法可能需要全量传输。流式 CDC 无需在内存中缓存 10 GiB。类 rsync 协议可先用弱校验和筛选、再强校验，以跨过旧的固定边界找到匹配块，代价是协议更复杂。

可见的去重命中限定在调用者的读取范围内。具备全 namespace 读权限的成员可查询整个空间的块。单文件 editor 只能直接复用该文件获授权版本的内容块。其他哈希要求真实上传并可信校验，再由后台决定是否物理复用。哈希命中可能暴露私有内容，收敛加密本身无法解决这个侧信道。系统没有按哈希下载的 API。

Block Server 可以统一分块和扫描，但客户端仍要上传所有字节，服务端也要承担计算和带宽成本。客户端分块后直传 PUT 才能节省用户上行流量。Web 或老客户端可走完整对象兼容路径，通过受控的流式分块或后续重新分块维护同一版本模型。Block Server 承担协议和计算，对象存储负责持久化字节。

根据对象请求量、元数据规模和复用粒度调节块大小。批量查询、分页 manifest、控制传输并发。监控增量比例、重复比例、块大小、客户端 CPU 和电量，以及节省的字节量。热点哈希索引可缓存，pin 和 GC 依权威行状态决定。

## 多端同步、目录变更与冲突

### P0.3 持久化变更流与 Bootstrap

<figure>
  <a href="/images/system-design/google-drive/sync-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/sync-zh.svg" width="400" height="800" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Namespace 事务先定序再异步唤醒。客户端拉取到一致高水位并持久记录待应用操作。Bootstrap 扫描后重放 W0 之后的事件。离线编辑保留原 base。" /></a>
  <figcaption>图 4. 持久化同步：提示触发补拉。Bootstrap 依靠水位与重放，离线编辑重连后仍使用原始 base。</figcaption>
</figure>

设备 A 提交 V2 时，事务同步写入条目修订号、变更行与 outbox。Relay 发消息到队列，通知网关发送 `{scope,hint_seq}`。设备 B 用自己的游标拉取变更，按 `file_id` 与 `row_rev` 幂等记录目标状态，获取 V2 manifest 和缺失块，校验临时文件后 rename。改名和移动通过 `file_id` 修改本地路径，删除按 tombstone 应用。

SQLite 在同一事务内保存 `next_cursor` 和待处理的 `apply_journal`。游标表示变更已经可靠记下，文件字节可能还在下载。文件系统完成原子 rename 后再结束 journal 条目。重启后继续执行或对账未完成条目，保留本地 dirty 文件，并识别远端变更，防止 watcher 又把它上传。多个变更可合并为最终目标版本，前提是保留路径变化、tombstone 和本地 dirty 状态的语义。

先验证签名游标与当前 `grant_epoch`，然后在一致读中获取高水位 `H=namespace.last_seq`，查询有界范围。

```sql
SELECT seq,file_id,row_rev,event_type,version_id,
       parent_id,old_parent_id,payload
FROM change_log
WHERE ns_id=:ns AND seq>:cursor AND seq<=:H
ORDER BY seq LIMIT 500;
```

全 namespace 流要求成员权限。文件流增加 `AND file_id=:f`，用 namespace、文件、序号索引。多读 1 条判断还有没有下一页。若有，下一游标停在最后返回的序号，否则推进到 `H`，即使没有匹配事件也一样。游标不暴露其他对象。权限事件按 `grant_epoch` 应用，即使 `row_rev` 没有变化。

Bootstrap 从 `last_seq` 读取 `W0`，用稳定的 `file_id` 做 keyset 分页，扫描获授权的有效条目及 `row_rev`，再重放 `seq>W0`。扫描期间发生的创建、移动、删除和更新由变更流补齐。旧事件不能覆盖扫描到的新行。完成整次对账后，对比已见过的服务端 ID，移除过时的服务端条目，提示并保留 dirty 草稿。这避免长时间占用 MVCC 快照。如果扫描过程中 `W0` 超出保留期，就重做 bootstrap。超大空间可用物化快照加日志尾部，或使用受限的保留租约。

移动或删除目录只修改根条目并触发子树对账事件，避免为每个后代写完整变更。祖先进入 Trash 后，其后代不可访问。单文件授权在每次轮询和鉴权时都复查祖先状态，必要时以子树失效通知唤醒直接分享的接收方。

时间戳可能撞值或漂移。普通 SQL sequence 可以先给晚提交的事务分配小序号。如果游标若已经推进到大序号，就会跳过这次较晚提交。Kafka offset 描述队列位置，有独立的分区、过滤和保留规则。Namespace 锁与事务变更日志共同定义用户可见的提交顺序。Outbox 衔接提交成功与通知发出之间的崩溃窗口。

<div class="table-scroll" role="region" aria-label="同步故障恢复" tabindex="0">

| 故障 | 恢复 |
| --- | --- |
| 提示丢失或重复、MQ 故障、Relay 崩溃 | 定期拉取和重连从游标恢复，通过 `row_rev` 去重。队列故障会延迟唤醒，变更仍可读取。Relay 可重放 outbox。 |
| 游标过期 | 返回 `410`，重新 bootstrap 并接上日志尾部。 |
| 设备盘满或无写权限 | 保留 journal 以便重试，界面提示失败。保留 dirty 内容。 |
| 授权被撤销 | 返回 `403`，清理可清理的本地副本并对账 Shared with me。 |

</div>

用 `PK(ns,seq)` 范围扫描、时间分区、90 天保留、每批 500 条、压缩和 single-flight 拉取。Workspace 计数器过热时，先缩短事务、合批相关操作、独立分片。仍有需要时将超大 workspace 拆为独立 namespace，或将日志分区并使用向量游标，同时重做跨分区移动。单个全序游标要求共用定序机制。按 scope 合并扇出，观测 change lag、拉取 QPS 与游标过期情况。

### P0.4 目录树、OCC 与冲突解决

使用稳定 ID 和 `parent_id` 邻接表。检查父目录与祖先状态及 actor 权限后，用 keyset 游标列目录。从根目录开始沿同级名称索引逐层解析路径。文件改路径后仍可用原 ID 标识。

```sql
SELECT file_id,name,type,latest_version_id,meta_rev,row_rev
FROM file_entry
WHERE ns_id=:ns AND parent_id=:parent AND state='LIVE'
  AND (name_key,file_id)>(:last_name,:last_id)
ORDER BY name_key,file_id LIMIT 100;
```

改名和移动用 `meta_rev` 做 CAS，事务先锁定 namespace 的变更计数器。检查目标父目录为 LIVE folder、祖先可访问，并保证目标的祖先链不包含被移动的节点。用有效名称的唯一约束处理同名。变更日志、outbox 和幂等结果由同一事务写入。

```sql
UPDATE file_entry
SET parent_id=:new_parent,name=:name,name_key=:key,
    meta_rev=meta_rev+1,row_rev=row_rev+1
WHERE ns_id=:ns AND file_id=:f AND state='LIVE'
  AND meta_rev=:base_meta;
```

锁可防止并发把 A 移入 B、把 B 移入 A 时产生目录环。移动只改被移动目录根的 `parent_id`，祖先检查为 `O(depth)`，可通过限制最大深度控制。Keyset 分页避免逐条跳过数百万条记录。按 namespace 分片，隔离特别大的 workspace，并保持串行写事务短小。

A 和 B 都基于 V1 编辑。A 发布 V2。B 用 V1 作为 base 封存 V3。CAS 遇到 V2 时，把 V3 保留为 `CONFLICT`，记录 `conflict_against=V2`，保留已验证引用和配额，写入 scope 内的冲突事件和幂等结果，再返回 `409 {V2, V3}`。Latest 停在 V2。使用同一 `op_id` 重试会返回原冲突。

用户可下载两版。有目录创建权限的用户可以选择唯一名称和新的 `file_id` 来复制，复用内容块并为新 `READY` 版本计配额。用户也可显式覆盖，或在文件格式允许时三方合并，以 V2 为 CAS base 发布 V4。收到冲突后自动改用服务端 latest 做 base 会吞掉别人的修改。任意二进制格式没有通用的合并规则，因此 CRDT 在这里无法解决冲突。

内容提交只更新 latest 和 `row_rev`，无需回写旧名称，因此独立改名可以保留。改名 ACK 丢失可查 `mutation_result`。同级重名返回 `409`，由客户端另取名称。拒绝目录环和无效父目录。如果删除撞上离线编辑，保留未提交草稿或已 seal 的内容，由用户显式恢复或复制。按文件合并尚未发送的保存操作。跨 namespace 移动需要在不同配额、授权和去重范围内依次复制、校验和删除。

### P0.5 版本历史、Trash 与块回收

<figure>
  <a href="/images/system-design/google-drive/lifecycle-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/lifecycle-zh.svg" width="400" height="808" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="GC 在锁内重查引用和 pin，等待在途 GET 的保护期结束，再精确删除指定 generation 的 key。迁入冷层前检查有效 latest，冷档支持异步恢复。" /></a>
  <figcaption>图 5. 版本与块的生命周期：GC 前复查可达性，等待已授权下载结束，并避免有效 latest 引用的块被迁入冷层。</figcaption>
</figure>

按版本号降序查询 `READY` 历史。恢复 V1 时，将已验证引用复制到新的 `STAGED` 修订并 pin、seal，再用当前 base CAS 发布 V4。恢复后的内容成为新修订，历史仍单调向前。

```sql
SELECT * FROM version
WHERE ns_id=:ns AND file_id=:f AND state='READY'
ORDER BY version_no DESC LIMIT :n;
```

软删除将条目标记为 `TRASHED`，递增 `row_rev`，设置 `deleted_at` 并写入 tombstone。目录进 Trash 后通过祖先状态隐藏后代，后台分批处理到期子项。恢复要校验目标父目录和名称。示例策略为保留 Trash 30 天、历史 90 天或最近 N 个版本，并保留 latest 和受保护的上传、冲突和恢复引用。

GC roots 包括仍可达的 `READY` 当前、历史及 Trash 版本、保留中的 `CONFLICT` 修订、`OPEN` 或 `SEALED` 会话的 staged 引用，以及恢复 pin。已授权下载由有限的 TTL 保护。先逻辑删除到期的非最新版本并释放已用配额，再扫描不可达的块。

```sql
SELECT c.hash,c.generation,c.object_key FROM chunk c
WHERE c.ns_id=:ns AND c.state='STORED'
  AND c.created_at<:grace_cutoff
  AND NOT EXISTS (
    SELECT 1 FROM version_chunk vc JOIN version v
      ON (v.ns_id,v.version_id)=(vc.ns_id,vc.version_id)
    WHERE (vc.ns_id,vc.hash,vc.generation)=
          (c.ns_id,c.hash,c.generation)
      AND (v.state IN ('READY','CONFLICT') OR
        (v.state='STAGED' AND EXISTS (
          SELECT 1 FROM upload_session s
          WHERE s.ns_id=v.ns_id
            AND s.version_id=v.version_id
            AND s.state IN ('OPEN','SEALED')))));
```

查询只选候选项。删除前锁定具体的块行，重新巡查全部可达引用及恢复 pin。Prepare 和 restore 在同一行锁下建立 pin。会话锁让过期和提交互斥。时钟超过租约时间不会自动解除 GC root，必须由 expiry worker 先提交 `EXPIRED` 并释放配额预留。统一加锁顺序或在死锁后重试。

没有受保护引用时，原子标记 `DELETING` 并设置 `deleting_at`，禁止添加 pin，等待能覆盖已发 GET 最大 TTL 和下载时限的宽限期。再删除精确的 `object_key` 并标记 `DELETED`。若同一哈希并发重传，使用新的 generation 与 key，旧删除任务不会碰到新对象。

`ref_count` 可缩小候选扫描范围。用权威可达性和删除前的并发屏障，避免旧快照或漏记计数导致数据丢失。不要对整个 staging prefix 设置盲目的 TTL，某个上传 key 可能已经成为 canonical 对象。回收孤儿前，核对块目录、活跃会话及签名 PUT 是否已过期。

Worker 标记后崩溃，可以从 `DELETING` 恢复。删除超时后重查旧 generation 的 key。宽限期内发现无效候选时停止并告警，有已验证副本则用来修复损坏数据。已过期会话需重新 prepare。定期比对对象清单、`upload_part` 和块目录。

借助反向引用索引，按 namespace、哈希和时间扫描。结合增量候选与周期 mark and sweep，限制 IOPS 和删除速率，监控孤儿字节、GC 积压、悬空引用、404 和校验和失败。保留策略左右 PB 级成本，每次编辑无需同步更新全局引用计数。

## 分享、撤销权限与离线工作

### P1.1 鉴权与分享

<figure>
  <a href="/images/system-design/google-drive/sharing-zh.svg" title="查看原图"><img src="/images/system-design/google-drive/sharing-zh.svg" width="400" height="702" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="对比共享空间和单文件的授权范围、权威 ACL 与发现投影，以及撤销后凭证和游标的行为。" /></a>
  <figcaption>图 6. 分享与撤销：空间成员身份和单文件授权决定不同的变更流和复用范围，权威 ACL 决定新访问是否获准。</figcaption>
</figure>

`ns_member` 管理整个 workspace 的访问权限，成员使用 namespace 变更流，有读权限者可在 namespace 内复用块。`file_grant` 授予单文件 viewer 或 editor 权限，提供隐藏实际父目录与路径的 file-scope 流。Editor 可以编辑内容。目录管理与转分享需要单独权限。可见块复用限定在授权版本中，避免泄漏跨文件的哈希命中。

所有者或管理员在权威分片创建授权。事务检查文件与调用者资格，写入或更新角色、状态与 `grant_epoch`，并写变更和 outbox。接收者分片更新 `access_index` 并触发唤醒。Shared with me 查询投影，再批量复核当前 ACL 后，才返回文件详情、manifest、下载凭证或指定 scope 的订阅。有权限的 editor 也可以 prepare 和 commit。Workspace 成员授权采用同样的方式。

```sql
SELECT role,grant_epoch,state FROM ns_member
WHERE ns_id=:ns AND user_id=:u;
SELECT role,grant_epoch,state FROM file_grant
WHERE ns_id=:ns AND file_id=:f AND principal_user_id=:u;
SELECT ns_id,scope_type,scope_id,role,grant_epoch
FROM access_index WHERE user_id=:u AND state='ACTIVE'
ORDER BY updated_at DESC,ns_id,scope_id LIMIT :n;
```

始终检查文件和祖先状态。单文件授权默认包含仍保留的历史版本。若只允许访问分享后的历史，增加 `min_visible_version_no`，并应用到版本、manifest、下载及恢复端点。签发 URL 时，在权威授权读的线性化点检查 actor、版本、文件和 ordinal 的归属。发现索引、缓存、搜索结果和摘要以及通知载荷，都要遵守同一 scope。文件流只返回必要事件。

撤销事务将状态置为 `REVOKED`、递增 `grant_epoch` 并写入 outbox。拒绝新凭证和提交，停用旧游标，并异步更新接收者的投影、唤醒设备。重新获得授权后，订阅需要再 bootstrap。已签 URL 在短 TTL 内仍可能有效，例如 60 s。若要求即时撤销，每个 GET 都要走私有网关或实时验权，会增加带宽与延迟成本。已下载到本地的内容无法收回。

授权通知丢失可用 outbox 重放。若投影滞后，已知 `file_id` 时可直接查询权威分片。用 epoch CAS 让投影丢弃过时授权事件。Editor 在上传期间被撤权，commit 复查 ACL 会失败，客户端保留草稿。凭证限制在对象、方法和 TTL 内，不允许用其列出对象，也不要把凭证写进日志。

将 ACL 和文件行放在同一分片做主键查询，批量授权和签名。权威访问不依赖 Redis 副本。授权和撤销更新目标用户的投影。连接分片按 scope 合并扇出，共用一份持久化变更日志。

### P1.2 离线编辑与通知通道

对 watcher 事件做去抖，持久化 dirty 检查点和带有 `file_id`、`local_version_id`、`meta_rev` 的 `pending_op`。重连先补拉，发现远端编辑时保住本地草稿。按依赖及同文件的顺序，以原始 base 执行上传、移动和删除。收到 ACK 后才清理。未发送的保存可合并为最终字节，保留最初 base。一个 `op_id` 一经发送就不能改载荷。

```sql
SELECT * FROM pending_op WHERE state IN ('PENDING','RETRY');
```

每个 scope 有自己的游标，与 `apply_journal` 同事务提交。崩溃后对账 SQLite 与文件系统状态。若服务端 ACK 前本地存储损坏，云端无法找回未发送的字节。收到推送只表示可以去拉取，不能确认设备已经应用版本。

桌面端和 Web 用单向 SSE，移动端用 APNs 或 FCM，兼容模式用长轮询。先订阅，再从游标补拉漏掉的变更。给慢连接设置有限缓冲并合并提示。断线后通过任意网关从变更流补齐。移动端的后台执行限制会影响唤醒及时性。

网络或网关故障时，使用指数退避、jitter 和 single-flight 重连。如果 4M 台设备同时重连，配合服务端限速、`Retry-After`、随机延时和低频轮询。设备盘满时展示应用失败。租约过期后重新 prepare，复用有权限的块。撤销后阻止服务端读写并清理可清理的缓存，将未发送的本地草稿留存并提示用户。

连接层按 TLS、文件描述符、内存和在线 scope 单独估算容量。将 scope 到连接的注册表分区，网关崩溃后重建订阅。MQ 积压会延迟发现，变更流仍保持正确。观测连接 churn、change lag 与客户端待处理工作。

## 文件名搜索与存储运营

### P2.1 文件名搜索与权威过滤

小 namespace 规范化查询后用 SQL 做前缀搜索。大型 workspace 或跨 scope 搜索可用倒排词项或 n-gram 的文件名索引。Outbox Worker 按 namespace、文件与 `row_rev` 更新候选 ID。查询路径批量去权威存储校验候选的有效状态、祖先及当前 ACL，再返回现名与分页游标。

```sql
SELECT file_id,name,latest_version_id FROM file_entry
WHERE ns_id=:ns AND state='LIVE'
  AND name_key LIKE :prefix
ORDER BY name_key,file_id LIMIT :n;
```

前缀查询用 namespace、状态、`name_key` 和 `file_id` 索引，选择合适的 collation 或 operator class。包含匹配和语言分词用专门的索引，避免通配符全表扫描。单文件授权只允许在已授权 ID 内搜索。

异步索引可能留有旧名称和已删除条目。展示命中或摘要前先过滤。搜索不承诺立即读到自己的写入，客户端可叠加近期变更。索引延迟或不可用时，退回 scope 内 SQL 前缀查询或提示暂不可用，目录浏览与下载可以继续。Outbox 重放时用 `row_rev` 拒绝过时更新。

按 namespace 给索引分区，批量更新，限制每页条数。缓存 scope 与查询结果后仍要复核权限。小 namespace 可以直接用 SQL，无需单独的搜索集群。

### P2.2 冷热分层、恢复与对账

只有仅被低访问频率的历史版本引用的块才可进冷层。只要某个有效文件的 latest 引用了该 generation，就必须保持快速读取。归档期间 manifest、哈希和 generation 身份保持不变。

```sql
SELECT 1 FROM version_chunk vc
JOIN version v ON (v.ns_id,v.version_id)=
                  (vc.ns_id,vc.version_id)
JOIN file_entry f ON (f.ns_id,f.file_id)=
                     (v.ns_id,v.file_id)
WHERE vc.ns_id=:ns AND vc.hash=:hash
  AND vc.generation=:gen
  AND f.latest_version_id=v.version_id
  AND f.state='LIVE' LIMIT 1;
```

这条查询只检查有效的 latest 引用。Trash 策略、staged pin、恢复 pin 和有效下载租约要单独检查。按条件切换层级或位置之前，在块锁或迁移锁下重查。校验目标位置，并将旧副本保留至宽限期结束。从 seal 到发布保留热读 pin，避免某个块正成为 latest 时被迁入冷层。

下载冷档历史版本先调用 `POST :request-restore`，返回 `202` 和可轮询的恢复状态。Worker 恢复和校验字节后才可签正常 GET。迁移失败时保留原来的已验证位置。对账发现损坏或悬空引用时，从已验证副本修复并告警。区域故障时，将对象复制进度与 SQL 恢复前沿交叉核对，只提供已验证数据。最近未复制到恢复前沿的数据明确标为不可用。

按 namespace、哈希与时间对 PB 级对象清单、候选检查、迁移和对账做批处理。结合增量任务、抽样和周期全量清单，限制 I/O 以保证交互流量。按保留策略、实际读频率、恢复延迟及请求费用决定分层。监控各层用量、复制延迟和孤儿字节。审计事件不包含敏感文件内容或完整签名 URL。

## 不变量与验证

1. Latest 始终指向完整且已验证的 `READY` 版本。
2. 基于同一 base 的并发保存会保留双方修改，重试也不会创建重复版本。
3. 元数据与变更日志同事务提交。漏掉通知后可从变更流补拉。
4. GC 保留有效、历史、冲突或活跃 staging 引用可达的每个块 generation，也保留恢复与在途下载所保护的块。
5. 每次授权由权威 ACL 以及文件、版本和块的归属关系决定。缓存、索引、去重和签名 URL 都不得扩大授权范围。

用故障注入验证这些不变量，并跟踪长尾延迟与恢复表现，即使平均吞吐看上去良好。

<div class="table-scroll" role="region" aria-label="故障注入与指标" tabindex="0">

| 边界 | 故障注入与断言 | 指标 |
| --- | --- | --- |
| 上传和提交 | 上传到 50% 时断网，丢失回调或 ACK，重复 `op_id`，乱序发送 10 GiB manifest，提交错误哈希，以及对象写入后注入 SQL 失败。确认只有完整版本可发布，重试能取回原结果。 | API 和 DB p95/p99、待处理时长、verify 和 commit 延迟、增量比例、配额预留泄漏、校验和失败 |
| 目录和冲突 | 同一 base 并发保存、目录互移、离线编辑时删除文件。断言目录无环、草稿未丢、版本不重复。 | 冲突率、各 namespace 热点 |
| 同步与授权 | Bootstrap 期间增删条目、游标过期、撤销与签发 URL 竞争、4M 台设备在繁忙 workspace 扇出期间重连。验证补拉覆盖、授权时限和本地操作持久化。 | Change lag、通知连接 churn、各 scope 拉取延迟 |
| 存储与区域灾备 | 让 GC 与 seal、restore 并发，并在副本滞后时模拟区域故障。检查可达引用得到保护，并在开放版本读取前校验恢复前沿。 | 副本恢复前沿延迟、孤儿和悬空块、下载校验和失败、GC 积压 |

</div>

客户端可以按对象存储的吞吐传输不可变字节，由 namespace 分片决定哪个版本是 latest、谁能读取，以及设备可以补拉哪些变更。并发时，保留冲突版本并复查 GC roots，才能守住内容。容量规划也因此要分别看传输带宽、元数据与保留量、连接扇出，以及特别繁忙的共享 namespace。
