---
title: "GPU 额度管理：乱序发放与过期扣减"
description: "用按过期时间排序的最小堆回放带时间戳的额度事件，并在有界时间范围内缓存余额，附经验证的 Java 与 Python 实现。"
socialTitle: "GPU 额度：乱序发放与过期扣减"
socialDescription: "按过期时间优先回放乱序事件，并用懒重建缓存有界时间轴余额。"
lang: zh-CN
draft: false
---

## 题目

为 GPU 额度实现一个 `CreditSystem`。每笔额度发放（grant）都有唯一 ID、数额和有效时间区间 `[startTime, expirationTime)`：它在 `startTime` 生效，到 `expirationTime` 时不再可用。不同发放的有效区间可以重叠。

该类支持三个操作：

- `grantCredit(id, amount, startTime, expirationTime)` 记录一笔额度发放。
- `subtract(amount, timestamp)` 记录某一时刻的消耗。扣减必须按**最早过期优先（earliest-expiration-first）**的顺序消耗当前有效的额度。
- `getBalance(timestamp)` 按时间顺序回放当前已知的所有发放和消耗事件后，返回该时刻的可用余额。如果在该时刻或之前存在任意一笔消耗*在其自身时间戳上*无法被完全覆盖，则返回 `-1`。

发放和消耗可以按任意 API 调用顺序到达。查询可以在任意时刻发起，包括事件所在的时间戳。任意两笔**发放或消耗事件**不会有相同的时间戳，但查询不受此限制。按题目设定，额度数额和时间戳均位于 `[0, 1000]`。当一条迟到的历史事件到达后，同一查询的答案可能会改变。

左闭右开区间和历史失败规则都很关键。在时刻 40 过期的发放，在时刻 40 贡献的额度为 0。在时刻 20 才生效的发放，无法挽救时刻 10 发生的缺口，哪怕查询时刻是 50。

## 为什么实时维护余额不够

假设发放 A 在 `[0, 100)` 内提供 5 个额度，时刻 50 发生一笔 3 个额度的消耗。如果当前只知道这两条事件，这 3 个额度会从 A 扣除，时刻 70 剩余 2 个额度。接着，发放 B *在稍后的 API 调用中*到达，它的有效区间是 `[20, 60)`，额度为 3。按事件时间重新回放时，B 在时刻 50 成了最早过期的有效发放。于是这笔消耗改为扣减 B，A 在时刻 70 仍保留 5 个额度。

这就是为什么我们保存原始事件，而不是在调用 `subtract` 时永久扣减发放 A。新事件会让旧结果失效，查询需要基于当前已知的事件集合重新回放。

## 先做简单回放，再做有效优化

最直观的做法是每次查询都把已知事件排序，再用一个按过期时间排序的最小堆回放到目标时间戳。在每个时刻，先移除已过期的发放，再处理当前时刻的发放或消耗。这个做法是正确的，但如果没有新事件到达，重复查询会一遍遍重做排序和回放。

题目给定的时间戳范围很小且固定。设 `T` 为**允许的最大时间戳**，由构造函数传入；无参构造函数默认采用题目中的 `T = 1000`。用一个长度为 `T + 1` 的数组在每个时间槽最多保存一条事件，同时维护每个时间戳的余额缓存和一个 `dirty` 标记。新增事件只写一个槽位并把缓存标脏。下一次查询时一次性重建所有时刻的余额，之后的查询在下一条事件到达前都是 O(1)。这种做法适合本题的有界时间轴，并不是说在时间戳无界时也要分配十亿个槽位。

重建时，堆中每个条目保存 `(expirationTime, startTime, remainingAmount)`，过期最早的位于堆顶。`startTime` 只作为确定性的平局打破条件，题目并未规定过期时间相同时的先后顺序。原始发放 ID 单独保存在集合里用于校验唯一性，而每次回放都会创建新的可变堆条目。另用一个变量维护当前所有*有效*额度的总和。

对从 0 到 `T` 的每个时刻 `t`：

1. 弹出所有满足 `expirationTime <= t` 的发放，并把它们尚未用完的额度从总和中减去。
2. 如果 `t` 时刻有发放开始，就把它加入堆和总和。如果 `t` 时刻有消耗，先判断当前总和是否足够覆盖；如果不够，把从 `t` 到 `T` 的所有余额置为 `-1` 并立即结束。否则不断从堆顶扣减，直到该笔消耗全部付清。
3. 把当前总和记为 `t` 时刻的余额。因此，恰好在消耗时刻发起的查询会包含这笔消耗的影响。

由于事件时间戳互不相同，同一时刻不会同时出现发放和消耗，也就不需要约定同时间戳内的顺序。如果放宽这一约束，API 就必须明确规定二者的先后关系。

### 示例推演

发放 A 在 `[10, 60)` 提供 3 个额度，发放 B 在 `[20, 40)` 提供 2 个额度。时刻 30 消耗 1 个额度，时刻 50 消耗 3 个额度。

| 查询时刻 | 截至该时刻发生的变化 | 余额 |
| --- | --- | ---: |
| 10 | A 生效。 | 3 |
| 20 | B 生效。 | 5 |
| 30 | 从最早过期的 B 中扣除 1 个额度。 | 4 |
| 35 | 无变化。 | 4 |
| 40 | B 剩余的 1 个额度过期。 | 3 |
| 50 | 从 A 中扣除 3 个额度。 | 0 |

即使系统已经收到了时刻 30 和 50 的消耗调用，查询时刻 10 得到的余额仍然是 3：查询问的是历史快照，而不是当前 API 调用序列末尾的状态。

## Java 实现

下面的完整程序可以保存为 `Main.java`。`CreditSystem` 包含题目要求的三个操作和一个重建方法，两个嵌套内部类仅用于封装数据。参数校验在记录 ID **之前**执行，因此被拒绝的非法发放不会意外占掉这个 ID。

```java
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.PriorityQueue;
import java.util.Set;

class CreditSystem {
    private static final int PROBLEM_MAX_TIMESTAMP = 1000;

    private static final class Event {
        final boolean grant;
        final int amount;
        final int expirationTime;

        Event(boolean grant, int amount, int expirationTime) {
            this.grant = grant;
            this.amount = amount;
            this.expirationTime = expirationTime;
        }
    }

    private static final class ActiveGrant {
        final int expirationTime;
        final int startTime;
        int remaining;

        ActiveGrant(int expirationTime, int startTime, int remaining) {
            this.expirationTime = expirationTime;
            this.startTime = startTime;
            this.remaining = remaining;
        }
    }

    private final int maxTimestamp;
    private final Event[] events;
    private final int[] balances;
    private final Set<String> grantIds = new HashSet<>();
    private boolean dirty = true;

    public CreditSystem() {
        this(PROBLEM_MAX_TIMESTAMP);
    }

    public CreditSystem(int maxTimestamp) {
        if (maxTimestamp < 0) throw new IllegalArgumentException("Negative time limit");
        this.maxTimestamp = maxTimestamp;
        this.events = new Event[maxTimestamp + 1];
        this.balances = new int[maxTimestamp + 1];
    }

    public void grantCredit(String id, int amount, int startTime, int expirationTime) {
        if (id == null || id.isEmpty() || amount < 0 || startTime < 0
                || startTime >= expirationTime || expirationTime > maxTimestamp
                || grantIds.contains(id) || events[startTime] != null) {
            throw new IllegalArgumentException("Invalid or duplicate grant");
        }

        // Save the immutable event; replay will create a fresh mutable heap entry.
        events[startTime] = new Event(true, amount, expirationTime);
        grantIds.add(id);
        dirty = true;
    }

    public void subtract(int amount, int timestamp) {
        if (amount < 0 || timestamp < 0 || timestamp > maxTimestamp
                || events[timestamp] != null) {
            throw new IllegalArgumentException("Invalid or duplicate usage event");
        }

        events[timestamp] = new Event(false, amount, -1);
        dirty = true;
    }

    public int getBalance(int timestamp) {
        if (timestamp < 0 || timestamp > maxTimestamp) {
            throw new IllegalArgumentException("Timestamp out of range");
        }
        if (dirty) rebuild();
        return balances[timestamp];
    }

    private void rebuild() {
        PriorityQueue<ActiveGrant> active = new PriorityQueue<>(
                Comparator.comparingInt((ActiveGrant g) -> g.expirationTime)
                        .thenComparingInt(g -> g.startTime));
        int total = 0;

        for (int time = 0; time <= maxTimestamp; time++) {
            // Expiration is exclusive; discard only the unused part.
            while (!active.isEmpty() && active.peek().expirationTime <= time) {
                total -= active.poll().remaining;
            }

            Event event = events[time];
            if (event != null && event.grant && event.amount > 0) {
                active.add(new ActiveGrant(event.expirationTime, time, event.amount));
                total += event.amount;
            } else if (event != null && !event.grant) {
                // A historical deficit invalidates this and every later timestamp.
                if (event.amount > total) {
                    Arrays.fill(balances, time, maxTimestamp + 1, -1);
                    dirty = false;
                    return;
                }

                int needed = event.amount;
                while (needed > 0) {
                    ActiveGrant grant = active.peek();
                    int taken = Math.min(needed, grant.remaining);
                    grant.remaining -= taken;
                    total -= taken;
                    needed -= taken;
                    if (grant.remaining == 0) active.poll();
                }
            }

            balances[time] = total;
        }
        dirty = false;
    }
}

public class Main {
    public static void main(String[] args) {
        // Test 1: Original example, including the half-open expiration boundary.
        CreditSystem example = new CreditSystem();
        example.grantCredit("a", 3, 10, 60);
        System.out.println("initial t=10: " + example.getBalance(10)); // 3
        example.grantCredit("b", 2, 20, 40);
        example.subtract(1, 30);
        example.subtract(3, 50);
        for (int time : new int[]{10, 20, 30, 35, 40, 50}) {
            System.out.println("t=" + time + ": " + example.getBalance(time));
        } // 3, 5, 4, 4, 3, 0

        // Test 2: A late historical grant repairs an uncovered subtraction.
        CreditSystem repaired = new CreditSystem();
        repaired.subtract(2, 30);
        System.out.println("before repair: " + repaired.getBalance(30)); // -1
        repaired.grantCredit("late", 2, 10, 40);
        System.out.println("after repair: " + repaired.getBalance(30)); // 0

        // Test 3: A late, earlier-expiring grant changes the allocation.
        CreditSystem reallocated = new CreditSystem();
        reallocated.grantCredit("long", 5, 0, 100);
        reallocated.subtract(3, 50);
        System.out.println("before reallocation: " + reallocated.getBalance(70)); // 2
        reallocated.grantCredit("short", 3, 20, 60);
        System.out.println("after reallocation: " + reallocated.getBalance(70)); // 5

        // Test 4: The ending timestamp is excluded.
        CreditSystem boundary = new CreditSystem(20);
        boundary.grantCredit("edge", 3, 10, 20);
        System.out.println("t=19: " + boundary.getBalance(19)); // 3
        System.out.println("t=20: " + boundary.getBalance(20)); // 0

        // Test 5: A grant starting after an invalid subtraction cannot fix it.
        CreditSystem tooLate = new CreditSystem();
        tooLate.subtract(1, 10);
        tooLate.grantCredit("future", 2, 20, 100);
        System.out.println("future grant: " + tooLate.getBalance(50)); // -1
    }
}
```

## Python 实现

Python 版本沿用题目给出的方法名。堆条目用列表表示，这样原地修改时只会更新剩余额度，用于排序的两个字段保持不变。

```python
import heapq


class CreditSystem:
    PROBLEM_MAX_TIMESTAMP = 1000

    def __init__(self, max_timestamp=PROBLEM_MAX_TIMESTAMP):
        if max_timestamp < 0:
            raise ValueError("Negative time limit")
        self.max_timestamp = max_timestamp
        self.events = [None] * (max_timestamp + 1)
        self.balances = [0] * (max_timestamp + 1)
        self.grant_ids = set()
        self.dirty = True

    def grantCredit(self, grant_id, amount, start_time, expiration_time):
        if (not grant_id or amount < 0 or start_time < 0
                or start_time >= expiration_time
                or expiration_time > self.max_timestamp
                or grant_id in self.grant_ids
                or self.events[start_time] is not None):
            raise ValueError("Invalid or duplicate grant")

        # Keep original events unchanged; replay creates new heap entries.
        self.events[start_time] = ("grant", amount, expiration_time)
        self.grant_ids.add(grant_id)
        self.dirty = True

    def subtract(self, amount, timestamp):
        if (amount < 0 or timestamp < 0 or timestamp > self.max_timestamp
                or self.events[timestamp] is not None):
            raise ValueError("Invalid or duplicate usage event")

        self.events[timestamp] = ("usage", amount, None)
        self.dirty = True

    def getBalance(self, timestamp):
        if timestamp < 0 or timestamp > self.max_timestamp:
            raise ValueError("Timestamp out of range")
        if self.dirty:
            self._rebuild()
        return self.balances[timestamp]

    def _rebuild(self):
        active = []  # [expiration_time, start_time, remaining_amount]
        total = 0

        for time in range(self.max_timestamp + 1):
            # The expiration timestamp is not part of the grant's interval.
            while active and active[0][0] <= time:
                total -= heapq.heappop(active)[2]

            event = self.events[time]
            if event is not None and event[0] == "grant" and event[1] > 0:
                heapq.heappush(active, [event[2], time, event[1]])
                total += event[1]
            elif event is not None and event[0] == "usage":
                # Do not partially apply an impossible historical usage.
                if event[1] > total:
                    self.balances[time:] = [-1] * (self.max_timestamp - time + 1)
                    self.dirty = False
                    return

                needed = event[1]
                while needed > 0:
                    grant = active[0]
                    taken = min(needed, grant[2])
                    grant[2] -= taken
                    total -= taken
                    needed -= taken
                    if grant[2] == 0:
                        heapq.heappop(active)

            self.balances[time] = total
        self.dirty = False


if __name__ == "__main__":
    # Test 1: Original example, including the half-open expiration boundary.
    example = CreditSystem()
    example.grantCredit("a", 3, 10, 60)
    print("initial t=10:", example.getBalance(10))  # 3
    example.grantCredit("b", 2, 20, 40)
    example.subtract(1, 30)
    example.subtract(3, 50)
    for time in (10, 20, 30, 35, 40, 50):
        print(f"t={time}: {example.getBalance(time)}")
    # Expected balances: 3, 5, 4, 4, 3, 0

    # Test 2: A late historical grant repairs an uncovered subtraction.
    repaired = CreditSystem()
    repaired.subtract(2, 30)
    print("before repair:", repaired.getBalance(30))  # -1
    repaired.grantCredit("late", 2, 10, 40)
    print("after repair:", repaired.getBalance(30))  # 0

    # Test 3: A late, earlier-expiring grant changes the allocation.
    reallocated = CreditSystem()
    reallocated.grantCredit("long", 5, 0, 100)
    reallocated.subtract(3, 50)
    print("before reallocation:", reallocated.getBalance(70))  # 2
    reallocated.grantCredit("short", 3, 20, 60)
    print("after reallocation:", reallocated.getBalance(70))  # 5

    # Test 4: The ending timestamp is excluded.
    boundary = CreditSystem(20)
    boundary.grantCredit("edge", 3, 10, 20)
    print("t=19:", boundary.getBalance(19))  # 3
    print("t=20:", boundary.getBalance(20))  # 0

    # Test 5: A grant starting after an invalid subtraction cannot fix it.
    too_late = CreditSystem()
    too_late.subtract(1, 10)
    too_late.grantCredit("future", 2, 20, 100)
    print("future grant:", too_late.getBalance(50))  # -1
```

两份程序的输出完全一致：

```text
initial t=10: 3
t=10: 3
t=20: 5
t=30: 4
t=35: 4
t=40: 3
t=50: 0
before repair: -1
after repair: 0
before reallocation: 2
after reallocation: 5
t=19: 3
t=20: 0
future grant: -1
```

## 正确性说明

在处理时刻 `t` 之前，堆中所有剩余额度为正的发放都已开始且尚未过期：过期发放已经先被弹出，而更晚时刻的发放尚未入堆。处理完 `t` 时刻的事件后，这一不变量依然成立。缓存的 `total` 始终严格等于堆中各条目剩余额度之和。

遇到消耗时，堆顶就是所有可用发放中过期最早的一笔。不断从堆顶扣减直到用尽并继续下一笔，严格遵守了题目要求的优先级。如果当前总和小于需要扣减的数额，那么在同样的可用发放集合上，任何分配方式都无法满足这笔消耗。因此对*当前*事件集合而言，从 `t` 起往后的所有余额都是 `-1`。之后若有新的历史事件到达，缓存会被标脏并触发重新回放，早期的补发额度依然可以修复这个结果。

## 复杂度与适用边界

设 `T` 为最大时间戳，`E` 为已记录的发放与消耗事件总数，`G` 为同时有效的发放数量峰值。

| 操作 | 时间复杂度 | 原因 |
| --- | --- | --- |
| `grantCredit`、`subtract` | 平均 O(1) | 写数组槽位，发放 ID 哈希表查重期望 O(1)。 |
| 缓存干净时的 `getBalance` | O(1) | 直接按索引读数组。 |
| 新事件后的首次 `getBalance` | O(T + E log(G + 1)) | 扫描 `T + 1` 个时刻，每笔发放至多入堆和出堆各一次。 |
| 空间 | O(T + E + G) | 时间轴事件数组、余额数组、发放 ID 集合与回放堆。 |

即使单笔消耗跨越了多笔发放，整次重建的堆操作总量依然有界：每笔被完全耗尽的发放只会弹出一次，而每笔消耗至多只会导致一笔发放被部分扣减。由于题目禁止同一时刻出现两条事件，有 `E <= T + 1`。在题目给出的 `T = 1000` 下，全量重建开销很小，更新之间的重复查询都是常数时间。但如果几乎每次更新后都紧跟一次查询，重建开销就会反复支付：只要历史事件可能改变后续分配，就不存在免费的 O(1) 历史更新。

如果时间戳范围很大或者非常稀疏，可以把稠密事件数组换成有序映射（ordered map），只回放事件发生的时间点直到目标查询时刻。这相当于放弃固定范围的 O(1) 余额查表，换取更合适的内存与查询平衡。按过期时间排序的堆以及正确性证明保持不变。
