---
title: "合并 K 个有序键值链表：后面的链表覆盖前面的链表"
description: "合并 k 个按 key 升序排列的链表，key 相同时后面的链表覆盖前面的链表。用小根堆加同 key 分组写出适用于任意 k 的通用解，附可运行的 Java 和 Python 代码。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/merge-k-sorted-key-value-lists-with-override.zh-CN.png"
  alt: "合并 K 个有序键值链表。链表 l0 和 l2 都有 key 1。小根堆同时弹出这两个节点，输出采用后面的链表 l2 的值 15。"
  width: 1200
  height: 630
---

合并 `k` 个有序链表是一道经典的堆题目。这道题多了一条规则：多个链表包含相同的 key 时，以最后面那个链表的值为准。RocksDB 这类存储引擎合并有序文件时做的是同样的事，因为新文件要覆盖旧文件。面试里的追问通常集中在三点：为什么选小根堆，覆盖到底发生在哪一步，以及代码能不能适用于任意的 `k`。

## 题目

给定 `k` 个单向链表。每个节点保存一个 `(key, value)` 键值对，每个链表都按 `key` 升序排列。把它们合并成一个同样按 `key` 升序排列的链表。

结果中每个 key 只出现一次。如果一个 key 出现在多个链表里，输入中排在后面的链表覆盖前面的链表。换句话说，保留 `listIndex` 最大的那个链表里的键值对。

例如，`k = 3` 时：

- `l0 = [(1,70),(3,20),(5,30)]`
- `l1 = [(2,40),(3,50)]`
- `l2 = [(1,15),(4,80),(5,90)]`
- `answer = [(1,15),(2,40),(3,50),(4,80),(5,90)]`

这里有三个 key 发生冲突。Key `1` 取 `15`，因为 `l2` 覆盖 `l0`。Key `3` 取 `50`，因为 `l1` 覆盖 `l0`。Key `5` 取 `90`，因为 `l2` 覆盖 `l0`。

输入也可能是数组。算法不变，代码里需要改哪些地方，后面的边界情况会讲到。

## 先看固定的小 k

假设面试官说永远只有两个链表，那就不需要堆。每个链表放一个指针，比较两个 key，取较小的那个。如果两个 key 相等，就取后面那个链表的值，并同时移动两个指针：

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

如果是三个链表，循环里就有三个指针。先找出三个 key 中最小的，再由拥有这个 key 的最后一个链表提供 value，然后移动所有指向这个 key 的指针。

链表只有两三个时，这是一个好答案。代码短，不需要额外的数据结构，每一轮只做几次比较。面试时可以先讲这个版本，因为它能说明你理解合并本身。

## 从固定的 k 到任意的 k

固定版本把 `k` 写进了代码。三个链表就要三个参数、三个指针，还有更长的一串比较。换成十个链表，整个方法都得重写。

要写成通用解，就把固定的部分变成输入：

- 参数 `l0`、`l1`、`l2` 合并成一个参数 `lists`，长度任意。
- 链表个数在 Java 里是 `lists.size()`，在 Python 里是 `len(lists)`。数字 3 只出现在测试里。
- 链表在输入中的位置 `listIndex` 决定谁的值生效。

还剩一个问题：怎样快速找到 `k` 个当前 key 中最小的那个？每一轮扫描全部 `k` 个指针也可以，但每输出一个键值对就要花 `O(k)`。小根堆的堆顶就是最小的 key，弹出或加入一个元素只需要 `O(log k)`。

## 最优算法：小根堆加同 key 分组

堆里为每个链表最多保存一个元素，也就是这个链表里第一个还没合并的节点，以及它的 `listIndex`。每个链表都是有序的，所以全局最小的剩余 key 一定在这些节点当中。

1. 把每个非空链表的头节点放入堆。
2. 读取堆顶的 key，记为 `curKey`。
3. 弹出所有 key 等于 `curKey` 的元素，它们组成一组。
4. 在这一组里选出 `listIndex` 最大的元素，把 `(curKey, value)` 追加到结果尾部。
5. 对组内的每个元素，如果它所在的链表还有下一个节点，就把下一个节点放入堆。
6. 回到第 2 步，直到堆为空。

第 5 步必须让没有胜出的链表也向前移动。如果 `l0` 停在 `(1,70)`，下一轮 key `1` 又会出现一次。

<figure>
  <a href="/images/coding/merge-k-sorted-key-value-lists-with-override/heap-round-zh.svg" title="查看大图"><img src="/images/coding/merge-k-sorted-key-value-lists-with-override/heap-round-zh.svg" width="640" height="812" loading="lazy" decoding="async" alt="合并的第一轮。堆里有三个头节点：l0 的 (1,70)、l1 的 (2,40) 和 l2 的 (1,15)。当前 key 是 1，所以 l0 和 l2 的元素作为一组弹出。listIndex 2 大于 0，因此输出 (1,15)，丢弃 70。随后两个链表都向前移动，堆里变成 (2,40)、(3,20) 和 (4,80)。五轮之后的输出是 (1,15)、(2,40)、(3,50)、(4,80)、(5,90)。" /></a>
  <figcaption>图 1. 示例的第 1 轮。两个 key 为 1 的节点一起出堆，由后面的链表提供 value，两个链表都向前移动。</figcaption>
</figure>

### 逐步走查示例

开始时，堆里有 `l0` 的 `(1,70)`、`l1` 的 `(2,40)` 和 `l2` 的 `(1,15)`。

<div class="table-scroll" role="region" aria-label="每一轮的堆状态" tabindex="0">

| 轮次 | `curKey` | 弹出的一组 | 胜出者 | 新入堆的节点 | 本轮结束后的堆 |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | `l0 (1,70)`、`l2 (1,15)` | `l2`，值 15 | `l0 (3,20)`、`l2 (4,80)` | `(2,40)`、`(3,20)`、`(4,80)` |
| 2 | 2 | `l1 (2,40)` | `l1`，值 40 | `l1 (3,50)` | `(3,20)`、`(3,50)`、`(4,80)` |
| 3 | 3 | `l0 (3,20)`、`l1 (3,50)` | `l1`，值 50 | `l0 (5,30)`，`l1` 已走完 | `(4,80)`、`(5,30)` |
| 4 | 4 | `l2 (4,80)` | `l2`，值 80 | `l2 (5,90)` | `(5,30)`、`(5,90)` |
| 5 | 5 | `l0 (5,30)`、`l2 (5,90)` | `l2`，值 90 | 没有，两个链表都已走完 | 空 |

</div>

从上到下依次读出胜出者，就得到 `[(1,15),(2,40),(3,50),(4,80),(5,90)]`。

### 为什么用小根堆，不用大根堆？

输入是升序，输出也要求升序。小根堆每次给出剩余 key 中最小的那个，所以新的键值对可以直接接在结果尾部。

大根堆和这个顺序正好相反：

- **它需要从每个链表的另一端开始。** 最大的 key 在最后一个节点。如果把头节点放进大根堆，堆顶只是最大的头节点，后面可能还有更大的 key。单向链表不能从后往前读，所以必须先把每个链表反转或复制一遍。
- **结果是降序的。** 每个键值对都要用头插法插入，或者最后再反转整个结果。
- **结果不能流式输出。** 最小的 key 应该排在最前面，却最后才找到。

大根堆也能做出来，但要多做两次反转，没有任何好处。可以这样简短地回答面试官：“输入和输出都是升序，所以我每次需要的都是剩余 key 中最小的那个，小根堆的堆顶正好就是它。”

### 覆盖规则的其他写法

分组写法把覆盖规则放在一行看得见的代码里：比较 `listIndex`，保留较大的那个。另外两种写法更短，它们把规则藏进了堆弹出相同 key 的顺序里。

- **先按 `key` 升序，再按 `listIndex` 降序。** 每个 key 第一个弹出的元素就是胜出者，后面 key 相同的元素直接跳过。
- **先按 `key` 升序，再按 `listIndex` 升序。** 先追加第一个元素，后面每弹出一个 key 相同的元素，就用它的值改写结果尾部的 value。

只要每个链表内部的 key 不重复，这两种写法都正确。风险在于，正确性依赖比较器里的一个细节。如果有人整理代码时删掉了第二个排序条件，覆盖就会出错，而主循环里看不出原因。另外，如果同一个链表内有重复的 key，并且要求最后一个生效，第一种写法会返回错误的那一个。分组写法不依赖这两个细节，所以下面的代码采用分组。

## 几种方案的对比

**分治**用类似 `mergeTwo` 的方法，把相邻的链表两两合并，再把得到的结果两两合并，直到只剩一个链表。一共大约 `log k` 轮，每轮最多处理 `N` 个节点，所以时间也是 `O(N log k)`。这里只能合并相邻的链表。有一种常见技巧是把第一个链表和最后一个配对，它会破坏覆盖规则。假设有四个链表，这种技巧先合并链表 0 和链表 3，再合并链表 1 和链表 2。到最后一次合并时，链表 1 的值就可能覆盖链表 3 的值。

**有序 map** 是最简单的基础方案。按顺序遍历所有链表，把每个键值对 `put` 进 `TreeMap`，后面的值自然会替换前面的值。它没有利用链表已经有序这个条件，而且必须读完全部输入，才能返回第一个键值对。

<div class="table-scroll" role="region" aria-label="几种方案的对比" tabindex="0">

| 方案 | 时间 | 额外空间 | 何时得到第一个键值对 | 适用场景 |
| --- | --- | --- | --- | --- |
| 每个链表一个指针，不用堆 | `O(k * U)` | `O(k)` | 读完所有头节点之后 | `k` 固定而且很小 |
| 小根堆加分组 | `O(k + N log k)` | `O(k)` | 读完所有头节点之后 | 任意 `k`，也适合流式输出 |
| 分治 | `O(k + N log k)` | 复制节点时 `O(N)`，复用节点时 `O(k)` | 最后一轮 | 所有链表都在内存里，并且已有两个链表的合并方法 |
| 有序 map | `O(k + N log U)` | `O(U)` | 读完全部输入之后 | 链表本身无序 |

</div>

其中 `N` 是节点总数，`U` 是不同 key 的个数。额外空间不包括结果链表，只有有序 map 例外，因为它在返回之前要保存全部结果。

<figure>
  <a href="/images/coding/merge-k-sorted-key-value-lists-with-override/strategies-zh.svg" title="查看大图"><img src="/images/coding/merge-k-sorted-key-value-lists-with-override/strategies-zh.svg" width="640" height="830" loading="lazy" decoding="async" alt="上半部分是三种合并方式。每个链表一个指针的做法，每输出一个键值对都要扫描 k 个 key，适合固定的小 k。小根堆的时间是 O(N log k)，适用于任意 k，可以流式输出。分治把相邻链表两两合并，大约 log k 轮，时间也是 O(N log k)，最后一轮才得到第一个键值对。下半部分中，小根堆依次弹出 key 1、2、3、4、5，直接按最终顺序追加。大根堆要先反转每个链表，依次弹出 5、4、3、2、1，最后还要反转结果。" /></a>
  <figcaption>图 2. 堆和分治的时间上界相同，但只有堆能提前返回键值对。小根堆还可以直接得到最终顺序，不需要任何反转。</figcaption>
</figure>

在所有 key 都不相同的最坏情况下，任何基于比较的方法都不可能比 `O(N log k)` 更快。从这个意义上说，堆解法已经是最优的。

## 边界情况与特殊输入

题面没有写明一些情况。面试时要说清楚你采用哪种假设，以及换成另一种要改什么。

**同一个链表内出现重复的 key。** **情况 A（默认）：** 每个链表内的 key 严格递增，所以一个链表最多为一组贡献一个节点。**情况 B：** 链表只保证非降序，例如 `[(2,20),(2,21)]`。这时链表内部以后面的节点为准，链表之间以后面的链表为准。代码用一个很小的内层循环处理这种情况：先移动到 `curKey` 的最后一个节点，再比较 `listIndex`。如果没有这个循环，第二个节点会在这一组处理完之后才入堆，结果里就会出现两次 key `2`。

**部分链表为空。** **情况 A（默认）：** 空链表在 Java 里是 `null`，在 Python 里是 `None`，`lists` 里可以有任意多个。它们不会进入堆。如果 `lists` 里没有元素，或者每个链表都是空的，结果就是空链表。**情况 B：** 如果 `lists` 本身可能是 `null`，就在 `merge` 开头加一个判断，直接返回空结果。

**输入不是链表。** **情况 A（默认）：** 每个链表由带有 `key`、`value` 和 `next` 的节点组成。**情况 B：** 如果输入是数组，例如 `List<int[]>` 或 `list[tuple[int, int]]`，堆元素就保存 `(listIndex, elemIndex)`，“下一个节点”变成 `elemIndex + 1`。如果输入是数据流，堆元素就保存当前键值对和它的迭代器，“下一个节点”变成先检查 `hasNext()`，再调用 `iterator.next()`。迭代器不能提前查看后面有没有重复的 key，所以要先读出下一个键值对，如果它的 key 仍然是 `curKey`，就替换 value 并继续读。

**覆盖方向相反。** **情况 A（默认）：** 后面的链表生效，所以保留组内最大的 `listIndex`。**情况 B：** 如果要求前面的链表生效，只需要把那一处比较从 `>` 改成 `<`。堆和循环的其余部分都不变。

**链表没有排序。** **情况 A（默认）：** 题目保证 key 升序，合并过程也依赖这一点。**情况 B：** 如果没有这个保证，就用上面对比过的有序 map，或者先用稳定排序把每个链表排好。

下面这些规模和取值不需要专门写代码，但值得主动提一下：

- **`k = 0`** 返回空链表，**`k = 1`** 返回唯一那个链表的副本。
- **所有链表只有同一个 key。** 全部 `k` 个元素组成一组，结果只有一个键值对，来自最后一个链表。
- **`k` 远大于节点总数。** 第一个循环会把 `k` 个链表都看一遍，但只有非空链表才占用堆空间。
- **负数 key 和 value** 与其他数字没有区别。在 Java 里要用 `Integer.compare(a, b)` 比较 key。`a - b` 这种简写在两个 key 相差很大时会溢出，例如 `2147483647` 和 `-1`，得到的顺序是错的。

## Java 解法

保存为 `KWayListMerger.java`，用 Java 8 或更高版本运行 `javac KWayListMerger.java && java KWayListMerger`。解题类只有一个方法 `merge`。`PairNode` 里还有两个小的辅助方法 `of` 和 `format`，只供测试使用。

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

结果前面的 dummy 节点省去了对第一个键值对的特殊处理。它的 key 和 value 从来不会被读取。

代码为结果创建新节点，所以输入链表保持不变，调用方可以继续使用。如果调用方不再需要输入，可以把胜出的节点直接接到结果里，不必创建新节点。这时要先保存整组节点的 `next` 指针，再改动胜出节点的链接，否则可能丢掉那个链表剩下的部分。

## Python 解法

保存为 `k_way_list_merger.py`，用 Python 3.8 或更高版本运行 `python3 k_way_list_merger.py`。结构与 Java 版本相同。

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

`heapq` 默认就是小根堆，所以不需要比较器。每个堆元素是一个元组 `(key, list_index, node)`，Python 从左到右比较元组。如果中间没有 `list_index`，遇到两个相同的 key 时，Python 就会去比较两个 `PairNode` 对象，并抛出 `TypeError`。

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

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

- 测试 1 是题目里的例子。第二行说明合并没有改动 `l0`。
- 测试 2 覆盖没有链表、只有空链表，以及一个非空链表夹在空链表中间这三种输入。
- 测试 3 传入单个链表，输出顺序不变。
- 测试 4 有四个链表，都只包含 key `7`。它们的 value 从 400 递减到 100，所以如果错误地取最大的 value，这里就会失败。最后一个链表胜出，结果是 100。
- 测试 5 混合了负数 key、一个覆盖 5 的 0，以及最小和最大的 `int` key。如果 Java 比较器写成 `a - b`，这个测试会失败。
- 测试 6 合并五个长度不同的链表。Key `4` 出现在链表 0、1 和 3 中，保留的是链表 3 的值 43。
- 测试 7 在链表内部重复 key。Key `2` 最终是 5，因为后面的链表覆盖了第一个链表里的两个节点。Key `3` 最终是 32，也就是它所在链表里的最后一个。

两个版本还用随机输入与有序 map 的结果做了对比，Java 测了 200,000 组，Python 测了 40,000 组，其中一半的输入在链表内部有重复的 key。结果没有任何差异。

## 时间和空间复杂度

先定义三个变量：

- `k` 是输入链表的个数。
- `N` 是所有链表的节点总数。
- `U` 是结果中不同 key 的个数，所以 `U <= N`。

**时间：`O(k + N log k)`**，通常简写为 `O(N log k)`。当 `k = 1` 时，把 `log k` 看作常数。

- 第一个循环把 `k` 个链表各看一次，包括空链表。这就是 `k` 这一项。
- 每个链表在堆里最多有一个元素，所以堆里最多有 `k` 个元素。一次入堆或出堆的代价是 `O(log k)`。
- 每个节点最多入堆一次、出堆一次。堆操作最多 `2 * N` 次，总代价是 `O(N log k)`。
- 分组给每个弹出的节点只增加 `O(1)` 的工作：比较一次 `listIndex`，再加入分组一次。嵌套循环不会让代价相乘，因为内层循环每走一步都会消耗一个节点，而这个节点之后不会再被访问。

**空间：额外 `O(k)`。** 堆里最多有 `k` 个元素，每组里每个链表最多有一个元素，所以分组的大小也不超过 `k`。

结果链表有 `U` 个新节点。把输出算进去，总空间是 `O(k + U)`。如果复用胜出的输入节点作为结果，就不需要创建新节点，只剩下 `O(k)`。
