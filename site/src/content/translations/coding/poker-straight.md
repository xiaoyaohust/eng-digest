---
title: "判断扑克顺子"
description: "用集合检查点数是否重复，再用最大和最小点数的差判断顺子。处理 A 的两种取值，附可运行的 Java 和 Python 解法。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/poker-straight.zh-CN.png"
  alt: "判断扑克顺子。10、J、Q、K、A 中的 A 取 14，A、2、3、4、5 中的 A 取 1。"
  width: 1200
  height: 627
---

顺子要用上手里的每张牌，每张只用一次。只要点数互异，看最小点数和最大点数差多少，就能判断中间有没有缺牌。只有 A 的取值可以在两次检查之间调整。

## 题目

从一副标准扑克牌中抽出五张，判断这些牌的点数能否组成顺子。牌可以按任意顺序传入。推广后，输入是长度为 `n` 的数组，返回布尔值，表示这 `n` 张牌能否组成一段连续的点数。

输入可以是牌面，也可以是已经映射好的整数。数字牌沿用牌面数值，`J`、`Q`、`K` 分别映射为 `11`、`12`、`13`。先把 A 当作 `14`，这样 `10 J Q K A` 就是顺子。如果检查失败，再把 A 当作 `1`，就能识别 `A 2 3 4 5` 这样的轮子顺。一手牌中的 A 只能取一个值，所以 `Q K A 2 3` 不成立。顺子中的点数必须互异，与花色无关。输入带花色时，只取点数。本题使用没有大小王的牌组。

<figure>
  <a href="/images/coding/poker-straight/ace-runs-zh.svg" title="查看原图"><img src="/images/coding/poker-straight/ace-runs-zh.svg" width="640" height="536" loading="lazy" decoding="async" alt="10、J、Q、K、A 中的 A 取 14，A、2、3、4、5 中的 A 取 1，两组都是顺子。Q、K、A、2、3 试图绕过 A 接到低点数，因此不成立。" /></a>
  <figcaption>图 1. A 可以接在连续点数的任意一端。一段顺子不能绕过 A，把高点数和低点数接起来。</figcaption>
</figure>

## 先看固定五张牌的做法

如果恰好有五张牌，可以排序，排除重复点数，再检查 `max - min == 4`。排序后的判断也很好记，相邻点数要依次加一。如果 A 取高值时没通过，就用低值再做同样的检查。推广到 `n` 张手牌，比较排序需要 `O(n log n)` 时间。

标准牌组有 13 种不同的点数。可以用长度为 13 的布尔数组记录哪些点数已经出现，A 无论取高值还是低值，都用同一个位置。如果固定五张牌，排序和扫描都只需要常数时间。通用解法从输入数组取得手牌长度，每张牌只处理常数次。

## 用集合查重，再检查跨度

1. 用牌面表把牌面转成点数。牌面可以用大写或小写，前面或后面可以带一个花色字母 `S`、`H`、`D` 或 `C`。例如，`SA`、`H10` 和 `10H` 分别得到 `14`、`10` 和 `10`。
2. 扫描一遍点数，验证每个值是否合法，将它放入集合，并记录最小值和最大值。集合里的点数少于 `n` 个，直接返回失败。如果同时出现 `1` 和 `14`，也要返回失败，因为它们是两张点数相同的 A。
3. 如果 `max - min == n - 1`，返回 `true`。例如 `10 J Q K A`，点数范围是 10 到 14，跨度为 4。
4. 如果集合里有取值为 `14` 的 A，再扫描一遍手牌，只在局部变量里把这个点数读作 `1`。重新计算两端，返回跨度是否等于 `n - 1`。例如 `A 2 3 4 5`，第一次的跨度为 12，调整后为 4。调用方传入的数组保留原来的顺序和数值。如果第一次检查失败且手里没有取值为 14 的 A，返回 `false`。

<figure>
  <a href="/images/coding/poker-straight/linear-scan-zh.svg" title="查看原图"><img src="/images/coding/poker-straight/linear-scan-zh.svg" width="640" height="652" loading="lazy" decoding="async" alt="把牌面映射成点数，用集合排除重复，再检查跨度是否等于 n 减 1。第一次检查失败且有 14 时，把它当成 1 再查一次，否则返回 false。" /></a>
  <figcaption>图 2. 检查跨度时使用输入长度。只有第一次检查失败，而且手里有取值为 14 的 A，才需要再扫一遍。</figcaption>
</figure>

从 `min` 到 `max` 的闭区间一共有 `max - min + 1` 个整数位置。如果恰有 `n` 个位置，`n` 个互异的点数就必须把它们全填满，中间没有空位。反过来，一段包含 `n` 个点数的顺子的跨度也一定是 `n - 1`。排除重复的 A 后，把 `14` 改读成 `1` 不会产生重复点数，因此第二次检查也适用同样的推理。

## 确认边界情况

<div class="table-scroll" role="region" aria-label="顺子判断的默认规则和追问规则" tabindex="0">

| 输入或要求 | 情况 A，代码采用 | 情况 B，面试追问 |
| --- | --- | --- |
| 缺少输入或空数组 | `null`、`None` 和空数组都返回 `false`。 | 将空序列视为连续，空数组返回 `true`。 |
| 只有一张合法牌 | 返回 `true`。单个点数没有空位。 | 沿用同一规则。 |
| 输入中的 A 已经是 `1` | 保留低值。`[1, 2, 3, 4, 5]` 通过。同时出现 `1` 和 `14` 时，A 的点数重复，检查失败。 | 沿用同一规则。 |
| 未知点数 | `"Joker"` 等牌面和 `0`、`15` 等整数返回 `false`。`1` 合法，表示取低值的 A。 | 对非法输入抛出参数异常。 |
| 大小王作万能牌 | 按普通牌组的规则检查。任何牌都不能作万能牌。 | 用 `0` 表示王，让王填补缺少的点数。 |
| 输出 | 返回布尔值。 | 保持同样的返回类型。 |

</div>

如果追问允许大小王，先选定 A 的取值方式，单独数出王的张数。对于最多 13 张的手牌，非王点数必须互异，跨度还要满足 `max - min <= n - 1`。这样可以用一段合法的 `n` 个点数容纳所有非王牌，剩余位置由王补齐。如果全是王，可以任选一段长度为 `n` 的合法点数。

## 时间和空间复杂度

设 `n` 为手牌张数。通用算法的**期望时间复杂度为 `O(n)`**。支持的牌面最多三个字符，因此解析每张牌只需常数时间。哈希集合的插入和查询平均只需常数时间，每张牌更新两端也只需常数时间。把 A 当低值重试，最多再扫一遍。遇到合法的手牌可能需要读完每张牌，所以线性时间已经最优。手牌长度可变时，比较排序的基线做法需要 `O(n log n)` 时间。

实现的**额外空间复杂度为 `O(n)`**。集合最多保存 `n` 个点数，从牌面转换的方法还会创建一个保存 `n` 个映射结果的数组。把 A 当低值重试只需要几个局部变量，整个过程没有递归。对固定牌组，可以用长度为 13 的表直接记录点数，使额外空间为常数。下方代码用集合记录已见点数。

## Java 解法

保存为 `PokerStraightSolver.java`，用 `javac PokerStraightSolver.java` 编译，再用 `java PokerStraightSolver` 运行。

```java
import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public class PokerStraightSolver {
    private static final int ACE_LOW = 1;
    private static final int ACE_HIGH = 14;
    private static final String SUITS = "SHDC";

    private static final Map<String, Integer> RANKS = Map.ofEntries(
        Map.entry("2", 2), Map.entry("3", 3), Map.entry("4", 4),
        Map.entry("5", 5), Map.entry("6", 6), Map.entry("7", 7),
        Map.entry("8", 8), Map.entry("9", 9), Map.entry("10", 10),
        Map.entry("J", 11), Map.entry("Q", 12), Map.entry("K", 13),
        Map.entry("A", ACE_HIGH)
    );

    public boolean isStraight(int[] ranks) {
        // --- Reject missing or empty input ---
        if (ranks == null || ranks.length == 0) {
            return false;
        }

        // --- Validate ranks and track the span ---
        int n = ranks.length;
        Set<Integer> seen = new HashSet<>();
        int min = ACE_HIGH;
        int max = ACE_LOW;
        for (int rank : ranks) {
            if (rank < ACE_LOW || rank > ACE_HIGH) {
                return false;
            }
            seen.add(rank);
            min = Math.min(min, rank);
            max = Math.max(max, rank);
        }

        // --- Reject duplicate ranks, including two encodings of Ace ---
        boolean hasHighAce = seen.contains(ACE_HIGH);
        if (seen.size() != n || (hasHighAce && seen.contains(ACE_LOW))) {
            return false;
        }

        // --- Check the original span ---
        if (max - min == n - 1) {
            return true;
        }
        if (!hasHighAce) {
            return false;
        }

        // --- Retry with Ace low without changing the input ---
        min = ACE_HIGH;
        max = ACE_LOW;
        for (int rank : ranks) {
            int value = rank == ACE_HIGH ? ACE_LOW : rank;
            min = Math.min(min, value);
            max = Math.max(max, value);
        }
        return max - min == n - 1;
    }

    public boolean isStraight(String[] labels) {
        // --- Map each label, ignoring a single suit prefix or suffix ---
        if (labels == null) {
            return false;
        }
        int[] ranks = new int[labels.length];
        for (int i = 0; i < labels.length; i++) {
            String label = labels[i];
            if (label == null || label.isEmpty() || label.length() > 3) {
                return false;
            }
            String rankLabel = label.toUpperCase(Locale.ROOT);
            if (SUITS.indexOf(rankLabel.charAt(0)) >= 0) {
                rankLabel = rankLabel.substring(1);
            } else if (SUITS.indexOf(rankLabel.charAt(rankLabel.length() - 1)) >= 0) {
                rankLabel = rankLabel.substring(0, rankLabel.length() - 1);
            }
            Integer rank = RANKS.get(rankLabel);
            if (rank == null) {
                return false;
            }
            ranks[i] = rank;
        }

        // --- Apply the same rank rules to the mapped input ---
        return isStraight(ranks);
    }

    public static void main(String[] args) {
        PokerStraightSolver solver = new PokerStraightSolver();

        // Ace is high in the Broadway straight.
        System.out.println("case=ace-high result=" +
            solver.isStraight(new String[]{"10", "J", "Q", "K", "A"}));
        // Ace falls to 1 in the wheel.
        System.out.println("case=ace-low result=" +
            solver.isStraight(new String[]{"A", "2", "3", "4", "5"}));
        // The face cards add consecutive ranks.
        System.out.println("case=face-cards result=" +
            solver.isStraight(new String[]{"9", "10", "J", "Q", "K"}));
        // Repeated queens invalidate the hand.
        System.out.println("case=duplicate result=" +
            solver.isStraight(new String[]{"10", "J", "Q", "Q", "K"}));
        // A straight cannot wrap around Ace.
        System.out.println("case=wraparound result=" +
            solver.isStraight(new String[]{"Q", "K", "A", "2", "3"}));
        // A missing rank breaks the run.
        System.out.println("case=gap result=" +
            solver.isStraight(new int[]{2, 3, 4, 5, 7}));
        // Three cards in any order can form a straight.
        System.out.println("case=three-cards result=" +
            solver.isStraight(new int[]{9, 7, 8}));
        // A four card hand missing King still has a gap.
        System.out.println("case=four-cards-gap result=" +
            solver.isStraight(new String[]{"10", "J", "Q", "A"}));
        // A single valid card is a straight under Case A.
        System.out.println("case=single-ace result=" +
            solver.isStraight(new String[]{"A"}));
        // An empty hand is false under Case A.
        System.out.println("case=empty result=" + solver.isStraight(new int[]{}));
        // Missing integer input is false.
        System.out.println("case=null-ranks result=" + solver.isStraight((int[]) null));
        // Missing label input is false.
        System.out.println("case=null-labels result=" + solver.isStraight((String[]) null));
        // Integer ranks can use a high Ace as given.
        System.out.println("case=integer-high result=" +
            solver.isStraight(new int[]{10, 11, 12, 13, 14}));
        // A high integer Ace can be read as low on the second pass.
        int[] wheel = {14, 2, 3, 4, 5};
        int[] before = wheel.clone();
        System.out.println("case=integer-retry result=" + solver.isStraight(wheel));
        // The successful Ace retry leaves the caller's array unchanged.
        System.out.println("case=input-unchanged result=" + Arrays.equals(wheel, before));
        // An Ace supplied as 1 is already low.
        System.out.println("case=integer-low result=" +
            solver.isStraight(new int[]{1, 2, 3, 4, 5}));
        // The two representations of Ace still represent one rank.
        System.out.println("case=two-aces result=" +
            solver.isStraight(new int[]{1, 14, 2, 3, 4}));
        // The default rules reject a joker label.
        System.out.println("case=joker result=" + solver.isStraight(new String[]{"Joker"}));
        // Zero is not a wild card.
        System.out.println("case=zero result=" + solver.isStraight(new int[]{0, 2, 3}));
        // Fifteen is outside the rank range.
        System.out.println("case=out-of-range result=" + solver.isStraight(new int[]{15}));
        // Suits may be prefixes or suffixes, and case does not matter.
        System.out.println("case=suited-labels result=" +
            solver.isStraight(new String[]{"sA", "h10", "jD", "qc", "KS"}));
        // Different suits do not make duplicate ranks distinct.
        System.out.println("case=suited-duplicate result=" +
            solver.isStraight(new String[]{"H10", "10D"}));
    }
}
```

## Python 解法

保存为 `poker_straight.py`，用 `python3 poker_straight.py` 运行。

```python
class PokerStraightSolver:
    ACE_LOW = 1
    ACE_HIGH = 14
    SUITS = "SHDC"
    RANKS = {
        "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
        "7": 7, "8": 8, "9": 9, "10": 10,
        "J": 11, "Q": 12, "K": 13, "A": ACE_HIGH,
    }

    def is_straight(self, ranks):
        # --- Reject missing or empty input ---
        if not ranks:
            return False

        # --- Validate ranks and track the span ---
        n = len(ranks)
        seen = set()
        min_rank = self.ACE_HIGH
        max_rank = self.ACE_LOW
        for rank in ranks:
            if type(rank) is not int or not self.ACE_LOW <= rank <= self.ACE_HIGH:
                return False
            seen.add(rank)
            min_rank = min(min_rank, rank)
            max_rank = max(max_rank, rank)

        # --- Reject duplicate ranks, including two encodings of Ace ---
        has_high_ace = self.ACE_HIGH in seen
        if len(seen) != n or (has_high_ace and self.ACE_LOW in seen):
            return False

        # --- Check the original span ---
        if max_rank - min_rank == n - 1:
            return True
        if not has_high_ace:
            return False

        # --- Retry with Ace low without changing the input ---
        min_rank = self.ACE_HIGH
        max_rank = self.ACE_LOW
        for rank in ranks:
            value = self.ACE_LOW if rank == self.ACE_HIGH else rank
            min_rank = min(min_rank, value)
            max_rank = max(max_rank, value)
        return max_rank - min_rank == n - 1

    def is_straight_labels(self, labels):
        # --- Map each label, ignoring a single suit prefix or suffix ---
        if labels is None:
            return False
        ranks = []
        for label in labels:
            if not isinstance(label, str) or not label or len(label) > 3:
                return False
            rank_label = label.upper()
            if rank_label[0] in self.SUITS:
                rank_label = rank_label[1:]
            elif rank_label[-1] in self.SUITS:
                rank_label = rank_label[:-1]
            rank = self.RANKS.get(rank_label)
            if rank is None:
                return False
            ranks.append(rank)

        # --- Apply the same rank rules to the mapped input ---
        return self.is_straight(ranks)


if __name__ == "__main__":
    solver = PokerStraightSolver()

    # Ace is high in the Broadway straight.
    print("case=ace-high result=%s" %
          str(solver.is_straight_labels(["10", "J", "Q", "K", "A"])).lower())
    # Ace falls to 1 in the wheel.
    print("case=ace-low result=%s" %
          str(solver.is_straight_labels(["A", "2", "3", "4", "5"])).lower())
    # The face cards add consecutive ranks.
    print("case=face-cards result=%s" %
          str(solver.is_straight_labels(["9", "10", "J", "Q", "K"])).lower())
    # Repeated queens invalidate the hand.
    print("case=duplicate result=%s" %
          str(solver.is_straight_labels(["10", "J", "Q", "Q", "K"])).lower())
    # A straight cannot wrap around Ace.
    print("case=wraparound result=%s" %
          str(solver.is_straight_labels(["Q", "K", "A", "2", "3"])).lower())
    # A missing rank breaks the run.
    print("case=gap result=%s" % str(solver.is_straight([2, 3, 4, 5, 7])).lower())
    # Three cards in any order can form a straight.
    print("case=three-cards result=%s" % str(solver.is_straight([9, 7, 8])).lower())
    # A four card hand missing King still has a gap.
    print("case=four-cards-gap result=%s" %
          str(solver.is_straight_labels(["10", "J", "Q", "A"])).lower())
    # A single valid card is a straight under Case A.
    print("case=single-ace result=%s" % str(solver.is_straight_labels(["A"])).lower())
    # An empty hand is false under Case A.
    print("case=empty result=%s" % str(solver.is_straight([])).lower())
    # Missing integer input is false.
    print("case=null-ranks result=%s" % str(solver.is_straight(None)).lower())
    # Missing label input is false.
    print("case=null-labels result=%s" % str(solver.is_straight_labels(None)).lower())
    # Integer ranks can use a high Ace as given.
    print("case=integer-high result=%s" %
          str(solver.is_straight([10, 11, 12, 13, 14])).lower())
    # A high integer Ace can be read as low on the second pass.
    wheel = [14, 2, 3, 4, 5]
    before = wheel.copy()
    print("case=integer-retry result=%s" % str(solver.is_straight(wheel)).lower())
    # The successful Ace retry leaves the caller's array unchanged.
    print("case=input-unchanged result=%s" % str(wheel == before).lower())
    # An Ace supplied as 1 is already low.
    print("case=integer-low result=%s" % str(solver.is_straight([1, 2, 3, 4, 5])).lower())
    # The two representations of Ace still represent one rank.
    print("case=two-aces result=%s" % str(solver.is_straight([1, 14, 2, 3, 4])).lower())
    # The default rules reject a joker label.
    print("case=joker result=%s" % str(solver.is_straight_labels(["Joker"])).lower())
    # Zero is not a wild card.
    print("case=zero result=%s" % str(solver.is_straight([0, 2, 3])).lower())
    # Fifteen is outside the rank range.
    print("case=out-of-range result=%s" % str(solver.is_straight([15])).lower())
    # Suits may be prefixes or suffixes, and case does not matter.
    print("case=suited-labels result=%s" %
          str(solver.is_straight_labels(["sA", "h10", "jD", "qc", "KS"])).lower())
    # Different suits do not make duplicate ranks distinct.
    print("case=suited-duplicate result=%s" %
          str(solver.is_straight_labels(["H10", "10D"])).lower())
```
