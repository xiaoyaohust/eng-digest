---
title: "用 DFS 收集树的叶子节点"
description: "按从左到右的顺序收集有序树的叶子，处理空子节点槽位，并用显式栈将任意分支数下的 DFS 辅助空间控制在 O(H)。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/collect-tree-leaves-with-dfs.zh-CN.png"
  alt: "用 DFS 收集树的叶子节点。深度优先搜索先收集左侧较深的叶子，再收集右侧较浅的叶子。"
  width: 1200
  height: 630
---

最左边的叶子可能比右边的叶子深好几层。要按从左到右的顺序收集叶子，就先走完左边的子树。无论一个节点只有两个子节点槽位，还是有一份任意长度的子节点列表，遍历思路都一样。

## 题目

给定一棵有序树的根节点 `root`，使用深度优先搜索（DFS）遍历整棵树，按从左到右的顺序返回所有叶子节点的值。叶子节点指没有任何子节点的节点。每个节点的子节点顺序决定了什么叫从左到右。空树返回空列表。

例如，根节点的三个子节点依次是 `2`、`3` 和 `4`。最左边的分支从 `2` 经过 `5` 到达叶子 `7`，中间的分支从 `3` 到达叶子 `8`，最右边的 `4` 自己就是叶子。预期结果是 `[7, 8, 4]`。

<figure>
  <a href="/images/coding/collect-tree-leaves-with-dfs/leaf-order-zh.svg" title="查看大图"><img src="/images/coding/collect-tree-leaves-with-dfs/leaf-order-zh.svg" width="600" height="478" loading="lazy" decoding="async" alt="一棵以 1 为根的有序树。左侧分支经过 2 和 5 到达叶子 7，中间分支经过 3 到达叶子 8，右侧分支直接到达叶子 4。节点 2 有一个空槽位。DFS 收集顺序为 7、8、4，BFS 收集顺序为 4、8、7。" /></a>
  <figcaption>图 1。DFS 走完一棵子树再向右处理下一棵。BFS 最先到达较浅的叶子 4。虚线表示跳过的空槽位。</figcaption>
</figure>

## 最优算法

### 从两个子节点槽位推广到有序列表

如果面试官给的是带 `left` 和 `right` 字段的二叉树节点，可以用 `node.left == null && node.right == null` 判断叶子。遇到叶子就追加它的值。遇到内部节点就先递归访问 `node.left`，再访问 `node.right`，每次调用一开始先处理空节点。

二叉树是每个节点最多有 $k$ 个子节点的树在 $k = 2$ 时的特例。用有序的 `children` 列表，并循环访问其中的槽位，就能支持两个槽位、三个槽位，也能支持各节点的分支数不同。只有左孩子的二叉树节点可以写成 `[left, null]`。遍历时跳过空槽位。扫描时只要没有遇到实际存在的子节点，就判定当前节点是叶子，所以空列表和全是空槽位的列表都表示叶子节点。

### 为什么 DFS 能保留叶子顺序

可以把结果看作前序 DFS 中出现的所有叶子。前序遍历先访问当前节点，再按顺序访问各个子树。某棵子树中的每片叶子都排在右侧兄弟子树的所有叶子之前。DFS 会先走完整棵子树，再对其余子树依次应用同一条规则。走到叶子时，就把它的值加入结果。这样在树的每一层都能保证顺序正确。

广度优先搜索（BFS）先处理较浅的节点。图 1 中它会得到 `[4, 8, 7]`，因为这三个叶子到根节点分别相隔一条边、两条边和三条边。

### 递归和显式栈

递归写法扫描子节点列表，遇到实际存在的子节点就递归下去。如果整张列表里没有这样的子节点，就追加当前节点的值。每一层调用都记得自己在列表中的位置。在 $H = N$ 的链状树上，调用栈会随整棵树一起增长。Java 可能抛出 `StackOverflowError`，Python 可能抛出 `RecursionError`。

如果显式栈里直接存待访问的节点，就从右到左压入子节点。最左侧的子节点最后入栈，因此最先出栈。在任意多叉树上，即使树高只有两个节点，这种写法也可能在栈中存放 $O(N)$ 个待访问的子节点。根节点如果有 $N - 1$ 个叶子孩子，这些孩子会同时入栈。

下面的实现把栈帧放在堆内存中。每个栈帧保存当前节点、遍历子节点槽位的迭代器，以及一个记录是否遇到过实际子节点的标记。每次只把下一个实际子节点压栈，走完它的子树，再回到原来的迭代器继续。这样既保留了逆序压入兄弟节点的访问顺序，栈中又只保留从根到当前节点的路径。树可能非常深时，可以使用这个版本。

## 边界情况与面试追问

| 输入或问题 | 情况 A（下文采用） | 情况 B（按面试官要求） |
| --- | --- | --- |
| 空树 | 根节点是 `null` 或 `None` 时返回 `[]`。 | |
| 单节点树 | 根节点本身是叶子，返回 `[root.val]`。 | 如果题目明确排除根节点，就对没有实际子节点的根节点做特判。 |
| 空子节点槽位 | 跳过 `null` 或 `None`。所有槽位都为空的节点仍然是叶子。 | 如果调用方保证每个子节点引用都有效，直接用空列表判断叶子。 |
| 重复值、负数或零值 | 每个叶子位置收集一个值，保留重复值、负数和零。 | |
| 叶子顺序 | 按列表中的存储顺序从左到右访问。 | 要从右到左收集，就反向遍历子节点槽位。调用方需要两种顺序时，可以把方向做成参数。 |
| 极深的偏斜树 | 两种写法都用 DFS。示例先在递归能安全运行的深度比较结果，再用显式栈遍历更深的链。 | |
| 共享节点或环 | 假设输入是有效的树。每个节点从根出发只有一条路径，无需记录已访问节点。 | 如果输入是每个节点只处理一次的 DAG 或图，下探之前按节点身份记录访问状态。节点只要有出边，即使指向已访问节点，也仍然有子节点。如果题目按到达共享叶子的路径计数，全局访问集合会漏掉部分结果，因此先确认计数规则。 |

## Java 解法

保存为 `LeafCollector.java`。用 `javac LeafCollector.java` 编译，再用 `java LeafCollector` 运行。三个解题方法分别是 `collectLeaves`、递归辅助方法 `dfs` 和 `collectLeavesIterative`。`main` 里的每个测试都调用同一个收集器实例。

```java
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Deque;
import java.util.Iterator;
import java.util.List;

class TreeNode {
    final int val;
    final List<TreeNode> children;

    TreeNode(int val, TreeNode... children) {
        this.val = val;
        this.children = Arrays.asList(children);
    }
}

public class LeafCollector {
    private static final class Frame {
        final TreeNode node;
        final Iterator<TreeNode> children;
        boolean hasChild;

        Frame(TreeNode node) {
            this.node = node;
            this.children = node.children.iterator();
        }
    }

    public List<Integer> collectLeaves(TreeNode root) {
        List<Integer> leaves = new ArrayList<>();
        dfs(root, leaves);
        return leaves;
    }

    private void dfs(TreeNode node, List<Integer> leaves) {
        // --- Handle empty tree ---
        if (node == null) {
            return;
        }

        // --- Recurse through real children left to right ---
        boolean hasChild = false;
        for (TreeNode child : node.children) {
            if (child != null) {
                hasChild = true;
                dfs(child, leaves);
            }
        }

        // --- Collect a leaf even if its slots contain nulls ---
        if (!hasChild) {
            leaves.add(node.val);
        }
    }

    public List<Integer> collectLeavesIterative(TreeNode root) {
        List<Integer> leaves = new ArrayList<>();

        // --- Handle empty tree ---
        if (root == null) {
            return leaves;
        }

        Deque<Frame> stack = new ArrayDeque<>();
        stack.push(new Frame(root));
        while (!stack.isEmpty()) {
            Frame frame = stack.peek();

            // --- Pick up at the next slot and descend into a real child ---
            if (frame.children.hasNext()) {
                TreeNode child = frame.children.next();
                if (child != null) {
                    frame.hasChild = true;
                    stack.push(new Frame(child));
                }
            } else {
                // --- Collect a leaf and return to its parent ---
                if (!frame.hasChild) {
                    leaves.add(frame.node.val);
                }
                stack.pop();
            }
        }
        return leaves;
    }

    public static void main(String[] args) {
        LeafCollector collector = new LeafCollector();

        // Test 1: Binary tree with two slots and missing children.
        TreeNode binary = new TreeNode(1,
                new TreeNode(2, new TreeNode(4, null, null), null),
                new TreeNode(3, null, new TreeNode(5, null, null)));
        System.out.println("Binary: " + collector.collectLeaves(binary));

        // Test 2: Empty tree has no leaves.
        System.out.println("Empty: " + collector.collectLeaves(null));

        // Test 3: A root without child slots is itself a leaf.
        TreeNode single = new TreeNode(42);
        System.out.println("Single: " + collector.collectLeavesIterative(single));

        // Test 4: Left-only and right-only chains each have one leaf.
        TreeNode leftChain = new TreeNode(1, new TreeNode(2, new TreeNode(3), null), null);
        TreeNode rightChain = new TreeNode(1, null, new TreeNode(2, null, new TreeNode(3)));
        System.out.println("Left chain: " + collector.collectLeaves(leftChain));
        System.out.println("Right chain: " + collector.collectLeavesIterative(rightChain));

        // Test 5: Fan-outs of three and four, with negative, zero, and duplicate leaves.
        TreeNode nary = new TreeNode(10,
                new TreeNode(-6),
                new TreeNode(20, new TreeNode(0), new TreeNode(-6), new TreeNode(0), new TreeNode(2)),
                new TreeNode(9));
        System.out.println("N-ary: " + collector.collectLeaves(nary));

        // Test 6: Both traversals preserve order in a deep tree with multiple leaves.
        TreeNode branch = new TreeNode(0, new TreeNode(8), null, new TreeNode(-3));
        int comparisonDepth = 256;
        TreeNode deep = branch;
        for (int i = 0; i < comparisonDepth; i++) {
            deep = new TreeNode(i, deep, null);
        }
        deep = new TreeNode(0, deep, new TreeNode(5));
        List<Integer> recursive = collector.collectLeaves(deep);
        List<Integer> iterative = collector.collectLeavesIterative(deep);
        if (!recursive.equals(iterative)) {
            throw new AssertionError("The traversals disagree");
        }
        System.out.println("Deep recursive: " + recursive);
        System.out.println("Deep iterative: " + iterative);

        // Test 7: Use the explicit stack alone on a chain far deeper than the comparison tree.
        int chainLength = 10_000;
        TreeNode veryDeep = new TreeNode(7);
        for (int i = 1; i < chainLength; i++) {
            veryDeep = new TreeNode(i, null, veryDeep);
        }
        System.out.println("Very deep iterative: " + collector.collectLeavesIterative(veryDeep));
    }
}
```

## Python 解法

保存为 `leaf_collector.py`，用 Python 3.10 或更高版本执行 `python3 leaf_collector.py`。三个方法与 Java 版对应。主程序中的每个测试都调用同一个收集器实例。

```python
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


class TreeNode:
    def __init__(self, val: int, *children: TreeNode | None) -> None:
        self.val = val
        self.children = list(children)


@dataclass
class Frame:
    node: TreeNode
    children: Iterator[TreeNode | None]
    has_child: bool = False


class LeafCollector:
    def collect_leaves(self, root: TreeNode | None) -> list[int]:
        leaves: list[int] = []
        self._dfs(root, leaves)
        return leaves

    def _dfs(self, node: TreeNode | None, leaves: list[int]) -> None:
        # --- Handle empty tree ---
        if node is None:
            return

        # --- Recurse through real children left to right ---
        has_child = False
        for child in node.children:
            if child is not None:
                has_child = True
                self._dfs(child, leaves)

        # --- Collect a leaf even if its slots contain None ---
        if not has_child:
            leaves.append(node.val)

    def collect_leaves_iterative(self, root: TreeNode | None) -> list[int]:
        leaves: list[int] = []

        # --- Handle empty tree ---
        if root is None:
            return leaves

        stack = [Frame(root, iter(root.children))]
        while stack:
            frame = stack[-1]

            # --- Pick up at the next slot and descend into a real child ---
            for child in frame.children:
                if child is not None:
                    frame.has_child = True
                    stack.append(Frame(child, iter(child.children)))
                    break
            else:
                # --- Collect a leaf and return to its parent ---
                if not frame.has_child:
                    leaves.append(frame.node.val)
                stack.pop()
        return leaves


if __name__ == "__main__":
    collector = LeafCollector()

    # Test 1: Binary tree with two slots and missing children.
    binary = TreeNode(
        1,
        TreeNode(2, TreeNode(4, None, None), None),
        TreeNode(3, None, TreeNode(5, None, None)),
    )
    print("Binary:", collector.collect_leaves(binary))

    # Test 2: Empty tree has no leaves.
    print("Empty:", collector.collect_leaves(None))

    # Test 3: A root without child slots is itself a leaf.
    single = TreeNode(42)
    print("Single:", collector.collect_leaves_iterative(single))

    # Test 4: Left-only and right-only chains each have one leaf.
    left_chain = TreeNode(1, TreeNode(2, TreeNode(3), None), None)
    right_chain = TreeNode(1, None, TreeNode(2, None, TreeNode(3)))
    print("Left chain:", collector.collect_leaves(left_chain))
    print("Right chain:", collector.collect_leaves_iterative(right_chain))

    # Test 5: Fan-outs of three and four, with negative, zero, and duplicate leaves.
    nary = TreeNode(
        10,
        TreeNode(-6),
        TreeNode(20, TreeNode(0), TreeNode(-6), TreeNode(0), TreeNode(2)),
        TreeNode(9),
    )
    print("N-ary:", collector.collect_leaves(nary))

    # Test 6: Both traversals preserve order in a deep tree with multiple leaves.
    branch = TreeNode(0, TreeNode(8), None, TreeNode(-3))
    comparison_depth = 256
    deep = branch
    for i in range(comparison_depth):
        deep = TreeNode(i, deep, None)
    deep = TreeNode(0, deep, TreeNode(5))
    recursive = collector.collect_leaves(deep)
    iterative = collector.collect_leaves_iterative(deep)
    if recursive != iterative:
        raise AssertionError("The traversals disagree")
    print("Deep recursive:", recursive)
    print("Deep iterative:", iterative)

    # Test 7: Use the explicit stack alone on a chain far deeper than the comparison tree.
    chain_length = 10_000
    very_deep = TreeNode(7)
    for i in range(1, chain_length):
        very_deep = TreeNode(i, None, very_deep)
    print("Very deep iterative:", collector.collect_leaves_iterative(very_deep))
```

## 预期输出

两个程序的输出如下。深树对比只构造几百层，让递归也能运行，并在左侧深处放两个叶子、在右侧浅处放一个叶子，用来检查顺序。最后一个测试在一条含 10,000 个节点的链上使用显式栈，整个过程不发起递归调用。

```text
Binary: [4, 5]
Empty: []
Single: [42]
Left chain: [3]
Right chain: [3]
N-ary: [-6, 0, -6, 0, 2, 9]
Deep recursive: [8, -3, 5]
Deep iterative: [8, -3, 5]
Very deep iterative: [7]
```

## 时间与空间复杂度

设 $N$ 为实际节点数，$E$ 为子节点槽位总数（包含空槽位），$H$ 为从根到叶子的最长路径上的节点数，$L$ 为叶子节点数。

**时间复杂度为 $O(N + E)$。** 两种实现都恰好访问每个实际节点一次，检查每个子节点槽位一次。列表只保存实际子节点时，每个槽位对应一条父子边。非空树有 $N - 1$ 条边，因此时间复杂度是 $O(N)$。如果每个节点的槽位数有固定上限，同样是线性时间。如果列表里可以有任意数量的空槽位，就要计入 $E$，因为每个空槽位也要读一次。在最坏情况下，每个槽位都可能影响输出，因此这种遍历达到了相应的时间下界。

**辅助空间复杂度为 $O(H)$。** 每层仍在执行的递归调用或显式栈帧都只保存常数大小的状态，并且每次只为一个子节点暂停。树高为对数级的平衡树使用 $O(\log N)$ 栈空间，退化成链时则使用 $O(N)$。结果需要保存 $L$ 个值，所以计入输出后的总额外空间为 $O(H + L)$。由于 $H$ 和 $L$ 都不超过 $N$，这也属于 $O(N)$。
