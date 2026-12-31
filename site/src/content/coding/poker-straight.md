---
title: "Checking a Poker Straight"
description: "Check whether a poker hand forms a straight by tracking distinct ranks and their span. Handle both Ace values with runnable Java and Python solutions."
date: 2026-12-31T19:10:00Z
difficulty: easy
patterns: [hash-set, linear-scan, arrays]
languages: [java, python]
tags: [poker, hash-set, arrays, interview]
draft: false
socialImage:
  src: "/social/poker-straight.png"
  alt: "Checking a Poker Straight. The cards 10, J, Q, K, A use Ace as 14. The cards A, 2, 3, 4, 5 use Ace as 1."
  width: 1200
  height: 627
---

A straight uses every card in the hand exactly once. Once the ranks are distinct, the distance between the lowest and highest rank tells you whether anything is missing. The Ace is the only card whose value can change between checks.

## Problem statement

Draw five cards from a standard deck and determine whether their ranks can form a straight. The cards can arrive in any order. For the general version, accept an array of any length `n` and return a boolean indicating whether all its cards can form one consecutive run.

A card can be a rank label or an already mapped integer. Number cards keep their values, and `J`, `Q`, and `K` map to `11`, `12`, and `13`. First treat an Ace as `14`, which makes `10 J Q K A` a straight. If that fails, try the Ace as `1` to allow the wheel `A 2 3 4 5`. One Ace takes a single value for the whole hand, so `Q K A 2 3` fails. A straight has distinct ranks, regardless of suit. Ignore suits when reading a card. This problem uses a deck without jokers.

<figure>
  <a href="/images/coding/poker-straight/ace-runs-en.svg" title="View full size"><img src="/images/coding/poker-straight/ace-runs-en.svg" width="640" height="536" loading="lazy" decoding="async" alt="The rows 10 J Q K A and A 2 3 4 5 are valid with Ace as 14 and 1, respectively. Q K A 2 3 fails because it wraps around the Ace." /></a>
  <figcaption>Figure 1. The Ace can extend either end of a run. One run cannot wrap through the Ace from the high ranks to the low ranks.</figcaption>
</figure>

## Start with five cards

With exactly five cards, sort the ranks, reject duplicates, and check that `max - min == 4`. Sorting also gives an easy rule to remember. Each rank must be one more than its predecessor. If the high Ace fails, apply the same check with a low Ace. For a general hand of `n` cards, comparison sorting takes `O(n log n)` time.

The fixed deck has 13 distinct ranks. A boolean array with 13 slots can mark the ranks seen, using one slot for the Ace in either position. With exactly five cards, sorting and scanning both take constant time. The general solution takes the hand size from the array and reads each card only a constant number of times.

## Check distinct ranks and their span

1. Convert labels to ranks with the rank table. A label can be uppercase or lowercase, with an optional suit letter `S`, `H`, `D`, or `C` before or after the rank. For example, `SA`, `H10`, and `10H` give `14`, `10`, and `10`.
2. In one pass over the ranks, validate each value, insert it into a set, and track the minimum and maximum. If the set contains fewer than `n` ranks, reject the hand. Also reject a hand containing both `1` and `14`, since those values represent two cards of the same Ace rank.
3. If `max - min == n - 1`, return `true`. For `10 J Q K A`, the range is 10 through 14 and the span is 4.
4. If the set has Ace as `14`, scan the hand again and read that rank as `1` in a local variable. Recompute both endpoints and return whether the span is `n - 1`. For `A 2 3 4 5`, the first span is 12 and the new span is 4. The caller's array keeps its original order and values. If the first check failed and the hand has no high Ace, return `false`.

<figure>
  <a href="/images/coding/poker-straight/linear-scan-en.svg" title="View full size"><img src="/images/coding/poker-straight/linear-scan-en.svg" width="640" height="652" loading="lazy" decoding="async" alt="Map labels to ranks, reject duplicates with a set, and compare the span with n minus one. If the first span fails and 14 is present, treat it as 1 and check again. Otherwise return false." /></a>
  <figcaption>Figure 2. The span check uses the length of the input. A second scan is needed only if the first check fails and the hand contains a high Ace.</figcaption>
</figure>

The inclusive interval from `min` to `max` contains `max - min + 1` integer positions. If that number equals `n`, the `n` distinct ranks fill every position, so there can be no gap. Conversely, a consecutive run of `n` ranks has a span of `n - 1`. Once duplicate Aces are rejected, substituting `1` for `14` preserves distinctness, so the same argument applies to the retry.

## Confirm the edge cases

<div class="table-scroll" role="region" aria-label="Default and alternate poker straight rules" tabindex="0">

| Input or request | Case A, used in the code | Case B, interview follow-up |
| --- | --- | --- |
| Missing input or an empty array | Return `false` for `null`, `None`, and empty arrays. | Return `true` for an empty array by treating zero cards as vacuously consecutive. |
| One valid card | Return `true`. A single rank has no gap. | Keep the same rule. |
| Ace already given as `1` | Keep it low. `[1, 2, 3, 4, 5]` passes. A hand with both `1` and `14` repeats the Ace rank and fails. | Keep the same rule. |
| Unknown rank | Return `false` for labels such as `"Joker"` and integers such as `0` and `15`. The integer `1` is valid because it represents a low Ace. | Throw a parameter exception for invalid input. |
| Jokers as wild cards | Use the ordinary deck rules. No card acts as a wild card. | Allow `0` as a joker and use it to fill missing ranks. |
| Output | Return a boolean. | Keep the same return type. |

</div>

For the joker follow-up, choose an Ace interpretation and count the jokers separately. For a hand of at most 13 cards, the ordinary ranks must be distinct and their span must satisfy `max - min <= n - 1`. This means they fit inside a legal interval of `n` ranks, and the jokers fill its remaining positions. With only jokers, choose any legal run of length `n`.

## Time and space complexity

Let `n` be the number of cards. The general algorithm takes **expected `O(n)` time**. Label parsing is constant work per card because each accepted label is at most three characters. Hash set insertion and lookup take expected constant time, and updating the two endpoints takes constant time per card. Retrying with Ace low adds at most one scan. A valid hand may require reading every card, so linear time is optimal. The comparison sort baseline takes `O(n log n)` time when the hand size varies.

The implementation uses **`O(n)` extra space**. The set stores up to `n` ranks, and the label method creates an array of `n` mapped ranks. The Ace retry takes only a few local variables and there is no recursion. With the fixed deck, a rank table with 13 slots can track ranks directly in constant extra space. The code below tracks ranks in a set.

## Java solution

Save as `PokerStraightSolver.java`. Compile with `javac PokerStraightSolver.java` and run with `java PokerStraightSolver`.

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

## Python solution

Save as `poker_straight.py` and run with `python3 poker_straight.py`.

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
