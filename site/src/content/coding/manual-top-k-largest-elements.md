---
title: "Manual Top K Largest Elements Without a Built-in Heap or Sort"
description: "Find the k largest values with an array-backed min-heap, return them in either heap order or descending order, and compare the trade-offs with Quickselect and frequency buckets. Includes runnable Java and Python."
date: 2026-12-29
difficulty: medium
patterns: [heap, top-k, selection]
languages: [java, python]
tags: [heap, priority-queue, quickselect, bucket-sort, interview]
draft: false
socialImage:
  src: "/social/manual-top-k-largest-elements.png"
  alt: "Manual Top K. A heap holding 7, 9, and 8 emits its smallest values first. Writing them from right to left gives 9, 8, and 7."
  width: 1200
  height: 630
---

When you only need the three largest numbers, three variables can do the job. When the caller chooses how many numbers to keep, the question changes: how cheaply can you find and replace the weakest candidate? A min-heap puts that candidate at the root. The same heap can then produce descending output.

## Problem statement

Given an integer array `nums` of length `n` and a positive integer `k`, return the largest `k` entries in `nums`. Treat equal values at different positions as separate entries. The optional `descending` flag defaults to `true`. When it is `false`, any order is valid.

Implement the data structure yourself. Java's `PriorityQueue`, `Arrays.sort`, `Collections.sort`, and `Stream.sorted` are off limits, as are Python's `heapq`, `sorted()`, and `list.sort()`.

For `nums = [4, 1, 7, 2, 9, 3, 8]` and `k = 3`, the descending result is `[9, 8, 7]`. With `descending = false`, `[7, 9, 8]` is also valid. The code takes both `k` and the order from the caller, and the capacity comes from the input length and `k`.

## Start with a small fixed k

If the interviewer guarantees `k = 3`, keep `first`, `second`, and `third`. When a value belongs in the first slot, shift the old first and second down. Otherwise compare it with the second and third slots in turn. Three comparisons and a few assignments per item give one `O(n)` scan and `O(1)` extra space. A sorted array of three slots does the same job. Track how many slots are occupied so the full integer range remains usable.

A brute-force baseline repeatedly scans for the maximum among unused positions. That costs `O(n * k)` for valid `k`. If the restriction were lifted, copying and sorting the full array would give a simple `O(n log n)` comparison-sort baseline, then you would take the largest suffix. With variable `k`, maintaining a sorted array only for the candidates still costs up to `O(k)` shifts per insertion. A heap keeps the candidate we need to compare against at a known index and repairs its order in logarithmic time.

## Keep a min-heap of the best candidates

Let `k_eff = min(k, n)` for a nonempty input and positive `k`. After each item, the heap holds the largest `min(items seen, k_eff)` values among the items processed. Until the heap fills, `offer` appends each value and sifts it up while it is smaller than its parent.

Once the heap fills, the root is the smallest of the retained values. It is the cutoff for entering the Top K. Reading it costs `O(1)`. If the new value is at or below the cutoff, there are already `k_eff` entries at least as large. An equal value can take the place of an equal root without changing the answer, so skipping it preserves the right multiplicity. If the new value is larger, it displaces that root. This proves the invariant one input at a time.

A size-`k_eff` max-heap exposes the largest retained value. The weakest candidate can be anywhere among its leaves, so finding it can take a scan. Building a max-heap of the entire input and popping the largest `k_eff` values is a separate approach that needs the whole array. The bounded min-heap also saves work on a replacement. Write the new value to the root and run `siftDown` once, comparing it with the smaller child at each step. A separate pop and insertion could repair the heap twice.

<figure>
  <a href="/images/coding/manual-top-k-largest-elements/heap-flow-en.svg" title="View full size"><img src="/images/coding/manual-top-k-largest-elements/heap-flow-en.svg" width="640" height="714" loading="lazy" decoding="async" alt="Fill a capacity-three heap with 4, 1, and 7. Later it holds 4, 9, and 7. Skip 3 because it is below the root 4. Replace 4 with 8 and sift down to get 7, 9, and 8. Poll 7, 8, and 9 into output indices 2, 1, and 0." /></a>
  <figcaption>Figure 1. Compare each new value with the cutoff once the heap fills. Then write each minimum into the last free output slot.</figcaption>
</figure>

### Walk through the array

A binary heap fits in a zero-indexed array. For a node at index `i > 0`, its parent is at `(i - 1) / 2` with integer division. Its left and right children are at `2 * i + 1` and `2 * i + 2`, when those indices are below the live heap size. Only indices below `size / 2` have children. Checking this before computing the indices also keeps the Java arithmetic in range.

<div class="table-scroll" role="region" aria-label="Heap array after each input value" tabindex="0">

| Input | Action | Heap array |
| --- | --- | --- |
| `4` | Offer at index `0`. | `[4]` |
| `1` | Offer at index `1`, then swap with parent `0`. | `[1, 4]` |
| `7` | Offer at index `2`. Parent `0` already holds the smaller value. | `[1, 4, 7]` |
| `2` | Replace root `1`. Both children are larger than `2`. | `[2, 4, 7]` |
| `9` | Replace root `2` and swap with the smaller child, `4` at index `1`. | `[4, 9, 7]` |
| `3` | Skip it because the cutoff is `4`. | `[4, 9, 7]` |
| `8` | Replace root `4` and swap with the smaller child, `7` at index `2`. | `[7, 9, 8]` |

</div>

### Extract in descending order

`poll()` saves the root, moves the last live entry to index `0`, shrinks the live heap, and sifts down if an entry remains. Each call gives the next smallest retained value. For the example, poll `7` into output index `2` and restore the heap to `[8, 9]`. Poll `8` into index `1`, then `9` into index `0`. That gives `[9, 8, 7]`.

This is the extraction phase of heapsort. The draft's insertion sort could spend `O(k_eff²)` shifting the retained values, which becomes quadratic in `n` when `k_eff` is close to `n`. Polling costs at most `O(k_eff log k_eff)` for `k_eff >= 2`. If any order is allowed, copy the live heap in `O(k_eff)` and return.

## Confirm the edge cases

<div class="table-scroll" role="region" aria-label="Default and alternate contracts" tabindex="0">

| Input or request | Case A, implemented below | Case B, if the contract changes |
| --- | --- | --- |
| `k <= 0`, empty array, or `null` / `None` | Return an empty result. | A strict contract can reject negative `k` and missing input with `IllegalArgumentException` or `ValueError`. Agree on whether zero and empty input are valid. |
| `k > n` | Clamp capacity to `n` and return all entries. | Reject an out-of-range request with a parameter exception. |
| Duplicates or ties at the cutoff | Count entries by position. `[5, 5, 5, 2]` with `k = 2` returns `[5, 5]`. | For distinct values, use a `HashSet` or Python `set` to filter values already seen before considering them for the heap. Allow up to one set entry per distinct input value. |
| Order unspecified | Default to descending output with reverse-fill extraction. | If any order is allowed, pass `descending = false` and copy the heap. |
| Negative values and 32-bit limits | Compare directly with `<` and `>` (or their inclusive forms). Every slot is tracked by size, so `Integer.MIN_VALUE` and `Integer.MAX_VALUE` work like any other value. | A comparator based on `a - b` can overflow in Java. Keep direct comparison even if the contract later restricts the range. |
| Stream or mutable in-memory array | The heap scan reads values once and leaves the source untouched. With a stream of unknown length, grow the heap up to `k` and use its live size when the stream ends. | An in-memory array with random access and permission to rearrange it can use in-place Quickselect. |

</div>

## Choose the algorithm for the follow-up

### When heaps are forbidden or order is optional

**Quickselect** partitions around a pivot. A three-way partition splits the array into values less than, equal to, and greater than the pivot. Target index `n - k_eff` in ascending rank. If that index is inside the equal region, the boundary is set. Otherwise repeat on just the side with the target. For example, with `[4, 1, 7, 2, 9, 3, 8]`, pivot `7` gives four smaller, one equal, and two larger values. Index `4` lies in the equal region. The suffix at that boundary contains the three largest values in some order, and the boundary value itself is the third largest.

Iterative Quickselect with randomized pivots takes expected `O(n)` time, worst-case `O(n²)` time with repeatedly lopsided partitions, and `O(1)` workspace excluding the returned copy. It mutates the array and revisits ranges, which needs random access. Copying before selecting adds `O(n)` space. If output must be descending, a hand-written comparison sort of the selected suffix, such as merge sort when heaps are forbidden, adds `O(k_eff log k_eff)` time for `k_eff >= 2` and has its own space cost.

### When the ranking is by frequency

For **Top K Frequent Elements**, first count each distinct value in a `HashMap` or Python dictionary. With `m` distinct values, a bounded min-heap stores `(num, freq)` pairs and compares frequencies, so it needs only `O(min(k, m))` candidate storage beyond the map. For `2 <= k <= m` its selection stage takes `O(m log k)`, or `O(m)` for `k = 1`. Counting takes expected `O(n)` time and `O(m)` space.

For **Bucket Sort**, put each number in the bucket indexed by its frequency. The highest possible frequency is `n`, so an array of `n + 1` bucket slots is enough. Walk from bucket `n` downward and stop after collecting the requested number of distinct values. Counting, grouping, and scanning together take expected `O(n)` time with hash counting and `O(n)` space. Ask how to break frequency ties if the output requires a particular order within a bucket.

<figure>
  <a href="/images/coding/manual-top-k-largest-elements/heap-and-choices-en.svg" title="View full size"><img src="/images/coding/manual-top-k-largest-elements/heap-and-choices-en.svg" width="640" height="700" loading="lazy" decoding="async" alt="The tree rooted at 7 has 9 on the left and 8 on the right, mapping to array indices 0, 1, and 2. Parent uses floor of (i minus 1) divided by 2. Children use 2i plus 1 and 2i plus 2. The min-heap fits streams and ordered output, Quickselect fits mutable arrays, and frequency buckets fit ranking by frequency." /></a>
  <figcaption>Figure 2. Tree positions are array indices. The right choice depends on what you rank, how the input arrives, and whether the output must be ordered.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Top K approaches compared" tabindex="0">

| Approach | Time | Extra workspace, excluding output | When it fits |
| --- | --- | --- | --- |
| Bounded min-heap of values | `O(n log k_eff)` worst case for `k_eff >= 2` | `O(k_eff)` | One pass, bounded storage, and optional descending output. |
| Iterative Quickselect | Expected `O(n)`, worst case `O(n²)` | `O(1)` in place | Unordered Top K or the k-th largest in a mutable array. |
| Frequency map and buckets | Expected `O(n)` | `O(n)` | Most frequent values, when `n + 1` bucket slots fit. |
| Frequency map and bounded heap | Expected counting `O(n)` plus selection `O(m log k)` for `2 <= k <= m` | `O(m + min(k, m))` | Most frequent values with a small set of candidates after counting. |

</div>

### How to explain the choice in an interview

1. Ask whether the caller wants the largest values, the k-th largest value, or the most frequent values. Confirm ties, order, and whether the input can be changed.
2. Give a baseline. If `k` is fixed at three, three slots suffice. For general `k`, repeated scans work, but the same input positions get examined again and again.
3. State the choice and its cost. “For descending output from a read-only or streamed input, I'd keep a manual min-heap of the best `k` values and fill the result backward. If the array can be rearranged and order is optional, I'd offer Quickselect for expected linear time.”

## Java solution

Save as `ManualTopKSolver.java`. Compile with `javac ManualTopKSolver.java` and run with `java ManualTopKSolver`.

```java
import java.util.Arrays;

public class ManualTopKSolver {
    public int[] topKLargest(int[] nums, int k) {
        return topKLargest(nums, k, true);
    }

    public int[] topKLargest(int[] nums, int k, boolean descending) {
        // --- Validate the inputs and clamp the capacity ---
        if (nums == null || nums.length == 0 || k <= 0) {
            return new int[0];
        }
        int capacity = Math.min(k, nums.length);

        // --- Keep the largest values seen so far ---
        MinHeap heap = new MinHeap(capacity);
        for (int value : nums) {
            if (heap.size < capacity) {
                heap.offer(value);
            } else if (value > heap.peek()) {
                heap.replaceTop(value);
            }
        }

        // --- Copy heap order or fill descending order from the back ---
        if (!descending) {
            return Arrays.copyOf(heap.values, heap.size);
        }
        int[] result = new int[capacity];
        for (int i = result.length - 1; i >= 0; i--) {
            result[i] = heap.poll();
        }
        return result;
    }

    public static void main(String[] args) {
        ManualTopKSolver solver = new ManualTopKSolver();

        // Test 1: Unsorted input with k in the middle and descending output.
        int[] nums = {4, 1, 7, 2, 9, 3, 8};
        int k = 3;
        System.out.println("Standard: " + Arrays.toString(solver.topKLargest(nums, k)));

        // Test 2: Equal values tie at the selection boundary.
        System.out.println("Ties: " + Arrays.toString(
                solver.topKLargest(new int[]{5, 5, 5, 2, 1}, 2)));

        // Test 3: Negative values and both signed 32-bit extremes.
        System.out.println("Extremes: " + Arrays.toString(
                solver.topKLargest(new int[]{Integer.MIN_VALUE, -7, -2, Integer.MAX_VALUE}, 3)));

        // Test 4: An oversized k returns every input value.
        System.out.println("Clamped k: " + Arrays.toString(
                solver.topKLargest(new int[]{2, -1, 6}, 10)));

        // Test 5: Nonpositive k and empty or missing inputs give empty results.
        System.out.println("Zero k: " + Arrays.toString(solver.topKLargest(nums, 0)));
        System.out.println("Negative k: " + Arrays.toString(solver.topKLargest(nums, -1)));
        System.out.println("Empty input: " + Arrays.toString(solver.topKLargest(new int[0], k)));
        System.out.println("Missing input: " + Arrays.toString(solver.topKLargest(null, k)));

        // Test 6: A heap of size one retains just the maximum.
        System.out.println("One maximum: " + Arrays.toString(solver.topKLargest(nums, 1)));

        // Test 7: Compare both output modes and check that neither edits the input.
        int[] before = nums.clone();
        System.out.println("Heap order: " + Arrays.toString(solver.topKLargest(nums, k, false)));
        System.out.println("Descending: " + Arrays.toString(solver.topKLargest(nums, k, true)));
        if (!Arrays.equals(nums, before)) {
            throw new AssertionError("Input changed");
        }
        System.out.println("Original: " + Arrays.toString(nums));
    }

    private static final class MinHeap {
        private final int[] values;
        private int size;

        MinHeap(int capacity) {
            values = new int[capacity];
        }

        // The solver calls peek, replaceTop, and poll only on a nonempty heap.
        int peek() {
            return values[0];
        }

        void offer(int value) {
            int i = size++;
            values[i] = value;
            while (i > 0) {
                int parent = (i - 1) / 2;
                if (values[parent] <= values[i]) {
                    break;
                }
                swap(parent, i);
                i = parent;
            }
        }

        void replaceTop(int value) {
            values[0] = value;
            siftDown();
        }

        int poll() {
            int minimum = peek();
            int last = values[--size];
            if (size > 0) {
                replaceTop(last);
            }
            return minimum;
        }

        private void siftDown() {
            int i = 0;
            // Only indices below size / 2 have children.
            while (i < size / 2) {
                int left = 2 * i + 1;
                int right = left + 1;
                int smaller = left;
                if (right < size && values[right] < values[left]) {
                    smaller = right;
                }
                if (values[i] <= values[smaller]) {
                    break;
                }
                swap(i, smaller);
                i = smaller;
            }
        }

        private void swap(int i, int j) {
            int value = values[i];
            values[i] = values[j];
            values[j] = value;
        }
    }
}
```

## Python solution

Save as `manual_top_k.py` and run with Python 3.10 or later using `python3 manual_top_k.py`.

```python
class MinHeap:
    def __init__(self, capacity: int) -> None:
        self.values = [0] * capacity
        self.size = 0

    # The solver calls peek, replace_top, and poll only on a nonempty heap.
    def peek(self) -> int:
        return self.values[0]

    def offer(self, value: int) -> None:
        values = self.values
        i = self.size
        self.size += 1
        values[i] = value
        while i > 0:
            parent = (i - 1) // 2
            if values[parent] <= values[i]:
                break
            values[parent], values[i] = values[i], values[parent]
            i = parent

    def replace_top(self, value: int) -> None:
        self.values[0] = value
        self._sift_down()

    def poll(self) -> int:
        minimum = self.peek()
        self.size -= 1
        last = self.values[self.size]
        if self.size > 0:
            self.replace_top(last)
        return minimum

    def _sift_down(self) -> None:
        values = self.values
        i = 0
        # Only indices below size // 2 have children.
        while i < self.size // 2:
            left = 2 * i + 1
            right = left + 1
            smaller = left
            if right < self.size and values[right] < values[left]:
                smaller = right
            if values[i] <= values[smaller]:
                break
            values[i], values[smaller] = values[smaller], values[i]
            i = smaller


class ManualTopKSolver:
    def top_k_largest(
        self, nums: list[int] | None, k: int, descending: bool = True
    ) -> list[int]:
        # --- Validate the inputs and clamp the capacity ---
        if not nums or k <= 0:
            return []
        capacity = min(k, len(nums))

        # --- Keep the largest values seen so far ---
        heap = MinHeap(capacity)
        for value in nums:
            if heap.size < capacity:
                heap.offer(value)
            elif value > heap.peek():
                heap.replace_top(value)

        # --- Copy heap order or fill descending order from the back ---
        if not descending:
            return heap.values[:heap.size]
        result = [0] * capacity
        for i in range(len(result) - 1, -1, -1):
            result[i] = heap.poll()
        return result


if __name__ == "__main__":
    solver = ManualTopKSolver()

    # Test 1: Unsorted input with k in the middle and descending output.
    nums = [4, 1, 7, 2, 9, 3, 8]
    k = 3
    print("Standard:", solver.top_k_largest(nums, k))

    # Test 2: Equal values tie at the selection boundary.
    print("Ties:", solver.top_k_largest([5, 5, 5, 2, 1], 2))

    # Test 3: Negative values and both signed 32-bit extremes.
    min_int32 = -(1 << 31)
    max_int32 = (1 << 31) - 1
    print("Extremes:", solver.top_k_largest([min_int32, -7, -2, max_int32], 3))

    # Test 4: An oversized k returns every input value.
    print("Clamped k:", solver.top_k_largest([2, -1, 6], 10))

    # Test 5: Nonpositive k and empty or missing inputs give empty results.
    print("Zero k:", solver.top_k_largest(nums, 0))
    print("Negative k:", solver.top_k_largest(nums, -1))
    print("Empty input:", solver.top_k_largest([], k))
    print("Missing input:", solver.top_k_largest(None, k))

    # Test 6: A heap of size one retains just the maximum.
    print("One maximum:", solver.top_k_largest(nums, 1))

    # Test 7: Compare both output modes and check that neither edits the input.
    before = nums[:]
    print("Heap order:", solver.top_k_largest(nums, k, descending=False))
    print("Descending:", solver.top_k_largest(nums, k, descending=True))
    if nums != before:
        raise AssertionError("Input changed")
    print("Original:", nums)
```

Both programs print the same results. The last example checks the original array after exercising both output modes.

```text
Standard: [9, 8, 7]
Ties: [5, 5]
Extremes: [2147483647, -2, -7]
Clamped k: [6, 2, -1]
Zero k: []
Negative k: []
Empty input: []
Missing input: []
One maximum: [9]
Heap order: [7, 9, 8]
Descending: [9, 8, 7]
Original: [4, 1, 7, 2, 9, 3, 8]
```

## Time and space complexity

Let `n` be the input length and `k_eff = min(k, n)` for a valid nonempty input. The running time is `O(n log k_eff)` for `k_eff >= 2`. When `k_eff = 1` it is `O(n)`, since every value still needs a comparison or an insertion. A bound that covers both cases is `O(n log(k_eff + 1))`. Invalid or empty inputs return in `O(1)` time.

- The first `k_eff` entries are offered to the heap. Each sift up travels at most the heap height, or `O(log k_eff)` when `k_eff >= 2`.
- Each of the remaining `n - k_eff` entries gets one `O(1)` root comparison. A winning entry triggers one sift down, also bounded by the height.
- Descending extraction uses `k_eff` polls. For `k_eff >= 2` this takes `O(k_eff log k_eff)`, which is within the scan's worst-case bound because `k_eff <= n`. The heap-order copy takes `O(k_eff)`. The draft's insertion sort could add `O(k_eff²)`.

Extra space is `O(k_eff)`. The heap buffer holds `k_eff` slots and the output has the same length. Both sifts are iterative and use `O(1)` stack space. The input array is read in place.
