---
title: "Merge K Sorted Key-Value Lists with Override"
description: "Merge k linked lists sorted by key, where a later list overrides an earlier one. A min-heap with same-key grouping solves it for any k, with runnable Java and Python code."
date: 2026-12-28
difficulty: medium
patterns: [heap, k-way-merge, linked-list]
languages: [java, python]
tags: [heap, priority-queue, linked-list, merge, interview]
draft: false
socialImage:
  src: "/social/merge-k-sorted-key-value-lists-with-override.png"
  alt: "Merge K Sorted Key-Value Lists with Override. Lists l0 and l2 both hold key 1. The min-heap pops both nodes, and the value 15 from the later list l2 goes to the output."
  width: 1200
  height: 630
---

Merging `k` sorted lists is a classic heap problem. This version adds one rule: when several lists contain the same key, the value from the latest list wins. Storage engines such as RocksDB do the same work when they merge sorted files, because a newer file overrides an older one. In an interview, the follow-up questions are usually about why you chose a min-heap, where exactly the override happens, and whether your code works for any `k`.

## Problem statement

You are given `k` singly linked lists. Each node holds a `(key, value)` pair, and each list is sorted by `key` in ascending order. Merge them into one list that is also sorted by `key` in ascending order.

The result contains each key once. If a key appears in more than one list, the list that comes later in the input overrides the earlier ones. In other words, the pair from the list with the largest `listIndex` is kept.

For example, with `k = 3`:

- `l0 = [(1,70),(3,20),(5,30)]`
- `l1 = [(2,40),(3,50)]`
- `l2 = [(1,15),(4,80),(5,90)]`
- `answer = [(1,15),(2,40),(3,50),(4,80),(5,90)]`

Three keys are in conflict. Key `1` gets `15` because `l2` overrides `l0`, key `3` gets `50` because `l1` overrides `l0`, and key `5` gets `90` because `l2` overrides `l0`.

The lists could also arrive as arrays. The algorithm stays the same, and the edge cases below show what changes in the code.

## Start with a small, fixed k

Suppose the interviewer says there are always two lists. Then you do not need a heap. Keep one pointer in each list, compare the two keys, and take the smaller one. If the keys are equal, take the value from the later list and move both pointers:

```java
// Fixed k = 2. Keys strictly increase inside each list, and later overrides earlier.
static PairNode mergeTwo(PairNode earlier, PairNode later) {
    PairNode dummy = new PairNode(0, 0, null);
    PairNode tail = dummy;
    while (earlier != null && later != null) {
        int key = Math.min(earlier.key, later.key);
        int value = later.key == key ? later.value : earlier.value;
        tail.next = new PairNode(key, value, null);
        tail = tail.next;
        if (earlier.key == key) earlier = earlier.next;
        if (later.key == key) later = later.next;
    }
    tail.next = earlier != null ? earlier : later; // At most one list still has nodes
    return dummy.next;
}
```

With three lists, the loop has three pointers. Take the smallest of the three keys, let the last list that has this key supply the value, and move every pointer that has this key.

For two or three lists this is a good answer. It is short, it needs no extra data structure, and each round costs only a few comparisons. Say this first, because it shows that you understand the merge itself.

## From a fixed k to any k

The fixed version writes `k` into the code. Three lists need three parameters, three pointers, and a longer chain of comparisons. For ten lists you would have to rewrite the method.

To make it general, turn the fixed parts into input:

- The parameters `l0`, `l1`, and `l2` become one argument, `lists`, of any length.
- The number of lists is `lists.size()` in Java and `len(lists)` in Python. The number 3 appears only in a test.
- The position of a list in the input, `listIndex`, decides which value wins.

One question is left: how do you find the smallest of `k` current keys quickly? Scanning all `k` pointers in every round works, but it costs `O(k)` per output pair. A min-heap finds the smallest key at its top and needs only `O(log k)` to remove or add an entry.

## Optimal algorithm: min-heap and same-key groups

The heap holds at most one entry per list: the first node that has not been merged yet, together with its `listIndex`. Since each list is sorted, the smallest remaining key overall must be one of these nodes.

1. Put the head of every non-empty list into the heap.
2. Read the key at the top of the heap and call it `curKey`.
3. Pop every entry whose key equals `curKey`. These entries form one group.
4. In this group, choose the entry with the largest `listIndex`, and append `(curKey, value)` to the result.
5. For every entry in the group, push the next node of its list, if there is one.
6. Repeat from step 2 until the heap is empty.

Step 5 has to advance the losing lists as well. If `l0` stayed at `(1,70)`, key `1` would come up again in the next round.

<figure>
  <a href="/images/coding/merge-k-sorted-key-value-lists-with-override/heap-round-en.svg" title="View full size"><img src="/images/coding/merge-k-sorted-key-value-lists-with-override/heap-round-en.svg" width="640" height="812" loading="lazy" decoding="async" alt="The first round of the merge. The heap holds the heads (1,70) from l0, (2,40) from l1, and (1,15) from l2. The current key is 1, so the entries from l0 and l2 are popped as one group. List index 2 is larger than 0, so (1,15) goes to the output and 70 is dropped. Both lists then advance, and the heap holds (2,40), (3,20), and (4,80). After five rounds the output is (1,15), (2,40), (3,50), (4,80), (5,90)." /></a>
  <figcaption>Figure 1. Round 1 of the example. Both nodes with key 1 leave the heap together, the later list supplies the value, and both lists move forward.</figcaption>
</figure>

### Walk through the example

The heap starts with `(1,70)` from `l0`, `(2,40)` from `l1`, and `(1,15)` from `l2`.

<div class="table-scroll" role="region" aria-label="Heap state in each round" tabindex="0">

| Round | `curKey` | Popped group | Winner | Pushed next | Heap after the round |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | `l0 (1,70)`, `l2 (1,15)` | `l2`, value 15 | `l0 (3,20)`, `l2 (4,80)` | `(2,40)`, `(3,20)`, `(4,80)` |
| 2 | 2 | `l1 (2,40)` | `l1`, value 40 | `l1 (3,50)` | `(3,20)`, `(3,50)`, `(4,80)` |
| 3 | 3 | `l0 (3,20)`, `l1 (3,50)` | `l1`, value 50 | `l0 (5,30)`, and `l1` is finished | `(4,80)`, `(5,30)` |
| 4 | 4 | `l2 (4,80)` | `l2`, value 80 | `l2 (5,90)` | `(5,30)`, `(5,90)` |
| 5 | 5 | `l0 (5,30)`, `l2 (5,90)` | `l2`, value 90 | Nothing, both are finished | Empty |

</div>

Reading the winners from top to bottom gives `[(1,15),(2,40),(3,50),(4,80),(5,90)]`.

### Why a min-heap and not a max-heap?

The inputs are ascending and the output must be ascending. A min-heap gives you the smallest remaining key each time, so every new pair goes straight to the tail of the result.

A max-heap works against this order:

- **It needs the other end of each list.** The largest key is in the last node. If you put the heads into a max-heap, the top is only the largest head, and larger keys may still be waiting behind it. A singly linked list cannot be read backward, so you would have to reverse or copy every list first.
- **The result comes out in descending order.** You have to insert each pair at the front or reverse the result at the end.
- **You cannot stream the result.** The smallest key, which belongs at the front, is found last.

It can be made to work, but it adds two reversals and gains nothing. A short answer for the interviewer is: "Input and output are both ascending, so I always need the smallest remaining key next. That is what a min-heap keeps on top."

### Other ways to apply the override rule

Grouping puts the rule in one visible line: compare `listIndex` and keep the larger one. Two shorter variants put the rule into the order in which the heap pops equal keys.

- **Sort by `key` ascending, then `listIndex` descending.** The first entry popped for a key is the winner, and later entries with the same key are skipped.
- **Sort by `key` ascending, then `listIndex` ascending.** Append the first entry, and let each later entry with the same key overwrite the value at the tail of the result.

Both are correct when keys are unique inside each list. The risk is that correctness depends on a detail of the comparator. Someone who removes the second sort key as a cleanup breaks the override, and nothing in the main loop shows why. The first variant also returns the wrong copy if one list repeats a key and its last copy should win. Grouping depends on neither detail, so the code below uses it.

## Compare the approaches

**Divide and conquer** merges neighboring lists in pairs with a method like `mergeTwo`, then merges the results in pairs, until one list is left. There are about `log k` rounds, and each round touches at most `N` nodes, so the time is `O(N log k)` as well. Only neighbors may be paired. A common trick pairs the first list with the last one, and it breaks the override rule. With four lists it first merges list 0 with list 3, and list 1 with list 2. In the final merge, a value from list 1 can then override a value from list 3.

**A sorted map** is the simplest baseline. Go through the lists in order and `put` every pair into a `TreeMap`, so later values replace earlier ones. It ignores the fact that the lists are already sorted, and it must read all the input before it can return the first pair.

<div class="table-scroll" role="region" aria-label="Approaches compared" tabindex="0">

| Approach | Time | Extra space | First pair is ready | When it fits |
| --- | --- | --- | --- | --- |
| One pointer per list, no heap | `O(k * U)` | `O(k)` | After reading the heads | `k` is fixed and very small |
| Min-heap with groups | `O(k + N log k)` | `O(k)` | After reading the heads | Any `k`, and streaming output |
| Divide and conquer | `O(k + N log k)` | `O(N)` with copied nodes, `O(k)` with reused nodes | In the last round | All lists are in memory and a two-list merge already exists |
| Sorted map | `O(k + N log U)` | `O(U)` | After reading everything | The lists are not sorted |

</div>

Here `N` is the total number of nodes and `U` is the number of distinct keys. The extra space does not include the result list, except for the sorted map, which holds all the results before it returns them.

<figure>
  <a href="/images/coding/merge-k-sorted-key-value-lists-with-override/strategies-en.svg" title="View full size"><img src="/images/coding/merge-k-sorted-key-value-lists-with-override/strategies-en.svg" width="640" height="830" loading="lazy" decoding="async" alt="Top panel: three ways to merge. A pointer per list scans k keys for each output pair and fits a small fixed k. A min-heap takes O(N log k) time, works for any k, and can stream. Divide and conquer merges neighboring lists in pairs over about log k rounds, also in O(N log k) time, and produces its first pair in the last round. Bottom panel: a min-heap pops keys 1, 2, 3, 4, 5 and appends them in the final order. A max-heap needs each list reversed first, pops 5, 4, 3, 2, 1, and needs the result reversed as well." /></a>
  <figcaption>Figure 2. The heap and divide and conquer have the same time bound, but only the heap can return pairs early. A min-heap also produces the final order without any reversal.</figcaption>
</figure>

No comparison-based method can do better than `O(N log k)` in the worst case, when all keys are different, so the heap solution is optimal in that sense.

## Edge cases and special inputs

The prompt leaves some cases open. Say which one you assume, and what the other choice would change.

**The same key appears twice inside one list.** **Case A (default):** keys strictly increase inside each list, so a list adds at most one node to a group. **Case B:** a list is only non-decreasing, such as `[(2,20),(2,21)]`. Then the later node should win inside the list, and the later list should win between lists. The code handles this with a small inner loop that moves to the last copy of `curKey` before it compares indexes. Without that loop, the second copy would enter the heap after its group was finished, and the result would contain key `2` twice.

**Some lists are empty.** **Case A (default):** an empty list is `null` in Java or `None` in Python, and `lists` may contain any number of them. They never enter the heap. If `lists` itself has no elements, or every list is empty, the result is an empty list. **Case B:** if `lists` itself may be `null`, add a check at the top of `merge` that returns an empty result.

**The input is not a linked list.** **Case A (default):** each list is a chain of nodes with `key`, `value`, and `next`. **Case B:** for arrays, such as `List<int[]>` or `list[tuple[int, int]]`, the heap entry stores `(listIndex, elemIndex)`, and "next node" becomes `elemIndex + 1`. For a stream, the entry stores the current pair and its iterator, and "next node" becomes `iterator.next()` after a `hasNext()` check. An iterator cannot look ahead for repeated keys, so read the next pair, and if its key is still `curKey`, replace the value and read again.

**The override goes the other way.** **Case A (default):** the later list wins, so the largest `listIndex` in the group is kept. **Case B:** if the earlier list should win, change `>` to `<` in that one comparison. The heap and the rest of the loop stay the same.

**The lists are not sorted.** **Case A (default):** the prompt guarantees ascending keys, and the merge depends on it. **Case B:** if that is not guaranteed, use the sorted map from the comparison above, or sort each list first with a stable sort.

These sizes and values need no special code, but they are good to mention:

- **`k = 0`** returns an empty list, and **`k = 1`** returns a copy of the only list.
- **All lists share one key.** All `k` entries form a single group, and the result has one pair from the last list.
- **`k` is much larger than the number of nodes.** The first loop looks at all `k` lists once, but only non-empty lists use space in the heap.
- **Negative keys and values** work like any others. In Java, compare keys with `Integer.compare(a, b)`. The shortcut `a - b` overflows for keys that are far apart, such as `2147483647` and `-1`, and gives the wrong order.

## Java solution

Save as `KWayListMerger.java` and run `javac KWayListMerger.java && java KWayListMerger` with Java 8 or later. The solver class has one method, `merge`. `PairNode` also has two small helpers, `of` and `format`, that only the tests use.

```java
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.PriorityQueue;

class PairNode {
    final int key;
    final int value;
    PairNode next;

    PairNode(int key, int value, PairNode next) {
        this.key = key;
        this.value = value;
        this.next = next;
    }

    // Builds a linked list for the tests. No pairs means an empty list, which is null.
    static PairNode of(int[]... pairs) {
        PairNode head = null;
        for (int i = pairs.length - 1; i >= 0; i--) {
            head = new PairNode(pairs[i][0], pairs[i][1], head);
        }
        return head;
    }

    // Prints a linked list as [(key,value),...]. An empty list prints as [].
    static String format(PairNode head) {
        List<String> pairs = new ArrayList<>();
        for (PairNode node = head; node != null; node = node.next) {
            pairs.add("(" + node.key + "," + node.value + ")");
        }
        return "[" + String.join(",", pairs) + "]";
    }
}

class HeapEntry {
    final PairNode node;
    final int listIndex;

    HeapEntry(PairNode node, int listIndex) {
        this.node = node;
        this.listIndex = listIndex;
    }
}

public class KWayListMerger {
    // Returns the head of a new merged list. The input lists are not changed.
    public PairNode merge(List<PairNode> lists) {
        // --- Initialize min-heap with the head of each non-empty list ---
        PriorityQueue<HeapEntry> heap =
                new PriorityQueue<>((a, b) -> Integer.compare(a.node.key, b.node.key));
        for (int i = 0; i < lists.size(); i++) {
            if (lists.get(i) != null) {
                heap.offer(new HeapEntry(lists.get(i), i));
            }
        }

        PairNode dummy = new PairNode(0, 0, null); // Placeholder before the first result node
        PairNode tail = dummy;
        while (!heap.isEmpty()) {
            // --- Pop all nodes sharing the current minimum key and pick the highest list index ---
            int curKey = heap.peek().node.key;
            HeapEntry winner = null;
            List<HeapEntry> group = new ArrayList<>();
            while (!heap.isEmpty() && heap.peek().node.key == curKey) {
                HeapEntry popped = heap.poll();
                // If this list repeats curKey, move to its last copy, because later nodes win.
                PairNode last = popped.node;
                while (last.next != null && last.next.key == curKey) {
                    last = last.next;
                }
                HeapEntry candidate = new HeapEntry(last, popped.listIndex);
                group.add(candidate);
                if (winner == null || candidate.listIndex > winner.listIndex) {
                    winner = candidate;
                }
            }

            // --- Append winning pair and advance every popped list ---
            tail.next = new PairNode(curKey, winner.node.value, null);
            tail = tail.next;
            for (HeapEntry entry : group) {
                if (entry.node.next != null) {
                    heap.offer(new HeapEntry(entry.node.next, entry.listIndex));
                }
            }
        }
        return dummy.next;
    }

    public static void main(String[] args) {
        KWayListMerger merger = new KWayListMerger();

        // Test 1: Prompt example with k = 3. Keys 1, 3, and 5 each appear in two lists.
        PairNode l0 = PairNode.of(new int[][] {{1, 70}, {3, 20}, {5, 30}});
        PairNode l1 = PairNode.of(new int[][] {{2, 40}, {3, 50}});
        PairNode l2 = PairNode.of(new int[][] {{1, 15}, {4, 80}, {5, 90}});
        System.out.println("Test 1: " + PairNode.format(merger.merge(Arrays.asList(l0, l1, l2))));
        System.out.println("Test 1: l0 is still " + PairNode.format(l0));

        // Test 2: No lists at all, only empty lists, and one real list between empty ones.
        System.out.println("Test 2: no lists: " + PairNode.format(merger.merge(new ArrayList<>())));
        System.out.println("Test 2: only empty lists: "
                + PairNode.format(merger.merge(Arrays.asList(null, PairNode.of()))));
        System.out.println("Test 2: mixed: "
                + PairNode.format(merger.merge(Arrays.asList(null, PairNode.of(), l0, null))));

        // Test 3: A single list (k = 1) passes through in the same order.
        PairNode single = PairNode.of(new int[][] {{2, 9}, {4, 7}, {8, 1}});
        System.out.println("Test 3: " + PairNode.format(merger.merge(Arrays.asList(single))));

        // Test 4: Every list holds only the same key, so the last list overrides all others.
        List<PairNode> sameKey = new ArrayList<>();
        for (int value : new int[] {400, 300, 200, 100}) {
            sameKey.add(PairNode.of(new int[][] {{7, value}}));
        }
        System.out.println("Test 4: " + PairNode.format(merger.merge(sameKey)));

        // Test 5: Negative keys, zero and negative values, and the two extreme int keys.
        PairNode negative0 = PairNode.of(new int[][] {{Integer.MIN_VALUE, 1}, {-3, 0}, {0, 5}});
        PairNode negative1 = PairNode.of(new int[][] {{-3, -8}, {Integer.MAX_VALUE, 2}});
        PairNode negative2 = PairNode.of(new int[][] {{-1, -4}, {0, 0}});
        System.out.println("Test 5: "
                + PairNode.format(merger.merge(Arrays.asList(negative0, negative1, negative2))));

        // Test 6: Five overlapping lists of different lengths, so k is not tied to the example.
        List<PairNode> five = Arrays.asList(
                PairNode.of(new int[][] {{1, 10}, {4, 40}, {6, 60}, {9, 90}}),
                PairNode.of(new int[][] {{2, 21}, {4, 41}}),
                PairNode.of(new int[][] {{1, 12}, {6, 62}, {7, 72}}),
                PairNode.of(new int[][] {{4, 43}}),
                PairNode.of(new int[][] {{2, 24}, {7, 74}, {10, 104}}));
        System.out.println("Test 6: " + PairNode.format(merger.merge(five)));

        // Test 7: Keys repeat inside one list. The last copy wins there, then the later list wins.
        PairNode repeats0 = PairNode.of(new int[][] {{1, 10}, {1, 11}, {2, 20}, {2, 21}});
        PairNode repeats1 = PairNode.of(new int[][] {{2, 5}, {3, 30}, {3, 31}, {3, 32}});
        System.out.println("Test 7: " + PairNode.format(merger.merge(Arrays.asList(repeats0, repeats1))));
    }
}
```

The dummy node in front of the result removes the special case for the first pair. Its key and value are never read.

The code creates new result nodes, so the input lists stay unchanged and the caller can use them again. If the caller no longer needs the input, you can link the winning nodes into the result instead of creating new ones. Save the `next` pointers of the whole group before you relink the winner, or you may lose the rest of its list.

## Python solution

Save as `k_way_list_merger.py` and run `python3 k_way_list_merger.py` with Python 3.8 or later. The structure is the same as in Java.

```python
import heapq
from typing import List, Optional, Tuple


class PairNode:
    def __init__(self, key: int, value: int, next: Optional["PairNode"] = None):
        self.key = key
        self.value = value
        self.next = next

    # Builds a linked list for the tests. No pairs means an empty list, which is None.
    @staticmethod
    def of(*pairs: Tuple[int, int]) -> Optional["PairNode"]:
        head = None
        for key, value in reversed(pairs):
            head = PairNode(key, value, head)
        return head

    # Prints a linked list as [(key,value),...]. An empty list prints as [].
    @staticmethod
    def format(head: Optional["PairNode"]) -> str:
        pairs = []
        while head:
            pairs.append(f"({head.key},{head.value})")
            head = head.next
        return "[" + ",".join(pairs) + "]"


class KWayListMerger:
    # Returns the head of a new merged list. The input lists are not changed.
    def merge(self, lists: List[Optional[PairNode]]) -> Optional[PairNode]:
        # --- Initialize min-heap with the head of each non-empty list ---
        # A list has one entry at a time, so (key, list_index) is unique and nodes are never compared.
        heap = [(head.key, i, head) for i, head in enumerate(lists) if head]
        heapq.heapify(heap)

        dummy = PairNode(0, 0)  # Placeholder before the first result node
        tail = dummy
        while heap:
            # --- Pop all nodes sharing the current minimum key and pick the highest list index ---
            cur_key = heap[0][0]
            winner = None
            group = []
            while heap and heap[0][0] == cur_key:
                _, list_index, last = heapq.heappop(heap)
                # If this list repeats cur_key, move to its last copy, because later nodes win.
                while last.next and last.next.key == cur_key:
                    last = last.next
                candidate = (list_index, last)
                group.append(candidate)
                if winner is None or list_index > winner[0]:
                    winner = candidate

            # --- Append winning pair and advance every popped list ---
            tail.next = PairNode(cur_key, winner[1].value)
            tail = tail.next
            for list_index, node in group:
                if node.next:
                    heapq.heappush(heap, (node.next.key, list_index, node.next))
        return dummy.next


if __name__ == "__main__":
    merger = KWayListMerger()

    # Test 1: Prompt example with k = 3. Keys 1, 3, and 5 each appear in two lists.
    l0 = PairNode.of((1, 70), (3, 20), (5, 30))
    l1 = PairNode.of((2, 40), (3, 50))
    l2 = PairNode.of((1, 15), (4, 80), (5, 90))
    print("Test 1:", PairNode.format(merger.merge([l0, l1, l2])))
    print("Test 1: l0 is still", PairNode.format(l0))

    # Test 2: No lists at all, only empty lists, and one real list between empty ones.
    print("Test 2: no lists:", PairNode.format(merger.merge([])))
    print("Test 2: only empty lists:", PairNode.format(merger.merge([None, PairNode.of()])))
    print("Test 2: mixed:", PairNode.format(merger.merge([None, PairNode.of(), l0, None])))

    # Test 3: A single list (k = 1) passes through in the same order.
    single = PairNode.of((2, 9), (4, 7), (8, 1))
    print("Test 3:", PairNode.format(merger.merge([single])))

    # Test 4: Every list holds only the same key, so the last list overrides all others.
    same_key = [PairNode.of((7, value)) for value in [400, 300, 200, 100]]
    print("Test 4:", PairNode.format(merger.merge(same_key)))

    # Test 5: Negative keys, zero and negative values, and the two extreme 32-bit keys.
    negative0 = PairNode.of((-2**31, 1), (-3, 0), (0, 5))
    negative1 = PairNode.of((-3, -8), (2**31 - 1, 2))
    negative2 = PairNode.of((-1, -4), (0, 0))
    print("Test 5:", PairNode.format(merger.merge([negative0, negative1, negative2])))

    # Test 6: Five overlapping lists of different lengths, so k is not tied to the example.
    five = [
        PairNode.of((1, 10), (4, 40), (6, 60), (9, 90)),
        PairNode.of((2, 21), (4, 41)),
        PairNode.of((1, 12), (6, 62), (7, 72)),
        PairNode.of((4, 43)),
        PairNode.of((2, 24), (7, 74), (10, 104)),
    ]
    print("Test 6:", PairNode.format(merger.merge(five)))

    # Test 7: Keys repeat inside one list. The last copy wins there, then the later list wins.
    repeats0 = PairNode.of((1, 10), (1, 11), (2, 20), (2, 21))
    repeats1 = PairNode.of((2, 5), (3, 30), (3, 31), (3, 32))
    print("Test 7:", PairNode.format(merger.merge([repeats0, repeats1])))
```

`heapq` is always a min-heap, so no comparator is needed. Each entry is a tuple `(key, list_index, node)`, and Python compares tuples from left to right. Without `list_index` in the middle, two equal keys would make Python compare two `PairNode` objects, which raises a `TypeError`.

## Verify the output

Both programs were compiled and run, and they print identical output:

```text
Test 1: [(1,15),(2,40),(3,50),(4,80),(5,90)]
Test 1: l0 is still [(1,70),(3,20),(5,30)]
Test 2: no lists: []
Test 2: only empty lists: []
Test 2: mixed: [(1,70),(3,20),(5,30)]
Test 3: [(2,9),(4,7),(8,1)]
Test 4: [(7,100)]
Test 5: [(-2147483648,1),(-3,-8),(-1,-4),(0,0),(2147483647,2)]
Test 6: [(1,12),(2,24),(4,43),(6,62),(7,74),(9,90),(10,104)]
Test 7: [(1,11),(2,5),(3,32)]
```

- Test 1 is the example from the prompt. The second line shows that the merge did not change `l0`.
- Test 2 covers no lists, only empty lists, and one real list between empty ones.
- Test 3 passes a single list through without changing its order.
- Test 4 has four lists that hold only key `7`. The values go down from 400 to 100, so taking the largest value would fail here. The last list wins with 100.
- Test 5 mixes negative keys, a zero that overrides 5, and the smallest and largest `int` keys. It fails in Java if the comparator uses `a - b`.
- Test 6 merges five lists of different lengths. Key `4` appears in lists 0, 1, and 3, and the value 43 from list 3 is kept.
- Test 7 repeats keys inside a list. Key `2` ends as 5, because the later list overrides both copies in the first one. Key `3` ends as 32, the last copy in its own list.

Both versions were also compared with a sorted map on random inputs, 200,000 in Java and 40,000 in Python, half of them with repeated keys inside a list. There were no differences.

## Time and space complexity

Define three variables:

- `k` is the number of input lists.
- `N` is the total number of nodes in all lists.
- `U` is the number of distinct keys in the result, so `U <= N`.

**Time: `O(k + N log k)`**, usually shortened to `O(N log k)`. For `k = 1`, read `log k` as a constant.

- The first loop looks at each of the `k` lists once, including the empty ones. This is the `k` term.
- The heap never holds more than `k` entries, because each list has at most one entry in it. One push or pop therefore costs `O(log k)`.
- Each node enters the heap at most once and leaves it at most once. That is at most `2 * N` heap operations, or `O(N log k)` in total.
- Grouping adds only `O(1)` work per popped node: one comparison of `listIndex` and one append to the group. The nested loops do not multiply the cost, because every step of an inner loop uses up a node that is never visited again.

**Space: `O(k)` extra.** The heap holds at most `k` entries, and a group holds at most one entry per list, so it is also limited to `k`.

The result list adds `U` new nodes. With the output included, the total is `O(k + U)`. If you reuse the winning input nodes for the result, no new nodes are needed and only the `O(k)` remains.
