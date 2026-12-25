---
title: "按商户和小时聚合交易金额"
description: "将已完成交易按可配置的近期小时窗口过滤并按商户与小时分桶求和，完整保留给定时间接口与整数范围校验。"
socialTitle: "按商户和小时聚合交易金额"
socialDescription: "按商户与小时聚合已完成交易，沿用给定时间函数并校验金额整数范围。"
lang: zh-CN
draft: false
---

几份 CSV 文件已经被解析成了一份交易列表。任务是生成一份简洁的报表：对每个商户，统计近期每个小时桶里已完成交易的总金额。文件解析不在本题范围内。核心工作是在不改动给定时间计算逻辑的前提下，把过滤和分组规则翻译成一趟清晰的扫描。

## 题目

输入包含一个 `Transaction` 对象列表、一个固定的 `currentTime`，以及一个已提供的函数，该函数返回 `currentTime` 与某笔交易 `startTime` 之间的整数小时差。每笔交易包含 `amount`、`merchantId`、`status`、`userId` 和 `startTime`。请直接使用给定的状态枚举和小时差函数。

返回以下 Java 类型，或对应的 Python 字典：

```text
Map<String, Map<String, Integer>>
merchantId -> hourDiff as a string -> total amount
```

一笔交易只有在状态为 `COMPLETED`、时间戳不晚于当前时间，且给定函数返回的小时差满足 `0 <= hourDiff < windowHours` 时才计入结果。原题要求使用 `windowHours = 24`。下文实现把这一正整数窗口长度作为参数传入，因此同一套算法也适用于其他窗口大小。

例如，若时间函数给 `m1` 的两笔已完成交易（金额分别为 100 和 50）算出小时差为 1，则对应的桶是 `"1": 150`；`m2` 有一笔小时差为 5、金额为 30 的已完成交易，对应 `"5": 30`；待处理（pending）交易不计入结果：

```text
{
  "m1": {"1": 150},
  "m2": {"5": 30}
}
```

明确以下假设：

- 金额是单一币种下的有符号整数最小货币单位（minor unit）。由于题目没有指定正金额过滤条件，允许出现 0 和负数冲账；如果给定契约限制金额范围，则在聚合前施加该过滤。
- 单笔金额能放入 Java 的 `int`，最终汇总结果也必须能放入返回类型要求的 `Integer`。发生溢出时必须报错，而不是静默回绕。
- 只输出有记录落入的商户与小时桶组合；如果某个有记录落入的桶最终求和为 0，仍保留该桶。空输入或全部被过滤掉时返回空映射。
- 列表中每条符合条件的记录都要计入。当前输入契约里没有交易 ID 或去重规则，`userId` 也不影响分组。
- 不修改输入列表。输出映射的迭代顺序不作约定。符合条件的记录拥有非空商户 ID。

题面暗示可能还存在另一条过滤条件，但并未给出定义。本文实现只落实明确写出的规则。确认存在额外过滤条件时，把它放在更新桶之前即可，盲目猜测反而可能误删有效交易。

## 先敲定时间语义，再选数据结构

小时差远不只是把钟面上的小时数相减。跨日期、跨午夜、不足一小时的小数部分以及时区约定都会影响结果。因此应当直接把原始时间戳传给给定的时间函数，并只捕获一次报表的 `currentTime` 供每一行共用。

边界由给定函数的契约决定：小时差 0 属于窗口内，小时差 `windowHours` 被排除。如果时间函数对非负经过时长向下取整，那么在 24 小时报表中，小时差 23 可以覆盖距今 23 小时 59 分钟的交易；而按自然整点小时计算的函数会划出不同的边界。务必遵循给定函数的语义，而不是自己重写一套算式去替换它。

同时还要比较原始时间戳以过滤未来记录。如果时间函数把极短的负时间差向零截断，一笔发生在未来 1 毫秒的交易就可能被错误归进 0 号桶。这里的时间戳比较只做先后校验，小时差计算依然完全委托给给定接口。代码假定两个时间戳采用相同的绝对时间基准和单位。

参与计算的字段是 `startTime`，哪怕交易是在更晚时刻才完成的。换成完成时间就变成了回答另一个问题。

## 算法：过滤、分组、累加

维护一个嵌套哈希表：外层键为商户 ID，内层键为给定时间函数返回的小时差的字符串形式。

遍历每笔交易时，先跳过非已完成记录和未来记录；对其余每条记录调用一次给定的时间函数；再跳过负数小时差和超出窗口的小时差。只有全部通过之后，才创建商户与小时桶条目并累加金额。

```mermaid
flowchart LR
    Input["已解析的<br/>交易列表"] --> Filter["状态与时间<br/>过滤校验"]
    Filter --> Group["商户与小时<br/>分桶键"]
    Group --> Sum["累加金额<br/>到对应桶"]
```

*图 1：每条符合条件的记录恰好更新一个桶。先过滤再建表可以避免产生空的商户条目。*

Java 版本先用 `long` 累加，最后再用 `Math.toIntExact` 转换每个最终桶。这样可以避免一种不必要的报错：中间累计值短暂超过 32 位范围，但随后一笔负向冲账又把最终结果拉回合法区间。累加过程本身也采用带溢出检查的加法。Python 拥有任意精度整数，最后显式校验最终总额是否落在有符号 32 位范围内。这些都属于数值表示上限，与可配置的窗口长度无关。

[Java Math 文档](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Math.html)说明了带溢出检查的算术方法；[Python 数值类型文档](https://docs.python.org/3/library/stdtypes.html#numeric-types-int-float-complex)描述了整数精度特性。

## 示例推演

对于 24 小时窗口，假设给定函数返回如下小时差：

<div class="table-scroll" role="region" aria-label="交易过滤与商户分桶更新过程" tabindex="0">

| 商户 | 状态 | 小时差 | 金额 | 操作 |
| --- | --- | ---: | ---: | --- |
| m1 | COMPLETED | 1 | 100 | 创建 `m1["1"] = 100` |
| m1 | COMPLETED | 1 | 50 | 更新 `m1["1"] = 150` |
| m1 | PENDING | 无需计算 | 70 | 直接跳过，不调用时间函数 |
| m2 | COMPLETED | 5 | 30 | 创建 `m2["5"] = 30` |
| m2 | COMPLETED | 26 | 40 | 超出窗口，跳过 |

</div>

第二笔 `m1` 交易即使属于不同用户，其金额仍然归入同一个商户与小时桶。按经过时长语义，恰好距今 24 小时的已完成交易会被排除。名下所有交易都被排除的商户不会出现在结果里。

## 正确性说明

处理完列表的任意前缀后，表中保存的每个桶都严格等于该前缀内所有对应商户、对应时间函数小时差的合格记录金额之和。

初始时尚未处理任何记录，映射为空。被过滤的记录不改变任何桶；合格记录通过全部过滤条件，并把金额加到唯一的 `(merchant, hourDiff)` 桶中，其他桶不受影响，从而保持不变量。处理完最后一条记录后，该不变量正好刻画了整份列表所需的聚合结果。

将合法的最终和转换为目标输出类型不会改变数值，整个计算过程也不需要任何排序。

## Java 实现

保存为 `TransactionAggregator.java`，Java 17 或更高版本即可运行。下面的 `Status`、`Transaction` 和 `HourDifference` 用于让示例自包含；面试中请直接使用题目提供的枚举、数据模型和时间函数。核心算法是 `aggregate` 方法，其时间依赖通过接口注入。

`main` 方法用一张已知时间差响应的查表作为**测试替身（test double）**，本身不实现小时差算术，其中的毫秒常量仅用于构造测试时间戳。实际场景中把题目提供的真实时间函数接入 `aggregate` 即可。

```java
import java.util.*;

public class TransactionAggregator {
    public enum Status { COMPLETED, PENDING, FAILED, CANCELLED }

    public record Transaction(int amount, String merchantId, Status status,
                              String userId, long startTime) {}

    @FunctionalInterface
    public interface HourDifference {
        long between(long currentTime, long startTime);
    }

    public Map<String, Map<String, Integer>> aggregate(
            List<Transaction> transactions, long currentTime, int windowHours,
            HourDifference hourDifference) {
        Objects.requireNonNull(transactions, "Transactions must not be null");
        Objects.requireNonNull(hourDifference, "A provided time helper is required");
        if (windowHours <= 0) {
            throw new IllegalArgumentException("windowHours must be positive");
        }
        Map<String, Map<String, Long>> sums = new HashMap<>();

        // Filter first, then update exactly one merchant/hour bucket.
        for (Transaction transaction : transactions) {
            Objects.requireNonNull(transaction, "A transaction must not be null");
            if (transaction.status() != Status.COMPLETED
                    || transaction.startTime() > currentTime) {
                continue;
            }
            long hourDiff = hourDifference.between(currentTime, transaction.startTime());
            if (hourDiff < 0 || hourDiff >= windowHours) {
                continue;
            }
            String merchant = transaction.merchantId();
            if (merchant == null || merchant.isEmpty()) {
                throw new IllegalArgumentException("An eligible merchant ID must be nonempty");
            }
            Map<String, Long> buckets = sums.computeIfAbsent(merchant, key -> new HashMap<>());
            String hourKey = Long.toString(hourDiff);
            long total = Math.addExact(buckets.getOrDefault(hourKey, 0L),
                                      (long) transaction.amount());
            buckets.put(hourKey, total);
        }

        // Check the required output range after all signed adjustments.
        Map<String, Map<String, Integer>> result = new HashMap<>();
        for (var merchant : sums.entrySet()) {
            Map<String, Integer> buckets = new HashMap<>();
            for (var bucket : merchant.getValue().entrySet()) {
                buckets.put(bucket.getKey(), Math.toIntExact(bucket.getValue()));
            }
            result.put(merchant.getKey(), buckets);
        }
        return result;
    }

    public static void main(String[] args) {
        TransactionAggregator aggregator = new TransactionAggregator();
        long now = 200_000_000L;
        long hour = 3_600_000L;
        int windowHours = 24;
        Map<Long, Long> knownHours = Map.of(
            now, 0L, now - hour, 1L, now - 2 * hour, 2L,
            now - 3 * hour, 3L, now - 5 * hour, 5L,
            now - 23 * hour, 23L, now - 24 * hour, 24L,
            now - 26 * hour, 26L, now + 1, 0L);
        HourDifference provided = (current, start) -> knownHours.get(start);
        record Example(String name, List<Transaction> rows, int window) {}
        List<Example> examples = List.of(
            // Original example: sum one bucket and ignore pending and old rows.
            new Example("Original", List.of(
                new Transaction(100, "m1", Status.COMPLETED, "u1", now - hour),
                new Transaction(50, "m1", Status.COMPLETED, "u2", now - hour),
                new Transaction(70, "m1", Status.PENDING, "u3", now - 2 * hour),
                new Transaction(30, "m2", Status.COMPLETED, "u1", now - 5 * hour),
                new Transaction(40, "m2", Status.COMPLETED, "u2", now - 26 * hour)), windowHours),
            // Keep ages zero and 23; exclude age 24, a future row, and other statuses.
            new Example("Boundaries", List.of(
                new Transaction(10, "m1", Status.COMPLETED, "u1", now),
                new Transaction(20, "m1", Status.COMPLETED, "u1", now - 23 * hour),
                new Transaction(300, "m1", Status.COMPLETED, "u1", now - 24 * hour),
                new Transaction(999, "m1", Status.COMPLETED, "u1", now + 1),
                new Transaction(777, "m3", Status.FAILED, "u1", now),
                new Transaction(888, "m3", Status.CANCELLED, "u1", now)), windowHours),
            // Signed adjustments and zero-value entries preserve occupied buckets.
            new Example("Zero totals", List.of(
                new Transaction(100, "m1", Status.COMPLETED, "u1", now - hour),
                new Transaction(-100, "m1", Status.COMPLETED, "u1", now - hour),
                new Transaction(0, "m2", Status.COMPLETED, "u1", now - 5 * hour)), windowHours),
            // A different window uses the same aggregation method.
            new Example("Three-hour window", List.of(
                new Transaction(5, "m1", Status.COMPLETED, "u1", now),
                new Transaction(7, "m1", Status.COMPLETED, "u1", now - 2 * hour),
                new Transaction(9, "m1", Status.COMPLETED, "u1", now - 3 * hour)), 3),
            // The final total fits int even though an intermediate total does not.
            new Example("Cancellation before conversion", List.of(
                new Transaction(Integer.MAX_VALUE, "m1", Status.COMPLETED, "u1", now),
                new Transaction(1, "m1", Status.COMPLETED, "u1", now),
                new Transaction(-1, "m1", Status.COMPLETED, "u1", now)), windowHours),
            // No records produce an empty map.
            new Example("Empty input", List.of(), windowHours),
            // Excluded records do not create an empty merchant entry.
            new Example("All filtered", List.of(
                new Transaction(8, "m1", Status.PENDING, "u1", now),
                new Transaction(9, "m2", Status.COMPLETED, "u1", now - 26 * hour)), windowHours)
        );
        for (Example example : examples) {
            System.out.println(example.name() + ":");
            var result = aggregator.aggregate(example.rows(), now, example.window(), provided);
            if (result.isEmpty()) System.out.println("(empty)");
            for (String merchant : new TreeSet<>(result.keySet())) {
                List<String> keys = new ArrayList<>(result.get(merchant).keySet());
                keys.sort(Comparator.comparingLong(Long::parseLong));
                for (String key : keys) {
                    System.out.println(merchant + "[" + key + "] = " + result.get(merchant).get(key));
                }
            }
        }
        // A final total outside the required Integer range must be rejected.
        try {
            aggregator.aggregate(List.of(
                new Transaction(Integer.MAX_VALUE, "m1", Status.COMPLETED, "u1", now),
                new Transaction(1, "m1", Status.COMPLETED, "u1", now)), now, windowHours, provided);
            throw new AssertionError("Expected overflow rejection");
        } catch (ArithmeticException expected) {
            System.out.println("Overflow: rejected");
        }
    }
}
```

执行 `javac TransactionAggregator.java` 和 `java TransactionAggregator` 运行。核心代码只有一个聚合方法和一个 `main`，其余声明代表给定类型与测试数据。

## Python 实现

Python 版本使用相同的枚举判断、过滤顺序、时间函数签名和字符串桶键，只需 Python 3.9+ 和标准库。`Transaction` dataclass 与 `Status` 枚举代替外部给定的类型；类型注解不能替代上游解析与数据校验。

```python
from dataclasses import dataclass
from enum import Enum, auto
from typing import Callable


class Status(Enum):
    COMPLETED = auto()
    PENDING = auto()
    FAILED = auto()
    CANCELLED = auto()


@dataclass(frozen=True)
class Transaction:
    amount: int
    merchant_id: str
    status: Status
    user_id: str
    start_time: int


class TransactionAggregator:
    INT_MIN = -(1 << 31)
    INT_MAX = (1 << 31) - 1

    def aggregate(self, transactions: list[Transaction], current_time: int,
                  window_hours: int, hour_difference: Callable[[int, int], int]
                  ) -> dict[str, dict[str, int]]:
        if transactions is None or not callable(hour_difference):
            raise ValueError("Transactions and a provided time helper are required")
        if type(window_hours) is not int or window_hours <= 0:
            raise ValueError("window_hours must be a positive integer")
        result: dict[str, dict[str, int]] = {}

        # Filter first, then update exactly one merchant/hour bucket.
        for transaction in transactions:
            if transaction is None:
                raise ValueError("A transaction must not be None")
            if (transaction.status is not Status.COMPLETED
                    or transaction.start_time > current_time):
                continue
            hour_diff = hour_difference(current_time, transaction.start_time)
            if type(hour_diff) is not int:
                raise ValueError("The provided helper must return an integer")
            if hour_diff < 0 or hour_diff >= window_hours:
                continue
            merchant = transaction.merchant_id
            if not isinstance(merchant, str) or not merchant:
                raise ValueError("An eligible merchant ID must be nonempty")
            if (type(transaction.amount) is not int
                    or not self.INT_MIN <= transaction.amount <= self.INT_MAX):
                raise ValueError("An eligible amount must fit a signed 32-bit integer")
            buckets = result.setdefault(merchant, {})
            key = str(hour_diff)
            buckets[key] = buckets.get(key, 0) + transaction.amount

        # Check final totals after all signed adjustments.
        for buckets in result.values():
            for total in buckets.values():
                if not self.INT_MIN <= total <= self.INT_MAX:
                    raise OverflowError("A final bucket total does not fit a signed 32-bit integer")
        return result


def main():
    aggregator = TransactionAggregator()
    now = 200_000_000
    hour = 3_600_000
    window_hours = 24
    known_hours = {
        now: 0, now - hour: 1, now - 2 * hour: 2,
        now - 3 * hour: 3, now - 5 * hour: 5,
        now - 23 * hour: 23, now - 24 * hour: 24,
        now - 26 * hour: 26, now + 1: 0,
    }
    provided = lambda current, start: known_hours[start]
    examples = [
        # Original example: sum one bucket and ignore pending and old rows.
        ("Original", [
            Transaction(100, "m1", Status.COMPLETED, "u1", now - hour),
            Transaction(50, "m1", Status.COMPLETED, "u2", now - hour),
            Transaction(70, "m1", Status.PENDING, "u3", now - 2 * hour),
            Transaction(30, "m2", Status.COMPLETED, "u1", now - 5 * hour),
            Transaction(40, "m2", Status.COMPLETED, "u2", now - 26 * hour)], window_hours),
        # Keep ages zero and 23; exclude age 24, a future row, and other statuses.
        ("Boundaries", [
            Transaction(10, "m1", Status.COMPLETED, "u1", now),
            Transaction(20, "m1", Status.COMPLETED, "u1", now - 23 * hour),
            Transaction(300, "m1", Status.COMPLETED, "u1", now - 24 * hour),
            Transaction(999, "m1", Status.COMPLETED, "u1", now + 1),
            Transaction(777, "m3", Status.FAILED, "u1", now),
            Transaction(888, "m3", Status.CANCELLED, "u1", now)], window_hours),
        # Signed adjustments and zero-value entries preserve occupied buckets.
        ("Zero totals", [
            Transaction(100, "m1", Status.COMPLETED, "u1", now - hour),
            Transaction(-100, "m1", Status.COMPLETED, "u1", now - hour),
            Transaction(0, "m2", Status.COMPLETED, "u1", now - 5 * hour)], window_hours),
        # A different window uses the same aggregation method.
        ("Three-hour window", [
            Transaction(5, "m1", Status.COMPLETED, "u1", now),
            Transaction(7, "m1", Status.COMPLETED, "u1", now - 2 * hour),
            Transaction(9, "m1", Status.COMPLETED, "u1", now - 3 * hour)], 3),
        # The final total fits int even though an intermediate total does not.
        ("Cancellation before conversion", [
            Transaction(aggregator.INT_MAX, "m1", Status.COMPLETED, "u1", now),
            Transaction(1, "m1", Status.COMPLETED, "u1", now),
            Transaction(-1, "m1", Status.COMPLETED, "u1", now)], window_hours),
        # No records produce an empty map.
        ("Empty input", [], window_hours),
        # Excluded records do not create an empty merchant entry.
        ("All filtered", [
            Transaction(8, "m1", Status.PENDING, "u1", now),
            Transaction(9, "m2", Status.COMPLETED, "u1", now - 26 * hour)], window_hours),
    ]
    for name, rows, window in examples:
        print(f"{name}:")
        result = aggregator.aggregate(rows, now, window, provided)
        if not result:
            print("(empty)")
        for merchant in sorted(result):
            for key in sorted(result[merchant], key=int):
                print(f"{merchant}[{key}] = {result[merchant][key]}")

    # A final total outside the required Integer range must be rejected.
    try:
        aggregator.aggregate([
            Transaction(aggregator.INT_MAX, "m1", Status.COMPLETED, "u1", now),
            Transaction(1, "m1", Status.COMPLETED, "u1", now)], now, window_hours, provided)
        raise AssertionError("Expected overflow rejection")
    except OverflowError:
        print("Overflow: rejected")


if __name__ == "__main__":
    main()
```

## 预期输出

两份程序的 `main` 都会实例化聚合类、调用聚合方法，并打印如下结果。输出已通过编译运行 Java 和执行 Python 验证。只有演示打印时排序了键，聚合本身不做排序。

```text
Original:
m1[1] = 150
m2[5] = 30
Boundaries:
m1[0] = 10
m1[23] = 20
Zero totals:
m1[1] = 0
m2[5] = 0
Three-hour window:
m1[0] = 5
m1[2] = 7
Cancellation before conversion:
m1[0] = 2147483647
Empty input:
(empty)
All filtered:
(empty)
Overflow: rejected
```

## 时间与空间复杂度

设 `n` 为输入交易条数，`M` 为被计入的商户数，`H = windowHours`，`K` 为非空的商户与小时桶组合数，满足 `K <= min(n, M × H)`。

当给定的时间函数和普通哈希表操作为常数时间时，期望时间复杂度为 **O(n + K) = O(n)**。每条记录检查一次，最终范围校验或类型转换只访问非空桶。未排序输入中的任何一条记录都可能影响结果，因此最坏情况下精确解法必须读遍全部 `n` 条记录，在这一输入模型下已达渐近最优。[Java HashMap 文档](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/HashMap.html)说明了常数时间操作所依赖的哈希分布假设。

更精确地说，如果共有 `c` 条记录到达时间函数，单次调用耗时 `T`，总时间为 **O(n + cT + K)**。上述主复杂度假定时间戳和金额为机器字长、标识符长度有界；任意长度标识符或任意精度算术都会引入各自的处理开销。Java 版本会同时捕获 64 位累加溢出和超出最终 `Integer` 范围的溢出。

除外部已传入的输入列表外，哈希表占用 **O(K)** 空间。Java 版本短暂同时持有宽整数汇总表和转换后的结果表，两张规模与 `K` 成正比的表加起来依然是 O(K) 空间。如果为每个商户改用定长 `H` 元素数组，即便大多数桶为空也会占用 O(MH) 空间。在原题固定 24 小时窗口下 O(MH) 简化为 O(M)，但保留 `H` 能把通用情形表达清楚。

## 生产环境追问：围绕真实报表契约做优化

**输入规模增长时改为流式增量读取。** 面试从内存里已经解析好的列表开始；在生产批处理任务中，解析器可以把记录直接喂给累加器，省去把全部输入拷贝一份进内存的额外 O(n) 空间。分桶状态本身仍需 O(K) 内存；商户基数极高时可能需要分区聚合或溢写到磁盘。但小批量任务没必要硬上分布式系统。

**按数据密度选择存储结构。** 对于有界且稠密的窗口，用数字桶键和按商户分配的定长数组可以减少对象分配开销，只在 API 边界再转成字符串键。数组属于常数因子层面的工程权衡，同时伴随 O(MH) 的分配与物化开销；当窗口较大或商户活跃稀疏时，稀疏哈希表依然更合适。应实测吞吐和分配开销，而不是凭空宣称提速。

**保持窗口对齐语义。** 如果时间函数按每次查询的 `currentTime` 计算相对经过小时，那么 08:30 查询时的 `"0"` 号桶覆盖的是距今不足 1 小时的交易，边界在 07:30。仅靠 07:00–08:00 的自然整点汇总无法无损拼出这个精确分桶。简单的 24 槽自然整点环形缓冲区只在兼容的固定整点对齐契约下才精确。若要支持任意时刻查询，必须保留足够细的时间戳、维护更细粒度的状态，或者明确放宽报表精度。相对小时差键还会随时间推移不断右移，直接原样持久化昨天的 `"0"` 号桶是错误的。

**明确状态更新、过期与迟到数据。** 线上时间窗口服务必须淘汰过期贡献、处理乱序到达，并定义结果何时最终定型。如果一笔交易从待处理变为已完成，或者已完成记录被更正或冲销，需要只应用一次对应的状态转移或差值，重放已完成的快照绝不能把金额再加一遍。去重需要真实的交易唯一标识与版本策略，并让状态保留期覆盖重放时间窗；仅靠 TTL 的去重缓存过期后无法保证正确性。[Flink 的窗口文档](https://nightlies.apache.org/flink/flink-docs-stable/docs/dev/datastream/operators/windows/)说明了事件时间推进与允许迟到（allowed lateness），这些配置决定如何处理迟到记录，而不能让缺失事件提前到达。

**按商户分区归属并保证报表一致性。** 按商户分区能让单个所有者更新该商户状态，免去共享全局表。热点商户可以做局部预聚合，再在同一报表截止点汇总；故障恢复则需要协调检查点或其他幂等的状态/输出协议。仅仅把哈希表换成并发计数器并不能提供一致的报表快照：Java 的 [`LongAdder.sum()`](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/atomic/LongAdder.html#sum()) 在并发更新期间并不是原子快照。必须明确报表允许近似值、绑定统一截止点，还是要求事务一致性。

**把金额语义和可观测性落到实处。** 当合理总额可能超出 `Integer` 时放宽公开返回类型；使用整数最小货币单位或约定的高精度小数表示，并且严格隔离不同币种。监控被拒绝的输入、重复抑制次数、迟到事件、处理延迟、活跃桶数量、热点商户和溢出错误，在系统扩容的同时守住聚合语义的准确性。

## 面试口述总结

“我维护一个嵌套哈希表，外层按商户 ID 分组，内层以给定函数返回的整数小时差的字符串形式为键。遍历时跳过非已完成记录、未来时间戳以及超出参数化窗口的小时差，每条合格交易只更新一个桶。整份输入只扫描一遍，最后校验最终总额的整数范围，只返回有数据落入的桶。在给定时间函数和哈希操作为常数时间的假设下，期望时间为 O(n)，空间为 O(K)。”
