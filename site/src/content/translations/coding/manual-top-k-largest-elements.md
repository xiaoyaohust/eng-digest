---
title: "手动实现 Top K 最大元素：禁用内置优先队列和排序"
description: "用数组实现最小堆，选出最大的 k 个元素，支持堆顺序或降序输出，并比较 Quickselect 和频次分桶的取舍。附可运行的 Java 和 Python 代码。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/manual-top-k-largest-elements.zh-CN.png"
  alt: "手动实现 Top K。堆中有 7、9 和 8，依次弹出最小值，从右向左写入结果，得到 9、8、7。"
  width: 1200
  height: 630
---

只需要最大的三个数时，三个变量就够了。如果要保留多少个数由调用方决定，问题就变成了：怎样快速找到并替换当前最小的候选值？最小堆把这个候选值放在堆顶。最后还可以用同一个堆生成降序结果。

## 题目

给定长度为 `n` 的整数数组 `nums` 和正整数 `k`，返回 `nums` 中最大的 `k` 个元素。不同位置上的相同值分别计数。可选参数 `descending` 默认为 `true`，设为 `false` 时可以按任意顺序返回。

数据结构需要手动实现。Java 禁用 `PriorityQueue`、`Arrays.sort`、`Collections.sort` 和 `Stream.sorted`，Python 禁用 `heapq`、`sorted()` 和 `list.sort()`。

例如，`nums = [4, 1, 7, 2, 9, 3, 8]`、`k = 3` 时，降序结果为 `[9, 8, 7]`。当 `descending = false` 时，`[7, 9, 8]` 也是有效结果。代码从调用方接收 `k` 和输出顺序，并根据输入长度和 `k` 决定堆的容量。

## 先看固定的小 k

如果面试官保证 `k = 3`，维护 `first`、`second` 和 `third` 即可。新值应该排第一时，把原来的第一和第二依次往后移。否则依次判断新值是否应该放在第二或第三位。每个元素最多比较三次，再做几次赋值，只扫描一遍，耗时 `O(n)`，额外空间为 `O(1)`。用长度为 3 的有序数组也可以。记录已经填了几个位置，就能用整个整数范围来存放候选值。

暴力做法是反复扫描尚未选中的位置，每次取一个最大值。对合法的 `k`，耗时 `O(n * k)`。如果允许库排序，可以复制并排序整个数组，再取最大的那段后缀，作为 `O(n log n)` 的比较排序基线。对于可变的 `k`，即使用有序数组只存候选值，每次插入也可能移动 `O(k)` 个元素。堆把需要比较的候选值放在固定下标上，并能在对数时间内恢复堆序。

## 用最小堆保留当前最大的元素

对非空输入和正整数 `k`，设 `k_eff = min(k, n)`。处理完每个元素后，堆中保留已读元素里最大的 `min(已读元素个数, k_eff)` 个值。堆未满时，`offer` 把新值追加到末尾，只要它比父节点小就向上交换。

堆满后，堆顶是已保留值里最小的，也是进入 Top K 的门槛。读取它只需 `O(1)`。如果新值小于或等于门槛，已有 `k_eff` 个值至少和它一样大。新值与堆顶相等时，换进去也只会用一个相同的值替代堆顶，跳过它仍能保留正确的重复次数。如果新值大于堆顶，就用它替换堆顶。每处理一个元素，这条不变式都成立。

大小为 `k_eff` 的最大堆在堆顶暴露的是已保留值里的最大值。最小的候选值可能在任一叶节点，查找时可能需要扫描。也可以对整个输入建最大堆，再弹出最大的 `k_eff` 个值，不过这种做法需要拿到完整数组。容量受限的最小堆在替换时还能少做一次调整。直接把新值写到堆顶，只执行一次 `siftDown`，每一步与较小的子节点比较。先弹出再插入则可能需要修复两次堆序。

<figure>
  <a href="/images/coding/manual-top-k-largest-elements/heap-flow-zh.svg" title="查看原图"><img src="/images/coding/manual-top-k-largest-elements/heap-flow-zh.svg" width="640" height="714" loading="lazy" decoding="async" alt="先用 4、1、7 填满容量为 3 的堆。之后堆中存有 4、9、7。3 小于堆顶 4，跳过。用 8 替换 4 并下沉，得到 7、9、8。依次弹出 7、8、9，写入结果下标 2、1、0。" /></a>
  <figcaption>图 1. 堆满后，将新值与门槛比较。提取时，每次将最小值写入结果中最靠右的空位。</figcaption>
</figure>

### 逐步走查数组

二叉堆可以存在从零编号的数组里。下标 `i > 0` 的节点，其父节点在 `(i - 1) / 2`，这里使用整数除法。左右子节点分别在 `2 * i + 1` 和 `2 * i + 2`，前提是下标小于堆的当前元素数。只有小于 `size / 2` 的下标才有子节点。先检查这个条件再计算子节点下标，也能保证 Java 的下标运算处于整数范围内。

<div class="table-scroll" role="region" aria-label="读入每个元素后的堆数组" tabindex="0">

| 读入 | 操作 | 堆数组 |
| --- | --- | --- |
| `4` | 插入下标 `0`。 | `[4]` |
| `1` | 插入下标 `1`，再和父节点 `0` 交换。 | `[1, 4]` |
| `7` | 插入下标 `2`。父节点 `0` 的值已经更小。 | `[1, 4, 7]` |
| `2` | 替换堆顶 `1`。两个子节点都大于 `2`。 | `[2, 4, 7]` |
| `9` | 替换堆顶 `2`，再和较小的子节点交换，即下标 `1` 的 `4`。 | `[4, 9, 7]` |
| `3` | 门槛是 `4`，跳过。 | `[4, 9, 7]` |
| `8` | 替换堆顶 `4`，再和较小的子节点交换，即下标 `2` 的 `7`。 | `[7, 9, 8]` |

</div>

### 提取降序结果

`poll()` 先保存堆顶，把最后一个有效元素移到下标 `0`，缩小堆的有效范围。如果堆中还有元素，就执行下沉。每次调用都会拿到剩余元素中的最小值。例子中，先弹出 `7` 写入结果下标 `2`，堆调整为 `[8, 9]`。再弹出 `8` 写入下标 `1`，弹出 `9` 写入下标 `0`，得到 `[9, 8, 7]`。

这一步就是堆排序的提取阶段。原草稿对已保留的值做插入排序，移动元素最多耗时 `O(k_eff²)`，当 `k_eff` 接近 `n` 时会退化到平方级。对于 `k_eff >= 2`，连续弹出最多耗时 `O(k_eff log k_eff)`。如果允许任意顺序，以 `O(k_eff)` 的时间复制堆的有效部分即可返回。

## 确认边界情况

<div class="table-scroll" role="region" aria-label="默认合约和其他约定" tabindex="0">

| 输入或要求 | 情况 A，下方代码采用 | 情况 B，合约改变时 |
| --- | --- | --- |
| `k <= 0`、空数组或 `null` / `None` | 返回空结果。 | 严格合约可以对负数 `k` 或缺失输入抛出 `IllegalArgumentException` 或 `ValueError`。另行确认零和空数组是否合法。 |
| `k > n` | 把容量截断到 `n`，返回所有元素。 | 请求越界时抛出参数异常。 |
| 重复值或门槛处并列 | 按位置计数。`[5, 5, 5, 2]`、`k = 2` 时返回 `[5, 5]`。 | 如果要求不同的值，用 `HashSet` 或 Python 的 `set` 在入堆判断前过滤已见过的值。集合最多为每种不同的输入值存一项。 |
| 未指定顺序 | 默认弹出堆顶并从后往前填充，返回降序结果。 | 允许任意顺序时传入 `descending = false`，直接复制堆。 |
| 负数和 32 位整数边界 | 直接用 `<`、`>` 或带等号的比较。通过堆大小判断槽位是否有效，`Integer.MIN_VALUE` 和 `Integer.MAX_VALUE` 可以正常参与比较。 | Java 用 `a - b` 做比较可能溢出。即使后来限制了数值范围，也可以沿用直接比较。 |
| 流式输入或内存中的可变数组 | 堆只读取一遍数据，输入保持原样。对于长度未知的流，逐步扩堆，最多保留 `k` 项，流结束后按实际堆大小提取。 | 如果数组支持随机访问并允许重排，可以用原地 Quickselect。 |

</div>

## 追问时如何选算法

### 禁用堆，或允许无序输出

**Quickselect（快速选择）**围绕枢轴做分区。三路分区把数组划成小于、等于和大于枢轴的三段。目标是升序排名对应的下标 `n - k_eff`。目标落在等值段时，边界已经确定。否则只在包含目标的那一侧继续分区。例如，对 `[4, 1, 7, 2, 9, 3, 8]` 选 `7` 为枢轴，得到四个较小值、一个等值和两个较大值。下标 `4` 落在等值段。从这个边界开始的后缀包含最大的三个值，顺序不限，边界值本身就是第三大。

使用随机枢轴的迭代版 Quickselect 期望耗时 `O(n)`。如果分区反复严重偏斜，最坏耗时 `O(n²)`。除返回结果的副本外，工作空间为 `O(1)`。它会重排数组并反复访问某些区间，需要随机访问。先复制再做选择会额外占用 `O(n)` 空间。如果结果必须降序，对选中的后缀手写比较排序即可。禁止堆时可以用归并排序，对于 `k_eff >= 2` 会增加 `O(k_eff log k_eff)` 时间，还有相应的空间开销。

### 改为按频次排名

对于 **Top K Frequent Elements（出现频率最高的 K 个元素）**，先用 `HashMap` 或 Python 字典统计每种值的出现次数。设有 `m` 种不同的值，容量受限的最小堆存放 `(num, freq)`，按频次比较。除计数表外，候选值只占 `O(min(k, m))` 空间。当 `2 <= k <= m`，选择阶段耗时 `O(m log k)`，当 `k = 1` 时耗时 `O(m)`。计数的期望时间为 `O(n)`，空间为 `O(m)`。

采用 **Bucket Sort（桶排序）** 时，把每种值放入以其频次为下标的桶。最高频次是 `n`，因此开 `n + 1` 个桶位就够了。从第 `n` 个桶向下扫，取够需要的不同值就停止。使用哈希计数时，计数、分桶和扫描合计期望耗时 `O(n)`，空间为 `O(n)`。如果同一个桶里的元素也必须有序，先确认频次并列时按什么规则输出。

<figure>
  <a href="/images/coding/manual-top-k-largest-elements/heap-and-choices-zh.svg" title="查看原图"><img src="/images/coding/manual-top-k-largest-elements/heap-and-choices-zh.svg" width="640" height="700" loading="lazy" decoding="async" alt="以 7 为根、9 为左子节点、8 为右子节点的树，对应数组下标 0、1、2。父节点下标是 (i 减 1) 除以 2 后向下取整。子节点下标是 2i 加 1 和 2i 加 2。最小堆适合流式输入和有序输出，Quickselect 适合可变数组，频次分桶适合按频次排名。" /></a>
  <figcaption>图 2. 树上的位置对应数组下标。选择哪种算法取决于排名依据、输入方式和输出是否需要有序。</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Top K 方案对比" tabindex="0">

| 方案 | 时间 | 额外工作空间，不计输出 | 适用场景 |
| --- | --- | --- | --- |
| 容量受限的数值最小堆 | `k_eff >= 2` 时最坏为 `O(n log k_eff)` | `O(k_eff)` | 单遍读取、限制空间，可选降序输出。 |
| 迭代版 Quickselect | 期望 `O(n)`，最坏 `O(n²)` | 原地 `O(1)` | 在可变数组上求无序 Top K 或第 k 大。 |
| 频次表加分桶 | 期望 `O(n)` | `O(n)` | 求出现频率最高的值，可以容纳 `n + 1` 个桶位。 |
| 频次表加容量受限的堆 | 计数期望 `O(n)`，`2 <= k <= m` 时选择耗时 `O(m log k)` | `O(m + min(k, m))` | 求出现频率最高的值，计数后只需要保留一小批候选值。 |

</div>

### 面试里怎么说明选择

1. 确认要的是最大的几个值、第 k 大的值，还是出现频率最高的值。同时确认并列规则、输出顺序，以及能否修改输入。
2. 给出基线方案。如果 `k` 固定为 3，三个槽位就够了。对于任意 `k`，反复扫描也能解，但相同位置会被反复检查。
3. 说明选择和代价。“如果输入只读或来自数据流，而且结果要降序，我会手写最小堆保留最大的 `k` 个值，再从后往前填结果。如果数组可以重排，而且输出允许无序，我会考虑期望线性时间的 Quickselect。”

## Java 解法

保存为 `ManualTopKSolver.java`。用 `javac ManualTopKSolver.java` 编译，再用 `java ManualTopKSolver` 运行。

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

## Python 解法

保存为 `manual_top_k.py`，使用 Python 3.10 或更高版本运行 `python3 manual_top_k.py`。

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

两个程序的输出完全一致。最后一组用例跑完两种输出模式后，会检查输入数组是否有变化。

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

## 时间与空间复杂度

设 `n` 为输入长度，对于合法的非空输入，`k_eff = min(k, n)`。当 `k_eff >= 2` 时，运行时间为 `O(n log k_eff)`。当 `k_eff = 1` 时，仍需比较或插入每个值，耗时 `O(n)`。同时覆盖这两种情况的写法是 `O(n log(k_eff + 1))`。非法或空输入在 `O(1)` 时间内返回。

- 前 `k_eff` 个元素逐个入堆。每次上浮最多走过堆的高度，`k_eff >= 2` 时耗时 `O(log k_eff)`。
- 余下的 `n - k_eff` 个元素各做一次 `O(1)` 的堆顶比较。只有超过门槛的元素才会触发一次下沉，最多走过堆的高度。
- 降序提取需要弹出 `k_eff` 次。当 `k_eff >= 2` 时耗时 `O(k_eff log k_eff)`，因为 `k_eff <= n`，这一项包含在扫描的最坏时间上界内。复制堆顺序的耗时是 `O(k_eff)`。原草稿的插入排序可能增加 `O(k_eff²)` 的耗时。

额外空间为 `O(k_eff)`。堆数组有 `k_eff` 个槽位，输出也是同样的长度。上浮和下沉都用迭代，只需 `O(1)` 栈空间。代码直接读取输入数组。
