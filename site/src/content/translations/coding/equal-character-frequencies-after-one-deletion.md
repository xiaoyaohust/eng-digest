---
title: "删除一个字符后能否让频次相等"
description: "先判断各字符的频次是否相同，再推导恰好删除一次时的完整判定规则。附线性时间的 Java 和 Python 解法。"
socialTitle: "删除一个字符后频次能相等吗"
socialDescription: "至多记录两种频次，就能判断恰好删除一个字符后，剩余字符的频次能否相等。"
lang: zh-CN
draft: false
---

`"abc"` 和 `"abcabc"` 的字符频次都相等。从 `"abc"` 中删掉一个字符，剩下两个字符仍各出现一次。从 `"abcabc"` 中删掉一个，剩余频次却会变成 `[1, 2, 2]`。两个字符串原本都平衡，删除后的结果取决于这次操作是让某种字符完全消失，还是只减少它的频次。

## 题目

给定一个字符串 `s`，实现两个函数。

1. 判断 `s` 中每种实际出现的字符，其出现次数是否都相同。
2. 判断能否在任意位置**恰好删除一次出现**，使剩余各种字符的出现次数相同。某种字符的次数降到零后，就不再参与比较。

输入是合法的字符串，按 Unicode 码点区分字符，大小写分开统计。一个由多个码点组成的视觉字符，会按多个单位计算。约定空字符串是平衡的，因为其中没有两个频次互相冲突，但它没有可以删除的位置。按此约定，只有一个字符的字符串在两问中都返回 `true`。如果面试官要求删除后非空，第二问先拒绝码点数小于二的输入即可，其余情况照旧。

<div class="table-scroll" role="region" aria-label="删除前和恰好删除一次后的字符频次示例" tabindex="0">

| 输入 | 当前是否平衡 | 删除一次后能否平衡 | 原因 |
| --- | --- | --- | --- |
| `"abc"` | 是 | 是 | 每种字符都只出现一次，删谁都可以。 |
| `"abcabc"` | 是 | 否 | 无论删谁，剩余频次都是 `[1, 2, 2]`。 |
| `"aab"` | 否 | 是 | 删掉 `b` 只剩一种字符，或者删一个 `a` 让两种字符都只出现一次。 |
| `"aabbccc"` | 否 | 是 | 删一个 `c`，让它的频次从三降到二。 |
| `"aaabbbccc"` | 是 | 否 | 无论删谁，剩余频次都是 `[2, 3, 3]`。 |
| `"aaa"` | 是 | 是 | 删除后剩下的全是 `a`。 |
| `"aabbc"` | 否 | 是 | 删掉唯一的 `c`，另两种字符都出现两次。 |
| `"aabbcd"` | 否 | 否 | 两种频次各对应两种字符，删除一次无法消去其中一组。 |

</div>

## 只统计一遍字符频次

第一问建立一张从字符到次数的映射。取一个频次作为目标，检查其他频次是否都与它相同。`"abcabc"` 的映射里，三种字符的次数都是二，所以返回真。`"aab"` 的两个次数分别是二和一，所以返回假。

第二问如果枚举每个位置，实际删除后重新计数，最坏时间是平方级。删除同一种字符的任意一次出现，对频次的影响都一样。因此只需研究一个频次减一会发生什么。比如，`"aabbccc"` 的频次 `[2, 2, 3]` 可以归成两个桶 `{2: 2, 3: 1}`。键是频次，值是拥有该频次的字符种类数。

## 推导删除规则

被选中删除的字符以外，所有字符的频次都不变。如果删完能平衡，这些不变的字符原本就必须有一样的频次。因此原串最多只能有两种不同的正频次。扫描时一旦发现第三种，就可以返回 `false`。

**只有一种频次。** 如果只有一种字符，删一次后要么仍然只有这一种字符，要么变成空串。如果公共频次是一，被删的字符会消失，剩余次数仍全是一。如果有多种字符，且公共频次大于一，删掉一次后，就会留下一个更小的正频次，与其他字符的次数不同。

**有两种频次。** 记为 `low` 和 `high`。至少有一个桶只对应一种字符。如果两个桶都含多种字符，删一次后每个桶里都会留下一种未改动的字符，它们的频次仍不相同。对于只含一种字符的桶，有两种办法能让它消失。

- 如果低频是 1，并且只有一种字符具备这个频次，就删掉该字符的唯一一次出现。剩余字符的频次已经都是 `high`。
- 如果只有一种字符具备高频，且 `high - low == 1`，就删掉它的一次出现，让它加入低频桶。

这两条覆盖了所有可能。只要低频减过后还是正数，就不可能升到 `high`。高频本来就大于一，所以删一次也无法让这个字符彻底消失。满足任意一条规则时，都可以按规则中指定的方式删除。

## Java

用整数码点作键，借助 `Character.charCount` 按正确的步长直接读取原字符串，无需复制整个字符数组。两个公开方法共用一个计数方法。

```java
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

public class EqualCharacterFrequencies {
    private Map<Integer, Integer> characterCounts(String s) {
        Map<Integer, Integer> counts = new HashMap<>();
        for (int offset = 0; offset < s.length(); ) {
            int codePoint = s.codePointAt(offset);
            counts.merge(codePoint, 1, Integer::sum);
            offset += Character.charCount(codePoint);
        }
        return counts;
    }

    public boolean allEqualFrequency(String s) {
        Map<Integer, Integer> counts = characterCounts(s);
        if (counts.isEmpty()) {
            return true;
        }

        int target = counts.values().iterator().next();
        for (int frequency : counts.values()) {
            if (frequency != target) {
                return false;
            }
        }
        return true;
    }

    public boolean canEqualAfterRemovingOne(String s) {
        Map<Integer, Integer> counts = characterCounts(s);
        if (counts.isEmpty()) {
            return false;
        }

        // Record at most two frequencies and how many characters share each.
        Map<Integer, Integer> buckets = new HashMap<>();
        for (int frequency : counts.values()) {
            if (buckets.size() == 2 && !buckets.containsKey(frequency)) {
                return false;
            }
            buckets.merge(frequency, 1, Integer::sum);
        }

        int low = Collections.min(buckets.keySet());
        if (buckets.size() == 1) {
            return counts.size() == 1 || low == 1;
        }

        // Either remove a singleton or reduce the only highest count.
        int high = Collections.max(buckets.keySet());
        return (low == 1 && buckets.get(low) == 1)
            || (high - low == 1 && buckets.get(high) == 1);
    }

    public static void main(String[] args) {
        EqualCharacterFrequencies solver = new EqualCharacterFrequencies();
        String[] examples = {
            "abc",          // All characters are singletons. Either check passes.
            "abcabc",       // Equal repeated counts break after deletion.
            "aab",          // Either a singleton deletion or a high count reduction works.
            "aabbccc",      // Reduce the unique highest count.
            "aaabbbccc",    // Equal counts of three break after deletion.
            "aaa",          // A repeated single character remains balanced.
            "aabbc",        // Remove the only singleton.
            "aabbcd",       // Neither frequency belongs to only one character.
            "aabbcccc",     // The high count is two above the low count.
            "abbccc",       // Three different positive frequencies.
            "",             // Balanced, with no occurrence available to delete.
            "a",            // Deleting the only character leaves a balanced empty string.
            "ab",           // Deletion leaves one character.
            "😀😀"           // Each emoji is one code point.
        };

        for (String s : examples) {
            System.out.printf("\"%s\" -> %b, %b%n", s,
                solver.allEqualFrequency(s), solver.canEqualAfterRemovingOne(s));
        }
    }
}
```

## Python

`Counter` 直接统计各字符频次。第二张映射始终最多两项，对其键排序只需常数时间。

```python
from collections import Counter


class EqualCharacterFrequencies:
    def all_equal_frequency(self, s: str) -> bool:
        counts = Counter(s)
        target = next(iter(counts.values()), 0)
        return all(frequency == target for frequency in counts.values())

    def can_equal_after_removing_one(self, s: str) -> bool:
        counts = Counter(s)
        if not counts:
            return False

        # Record at most two frequencies and how many characters share each.
        buckets = {}
        for frequency in counts.values():
            if len(buckets) == 2 and frequency not in buckets:
                return False
            buckets[frequency] = buckets.get(frequency, 0) + 1

        if len(buckets) == 1:
            return len(counts) == 1 or 1 in buckets

        # Either remove a singleton or reduce the only highest count.
        low, high = sorted(buckets)
        return (low == 1 and buckets[low] == 1) or (
            high - low == 1 and buckets[high] == 1
        )


def main() -> None:
    solver = EqualCharacterFrequencies()
    examples = [
        "abc",        # All characters are singletons. Either check passes.
        "abcabc",     # Equal repeated counts break after deletion.
        "aab",        # Either a singleton deletion or a high count reduction works.
        "aabbccc",    # Reduce the unique highest count.
        "aaabbbccc",  # Equal counts of three break after deletion.
        "aaa",        # A repeated single character remains balanced.
        "aabbc",      # Remove the only singleton.
        "aabbcd",     # Neither frequency belongs to only one character.
        "aabbcccc",   # The high count is two above the low count.
        "abbccc",     # Three different positive frequencies.
        "",           # Balanced, with no occurrence available to delete.
        "a",          # Deleting the only character leaves a balanced empty string.
        "ab",         # Deletion leaves one character.
        "😀😀",        # Each emoji is one code point.
    ]

    for s in examples:
        equal = solver.all_equal_frequency(s)
        after_deletion = solver.can_equal_after_removing_one(s)
        print(f'"{s}" -> {str(equal).lower()}, {str(after_deletion).lower()}')


if __name__ == "__main__":
    main()
```

两段程序都先打印当前是否平衡，再打印删除一次后能否平衡。

```text
"abc" -> true, true
"abcabc" -> true, false
"aab" -> false, true
"aabbccc" -> false, true
"aaabbbccc" -> true, false
"aaa" -> true, true
"aabbc" -> false, true
"aabbcd" -> false, false
"aabbcccc" -> false, false
"abbccc" -> false, false
"" -> true, false
"a" -> true, true
"ab" -> true, true
"😀😀" -> true, true
```

## 时间与空间复杂度

对每个函数，设 `n` 是输入的码点数，`k` 是不同码点的种类数。使用哈希操作统计次数，期望耗时为 **O(n)**。之后至多检查 `k` 项，因此总时间是期望 **O(n)**。字符计数映射占 **O(k)** 辅助空间。第二问额外使用 **O(1)** 空间，因为无论输入有多少种频次，第二张映射始终只保存最多两项。

从读取输入的最坏情况看，这个时间界已经最优。第一问中，取一个长度足够、全由 `a` 组成的字符串，把任意位置改成 `b` 都会改变答案。第二问中，考虑由 `m` 个 `a` 和 `m + 1` 个 `b` 组成的字符串，其中 `m >= 3`，此时答案为 `true`。如果把任意一个 `a` 改成 `b`，两个频次变成 `m - 1` 和 `m + 2`，答案就变成 `false`。一个精确算法在该输入上必须读取全部 `m` 个 `a` 所在的位置，因此最坏情况有 **Ω(n)** 的时间下界。

如果题目保证字符表固定且很小，可以用每种字符占一格的数组替代哈希表。例如，英文小写字母表有 26 个位置。字符表大小固定时，辅助空间为 **O(1)**，最坏时间为 **O(n)**。这里的通用实现不依赖特定的字符表大小。
