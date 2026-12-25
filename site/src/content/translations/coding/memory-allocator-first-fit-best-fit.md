---
title: "实现内存分配器：首次适应、最佳适应与区间合并"
description: "按地址与大小双索引维护空闲区间，在释放时合并相邻块，并用 Java 与 Python 实现两种分配策略。"
socialTitle: "内存分配器：首次适应与最佳适应"
socialDescription: "按地址和大小双树索引空闲块，实现合并、首次适应与最佳适应。"
lang: zh-CN
draft: false
---

## 题目

为地址区间 `[0, capacity)` 实现一个**模拟连续内存分配器**。`malloc(size)` 申请 `size` 个连续单位并返回起始地址；如果没有足够大的单个空闲区间，则返回 `-1`。`free(pointer)` 释放从 `pointer` 开始的那次分配。释放后彼此相接的空闲区间必须合并。支持两种分配策略：

- **首次适应（first-fit）：** 按起始地址升序选择第一个大小足够的空闲区间。
- **最佳适应（best-fit）：** 选择*最小*的、大小足够的空闲区间；大小相同时选起始地址更低的那个。

分配总是从选中区间的**前端**截取。请求大小和总容量都是正整数，`malloc(0)` 属于非法调用。释放从未返回过的地址、落在已分配块内部而非起始处的地址，或者已经释放过的地址，均视为非法。该类模拟的是地址簿记逻辑，并不管理真实的进程内存，也不返回可解引用的指针。

例如，当 `capacity = 20` 时，`malloc(6)` 返回 `0`，接着 `malloc(5)` 返回 `6`。释放 `0` 后空闲区间变为 `[0,6)` 和 `[11,20)`；再释放 `6` 会把所有区间合并回 `[0,20)`。算法接收输入的 `capacity` 和每次请求的 `size`，示例里的 `20`、`6` 和 `5` 只是用例，不是写死的规则。

## 支撑设计的两条核心不变量

维护 `allocated[pointer] = size`，否则 `free(pointer)` 无法知道这次分配在哪里结束。用左闭右开区间 `[start, start + size)` 表示空闲块，并按 `start` 排序。始终保持一条不变量：空闲区间互不重叠且**绝不相邻**，一旦相邻就立即合并。

释放 `[p, p + size)` 时，只需检查紧靠 `p` 左侧的前驱空闲区间和右侧的第一个后继空闲区间。如果前驱恰好在 `p` 结束，就移除它并向左扩张；如果后继恰好从释放区间的右端开始，就移除它并向右扩张。最后一次性插入合并后的区间。无论释放顺序有多随机，每次操作都会重新恢复“空闲区间互不相邻”的不变量。

为了支持最佳适应，再增加一个按 `(size, start)` 排序的二级索引。对 `(requestedSize, -1)` 做下界查询（lower bound），即可在满足需求的块中找出最小的那个，并在大小相同时确定性地选出地址最低的块。每当空闲块被拆分或合并时，**必须先把旧条目从两个索引中都删掉，再把新条目同时插入两个索引**。如果元素仍在有序集合内部时就修改影响排序的字段，会破坏树索引结构。

```text
allocated:    pointer -> requested size
byAddress:    (start, size) ordered by start  -> first-fit and neighbors
bySize:       (size, start) ordered by size   -> best-fit lower bound

malloc: choose -> remove old free block -> allocate its front -> insert remainder
free:   recover size -> remove touching neighbors -> insert merged free block
```

一种容易想到的替代方案是用数组为每个地址建一个槽位。这在 20 格的示例里写起来很简单，但 `malloc(k)` 可能需要扫描整个容量，释放或检查单个槽位的开销也与地址空间大小成正比，而不是与区间数成正比。区间表示法占用的空间只与存活分配数和空闲块数成正比。单个按大小排序的堆也解决不了最佳适应：堆顶暴露的是*全局最小*的块，而不是**至少为 `k`** 的最小块。

## Java 实现

保存为 `Main.java`，使用 Java 17 或更高版本运行。Java 的 [`TreeMap`](https://docs.oracle.com/javase/8/docs/api/java/util/TreeMap.html) 提供按地址排序以及前驱/后继查找；[`TreeSet`](https://docs.oracle.com/en/java/javase/26/docs/api/java.base/java/util/TreeSet.html) 提供按大小排序的下界查询。`Block` record 是不可变对象，因此在块尺寸变化时先删除再重新插入，能保证两棵树始终一致。

```java
import java.util.*;

enum Fit { FIRST, BEST }

class MemoryAllocator {
    private record Block(int start, int size) {}

    private final int capacity;
    private final Fit fit;
    private final TreeMap<Integer, Block> byAddress = new TreeMap<>();
    private final TreeSet<Block> bySize = new TreeSet<>(
            Comparator.comparingInt(Block::size).thenComparingInt(Block::start));
    private final Map<Integer, Integer> allocated = new HashMap<>();

    MemoryAllocator(int capacity, Fit fit) {
        if (capacity <= 0 || fit == null) throw new IllegalArgumentException("Invalid configuration");
        this.capacity = capacity;
        this.fit = fit;
        addFree(new Block(0, capacity));
    }

    public int malloc(int size) {
        if (size <= 0) throw new IllegalArgumentException("Size must be positive");

        // First-fit scans addresses; best-fit uses the size index's lower bound.
        Block chosen = null;
        if (fit == Fit.FIRST) {
            for (Block block : byAddress.values()) {
                if (block.size() >= size) {
                    chosen = block;
                    break;
                }
            }
        } else {
            chosen = bySize.ceiling(new Block(-1, size));
        }
        if (chosen == null) return -1;

        // Split only after removing the old block from both ordered indexes.
        removeFree(chosen);
        int pointer = chosen.start();
        int remainder = chosen.size() - size;
        if (remainder > 0) addFree(new Block(pointer + size, remainder));
        allocated.put(pointer, size);
        return pointer;
    }

    public void free(int pointer) {
        Integer size = allocated.remove(pointer);
        if (size == null) throw new IllegalArgumentException("Invalid or freed pointer");

        int start = pointer;
        int end = pointer + size;

        // Only the immediate predecessor and successor can touch this interval.
        Map.Entry<Integer, Block> left = byAddress.lowerEntry(start);
        if (left != null && left.getValue().start() + left.getValue().size() == start) {
            Block block = left.getValue();
            removeFree(block);
            start = block.start();
        }
        Map.Entry<Integer, Block> right = byAddress.ceilingEntry(start);
        if (right != null && right.getKey() == end) {
            Block block = right.getValue();
            removeFree(block);
            end += block.size();
        }
        addFree(new Block(start, end - start));
    }

    public List<String> freeRanges() {
        List<String> ranges = new ArrayList<>();
        for (Block block : byAddress.values()) {
            ranges.add("[" + block.start() + "," + (block.start() + block.size()) + ")");
        }
        return ranges;
    }

    private void addFree(Block block) {
        if (byAddress.putIfAbsent(block.start(), block) != null || !bySize.add(block)) {
            throw new IllegalStateException("Free indexes disagree");
        }
    }

    private void removeFree(Block block) {
        if (!block.equals(byAddress.remove(block.start())) || !bySize.remove(block)) {
            throw new IllegalStateException("Free indexes disagree");
        }
    }
}

public class Main {
    public static void main(String[] args) {
        // Test 1: Freeing adjacent allocations in a different order coalesces the full range.
        MemoryAllocator merging = new MemoryAllocator(20, Fit.FIRST);
        int a = merging.malloc(6), b = merging.malloc(5), c = merging.malloc(4);
        merging.free(b);
        merging.free(a);
        merging.free(c);
        System.out.println("Test 1: " + (a == 0 && b == 6 && c == 11
                && merging.freeRanges().equals(List.of("[0,20)")))); // true

        // Test 2: The same holes make first-fit choose address 4 and best-fit choose 15.
        MemoryAllocator first = new MemoryAllocator(30, Fit.FIRST);
        MemoryAllocator best = new MemoryAllocator(30, Fit.BEST);
        int[] requests = {4, 8, 3, 7, 8};
        int[] firstPointers = new int[requests.length];
        int[] bestPointers = new int[requests.length];
        for (int i = 0; i < requests.length; i++) {
            firstPointers[i] = first.malloc(requests[i]);
            bestPointers[i] = best.malloc(requests[i]);
        }
        first.free(firstPointers[1]); first.free(firstPointers[3]);
        best.free(bestPointers[1]); best.free(bestPointers[3]);
        System.out.println("Test 2: " + (first.malloc(6) == 4 && best.malloc(6) == 15)); // true

        // Test 3: Equal-size best-fit holes choose the lower starting address.
        MemoryAllocator tied = new MemoryAllocator(24, Fit.BEST);
        int t0 = tied.malloc(6), t1 = tied.malloc(6);
        int t2 = tied.malloc(6), t3 = tied.malloc(6);
        tied.free(t0); tied.free(t2);
        System.out.println("Test 3: " + (t1 == 6 && t3 == 18 && tied.malloc(5) == 0)); // true

        // Test 4: Ten free units in two separated holes cannot satisfy an eight-unit request.
        MemoryAllocator fragmented = new MemoryAllocator(20, Fit.FIRST);
        int f0 = fragmented.malloc(5); fragmented.malloc(5);
        int f2 = fragmented.malloc(5); fragmented.malloc(5);
        fragmented.free(f0); fragmented.free(f2);
        System.out.println("Test 4: " + (fragmented.malloc(8) == -1
                && fragmented.freeRanges().equals(List.of("[0,5)", "[10,15)")))); // true

        // Test 5: A second free of the same pointer is rejected.
        MemoryAllocator checked = new MemoryAllocator(10, Fit.FIRST);
        int p = checked.malloc(4);
        checked.free(p);
        boolean rejected = false;
        try { checked.free(p); } catch (IllegalArgumentException expected) { rejected = true; }
        System.out.println("Test 5: " + rejected); // true
    }
}
```

## Python 实现

Python 内置的 `bisect` 虽然能很快找到插入位置，但往底层列表里插入仍需 `O(F)` 时间搬移元素，[Python 官方文档](https://docs.python.org/3/library/bisect.html)明确指出了这一开销。为了在不引入第三方库的前提下保持对数级的插入、删除和下界查找，下面的实现附带了一个紧凑的 AVL 有序索引。它服务于分配器的两棵树，并不是多套独立的分配算法。

```python
class _Node:
    __slots__ = ("key", "left", "right", "height")

    def __init__(self, key):
        self.key = key
        self.left = None
        self.right = None
        self.height = 1


class _AVLIndex:
    def __init__(self):
        self.root = None

    @staticmethod
    def _height(node):
        return node.height if node else 0

    def _update(self, node):
        node.height = 1 + max(self._height(node.left), self._height(node.right))

    def _rotate_left(self, node):
        parent = node.right
        node.right = parent.left
        parent.left = node
        self._update(node)
        self._update(parent)
        return parent

    def _rotate_right(self, node):
        parent = node.left
        node.left = parent.right
        parent.right = node
        self._update(node)
        self._update(parent)
        return parent

    def _balance(self, node):
        self._update(node)
        tilt = self._height(node.left) - self._height(node.right)
        if tilt > 1:
            if self._height(node.left.left) < self._height(node.left.right):
                node.left = self._rotate_left(node.left)
            return self._rotate_right(node)
        if tilt < -1:
            if self._height(node.right.right) < self._height(node.right.left):
                node.right = self._rotate_right(node.right)
            return self._rotate_left(node)
        return node

    def _insert(self, node, key):
        if node is None:
            return _Node(key)
        if key < node.key:
            node.left = self._insert(node.left, key)
        elif key > node.key:
            node.right = self._insert(node.right, key)
        else:
            raise ValueError("Duplicate free block")
        return self._balance(node)

    def _delete(self, node, key):
        if node is None:
            raise KeyError("Missing free block")
        if key < node.key:
            node.left = self._delete(node.left, key)
        elif key > node.key:
            node.right = self._delete(node.right, key)
        else:
            if node.left is None:
                return node.right
            if node.right is None:
                return node.left
            successor = node.right
            while successor.left:
                successor = successor.left
            node.key = successor.key
            node.right = self._delete(node.right, successor.key)
        return self._balance(node)

    def add(self, key):
        self.root = self._insert(self.root, key)

    def remove(self, key):
        self.root = self._delete(self.root, key)

    def lower_bound(self, key):
        node, answer = self.root, None
        while node:
            if node.key >= key:
                answer, node = node.key, node.left
            else:
                node = node.right
        return answer

    def predecessor(self, key):
        node, answer = self.root, None
        while node:
            if node.key < key:
                answer, node = node.key, node.right
            else:
                node = node.left
        return answer

    def ordered(self):
        stack, node = [], self.root
        while stack or node:
            while node:
                stack.append(node)
                node = node.left
            node = stack.pop()
            yield node.key
            node = node.right


class MemoryAllocator:
    def __init__(self, capacity, fit):
        if not isinstance(capacity, int) or capacity <= 0 or fit not in ("first", "best"):
            raise ValueError("Invalid configuration")
        self.capacity = capacity
        self.fit = fit
        self.by_address = _AVLIndex()
        self.by_size = _AVLIndex()
        self.allocated = {}
        self._add_free(0, capacity)

    def malloc(self, size):
        if not isinstance(size, int) or size <= 0:
            raise ValueError("Size must be positive")

        # First-fit scans starts; best-fit finds the first size at least size.
        if self.fit == "first":
            chosen = next((key for key in self.by_address.ordered() if key[1] >= size), None)
        else:
            entry = self.by_size.lower_bound((size, -1))
            chosen = (entry[1], entry[0]) if entry else None
        if chosen is None:
            return -1

        # Remove the original hole, allocate its front, and index the remainder.
        start, available = chosen
        self._remove_free(start, available)
        if available > size:
            self._add_free(start + size, available - size)
        self.allocated[start] = size
        return start

    def free(self, pointer):
        size = self.allocated.pop(pointer, None)
        if size is None:
            raise ValueError("Invalid or freed pointer")

        start, end = pointer, pointer + size
        left = self.by_address.predecessor((start, -1))
        if left and left[0] + left[1] == start:
            self._remove_free(*left)
            start = left[0]
        right = self.by_address.lower_bound((start, -1))
        if right and right[0] == end:
            self._remove_free(*right)
            end += right[1]
        self._add_free(start, end - start)

    def free_ranges(self):
        return [f"[{start},{start + size})" for start, size in self.by_address.ordered()]

    def _add_free(self, start, size):
        self.by_address.add((start, size))
        self.by_size.add((size, start))

    def _remove_free(self, start, size):
        self.by_address.remove((start, size))
        self.by_size.remove((size, start))


if __name__ == "__main__":
    # Test 1: Freeing adjacent allocations in a different order coalesces the full range.
    merging = MemoryAllocator(20, "first")
    a, b, c = merging.malloc(6), merging.malloc(5), merging.malloc(4)
    merging.free(b)
    merging.free(a)
    merging.free(c)
    print("Test 1:", (a, b, c) == (0, 6, 11) and merging.free_ranges() == ["[0,20)"])  # True

    # Test 2: The same holes make first-fit choose address 4 and best-fit choose 15.
    first, best = MemoryAllocator(30, "first"), MemoryAllocator(30, "best")
    requests = [4, 8, 3, 7, 8]
    first_pointers = [first.malloc(size) for size in requests]
    best_pointers = [best.malloc(size) for size in requests]
    first.free(first_pointers[1]); first.free(first_pointers[3])
    best.free(best_pointers[1]); best.free(best_pointers[3])
    print("Test 2:", first.malloc(6) == 4 and best.malloc(6) == 15)  # True

    # Test 3: Equal-size best-fit holes choose the lower starting address.
    tied = MemoryAllocator(24, "best")
    t0, t1, t2, t3 = [tied.malloc(6) for _ in range(4)]
    tied.free(t0)
    tied.free(t2)
    print("Test 3:", t1 == 6 and t3 == 18 and tied.malloc(5) == 0)  # True

    # Test 4: Ten free units in two separated holes cannot satisfy an eight-unit request.
    fragmented = MemoryAllocator(20, "first")
    f0, _, f2, _ = [fragmented.malloc(5) for _ in range(4)]
    fragmented.free(f0)
    fragmented.free(f2)
    print("Test 4:", fragmented.malloc(8) == -1
          and fragmented.free_ranges() == ["[0,5)", "[10,15)"])  # True

    # Test 5: A second free of the same pointer is rejected.
    checked = MemoryAllocator(10, "first")
    pointer = checked.malloc(4)
    checked.free(pointer)
    try:
        checked.free(pointer)
        rejected = False
    except ValueError:
        rejected = True
    print("Test 5:", rejected)  # True
```

## 复杂度与权衡

设 `F` 为空闲区间数量，`A` 为存活分配数量。首次适应按地址顺序检查空闲块，因此 `malloc` 最坏为 **O(F)**，拆分选中区间另需 `O(log F)` 维护树索引。最佳适应通过 `(size, start)` 做下界查找，因此 `malloc` 为 **O(log F)**。`free` 至多定位两个相邻块并更新常数条树节点，耗时 **O(log F)**。两份实现均占用 **O(F + A)** 空间。Python 的 AVL 辅助类保证了有序操作最坏也是对数时间，Java 的有序集合则直接提供这一保证。哈希表 `allocated` 的访问期望为 O(1)。

首次适应实现简单，通常不太容易留下极小的残余碎片，但可能需要扫描很多空洞。最佳适应查找快且能保留大块空间，可从 8 字节空洞里分配 7 字节后剩下的 1 字节碎片往往毫无用处。两种策略都无法消除**外部碎片**：分散在不同空洞里的 10 个空闲单位满足不了一次 8 单位的连续请求。生产级分配器常采用尺寸分级、分桶、分页或内存紧缩，但那些引入的是与本题精确连续区间不同的契约。

如果面试官进一步要求 **O(log F) 的首次适应**，可以在按地址排序的平衡树中为每个节点增广维护“子树最大空闲块大小”。只要左子树的最大值满足需求就向左下行；否则检查当前块，再向右下行。这种增广树是完全成立的扩展，但标准 `TreeMap` 或 `bisect` 并不暴露子树最大值。本文的双索引解法聚焦于题目指定的首次适应与最佳适应行为，同时把二者的查找开销差异讲清楚。
