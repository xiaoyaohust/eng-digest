---
title: "统计最常一起购买的商品"
description: "精确统计购物篮商品对共现次数，按确定性规则打破平局，为每件商品找出最常搭配的伴随商品，附 Java 与 Python 实现。"
socialTitle: "统计最常一起购买的商品"
socialDescription: "购物篮去重配对计数、字典序平局处理与稀疏图复杂度分析。"
lang: zh-CN
draft: false
---

一个购物篮记录了一次购买中同时出现的商品。给定一批购物篮，找出与每件商品最常一起购买的另一件商品。核心工作在于把商品对数准；只要每件商品只需要一个第一名，根本用不上堆。

## 题目

给定一组购物篮，返回一个映射，将每个出现过的商品映射到与它最常共同购买的伴随商品。两件不同的商品出现在同一个购物篮中即算一次共现。

遵循以下规则：

- 同一个购物篮内，同一商品对至多计数一次。一单买三盒牛奶，对牛奶和面包依然只贡献一次共现。
- 不同的购物篮分别计数，哪怕内容完全相同。输入代表购买记录，不含用于按人去重的用户 ID。
- 商品不能作为自己的伴随商品。
- 如果多个伴随商品并列最高次数，选择字典序最小的标识符。
- 从未与其他商品一起出现过的商品也必须包含在结果里，Java 中对应 `null`，Python 中对应 `None`。没有观测到的零次配对不应作为推荐。
- 允许空购物篮；输入为空时返回空映射。不要修改输入集合。

商品标识符为非空字符串。比较区分大小写，按 Unicode 码点顺序进行，不引入区域设置规则或规范化。两份实现遵循相同的排序规则。空购物篮引用和非法标识符会被拒绝。

例如：

```text
[milk, bread, eggs]
[milk, bread]
[bread, butter]
[milk, eggs]
```

结果是：

```text
bread -> milk
butter -> bread
eggs -> milk
milk -> bread
```

`milk` 与 `bread` 共现两次，与 `eggs` 也共现两次。因为 `bread` 的字典序在 `eggs` 之前，平局由 `bread` 胜出。

## 算法：统计去重商品对，再选出每项最优搭配

维护一个嵌套哈希表：

```text
counts[item][companion] = number of baskets containing both
```

对每个购物篮，先用集合去掉重复商品，再把去重后的商品放进临时列表。对每一对下标 `i < j`，双向各加 1。这样每个无序商品对只遍历一次，同时每件商品都拥有自己完整的邻接计数表。

即便某个购物篮里只有一件去重后的商品，也要为它初始化邻接表，从而保留没有伴随商品的条目。

处理完所有购物篮后，扫描每件商品的邻居表，保留计数最大的候选，计数相同时按标识符打破平局。邻接表为空的商品保留无伴随标记。

这张嵌套哈希表本质上是一个用对称邻接表表示的带权无向图：商品是顶点，共现次数是边权，每件商品的答案就是与之相连的权重最大的边（辅以约定的平局规则）。

上面的例子对应下面这张图，每条连线代表一对商品，标签为共同出现的购物篮数。

```mermaid
graph LR
    B[bread] ---|2| M[milk]
    B ---|1| E[eggs]
    M ---|2| E
    B ---|1| U[butter]
```

## 示例推演

上面四个购物篮产生的非零无序商品对计数如下：

<div class="table-scroll" role="region" aria-label="购物篮商品对共现计数" tabindex="0">

| 商品对 | 同时包含两者的购物篮 | 最终计数 |
| --- | --- | --- |
| bread, milk | 第 1 个和第 2 个 | 2 |
| eggs, milk | 第 1 个和第 4 个 | 2 |
| bread, eggs | 第 1 个 | 1 |
| bread, butter | 第 3 个 | 1 |

</div>

`bread` 选择边权为 2 的 `milk`；`eggs` 同样选择 `milk`；`butter` 只有 `bread` 一个邻居；`milk` 有两条权重为 2 的边，按平局规则选出 `bread`。

对于像 `[milk, milk, bread]` 这样的购物篮，去重后只剩两件商品和一个商品对。少了这一步，重复的 `milk` 就会虚增计数甚至造出自己和自己的配对。

## 正确性说明

**计数是精确的。** 去重后每件商品在临时列表里只出现一次，`i < j` 双层循环恰好访问每对不同商品一次。双向更新给两端商品各自的视图都加上 1。遍历完所有购物篮后，表中记录的数值恰好等于包含该商品对的购物篮总数。

**每个出现过的商品都被覆盖。** 邻接表在枚举商品对之前就已初始化，因此单商品购物篮以及只包含同一商品多份拷贝的购物篮都不会遗漏。

**选出的答案严格符合规则。** 最终扫描过程中，当前最优解始终在已检查邻居中拥有最高计数，且在并列候选中标识符最小。逐个比较下一个邻居保持这一不变量；全部扫描结束后即得到所求答案。空邻接表自然对应无伴随商品。

## Java 实现

保存为 `CoPurchaseAnalyzer.java`，使用 Java 17 或更高版本运行。计数采用 `long`；所有状态都局限在方法内部，多次调用互不干扰。

Java 默认的 `String.compareTo` 按 UTF-16 代码单元比较。下面的 `compareIds` 辅助方法改为按 Unicode 码点比较，确保即使出现辅助平面 Unicode 字符，平局结果也与 Python 保持一致。如果商品 ID 只包含 ASCII 字符，直接用 `compareTo` 即可。详见 [Java String 文档](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/lang/String.html)。

```java
import java.util.*;

public class CoPurchaseAnalyzer {
    public Map<String, String> mostCoPurchased(List<List<String>> baskets) {
        Objects.requireNonNull(baskets, "Baskets must not be null");
        Map<String, Map<String, Long>> counts = new HashMap<>();

        // Count every distinct pair once per basket in both directions.
        for (List<String> basket : baskets) {
            Objects.requireNonNull(basket, "A basket must not be null");
            Set<String> unique = new HashSet<>();
            for (String item : basket) {
                if (item == null || item.isEmpty()) {
                    throw new IllegalArgumentException("Item IDs must be nonempty strings");
                }
                unique.add(item);
                counts.computeIfAbsent(item, key -> new HashMap<>());
            }
            List<String> items = new ArrayList<>(unique);
            for (int i = 0; i < items.size(); i++) {
                for (int j = i + 1; j < items.size(); j++) {
                    String a = items.get(i);
                    String b = items.get(j);
                    counts.get(a).merge(b, 1L, Long::sum);
                    counts.get(b).merge(a, 1L, Long::sum);
                }
            }
        }

        // Select the highest count, then the smallest identifier on a tie.
        Map<String, String> result = new HashMap<>();
        for (var entry : counts.entrySet()) {
            String best = null;
            long bestCount = -1;
            for (var neighbor : entry.getValue().entrySet()) {
                String candidate = neighbor.getKey();
                long count = neighbor.getValue();
                if (count > bestCount || (count == bestCount
                        && compareIds(candidate, best) < 0)) {
                    best = candidate;
                    bestCount = count;
                }
            }
            result.put(entry.getKey(), best);
        }
        return result;
    }

    private static int compareIds(String a, String b) {
        int i = 0, j = 0;
        while (i < a.length() && j < b.length()) {
            int left = a.codePointAt(i), right = b.codePointAt(j);
            if (left != right) {
                return Integer.compare(left, right);
            }
            i += Character.charCount(left);
            j += Character.charCount(right);
        }
        return Integer.compare(a.length() - i, b.length() - j);
    }

    public static void main(String[] args) {
        CoPurchaseAnalyzer analyzer = new CoPurchaseAnalyzer();
        record Example(String name, List<List<String>> baskets) {}
        List<Example> examples = List.of(
            // The original example includes a tie for milk.
            new Example("Original baskets", List.of(
                List.of("milk", "bread", "eggs"), List.of("milk", "bread"),
                List.of("bread", "butter"), List.of("milk", "eggs"))),
            // Repeated items count once; separate repeated baskets count again.
            new Example("Duplicates and repeated purchases", List.of(
                List.of("a", "a", "a", "b"), List.of("a", "c"), List.of("a", "c"))),
            // Empty and singleton baskets never create a zero-count partner.
            new Example("No companions", List.of(
                List.of(), List.of("solo", "solo"), List.of("other"))),
            // The last basket creates a tie after c previously led for a.
            new Example("A later tie", List.of(
                List.of("a", "b"), List.of("a", "c"),
                List.of("a", "c"), List.of("a", "b"))),
            // Separate groups do not create relationships across groups.
            new Example("Separate groups", List.of(List.of("a", "b"), List.of("c", "d"))),
            // No purchases means no observed products.
            new Example("Empty input", List.of())
        );
        for (Example example : examples) {
            System.out.println(example.name() + ":");
            Map<String, String> result = analyzer.mostCoPurchased(example.baskets());
            List<String> items = new ArrayList<>(result.keySet());
            items.sort(CoPurchaseAnalyzer::compareIds);
            for (String item : items) {
                String partner = result.get(item);
                System.out.println(item + " -> " + (partner == null ? "(none)" : partner));
            }
            if (result.isEmpty()) {
                System.out.println("(empty)");
            }
        }
    }
}
```

执行 `javac CoPurchaseAnalyzer.java` 和 `java CoPurchaseAnalyzer` 运行。

## Python 实现

Python 用集合去重、用字典记录邻居计数，且字符串比较原生采用 Unicode 码点顺序。两份实现都不会对购物篮排序，也不会修改调用方传入的列表。返回字典的迭代顺序不作约定，`main` 中排序键只是为了方便比对测试输出。

```python
from __future__ import annotations


class CoPurchaseAnalyzer:
    def most_co_purchased(self, baskets: list[list[str]]) -> dict[str, str | None]:
        if baskets is None:
            raise ValueError("Baskets must not be None")
        counts: dict[str, dict[str, int]] = {}

        # Count every distinct pair once per basket in both directions.
        for basket in baskets:
            if basket is None:
                raise ValueError("A basket must not be None")
            unique = set()
            for item in basket:
                if not isinstance(item, str) or not item:
                    raise ValueError("Item IDs must be nonempty strings")
                unique.add(item)
                counts.setdefault(item, {})
            items = list(unique)
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    a, b = items[i], items[j]
                    counts[a][b] = counts[a].get(b, 0) + 1
                    counts[b][a] = counts[b].get(a, 0) + 1

        # Select the highest count, then the smallest identifier on a tie.
        result: dict[str, str | None] = {}
        for item, neighbors in counts.items():
            best, best_count = None, -1
            for candidate, count in neighbors.items():
                if count > best_count or (count == best_count and candidate < best):
                    best, best_count = candidate, count
            result[item] = best
        return result


def main():
    analyzer = CoPurchaseAnalyzer()
    examples = [
        # The original example includes a tie for milk.
        ("Original baskets", [
            ["milk", "bread", "eggs"], ["milk", "bread"],
            ["bread", "butter"], ["milk", "eggs"]]),
        # Repeated items count once; separate repeated baskets count again.
        ("Duplicates and repeated purchases", [
            ["a", "a", "a", "b"], ["a", "c"], ["a", "c"]]),
        # Empty and singleton baskets never create a zero-count partner.
        ("No companions", [[], ["solo", "solo"], ["other"]]),
        # The last basket creates a tie after c previously led for a.
        ("A later tie", [["a", "b"], ["a", "c"], ["a", "c"], ["a", "b"]]),
        # Separate groups do not create relationships across groups.
        ("Separate groups", [["a", "b"], ["c", "d"]]),
        # No purchases means no observed products.
        ("Empty input", []),
    ]
    for name, baskets in examples:
        print(f"{name}:")
        result = analyzer.most_co_purchased(baskets)
        for item in sorted(result):
            partner = result[item]
            print(f"{item} -> {partner if partner is not None else '(none)'}")
        if not result:
            print("(empty)")


if __name__ == "__main__":
    main()
```

使用 Python 3.9 或更高版本运行：`python3 co_purchase_analyzer.py`。

## 预期输出

两份程序都会打印：

```text
Original baskets:
bread -> milk
butter -> bread
eggs -> milk
milk -> bread
Duplicates and repeated purchases:
a -> c
b -> a
c -> a
No companions:
other -> (none)
solo -> (none)
A later tie:
a -> b
b -> a
c -> a
Separate groups:
a -> b
b -> a
c -> d
d -> c
Empty input:
(empty)
```

## 复杂度分析

设：

- `N` 为购物篮总数（包含空篮）。
- `R` 为原始商品条目总数（包含篮内重复项）。
- `m_i` 为第 `i` 个购物篮中去重后的商品数。
- `P = Σ m_i(m_i - 1) / 2` 为所有购物篮中的商品对出现总次数。
- `U` 为不同商品总数，`E` 为至少共现过一次的不同无序商品对数量。

**期望时间复杂度：`O(N + R + P + U + E)`，化简为 `O(N + R + P)`。** 去重过程读取全部 `R` 条记录；枚举商品对为 `P` 次共现各做两次计数更新；最终扫描访问 `U` 件商品和 `2E` 条邻接记录。由于 `U ≤ R` 且 `E ≤ P`，最终扫描不改变渐近上界。该复杂度也可等价写作 `O(N + R + Σ m_i²)`。

保留 `R` 很必要：一个装了一百万份同一商品的购物篮没有任何商品对，但每条记录仍必须读过一遍。保留 `N` 则覆盖全部为空购物篮的输入。

**辅助空间：`O(U + E)` 条记录**（含返回结果）。每条无向边双向各存一次，只多出常数因子。当前购物篮的临时集合和列表最多占 `O(U)` 空间，并在下一个购物篮时被替换。在稠密商品图中，`E` 可能与 `U²` 同阶，最坏空间为 `O(U²)`；稀疏购物篮则无需分配稠密矩阵。

上述界限假定哈希操作期望为常数时间且标识符长度有界。哈希冲突会影响实际运行时间，[Java HashMap 文档](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/HashMap.html)说明了相关哈希假设。若标识符最大长度为 `L`，计算哈希、判等与平局比较会给对应操作引入 `O(L)` 因子。Python 使用的容器详见 [set 与 dict 文档](https://docs.python.org/3/library/stdtypes.html#set-types-set-frozenset)。按惯例，本分析将计数器视为机器字长数值；Python 整数可以按需超出这一范围。

示例程序里为了方便打印所做的排序会额外带来每次测试 `O(U log U)` 的标识符比较，排序并不属于核心分析方法。

## 这里的“最优”意味着什么

这是面试中标准的精确、稀疏配对计数解法。它避免了为每件商品反复重扫全部购物篮，只存储实际出现过的关系，并且只扫描每个邻居一次就选出答案。虽然可以在更新计数时顺便维护当前第一名以省去最后一遍扫描，但这并不会改变渐近时间复杂度。

商品对枚举的代价属于这套计数策略本身，而不是“只找最常搭配单品”这一问题的通用下界。例如，如果一共只有一个购物篮，所有商品对的计数都是 1，只需找出字典序最小的两件商品就能在线性时间内给出所有答案。完全相同的重复购物篮也可以先合并分组，再按份数加权更新商品对计数。不要断言任何精确算法都必须逐篮枚举每一对商品。

对于通用面试场景，除非面试官额外给出特殊结构、内存限制或工作负载要求，哈希表解法就是很好的起点。

## 面试追问

**只查询某一件目标商品。** 扫描每个购物篮一次，判断是否包含目标商品，仅当包含时才对篮内其他去重商品计数。这样省去了与目标商品无关的配对枚举，期望时间为 `O(N + R)`，额外空间为 `O(U)`。

**返回前 K 个最常搭配商品。** 保留配对计数，然后用大小为 `K` 的堆或排序为每件商品选出前 `K` 个邻居。需提前明确平局规则以及邻居不足 `K` 个时的返回方式。

**超大规模输入。** 先把字符串标识符映射为整数 ID 以减少重复字符串处理。配对计数器可以按商品对键分片并在多台工作机上汇总。超大购物篮依然会产生海量商品对；采样或剔除高频常规商品会改变精确计数契约，必须先与需求方达成一致。

**“最佳”的业务含义。** 本题按原始共现次数排序，既不衡量购买一件商品是否因果驱动了另一件商品的购买，也不衡量扣除整体热度之后某对商品的关联是否异常显著。改变这一目标就需要换成相应的评分指标。
