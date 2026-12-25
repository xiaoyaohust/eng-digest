---
title: "重叠分片区间的重平衡"
description: "用最小堆和单调前沿实现贪心扫描线重平衡，附可运行的 Java 与 Python 实现及边界测试。"
socialTitle: "重叠分片区间重平衡"
socialDescription: "最小堆加单调前沿：解决重叠上限约束与空洞填补的分片重平衡。"
lang: zh-CN
draft: false
---

## 题目

每个分片都有唯一 ID，并拥有一个闭区间整数范围 `[start, end]`。给定一个支持以下操作的集合：

```text
Shards(limit)
add_shard(shard)
remove_shard(shard_id)
rebalance()
```

请实现 `rebalance()`。任意键上最多只能有 `limit` 个分片重叠。同时需要填补原始总跨度内的空洞，总跨度定义为开始重平衡时当前所有分片的最小起点到最大终点。

例如：

```text
limit = 1
Before: A [0, 100], B [80, 180]
After:  A [0, 100], B [101, 180]
```

区间端点是闭区间：两个分片最初都包含键 100，因此 B 必须从 101 开始。

### 明确归属优先级与允许的修改

题目需要一套归属策略来确保结果唯一可复现。本文解法采用以下契约：

1. 按原始起点升序排列输入，起点相同时按 ID 升序打破平局。“更早”指的是这一排序顺序，而不是插入时间。
2. 保留更早分片的决策。所有存活分片的 ID 和终点保持不变，只调整当前分片的起点。
3. 合法的重叠保持原样。只有当重叠超过上限时，才尽可能少地裁掉当前分片的前缀。
4. 遇到空洞时，将下一个分片的起点向左延伸，且只延伸到第一个未被覆盖的键。
5. 如果裁剪后分片变成空区间，则直接移除该分片。绝不把单个分片拆分成多段区间。

`limit` 是正整数，表示重叠上限，而非必须达到的副本数。空集合保持为空。单个分片保留自己的原始起点，哪怕该起点是负数或远离 0。

在存在空洞的情况下，按照这套契约会得到：

```text
Before: A [0, 100], B [130, 180]
After:  A [0, 100], B [101, 180]
```

如果题目改为允许空洞，只需去掉填补空洞的分支即可。如果要求必须覆盖某个固定的外部值域，则应把该值域边界作为额外输入传入；单靠当前集合本身，无法在某个分片被删除后知道原本跨度之外丢失了什么范围。

### 这里的“最小改动”是什么意思

在第一个例子中，裁剪 B 减少了 21 个键的归属；把 A 缩短为 `[0, 79]` 同样减少 21 个键。保留 A 是一条确定性的优先级规则，这个例子并不代表迁移字节数全局最小。

这里的贪心目标是在尊重既有决策的前提下，对每个分片做最小必要的起点调整。如果要优化总迁移字节数，就需要知道各键的数据大小、迁移成本，而且可能还要允许其他类型的修改。

## 核心洞察：最小堆加只进不退的前沿

按排序后的顺序依次处理分片，同时维护三份状态：

- `active`：一个最小堆，存放覆盖当前扫描位置的更早存活分片的终点坐标。
- `frontier`：当前扫描前沿。它永远不会向左回退，即使当前分片被删除也保持原位。
- `coveredThrough`：截至目前见过的最大存活终点。配合空洞填补逻辑，它刻画了从原始最小起点开始的连续覆盖范围。

堆初始为空。每当一个分片被保留，就在循环末尾把它的终点压入堆中。当堆中某个分片的终点**严格小于**当前候选起点时，它已经过期，从堆中弹出。把终点移出堆并不会从最终结果里删除这个分片。

在候选起点处，堆里所有条目都已经开始了。如果堆中条目数少于 `limit`，接纳当前分片是安全的：随着扫描继续向右移动，更早的区间只会陆续结束，不会凭空新增重叠。

如果堆里恰好有 `limit` 个条目，设其中最小的终点为 `e`。从候选起点到 `e` 的每一个键都已经满额。因此最早可行的起点就是 `e + 1`。弹出所有在新起点之前结束的条目，如果当前分片剩下的区间仍非空，再将其加入结果和堆中。

### 为什么删除空分片后前沿不能回退

看下面这个例子：

```text
limit = 1
A [0, 100], B [50, 60], C [70, 150]
```

B 最早只能从 101 开始，因此变空被删。推进到 101 的过程中，堆弹出了 A 的终点 100，但结果中依然保留着 A。

轮到 C 时，必须取 `max(70, frontier) = 101`。如果用已经变空的堆退回到 70，就会遗忘 A 对 `[70, 100]` 的归属。

```mermaid
flowchart LR
    A["保留 A：0 到 100<br/>B 需从 101 开始"] --> B["丢弃 B：终点 60<br/>前沿保持 101"]
    B --> C["保留 C：101 到 150<br/>覆盖无空洞"]
```

## 算法步骤

按 `(original start, ID)` 顺序遍历每个分片：

1. 将候选起点设为 `max(original start, frontier)`；对于第一个分片，直接使用其原始起点。
2. 如果此前已有覆盖且候选起点大于 `coveredThrough + 1`，则令候选起点等于 `coveredThrough + 1` 以填补空洞。
3. 弹出堆中所有小于候选起点的终点。
4. 如果堆已满，把候选起点推进到堆顶最小终点加 1，再弹出所有小于新候选起点的终点。
5. 更新 `frontier` 为新的候选起点，哪怕当前分片因此变空也要记录。
6. 若 `candidate <= end`，保留 `[candidate, end]`，将终点压入堆并更新 `coveredThrough`；否则丢弃该分片。

满堆时只需向前跳跃一次。堆顶至少有一个终点会过期，而所有更早被接纳的分片起点都不晚于当前前沿，它们在更右侧不会冒出新的起点从而制造冲突。

填补空洞同样保持了只进不退的扫描单调性：`coveredThrough + 1` 至少不小于此前的前沿，它延伸进入的是尚未被任何更早分片覆盖的区域。

## 重叠上限为 2 时的演练

```text
A [0, 100], B [80, 180], C [90, 150]
```

<div class="table-scroll" role="region" aria-label="分片重平衡过程推演" tabindex="0">

| 分片 | 候选起点 | 更早的活跃终点 | 决策 |
| --- | --- | --- | --- |
| A | 0 | 无 | 保留 `[0, 100]`，压入 100 |
| B | 80 | 100 | 允许 2 个归属，当前仅 1 个，保留 `[80, 180]` |
| C | 90 | 100, 180 | 已有 2 个归属，推进到 101，弹出 100，保留 `[101, 150]` |

</div>

键 80 到 100 由 A 和 B 拥有，键 101 到 150 由 B 和 C 拥有。两段区间都满足重叠上限，整个跨度也保持连续覆盖。

## 为什么贪心选择是正确的

扫描过程始终维持四条不变量：

- 所有更早被接纳的分片起点都不晚于当前 `frontier`。
- 移除过期终点后，堆里恰好保存覆盖当前 `frontier` 的所有更早区间。
- 已被接纳的区间连续覆盖了原始总跨度的一个前缀，且每处重叠不超过 `limit`。
- 对于当前原始起点，此前因满额跳跃而跨过的所有位置均已满额，后续分片不可能退回到这些位置。

当堆满时，每个活跃区间都覆盖了直到最小终点为止的整段范围。既然必须保留更早的决策，当前分片的起点就只能越过这一段。在 `最小终点 + 1` 处，至少会空出一个名额。由于更早的区间在前沿之后没有新起点，它们的重叠数往右只会减少。这就是当前区间最早可行的后缀。

如果这个新起点超过了当前终点，就没有任何非空后缀可行。删除该分片不会破坏覆盖，因为它被裁掉的每一个键都已经拥有 `limit` 个更早的归属分片。

如果存在空洞，向左延伸到 `coveredThrough + 1` 是填补空洞所需的最小左移。这一延伸落在所有更早终点之后，不会制造任何重叠。第一个分片负责初始化覆盖，而不会硬向某个武断的 0 点延伸。

这些选择保持了全部四条不变量。处理完最后一个分片后，原始总跨度完全被覆盖，没有任何键超过重叠上限，且每个存活分片的起点改动都是在优先级契约下最小的。

## Java 实现

保存为 `ShardRangeRebalancer.java`，使用 Java 17 或更高版本运行：

```text
javac ShardRangeRebalancer.java
java ShardRangeRebalancer
```

键的类型是有符号 32 位整数。计算后继位置时使用 `long`，确保裁剪过程中 `Integer.MAX_VALUE + 1` 不会溢出；只有确认结果落在当前区间内后，才转换回 `int`。

为了提供可直接运行的示例，代码中包含了增删分片操作。核心算法集中在单个 `rebalance` 方法内，查询接口返回排序后的副本。不可变的 `Shard` 记录保证构造新结果时不会篡改调用方持有的旧对象。

```java
import java.util.*;

public class ShardRangeRebalancer {
    public record Shard(String id, int start, int end) {
        public Shard {
            if (id == null || id.isEmpty() || start > end) {
                throw new IllegalArgumentException("Invalid shard");
            }
        }

        @Override
        public String toString() {
            return "(" + id + ", " + start + ", " + end + ")";
        }
    }

    public static class Shards {
        private final int limit;
        private Map<String, Shard> byId = new HashMap<>();

        public Shards(int limit) {
            if (limit < 1) {
                throw new IllegalArgumentException("limit must be positive");
            }
            this.limit = limit;
        }

        public void addShard(Shard shard) {
            Objects.requireNonNull(shard);
            if (byId.putIfAbsent(shard.id(), shard) != null) {
                throw new IllegalArgumentException("Duplicate shard ID");
            }
        }

        public void removeShard(String id) {
            byId.remove(id);
        }

        public void rebalance() {
            List<Shard> ordered = getShards();
            PriorityQueue<Integer> active = new PriorityQueue<>();
            Map<String, Shard> survivors = new HashMap<>();
            Long frontier = null;
            Long coveredThrough = null;

            for (Shard shard : ordered) {
                // Keep the scan forward-only and fill genuine gaps.
                long start = shard.start();
                if (frontier != null) start = Math.max(start, frontier);
                if (coveredThrough != null && start > coveredThrough + 1) {
                    start = coveredThrough + 1;
                }
                while (!active.isEmpty() && active.peek() < start) {
                    active.poll();
                }

                // A full heap forces the start beyond the earliest end.
                if (active.size() == limit) {
                    start = (long) active.poll() + 1;
                    while (!active.isEmpty() && active.peek() < start) {
                        active.poll();
                    }
                }

                // Remember progress even if this shard becomes empty.
                frontier = start;
                if (start > shard.end()) continue;

                Shard adjusted = new Shard(shard.id(), (int) start, shard.end());
                survivors.put(adjusted.id(), adjusted);
                active.offer(adjusted.end());
                coveredThrough = coveredThrough == null
                    ? (long) adjusted.end()
                    : Math.max(coveredThrough, adjusted.end());
            }
            byId = survivors;
        }

        public List<Shard> getShards() {
            List<Shard> result = new ArrayList<>(byId.values());
            result.sort(Comparator.comparingInt(Shard::start).thenComparing(Shard::id));
            return result;
        }
    }

    record Example(String name, int limit, List<Shard> input) {}

    public static void main(String[] args) {
        List<Example> examples = List.of(
            // Test 1: Trim the later range in the original example.
            new Example("Basic overlap", 1, List.of(
                new Shard("A", 0, 100), new Shard("B", 80, 180))),
            // Test 2: Extend the next range left to fill an internal gap.
            new Example("Fill gap", 1, List.of(
                new Shard("A", 0, 100), new Shard("B", 130, 180))),
            // Test 3: Two owners are allowed; trim only the third owner.
            new Example("Limit two", 2, List.of(
                new Shard("A", 0, 100), new Shard("B", 80, 180), new Shard("C", 90, 150))),
            // Test 4: An empty shard must not reset the scan position.
            new Example("Nested deletion", 1, List.of(
                new Shard("A", 0, 100), new Shard("B", 50, 60), new Shard("C", 70, 150))),
            // Test 5: Several delayed starts and a short redundant shard.
            new Example("Deferred starts", 2, List.of(
                new Shard("A", 0, 10), new Shard("B", 1, 30), new Shard("C", 2, 40),
                new Shard("D", 3, 50), new Shard("E", 4, 5), new Shard("F", 6, 60))),
            // Test 6: Input order is arbitrary; a later gap still gets filled.
            new Example("Unordered input", 1, List.of(
                new Shard("C", 200, 300), new Shard("A", 0, 100), new Shard("B", 80, 180))),
            // Test 7: IDs break ties between identical original starts.
            new Example("Same start", 1, List.of(
                new Shard("B", 0, 150), new Shard("A", 0, 100))),
            // Test 8: Leave overlaps that are already within the limit alone.
            new Example("Legal overlap", 3, List.of(
                new Shard("A", 0, 100), new Shard("B", 20, 120), new Shard("C", 40, 140))),
            // Test 9: Negative coordinates use the same successor rule.
            new Example("Negative keys", 1, List.of(
                new Shard("A", -5, -2), new Shard("B", -3, 1))),
            // Test 10: A shared endpoint counts as an overlap.
            new Example("Shared endpoint", 1, List.of(
                new Shard("A", -2, 0), new Shard("B", 0, 3))),
            // Test 11: Expire all entries with the same smallest end.
            new Example("Equal ends", 2, List.of(
                new Shard("A", 0, 10), new Shard("B", 0, 10), new Shard("C", 0, 20))),
            // Test 12: Preserve a lone range without extending toward zero.
            new Example("Single shard", 1, List.of(new Shard("A", 100, 200))),
            // Test 13: An empty collection stays empty.
            new Example("Empty collection", 1, List.of()),
            // Test 14: Computing a successor must not wrap to a negative key.
            new Example("Maximum endpoint", 1, List.of(
                new Shard("A", Integer.MAX_VALUE - 10, Integer.MAX_VALUE),
                new Shard("B", Integer.MAX_VALUE - 5, Integer.MAX_VALUE)))
        );

        for (Example example : examples) {
            Shards collection = new Shards(example.limit());
            for (Shard shard : example.input()) collection.addShard(shard);
            collection.rebalance();
            List<Shard> first = collection.getShards();
            // Every example also checks that a second call changes nothing.
            collection.rebalance();
            if (!first.equals(collection.getShards())) {
                throw new AssertionError("Rebalance must be idempotent");
            }
            System.out.println(example.name() + ": " + first);
        }

        // Test 15: The domain comes from shards still present after removal.
        Shards removed = new Shards(1);
        removed.addShard(new Shard("A", 0, 100));
        removed.addShard(new Shard("B", 80, 180));
        removed.removeShard("A");
        removed.rebalance();
        System.out.println("Removed shard: " + removed.getShards());
    }
}
```

## Python 实现

Python 版本使用相同算法，用 `None` 区分“尚无历史覆盖”与合法坐标 0，且内置整数天然支持超出 Java 示例键范围的坐标。

```python
from dataclasses import dataclass
from heapq import heappop, heappush


@dataclass(frozen=True)
class Shard:
    id: str
    start: int
    end: int

    def __post_init__(self):
        if (not isinstance(self.id, str) or not self.id
                or type(self.start) is not int or type(self.end) is not int
                or self.start > self.end):
            raise ValueError("Invalid shard")

    def __repr__(self):
        return f"({self.id}, {self.start}, {self.end})"


class Shards:
    def __init__(self, limit: int):
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        self.limit = limit
        self._shards = {}

    def add_shard(self, shard: Shard):
        if shard.id in self._shards:
            raise ValueError("Duplicate shard ID")
        self._shards[shard.id] = shard

    def remove_shard(self, shard_id: str):
        self._shards.pop(shard_id, None)

    def rebalance(self):
        ordered = self.get_shards()
        active = []
        survivors = {}
        frontier = None
        covered_through = None

        for shard in ordered:
            # Keep the scan forward-only and fill genuine gaps.
            start = shard.start if frontier is None else max(shard.start, frontier)
            if covered_through is not None and start > covered_through + 1:
                start = covered_through + 1
            while active and active[0] < start:
                heappop(active)

            # A full heap forces the start beyond the earliest end.
            if len(active) == self.limit:
                start = heappop(active) + 1
                while active and active[0] < start:
                    heappop(active)

            # Remember progress even if this shard becomes empty.
            frontier = start
            if start > shard.end:
                continue

            adjusted = Shard(shard.id, start, shard.end)
            survivors[adjusted.id] = adjusted
            heappush(active, adjusted.end)
            covered_through = (adjusted.end if covered_through is None
                               else max(covered_through, adjusted.end))

        self._shards = survivors

    def get_shards(self):
        return sorted(self._shards.values(), key=lambda shard: (shard.start, shard.id))


def main():
    max_key = (1 << 31) - 1  # Match Java's key type for this boundary example.
    examples = [
        # Test 1: Trim the later range in the original example.
        ("Basic overlap", 1, [Shard("A", 0, 100), Shard("B", 80, 180)]),
        # Test 2: Extend the next range left to fill an internal gap.
        ("Fill gap", 1, [Shard("A", 0, 100), Shard("B", 130, 180)]),
        # Test 3: Two owners are allowed; trim only the third owner.
        ("Limit two", 2, [Shard("A", 0, 100), Shard("B", 80, 180), Shard("C", 90, 150)]),
        # Test 4: An empty shard must not reset the scan position.
        ("Nested deletion", 1, [Shard("A", 0, 100), Shard("B", 50, 60), Shard("C", 70, 150)]),
        # Test 5: Several delayed starts and a short redundant shard.
        ("Deferred starts", 2, [Shard("A", 0, 10), Shard("B", 1, 30), Shard("C", 2, 40),
                                Shard("D", 3, 50), Shard("E", 4, 5), Shard("F", 6, 60)]),
        # Test 6: Input order is arbitrary; a later gap still gets filled.
        ("Unordered input", 1, [Shard("C", 200, 300), Shard("A", 0, 100), Shard("B", 80, 180)]),
        # Test 7: IDs break ties between identical original starts.
        ("Same start", 1, [Shard("B", 0, 150), Shard("A", 0, 100)]),
        # Test 8: Leave overlaps that are already within the limit alone.
        ("Legal overlap", 3, [Shard("A", 0, 100), Shard("B", 20, 120), Shard("C", 40, 140)]),
        # Test 9: Negative coordinates use the same successor rule.
        ("Negative keys", 1, [Shard("A", -5, -2), Shard("B", -3, 1)]),
        # Test 10: A shared endpoint counts as an overlap.
        ("Shared endpoint", 1, [Shard("A", -2, 0), Shard("B", 0, 3)]),
        # Test 11: Expire all entries with the same smallest end.
        ("Equal ends", 2, [Shard("A", 0, 10), Shard("B", 0, 10), Shard("C", 0, 20)]),
        # Test 12: Preserve a lone range without extending toward zero.
        ("Single shard", 1, [Shard("A", 100, 200)]),
        # Test 13: An empty collection stays empty.
        ("Empty collection", 1, []),
        # Test 14: Computing a successor must not wrap to a negative key.
        ("Maximum endpoint", 1, [Shard("A", max_key - 10, max_key),
                                 Shard("B", max_key - 5, max_key)]),
    ]

    for name, limit, inputs in examples:
        collection = Shards(limit)
        for shard in inputs:
            collection.add_shard(shard)
        collection.rebalance()
        first = collection.get_shards()
        # Every example also checks that a second call changes nothing.
        collection.rebalance()
        assert first == collection.get_shards(), "Rebalance must be idempotent"
        print(f"{name}: {first}")

    # Test 15: The domain comes from shards still present after removal.
    removed = Shards(1)
    removed.add_shard(Shard("A", 0, 100))
    removed.add_shard(Shard("B", 80, 180))
    removed.remove_shard("A")
    removed.rebalance()
    print(f"Removed shard: {removed.get_shards()}")


if __name__ == "__main__":
    main()
```

## 预期输出

两份程序都会输出：

```text
Basic overlap: [(A, 0, 100), (B, 101, 180)]
Fill gap: [(A, 0, 100), (B, 101, 180)]
Limit two: [(A, 0, 100), (B, 80, 180), (C, 101, 150)]
Nested deletion: [(A, 0, 100), (C, 101, 150)]
Deferred starts: [(A, 0, 10), (B, 1, 30), (C, 11, 40), (D, 31, 50), (F, 41, 60)]
Unordered input: [(A, 0, 100), (B, 101, 180), (C, 181, 300)]
Same start: [(A, 0, 100), (B, 101, 150)]
Legal overlap: [(A, 0, 100), (B, 20, 120), (C, 40, 140)]
Negative keys: [(A, -5, -2), (B, -1, 1)]
Shared endpoint: [(A, -2, 0), (B, 1, 3)]
Equal ends: [(A, 0, 10), (B, 0, 10), (C, 11, 20)]
Single shard: [(A, 100, 200)]
Empty collection: []
Maximum endpoint: [(A, 2147483637, 2147483647)]
Removed shard: [(B, 80, 180)]
```

## 复杂度分析

设 `n` 为输入分片数，`h = min(n, limit)`。

- **时间复杂度：O(n log n)。** 排序耗费 `O(n log n)`。每个存活终点至多入堆和出堆各一次，因此扫描耗费 `O(n log(h + 1))`，不存在按单个键遍历的循环。[Java 优先队列](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/PriorityQueue.html)与 [Python 堆操作](https://docs.python.org/3.11/library/heapq.html)都支持这一基于堆的扫描。
- **辅助空间：O(n)。** 排序快照和存活映射至多存放 `n` 个分片，活跃堆至多存放 `h` 个终点。输入映射和返回集合同样占用线性空间。

上述界限假定键长固定且 ID 比较为常数时间。对任意输入按键序输出结果受基于比较的排序下界 `Ω(n log n)` 约束。若输入已经有序，单次扫描只需 `O(n log(h + 1))`。当 `limit = 1` 时，单个变量即可替代最小堆，排序后仅需线性扫描。

## 面试追问

如果要求每个键都恰好拥有 `limit` 个归属分片，当前契约就不够用：它只填补零覆盖空洞，不会凭空创建缺失的副本。此时必须明确是否允许新建分片 ID 和副本。

如果允许拆分分片，一个区间可能在满额区域两侧都保留有效片段。这需要不同的输出模型，并用事件扫描或区间结构追踪所有相关边界。如果允许同时修改起点和终点，则应先定义改动代价目标，再确定贪心规则。

在真实的分片服务里，返回的区间只是目标归属规划。数据拷贝、路由切换、并发控制和安全交接需要独立的迁移协议。这道面试算法并不意味着改完内存里的边界就完成了底层数据迁移。
