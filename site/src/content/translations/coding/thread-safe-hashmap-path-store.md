---
title: "线程安全的 HashMap 路径存储：多线程与大数据量"
description: "实现一个支持 createPath 和 get 的内存路径存储，用分段锁保证多线程安全，并讲清楚数据量变大时，平均 Big-O 不变，变的是实际延迟。附 Java 和 Python 解法。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/thread-safe-hashmap-path-store.zh-CN.png"
  alt: "线程安全的 HashMap 路径存储。在 /x 和 /a 下的创建操作使用两把不同的分段锁，共用下方的一个 map。第二个创建 /a/b 的线程等待之后返回 false。"
  width: 1200
  height: 630
---

这道题的第一版很简单，用一个从路径到值的哈希表，几行代码就能写完。面试的重点是接下来的两个问题：很多线程同时使用这个 map 会怎样？map 里的路径多到非常大时又会怎样？“换成 `ConcurrentHashMap`”和“还是 `O(1)`”都是不错的第一句话。本文讲的是第一句话之后该说什么，并用一个小类把这些答案写成代码。

## 题目

设计一个以路径为 key 的内存键值存储，类似一个很小的文件系统。它支持两个操作：

- `createPath(path, value)` 创建一条新路径，并给它绑定一个整数。父路径必须已经存在，而这条路径本身必须还不存在。创建成功返回 `true`，否则返回 `false`。
- `get(path)` 返回路径对应的值。如果这条路径从未创建过，返回一个“未找到”标识。

一条路径由若干个名字组成，每个名字前面有一个 `/`，例如 `/a` 或 `/a/b`。`/a/b` 的父路径是 `/a`。`/a` 的父路径是根，根始终存在，但不保存值。

例如，从空的存储开始：

1. `createPath("/a", 1)` 返回 `true`。
2. `createPath("/a/b", 2)` 返回 `true`，因为 `/a` 已存在。
3. `createPath("/x/y", 3)` 返回 `false`，因为 `/x` 不存在。
4. `createPath("/a", 9)` 返回 `false`，因为 `/a` 已被占用，它的值仍然是 1。
5. `get("/a/b")` 返回 2，`get("/x/y")` 找不到任何值。

接着，面试官会问两个追问：

1. **多线程。** 在高并发下，怎样让这个存储线程安全？为什么只把 `HashMap` 换成 `ConcurrentHashMap` 还不够？
2. **大数据量。** 如果保存的路径非常多，`get` 和 `createPath` 的时间复杂度会变吗？在生产环境里，变慢的是什么，又该怎样应对？

## 用固定数字求解

假设面试官把条件全部定死：分隔符永远是 `/`，map 的初始空间能放 1024 条路径，整个存储只用一把锁就够了。这时 `createPath` 很短：

1. 找到最后一个 `/`，它前面的部分就是父路径。
2. 获取整个存储唯一的那把锁。
3. 如果父路径不存在，或者路径已存在，返回 `false`。否则保存值并返回 `true`。

如果面试官说“用 16 把锁”，只需要多写一行：根据父路径的哈希值，从 16 把锁里选一把。

面试时适合先讲这个版本，因为它是正确的，而且一分钟就能说完。它的局限都来自这些常量。要保存一千万条路径时，哈希表会从 1024 开始一次又一次扩容。16 把锁对某台机器可能太少，对另一台又可能太多。如果名字的格式是 `.com.shop`，分隔符也得换。

## 从固定数字到通用解

这些常量都不应该写死在类里，它们全部变成构造参数：

<div class="table-scroll" role="region" aria-label="从固定数字到参数" tabindex="0">

| 固定版本 | 通用版本 | 怎样取值 |
| --- | --- | --- |
| 能放 1024 条路径的空间 | `initialCapacity` | 预计要保存的路径数量 |
| 1 把锁，或 16 把锁 | `stripeCount` | 同时写入的线程数的几倍 |
| 字符 `/` | `delimiter`，任意长度的字符串 | 由调用方的路径格式决定 |

</div>

当 `stripeCount = 1` 时，这个通用类的效果等同于所有创建操作共用一把锁的版本。具体数字只出现在 `main` 里，也就是测试创建对象的地方。

## 核心设计

存储本身是一个哈希表，从完整路径映射到值。`createPath` 分三步。

**校验路径。** 从左到右扫描，每次跳到下一个分隔符。如果两个分隔符紧挨着，或者最后一个分隔符后面什么都没有，就说明有一个名字是空的，路径不合法。这次扫描会顺便记下最后一个分隔符的起始位置。

**找到父路径。** 最后一个分隔符之前的部分就是父路径。`/a/b` 的父路径是 `/a`。`/a` 的父路径是空字符串，它代表根，所以不需要查找。

**检查并插入。** 父路径必须在 map 里，而这条路径必须不在。满足条件后保存值。

`get` 只需要查找一次。它不必校验输入，因为不合法的路径从来不会被保存，自然也找不到。

如果只有一个线程，这就是完整的解法。多线程的麻烦出在第三步。

## 追问：多线程

### 为什么只换 ConcurrentHashMap 还不够

只要有一个线程在写，同时还有别的线程在读或写，普通的 `HashMap` 就不安全。更新可能丢失，读线程也可能在扩容期间漏掉条目。`ConcurrentHashMap` 解决了这个问题：每一次单独的调用，比如 `get` 或 `put`，都是安全的。对 `get(path)` 来说，这已经足够。

`createPath` 不一样，因为它包含好几次调用。即使 `map` 是 `ConcurrentHashMap`，下面的代码仍然有 bug：

```java
if (!map.containsKey(path)) {
    map.put(path, value);
    return true;
}
return false;
```

两个线程同时创建 `/a`。它们都调用 `containsKey`，都看到这条路径还没被占用，然后都调用 `put`。第二个值覆盖了第一个值，而两个调用方都以为路径是自己创建的。这种写法叫作 **check-then-act**（先检查，后执行）：每次调用是原子的，但两次调用合在一起不是。

`putIfAbsent(path, value)` 能补上这个漏洞。它把检查和插入合成一个原子步骤，恰好只有一个调用方会得到 `null`。但它只能保证一个 key。`createPath` 还依赖另一个 key，也就是父路径，而没有哪一次 map 调用能同时覆盖这两个 key。

### 加锁的三个层级

<div class="table-scroll" role="region" aria-label="加锁的三个层级" tabindex="0">

| 层级 | 做法 | 读 | 创建 | 适用场景 |
| --- | --- | --- | --- | --- |
| 1. 一把锁 | 每个方法都加 `synchronized` | 要等所有人 | 一次一个 | 流量低，或者先写初版 |
| 2. 读写锁 | `get` 用读锁，`createPath` 用写锁 | 可以同时进行，但要等写线程 | 一次一个 | 读多，创建少 |
| 3. 分段锁 | `ConcurrentHashMap`，每组父路径一把锁，加上 `putIfAbsent` | 从不等待分段锁 | 父路径不同时可以同时进行 | 读多，创建也多 |

</div>

本文的代码采用第 3 级。它维护一个数组，里面有 `stripeCount` 把锁，每一把叫作一个 stripe。创建 `/a/b` 时，先对父路径 `/a` 求哈希，用结果选出一把锁，检查和插入期间只持有这一把。创建 `/x/y` 时，对 `/x` 做同样的事。这两次调用通常会选到不同的锁，可以同时执行。

<figure>
  <a href="/images/coding/thread-safe-hashmap-path-store/striped-locks-zh.svg" title="查看原图"><img src="/images/coding/thread-safe-hashmap-path-store/striped-locks-zh.svg" width="640" height="790" loading="lazy" decoding="async" alt="四个线程使用同一个存储，它有四个 stripe。T3 创建 /x/y，父路径 /x 的哈希值落在 stripe 1。T1 和 T2 都创建 /a/b，父路径 /a 的哈希值落在 stripe 2。T4 调用 get 读取 /a/b，不经过 stripe，直接访问 ConcurrentHashMap。下方的时间线显示：T1 持有 stripe 2 并返回 true，T2 先等待，再持有 stripe 2，发现路径已被占用，返回 false。T3 与 T1 同时执行，持有 stripe 1，返回 true。T4 读取时不需要等待。" /></a>
  <figcaption>图 1. 父路径不同的创建操作可以同时执行。创建同一条路径的两个线程会在同一个 stripe 相遇，只有第一个成功。</figcaption>
</figure>

有三个细节值得主动说出来：

- **两个父路径可能共用一个 stripe。** 父路径的数量比锁多，所以这一定会发生。这时两个创建操作会互相等待，多花一些时间，但结果仍然正确。Stripe 越多，这种情况越少。
- **同一条路径总是落在同一个 stripe**，因为它的父路径总是相同的。对同一条路径的两次创建，绝不会同时进行检查。
- **读操作不经过 stripe。** `ConcurrentHashMap.get` 不加锁，而且在它开始之前已经完成的创建，它都能看到。

### 这个版本需要分段锁吗？

水平较高的面试官可能会问这个问题。这里的路径只增加，不删除。父路径一旦存在，就会一直存在。所以在 Java 里，即使没有这把锁，先调用 `containsKey(parent)`，再调用 `putIfAbsent(path, value)`，结果也是正确的。

这把锁仍然是一个好的默认选择。有了它，“插入子路径的那一刻，父路径一定存在”这条规则由设计来保证，不需要依赖“暂时没有删除功能”这个前提。否则，第一个加入 `deletePath`、重命名或子路径数量上限的人，会在不知不觉中破坏它。Python 版本也要靠这把锁才正确，因为它的检查和插入是分开的两步。如果性能分析表明瓶颈就在这把锁上，而且这个存储以后也只增不删，那么在 Java 里可以去掉它，并说明为什么这样是安全的。

## 追问：数据量非常大

### 时间复杂度会变吗？

平均来说不会。条目变多时，哈希表也会跟着变大，所以不管是一百条路径还是一亿条路径，每个桶的平均条目数都差不多。`get` 和 `createPath` 访问的桶数量仍然是常数。如果把路径的字符也算进去，对长度为 `L` 的路径，两个操作都是 `O(L)`，因为计算哈希和比较字符串都要读完整个字符串。

你可能听过一种说法：map 很大时，`get` 和 `put` 会“趋近于 `O(log N)`”。这是把一个桶和整张表混在了一起。从 Java 8 开始，当一个桶里的条目超过 8 个，并且哈希表至少有 64 个桶时，`HashMap` 和 `ConcurrentHashMap` 会把这个桶从链表转成红黑树。之后在这个桶里查找需要 `O(log k)` 次比较，其中 `k` 是**这个桶里**的条目数，与总数 `N` 是两回事。哈希分布正常时，几乎没有哪个桶会这么满。只有所有 key 都落进同一个桶，`k` 才会等于 `N`。

所以，准确的回答是：“平均情况下，操作次数不随 `N` 变化。在 Java 里，单个过载的桶是 `O(log k)`。随规模变化的，是每一步的开销。”

<figure>
  <a href="/images/coding/thread-safe-hashmap-path-store/scale-costs-zh.svg" title="查看原图"><img src="/images/coding/thread-safe-hashmap-path-store/scale-costs-zh.svg" width="640" height="860" loading="lazy" decoding="async" alt="上半部分：在正常的桶里，一次查找大约访问一个条目，是 O(1)。在有 k 个条目的过载桶里，Java 会建一棵红黑树，查找需要 O(log k) 次比较。整张表的平均值仍然是访问 O(1) 个桶，算上路径的字符则是 O(L)。下半部分：五种会增长的开销和对应的办法。扩容要搬动所有条目，所以要设置 initialCapacity。长路径 key 占满内存，可以用 trie 共享前缀。缓存未命中和垃圾回收拖慢每次查找，应该用更少、更小的对象。热点目录让创建操作排队，可以拆分目录、批量写入、缓存读取。数据超出单机后，会增加网络和磁盘时间，需要分片并使用存储引擎。" /></a>
  <figcaption>图 2. 存储变大时，公式保持不变，但每一步的开销会变大。</figcaption>
</figure>

### 变慢的是什么，怎样应对

**扩容。** 哈希表太满时，map 会分配一张更大的表，并把所有条目搬过去。总开销是 `O(N)`，但分摊到大量插入上，每次插入是 `O(1)`。普通的 `HashMap` 会让某一次不走运的 `put` 承担全部工作。`ConcurrentHashMap` 则分批搬动，搬动期间到来的写线程也会帮忙。不管是哪一种，扩容期间延迟都会突然升高。如果知道大概的规模，就把它作为 `initialCapacity` 传进去，大部分扩容就不会发生。在 `ConcurrentHashMap` 里，这个参数表示要为多少个条目预留空间。在 `HashMap` 的构造函数里，它表示桶的数量，条目数达到它的 75% 时就会扩容。

**很长的路径 key。** 每个 key 都保存完整路径，所以 `/a/b/c/d` 会把 `/a/b/c` 整个重复一遍。在 64 位 JDK 23 上做一次简单测量，一百万条长度为 59 个字符的路径，每条大约占用 170 字节，其中只有 59 字节是字符本身。按这个比例，一亿条路径大约需要 17 GB。后面会讲到的 trie 对每个共享前缀只保存一次。

**缓存未命中和垃圾回收。** 小的哈希表能放进 CPU 缓存，大的放不下。一次查找要沿着指针，从哈希表走到条目，再走到字符串，最后走到它的字符。每一步都可能要读主内存，耗时大约 100 纳秒，而缓存命中只要几纳秒。这些对象存活期间，垃圾回收器也要逐个访问它们。对象更少、更小，对两者都有帮助。对于非常大的存储，可以把名字编码成整数 id，或者把数据放在 Java 堆之外。

**热点目录。** 如果有几千个线程在 `/tmp` 下创建文件，它们都需要 `/tmp` 对应的那个 stripe。增加 stripe 的数量没有用，因为同一个父路径总是对应同一个 stripe。下面这些办法有用：

- 把目录拆成 `/tmp/00` 到 `/tmp/ff` 这样的多个部分，根据文件名的哈希值选择放进哪一个。
- 把每个 stripe 换成读写锁。创建操作共享父路径的读锁，并依靠 `putIfAbsent`。只有会移除父路径的操作才获取写锁。
- 把几毫秒内的创建请求收集起来，在一次加锁期间批量执行。
- 如果热点是读请求，就在每个客户端放一个小的本地缓存。在这个版本里，值不会改变，所以缓存的值不会过期。

**数据超出单机容量。** 这时问题变成了分布式系统，查哈希表不再是主要开销：

- **把路径分片**到多台机器上，并使用一致性哈希，这样增加一台机器时只需要搬动一小部分 key。对完整路径求哈希，负载分布均匀。对父路径求哈希，同一个目录的内容会放在一起，列目录很便宜，但热点目录会集中到一个分片上。不管选哪一种，父路径都可能在另一个分片上，所以检查父路径可能需要一次网络调用。
- **持久化数据**，存入 RocksDB 这样的存储引擎或数据库。这样数据量可以超过内存，重启之后也不会丢失。
- **增加读缓存**，放在前面，保存读得最多的路径。
- **把元数据和数据分开。** 路径和属性交给元数据服务，大块的文件内容交给单独的存储服务。

每个节点上，一次查找的工作量仍然是常数。这时客户端看到的延迟来自网络、磁盘和序列化。

### HashMap 还是 trie？

Trie（前缀树）为每个名字保存一个节点。`/a/b/c/d` 对应的节点只保存 `d`，因为它在树里的位置已经说明前面是 `/a/b/c`。

<div class="table-scroll" role="region" aria-label="HashMap 与 trie 的对比" tabindex="0">

| | 保存完整路径的 HashMap | 按名字组织的 trie |
| --- | --- | --- |
| `get` | 对整条路径求一次哈希，然后访问大约一个桶 | 每一层查一次子节点，总共也是 `O(L)` |
| 检查父路径 | 再查找一次，并且要新建子串 | 已经完成，因为查找时会经过父节点 |
| 列出或删除目录 | 扫描全部 `N` 个 key，除非另外维护索引 | 只访问这棵子树 |
| key 占用的内存 | 每个条目保存完整路径 | 每个条目保存一个名字，每个目录另有一个子节点 map |
| 加锁 | 按父路径分段 | 每个目录节点一把锁 |

</div>

如果主要操作是精确的 `get`，而且路径较短，选哈希表。如果路径很长、共享很深的前缀，或者需要列出、移动、删除目录，选 trie。Trie 里的子节点 map 也占内存，所以路径较短时，它可能比哈希表更费内存。

## 边界情况与特殊输入

题目有几种情况没有写明。先说清楚实现的是哪一种，再说明换一种选择会改变什么。

**两个线程创建同一条路径。** **Case A（默认）：** 它们获取同一个 stripe，`putIfAbsent` 只保存第一个值。恰好有一次调用返回 `true`，另一次返回 `false`，并且不改变任何数据。**Case B：** 如果面试官希望后写入的值生效（upsert），就改用原子的 `put`。如果还要记录版本号，就用 `compute`，它在一个步骤里读出旧版本并写入新版本。

**父路径和子路径同时创建。** 线程 1 创建 `/a`，线程 2 同时创建 `/a/b`。**Case A（默认）：** 如果线程 2 检查时 `/a` 还不可见，就返回 `false`。如果检查时已经可见，就返回 `true`。两种结果都正确，因为每一种都对应两次调用依次执行的某个先后顺序。这个性质叫作线性一致性（linearizability）。**Case B：** 如果要像 `mkdir -p` 那样自动创建缺少的父路径，就从上往下逐层处理。对每个缺少的祖先，先获取它的父路径对应的 stripe，插入，然后释放，再处理下一层。任何线程都不会同时持有两把锁，所以不会死锁。这些自动创建的父路径该用什么值，要和面试官商量好。

**以后要支持 `deletePath`。** **Case A（默认）：** 没有删除操作，所以每次创建只需要一个 stripe。在检查和插入之间，没有任何操作会移除父路径。**Case B：** 删除 `/a` 时，必须挡住 `/a` 下面的创建操作，它们使用 `/a` 对应的 stripe。还必须挡住对 `/a` 本身的其他修改，它们使用 `/a` 的父路径对应的 stripe。按下标升序获取这两把锁，如果两个下标相同就只获取一次。固定的顺序可以防止死锁。持有 `/a` 的 stripe 可以防止出现孤儿节点，也就是父路径刚被删除、子路径又插了进来。拿到两把锁之后，如果 `/a` 还有子路径，就拒绝删除。每个目录维护一个子路径计数，这一步就很容易检查。删除整棵子树需要其中每个目录对应的 stripe，简单的做法是按升序获取全部 stripe。

**路径格式不寻常。** 例如空字符串、开头没有分隔符的 `a/b`、单独一个根 `/`、末尾多一个分隔符的 `/a/`，以及含有空名字的 `/a//b`。**Case A（默认）：** 全部拒绝。`createPath` 返回 `false`，`get` 找不到任何值。这样每个值的 key 只有一种写法。**Case B：** 如果面试官希望把 `/a/` 当作 `/a`，就在两个方法的开头统一做一次规范化。必须在计算哈希之前完成，否则同一条路径的两种写法会变成两个不同的 key。

**“未找到”标识。** **Case A（默认）：** Java 返回 `null`，Python 返回 `None`，因为任何整数都可能是保存的值。**Case B：** 如果值不会是负数，可以改为返回 `-1`，这在面试模板里很常见。

**有人故意制造大量冲突。** 攻击者可以挑选哈希值相同的路径。在 Java 里这很容易，因为 `String.hashCode` 的算法是公开且固定的，比如 `"Aa"` 和 `"BB"` 就会冲突。**Case A（默认）：** 依靠树化的桶，把最坏情况下的查找从 `O(k)` 降到 `O(log k)` 次比较。Python 没有树化的桶，但它的字符串哈希在每个进程里使用随机种子，由 `PYTHONHASHSEED` 控制，所以很难提前准备好冲突的 key。**Case B：** 如果路径来自不可信的用户，还要限制路径长度，以及每个用户的路径数量。

**写入期间读取 size。** 没有创建操作在执行时，`size` 是精确的。有创建操作在执行时，Java 版本返回的是估计值，用来做监控没有问题。如果某个上限依赖精确的数量，就单独维护一个原子计数器，插入之前先在计数器里预留名额。

**非法构造参数。** 如果容量或 stripe 数量小于等于零，或者分隔符为空，Java 会抛出 `IllegalArgumentException`，Python 会抛出 `ValueError`。空的分隔符会让每个位置都变成边界，而零个 stripe 会导致除以零。

## Java 解法

保存为 `ConcurrentPathStore.java`，用 Java 21 或更高版本运行 `javac ConcurrentPathStore.java && java ConcurrentPathStore`。这个类有三个方法：`createPath`、`get` 和 `size`。

```java
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;

public class ConcurrentPathStore {
    private final ConcurrentHashMap<String, Integer> values;
    private final Object[] stripes; // stripes[i] guards creation under every parent that hashes to i
    private final String delimiter;

    public ConcurrentPathStore(int initialCapacity, int stripeCount, String delimiter) {
        if (initialCapacity <= 0) {
            throw new IllegalArgumentException("initialCapacity must be positive");
        }
        if (stripeCount <= 0) {
            throw new IllegalArgumentException("stripeCount must be positive");
        }
        if (delimiter == null || delimiter.isEmpty()) {
            throw new IllegalArgumentException("delimiter must not be empty");
        }
        this.values = new ConcurrentHashMap<>(initialCapacity);
        this.stripes = new Object[stripeCount];
        for (int i = 0; i < stripeCount; i++) {
            stripes[i] = new Object();
        }
        this.delimiter = delimiter;
    }

    // Returns true only if this call created the path.
    public boolean createPath(String path, int value) {
        // --- Validate path format ---
        // One left-to-right scan rejects empty names and remembers the last delimiter.
        if (path == null || !path.startsWith(delimiter)) {
            return false;
        }
        int lastDelimiter = 0;
        int nameStart = delimiter.length();
        int next;
        while ((next = path.indexOf(delimiter, nameStart)) >= 0) {
            if (next == nameStart) {
                return false; // Two delimiters in a row
            }
            lastDelimiter = next;
            nameStart = next + delimiter.length();
        }
        if (nameStart == path.length()) {
            return false; // Root only, or a trailing delimiter
        }

        // --- Resolve parent path and acquire stripe lock ---
        // The parent of a top-level path is the empty string, which stands for the root.
        String parent = path.substring(0, lastDelimiter);
        synchronized (stripes[Math.floorMod(parent.hashCode(), stripes.length)]) {
            // --- Verify parent existence and insert atomically ---
            if (!parent.isEmpty() && !values.containsKey(parent)) {
                return false;
            }
            return values.putIfAbsent(path, value) == null;
        }
    }

    // Returns null when the path is not stored. Takes no stripe lock.
    public Integer get(String path) {
        return path == null ? null : values.get(path); // An invalid path is never stored
    }

    // Exact when no create is running, otherwise an estimate.
    public long size() {
        return values.mappingCount();
    }

    public static void main(String[] args) throws Exception {
        Function<Integer, String> show = value -> value == null ? "not found" : value.toString();

        // Test 1: Basic sequential calls: a top-level path, a nested child, a missing parent,
        // and a duplicate that must not overwrite the first value.
        ConcurrentPathStore basic = new ConcurrentPathStore(16, 4, "/");
        System.out.println("Test 1: create /a = 1: " + basic.createPath("/a", 1));
        System.out.println("Test 1: create /a/b = 2: " + basic.createPath("/a/b", 2));
        System.out.println("Test 1: create /x/y = 3: " + basic.createPath("/x/y", 3));
        System.out.println("Test 1: create /a = 9: " + basic.createPath("/a", 9));
        for (String path : List.of("/a", "/a/b", "/x/y")) {
            System.out.println("Test 1: get " + path + ": " + show.apply(basic.get(path)));
        }
        System.out.println("Test 1: size=" + basic.size());

        // Test 2: Invalid paths: empty, no leading delimiter, root only, trailing delimiter,
        // and consecutive delimiters. Each one is rejected and nothing is stored.
        for (String path : List.of("", "a/b", "/", "/a/", "/a//b")) {
            System.out.println("Test 2: create \"" + path + "\": " + basic.createPath(path, 7)
                    + ", get: " + show.apply(basic.get(path)));
        }
        System.out.println("Test 2: size=" + basic.size());

        // Test 3: Custom constructor arguments: small capacities, an odd stripe count, one single
        // stripe, and delimiters of one and two characters.
        ConcurrentPathStore dotted = new ConcurrentPathStore(5, 3, ".");
        System.out.println("Test 3: create .com = 10: " + dotted.createPath(".com", 10));
        System.out.println("Test 3: create .com.shop = 20: " + dotted.createPath(".com.shop", 20));
        System.out.println("Test 3: create .com..shop = 30: " + dotted.createPath(".com..shop", 30));
        System.out.println("Test 3: create /com = 40: " + dotted.createPath("/com", 40));
        System.out.println("Test 3: get .com.shop: " + show.apply(dotted.get(".com.shop")));
        ConcurrentPathStore doubleColon = new ConcurrentPathStore(1, 1, "::");
        System.out.println("Test 3: create ::std = 50: " + doubleColon.createPath("::std", 50));
        System.out.println("Test 3: create ::std::map = 60: " + doubleColon.createPath("::std::map", 60));
        System.out.println("Test 3: size=" + dotted.size() + " and " + doubleColon.size());

        // Test 4: 8 threads create the same path at the same moment, in 1000 separate rounds.
        // Each round must have exactly one winner, and get must return the winner's value.
        int racers = 8;
        int rounds = 1000;
        int oneWinner = 0;
        int winnerValueKept = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(racers)) {
            for (int round = 0; round < rounds; round++) {
                ConcurrentPathStore shared = new ConcurrentPathStore(16, 4, "/");
                shared.createPath("/shared", -1);
                AtomicInteger ready = new AtomicInteger();
                List<Callable<Boolean>> race = new ArrayList<>();
                for (int id = 0; id < racers; id++) {
                    int threadId = id;
                    race.add(() -> {
                        ready.incrementAndGet();
                        while (ready.get() < racers) {
                            Thread.yield(); // Spinning starts the threads closer together than a latch
                        }
                        return shared.createPath("/shared/item", threadId);
                    });
                }
                List<Future<Boolean>> results = pool.invokeAll(race);
                List<Integer> winners = new ArrayList<>();
                for (int id = 0; id < racers; id++) {
                    if (results.get(id).get()) {
                        winners.add(id);
                    }
                }
                oneWinner += winners.size() == 1 ? 1 : 0;
                winnerValueKept += winners.contains(shared.get("/shared/item")) ? 1 : 0;
            }
        }
        System.out.println("Test 4: rounds=" + rounds + " oneWinner=" + oneWinner
                + " winnerValueKept=" + winnerValueKept);

        // Test 5: 8 threads each create their own directory and 250 files inside it.
        // Different parents do not conflict, so every call must succeed.
        int directories = 8;
        int filesPerDirectory = 250;
        ConcurrentPathStore separate = new ConcurrentPathStore(4096, 16, "/");
        List<Callable<Integer>> owners = new ArrayList<>();
        for (int id = 0; id < directories; id++) {
            String directory = "/dir" + id;
            owners.add(() -> {
                int created = separate.createPath(directory, 0) ? 1 : 0;
                for (int file = 0; file < filesPerDirectory; file++) {
                    created += separate.createPath(directory + "/file" + file, file) ? 1 : 0;
                }
                return created;
            });
        }
        int createdByOwners = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(directories)) {
            for (Future<Integer> result : pool.invokeAll(owners)) {
                createdByOwners += result.get();
            }
        }
        System.out.println("Test 5: created=" + createdByOwners + " size=" + separate.size());

        // Test 6: Bulk load into a pre-sized store. 8 workers share 20000 files spread over
        // 100 directories, so many workers write into the same directory. Check every value.
        int workers = 8;
        int bulkDirectories = 100;
        int bulkFiles = 20000;
        ConcurrentPathStore bulk = new ConcurrentPathStore(bulkDirectories + bulkFiles, 64, "/");
        for (int directory = 0; directory < bulkDirectories; directory++) {
            bulk.createPath("/bulk" + directory, directory);
        }
        List<Callable<Integer>> loaders = new ArrayList<>();
        for (int id = 0; id < workers; id++) {
            int firstFile = id;
            loaders.add(() -> {
                int created = 0;
                for (int file = firstFile; file < bulkFiles; file += workers) {
                    created += bulk.createPath("/bulk" + file % bulkDirectories + "/file" + file, file) ? 1 : 0;
                }
                return created;
            });
        }
        int loaded = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(workers)) {
            for (Future<Integer> result : pool.invokeAll(loaders)) {
                loaded += result.get();
            }
        }
        int correct = 0;
        for (int file = 0; file < bulkFiles; file++) {
            Integer stored = bulk.get("/bulk" + file % bulkDirectories + "/file" + file);
            correct += stored != null && stored == file ? 1 : 0;
        }
        System.out.println("Test 6: created=" + loaded + " size=" + bulk.size() + " correctValues=" + correct);
        for (String path : List.of("/bulk0/file0", "/bulk99/file19999", "/bulk0/file20000")) {
            System.out.println("Test 6: get " + path + ": " + show.apply(bulk.get(path)));
        }

        // Test 7: Invalid constructor arguments: zero capacity, zero stripes, empty delimiter.
        List<Callable<ConcurrentPathStore>> invalid = List.of(
                () -> new ConcurrentPathStore(0, 4, "/"),
                () -> new ConcurrentPathStore(16, 0, "/"),
                () -> new ConcurrentPathStore(16, 4, ""));
        for (Callable<ConcurrentPathStore> constructor : invalid) {
            try {
                constructor.call();
            } catch (IllegalArgumentException error) {
                System.out.println("Test 7: " + error.getMessage());
            }
        }
    }
}
```

这里必须用 `Math.floorMod`。`hashCode` 可能是负数，直接用 `%` 运算符会得到负的下标。`size` 调用的是返回 `long` 的 `mappingCount`，因为条目超过大约二十亿时，`int` 就放不下了。

## Python 解法

保存为 `path_store.py`，用 Python 3.9 或更高版本运行 `python3 path_store.py`。它的结构、测试和输出格式都与 Java 版本相同。

```python
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Optional


class ConcurrentPathStore:
    def __init__(self, initial_capacity: int, stripe_count: int, delimiter: str) -> None:
        if initial_capacity <= 0:
            raise ValueError("initialCapacity must be positive")
        if stripe_count <= 0:
            raise ValueError("stripeCount must be positive")
        if not delimiter:
            raise ValueError("delimiter must not be empty")
        # A Python dict cannot reserve space, so initial_capacity is only validated here.
        # The parameter keeps the constructor the same as the Java version.
        self._values: dict[str, int] = {}
        # stripes[i] guards creation under every parent that hashes to i.
        self._stripes = [threading.Lock() for _ in range(stripe_count)]
        self._delimiter = delimiter

    # Returns True only if this call created the path.
    def create_path(self, path: Optional[str], value: int) -> bool:
        # --- Validate path format ---
        # One left-to-right scan rejects empty names and remembers the last delimiter.
        if path is None or not path.startswith(self._delimiter):
            return False
        last_delimiter = 0
        name_start = len(self._delimiter)
        while (next_delimiter := path.find(self._delimiter, name_start)) >= 0:
            if next_delimiter == name_start:
                return False  # Two delimiters in a row
            last_delimiter = next_delimiter
            name_start = next_delimiter + len(self._delimiter)
        if name_start == len(path):
            return False  # Root only, or a trailing delimiter

        # --- Resolve parent path and acquire stripe lock ---
        # The parent of a top-level path is the empty string, which stands for the root.
        parent = path[:last_delimiter]
        with self._stripes[hash(parent) % len(self._stripes)]:
            # --- Verify parent existence and insert atomically ---
            if parent and parent not in self._values:
                return False
            # Every create of this path takes this same lock, so check-then-set is safe here.
            if path in self._values:
                return False
            self._values[path] = value
            return True

    # Returns None when the path is not stored. Takes no stripe lock.
    def get(self, path: Optional[str]) -> Optional[int]:
        return self._values.get(path)  # An invalid path is never stored

    def size(self) -> int:
        return len(self._values)


if __name__ == "__main__":
    # Print results in the same form as the Java version.
    def show(result: Optional[int]) -> str:
        if isinstance(result, bool):
            return str(result).lower()
        return "not found" if result is None else str(result)

    # Test 1: Basic sequential calls: a top-level path, a nested child, a missing parent,
    # and a duplicate that must not overwrite the first value.
    basic = ConcurrentPathStore(16, 4, "/")
    print("Test 1: create /a = 1:", show(basic.create_path("/a", 1)))
    print("Test 1: create /a/b = 2:", show(basic.create_path("/a/b", 2)))
    print("Test 1: create /x/y = 3:", show(basic.create_path("/x/y", 3)))
    print("Test 1: create /a = 9:", show(basic.create_path("/a", 9)))
    for path in ["/a", "/a/b", "/x/y"]:
        print(f"Test 1: get {path}: {show(basic.get(path))}")
    print(f"Test 1: size={basic.size()}")

    # Test 2: Invalid paths: empty, no leading delimiter, root only, trailing delimiter,
    # and consecutive delimiters. Each one is rejected and nothing is stored.
    for path in ["", "a/b", "/", "/a/", "/a//b"]:
        print(f'Test 2: create "{path}": {show(basic.create_path(path, 7))}, get: {show(basic.get(path))}')
    print(f"Test 2: size={basic.size()}")

    # Test 3: Custom constructor arguments: small capacities, an odd stripe count, one single
    # stripe, and delimiters of one and two characters.
    dotted = ConcurrentPathStore(5, 3, ".")
    print("Test 3: create .com = 10:", show(dotted.create_path(".com", 10)))
    print("Test 3: create .com.shop = 20:", show(dotted.create_path(".com.shop", 20)))
    print("Test 3: create .com..shop = 30:", show(dotted.create_path(".com..shop", 30)))
    print("Test 3: create /com = 40:", show(dotted.create_path("/com", 40)))
    print("Test 3: get .com.shop:", show(dotted.get(".com.shop")))
    double_colon = ConcurrentPathStore(1, 1, "::")
    print("Test 3: create ::std = 50:", show(double_colon.create_path("::std", 50)))
    print("Test 3: create ::std::map = 60:", show(double_colon.create_path("::std::map", 60)))
    print(f"Test 3: size={dotted.size()} and {double_colon.size()}")

    # Test 4: 8 threads create the same path at the same moment, in 1000 separate rounds.
    # Each round must have exactly one winner, and get must return the winner's value.
    racers = 8
    rounds = 1000
    one_winner = 0
    winner_value_kept = 0
    with ThreadPoolExecutor(max_workers=racers) as pool:
        for _ in range(rounds):
            shared = ConcurrentPathStore(16, 4, "/")
            shared.create_path("/shared", -1)
            start = threading.Barrier(racers)

            def race(thread_id: int) -> bool:
                start.wait()
                return shared.create_path("/shared/item", thread_id)

            results = list(pool.map(race, range(racers)))
            winners = [thread_id for thread_id in range(racers) if results[thread_id]]
            one_winner += len(winners) == 1
            winner_value_kept += shared.get("/shared/item") in winners
    print(f"Test 4: rounds={rounds} oneWinner={one_winner} winnerValueKept={winner_value_kept}")

    # Test 5: 8 threads each create their own directory and 250 files inside it.
    # Different parents do not conflict, so every call must succeed.
    directories = 8
    files_per_directory = 250
    separate = ConcurrentPathStore(4096, 16, "/")

    def fill_directory(owner: int) -> int:
        directory = f"/dir{owner}"
        created = int(separate.create_path(directory, 0))
        for file in range(files_per_directory):
            created += separate.create_path(f"{directory}/file{file}", file)
        return created

    with ThreadPoolExecutor(max_workers=directories) as pool:
        created_by_owners = sum(pool.map(fill_directory, range(directories)))
    print(f"Test 5: created={created_by_owners} size={separate.size()}")

    # Test 6: Bulk load into a pre-sized store. 8 workers share 20000 files spread over
    # 100 directories, so many workers write into the same directory. Check every value.
    workers = 8
    bulk_directories = 100
    bulk_files = 20000
    bulk = ConcurrentPathStore(bulk_directories + bulk_files, 64, "/")
    for directory_id in range(bulk_directories):
        bulk.create_path(f"/bulk{directory_id}", directory_id)

    def load_files(first_file: int) -> int:
        return sum(bulk.create_path(f"/bulk{file % bulk_directories}/file{file}", file)
                   for file in range(first_file, bulk_files, workers))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        loaded = sum(pool.map(load_files, range(workers)))
    correct = sum(bulk.get(f"/bulk{file % bulk_directories}/file{file}") == file for file in range(bulk_files))
    print(f"Test 6: created={loaded} size={bulk.size()} correctValues={correct}")
    for path in ["/bulk0/file0", "/bulk99/file19999", "/bulk0/file20000"]:
        print(f"Test 6: get {path}: {show(bulk.get(path))}")

    # Test 7: Invalid constructor arguments: zero capacity, zero stripes, empty delimiter.
    for arguments in [(0, 4, "/"), (16, 0, "/"), (16, 4, "")]:
        try:
            ConcurrentPathStore(*arguments)
        except ValueError as error:
            print("Test 7:", error)
```

有两点与 Java 不同。Python 的 `dict` 没有办法预留空间，所以 `initial_capacity` 只做校验，没有其他作用。另外，`dict` 没有与 `putIfAbsent` 直接对应的方法，所以检查和插入是两步，由分段锁把它们合成一个整体。不要指望全局解释器锁（GIL）来做这件事。它能保护单次 `dict` 操作，但线程可能在两次操作之间失去 GIL。GIL 还意味着 Python 线程不会并行执行这段代码，所以分段锁能让 Python 版本正确，但不会让它更快。

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

```text
Test 1: create /a = 1: true
Test 1: create /a/b = 2: true
Test 1: create /x/y = 3: false
Test 1: create /a = 9: false
Test 1: get /a: 1
Test 1: get /a/b: 2
Test 1: get /x/y: not found
Test 1: size=2
Test 2: create "": false, get: not found
Test 2: create "a/b": false, get: not found
Test 2: create "/": false, get: not found
Test 2: create "/a/": false, get: not found
Test 2: create "/a//b": false, get: not found
Test 2: size=2
Test 3: create .com = 10: true
Test 3: create .com.shop = 20: true
Test 3: create .com..shop = 30: false
Test 3: create /com = 40: false
Test 3: get .com.shop: 20
Test 3: create ::std = 50: true
Test 3: create ::std::map = 60: true
Test 3: size=2 and 2
Test 4: rounds=1000 oneWinner=1000 winnerValueKept=1000
Test 5: created=2008 size=2008
Test 6: created=20000 size=20100 correctValues=20000
Test 6: get /bulk0/file0: 0
Test 6: get /bulk99/file19999: 19999
Test 6: get /bulk0/file20000: not found
Test 7: initialCapacity must be positive
Test 7: stripeCount must be positive
Test 7: delimiter must not be empty
```

- 测试 1 对应题目里的例子。重复创建 `/a` 返回 `false`，它的值仍然是 1。
- 测试 2 覆盖五种不合法的格式，之后 size 仍然是 2。
- 测试 3 改变了全部三个构造参数。以 `.` 为分隔符时，`/com` 不合法。
- 测试 4 是对同一条路径的竞争。1000 轮里每一轮都恰好有一个成功者，`get` 返回的就是成功者写入的值。
- 测试 5 用 8 个线程分别写 8 个目录，`8 * 251 = 2008` 次创建全部成功。
- 测试 6 把 20,000 个文件写入一个预先分配好容量的存储。加上 100 个目录，最终 size 是 20,100，每个值都正确。
- 测试 7 覆盖非法构造参数。

还应该确认测试 4 确实有可能失败。把 Java 里加锁的那段代码换成前面的 `containsKey` 加 `put` 之后，在一台 14 核的笔记本上，1000 轮里大约有 500 到 700 轮出现了不止一个成功者。在 Python 里做同样的改动，测试仍然通过，因为 GIL 让这种竞争极少发生。并发测试通过是一个好信号，但证明正确性要靠对锁的推理。

## 时间和空间复杂度

先定义四个变量：

- `N` 是保存的路径总数。
- `L` 是一条路径的字符数。
- `S` 是锁的分段数，也就是 `stripeCount`。
- `k` 是落在同一个桶里的 key 数量。

**时间。** 以下都是平均开销，不包括等锁的时间。分隔符视为长度固定的短字符串。

- `get` 是 `O(L)`。计算哈希要读 `L` 个字符，与保存的 key 比较时最多再读 `L` 个。访问的桶数量是 `O(1)`。在过载的桶里，Java 需要 `O(log k)` 次比较。这只针对那一个桶，不会让平均值变成 `O(log N)`。
- `createPath` 是 `O(L)`。校验扫描、截取父路径、计算用来选 stripe 的哈希、查找父路径，以及 `putIfAbsent`，每一步最多读 `L` 个字符。触发扩容的那次插入开销更大，但分摊到所有插入上，每次是 `O(1)`。
- `size` 与 `N` 无关。Python 读一个数字，Java 把一小组计数器加起来。

**空间。** 存储使用 `O(N * L + S)`，这里的 `L` 是平均路径长度。其中包括 `N` 条完整路径和它们的值，再加上 `S` 把锁。创建一条路径时，还需要 `O(L)` 的临时空间来保存父路径字符串。

Trie 为每条路径保存一个节点，因为每个父路径本身也必须是一条已创建的路径。每个节点只保存最后一个名字。如果名字的平均长度是 `M` 个字符，所有名字占用 `O(N * M)`，而哈希表是 `O(N * L)`。路径有十层深时，`L` 大约是 `M` 的十倍，节省很明显。路径只有一两层时，额外的子节点 map 占用的内存可能比共享前缀省下的还多。
