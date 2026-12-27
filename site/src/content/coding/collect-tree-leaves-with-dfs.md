---
title: "Collect Tree Leaves with DFS"
description: "Collect leaves in left-to-right order in any ordered tree, handle missing children, and use an explicit DFS stack that takes O(H) space even when nodes have many children."
date: 2026-12-27
difficulty: easy
patterns: [depth-first-search, recursion, stack]
languages: [java, python]
tags: [trees, tree-traversal, interview]
draft: false
socialImage:
  src: "/social/collect-tree-leaves-with-dfs.png"
  alt: "Collect Tree Leaves with DFS. Depth-first search reports a deep leaf on the left before a shallow leaf on the right."
  width: 1200
  height: 630
---

A leaf on the far left can sit several levels below a leaf on the right. If you need the leaves in left-to-right order, finish the left subtree first. The same idea works whether a node has two child slots or a list of any length.

## Problem statement

Given the root `root` of an ordered tree, use depth-first search (DFS) to traverse the tree and return the values of all leaf nodes from left to right. A leaf is a node with no children. The order of each node's children defines what left to right means. Return an empty list for an empty tree.

For example, suppose the root's children are `2`, `3`, and `4`. The leftmost branch goes from `2` through `5` to leaf `7`. The middle branch goes from `3` to leaf `8`. The rightmost child `4` is already a leaf. The expected answer is `[7, 8, 4]`.

<figure>
  <a href="/images/coding/collect-tree-leaves-with-dfs/leaf-order-en.svg" title="View full size"><img src="/images/coding/collect-tree-leaves-with-dfs/leaf-order-en.svg" width="600" height="478" loading="lazy" decoding="async" alt="An ordered tree with root 1. The left branch passes through 2 and 5 to leaf 7, the middle branch passes through 3 to leaf 8, and the right branch is leaf 4. Node 2 has an unused child slot. DFS collects 7, 8, 4. BFS collects 4, 8, 7." /></a>
  <figcaption>Figure 1. DFS finishes each subtree before moving right. BFS reaches the shallower leaf 4 first. The dashed slot is ignored.</figcaption>
</figure>

## Optimal algorithm

### From two child slots to an ordered list

If the interviewer gives a binary node with `left` and `right` fields, check `node.left == null && node.right == null`. Append the value for a leaf. For an internal node, call DFS on `node.left`, then on `node.right`, with an empty-node check at the start of each call.

A binary tree is the $k = 2$ case of a tree with up to $k$ children per node. Use an ordered `children` list and loop over it to handle two child slots, three child slots, or a different number at each node. A binary node with only a left child can use `[left, null]`. Skip missing slots. A node counts as a leaf if the scan finds zero real children, so an empty list and a list of missing slots both describe leaves.

### Why DFS preserves leaf order

Think of the result as the leaves of a preorder DFS, which visits a node and then its child subtrees in order. Every leaf in a child subtree comes before every leaf in any sibling subtree to its right. DFS finishes the entire first subtree and then applies the same rule to each remaining subtree. At a leaf, it appends that one value. Together these steps give the correct order at every level of the tree.

Breadth-first search (BFS) processes shallower nodes first. In Figure 1 it collects `[4, 8, 7]` because those leaves are one, two, and three edges below the root, respectively.

### Recursion and an explicit stack

The recursive method walks the child list, recurses as soon as it finds a real child, and appends the current value if it encountered none. Each call remembers where it paused in the list. In a chain with $H = N$, the call stack grows with the entire tree. Java can raise `StackOverflowError`, and Python can raise `RecursionError`.

With a simple stack of pending nodes, push children right to left. The last child pushed is then the leftmost one, so it is popped first. This version can hold $O(N)$ pending children on an arbitrary N-ary tree even when the tree is only two nodes high. A root with $N - 1$ leaf children puts them all on the stack at once.

The implementation below keeps a stack of frames in heap memory. Each frame holds the node, an iterator over its child slots, and a flag recording whether it saw a real child. The frame pushes only the next real child, then resumes its iterator when that child finishes. This gives the same order as reverse-pushing siblings while keeping only the active root-to-node path on the stack. Use this version when the tree may be extremely deep.

## Edge cases and interview follow-ups

| Input or question | Case A (used below) | Case B (if the interviewer asks) |
| --- | --- | --- |
| Empty tree | A `null` or `None` root returns `[]`. | |
| Single-node tree | The root is a leaf, so return `[root.val]`. | If the task excludes the root explicitly, special-case a root with no real children. |
| Missing child slots | Skip `null` or `None`. A node with only missing slots is a leaf. | If callers guarantee that each child reference is present, use an empty list as the leaf check. |
| Duplicate, negative, or zero values | Collect a value per leaf position, retaining duplicates, negatives, and zero. | |
| Leaf order | Visit children left to right in their stored order. | To collect right to left, traverse child slots in reverse. Expose the direction as a parameter if callers need both orders. |
| Very deep skewed tree | Both methods use DFS. The examples compare results at a safe depth and use the explicit stack for a much deeper chain. | |
| Shared nodes or cycles | Assume a valid tree. Every node has one path from the root, so no visited set is needed. | For a DAG or graph where each node should be processed once, track visited nodes by identity before descending. A node with an outgoing edge to an already visited node still has a child. If the task counts paths to a shared leaf, a global visited set would suppress some answers, so clarify the counting rule first. |

## Java solution

Save as `LeafCollector.java`. Compile with `javac LeafCollector.java` and run with `java LeafCollector`. The three solver methods are `collectLeaves`, its recursive helper `dfs`, and `collectLeavesIterative`. Each test in `main` calls the same collector instance.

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

## Python solution

Save as `leaf_collector.py` and run with `python3 leaf_collector.py` using Python 3.10 or later. The three methods follow the Java version. Each test in the main block calls the same collector instance.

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

## Expected output

Both programs print the following. The deep comparison uses a few hundred levels so recursion can still run, with two leaves deep on the left and a shallow leaf on the right to check order. The last test uses the explicit stack on a 10,000-node chain without making recursive calls.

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

## Time and space complexity

Let $N$ be the number of real nodes, $E$ the total number of child slots (including missing slots), $H$ the height measured in nodes on the longest root-to-leaf path, and $L$ the number of leaves.

**Time is $O(N + E)$.** Both implementations visit each real node once and examine each child slot once. When the list stores only real children, each slot corresponds to a parent-child edge and there are $N - 1$ edges in a nonempty tree, giving $O(N)$ time. The same linear bound holds with a fixed upper bound on slots per node. For arbitrary lists with missing slots, include $E$ because each missing entry still has to be read. In the worst case, every slot could affect the output, so the traversal meets that lower bound.

**Auxiliary space is $O(H)$.** Every active recursive call or explicit frame stores constant state and can suspend on only one child at a time. A balanced tree of logarithmic height uses $O(\log N)$ stack space, while a skewed chain uses $O(N)$. The result holds $L$ values, so the total extra space including the output is $O(H + L)$, which is $O(N)$ because both $H$ and $L$ are at most $N$.
