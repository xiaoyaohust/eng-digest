---
title: "设计支持权限继承的层级文件系统"
description: "基于用户组 ACL、目录继承权限、SQL 鉴权查询与安全撤销机制构建企业级文件权限平台。"
socialTitle: "设计支持权限继承的层级文件系统"
socialDescription: "用主体集合与祖先作用域集合在 ACL 表上求交，把目录移动、权限撤销与预签名下载的安全边界一次说清。"
socialImage:
  src: "/social/auto/system-design/hierarchical-file-authorization.png"
  alt: "设计支持权限继承的层级文件系统分享卡片"
  width: 1200
  height: 627
lang: zh-CN
draft: false
---

一个文件服务画起来很简单，直到面试官追问一句：“Alice 在 Engineering 组，Engineering 组对某个父目录有读权限，而管理员刚刚把 Alice 移出了这个组。她现在还能下载这个目录下的文件吗？”这一问瞬间串起了用户身份、组成员关系、目录树、权限继承、缓存以及对象存储下载链接。

面试里最清晰的心智模型，是**两个集合在一条 ACL 记录上相遇**：

- **谁在请求？** 当前用户加上她所属的用户组。
- **权限能从哪儿来？** 目标文件或目录加上它的全部祖先目录。
- **请求什么操作？** 某项具体权限，例如 `READ`。

只要存在一条匹配的授权记录就放行，否则**默认拒绝（deny by default）**。本文采用仅允许（allow-only）的 ACL 模型与直接（非嵌套）组成员关系。显式拒绝、公开分享链接以及基于属性的规则都是合理扩展，但此刻一并塞进来只会遮住核心架构。

## 画架构图之前，先把权限契约定清楚

每个资源要么是文件，要么是目录。除根目录外，每个资源有且仅有一个父目录；目录可以包含子目录与文件。挂在目录上的授权作用于该目录及其全部后代；挂在文件上的授权只作用于该文件本身。所有 ID 和关系严格限定在租户内：来自其他组织的资源 ID 绝不能被当前租户的查询解析出来。

在本设计中，`READ` 允许查看元数据、列出可读目录的子项以及下载可读文件；`WRITE` 允许在目录内创建、修改或删除子项，但**不会隐式附带** `READ`；`ADMIN` 允许修改权限并包含 `READ` 和 `WRITE`。这些是具体的产品语义，而非放之四海而皆准的词典定义，面试时务必显式说清。新创建的子节点自动继承父目录的授权，无需复制 ACL 行。

P0 操作包括创建目录、上传文件、列目录、下载文件、授予或撤销 ACL 以及增删组成员；P1 扩展权限来源解释、移动/重命名/删除、审计日志与搜索。鉴权必须发生在返回任何信息**之前**，哪怕只是文件名、路径、文件大小或“资源是否存在”的信号。面对安全敏感决策，宁可暂时报错或误拒，也绝不能误放行。

容量规划方面，假设有 1,000 万日活跃用户，每人每天发起 40 次元数据、列目录或下载请求，合计约 **4 亿次/天**，平均 **4.6K 次/秒**；按 8 至 10 倍峰值估算，需要承接约 **40K 次鉴权/秒**。假设 4.5 亿个文件平均体积 2 MB，未计副本前文件内容总计逼近 **900 TB**，因此文件字节必须放在对象存储中，而不是 PostgreSQL 里。数据库需要容纳的则是约 5,000 万个目录、ACL 记录、组成员关系、索引和目录闭包表。以上属于规划假设，并非实测流量。

## 总体架构

```mermaid
flowchart TB
    C[客户端] --> G[API 网关<br/>认证用户与租户身份]
    G --> F[文件与目录服务]
    F -->|校验用户、资源与动作| A[鉴权服务]
    A -->|权威关联查询| D[(PostgreSQL<br/>资源、用户组、ACL、闭包表)]
    A -->|ALLOW 或 DENY| F
    F -->|仅在鉴权通过后签发<br/>短时上传或下载链接| C
    C <-->|直接上传或下载字节流| O[(私有对象存储)]
    F -->|元数据变更| D
    D --> X[事务发件箱]
    X --> Q[事件中继]
    Q --> S[搜索索引]
    Q --> U[审计落盘与清理工作池]
```

网关只认证调用方是*谁*，无法推断此人能不能读某个具体文件。文件服务在暴露任何元数据或签发对象存储链接之前，必须先询问鉴权服务。选用 PostgreSQL 作为初始权威数据源，是因为这套鉴权天然要关联资源、祖先目录、ACL 与组成员四类关系，而且权限修改与目录移动都离不开事务保证。[PostgreSQL 事务](https://www.postgresql.org/docs/current/tutorial-transactions.html)能确保相关数据库变更原子地同时生效。

对象存储严格私有，SQL 中只保存 `object_key` 而不存文件正文。搜索建索引与审计投递走事务发件箱：元数据变更与发件箱行在同一事务里提交，后台工作池随后异步投递并重试。消息队列绝**不在**鉴权主路径上；最终一致的搜索结果只算候选集，能否展示给用户仍由权威鉴权一锤定音。

## 五张核心关系表

| 表名 | 关键字段 | 设计用途 |
| --- | --- | --- |
| `principals` | `(tenant_id, principal_id)`、`principal_type`（`USER` 或 `GROUP`） | 统一承接个人与用户组两类 ACL 授权对象 |
| `group_members` | `(tenant_id, group_id, user_id)` | 记录直接组成员关系，避免把组 ACL 复制给每个成员 |
| `resources` | `(tenant_id, resource_id)`、`parent_folder_id`、`resource_type`、`status`、`object_key` | 维护单父节点的权威目录树与文件元数据 |
| `folder_closure` | `(tenant_id, ancestor_folder_id, descendant_folder_id, depth)` | 预计算目录祖先关系，加速继承权限查询 |
| `acl_entries` | `(tenant_id, resource_id, principal_id, permission)` | 记录直接挂在单个文件或目录上的授权 |

`resources.parent_folder_id` 是权威父子关系，闭包表（closure table）只是**派生索引**，而非另一棵可独立编辑的树。每个目录有一条深度为 0 的自反记录；对于 `A → B → C`，表里同时存有 `A → B`、`B → C` 与 `A → C`。文件本身不需要写入闭包表：只需取文件的父目录，再查该父目录的闭包行，就能拿到全部继承作用域。按 4.5 亿文件、平均深度 7 算，如果把文件也塞进闭包表，会白白造出数十亿条多余记录。

```mermaid
flowchart LR
    Alice[用户：Alice] -->|属于| Eng[用户组：Engineering]
    Eng -->|READ 权限| A[目录 A]
    A -->|包含| B[目录 B]
    B -->|包含| X[文件 X]
    P[主体集合：<br/>Alice + Engineering] --> J{存在匹配 ACL？}
    R[作用域集合：<br/>文件 X + 目录 B + 目录 A] --> J
    J -->|Engineering 在目录 A 有 READ| Allow[允许读取 X]
    J -->|无匹配授权| Deny[默认拒绝]
```

所有主键和外键都带上 `tenant_id`，从约束层面杜绝跨租户挂载资源或主体。同时约束合法的 `resource_type` 与 `permission` 枚举，校验父节点必为目录、组标识必为用户组，并保证目录移动绝不形成环路。关键索引包括：用于列目录的 `(tenant_id, parent_folder_id, resource_id)`、用于查用户所属组的 `(tenant_id, user_id, group_id)`、用于查祖先目录的 `(tenant_id, descendant_folder_id, ancestor_folder_id)` 以及用于查 ACL 的 `(tenant_id, resource_id, permission, principal_id)`。其中反向组成员索引尤为关键：按 `group_id, user_id` 排序的主键只能高效回答“Engineering 里有谁”，回答不了“Alice 在哪些组里”。

## 值得在白板上讲透的一条鉴权 SQL

执行 `authorize(tenant, Alice, File X, READ)` 时，先构造 Alice 的主体集合与文件 X 的作用域集合，再检查是否有合法 ACL 同时命中两边。在本文约定的语义下，`ADMIN` 包含 `READ`，而单独的 `WRITE` 不授予 `READ`。

```sql
WITH target AS (
    SELECT resource_id, parent_folder_id, resource_type
    FROM resources
    WHERE tenant_id = :tenant_id
      AND resource_id = :resource_id
      AND status = 'ACTIVE'
),
scopes AS (
    -- A direct grant on the file or folder.
    SELECT resource_id FROM target

    UNION

    -- For a file, start at its parent; for a folder, start at itself.
    SELECT fc.ancestor_folder_id
    FROM target t
    JOIN folder_closure fc
      ON fc.tenant_id = :tenant_id
     AND fc.descendant_folder_id = CASE
           WHEN t.resource_type = 'FILE' THEN t.parent_folder_id
           ELSE t.resource_id
         END
),
requester_principals AS (
    SELECT :user_id AS principal_id

    UNION

    SELECT gm.group_id
    FROM group_members gm
    WHERE gm.tenant_id = :tenant_id
      AND gm.user_id = :user_id
)
SELECT EXISTS (
    SELECT 1
    FROM acl_entries a
    JOIN scopes s ON s.resource_id = a.resource_id
    JOIN requester_principals p ON p.principal_id = a.principal_id
    WHERE a.tenant_id = :tenant_id
      AND a.permission IN ('READ', 'ADMIN')
) AS allowed;
```

对于属于 Engineering 的 Alice 请求读取文件 X：主体集合是 `{Alice, Engineering}`，作用域集合是 `{文件 X, 目录 B, 目录 A}`，正好命中 `(目录 A, Engineering, READ)`，返回 `true`。如果目标不存在、已删除或属于其他租户，作用域集合为空，自然返回 `false`。生产实现里还须确保已删除的祖先目录不会留下仍处于 `ACTIVE` 且可访问的子节点。安全关键鉴权必须路由到主库，或者路由到具备**可证明撤销时延上限**的只读副本；滞后的只读副本会制造和过期缓存一模一样的越权放行漏洞。

这条查询的复杂度只受目录树深度与用户所属组数量约束，绝不会全表扫描整个租户的文件。闭包表换来了极低成本的读鉴权，代价是移动庞大子树时写开销更高，这在读远多于写的权限系统里是有意为之的权衡。如果业务上目录移动极其频繁、预计算闭包维护代价过高，可以考虑改用[递归 CTE](https://www.postgresql.org/docs/current/queries-with.html)。

### 不展开百万用户，也能解释权限来源

为了回答“为什么 Alice 能访问文件 X？”，只需复用同一套作用域和主体构造逻辑，把 `EXISTS` 换成返回每条命中 ACL 的资源、主体和权限，就能给出清晰路径，比如“Engineering 组在目录 A 上拥有 READ 权限”。面试官常会顺势追问一条 `JOIN`/`GROUP BY` 查询：“哪些用户组授予了访问权限，每个组各自有多少直接成员？”

```sql
WITH target AS (
    SELECT resource_id, parent_folder_id, resource_type
    FROM resources
    WHERE tenant_id = :tenant_id
      AND resource_id = :resource_id
      AND status = 'ACTIVE'
),
scopes AS (
    SELECT resource_id FROM target
    UNION
    SELECT fc.ancestor_folder_id
    FROM target t
    JOIN folder_closure fc
      ON fc.tenant_id = :tenant_id
     AND fc.descendant_folder_id = CASE
           WHEN t.resource_type = 'FILE' THEN t.parent_folder_id
           ELSE t.resource_id
         END
)
SELECT a.principal_id AS group_id,
       p.display_name,
       COUNT(DISTINCT gm.user_id) AS direct_member_count
FROM scopes s
JOIN acl_entries a
  ON a.tenant_id = :tenant_id
 AND a.resource_id = s.resource_id
JOIN principals p
  ON p.tenant_id = a.tenant_id
 AND p.principal_id = a.principal_id
 AND p.principal_type = 'GROUP'
LEFT JOIN group_members gm
  ON gm.tenant_id = a.tenant_id
 AND gm.group_id = a.principal_id
WHERE a.permission IN ('READ', 'ADMIN')
GROUP BY a.principal_id, p.display_name
ORDER BY a.principal_id;
```

用 `LEFT JOIN` 可以把“已获授权但当前成员数为 0 的空组”也保留在结果里；`COUNT(DISTINCT ...)` 则避免同一个组因在多层祖先上都有授权而重复计数成员。注意这个数字表示**各组的直接成员数**，不是有权访问该文件的去重总人数。如果真要回答“究竟有哪几个人能访问文件 X？”，需要把直接授权用户和这些授权组的成员合并后按 `user_id` 去重；一旦挂了全员组，结果可能合法地包含上百万人，因此 API 应当分页，或优先展示授权组与直接用户，而不要同步展开全部成员。

千万不要把组授权物化成逐用户的 ACL 行，也不要把目录授权物化成逐后代的 ACL 行。Engineering 对目录 A 的一条授权，就算 Engineering 有 10 万名成员、目录 A 下有数百万个文件，在表里也必须始终只占**一条 ACL 记录**；成员归属与祖先继承一律在鉴权时动态解析。

## 读取、列目录、上传与下载路径

调用 `GET /folders/{id}/children` 时，先校验调用方对目标目录的 `READ` 权限，**通过后再**利用 `(tenant_id, parent_folder_id, resource_id)` 索引按游标分页查询直接子项。在仅允许模型中，目录上的 `READ` 天然继承给全部子项，因此不必再对每个子项单独发起鉴权 RPC，只需过滤掉未就绪或已删除资源。反过来，文件 X 上的直接 `READ` 权限可以放行 `GET /files/X`，却绝不意味着可以列出 X 所在父目录的内容：对子项的直接权限从不倒推父目录的浏览权限。

上传流程则是：先校验父目录的 `WRITE` 权限，写入一条 `PENDING` 元数据记录，签发短时上传链接，上传完成后校验对象实际落盘，再把元数据标为 `ACTIVE`。后台清理任务定期回收废弃的 `PENDING` 记录与孤儿对象。客户端既无权自行挑选任意对象键，也无权把未经校验的上传直接变成可见文件。

下载时，先校验文件 `READ` 权限，再读取 `object_key` 并签发短时预签名链接。务必清楚：预签名链接属于**持票即用凭证（bearer capability）**，拿到链接的人即便随后 ACL 被撤销，在链接或其签名凭证过期之前依然能继续下载。[Amazon S3 预签名 URL 文档](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)说明了其有效期与凭证行为。把链接有效期收紧到 1 至 5 分钟能够缩小暴露窗口，但无法彻底消除它。如果产品硬性要求每次字节流请求都必须实时复核权限，就需要经由带鉴权的下载代理或等效拦截层中转，并接受由此带来的额外带宽和延迟成本。

## 权限撤销是检验一致性的试金石

```mermaid
sequenceDiagram
    participant Admin as 管理员
    participant DB as 权威数据库
    participant Auth as 鉴权服务
    participant Client as 客户端
    Admin->>DB: 删除 Alice 组成员或 ACL + 写入发件箱
    DB-->>Admin: 事务提交成功
    Client->>Auth: 提交之后发起新的 READ 校验
    Auth->>DB: 读取最新成员关系、目录层级与 ACL
    DB-->>Auth: 无匹配授权
    Auth-->>Client: 返回 DENY
    Note over Client,Auth: 此前已签发的预签名 URL 需要独立的过期策略管控
```

缓存一条 10 分钟有效的 `ALLOW` 决策，等于让刚刚提交的权限撤销在整整 10 分钟里形同虚设。最安全的基线策略是：**不做正向鉴权结果缓存**。短时缓存 `DENY` 顶多让刚获授权的用户晚几秒看到文件，但绝不会泄露受保护数据。组成员缓存面临和 ACL 缓存一模一样的过期放行隐患。若在更大规模下确实需要正向缓存，必须引入明确的撤销失效协议并论证其故障行为；单靠 TTL 换来的只是*有界暴露窗口*，而非即时撤销。

一致性承诺也要表述精准：在撤销事务提交**之后才发起的**鉴权请求，绝不能再读到旧的成员关系、旧 ACL 或旧目录层级。至于撤销前已经通过校验的在途请求，以及此前已经发出去的预签名 URL，属于另一类竞态；如果需求连这两者都要立刻截断，就必须引入更严格的请求串行化或下载代理拦截。一旦鉴权数据库不可达，系统必须**默认拒绝（fail closed）**，返回拒绝或服务不可用，绝不凭推测放行。

## 移动目录会直接改变继承权限

假设 Engineering 组对目录 A 有读权限，目录 A 下有目录 B 和文件 X。现在把目录 B 移动到目录 C 下：文件 X 的祖先集合里移除了 A、加入了 C。文件 ID 和直接 ACL 丝毫未变，实际生效权限却已经改变。

执行移动前，先校验调用方对目录 B 拥有约定的管理权限、对目标目录 C 拥有 `WRITE` 权限，并利用闭包表索引核查 C 既不是 B 本身，也不是 B 的后代，杜绝成环。接着在**同一个事务**里同时更新 B 的 `parent_folder_id` 与受影响的闭包表记录。并发的目录移动与权限变更必须串行化或冲突重试，防止任何操作基于半更新状态的目录树提交。事务一经提交，后续鉴权就必须立刻看到新层级；“先改父节点、后台异步补修闭包表”的做法会直接撕开安全漏洞窗口。

这种更新的代价正比于被移动子树大小乘以新旧祖先集合大小。如果百万级目录的大子树移动很常见，就要重新权衡闭包表：要么把超大移动排进队列并置为默认拒绝的 `MOVING` 状态，要么换用其他带清晰切换机制的层级表示，绝不能只改 `parent_folder_id` 却放任继承查询继续读旧闭包。删除目录或文件时，先在元数据里标记不可访问，再异步清理对象存储字节：清理失败顶多浪费一点存储空间，绝不会导致已删数据继续暴露。

## 搜索、审计与规模扩展

搜索索引是最终一致的。搜索时只从索引里取*候选资源 ID*，再用最新权威数据批量鉴权，通过后才展示标题或正文片段。由于过滤后可能剩不下几条，查询侧需要适当多拉（over-fetch）直到凑足一页已授权结果，别只拉前十条过滤完交一页空白。绝不要把嵌在搜索索引里的过期 ACL 快照当成最终访问裁决。

每一次授权、撤销、成员变更、目录移动与删除都要记录操作者、租户、目标资源、时间与结果。把权限变更与审计发件箱行放进同一个数据库事务提交，再由幂等消费者写入不可变审计存储。这样既让审计投递不拖慢同步鉴权路径，又不让成功的数据库变更依赖不可靠的尽力消息推送。

按 `tenant_id` 分片可以让单个租户内的资源、用户组、层级与 ACL 关联始终留在本地分片；超大型租户则分配独立分片。如果鉴权吞吐攀升到每秒数十万次，关系表关联经实测成为瓶颈，可以演进到专用的权限关系图服务；但即便换了引擎，权限继承、即时撤销与默认拒绝的语义定义依然一个都不能少。

## 面试总结

这套系统的本质是**租户隔离的资源树叠加权限关系图**。只要用户自身或其所属用户组在目标资源或任意祖先目录上匹配到 ACL 就放行，否则默认拒绝。PostgreSQL 守住成员关系、ACL、目录树及所有变更事务的权威性，对象存储承载文件字节，搜索与审计作为异步消费者解耦在外。真正拉开面试差距的追问，从来不是“哪款数据库最时髦”，而是权限撤销、目录移动、缓存陈旧、搜索过滤和预签名链接这些边界场景，能不能一一守住安全契约。
