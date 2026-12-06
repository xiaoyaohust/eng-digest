---
title: "Equal Character Frequencies After One Deletion"
description: "Check whether all character frequencies match and whether exactly one deletion can make them match. Derive the complete linear time solution in Java and Python."
socialTitle: "Equal Frequencies After One Deletion"
socialDescription: "Two small frequency buckets are enough to decide whether one mandatory deletion makes a string balanced."
date: 2026-12-06T18:32:41Z
difficulty: medium
patterns: [hash-map, counting, strings]
languages: [java, python]
tags: [hash-map, counting, strings, interview]
featured: true
draft: false
---

`"abc"` and `"abcabc"` are both balanced. Delete one character from `"abc"` and the two remaining characters still appear once each. Delete one from `"abcabc"` and the counts become `[1, 2, 2]`. The starting counts are equal in both strings, but the outcome depends on whether the deletion removes a whole character type or just reduces its count.

## Problem

Given a string `s`, write two functions.

1. Return whether every distinct character in `s` occurs the same number of times.
2. Return whether deleting **exactly one occurrence** can leave a string whose remaining distinct characters all occur the same number of times. Choose any position. A character whose count becomes zero is absent from the result.

Assume a valid string and compare Unicode code points. Uppercase and lowercase count separately. A visual character made from several code points is counted as several units. An empty string is balanced because no pair of counts disagrees, but it has no position to delete. A one character string therefore returns `true` for both functions under this convention. If the interviewer requires a nonempty remainder, reject any input with fewer than two code points in the second function. The other cases stay the same.

<div class="table-scroll" role="region" aria-label="Examples of equal frequencies with and without one deletion" tabindex="0">

| Input | Balanced now | Balanced after one deletion | Reason |
| --- | --- | --- | --- |
| `"abc"` | True | True | Every character occurs once, so any deletion works. |
| `"abcabc"` | True | False | Every deletion leaves counts `[1, 2, 2]`. |
| `"aab"` | False | True | Delete `b` to leave one character type, or an `a` to leave two counts of one. |
| `"aabbccc"` | False | True | Delete one `c` to turn its count from three into two. |
| `"aaabbbccc"` | True | False | The counts become `[2, 3, 3]` after any deletion. |
| `"aaa"` | True | True | The remaining occurrences are all `a`. |
| `"aabbc"` | False | True | Delete the only `c` to leave two counts of two. |
| `"aabbcd"` | False | False | Each of the two frequency groups contains two character types. One deletion cannot clear either group. |

</div>

## Count the characters once

For the first function, build a map from character to count. Take the first count as the target and compare every other count with it. For `"abcabc"`, the map contains three entries with count two, so the check succeeds. For `"aab"`, the values are two and one, so it fails.

For the second function, physically deleting each position and recounting gives a worst case quadratic algorithm. All occurrences of the same character have the same effect on the counts, so the follow up only needs to ask what happens when one count decreases by one. For `"aabbccc"`, the counts `[2, 2, 3]` produce two buckets, `{2: 2, 3: 1}`. The key is a frequency and the value is the number of distinct characters with that frequency.

## Derive the deletion rules

Every character except the one chosen for deletion keeps its original count. If the result is balanced, all these unchanged characters must already agree. This restricts the starting string to at most two different positive frequencies. The bucket scan can return `false` as soon as it sees a third.

**One frequency.** If there is just one distinct character, deleting an occurrence leaves a single character type or the empty string. If the common frequency is one, the deleted character disappears and every remaining count stays at one. With several character types and a common frequency greater than one, deletion leaves a smaller positive count beside unchanged counts, so it fails.

**Two frequencies.** Call them `low` and `high`. One of the buckets must consist of a single character type. If both contain several types, a deletion leaves an unchanged character in each bucket. Those two unchanged counts still disagree. For a bucket with a single type, there are two ways to make it disappear.

- If the low frequency is one and exactly one type has it, delete that type's only occurrence. All remaining types already have frequency `high`.
- If exactly one type has the high frequency and `high - low == 1`, delete one of its occurrences. Its count joins the low frequency bucket.

These cases cover every possible deletion. A positive low count can only decrease, so it cannot become `high`. A high count in this case is greater than one, so deleting once cannot remove the character type entirely. Each listed rule also supplies a deletion that succeeds.

## Java

Use integer code points as keys. Advancing by `Character.charCount` reads the original string without allocating a copy of its characters. The two public methods share one counting helper.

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

`Counter` builds the character map directly. The frequency map stays capped at two entries, so sorting its keys costs constant time.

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

Both programs print the current balance check first and the deletion check second.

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

## Time and space complexity

For each function, let `n` be the number of code points in the input and `k` the number of distinct code points. Counting takes expected **O(n)** time with hash operations. The later scan touches at most `k` counts, so the total is expected **O(n)**. Each character map uses **O(k)** auxiliary space. The follow up adds **O(1)** space because the second map never stores more than two entries, even when the input has many distinct frequencies.

The time bound is optimal in the worst case for inspecting an input string. In the first function, for strings of sufficiently large length, changing any one position of an all `a` string to `b` can change the answer. In the follow up, consider `m` copies of `a` and `m + 1` copies of `b`, with `m >= 3`. The answer is `true`. Changing any one of the `a` positions to `b` produces counts `m - 1` and `m + 2`, making it `false`. An exact algorithm must inspect all `m` of those positions on that input, which gives an **Ω(n)** lower bound.

If the interviewer guarantees a small fixed alphabet, an array with one slot per allowed character replaces the hash map. For example, a lowercase English alphabet has 26 slots. With a fixed alphabet the auxiliary space is **O(1)** and the scan gives worst case **O(n)** time. The generic implementations do not assume any alphabet size.
