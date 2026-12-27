---
title: "主从复制 KV Store"
description: "用一个 KV 节点类同时支持 primary 和 replica 两种角色，讲清楚版本号、tombstone、复制日志、可配置的 ack 数量和 CAS 条件写入，附 Java 和 Python 解法。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/primary-replica-kv-store.zh-CN.png"
  alt: "主从复制 KV Store。Primary 把版本 7 发给三个 replica，其中两个已经确认，另一个还停在版本 5。"
  width: 1200
  height: 630
---

单台机器上的 KV store 就是一个哈希表。等到第二台机器也保存一份同样的数据，面试才算开始。一次写入可能只到达其中一份，两条消息可能乱序到达，已经删除的 key 也可能重新出现。本文先写一个能处理这些情况的小类，再用它回答三个常见追问：热点 key、主从同步和并发。

## 题目

设计一个 KV store，它的节点可以用 `PRIMARY` 或 `REPLICA` 两种角色运行，两种角色使用同一份代码。

- **Primary** 接受读和写，并把每次修改发给它的 replica。
- **Replica** 接受读，只有在 primary 通知它时才修改数据。

每个节点支持三个操作：

1. `get(key)` 返回 key 对应的值。
2. `put(key, value)` 新建或替换这个值。
3. `delete(key)` 删除这个 key。

你写代码的时候，面试官会围绕代码问三个问题：

1. **热点 key。** 大部分读请求或大部分写请求都落在同一个 key 上时，会发生什么？
2. **同步。** Primary 和 replica 怎样保持一致？
3. **并发。** 多个线程同时调用一个节点是否安全？两个客户端同时写同一个 key 会怎样？

动手之前先说清楚范围：一个分片（shard），一个 primary，任意数量的 replica，数据放在内存里。分片、磁盘存储和选举新 primary 是另外的话题，本文只在它们影响设计时提到。

## API 契约

<div class="table-scroll" role="region" aria-label="不同角色支持的操作" tabindex="0">

| 调用 | 在 primary 上 | 在 replica 上 |
| --- | --- | --- |
| `get(key)` | 返回最新的值和版本号。 | 返回本地副本，可能是旧值。 |
| `put(key, value, expectedVersion)` | 写入、复制，并返回结果。 | 抛出错误。 |
| `delete(key, expectedVersion)` | 与 `put` 相同，但写入的是 tombstone。 | 抛出错误。 |
| `applyReplication(entries)` | 抛出错误。 | 应用 primary 发来的修改。 |

</div>

`get` 会把版本号和值一起返回，因为客户端做条件写入时要用到它。一个 key 如果没有有效值，读到的就是 `not found`，版本号为 0。

`expectedVersion` 是可选的。不传时，写入总会执行。传入时，只有 key 仍然处于这个版本，写入才会成功。传 0 表示“只有当这个 key 没有有效值时才写”，也就是“不存在才创建”。

一次写入会返回三种状态之一：

- `OK`：primary 已经保存这次写入，并且有足够多的 replica 确认。
- `UNDER_REPLICATED`：primary 已经保存这次写入，但确认的 replica 不够多。
- `VERSION_CONFLICT`：什么都没有写入，结果里带有当前版本号。

## 用固定数字求解

假设面试官把配置定死：一个 primary，恰好两个 replica，分别叫 `replicaA` 和 `replicaB`。这时可以把两个 replica 写成两个字段，把同步策略写成一个布尔值：

- **`sync = false`。** 更新本地 map，在后台把修改发给两个 replica，然后立刻返回。
- **`sync = true`。** 更新本地 map，把修改发给两个 replica，等两个都确认后再返回。

三个节点的多数派也很简单。三个节点里要有两个保存这次写入。Primary 自己已经算一个，所以只要等一个 replica，不用等另一个。

面试时可以先讲这个版本，因为一分钟就能把整个思路说清楚。它的局限也很明显。增加第三个 replica 就要加字段、改代码。布尔值能表示“一个都不等”或“全部都等”，却表示不了“等多数派”。而且两种写法都没有说明，replica 离线期间错过的修改该怎么补。

## 从固定数字到通用解

类里不应该写死 replica 的数量，也不应该写死 ack 的门槛。它们全部变成参数：

<div class="table-scroll" role="region" aria-label="从固定数字到参数" tabindex="0">

| 固定版本 | 通用版本 |
| --- | --- |
| Primary 和 replica 是两个程序 | `role`，构造参数 |
| 字段 `replicaA` 和 `replicaB` | `replicas`，任意长度的列表 |
| 布尔值 `sync` | `requiredAcks`，从 0 到 `replicas` 的长度 |
| 恰好用于两次发送的线程 | `executor`，由调用方提供 |
| “总是覆盖” | `expectedVersion`，每次写入的可选参数 |

</div>

设 replica 的数量为 `R`，一个数字就能表示三种复制方式：

<div class="table-scroll" role="region" aria-label="复制方式" tabindex="0">

| 方式 | `requiredAcks` | `R = 3` 时 |
| --- | --- | --- |
| 异步（async） | `0` | `0` |
| 多数派（quorum） | `floor((R + 1) / 2)` | `2` |
| 全同步（full sync） | `R` | `3` |

</div>

多数派公式统计的是全部 `R + 1` 个节点。多数派需要 `floor((R + 1) / 2) + 1` 份数据，而 primary 自己已经有一份。三个 replica 时一共四个节点，多数派是三份，所以 primary 要等两个 ack。两个 replica 时，多数派是两份，只要等一个 ack。忘记把 primary 算进去，是这里常见的错误。

3 个 replica、2 个 ack 这样的具体数字只出现在 `main` 里，也就是测试创建对象的地方。

## 核心设计

### 每次写入都有版本号

Primary 维护一个计数器 `lastVersion`。每次写入取下一个数字，所以版本号的顺序就是 primary 接受写入的顺序。数据库通常把这个数字叫作日志序列号（log sequence number，LSN）。

每个 key 对应一个 `ValueRecord`，它有三个字段：`value`、`version` 和 `deleted`。版本号回答了 replica 上最重要的问题：新到的修改是否比我已有的更新？用时钟时间回答这个问题并不安全，因为两台机器的时钟可能不一致，两次写入也可能落在同一毫秒。

### 每次删除都留下 tombstone

如果 `delete` 直接把 key 从 map 里移除，replica 也就忘掉了版本号。假设版本 3 是对某个 key 的 `put`，版本 4 是对同一个 key 的 `delete`，而网络先送到了版本 4。Replica 移除了这个 key。随后版本 3 到达，replica 找不到可以比较的记录，于是把值存了进去。已经删除的 key 又回来了。

所以 `delete` 会写入一条 `deleted = true` 的记录，并带上自己的版本号。这条记录叫作 **tombstone**（墓碑）。版本 3 迟到时，3 小于 4，replica 就会忽略它。读请求遇到 tombstone 时，得到的是 `not found`。

这样一来，删除和其他写入没有区别，`delete` 只用一行代码，以 null 为值调用 `put`。

### 每次修改都进入日志

Primary 还会把每次写入保存成一个 `LogEntry`，以版本号为键。日志先写，map 后改，这正是预写日志（write-ahead log，WAL）的顺序。在这个内存版本里，日志用于复制。如果把同样的日志写到磁盘上，崩溃之后还能用它重建 map。

日志解决了 replica 离线的问题。Replica 报告自己最后的版本号，primary 把后面的条目发给它。

### Replica 必须记住缺口

这里有一个容易忽略的 bug。某个 replica 离线，错过了版本 1 和 2。它恢复后收到版本 3。如果它这时报告“我最后的版本是 3”，primary 就永远不会再发 1 和 2，这个 replica 的数据会一直是错的。

所以在 replica 上，`lastVersion` 有严格的含义：**到这个数字为止的所有版本都已经收到**。只收到版本 3 时，它仍然是 0。Replica 会马上保存版本 3，但只有下一个连续的数字到齐时，`lastVersion` 才会前进。等 1 和 2 到达，它会直接变成 3。

### 一次写入怎样流过系统

<figure>
  <a href="/images/coding/primary-replica-kv-store/replication-flow-zh.svg" title="查看原图"><img src="/images/coding/primary-replica-kv-store/replication-flow-zh.svg" width="640" height="850" loading="lazy" decoding="async" alt="客户端把 put 和 delete 发给 primary。Primary 内部依次执行三步：在这个 key 的锁内检查 expectedVersion，把条目作为版本 7 追加到日志，再把记录存入 map。然后 primary 把版本 7 发给三个 replica。Replica 1 和 replica 2 确认收到。Replica 3 离线，停在版本 5，之后从日志补上版本 6 和 7。表格说明客户端什么时候得到响应：requiredAcks 为 0 时，本地写完立刻返回；为 2 时，收到两个 ack 后返回；为 3 时，要等到 replica 3 失败才返回，结果是 UNDER_REPLICATED。图的底部，需要最新值的读请求走 primary，可以接受旧值的热点读分散到各个 replica。" /></a>
  <figcaption>图 1. 三个 replica 时的写路径和读路径。客户端要等多久，只由 <code>requiredAcks</code> 决定。</figcaption>
</figure>

Primary 上的一次 `put` 分五步：

1. 检查角色和 key。
2. 独占这个 key。如果传入了 `expectedVersion` 但不匹配，就到此为止。
3. 取下一个版本号，把条目追加到日志，再把记录存入 map。
4. 释放这个 key，然后把条目并行发给所有 replica。
5. 等到有 `requiredAcks` 个 replica 确认，或者全部 replica 都已答复，然后返回。

第 4 步在释放 key 之后进行，因为网络再慢，也不应该挡住同一个 key 的下一次写入。代价是两个条目可能乱序到达 replica，而版本号检查已经能处理这种情况。

## 追问：怎样让 primary 和 replica 保持同步

**客户端什么时候得到答复？** 这是最主要的取舍：

<div class="table-scroll" role="region" aria-label="几种复制方式的对比" tabindex="0">

| 方式 | 写延迟 | 返回 `OK` 后 primary 立刻损坏 | 有一个 replica 宕机 |
| --- | --- | --- | --- |
| 异步 | 只有本地操作 | 这次写入可能丢失。 | 写入仍然返回 `OK`。 |
| 多数派 | 取决于所需 ack 中最慢的一个 | 至少 `requiredAcks` 个 replica 有这次写入。 | 其余 replica 足够多时，写入返回 `OK`。 |
| 全同步 | 取决于最慢的 replica | 每个 replica 都有这次写入。 | 任何写入都无法返回 `OK`。 |

</div>

**Replica 怎样保证数据正确？** `applyReplication` 对每个条目遵守两条规则。已经收到过的条目直接跳过，所以重发没有任何影响，这个性质叫作幂等。新条目会写入日志，但只有当它的版本号大于这个 key 已保存的版本号时，才会修改 map。有了这两条规则，只要各个 replica 收到的条目集合相同，不管到达顺序如何，最后的 map 都一样。

<figure>
  <a href="/images/coding/primary-replica-kv-store/version-check-zh.svg" title="查看原图"><img src="/images/coding/primary-replica-kv-store/version-check-zh.svg" width="640" height="830" loading="lazy" decoding="async" alt="上半部分：一个 replica 按 v2、v1、v4、v3 的顺序收到 key k 的条目。收到 v2（put new）后，key 的值是 new，版本为 v2，因为缺少 v1，lastVersion 为 0。v1（put old）比 v2 旧，map 不变，lastVersion 变成 2。v4（delete）留下版本为 v4 的 tombstone，lastVersion 仍为 2。v3（put late）比 tombstone 旧，key 保持删除状态，lastVersion 变成 4。下半部分：客户端 A 和 B 都读到 stock 等于 10，版本为 v5。A 期望 v5 并写入 9，成功得到 v6。B 期望 v5 并写入 9，得到 VERSION_CONFLICT，当前版本为 v6。B 重新读到 9 和 v6，期望 v6 并写入 8，成功得到 v7。" /></a>
  <figcaption>图 2. 同一个版本号，既让 replica 不受迟到消息的影响，也避免两个客户端互相覆盖。</figcaption>
</figure>

**落后的 replica 怎样追平？** 它取出自己的 `lastVersion`，向 primary 请求 `entriesAfter(lastVersion)`，再把得到的列表交给 `applyReplication`。实时更新、重发和追平都走同一个方法，所以只有一套规则需要保证正确。在生产环境里，replica 会在重新连上时这样做，也会定时做一次。

**生产环境会有什么不同？** 这份代码为每次写入的每个 replica 启动一个任务。这样写很短，也容易测试，但 replica 变慢时任务会堆积。生产系统会给每个 replica 配一个长期运行的发送线程，它按顺序读取日志，把许多条目合成一批发送。这样 replica 变慢时，只是它在日志里的位置落后一些。

**怎样选出新的 primary？** 这个类不负责选举。自动故障切换还需要两个保证：旧的 primary 不能继续写入，新的 primary 必须拥有所有返回过 `OK` 的写入。Raft 这样的共识协议可以同时提供这两点。面试时说出问题所在，并表示可以继续深入，但不要在白板上临时发明一个协议。

## 追问：并发

这里有两个不同的问题，最好分开回答。

**单个节点是否线程安全？** 并发 map 能保证自身结构不被破坏，但不能把“读版本号、比较、再写入”合成一步。两个线程可能都读到版本 5，都通过检查，然后都写入。对同一个 key 来说，整个过程必须是原子的。

- 在 Java 里，`ConcurrentHashMap.compute` 执行整个函数期间会一直占有这个 key 的条目。其他 key 的更新很少需要等待，只有落在同一个哈希桶里时才会。
- 在 Python 里，这个类为每个 key 准备一把锁。创建这些锁时，由一把只持有很短时间的注册表锁保护。分配版本号时，由另一把同样短暂的日志锁保护。

版本号在独占区内分配，而且只在检查通过之后才分配。这一点很重要，原因有两个。对同一个 key 来说，版本号的顺序与写入的顺序一致。另外，被拒绝的写入不占用版本号，所以日志里不会留下让 replica 一直等待的缺口。

**两个客户端写同一个 key 时，结果应该是什么？** 两次写入都有效，所以要选择的是语义：

- **最后写入者胜（last write wins，LWW）。** 不传 `expectedVersion`，版本号更大的写入留下来。如果新值不依赖旧值，这样就可以，比如保存用户的最新状态。
- **乐观并发控制（optimistic concurrency control，OCC）。** 先读出值和版本号，算出新值，再带着 `expectedVersion` 写入。如果中间有别人写过，调用会返回 `VERSION_CONFLICT`，客户端重新读取后再试。这个操作也叫 compare-and-set（CAS）。新值依赖旧值时应该用它，比如扣减库存。

使用 LWW 时，两个客户端都读到库存 10，又都写入 9，结果卖出两件只扣了一件。使用 CAS 时，第二个客户端会被要求重试。

## 追问：热点 key

先问清楚这个 key 是读热点还是写热点，两者的解法几乎没有共同点。

**读热点。** 数据可以复制，所以办法是增加能读的地方：

- **从 replica 读。** 如果一个节点每秒能处理 30,000 次读，而某个 key 每秒有 90,000 次读，那么分散到三个 replica 刚好够用。Primary 也不再承担这部分压力。
- **在客户端或代理层缓存这个 key。** 哪怕只缓存一秒，每个客户端每秒的几千次读也会变成一次。缓存过期时，只让一个请求去刷新，避免其他请求同时涌向存储。
- **给热点 key 所在的分片增加 replica。** 其他分片保持不变。

代价总是一样的：replica 或缓存可能返回旧值。能接受多旧的数据，要和面试官确认。

**写热点。** Replica 帮不上忙，因为每次写入都要经过 primary，之后还要经过每一个 replica。Replica 越多，每次写入的工作量越大。有用的办法是减少写入，或者把写入拆开：

- **同一个 key 按顺序处理。** 每个 key 一把锁已经做到了这一点。也可以为每个 key 配一个队列和一个 worker，顺序同样有保证，还能避免许多线程等在一把锁上。
- **限流。** 给每个 key 的等待请求数设一个上限，超出的请求快速返回“稍后再试”。这样一个热点 key 就不会拖垮整个节点。
- **合并写入。** 把几毫秒内对同一个 key 的普通写入收集起来，只保存最后一个。前提是没有人需要中间的值。CAS 写入不能这样合并，因为每次写入都依赖它前一个确切的版本。
- **拆分 key。** 一个计数器可以拆成 `likes#0` 到 `likes#15`。每次加一选其中一份，读取时把所有份加起来。如果这些份位于不同的分片，写入就分散到了不同的 primary。这只适用于加法这类与顺序无关的操作，不适用于用户地址这样的值。

## 边界情况与特殊输入

题目有几种情况没有写明。先说清楚实现的是哪一种，再说明换一种选择会改变什么。

**客户端向 replica 发起写请求。** **Case A（默认）：** 抛出错误，数据保持不变，由客户端或路由层把写请求发给 primary。Replica 保持简单，路由表出错也能尽早发现。**Case B：** replica 把写请求转发给 primary，再返回 primary 的结果。客户端更简单，但每次这样的写入都多一次网络往返，replica 还必须知道 primary 在哪里。

**删除之后，旧的 put 才到达。** **Case A（默认）：** 保留 tombstone，只有条目的版本号大于已保存的版本号时才应用。**Case B：** 同时清理 tombstone，因为它们占用内存。当每个 replica 的 `lastVersion` 都不小于 `v` 时，版本为 `v` 的 tombstone 就可以移除。之后迟到的重发仍然没有影响，因为 `applyReplication` 会跳过不大于 `lastVersion` 的所有版本。

**确认的 replica 不够多。** **Case A（默认）：** 返回 `UNDER_REPLICATED` 和收到的 ack 数量。这次写入保留在 primary 和它的日志里，replica 追平时就会得到它。这个状态不代表写入失败。如果客户端重试一次 CAS 写入，会得到 `VERSION_CONFLICT`，因为第一次尝试已经改变了版本号。客户端应该比较冲突结果里的当前版本号和第一次结果里的版本号。**Case B：** 在足够多的 replica 确认之前，不让读请求看到这次写入，或者用两阶段协议撤销它。还有一种做法是 hinted handoff，由健康的节点替宕机的节点暂存这个条目。

**某个 replica 一直不答复。** 代码会等待每次发送返回或抛出异常，所以 `ReplicaLink` 背后的对象必须设置网络超时，并在超时后抛出异常。没有超时的话，一个不出声的 replica 就能让全同步写入永远卡住。

**两个客户端写同一个 key。** **Case A（默认）：** 不传 `expectedVersion` 时，版本号大的胜出。传入时，过期的写入会被拒绝。**Case B：** 客户端先对这个 key 加分布式锁，再去读取。冲突频繁时，这样可以避免反复重试。但它需要额外的锁服务，还要处理客户端持锁期间崩溃的情况。

**客户端从 replica 读自己刚写的数据。** **Case A（默认）：** 必须读到最新值的请求走 primary，可以接受稍旧数据的请求走 replica。**Case B：** 客户端把上次写入的版本号作为 `minVersion` 带上。Replica 只有在 `lastVersion` 达到这个数字时才回答，否则短暂等待，或者把读请求转给 primary。这样做是安全的，因为 `lastVersion` 的严格含义保证了之前的写入一个都不缺。

**日志无限增长。** **Case A（默认）：** 保留所有条目，这样任何 replica 都能从任何位置开始追平。**Case B：** 移除所有 replica 都已收到的条目。这时，新加入的 replica，或者离线太久的 replica，需要先拿到一份 map 快照，再接收快照版本之后的条目。Primary 必须能识别这种情况，如果只返回空列表，看起来就像“没有内容需要发送”。

**删除不存在的 key。** 代码会写入一个 tombstone 并返回 `OK`，所以连续调用两次 `delete` 也是安全的。也可以返回 `NOT_FOUND` 而不写入任何内容，这样更省空间。

**值为 null。** 在这份代码里，`put` 一个 null 值等同于 `delete`。Kafka 在压缩主题（compacted topic）里也采用同样的约定。如果 null 更可能来自客户端的 bug，就在公开的 `put` 里拒绝它，并把共用的逻辑移到一个私有方法里。

**非法参数。** 构造函数会拒绝负数的 `requiredAcks`，也会拒绝大于 replica 数量的值，因为它永远无法达到。带有下级 replica 的 replica 也会被拒绝。`get`、`put` 和 `delete` 会拒绝 null 或空的 key。

## Java 解法

保存为 `KVNode.java`，用 Java 21 或更高版本运行 `javac KVNode.java && java KVNode`。这个类有四个主要方法：`get`、`put`、`delete` 和 `applyReplication`。`lastVersion` 和 `entriesAfter` 只读取状态。几个 record 和一个小接口只用来传递数据。

```java
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

public class KVNode {
    enum Role { PRIMARY, REPLICA }

    enum Status { OK, UNDER_REPLICATED, VERSION_CONFLICT }

    // The newest state of one key. A deleted key keeps its version as a tombstone.
    record ValueRecord(String value, long version, boolean deleted) {
        // What a reader sees when a key has no live value. No write is ever given version 0.
        static final ValueRecord ABSENT = new ValueRecord(null, 0, true);

        static ValueRecord visible(ValueRecord stored) {
            return stored == null || stored.deleted() ? ABSENT : stored;
        }

        @Override
        public String toString() {
            return deleted ? "not found" : value + "@v" + version;
        }
    }

    // One write in the replication log. The version is also its position in the log.
    record LogEntry(long version, String key, String value, boolean deleted) {}

    // For VERSION_CONFLICT, version is the current one. Otherwise it is the version just written.
    record WriteResult(Status status, long version, int ackCount) {
        @Override
        public String toString() {
            return status + (status == Status.VERSION_CONFLICT
                    ? " current=v" + version : " v" + version + " acks=" + ackCount);
        }
    }

    // The network path to one replica. Returning normally is the acknowledgment.
    interface ReplicaLink {
        void send(List<LogEntry> entries) throws IOException;
    }

    private final Role role;
    private final List<ReplicaLink> replicas;
    private final int requiredAcks;
    private final Executor executor; // Runs the sends. A node without replicas may pass null.
    private final ConcurrentMap<String, ValueRecord> store = new ConcurrentHashMap<>();
    private final ConcurrentMap<Long, LogEntry> log = new ConcurrentHashMap<>();
    // On a PRIMARY: the newest version assigned. On a REPLICA: every version up to here has arrived.
    private final AtomicLong lastVersion = new AtomicLong();

    public KVNode(Role role, List<ReplicaLink> replicas, int requiredAcks, Executor executor) {
        if (role == Role.REPLICA && !replicas.isEmpty()) {
            throw new IllegalArgumentException("a REPLICA cannot have replicas of its own");
        }
        if (requiredAcks < 0 || requiredAcks > replicas.size()) {
            throw new IllegalArgumentException("requiredAcks must be between 0 and the replica count");
        }
        this.role = role;
        this.replicas = List.copyOf(replicas);
        this.requiredAcks = requiredAcks;
        this.executor = executor;
    }

    public ValueRecord get(String key) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key is required");
        }
        return ValueRecord.visible(store.get(key));
    }

    // A null expectedVersion writes unconditionally. A null value writes a tombstone.
    public WriteResult put(String key, String value, Long expectedVersion) throws InterruptedException {
        // --- Validate primary role and key ---
        if (role != Role.PRIMARY) {
            throw new IllegalStateException("REPLICA is read-only, send writes to the PRIMARY");
        }
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key is required");
        }

        // --- Apply atomic local update (with optional CAS), logging the entry before storing it ---
        AtomicReference<LogEntry> appended = new AtomicReference<>();
        ValueRecord stored = store.compute(key, (k, current) -> {
            if (expectedVersion != null && expectedVersion != ValueRecord.visible(current).version()) {
                return current; // Conflict: keep the current record and use no version number.
            }
            LogEntry entry = new LogEntry(lastVersion.incrementAndGet(), key, value, value == null);
            log.put(entry.version(), entry);
            appended.set(entry);
            return new ValueRecord(value, entry.version(), entry.deleted());
        });
        LogEntry entry = appended.get();
        if (entry == null) {
            return new WriteResult(Status.VERSION_CONFLICT, ValueRecord.visible(stored).version(), 0);
        }

        // --- Fan out to every replica in the background ---
        BlockingQueue<Boolean> replies = new LinkedBlockingQueue<>();
        for (ReplicaLink replica : replicas) {
            executor.execute(() -> {
                boolean acked = false;
                try {
                    replica.send(List.of(entry));
                    acked = true;
                } catch (IOException | RuntimeException error) {
                    // The entry stays in the log, so the replica can catch up later.
                } finally {
                    replies.add(acked);
                }
            });
        }

        // --- Wait only until enough replicas acknowledge, or all of them have answered ---
        int ackCount = 0;
        for (int answered = 0; answered < replicas.size() && ackCount < requiredAcks; answered++) {
            if (replies.take()) {
                ackCount++;
            }
        }
        return new WriteResult(ackCount < requiredAcks ? Status.UNDER_REPLICATED : Status.OK,
                entry.version(), ackCount);
    }

    public WriteResult delete(String key, Long expectedVersion) throws InterruptedException {
        return put(key, null, expectedVersion);
    }

    // Handles live entries, retries, and catch-up batches, in any order.
    public synchronized void applyReplication(List<LogEntry> entries) {
        // --- Validate replica role ---
        if (role != Role.REPLICA) {
            throw new IllegalStateException("only a REPLICA applies replicated entries");
        }

        for (LogEntry entry : entries) {
            // --- Skip an entry that has already arrived ---
            if (entry.version() <= lastVersion.get() || log.containsKey(entry.version())) {
                continue;
            }

            // --- Log the entry, then store it only if it is newer than the key's current record ---
            log.put(entry.version(), entry);
            ValueRecord current = store.get(entry.key());
            if (current == null || entry.version() > current.version()) {
                store.put(entry.key(), new ValueRecord(entry.value(), entry.version(), entry.deleted()));
            }
        }

        // --- Advance lastVersion, stopping at the first missing version ---
        while (log.containsKey(lastVersion.get() + 1)) {
            lastVersion.incrementAndGet();
        }
    }

    // Read-only accessors used for catch-up and monitoring.
    public long lastVersion() {
        return lastVersion.get();
    }

    public List<LogEntry> entriesAfter(long version) {
        List<LogEntry> entries = new ArrayList<>();
        for (long next = version + 1; log.containsKey(next); next++) {
            entries.add(log.get(next));
        }
        return entries;
    }

    public static void main(String[] args) throws Exception {
        // Test 1: Async replication (requiredAcks = 0). Writes do not wait, and all replicas converge.
        KVNode r1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode r2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode r3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor()) {
            KVNode primary = new KVNode(Role.PRIMARY,
                    List.of(r1::applyReplication, r2::applyReplication, r3::applyReplication), 0, pool);
            System.out.println("Test 1: put cart: " + primary.put("cart", "apple", null));
            System.out.println("Test 1: put cart: " + primary.put("cart", "pear", null));
            System.out.println("Test 1: put user: " + primary.put("user", "Ada", null));
            System.out.println("Test 1: delete user: " + primary.delete("user", null));
            System.out.println("Test 1: primary: cart=" + primary.get("cart") + " user=" + primary.get("user"));
        } // Closing the pool waits for the background sends to finish.
        for (KVNode replica : List.of(r1, r2, r3)) {
            System.out.println("Test 1: replica: cart=" + replica.get("cart") + " user="
                    + replica.get("user") + " lastVersion=" + replica.lastVersion());
        }

        // Test 2: A replica rejects put and delete from clients, and its data does not change.
        try {
            r1.put("cart", "plum", null);
        } catch (IllegalStateException error) {
            System.out.println("Test 2: put: " + error.getMessage());
        }
        try {
            r1.delete("cart", null);
        } catch (IllegalStateException error) {
            System.out.println("Test 2: delete: " + error.getMessage());
        }
        System.out.println("Test 2: replica: cart=" + r1.get("cart"));

        // Test 3: Entries arrive out of order. An older put neither replaces a newer value
        // nor brings back a deleted key, and a full retry changes nothing.
        KVNode lateReplica = new KVNode(Role.REPLICA, List.of(), 0, null);
        LogEntry v1 = new LogEntry(1, "k", "old", false);
        LogEntry v2 = new LogEntry(2, "k", "new", false);
        LogEntry v3 = new LogEntry(3, "k", "late", false);
        LogEntry v4 = new LogEntry(4, "k", null, true);
        for (List<LogEntry> batch : List.of(
                List.of(v2), List.of(v1), List.of(v4), List.of(v3), List.of(v1, v2, v3, v4))) {
            lateReplica.applyReplication(batch);
            System.out.println("Test 3: received " + batch.stream().map(e -> "v" + e.version()).toList()
                    + ": k=" + lateReplica.get("k") + " lastVersion=" + lateReplica.lastVersion());
        }

        // Test 4: Optimistic concurrency control. A matching expectedVersion writes, a stale one
        // is rejected, and 0 means that the key must have no live value.
        KVNode single = new KVNode(Role.PRIMARY, List.of(), 0, null);
        System.out.println("Test 4: create, expect 0: " + single.put("stock", "10", 0L));
        System.out.println("Test 4: update, expect 1: " + single.put("stock", "9", 1L));
        System.out.println("Test 4: update, expect 1: " + single.put("stock", "8", 1L));
        System.out.println("Test 4: delete, expect 1: " + single.delete("stock", 1L));
        System.out.println("Test 4: stock=" + single.get("stock"));
        System.out.println("Test 4: delete, expect 2: " + single.delete("stock", 2L));
        System.out.println("Test 4: create, expect 0: " + single.put("stock", "5", 0L));

        // Test 5: Quorum replication (requiredAcks = 2 of 3) while replicas go offline and return.
        KVNode q1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode q2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode q3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        Set<KVNode> offline = ConcurrentHashMap.newKeySet();
        List<ReplicaLink> links = new ArrayList<>();
        for (KVNode replica : List.of(q1, q2, q3)) {
            links.add(entries -> {
                if (offline.contains(replica)) {
                    throw new IOException("replica is offline");
                }
                replica.applyReplication(entries);
            });
        }
        KVNode quorumPrimary;
        // One sender thread finishes older sends first, which keeps this output repeatable.
        try (ExecutorService pool = Executors.newSingleThreadExecutor()) {
            quorumPrimary = new KVNode(Role.PRIMARY, links, 2, pool);
            offline.add(q3);
            System.out.println("Test 5: one offline: " + quorumPrimary.put("config", "A", null));
            offline.add(q2);
            System.out.println("Test 5: two offline: " + quorumPrimary.put("config", "B", null));
            offline.clear();
            System.out.println("Test 5: all online: " + quorumPrimary.put("flag", "on", null));
        }
        for (String stage : List.of("before", "after")) {
            for (KVNode replica : List.of(q1, q2, q3)) {
                if (stage.equals("after")) {
                    replica.applyReplication(quorumPrimary.entriesAfter(replica.lastVersion()));
                }
                System.out.println("Test 5: " + stage + " catch-up: config=" + replica.get("config")
                        + " flag=" + replica.get("flag") + " lastVersion=" + replica.lastVersion());
            }
        }

        // Test 6: 8 clients write one hot key at once. First 100 plain puts each, then
        // 50 CAS increments each with retries. No version repeats and no increment is lost.
        KVNode h1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode h2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode h3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode hotPrimary;
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor();
             ExecutorService clients = Executors.newFixedThreadPool(8)) {
            hotPrimary = new KVNode(Role.PRIMARY,
                    List.of(h1::applyReplication, h2::applyReplication, h3::applyReplication), 2, pool);
            KVNode target = hotPrimary;
            List<Callable<List<Long>>> writers = new ArrayList<>();
            List<Callable<Integer>> incrementers = new ArrayList<>();
            for (int i = 0; i < 8; i++) {
                String client = "client" + i;
                writers.add(() -> {
                    List<Long> versions = new ArrayList<>();
                    for (int n = 0; n < 100; n++) {
                        versions.add(target.put("hot", client + "-" + n, null).version());
                    }
                    return versions;
                });
                incrementers.add(() -> {
                    int done = 0;
                    while (done < 50) {
                        ValueRecord seen = target.get("counter");
                        int next = seen.deleted() ? 1 : Integer.parseInt(seen.value()) + 1;
                        if (target.put("counter", String.valueOf(next), seen.version()).status() == Status.OK) {
                            done++;
                        }
                    }
                    return done;
                });
            }
            Set<Long> distinct = new HashSet<>();
            int orderedClients = 0;
            for (Future<List<Long>> future : clients.invokeAll(writers)) {
                List<Long> versions = future.get();
                distinct.addAll(versions);
                orderedClients += versions.equals(versions.stream().distinct().sorted().toList()) ? 1 : 0;
            }
            System.out.println("Test 6: distinctVersions=" + distinct.size() + " orderedClients="
                    + orderedClients + " hotVersion=" + hotPrimary.get("hot").version());
            int increments = 0;
            for (Future<Integer> future : clients.invokeAll(incrementers)) {
                increments += future.get();
            }
            System.out.println("Test 6: increments=" + increments + " counter=" + hotPrimary.get("counter"));
        }
        int matching = 0;
        for (KVNode replica : List.of(h1, h2, h3)) {
            boolean same = replica.lastVersion() == hotPrimary.lastVersion()
                    && replica.get("hot").equals(hotPrimary.get("hot"))
                    && replica.get("counter").equals(hotPrimary.get("counter"));
            matching += same ? 1 : 0;
        }
        System.out.println("Test 6: lastVersion=" + hotPrimary.lastVersion() + " matchingReplicas=" + matching);

        // Test 7: Invalid arguments are rejected: two bad ack counts and an empty key.
        for (int badAcks : new int[] {-1, 4}) {
            try {
                new KVNode(Role.PRIMARY, links, badAcks, null);
            } catch (IllegalArgumentException error) {
                System.out.println("Test 7: requiredAcks=" + badAcks + ": " + error.getMessage());
            }
        }
        try {
            single.put("", "x", null);
        } catch (IllegalArgumentException error) {
            System.out.println("Test 7: empty key: " + error.getMessage());
        }
    }
}
```

有三个细节值得在面试中解释：

- `appended` 把新条目从 lambda 里带出来。如果 `compute` 之后它仍然为空，说明版本号检查没有通过。
- `replies` 是一个队列，所以调用方按到达顺序看到 ack。收到足够多的 ack 后就不再等待，较慢的发送在后台继续。
- `applyReplication` 带有 `synchronized`，所以一个 replica 一次只应用一批条目。读请求不需要这把锁，直接访问并发 map。

## Python 解法

保存为 `kv_node.py`，用 Python 3.10 或更高版本运行 `python3 kv_node.py`。它的结构、测试和输出格式都与 Java 版相同。

```python
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import Executor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import ClassVar


class Role(Enum):
    PRIMARY = "PRIMARY"
    REPLICA = "REPLICA"


class Status(Enum):
    OK = "OK"
    UNDER_REPLICATED = "UNDER_REPLICATED"
    VERSION_CONFLICT = "VERSION_CONFLICT"


@dataclass(frozen=True)
class ValueRecord:
    """The newest state of one key. A deleted key keeps its version as a tombstone."""
    ABSENT: ClassVar["ValueRecord"]
    value: str | None
    version: int
    deleted: bool

    @staticmethod
    def visible(stored: "ValueRecord | None") -> "ValueRecord":
        return ValueRecord.ABSENT if stored is None or stored.deleted else stored

    def __str__(self) -> str:
        return "not found" if self.deleted else f"{self.value}@v{self.version}"


# What a reader sees when a key has no live value. No write is ever given version 0.
ValueRecord.ABSENT = ValueRecord(None, 0, True)


@dataclass(frozen=True)
class LogEntry:
    """One write in the replication log. The version is also its position in the log."""
    version: int
    key: str
    value: str | None
    deleted: bool


@dataclass(frozen=True)
class WriteResult:
    """For VERSION_CONFLICT, version is the current one. Otherwise it is the version just written."""
    status: Status
    version: int
    ack_count: int

    def __str__(self) -> str:
        if self.status is Status.VERSION_CONFLICT:
            return f"{self.status.value} current=v{self.version}"
        return f"{self.status.value} v{self.version} acks={self.ack_count}"


# The network path to one replica. Returning normally is the acknowledgment.
ReplicaLink = Callable[[list[LogEntry]], None]


class KVNode:
    def __init__(self, role: Role, replicas: Sequence[ReplicaLink] = (), required_acks: int = 0,
                 executor: Executor | None = None) -> None:
        if role is Role.REPLICA and replicas:
            raise ValueError("a REPLICA cannot have replicas of its own")
        if required_acks < 0 or required_acks > len(replicas):
            raise ValueError("requiredAcks must be between 0 and the replica count")
        self.role = role
        self.replicas = tuple(replicas)
        self.required_acks = required_acks
        self.executor = executor  # Runs the sends. A node without replicas may pass None.
        self.store: dict[str, ValueRecord] = {}
        self.log: dict[int, LogEntry] = {}
        # On a PRIMARY: the newest version assigned. On a REPLICA: every version up to here has arrived.
        self.last_version = 0
        self.key_locks: defaultdict[str, Lock] = defaultdict(Lock)
        self.registry_lock = Lock()  # Guards key_locks.
        self.log_lock = Lock()  # Guards last_version and additions to log.

    def get(self, key: str) -> ValueRecord:
        if not key:
            raise ValueError("key is required")
        return ValueRecord.visible(self.store.get(key))

    def put(self, key: str, value: str | None, expected_version: int | None = None) -> WriteResult:
        """No expected_version writes unconditionally. A value of None writes a tombstone."""
        # --- Validate primary role and key ---
        if self.role is not Role.PRIMARY:
            raise PermissionError("REPLICA is read-only, send writes to the PRIMARY")
        if not key:
            raise ValueError("key is required")

        # --- Apply atomic local update (with optional CAS), logging the entry before storing it ---
        with self.registry_lock:
            key_lock = self.key_locks[key]
        with key_lock:
            current_version = ValueRecord.visible(self.store.get(key)).version
            if expected_version is not None and expected_version != current_version:
                return WriteResult(Status.VERSION_CONFLICT, current_version, 0)
            with self.log_lock:
                entry = LogEntry(self.last_version + 1, key, value, value is None)
                self.log[entry.version] = entry
                self.last_version = entry.version
            self.store[key] = ValueRecord(value, entry.version, entry.deleted)

        # --- Fan out to every replica in the background ---
        # A failed send leaves the entry in the log, so the replica can catch up later.
        sends = [self.executor.submit(send, [entry]) for send in self.replicas]

        # --- Wait only until enough replicas acknowledge, or all of them have answered ---
        ack_count = 0
        if self.required_acks > 0:
            for finished in as_completed(sends):
                if finished.exception() is None:
                    ack_count += 1
                if ack_count == self.required_acks:
                    break
        status = Status.UNDER_REPLICATED if ack_count < self.required_acks else Status.OK
        return WriteResult(status, entry.version, ack_count)

    def delete(self, key: str, expected_version: int | None = None) -> WriteResult:
        return self.put(key, None, expected_version)

    def apply_replication(self, entries: list[LogEntry]) -> None:
        """Handles live entries, retries, and catch-up batches, in any order."""
        # --- Validate replica role ---
        if self.role is not Role.REPLICA:
            raise PermissionError("only a REPLICA applies replicated entries")

        with self.log_lock:
            for entry in entries:
                # --- Skip an entry that has already arrived ---
                if entry.version <= self.last_version or entry.version in self.log:
                    continue

                # --- Log the entry, then store it only if it is newer than the key's current record ---
                self.log[entry.version] = entry
                current = self.store.get(entry.key)
                if current is None or entry.version > current.version:
                    self.store[entry.key] = ValueRecord(entry.value, entry.version, entry.deleted)

            # --- Advance last_version, stopping at the first missing version ---
            while self.last_version + 1 in self.log:
                self.last_version += 1

    def entries_after(self, version: int) -> list[LogEntry]:
        """Read-only accessor used for catch-up."""
        entries = []
        while (entry := self.log.get(version + 1)) is not None:
            entries.append(entry)
            version = entry.version
        return entries


if __name__ == "__main__":
    # Test 1: Async replication (requiredAcks = 0). Writes do not wait, and all replicas converge.
    replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    with ThreadPoolExecutor() as pool:
        primary = KVNode(Role.PRIMARY, [r.apply_replication for r in replicas], 0, pool)
        print("Test 1: put cart:", primary.put("cart", "apple"))
        print("Test 1: put cart:", primary.put("cart", "pear"))
        print("Test 1: put user:", primary.put("user", "Ada"))
        print("Test 1: delete user:", primary.delete("user"))
        print(f"Test 1: primary: cart={primary.get('cart')} user={primary.get('user')}")
    # Leaving the with block waits for the background sends to finish.
    for replica in replicas:
        print(f"Test 1: replica: cart={replica.get('cart')} user={replica.get('user')} "
              f"lastVersion={replica.last_version}")

    # Test 2: A replica rejects put and delete from clients, and its data does not change.
    try:
        replicas[0].put("cart", "plum")
    except PermissionError as error:
        print("Test 2: put:", error)
    try:
        replicas[0].delete("cart")
    except PermissionError as error:
        print("Test 2: delete:", error)
    print(f"Test 2: replica: cart={replicas[0].get('cart')}")

    # Test 3: Entries arrive out of order. An older put neither replaces a newer value
    # nor brings back a deleted key, and a full retry changes nothing.
    late_replica = KVNode(Role.REPLICA)
    v1 = LogEntry(1, "k", "old", False)
    v2 = LogEntry(2, "k", "new", False)
    v3 = LogEntry(3, "k", "late", False)
    v4 = LogEntry(4, "k", None, True)
    for batch in [[v2], [v1], [v4], [v3], [v1, v2, v3, v4]]:
        late_replica.apply_replication(batch)
        received = ", ".join(f"v{e.version}" for e in batch)
        print(f"Test 3: received [{received}]: k={late_replica.get('k')} "
              f"lastVersion={late_replica.last_version}")

    # Test 4: Optimistic concurrency control. A matching expected version writes, a stale one
    # is rejected, and 0 means that the key must have no live value.
    single = KVNode(Role.PRIMARY)
    print("Test 4: create, expect 0:", single.put("stock", "10", 0))
    print("Test 4: update, expect 1:", single.put("stock", "9", 1))
    print("Test 4: update, expect 1:", single.put("stock", "8", 1))
    print("Test 4: delete, expect 1:", single.delete("stock", 1))
    print(f"Test 4: stock={single.get('stock')}")
    print("Test 4: delete, expect 2:", single.delete("stock", 2))
    print("Test 4: create, expect 0:", single.put("stock", "5", 0))

    # Test 5: Quorum replication (requiredAcks = 2 of 3) while replicas go offline and return.
    quorum_replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    offline: set[int] = set()

    def make_link(index: int) -> ReplicaLink:
        def send(entries: list[LogEntry]) -> None:
            if index in offline:
                raise ConnectionError("replica is offline")
            quorum_replicas[index].apply_replication(entries)
        return send

    links = [make_link(i) for i in range(3)]
    # One sender thread finishes older sends first, which keeps this output repeatable.
    with ThreadPoolExecutor(max_workers=1) as pool:
        quorum_primary = KVNode(Role.PRIMARY, links, 2, pool)
        offline.add(2)
        print("Test 5: one offline:", quorum_primary.put("config", "A"))
        offline.add(1)
        print("Test 5: two offline:", quorum_primary.put("config", "B"))
        offline.clear()
        print("Test 5: all online:", quorum_primary.put("flag", "on"))
    for stage in ["before", "after"]:
        for replica in quorum_replicas:
            if stage == "after":
                replica.apply_replication(quorum_primary.entries_after(replica.last_version))
            print(f"Test 5: {stage} catch-up: config={replica.get('config')} "
                  f"flag={replica.get('flag')} lastVersion={replica.last_version}")

    # Test 6: 8 clients write one hot key at once. First 100 plain puts each, then
    # 50 CAS increments each with retries. No version repeats and no increment is lost.
    hot_replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    with ThreadPoolExecutor() as pool, ThreadPoolExecutor(max_workers=8) as clients:
        hot_primary = KVNode(Role.PRIMARY, [r.apply_replication for r in hot_replicas], 2, pool)

        def write_hot(client: int) -> list[int]:
            return [hot_primary.put("hot", f"client{client}-{n}").version for n in range(100)]

        def increment(_: int) -> int:
            done = 0
            while done < 50:
                seen = hot_primary.get("counter")
                next_value = 1 if seen.deleted else int(seen.value) + 1
                if hot_primary.put("counter", str(next_value), seen.version).status is Status.OK:
                    done += 1
            return done

        runs = list(clients.map(write_hot, range(8)))
        distinct = {version for run in runs for version in run}
        ordered_clients = sum(run == sorted(set(run)) for run in runs)
        print(f"Test 6: distinctVersions={len(distinct)} orderedClients={ordered_clients} "
              f"hotVersion={hot_primary.get('hot').version}")
        increments = sum(clients.map(increment, range(8)))
        print(f"Test 6: increments={increments} counter={hot_primary.get('counter')}")
    matching = sum(
        replica.last_version == hot_primary.last_version
        and replica.get("hot") == hot_primary.get("hot")
        and replica.get("counter") == hot_primary.get("counter")
        for replica in hot_replicas)
    print(f"Test 6: lastVersion={hot_primary.last_version} matchingReplicas={matching}")

    # Test 7: Invalid arguments are rejected: two bad ack counts and an empty key.
    for bad_acks in [-1, 4]:
        try:
            KVNode(Role.PRIMARY, links, bad_acks)
        except ValueError as error:
            print(f"Test 7: requiredAcks={bad_acks}: {error}")
    try:
        single.put("", "x")
    except ValueError as error:
        print("Test 7: empty key:", error)
```

Python 没有与 `compute` 对应的内置方法，所以 `put` 自己获取这个 key 的锁。全局解释器锁（GIL）代替不了它，因为线程可能在读出版本号之后、保存新记录之前被暂停。`get` 不需要加锁，因为它只查一次字典，而记录创建之后不会再改变。

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

```text
Test 1: put cart: OK v1 acks=0
Test 1: put cart: OK v2 acks=0
Test 1: put user: OK v3 acks=0
Test 1: delete user: OK v4 acks=0
Test 1: primary: cart=pear@v2 user=not found
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 2: put: REPLICA is read-only, send writes to the PRIMARY
Test 2: delete: REPLICA is read-only, send writes to the PRIMARY
Test 2: replica: cart=pear@v2
Test 3: received [v2]: k=new@v2 lastVersion=0
Test 3: received [v1]: k=new@v2 lastVersion=2
Test 3: received [v4]: k=not found lastVersion=2
Test 3: received [v3]: k=not found lastVersion=4
Test 3: received [v1, v2, v3, v4]: k=not found lastVersion=4
Test 4: create, expect 0: OK v1 acks=0
Test 4: update, expect 1: OK v2 acks=0
Test 4: update, expect 1: VERSION_CONFLICT current=v2
Test 4: delete, expect 1: VERSION_CONFLICT current=v2
Test 4: stock=9@v2
Test 4: delete, expect 2: OK v3 acks=0
Test 4: create, expect 0: OK v4 acks=0
Test 5: one offline: OK v1 acks=2
Test 5: two offline: UNDER_REPLICATED v2 acks=1
Test 5: all online: OK v3 acks=2
Test 5: before catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: before catch-up: config=A@v1 flag=on@v3 lastVersion=1
Test 5: before catch-up: config=not found flag=on@v3 lastVersion=0
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 6: distinctVersions=800 orderedClients=8 hotVersion=800
Test 6: increments=400 counter=400@v1200
Test 6: lastVersion=1200 matchingReplicas=3
Test 7: requiredAcks=-1: requiredAcks must be between 0 and the replica count
Test 7: requiredAcks=4: requiredAcks must be between 0 and the replica count
Test 7: empty key: key is required
```

- 测试 1 返回 `acks=0`，因为异步写入不等待答复。发送全部完成后，三个 replica 都与 primary 一致。
- 测试 2 说明 replica 会拒绝客户端的写请求，数据保持不变。
- 测试 3 按 2、1、4、3 的顺序发送版本。迟到的版本 3 没有让已删除的 key 重新出现，`lastVersion` 也会等待缺少的数字。
- 测试 4 对 `put` 和 `delete` 都覆盖了匹配和过期的版本号。删除之后，期望版本为 0 的写入可以重新创建这个 key。
- 测试 5 是离线场景。追平之前，第三个 replica 已有版本 3，但报告的是 `lastVersion=0`，所以 primary 会发送 0 之后的全部条目，补上缺少的两条。
- 测试 6 用 8 个线程写同一个 key。800 次普通写入得到 800 个不同的版本号，400 次加一让计数器恰好等于 400。最终版本号是 1200，说明被拒绝的 CAS 没有占用版本号。
- 测试 7 覆盖非法参数。

并发测试能发现 bug，但不能证明没有 bug。正确性由前面的推理保证：版本号检查、写日志和更新 map 都在独占这个 key 的期间完成。

## 时间和空间复杂度

先定义四个变量：

- `K` 是一个节点上保存的 key 数量，包括尚未清理的 tombstone。
- `R` 是 replica 的数量。
- `L` 是保留的日志条目数量。
- `C` 是落后的 replica 的 `lastVersion` 之后的日志条目数量。

**时间。** 以下都是平均复杂度，因为每一步都用到了哈希表。

- `get` 是 `O(1)`：查一次 map。
- `put` 和 `delete` 的本地更新是 `O(1)`，包括更新一次 map 和追加一条日志。启动发送需要 `O(R)`，每个 replica 一个任务，所以总共是 `O(R)`。删除和写入的开销相同，因为它也要写一条记录。
- `applyReplication` 处理一个条目是均摊 `O(1)`。一次调用可能让 `lastVersion` 前进很多步，但在 replica 的整个生命周期里，每个版本号只会经过一次。
- 追平操作（常叫作 `syncFrom`）是 `O(C)`。Primary 读取 `C` 个条目，replica 对每个条目应用或跳过一次，不需要扫描整个日志或所有的 key。

这些上界计算的是工作量，不包括等待时间。`requiredAcks` 大于 0 时，客户端感受到的时间主要是到所需 replica 中最慢一个的网络往返。发送是并行的，所以只有一次往返的时间，不会累加成 `R` 次。

**空间。**

- 一个节点使用 `O(K + L)`：每个 key 一条记录，再加上日志。Python 版本在 primary 上还为每个 key 保存一把锁，这是 `O(K)`，不改变总的量级。
- 整个集群使用 `O((R + 1) * (K + L))`，因为 primary 和 `R` 个 replica 各保存一份完整的 map 和日志。

如果 key 很少但更新频繁，`L` 会远大于 `K`。一个 key 写了一百万次，只有一条记录，却有一百万个日志条目。所以长期运行的系统会按照边界情况一节的方法裁剪日志。
