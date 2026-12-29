---
title: "限流器：令牌桶、滑动窗口与多机扩展"
description: "实现一个可配置的限流器。对比固定窗口、滑动窗口日志、令牌桶和漏桶，讲清楚怎么选，附可运行的 Java 和 Python 代码，以及多台服务器下的常见追问。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/rate-limiter-algorithms.zh-CN.png"
  alt: "限流器：令牌桶与滑动窗口。一个容量为 3 的桶以固定速率补充令牌。三个请求同时通过，第四个因为桶已空而被拒绝。"
  width: 1200
  height: 630
---

限流器要判断的是：这个请求现在可以通过，还是来得太快了。第一版只要几行代码，所以面试很快就会进入后面的问题。哪种算法符合业务规则？时钟跳变时会怎样？一台服务器变成十台之后，要改什么？本文对比四种经典算法，实现通用场景下最好的一种，然后逐个回答这些追问。

## 题目

为一个 API 设计并实现限流器。它只提供一个操作：

- `allow(key, nowMs)`：请求在 `nowMs` 这一时刻可以通过时返回 `true`，必须拒绝时返回 `false`。

`key` 表示消耗的是谁的配额，可以是用户 ID、API key 或 IP 地址，每个 key 的配额互相独立。配额在创建限流器时设定，有两种形式：

- **窗口：** 每 `windowSizeMs` 毫秒最多 `limit` 次请求。
- **桶：** 一次最多放行 `capacity` 个请求，并按 `refillRatePerSecond` 的速率补充配额。

例如，规则是每 1000 ms 最多 100 次请求。某个用户在同一时刻发来 150 个请求，那么 100 个通过，50 个被拒绝。小一点的数字更方便手算。设 `capacity = 3`，每秒补充 1 个令牌：

1. 0 ms 时的三个请求都返回 `true`。
2. 0 ms 时的第四个请求返回 `false`。
3. 500 ms 时的请求返回 `false`，因为只恢复了半个令牌。
4. 1000 ms 时的请求返回 `true`。

时间由调用方传入。这样每个测试都可以稳定重现，不需要 sleep。在生产环境里，调用方传入当前时间即可。

面试官通常还会再问两个问题。你会选哪种算法，为什么？请求分散到很多台服务器时，限流器怎样工作？

## 先看固定的数字

假设面试官把条件全部定死：每秒最多 100 次请求，只有一个全局的请求流，只有一个线程。这时两个变量就够了，一个计数器，一个当前秒的编号：

```java
// Fixed numbers: at most 100 requests per 1000 ms, one stream, one thread.
static int count = 0;
static long windowId = -1;

static boolean allow(long nowMs) {
    long currentWindowId = nowMs / 1000;
    if (currentWindowId != windowId) { // A new second starts with an empty counter
        windowId = currentWindowId;
        count = 0;
    }
    if (count >= 100) {
        return false;
    }
    count++;
    return true;
}
```

整数除法把 0 到 999 的时间都映射到窗口 0，把 1000 到 1999 的时间都映射到窗口 1，依此类推。窗口编号变化时，计数器从零重新开始。这里没有 map，也不需要换算补充速率。

这是一个很好的开场答案，因为它很短，而且完全符合题目给定的规则。它本身也是一个完整的**固定窗口**限流器，也就是下面四种算法中的第一种。

## 从固定数字到任意配置

简短版把三个决定写进了代码：配额、窗口长度，以及所有人共用一个计数器。在通用版里，它们都变成输入：

<div class="table-scroll" role="region" aria-label="从固定数字到参数" tabindex="0">

| 固定版本 | 通用版本 | 从哪里传入 |
| --- | --- | --- |
| `100` 次请求 | `limit` 或 `capacity` | 构造函数 |
| `1000` ms | `windowSizeMs` 或 `refillRatePerSecond` | 构造函数 |
| 一个全局计数器 | 每个 `key` 一个状态对象，存在 map 里 | `allow` 的参数 |
| 系统时钟 | `nowMs` | `allow` 的参数 |

</div>

改完之后，100 这样的数字只出现在测试里。解法中唯一剩下的常量是 `MS_PER_SECOND`，它只负责单位换算，与限额无关。

## 四种算法

### 固定窗口

把时间切成等长的窗口，统计每个窗口里的请求数。计数器达到 `limit` 之后就拒绝。

窗口从哪里开始，有两种做法：

- **以首次请求为起点（rolling start）。** 第一个请求打开一个窗口，窗口结束后到来的第一个请求再打开下一个窗口。如果某个用户的第一个请求在 1234 ms 到达，第一个窗口就是 `[1234, 2234)`。
- **按时钟对齐。** 窗口编号是 `nowMs / windowSizeMs`，所以窗口依次是 `[0, 1000)`、`[1000, 2000)`，依此类推。这是标准定义，面试时应该写这一种。所有 key、所有服务器的窗口边界都一致。

它的弱点是**边界突刺**。设 `limit = 100`，客户端可以在 999 ms 发 100 个请求，在 1000 ms 再发 100 个。两个窗口都没有超限，但大约一毫秒内就放过了 200 个请求，也就是 `2 * limit`。以首次请求为起点也解决不了这个问题。一个请求打开窗口，另外 99 个赶在窗口结束前到达，再有 100 个在窗口结束后立刻到达，于是仍然有 199 个请求几乎同时通过。

### 滑动窗口日志

用一个队列保存每个已放行请求的时间戳。新请求到来时，先移除距今已满 `windowSizeMs` 的时间戳，再检查队列里是否少于 `limit` 个。这种做法也叫 rolling window。

它严格执行规则：任意一段长度为 `windowSizeMs` 的窗口，不管从哪里开始，放行的请求都不会超过 `limit` 个。代价是内存。每个 key 最多保存 `limit` 个时间戳，所以“每小时 10,000 次”的规则，可能要为一个用户保存 10,000 个数字。

**滑动窗口计数器**（sliding window counter）是一种更省内存的近似做法。它只保存两个计数，一个属于上一个对齐窗口，一个属于当前窗口，再按滑动窗口还覆盖上一个窗口的比例给前者加权。假设限额是 100，上一个窗口有 80 个请求，当前窗口目前有 30 个，并且当前窗口已经过去 25%。估算值是 `80 * 0.75 + 30 = 90`，所以请求通过。这个估算假设上一个窗口里的请求是均匀分布的，所以结果可能略高或略低。

### 令牌桶

桶里最多有 `capacity` 个令牌，每秒增加 `refillRatePerSecond` 个。每个请求取走一个令牌。如果剩下的令牌不足一个，请求就被拒绝。

客户端空闲时会攒下令牌，之后可以短时间突发，一次最多发 `capacity` 个请求。把时间拉长来看，平均速率不会超过补充速率。真实的 API 客户端就是这样：先是一段时间没有请求，然后打开一个页面，一次发出十个调用。

这里不需要后台定时器。限流器只保存上次的令牌数和保存时间。下一个请求到来时，再计算这段时间里应该增加多少令牌。这叫作**惰性补充**（lazy refill）。

### 漏桶

把刚才的画面反过来。每个放行的请求往桶里加一份 `water`，水按固定速率漏出。如果再加一份就会溢出，请求就被拒绝。

它的目标是平滑输出。放行的请求在队列里等待，由一个 worker 按漏出速率逐个取走。下游服务永远看不到突发流量。代价由客户端承担：突发的请求要排队，桶满之后就会被拒绝。

有一个细节经常让候选人意外。计数版只保存 `water`，没有队列。如果容量和速率都相同，它和**令牌桶的判断完全一样**，因为 `water` 始终等于 `capacity - tokens`。如果代码随后立刻转发每个放行的请求，突发流量还是会打到下游。平滑的效果来自队列和匀速处理的 worker。

### 同样的流量经过四种算法

七个请求分别在 700、800、900、1000、1100、1200 和 1700 ms 到达。两种窗口算法每 1000 ms 允许 3 个请求。两种桶的容量是 3，速率是每秒 3 个。每个单元格里的数字，是算法做判断时看到的值。

<div class="table-scroll" role="region" aria-label="七个请求经过四种算法" tabindex="0">

| 请求 | 固定窗口：计数 | 滑动日志：计数 | 令牌桶：令牌数 | 漏桶：水量 |
| --- | --- | --- | --- | --- |
| 700 ms | 0，放行 | 0，放行 | 3.0，放行 | 0.0，放行 |
| 800 ms | 1，放行 | 1，放行 | 2.3，放行 | 0.7，放行 |
| 900 ms | 2，放行 | 2，放行 | 1.6，放行 | 1.4，放行 |
| 1000 ms | 0，放行 | 3，拒绝 | 0.9，拒绝 | 2.1，拒绝 |
| 1100 ms | 1，放行 | 3，拒绝 | 1.2，放行 | 1.8，放行 |
| 1200 ms | 2，放行 | 3，拒绝 | 0.5，拒绝 | 2.5，拒绝 |
| 1700 ms | 3，拒绝 | 2，放行 | 2.0，放行 | 1.0，放行 |

</div>

固定窗口在 500 ms 内放过了六个请求，是限额的两倍。随后半秒没有任何请求，它却拒绝了 1700 ms 的那个。滑动窗口日志在任何一秒内都不超过三个。令牌桶先放行前三个，之后令牌恢复多少就放行多少。

<figure>
  <a href="/images/coding/rate-limiter-algorithms/four-algorithms-zh.svg" title="查看大图"><img src="/images/coding/rate-limiter-algorithms/four-algorithms-zh.svg" width="640" height="930" loading="lazy" decoding="async" alt="四条时间线，请求都在 700、800、900、1000、1100、1200 和 1700 ms 到达。固定窗口：前六个放行，1000 ms 边界两侧各三个，1700 被拒绝。滑动窗口日志：700、800、900 放行，接下来三个被拒绝，1700 放行。令牌桶：700、800、900、1100 和 1700 放行，令牌余量在每次放行时下降，随时间回升。漏桶：放行的是同样五个请求，但它们匀速流出，时间是 700、1033、1367、1700 和 2033 ms。" /></a>
  <figcaption>图 1. 同样的七个请求经过每种算法。两种桶放行的请求相同，但漏桶的队列会匀速放出它们。</figcaption>
</figure>

### 怎么选

<div class="table-scroll" role="region" aria-label="四种算法对比" tabindex="0">

| 算法 | 单次时间 | 每个 key 的空间 | 优点 | 缺点 | 适合 |
| --- | --- | --- | --- | --- | --- |
| 固定窗口 | `O(1)` | `O(1)` | 代码最短 | 边界附近最多放过 `2 * limit` | 快速上线的第一版 |
| 滑动窗口日志 | 均摊 `O(1)`，最坏 `O(L)` | `O(L)` | 在任意窗口内都精确 | 要保存每个放行的时间戳 | 配额较小的严格限流 |
| 令牌桶 | `O(1)` | `O(1)` | 突发可控，平均速率受限 | 有两个参数要调，不是严格的窗口限制 | 大多数对外 API |
| 漏桶 | `O(1)` | 计数部分 `O(1)`，另加队列 | 输出平稳 | 突发请求要等待或被拒绝 | 保护处理较慢的服务 |

</div>

表中的 `L` 就是 `limit`。面试时可以记住这个简短版本：

- **任意**窗口内都严格不超过 N 次：**滑动窗口日志**。
- 允许短时突发，但要控制平均速率：**令牌桶**。
- 下游需要平稳的流量：带队列的**漏桶**。
- 今天就要一个简单版本：**固定窗口**。

如果面试官没有说明规则，就选令牌桶，并说出理由：时间和内存都是常数，而且能容纳正常的突发流量。

要准备好回答一个质疑：“令牌桶也能保证每秒最多 100 次吗？”严格来说不能。在任意一段 `T` 毫秒的时间里，它最多放行 `capacity + refillRatePerSecond * T / 1000` 个请求。如果容量是 100，速率是每秒 100 个，最忙的一秒大约能放行 200 个：满桶的 100 个，加上这一秒内补充的 100 个。如果这个数字太大，可以减小容量，或者改用滑动窗口日志。

## 最优算法：惰性补充的令牌桶

每个 key 保存两个值，`tokens` 和 `lastRefillTimeMs`。一次 `allow` 调用做三件事：

1. **找到桶。** 新的 key 会得到一个在 `nowMs` 创建的满桶。
2. **补充令牌。** 计算 `elapsedMs = nowMs - lastRefillTimeMs`。增加 `elapsedMs * refillRatePerSecond / 1000` 个令牌，但不超过 `capacity`。
3. **做出判断。** 如果至少有一个令牌，就取走一个，保存新的值，返回 `true`。否则返回 `false`。

### 逐步走查一个例子

设 `capacity = 3`，每秒补充 1 个令牌。“可用令牌”是补充之后、判断之前的令牌数。

<div class="table-scroll" role="region" aria-label="每个请求对应的令牌桶状态" tabindex="0">

| `nowMs` | `elapsedMs` | 可用令牌 | 判断 | 保存的 `tokens` | 保存的 `lastRefillTimeMs` |
| --- | --- | --- | --- | --- | --- |
| 0 | 新 key | 3.0 | 放行 | 2.0 | 0 |
| 0 | 0 | 2.0 | 放行 | 1.0 | 0 |
| 0 | 0 | 1.0 | 放行 | 0.0 | 0 |
| 0 | 0 | 0.0 | 拒绝 | 0.0 | 0 |
| 500 | 500 | 0.5 | 拒绝 | 0.0 | 0 |
| 1000 | 1000 | 1.0 | 放行 | 0.0 | 1000 |
| 2500 | 1500 | 1.5 | 放行 | 0.5 | 2500 |
| 2600 | 100 | 0.6 | 拒绝 | 0.5 | 2500 |
| 10000 | 7500 | 3.0 | 放行 | 2.0 | 10000 |

</div>

最后一行算出来是 `0.5 + 7.5 = 8.0` 个令牌，上限把它压回 3。正是这个上限，让长时间空闲之后的突发也不会超过 `capacity`。

### 为什么被拒绝的请求不保存任何东西

看 500 ms 那一行。请求被拒绝，保存的值没有变化。下一个请求仍然从 0 开始计算经过的时间。

很多解法每次调用都会保存补充后的令牌数。这看起来没有问题，却会累积微小的舍入误差。如果客户端每 100 ms 请求一次，代码就会把 0.1 累加十次，而浮点运算的结果是 `0.9999999999999999`。于是，虽然已经过了整整一秒，1000 ms 的请求仍然会被拒绝。只在取走令牌时保存，就能避开这种常见情况，还少了一次写入。

## 边界情况与特殊输入

题目有几种情况没有写明。先说清楚你假设的是哪一种，再说明换一种选择会改变什么。

**时钟回拨。** NTP 可能会校正系统时钟，两个线程带来的时间戳也可能顺序颠倒。**情况 A（默认）：** 如果 `nowMs` 早于 `lastRefillTimeMs`，就把经过的时间当作 `0`。不扣除已有的令牌，`lastRefillTimeMs` 也不回退。如果它回退，同一段时间就会被补充两次。**情况 B：** 如果只在单个进程内使用，可以改用单调时钟来避免这个问题，Java 用 `System.nanoTime()`，Python 用 `time.monotonic()`，再换算成毫秒。这种时钟不会倒退，但它的值在另一台服务器上没有意义。

**配置为零或负数。** **情况 A（默认）：** 如果 `capacity`、`refillRatePerSecond`、`limit` 或 `windowSizeMs` 不是正数，构造函数就抛出 `IllegalArgumentException` 或 `ValueError`。这样，错误的配置在启动时就会暴露，不会等到流量进来。**情况 B：** 有些产品用配额 0 表示“封禁这个客户端”。这时允许 `capacity = 0`，并对每个请求返回 `false`。补充逻辑不用改，因为可用令牌数永远到不了 1。

**新 key 的第一个请求。** **情况 A（默认）：** 桶一开始是满的，所以新客户端可以立刻用完全部突发额度。**情况 B：** 如果重启之后可能有成千上万个新客户端同时涌入，就让桶从空桶或半桶开始。增加一个构造参数 `initialTokens`，在唯一创建桶的地方使用它。

**key 的数量非常多。** **情况 A（默认）：** map 为见过的每个 key 保留一个很小的桶。如果用户群体是已知的，这样就够了。**情况 B：** 如果用 IP 地址作为 key，map 会无限增长，所以要用过期时间（TTL）或最近最少使用（LRU）策略移除空闲的桶。一个桶空闲满 `capacity / refillRatePerSecond` 秒之后就会重新变满，与新建的桶完全一样。只要 TTL 不短于这个时间，移除桶就不会改变任何判断结果。

**有些请求的开销更大。** **情况 A（默认）：** 每个请求取走一个令牌。**情况 B：** 批量调用或开销很大的报表取走 `cost` 个令牌。增加参数 `cost`，用 `available < cost` 判断，再减去 `cost`。有两种输入需要检查：`cost` 不是正数，以及 `cost` 大于 `capacity`。后一种不管客户端等多久都不可能通过。

**多个线程同时调用 `allow`。** 如果没有锁，两个线程可能都读到最后一个令牌，然后都通过。**情况 A（默认）：** 每个桶有自己的锁，所以同一个 key 的请求依次执行，不同的 key 互不阻塞。**情况 B：** 在 Java 里，可以把整个更新放进 `ConcurrentHashMap.compute(key, ...)`，它对这个 key 是原子执行的。如果要移除空闲的桶，这是更好的选择，因为移除和更新都经过同一个 map 操作。在 Python 里，可以使用一个固定大小的锁数组，按 key 的哈希值选锁，让同一把锁同时保护 map 条目和桶。

被拒绝的客户端还想知道什么时候可以重试。需要等待的时间是 `(1 - available) * 1000 / refillRatePerSecond` 毫秒，向上取整。HTTP API 会返回状态码 429，并带上 `Retry-After` 响应头，它的单位通常是秒。

## Java 解法

保存为 `TokenBucketTest.java`，用 Java 8 或更高版本运行 `javac TokenBucketTest.java && java TokenBucketTest`。限流器类只有构造函数和一个方法 `allow`。辅助方法 `replay` 属于测试代码。

```java
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

class BucketState {
    double tokens;
    long lastRefillTimeMs;

    BucketState(double tokens, long lastRefillTimeMs) {
        this.tokens = tokens;
        this.lastRefillTimeMs = lastRefillTimeMs;
    }
}

class TokenBucketRateLimiter {
    private static final double MS_PER_SECOND = 1000.0;

    private final int capacity;
    private final double refillRatePerSecond;
    private final Map<String, BucketState> buckets = new ConcurrentHashMap<>();

    TokenBucketRateLimiter(int capacity, double refillRatePerSecond) {
        if (capacity <= 0 || refillRatePerSecond <= 0 || !Double.isFinite(refillRatePerSecond)) {
            throw new IllegalArgumentException("capacity and refill rate must be positive and finite");
        }
        this.capacity = capacity;
        this.refillRatePerSecond = refillRatePerSecond;
    }

    // Returns true and takes one token if the request for this key may pass at nowMs.
    boolean allow(String key, long nowMs) {
        // --- Look up or initialize bucket state for this key ---
        BucketState bucket = buckets.computeIfAbsent(key, unused -> new BucketState(capacity, nowMs));

        synchronized (bucket) { // One lock per key, so different keys do not wait for each other
            // --- Lazily refill tokens based on elapsed time ---
            long elapsedMs = Math.max(0, nowMs - bucket.lastRefillTimeMs); // 0 if the clock went back
            double refilled = elapsedMs * refillRatePerSecond / MS_PER_SECOND;
            double available = Math.min(capacity, bucket.tokens + refilled);

            // --- Consume token if available and update state ---
            if (available < 1) {
                return false; // Nothing is saved, so the next call measures from the same start time
            }
            bucket.tokens = available - 1;
            bucket.lastRefillTimeMs = Math.max(bucket.lastRefillTimeMs, nowMs);
            return true;
        }
    }
}

public class TokenBucketTest {
    // Sends one request per timestamp and lists each decision.
    static String replay(TokenBucketRateLimiter limiter, String key, long... timesMs) {
        List<String> decisions = new ArrayList<>();
        for (long nowMs : timesMs) {
            decisions.add(nowMs + (limiter.allow(key, nowMs) ? " ALLOW" : " REJECT"));
        }
        return "[" + String.join(", ", decisions) + "]";
    }

    public static void main(String[] args) {
        // Test 1: A new bucket is full. It allows a burst of 3, then rejects the 4th request.
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(3, 1.0);
        System.out.println("Test 1: " + replay(limiter, "user-a", 0, 0, 0, 0));

        // Test 2: Half a token is not enough. A full token after 1000 ms allows one request.
        System.out.println("Test 2: " + replay(limiter, "user-a", 500, 1000, 1000));
        // Polling every 100 ms must not lose the token to floating-point rounding.
        TokenBucketRateLimiter polled = new TokenBucketRateLimiter(1, 1.0);
        System.out.println("Test 2: polled: "
                + replay(polled, "user-a", 0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000));

        // Test 3: After almost an hour without requests, the bucket holds 3 tokens, not thousands.
        System.out.println("Test 3: " + replay(limiter, "user-a", 3600000, 3600000, 3600000, 3600000));

        // Test 4: Each key has its own bucket. user-a is empty, and user-b can still pass.
        System.out.println("Test 4: user-a: " + replay(limiter, "user-a", 3600000));
        System.out.println("Test 4: user-b: " + replay(limiter, "user-b", 3600000));

        // Test 5: The clock jumps back from 10000 to 4000. No token is lost, and none is added twice.
        TokenBucketRateLimiter regressed = new TokenBucketRateLimiter(2, 1.0);
        System.out.println("Test 5: " + replay(regressed, "user-a", 10000, 4000, 4000, 10500, 11000, 11000));

        // Test 6: Other settings: 2.5 tokens per second, one token every 2 seconds, and 100 per second.
        TokenBucketRateLimiter fractional = new TokenBucketRateLimiter(5, 2.5);
        System.out.println("Test 6: 2.5/s: " + replay(fractional, "user-a", 0, 0, 0, 0, 0, 0, 399, 400));
        TokenBucketRateLimiter slow = new TokenBucketRateLimiter(1, 0.5);
        System.out.println("Test 6: 0.5/s: " + replay(slow, "user-a", 0, 1999, 2000));
        TokenBucketRateLimiter large = new TokenBucketRateLimiter(100, 100.0);
        int allowed = 0;
        for (int i = 0; i < 150; i++) {
            if (large.allow("user-a", 0)) {
                allowed++;
            }
        }
        System.out.println("Test 6: 100/s: allowed " + allowed + " of 150 requests at 0 ms");

        // Test 7: The constructor rejects a capacity or refill rate that is not positive.
        double[][] invalidConfigs = {{0, 1.0}, {-5, 1.0}, {3, 0.0}, {3, -1.0}};
        for (double[] config : invalidConfigs) {
            try {
                new TokenBucketRateLimiter((int) config[0], config[1]);
                System.out.println("Test 7: no error");
            } catch (IllegalArgumentException e) {
                System.out.println("Test 7: capacity=" + (int) config[0] + ", rate=" + config[1] + ": " + e.getMessage());
            }
        }
    }
}
```

`computeIfAbsent` 保证两个线程带着同一个新 key 到来时，得到的是同一个桶。随后的 `synchronized` 代码块让补充和扣减合成一步。

## Python 解法

保存为 `token_bucket.py`，用 Python 3.9 或更高版本运行 `python3 token_bucket.py`。

```python
import math
import threading


class BucketState:
    def __init__(self, tokens: float, last_refill_time_ms: int):
        self.tokens = tokens
        self.last_refill_time_ms = last_refill_time_ms
        self.lock = threading.Lock()


class TokenBucketRateLimiter:
    MS_PER_SECOND = 1000.0

    def __init__(self, capacity: int, refill_rate_per_second: float):
        if capacity <= 0 or refill_rate_per_second <= 0 or not math.isfinite(refill_rate_per_second):
            raise ValueError("capacity and refill rate must be positive and finite")
        self.capacity = capacity
        self.refill_rate_per_second = refill_rate_per_second
        self.buckets: dict[str, BucketState] = {}

    def allow(self, key: str, now_ms: int) -> bool:
        """Return True and take one token if the request for this key may pass at now_ms."""
        # --- Look up or initialize bucket state for this key ---
        bucket = self.buckets.get(key)
        if bucket is None:
            # setdefault is atomic in CPython, so racing threads still share one bucket.
            bucket = self.buckets.setdefault(key, BucketState(self.capacity, now_ms))

        with bucket.lock:  # One lock per key, so different keys do not wait for each other
            # --- Lazily refill tokens based on elapsed time ---
            elapsed_ms = max(0, now_ms - bucket.last_refill_time_ms)  # 0 if the clock went back
            refilled = elapsed_ms * self.refill_rate_per_second / self.MS_PER_SECOND
            available = min(self.capacity, bucket.tokens + refilled)

            # --- Consume token if available and update state ---
            if available < 1:
                return False  # Nothing is saved, so the next call measures from the same start time
            bucket.tokens = available - 1
            bucket.last_refill_time_ms = max(bucket.last_refill_time_ms, now_ms)
            return True


def replay(limiter: TokenBucketRateLimiter, key: str, *times_ms: int) -> str:
    """Send one request per timestamp and list each decision."""
    decisions = [f"{now_ms} {'ALLOW' if limiter.allow(key, now_ms) else 'REJECT'}" for now_ms in times_ms]
    return "[" + ", ".join(decisions) + "]"


if __name__ == "__main__":
    # Test 1: A new bucket is full. It allows a burst of 3, then rejects the 4th request.
    limiter = TokenBucketRateLimiter(3, 1.0)
    print("Test 1:", replay(limiter, "user-a", 0, 0, 0, 0))

    # Test 2: Half a token is not enough. A full token after 1000 ms allows one request.
    print("Test 2:", replay(limiter, "user-a", 500, 1000, 1000))
    # Polling every 100 ms must not lose the token to floating-point rounding.
    polled = TokenBucketRateLimiter(1, 1.0)
    print("Test 2: polled:", replay(polled, "user-a", *range(0, 1001, 100)))

    # Test 3: After almost an hour without requests, the bucket holds 3 tokens, not thousands.
    print("Test 3:", replay(limiter, "user-a", 3600000, 3600000, 3600000, 3600000))

    # Test 4: Each key has its own bucket. user-a is empty, and user-b can still pass.
    print("Test 4: user-a:", replay(limiter, "user-a", 3600000))
    print("Test 4: user-b:", replay(limiter, "user-b", 3600000))

    # Test 5: The clock jumps back from 10000 to 4000. No token is lost, and none is added twice.
    regressed = TokenBucketRateLimiter(2, 1.0)
    print("Test 5:", replay(regressed, "user-a", 10000, 4000, 4000, 10500, 11000, 11000))

    # Test 6: Other settings: 2.5 tokens per second, one token every 2 seconds, and 100 per second.
    fractional = TokenBucketRateLimiter(5, 2.5)
    print("Test 6: 2.5/s:", replay(fractional, "user-a", 0, 0, 0, 0, 0, 0, 399, 400))
    slow = TokenBucketRateLimiter(1, 0.5)
    print("Test 6: 0.5/s:", replay(slow, "user-a", 0, 1999, 2000))
    large = TokenBucketRateLimiter(100, 100.0)
    allowed = sum(large.allow("user-a", 0) for _ in range(150))
    print(f"Test 6: 100/s: allowed {allowed} of 150 requests at 0 ms")

    # Test 7: The constructor rejects a capacity or refill rate that is not positive.
    for capacity, rate in [(0, 1.0), (-5, 1.0), (3, 0.0), (3, -1.0)]:
        try:
            TokenBucketRateLimiter(capacity, rate)
            print("Test 7: no error")
        except ValueError as error:
            print(f"Test 7: capacity={capacity}, rate={rate}: {error}")
```

全局解释器锁（GIL）不能代替桶里的这把锁。在读取 `bucket.tokens` 和写回它之间，仍然可能发生线程切换。

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

```text
Test 1: [0 ALLOW, 0 ALLOW, 0 ALLOW, 0 REJECT]
Test 2: [500 REJECT, 1000 ALLOW, 1000 REJECT]
Test 2: polled: [0 ALLOW, 100 REJECT, 200 REJECT, 300 REJECT, 400 REJECT, 500 REJECT, 600 REJECT, 700 REJECT, 800 REJECT, 900 REJECT, 1000 ALLOW]
Test 3: [3600000 ALLOW, 3600000 ALLOW, 3600000 ALLOW, 3600000 REJECT]
Test 4: user-a: [3600000 REJECT]
Test 4: user-b: [3600000 ALLOW]
Test 5: [10000 ALLOW, 4000 ALLOW, 4000 REJECT, 10500 REJECT, 11000 ALLOW, 11000 REJECT]
Test 6: 2.5/s: [0 ALLOW, 0 ALLOW, 0 ALLOW, 0 ALLOW, 0 ALLOW, 0 REJECT, 399 REJECT, 400 ALLOW]
Test 6: 0.5/s: [0 ALLOW, 1999 REJECT, 2000 ALLOW]
Test 6: 100/s: allowed 100 of 150 requests at 0 ms
Test 7: capacity=0, rate=1.0: capacity and refill rate must be positive and finite
Test 7: capacity=-5, rate=1.0: capacity and refill rate must be positive and finite
Test 7: capacity=3, rate=0.0: capacity and refill rate must be positive and finite
Test 7: capacity=3, rate=-1.0: capacity and refill rate must be positive and finite
```

- 测试 1 用完 3 个突发额度，第四个请求被拒绝。
- 测试 2 接着使用这个空桶。半个令牌被拒绝，一个完整的令牌可以通过。轮询的那个限流器说明，每隔 100 ms 调用一次，连续十次之后，1000 ms 时的令牌没有丢失。
- 测试 3 等待将近一小时，仍然只能通过 3 个请求。
- 测试 4 在同一时刻用两个 key 各发一个请求。`user-a` 的空桶不影响 `user-b`。
- 测试 5 把时钟从 10000 拨回 4000。第二个令牌还在，可以使用。到 10500 时，从 10000 算起只恢复了半个令牌，所以请求被拒绝。如果限流器把保存的时间退回到 4000，就会错误地放行它。
- 测试 6 运行另外三种配置，其中包括题目里的每秒 100 次。
- 测试 7 覆盖四种无效配置。

Python 版本还与一个用分数计算的精确版本做了对比，共 20,000 组随机请求序列。其中 29 组的判断结果不同。每一组的第一个差异都来自同一种请求：精确值恰好是 1，浮点值比 1 小一点点，所以这个请求要再多等一毫秒。如果这一点很重要，就改用整数计数，例如以千分之一个令牌为单位，每毫秒增加一个整数。另外还做了一项测试，用 16 个线程共享两个容量为 500 的桶，Java 和 Python 版本都恰好放行了 1000 个请求。

## 严格版本：滑动窗口日志

如果面试官说“任意一秒内绝对不能超过 N 次”，就换算法，结构保持不变：每个 key 一个状态对象，每个 key 一把锁，一个 `allow` 方法。这时的状态是一个队列，里面是已放行请求的时间戳。

保存为 `SlidingWindowTest.java`：

```java
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

class SlidingWindowRateLimiter {
    private final int limit;
    private final long windowSizeMs;
    private final Map<String, Deque<Long>> logs = new ConcurrentHashMap<>();

    SlidingWindowRateLimiter(int limit, long windowSizeMs) {
        if (limit <= 0 || windowSizeMs <= 0) {
            throw new IllegalArgumentException("limit and window size must be positive");
        }
        this.limit = limit;
        this.windowSizeMs = windowSizeMs;
    }

    // Returns true and records the request if fewer than limit requests passed in the last window.
    boolean allow(String key, long nowMs) {
        // --- Look up or create the log of accepted timestamps for this key ---
        Deque<Long> log = logs.computeIfAbsent(key, unused -> new ArrayDeque<>());

        synchronized (log) {
            // --- Drop timestamps that have left the window ---
            long timeMs = log.isEmpty() ? nowMs : Math.max(nowMs, log.peekLast()); // Never go back
            while (!log.isEmpty() && timeMs - log.peekFirst() >= windowSizeMs) {
                log.pollFirst();
            }

            // --- Record the request if the window still has room ---
            if (log.size() >= limit) {
                return false;
            }
            log.addLast(timeMs);
            return true;
        }
    }
}

public class SlidingWindowTest {
    // Sends one request per timestamp and lists each decision.
    static String replay(SlidingWindowRateLimiter limiter, String key, long... timesMs) {
        List<String> decisions = new ArrayList<>();
        for (long nowMs : timesMs) {
            decisions.add(nowMs + (limiter.allow(key, nowMs) ? " ALLOW" : " REJECT"));
        }
        return "[" + String.join(", ", decisions) + "]";
    }

    public static void main(String[] args) {
        // Test 1: Crossing the 1000 ms boundary gives no extra quota. A slot opens at 700 + 1000.
        SlidingWindowRateLimiter limiter = new SlidingWindowRateLimiter(3, 1000);
        System.out.println("Test 1: " + replay(limiter, "user-a", 700, 800, 900, 1000, 1100, 1200, 1699, 1700));

        // Test 2: Another key has its own log.
        System.out.println("Test 2: " + replay(limiter, "user-b", 1700));

        // Test 3: Another limit and window size, with a clock that jumps back to 200.
        SlidingWindowRateLimiter other = new SlidingWindowRateLimiter(2, 250);
        System.out.println("Test 3: " + replay(other, "user-a", 500, 200, 600, 749, 750));

        // Test 4: The constructor rejects a limit or window size that is not positive.
        int[][] invalidConfigs = {{0, 1000}, {3, 0}};
        for (int[] config : invalidConfigs) {
            try {
                new SlidingWindowRateLimiter(config[0], config[1]);
                System.out.println("Test 4: no error");
            } catch (IllegalArgumentException e) {
                System.out.println("Test 4: limit=" + config[0] + ", window=" + config[1] + ": " + e.getMessage());
            }
        }
    }
}
```

同样的限流器用 Python 实现，保存为 `sliding_window.py`：

```python
import threading
from collections import deque


class RequestLog:
    def __init__(self):
        self.times_ms: deque[int] = deque()
        self.lock = threading.Lock()


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_size_ms: int):
        if limit <= 0 or window_size_ms <= 0:
            raise ValueError("limit and window size must be positive")
        self.limit = limit
        self.window_size_ms = window_size_ms
        self.logs: dict[str, RequestLog] = {}

    def allow(self, key: str, now_ms: int) -> bool:
        """Return True and record the request if fewer than limit requests passed in the last window."""
        # --- Look up or create the log of accepted timestamps for this key ---
        log = self.logs.get(key)
        if log is None:
            log = self.logs.setdefault(key, RequestLog())

        with log.lock:
            # --- Drop timestamps that have left the window ---
            times = log.times_ms
            time_ms = max(now_ms, times[-1]) if times else now_ms  # Never go back
            while times and time_ms - times[0] >= self.window_size_ms:
                times.popleft()

            # --- Record the request if the window still has room ---
            if len(times) >= self.limit:
                return False
            times.append(time_ms)
            return True


def replay(limiter: SlidingWindowRateLimiter, key: str, *times_ms: int) -> str:
    """Send one request per timestamp and list each decision."""
    decisions = [f"{now_ms} {'ALLOW' if limiter.allow(key, now_ms) else 'REJECT'}" for now_ms in times_ms]
    return "[" + ", ".join(decisions) + "]"


if __name__ == "__main__":
    # Test 1: Crossing the 1000 ms boundary gives no extra quota. A slot opens at 700 + 1000.
    limiter = SlidingWindowRateLimiter(3, 1000)
    print("Test 1:", replay(limiter, "user-a", 700, 800, 900, 1000, 1100, 1200, 1699, 1700))

    # Test 2: Another key has its own log.
    print("Test 2:", replay(limiter, "user-b", 1700))

    # Test 3: Another limit and window size, with a clock that jumps back to 200.
    other = SlidingWindowRateLimiter(2, 250)
    print("Test 3:", replay(other, "user-a", 500, 200, 600, 749, 750))

    # Test 4: The constructor rejects a limit or window size that is not positive.
    for limit, window in [(0, 1000), (3, 0)]:
        try:
            SlidingWindowRateLimiter(limit, window)
            print("Test 4: no error")
        except ValueError as error:
            print(f"Test 4: limit={limit}, window={window}: {error}")
```

两个程序都输出：

```text
Test 1: [700 ALLOW, 800 ALLOW, 900 ALLOW, 1000 REJECT, 1100 REJECT, 1200 REJECT, 1699 REJECT, 1700 ALLOW]
Test 2: [1700 ALLOW]
Test 3: [500 ALLOW, 200 ALLOW, 600 REJECT, 749 REJECT, 750 ALLOW]
Test 4: limit=0, window=1000: limit and window size must be positive
Test 4: limit=3, window=0: limit and window size must be positive
```

测试 1 就是图 1 里的边界例子。1699 ms 的请求仍然被拒绝，因为 700 ms 的那个请求才过去 999 ms。到 1700 ms，它移出窗口，空出一个名额。在测试 3 里，时间为 200 的请求按 500 记录，所以队列始终有序。被拒绝的请求不会记录，所以客户端不停重试也不会延长自己的等待时间。Python 版本还与暴力检查做了对比，后者每次调用都重新统计所有已放行的请求，20,000 组随机序列的结果全部一致。两个版本也都通过了上面的多线程测试。

## 时间和空间复杂度

先定义三个变量：

- `K` 是活跃 key 的数量。
- `L` 就是 `limit`，即一个窗口内最多放行的请求数。
- `N` 是请求总数。

**令牌桶的时间：每次调用 `O(1)`**，所有请求合计 `O(N)`。一次调用只查一次哈希表，平均是常数时间，然后做固定次数的算术运算。它不会回看以前的请求，也没有后台定时器。空闲时间的长短也没有影响，因为不管是一小时还是一毫秒，都只需要一次乘法。

**令牌桶的空间：`O(K)`。** 每个活跃的 key 保存两个数字和一把锁，也就是每个 key `O(1)`。`capacity` 和流量大小都不会改变这一点。

其他算法的复杂度如下，供对比：

- **固定窗口：** 时间 `O(1)`，空间 `O(K)`。每个 key 有一个计数器和一个窗口编号。
- **漏桶（计数版）：** 时间 `O(1)`，空间 `O(K)`。每个 key 保存水量和上次更新的时间。如果有实际的队列，还要加上排队请求占用的空间。
- **滑动窗口日志：** 空间 `O(K * L)`，因为每个 key 最多保存 `L` 个时间戳。如果整个窗口的时间戳同时过期，单次调用可能需要 `O(L)` 时间。均摊时间是 `O(1)`，因为每个时间戳只加入一次，最多移除一次。全部 `N` 次调用加起来，最多移除 `N` 个时间戳。

## 追问：多台服务器

上面的代码把状态放在本地内存里。现在，在负载均衡器后面放十台服务器，并使用 round-robin 轮询。同一个用户的请求会分散到这十台机器上，每台只能看到其中的十分之一。每台服务器都按完整的配额放行，所以加起来最多可能放过十倍的限额。

有两种直接的解决办法：把每个 key 固定发给一台服务器，或者把状态放在一个共享的地方。

### 本地内存加一致性哈希

把限流的 key（例如 `userId`）哈希到一致性哈希环上，再把请求发给负责这段环的服务器。同一个用户的所有请求都到达同一台服务器，它的本地桶能看到这个用户的全部流量，计数就是正确的。

三个优点：

- **快。** 判断只需要访问内存，不用通过网络访问共享存储。
- **容易扩容。** 从 `n` 台增加到 `n + 1` 台时，只需要迁移大约 `1 / (n + 1)` 的 key。如果用普通的 `hash(key) % n`，几乎所有 key 都要迁移。
- **成本低。** 不需要维护共享存储，服务器之间也不用同步计数。

有四个问题，最好在面试官问之前主动说出来：

- **扩缩容会迁移一部分 key。** 迁移后的 key 在新服务器上会得到一个新的满桶，所以这个客户端可以多突发一次。很多产品可以接受。如果不能接受，就在迁移时复制状态，或者使用共享存储。
- **节点宕机会丢失计数。** 服务器停止后，本地内存里的数据就没有了，它负责的 key 会在别的机器上从满桶重新开始。短时间内，限流会偏松。
- **热点 key 始终集中在一台服务器上。** 一致性哈希分散的是 key，不是请求。一个特别大的客户，或者一个发起攻击的 IP 地址，就可能压垮它所在的服务器。可以在更靠前的边缘节点拦截恶意流量，给大客户分配专用服务器，或者把这个 key 拆成 `p` 份，每份分到 `1 / p` 的配额。
- **路由层必须使用同一个 key。** 只有限流器自己知道怎么哈希是没有用的。网关、sidecar 或 service mesh 的路由 key，必须与限流器计数用的 key 相同，例如请求头里的用户 ID。如果网关按 IP 地址哈希，而限流器按用户计数，结果又会不准。

### 集中式 Redis

如果把桶存放在 Redis 里，所有服务器都可以保持无状态。任何一台都能处理任何请求，API 服务器扩缩容也不会重置桶。

更新必须是原子的。如果服务器用一条命令读取令牌数，再用另一条命令写回，两台服务器就可能都读到最后一个令牌。应该把补充、判断和写入放进一个 Lua 脚本，Redis 执行脚本时不会被其他命令打断。时间使用 Redis 的时间，不用各台服务器自己的时钟，并给每个 key 设置过期时间，让空闲的桶自动消失。

代价是每个请求都多一次网络往返，还要对存储做分片并保证可用性。热点 key 仍然是个问题，因为一个 key 只会落在一个分片上。还要事先决定 Redis 不可用时怎么办：**fail open** 放行请求，优先保证可用性。**fail closed** 拒绝请求，优先保护限流器后面的服务。

### 生产环境里的两层限流

很多系统会把两者结合起来。网关用本地内存做粗粒度限流，几乎不花成本就能挡住明显的洪峰。通过的请求可以再到 Redis 判断一次，但只针对需要精确限流的接口，例如登录、支付或付费配额。粗限额要设得比精确限额高，这样第一层就不会拒绝仍在配额之内的客户端。

<figure>
  <a href="/images/coding/rate-limiter-algorithms/scaling-out-zh.svg" title="查看大图"><img src="/images/coding/rate-limiter-algorithms/scaling-out-zh.svg" width="640" height="1000" loading="lazy" decoding="async" alt="多台服务器的三种方案。方案 1：网关把用户 ID 哈希到环上，环上有服务器 A、B、C，每台服务器把桶放在本地内存。风险是：新服务器接管部分 key 时会从满桶开始，宕机会丢失计数，热点 key 会压垮一台服务器，网关必须按同一个 key 哈希。方案 2：任何服务器都能处理任何请求，它们都在共享的 Redis 上执行同一个原子的 Lua 脚本。代价是一次网络往返，而且 Redis 需要分片并保证可用。方案 3：网关先做本地粗限流，普通接口直接进入业务服务，登录和支付等关键接口还要经过 Redis 精确限流。" /></a>
  <figcaption>图 2. 把每个 key 固定路由到一台服务器，把状态放在共享的 Redis，或者在精确的共享限流之前加一层本地粗限流。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="分布式方案对比" tabindex="0">

| | 本地内存加一致性哈希 | 集中式 Redis | 两层限流 |
| --- | --- | --- | --- |
| 增加的延迟 | 几乎没有 | 一次网络往返 | 只有关键接口多一次往返 |
| 准确度 | 服务器变动时是近似的 | 所有服务器共用一份计数 | 先粗后精，关键的地方精确 |
| 路由 | 必须按 key 路由 | 任何服务器都可以 | Redis 判断可以由任何服务器发起 |
| 主要风险 | 计数丢失和热点 key | Redis 的负载和可用性 | 要维护两套限额 |
| 适合 | 流量大，允许小误差 | 严格的配额 | 大多数大型 API |

</div>

面试时，三句话就能给出完整的回答：“如果计数器在本地内存里，我会用一致性哈希按限流的 key 路由，让同一个用户始终到达同一台服务器。这样很快，扩容时迁移的 key 也少，但它是近似的，因为宕机或迁移会重置一部分桶。在必须精确限流的地方，我会把桶放在 Redis 里，用原子脚本更新，通常前面还有一层网关的本地粗限流。”
