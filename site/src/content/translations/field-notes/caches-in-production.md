---
title: "缓存的生产实践"
description: "共享应用缓存怎样减少重复读取，旧值怎样在失效后重新出现，以及缓存变冷时怎样保护数据库。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/caches-in-production.zh-CN.png"
  alt: "同一个热键的上千次未命中，经请求合并后只触发一次数据库读取"
  width: 1200
  height: 627
---

促销期间，商品详情服务每秒收到 50,000 次针对同一件商品的读取请求。每次请求都取出同一行数据库记录，解码，再组装同样的公开字段。如果接口用两个独立的函数检查购买资格和价格，一次请求甚至可能把这一行读两遍。在两个函数之间传递记录，就能省掉单次请求里的重复查询。让多次请求共用公开字段的组装结果，则能减少整个服务的数据库查询和应用计算。

假设压测表明，在写入和其他查询仍能达到延迟目标的前提下，这条读路径每秒能用 2,000 次数据库查询。假设每次未命中只发一次查询，且没有重试或请求合并。缓存命中率为 95% 时，每秒仍有 2,500 次查询抵达数据库，已经超出预算。降到 80% 时，每秒就是 10,000 次。缓存整层不可用且所有读取都回源时，50,000 次查询全会落到数据库上。在这个简化模型里，96% 是恰好守住上限的最低命中率，此时没有任何余量。

```math
Q_{\mathrm{db}} = Q_{\mathrm{read}}(1-h), \qquad
1 - \frac{2{,}000}{50{,}000} = 0.96
```

这些是假设数字，只对应一条路由和一个缓存键。若业务能接受复制延迟，而且读取能分到多个副本，只读副本可以分担流量。各副本仍需执行收到的每一次查询。如果突发流量集中到同一个副本，或者为了读到最新值而集中到主库，压力依然落在一台机器上。如果一次未命中会触发多条查询，先乘以每次回源的查询数，再算重试。引入缓存，就多了一份有自己生命周期的副本。权威记录仍在数据库里，应用要决定何时可以用副本作答，以及副本答不了时可以放多少流量过去。

## 先在进程里放一张表

从一张以商品 ID 为键的哈希表开始。每项存公开结果和过期时刻。查找时先对键做哈希，找到条目，再用单调时钟检查期限。单调时钟用来测量经过的时间，系统墙上时钟校准时它不会跳变。条目可用就是命中，条目缺失或已过期就是未命中。未命中时，取出记录，组装公开结果，写入缓存并设置存活时间（TTL），也就是条目仍可视为新鲜的时长。写入时，可以在数据库提交后删除这一项。

对于规模小、工作集有限的单个进程，这已经够用。工作集是会被反复访问的那批数据。条目可以直接保存请求处理器所需格式的不可变对象。一次命中只需查表，省掉序列化和网络往返。按内存或估算的对象权重限制表的大小。TTL 限制条目的年龄，容量上限则限制一批不同的键在过期前能占掉多少内存。

运行十个进程，同一件商品就可能在内存里放十份。写入者能清掉自己的副本，其余九个进程还可能继续返回上一版。重启一个进程会清空它自己的工作集，集中发布则可能让十个进程一起变冷。若多个线程在回填完成前都发现同一个条目到期，它们可能各查一遍同一行。共享缓存减少进程之间的重复存储，也让大家有一个共同的失效位置。它带来一次网络依赖，并发未命中也依旧需要处理。

## 哪一层可以作答

HTTP 缓存保存符合规则的响应，通常以方法和目标 URI 为键，并按适用的请求头匹配规则选择副本，例如 `Vary`。浏览器未命中时，请求继续走到下一跳。内容分发网络（CDN）可以在边缘作答，Varnish 或 NGINX 缓存这类反向代理可以在离应用更近的地方作答。源站提供新鲜度指令和验证器，运维也可以清除共享 HTTP 缓存的条目。[浏览器与移动 App：系统中的客户端](/zh/field-notes/browsers-and-mobile-apps/)讲设备端存储和验证。[内容分发网络（CDN）的生产实践](/zh/field-notes/content-delivery-networks/)讲边缘缓存键、清除操作和回源护盾。

即使每位调用者收到的 HTTP 响应不同，应用也可以共用同一条商品记录。进程内缓存存放应用对象，共享缓存则可以在整个服务的实例之间保存编码后的记录，Redis 或 Memcached 都能用于这种部署。缓存键和失效规则由应用代码负责。共享缓存未命中时，服务查询数据库。数据库缓冲池缓存索引页和表数据页，由存储引擎管理。命中缓冲池省掉的是一次存储读取，数据库仍要执行查询、判断记录是否对当前事务可见，再返回结果。

<figure>
  <a href="/images/field-notes/caches-in-production/read-path-zh.svg" title="查看原图"><img src="/images/field-notes/caches-in-production/read-path-zh.svg" width="640" height="790" loading="lazy" decoding="async" alt="请求逐层未命中时，会从浏览器走到 CDN、反向代理、应用本地缓存、共享应用缓存和数据库。前三层可以缓存 HTTP 响应。数据库缓冲池缓存数据页，页面未命中时再访问存储。" /></a>
  <figcaption>图 1. 每层都能省掉不同的工作。浏览器和 CDN 两篇文章详细介绍了 HTTP 层。</figcaption>
</figure>

这里画的是一条示意路径。许多私有响应会绕过共享 HTTP 缓存。负载均衡器可能把前后两次请求分给不同进程，API 网关也可能在应用查找对象前完成身份验证或路由。[负载均衡器的生产实践](/zh/field-notes/load-balancers/)、[API 网关的生产实践](/zh/field-notes/api-gateways/)和 [Web 服务器与应用服务器的生产实践](/zh/field-notes/web-and-application-servers/)分别讲这些交接。

缓存键决定哪些调用者可以共用一个值。服务可以把公开字段存到 `product:v2:42:en-US`，其中 `v2` 是编码格式版本，42 是商品 ID，`en-US` 是语言和地区设置。购买资格和账户专享价格另外组装。如果结果随租户、货币、区域或权限判定而变化，就把相关输入纳入键，或者让这份结果绕开共享缓存。数据需要授权时，每个请求都要在返回数据前通过权限检查。键每多一个维度，复用机会就会减少，所以尽量只缓存能安全共享的最小结果。

## 把缓存放进读写路径的四种方式

### 由应用在未命中时加载

在 `cache-aside`（旁路缓存）模式下，应用先按键查缓存。命中就解码并返回。未命中则先取得一次数据库查询的额度，再读记录并尝试回填。即使回填失败，这位调用者仍可以拿到有效的数据库结果。如果起初的缓存查询超时，应用已经花掉部分请求时间。后续回源要和普通未命中一样受限。

写入时，应用先提交数据库事务，再删除缓存条目。先更新缓存会暴露未提交的数据。如果发布新值后发生未命中，例如条目正好被驱逐，读取线程仍可能从数据库拿到旧值。它的回填可能在事务提交后完成，把旧值重新写入缓存。先删缓存也有相同的竞态，因为旧版本在一段时间内仍是数据库里已提交的版本。先提交再删除能处理通常的顺序，但更早开始的读仍可能晚于这两步完成。数据库提交和缓存删除没有共同的事务。提交后如果删除失败，已有条目可能在整个剩余 TTL 内返回旧版本。如果写入前刚回填过，剩余时间就接近完整 TTL。

### 由缓存接口负责加载或写入

在 `read-through`（读穿）模式下，应用调用一个已注册加载器的缓存接口。接口先查缓存，未命中时自己去数据源取值、缓存并返回结果。进程内库可以实现这个接口，位于远程缓存之前的服务也可以实现它。这一层可以给所有调用者统一设置超时、负缓存和请求合并。绕开接口完成的写入仍要通知缓存失效。

在 `write-through`（直写）模式下，缓存接口在写请求中同步写入存储，等待所需步骤完成后才确认成功。一种顺序是先提交数据库，再向缓存发布已提交的值。如果进程在二者之间崩溃，写入已经持久化，副本仍可能陈旧。如果客户端在提交之后收到错误，就需要幂等机制，让同一操作的重试与原操作产生相同的效果。多个写入者并发发布时，仍需按版本排序。

在 `write-behind`（异步回写）模式下，缓存接口先接受写入，再安排数据库更新。接口可能立即返回新值，此时直接查数据库还会读到旧值。进程一旦崩溃，只留在内存里而且已经确认的写入就可能丢失。如果先写入持久队列或日志，再确认接收，进程恢复后仍能找到待写入的数据。消费队列时，仍要针对每个键按顺序应用更新、处理重复、限制积压。写入落库前，待处理更新是权威记录的一部分。驱逐缓存副本时，待写入的数据也必须能保住。

<figure>
  <a href="/images/field-notes/caches-in-production/write-paths-zh.svg" title="查看原图"><img src="/images/field-notes/caches-in-production/write-paths-zh.svg" width="640" height="900" loading="lazy" decoding="async" alt="四组时序分别显示旁路缓存怎样读写，读穿怎样由缓存接口负责加载，直写怎样在落库并发布到缓存后确认，以及异步回写怎样先确认再落库。旁路缓存删除失败时，旧值仍可被读到。" /></a>
  <figcaption>图 2. 四种路径中，提交、缓存可见和确认成功发生在不同的时点。</figcaption>
</figure>

<div class="table-scroll cache-table" tabindex="0" role="region" aria-label="四种缓存用法对比">

<table role="table">
  <thead role="rowgroup">
    <tr role="row">
      <th scope="col" role="columnheader">模式</th>
      <th scope="col" role="columnheader">读到的值</th>
      <th scope="col" role="columnheader">写入路径</th>
      <th scope="col" role="columnheader">崩溃边界</th>
      <th scope="col" role="columnheader">适用条件</th>
    </tr>
  </thead>
  <tbody role="rowgroup">
    <tr role="row">
      <th scope="row" role="rowheader"><code>cache-aside</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">读到的值</span><span>命中可能落后于已提交记录</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">写入路径</span><span>应用先提交再删除</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">崩溃边界</span><span>已提交的写入保留，删除可能遗漏</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">适用条件</span><span>应用控制读写</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>read-through</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">读到的值</span><span>加载器处理未命中，命中可能滞后到副本失效</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">写入路径</span><span>另一个写入方提交后通知缓存</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">崩溃边界</span><span>已提交的写入保留，回填可以重试</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">适用条件</span><span>调用方共用加载策略</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>write-through</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">读到的值</span><span>发布完成前，缓存可能落后</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">写入路径</span><span>接口在提交和发布后确认</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">崩溃边界</span><span>提交结果可以保留，发布或确认可能没有完成</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">适用条件</span><span>写入延迟预算允许同步落库</span></td>
    </tr>
    <tr role="row">
      <th scope="row" role="rowheader"><code>write-behind</code></th>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">读到的值</span><span>写入排队时，缓存可能比数据库更新</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">写入路径</span><span>接口接收写入后再消费队列</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">崩溃边界</span><span>已确认且仅在内存中的写入可能丢失</span></td>
      <td role="cell"><span class="cache-table-label" aria-hidden="true">适用条件</span><span>可以持久地缓冲写入并允许延后落库</span></td>
    </tr>
  </tbody>
</table>

</div>

## 条目到期与版本失效

按写入时间计算的 TTL 从条目写入缓存时开始，只限制这份条目可以被视为新鲜的时间。数据在写入时就可能已经落后。按访问时间计算的过期策略会在命中时延长条目的寿命，因此热门的旧条目可能一直有效。数据有最大陈旧时间要求时，应使用绝对的新鲜度截止时刻或版本检查。如果同一对象存在两层缓存，从共享层读到对象再放入本地层时，重设完整 TTL 会延长它的寿命。可以保留原截止时刻，或让本地 TTL 不超过剩余寿命。

失效通知表明某次已知的变更使副本过时。写入路径可以当场尝试删除。在更新记录的同一个数据库事务里写一条失效事件，则可以在失败后找回这次删除的意图。随后由转发程序投递，失败时重试。这种做法叫事务发件箱。数据库事务涵盖事件记录，消息投递和缓存更新在事务之外。要监控投递延迟。消费者可能收到重复事件，也可能晚收到旧事件，所以要按键和版本处理，使重复执行的效果一致。本地副本还需要在失去失效事件流后恢复，例如先丢弃受影响的本地键，再信任共享层的命中。

删除成功，早先的读取仍可能让旧值复活。读者 A 未命中，从数据库读到版本 7，然后暂停。写入者提交版本 8 并删除缓存。读者 B 先把版本 8 填进去。如果 A 后来无条件写入版本 7，就会覆盖版本 8。即使 B 从未出现，A 仍然能把版本 7 填回空位。与缓存中的值比较版本可以拦住第一种情况。第二种情况要保留最低可接受版本，也叫版本栅栏，或使用可被失效操作撤销的租约。

<figure>
  <a href="/images/field-notes/caches-in-production/stale-refill-zh.svg" title="查看原图"><img src="/images/field-notes/caches-in-production/stale-refill-zh.svg" width="640" height="672" loading="lazy" decoding="async" alt="读者 A 在写入者提交版本 8 之前读取版本 7。写入者清掉旧值，同时记录最低可接受版本为 8。之后即使缓存值为空，回填版本 7 的尝试也会被拒绝。" /></a>
  <figcaption>图 3. 值为空时仍可以保留版本约束。最低可接受版本的保留时间，要比它需要拒绝的旧回填更长。</figcaption>
</figure>

让数据库从同一份快照返回数据和版本号，缓存端则要以原子操作完成版本比较和回填。值可以用短 TTL。版本栅栏应单独保存，覆盖延迟回填和陈旧源读取可能持续的时间，也可以在栅栏缺失时向权威数据源核验。失效事件还没到时，缓存无从知道已有新版本。要求读到自己刚写入的值时，调用方可以带上最低可接受版本，跳过版本更低的缓存，从主库或确认已追上该版本的副本读取。删除成功后，如果用落后的从库回填，也会遇到同一问题。改从主库回填，或确认从库达到所需版本后再回填，就能堵上这条路径。

版本也可以放进键里，例如 `product:42:rev8`。迟到的 `rev7` 回填无法覆盖 `rev8`。读取者必须通过可靠的版本指针，或请求已经持有的快照，知道应该用哪个版本。指针陈旧，选中的值也会陈旧。每次读取都去查最新指针，又可能把数据库往返加回来。父对象能发布不可变子对象的引用时，带版本的键尤其合适。

## 缓存内部怎样取舍

一张只能存三个条目的表反复用到 A、B、C。一份报表接下来各访问 D、E、F 一次。如果每个新对象都能进缓存，最近最少使用（LRU）就会驱逐 A、B、C。一次扫描就赶走了平时有用的三个条目。精确 LRU 可以用哈希表加双向链表实现。每次命中都要移动条目并修改共享元数据，并发争用时这也有成本。Memcached 的分段 LRU 用多个队列和后台维护来近似访问的新近程度，减少请求路径上的工作。访问时的过期检查和后台扫描会在不同时间回收条目。一个过期对象可能已经不能用于作答，却还占着内存。[Memcached 实现说明](https://memcached.org/blog/modern-lru/)

最不经常使用（LFU）偏向保留访问次数高的条目。如果一直累积历史次数，就可能在热度已经转移后还留着昨天最热门的商品。TinyLFU 用有限大小的频率草图估算近期访问次数。草图是一组可共享的紧凑计数器，并会定期衰减。决定是否收进一个新条目时，它会拿新候选和待驱逐候选比较。带窗口的 TinyLFU（`W-TinyLFU`）留出一小块按新近程度排序的空间，让刚到的对象有机会承接突发访问。离开窗口的候选必须通过比较才进入主区。Caffeine 使用这种机制。对象大小差异很大时，也要考虑按字节加权和追踪省下的字节数。大记录的复用可能很划算，但一条大记录也可能挤掉许多有用的小条目。[TinyLFU 论文](https://arxiv.org/abs/1512.00727) · [Caffeine 驱逐策略](https://github.com/ben-manes/caffeine/wiki/Efficiency)

查共享缓存也需要客户端编码、一个连接池名额、网络往返、分片调度和响应解码。只有这些成本低于省下的工作，查询才会更快。一种键路由办法是把键哈希到环上，交给顺时针遇到的第一个令牌。加入令牌时，只有它前面的区间改归属。虚拟节点让一台物理服务器负责多个令牌，把键和迁移工作分散到多个区间。容量相同、令牌分布大体均匀时，从八台加到九台，均匀哈希的键预计约有九分之一要迁移。新归属节点上的这些键可能还没预热。单个热键仍只归一个节点。Redis Cluster 展示了另一种实现，明确划分哈希槽并指定归属。[一致性哈希论文](https://people.csail.mit.edu/karger/Papers/web.pdf) · [Redis Cluster 规范](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)

## 未命中一起到来时

### 一个热键到期

假设同一个键已经到期，在回填完成前有 1,000 个并发请求都未命中。没有协调时，数据库可能收到 1,000 次查询，这就是单个热键的缓存击穿。按键划分的单飞（singleflight）组会记录第一个进行中的加载。后来的请求等待同一份结果，加载结束后，组里就移除这条进行中的记录。这批请求在一个组里只发起一次数据库查询。如果 20 个应用进程各有一个本地组，整个服务仍可能发起 20 次查询。要在整个服务范围内合并，可以设共享的加载负责人、用支持安全发布的短租约，或让一个服务代所有调用者加载。按键加互斥锁也可以，拿到锁后还要重新查一次缓存。

<figure>
  <a href="/images/field-notes/caches-in-production/hot-key-zh.svg" title="查看原图"><img src="/images/field-notes/caches-in-production/hot-key-zh.svg" width="640" height="634" loading="lazy" decoding="async" alt="同一个键有 1,000 个并发未命中。各自回填最多会发出 1,000 次数据库查询。单个单飞组只选一个加载者，把结果交给其余 999 个等待者。" /></a>
  <figcaption>图 4. 请求合并能减少数据库负载。加载本身仍要有截止时间，等待队列也要有上限。</figcaption>
</figure>

加载一慢，等它的请求也会慢。等待要受调用者各自的截止时间约束，加载本身也要有期限。如果还有别人在等，发起第一个请求的人取消后，共享加载仍可继续。加载失败时，避免所有等待者一起重试。可以用软截止时刻触发后台刷新，并在硬截止时刻之前允许返回旧副本。条目也可以设置成不自动过期，但必须监测刷新是否正常，并限制可返回数据的最大年龄。概率提前刷新让请求在越接近过期时越可能发起刷新。它降低碰撞概率，仍可能在同一时段发出多次加载，因此不能放松下游预算。[缓存击穿预防论文](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf)

### 查不存在的对象和负缓存污染

不断读取不存在的 ID 时，请求可能次次打到存储，这类故障常叫缓存穿透。可以将已确认不存在的结果作为一种独立的值短暂缓存，创建对象时让它失效。超时和临时数据库错误都不能作为对象不存在的证据。把这类错误存成空结果，会在负缓存到期前把实际存在的对象藏起来。从延迟的副本查到不存在，也有同样的风险。大量不同的无效键很少命中负缓存，还可能挤掉有用条目。验证输入，限制负缓存占用的内存或控制写入条件，并按流量类别限制回源。权限失败只应在作出判定的身份和权限策略范围内复用。

### 许多键同时消失

批量填入的条目使用同样的过期时刻、分片宕机或应用实例集体重启，都可能让大量不同的键一起未命中，形成缓存雪崩。内存已经打满时，如果扫描流量驱逐工作集的速度快过正常流量复用它的速度，缓存也会像冷启动一样。对批量到期的问题，可以在新鲜度预算内把 TTL 随机打散。对持续驱逐，要控制条目准入和大小。缓存故障期间，应区分缓存超时和普通未命中。一旦确认缓存不可用，就别让每个请求都耗完整段缓存超时，并在数据库前继续限制回源速率和并发。其余流量可以在允许的路由上返回旧副本，或给出部分结果和明确的错误。恢复缓存流量和预热也要逐步进行，使用同一回源预算。

### 命中也能拖垮一个分片

即使查找几乎全命中，一个热键也可能耗尽一个分片的处理或网络能力。一个大键可能长时间占用连接或网络，引起解码开销的尖峰，并挤掉许多小条目。观察各分片的请求和字节速率，并采样找出负载最高的键。可把热门的不可变对象保存在有容量上限的本地缓存里，按调用方实际使用的字段拆分大值，或者在应用能处理新鲜度的前提下复制热值来分担读取。加分片让更多不同的键分摊到更多机器上，单个键仍只有一个归属节点。一个键超出单节点预算时，应单独拆分或复制它。

## 从单个进程到多区域

一个进程能收到足够多的重复流量，且内存上限内装得下有用条目时，本地缓存就合适。进程变多后，如果各自预热相同对象并需要共同失效，就可以考虑共享缓存。网络往返或极少数热门键占了共享缓存的大量负载时，可以在前面加一个有容量上限的本地层。本地层吸收突发流量，使用更短的新鲜期或接收失效通知。共享层的命中率要按实际到达它的查询计算。本地命中率为 80%，本地未命中后共享层的条件命中率为 90%，那么两层都未命中的请求占 2%。

共享节点的内存或吞吐达到上限时，可以按键分片。滚动迁移可能让刚搬走的键变冷，所以要限制迁移速度，只预热价值高的键，并在故障切换和计划内再均衡时盯着数据库。热键需要前面所述的单独处理。跨区域调用会给每次共享层命中增加距离成本。用区域只读副本给本区域的缓存提供数据可以省掉这段往返，代价是读到的版本可能更旧。为这里可以返回的数据设时长或版本要求。假设副本落后 5 秒，填入的条目存 30 秒，那么条目快过期时，读者可能会看到约落后 35 秒的版本。如果复制继续延迟，或刷新时没有比较版本，差距可能更大。提交确认页可以读主库，直到本区域收到所需版本。每个区域都应有自己的回源预算，以免一个区域丢失缓存后耗尽共用数据库的容量。

## 运维先看未命中路径

仪表板先看各键类别、各分片的每秒回源查询数，以及它们离压测容量还有多远。每一层分别记录命中、未命中、超时、绕过和返回陈旧值的比例。整体命中率看着正常时，仍可能有一个商品或租户的未命中耗尽连接池。追踪等待缓存或数据库连接的时间和缓存超时率。命中和未命中的延迟分开统计，也要看尾延迟。查缓存很慢又没找到值时，一次请求要付出查缓存和查数据库两份成本。[连接池](/zh/field-notes/connection-pools/)、[超时](/zh/field-notes/timeouts/)、[重试](/zh/field-notes/retries/)和[网络延迟](/zh/field-notes/where-network-latency-comes-from/)几篇文章详细解释了这些成本。

记录缓存内存、条目大小、驱逐时条目已存活多久、驱逐速率和过期速率。大量条目还没达到 TTL 就被驱逐，通常说明容量不足或条目准入不合适。过期速率突然攀升，可能是许多截止时刻凑在了一起。记录删除失败、失效事件延迟、最久未处理的写入，以及采样中返回陈旧数据的次数和持续时间。在调用链里，把缓存判定、键类别、数据版本、加载结果和回源原因放在数据库调用旁边。对热键做采样时，别把原始用户标识放进指标标签。用写入后再读取的探针，测出各副本和进程多久能收敛到新版本。命中说明已有副本被复用，探针检查这份副本是否足够新。

在依赖缓存提供容量之前，就给数据库回源设好速率和并发预算。在商品算例中，如果每秒预算是 2,000 次查询，就让这条路由在压测所用的负载组合下最多发出这么多次数据库查询。如果其他业务占了这部分容量，还得相应收紧。队列要短，给调用方留足完成请求的时间。做冷缓存测试时，可以停掉或放慢一个分片，重启部分应用实例，观察是否能在数据库饱和前快速返回错误或允许的旧响应。升级编码格式时，要么继续读得懂上一版，要么逐步预热新命名空间。一次把所有键切换到新格式，效果相当于清空缓存。定向失效能保留仍有用的条目，给恢复留出空间。

## 生产系统明确了哪些边界

2013 年，Facebook 公开了一套 Memcache 部署。未命中时客户端可以拿到针对该键的租约令牌，回填必须带上令牌，删除这个键会使尚未用掉的令牌失效。租约同时处理重复加载和旧值回填两个问题。论文还介绍了一个叫 Gutter 的小型备用缓存池。当正常缓存服务器没有响应时，查询会改发到这个池。这样同一批查不到的键可以复用备用池里的结果，也无需把所有流量重新分配给其余正常缓存服务器。备用路径本身仍有容量上限。[Scaling Memcache at Facebook](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala)

Meta 在 2022 年公开了从客户端视角测量缓存一致性的方法。Polaris 消费失效事件，读取各缓存副本，并在稍后的几个时点复查可疑结果。这样可以区分短暂落后的值和持续不一致的值，也不用立刻拿每条可疑结果去查数据库。抽样测量一个版本需要多久才能被读到，解决的是命中率回答不了的运维问题。[Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/)

## 近几年的变化

RFC 9111 于 2022 年更新了 HTTP 缓存标准，其中包括新鲜度和返回陈旧响应的规则。`Cache-Control` 的 `stale-while-revalidate` 与 `stale-if-error` 早在 2010 年就出现在 RFC 5861。前者允许在有限时间内返回旧的 HTTP 响应，同时在后台尝试重新验证。后者允许在规定的错误下于有限时间内复用旧响应。两者都已有明确的 HTTP 定义。应用对象缓存要自行规定哪些读取可接受旧数据、允许多久、何时失效。HTTP 响应到期和数据库版本落后各有自己的时间尺度。[RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) · [RFC 5861](https://www.rfc-editor.org/rfc/rfc5861.html)

Cloudflare 在 2024 年的工程文章里用 Worker 实现了概率提前验证，省去了 HTTP 缓存单独的锁服务。这种设计用较少的协调调用换取概率上的合并。同一个时段可能一次刷新都没有，也可能刷新多次。要保护容易过载的数据库查询，共享应用缓存仍需给回源设硬上限。进程内的 Caffeine 解决的是另一个问题。它用准入策略把有限的本地内存留给有复用价值的条目，也能在异步刷新时继续返回旧值。它的 2024 年刷新指南展示了如何在软截止时刻之后由一次读取触发刷新，同时保留独立的过期时刻。数据源有变更时，这两种做法都需要单独约定允许的陈旧程度。[Cloudflare 实现说明](https://blog.cloudflare.com/sometimes-i-cache/) · [Caffeine 刷新文档](https://github.com/ben-manes/caffeine/wiki/Refresh)

托管缓存改变了容量的购买方式。AWS 于 2023 年推出 ElastiCache Serverless，按存储和计算用量计费。文档说明，存储按 GB 小时计量，处理单元则反映计算和数据传输。这是一家供应商的运营方式。即使应用实例无状态，依赖的缓存仍然有状态。供应商负责一部分容量管理，服务团队仍要决定如何分布键、如何失效，以及缓存变慢后怎么处理请求。[发布公告](https://aws.amazon.com/about-aws/whats-new/2023/11/amazon-elasticache-serverless/) · [计量文档](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.corecomponents.html)

## 按要省掉的工作选择手段

只读副本重放数据库的变更，也支持常规查询。查询类型多样且业务能接受复制延迟时，可以用它分担容量。副本保留数据库的查询和可见性规则，但每次读仍要执行查询。等到某个版本到达也可能增加延迟。如果同一组输入不断出现，共享缓存可以省掉重复的查询和计算，同时也需要给缓存结果分别定义新鲜度和失效规则。

物化视图把查询结果存下来，例如基于多行聚合生成的报表。它的新鲜度取决于刷新或维护规则。PostgreSQL 等数据库可以持久化这个结果，并显式刷新，读取者直接查询一张固定的关系表，无需按需回填零散结果。在写入路径上更新派生字段，例如在同一个数据库事务里维护计数，可以让读取者得到一致的值。代价是增加写入工作和争用，计算逻辑变化后也要修复或回填。昂贵的计算如果只涉及少量活跃记录，按需使用缓存往往成本更低。[PostgreSQL 物化视图](https://www.postgresql.org/docs/current/rules-materializedviews.html)

如果直接走索引的查询已经很便宜，容量也充足，共享缓存可以省掉。几乎不复用的结果多走一次远程查询，尤其是未命中时，反而可能更慢。把内存存储用作权威记录时，要按数据库的标准对待它。确认写入、持久化、复制、备份和恢复规则都要达到数据所需的持久性。选用 Redis 之类的产品，本身无法替业务确定这些规则。整层清空同样应按失去一个读服务层来计划，发起操作前先给回源流量留出预算。

## 从冷缓存开始评审设计

先查清命中省掉的工作的种类，以及未命中集中在哪里。大量键的读放大，需要提高复用或减少单次请求的工作。单个热键，则要单独规划容量和回填。写清每个字段的权威存储、调用者最多可以看到多旧的数据，以及由哪个写入方或变更流负责失效。再看回填撞上写入、从库落后、区域失效订阅断开时，新鲜度承诺是否仍然成立。影响金额、库存承诺或授权的数据，如果正确性要求读到新值，就要有一条能读到新值的路径。

给每种可能的故障划定影响范围。丢掉一个进程，应该只需要预热一份本地缓存。丢掉一个分片，应该只花掉给它分配的回源预算。集中发布、DNS 或网络故障、全局清除，都可能拿掉整层缓存。按这些情况设置源端保护，约定哪些请求可以拿到旧值、哪些可以短暂排队、哪些应收到错误。测量从提交变更到用户最后一次可能看到旧值的间隔。如果这个间隔或运维成本超出路由能承受的范围，可以考虑降低查询成本或调整数据放置。

每一个缓存值都要同时说清三件事。它的键决定谁能复用它，版本和截止时刻决定它何时可以作答，未命中路径决定数据源能接收多少负载。有了这三件事，就能用同一套规则检查缓存已经预热、写入者改动数据，以及整个缓存层消失这三种情况。

## 延伸阅读

- [RFC 9111：HTTP 缓存](https://www.rfc-editor.org/rfc/rfc9111.html)规定了 HTTP 层选择响应、判断新鲜度和执行验证的规则。
- [RFC 5861：陈旧响应的 HTTP Cache-Control 扩展](https://www.rfc-editor.org/rfc/rfc5861.html)分别规定了后台验证和遇到错误时复用旧响应的时间窗口。
- [Scaling Memcache at Facebook](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala)介绍了租约、缓存故障隔离和跨区域失效的实现。
- [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/)展示怎样站在缓存外部检查副本能否收敛到新版本。
- [Caching challenges and strategies](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/)说明冷启动测试、回源预算以及缓存错误结果的取舍。
- [TinyLFU](https://arxiv.org/abs/1512.00727)解释频率草图怎样区分可复用的值和一次性扫描访问的值。
- [Replacing the cache replacement algorithm in memcached](https://memcached.org/blog/modern-lru/)逐步介绍分段队列和后台过期扫描器。
- [Consistent Hashing and Random Trees](https://people.csail.mit.edu/karger/Papers/web.pdf)解释了缓存归属变动时限制键迁移范围的最初动机。
- [Optimal Probabilistic Cache Stampede Prevention](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf)分析随机提前刷新怎样减少并发重复计算。
- [Caffeine 刷新文档](https://github.com/ben-manes/caffeine/wiki/Refresh)说明何时启动异步刷新，以及刷新期间旧值如何处理。

<style>
  .prose .cache-table > table { min-width: 0; table-layout: fixed; }
  .prose .cache-table :is(th, td) { overflow-wrap: anywhere; vertical-align: top; }
  .prose .cache-table tbody th { background: none; text-transform: none; }
  .prose .cache-table-label { display: none; }
  @media (max-width: 600px) {
    .prose .cache-table :is(table, tbody, tr, th) { display: block; }
    .prose .cache-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .prose .cache-table tbody th { background: var(--color-bg-raised); border-right: 0; padding: 10px 12px; }
    .prose .cache-table td {
      display: grid;
      grid-template-columns: minmax(0, 6.8rem) minmax(0, 1fr);
      gap: 8px;
      border-right: 0;
      padding: 8px 12px;
      font-size: .875rem;
    }
    .prose .cache-table-label { display: block; font-weight: 700; }
  }
</style>
