---
title: "设计支持求和公式的电子表格"
description: "用带权依赖图缓存单元格的值，拒绝循环引用，并按拓扑顺序传播变化量。附可运行的 Java 和 Python 解法及边界测试。"
socialTitle: "设计支持求和公式的电子表格"
socialDescription: "用带权依赖图实现常数时间读取，每次写入让受影响的单元格各更新一次。"
lang: zh-CN
draft: false
---

设 `C = A + B`，`D = C + A`。修改 `A` 时，`D` 会直接受影响，也会通过 `C` 间接受影响。电子表格要把两条路径上的变化都算进去，再给出 `D` 的新值。用依赖图就能找齐这些路径，并让每个受影响的单元格只更新一次。

## 题目

实现一个稀疏电子表格，支持两种操作。

- `setCell(id, value)` 将指定单元格设为一个整数或一个求和公式。公式用单元格 ID 列表表示，结果等于列表中各单元格的当前值之和。
- `getCell(id)` 返回指定单元格的当前值，包括此前修改其引用所产生的变化。

单元格 ID 可以是任意字符串，行数和列数无需预先固定。列表中每次出现的 ID 都参与求和，因此 `["A", "A", "B"]` 表示 `2 × A + B`。空列表的和为零。未定义的单元格按零读取，之后定义它时，引用它的公式也随之更新。任何会产生循环引用的修改都要拒绝，并保留之前的状态。假设操作按顺序执行，并使用精确整数运算。

如果面试官把输入定义为子单元格集合，每个不同引用的权重都设为一。如果引用未定义的单元格会报错，就区分显式定义与占位单元格，写入前检查引用。两种约定下，更新顺序都一样。

## 只用队列为什么会算早

从 `A = 1`、`B = 2` 开始，此时 `C = 3`、`D = 4`。把 `A` 改成 `5` 后，正确结果是 `C = 7`、`D = 12`，因为 `D` 直接和间接各包含一次新的 `A`。

如果第一次遇到下游单元格就立即重算，队列有可能先遇到 `D`。这时用新的 `A = 5` 加上旧的 `C = 3`，只能得到 `8`。如果已经将 `D` 标记为访问过，之后 `C` 更新时，`D` 就可能一直留在 `8`。每遇到一次就重算也能在无环图中得到最终结果，但一个图里的路径数量可能呈指数增长。让单元格等到所有受影响的输入都到齐后再计算，可以兼顾正确性与效率。

## 用带权依赖图记录引用

每条边从输入指向引用它的公式。对于 `C = A + A + B`，保存一条从 `A` 到 `C`、权重为二的边，以及一条从 `B` 到 `C`、权重为一的边。每个已建立的单元格记录自己的缓存值、原公式的输入 ID 集合，以及一张保存下游 ID 和边权重的映射。覆盖公式时，通过输入集合拆掉旧边。值发生变化时，通过下游映射传播，权重则保留了重复引用的次数。

修改 `X` 时，先统计新公式里每个引用出现的次数。随后从 `X` 出发沿下游边遍历，同时记录每个可达单元格有几条入边来自本次可达范围。每条不同的边只记一次，因为无论权重多少，边的起点只会发送一次累计变化。来自范围之外的输入保持原值，无需等待。

如果某个新输入也在可达范围内，就拒绝修改。原图已经能从 `X` 走到该输入，再加一条通往 `X` 的边就会形成环。拆掉旧的入边不会改变这个判断，因为从 `X` 出发的路径一旦经过指向 `X` 的边，原图就已经有环。先检查再修改，可以确保被拒绝的操作不会改变值、依赖边或占位单元格。

## 按拓扑顺序传播变化量

用新输入的缓存值算出 `X` 的新值，或者直接使用传入的整数。通过校验的新输入都在受影响范围之外，它们的缓存可以直接使用。然后拆掉旧输入边并接上新边。改变的只有从范围之外指向 `X` 的入边，所以此前统计的依赖数量仍然有效。

`X` 的变化量等于新值减旧值。每个下游单元格把受影响输入的变化累加起来，每项先乘以对应的边权重。例如 `A` 增加四，`D` 会直接从 `A` 收到四，再通过 `C` 收到四，缓存值便从四更新为十二。

当一个单元格的待处理输入数变成零，就把它放入队列。此时它已经收齐变化量，可以更新缓存，再把变化发给自己的下游。这就是按拓扑顺序遍历。每个已处理的输入都已收齐自身的变化量，所以按边权重累加后，得到的正是目标公式的实际变化。有限无环图里的每个受影响单元格最终都会入队。

这个优化利用了求和的性质。和的变化量等于各项变化量之和，因此原先已计入缓存的输入无需重读。若要支持 `MAX`，可以保留拓扑顺序，等轮到某个公式时，用该公式当前的输入重新求值。若公式的引用发生变化、数值却恰好相同，照样提交新依赖边，然后跳过数值传播。

## Java

将示例保存为 `Spreadsheet.java`，使用 Java 17 或更高版本运行。两个写入入口共用一个更新方法，使用 `BigInteger` 做精确运算。`main` 会实例化电子表格，调用方法并打印每个示例的结果。

```java
import java.math.BigInteger;
import java.util.ArrayDeque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static java.math.BigInteger.ZERO;
import static java.math.BigInteger.valueOf;

public class Spreadsheet {
    private static class Cell {
        BigInteger value = ZERO;
        Set<String> inputs = Set.of();
        final Map<String, Integer> dependents = new LinkedHashMap<>();
    }

    private final Map<String, Cell> cells = new HashMap<>();

    public BigInteger getCell(String id) {
        Cell cell = cells.get(id);
        return cell == null ? ZERO : cell.value;
    }

    public void setCell(String id, BigInteger value) {
        update(id, value, Map.of());
    }

    public void setCell(String id, List<String> references) {
        Map<String, Integer> weights = new HashMap<>();
        for (String source : references) {
            weights.merge(source, 1, Integer::sum);
        }
        update(id, ZERO, weights);
    }

    private void update(String id, BigInteger literal, Map<String, Integer> weights) {
        // Find downstream cells and count only incoming edges from this set.
        Map<String, Integer> pending = new HashMap<>();
        ArrayDeque<String> queue = new ArrayDeque<>();
        pending.put(id, 0);
        queue.addLast(id);
        while (!queue.isEmpty()) {
            String current = queue.removeFirst();
            if (weights.containsKey(current)) {
                throw new IllegalArgumentException("Circular reference");
            }
            Cell cell = cells.get(current);
            if (cell == null) {
                continue;
            }
            for (String next : cell.dependents.keySet()) {
                if (pending.merge(next, 1, Integer::sum) == 1) {
                    queue.addLast(next);
                }
            }
        }

        // Compute the new root value and replace its incoming edges.
        BigInteger nextValue = literal;
        for (var edge : weights.entrySet()) {
            nextValue = nextValue.add(getCell(edge.getKey()).multiply(valueOf(edge.getValue())));
        }
        Cell target = cells.computeIfAbsent(id, key -> new Cell());
        for (String oldSource : target.inputs) {
            cells.get(oldSource).dependents.remove(id);
        }
        target.inputs = new HashSet<>(weights.keySet());
        for (var edge : weights.entrySet()) {
            cells.computeIfAbsent(edge.getKey(), key -> new Cell())
                .dependents.put(id, edge.getValue());
        }

        // Forward each net change after all affected inputs have contributed.
        BigInteger difference = nextValue.subtract(target.value);
        if (difference.signum() == 0) {
            return;
        }
        Map<String, BigInteger> changes = new HashMap<>();
        changes.put(id, difference);
        queue.addLast(id);
        while (!queue.isEmpty()) {
            String current = queue.removeFirst();
            Cell cell = cells.get(current);
            BigInteger change = changes.get(current);
            cell.value = cell.value.add(change);
            for (var edge : cell.dependents.entrySet()) {
                String next = edge.getKey();
                changes.merge(next, change.multiply(valueOf(edge.getValue())), BigInteger::add);
                if (pending.merge(next, -1, Integer::sum) == 0) {
                    queue.addLast(next);
                }
            }
        }
    }

    public static void main(String[] args) {
        Spreadsheet sheet = new Spreadsheet();

        // An unknown cell reads as zero. A formula sums its inputs.
        System.out.println(sheet.getCell("missing")); // 0
        sheet.setCell("A", valueOf(1));
        sheet.setCell("B", valueOf(2));
        sheet.setCell("C", List.of("A", "B"));
        System.out.println(sheet.getCell("C")); // 3

        // D sees the same update through a direct edge and through C.
        sheet.setCell("D", List.of("C", "A"));
        sheet.setCell("A", valueOf(5));
        System.out.println(sheet.getCell("C") + " " + sheet.getCell("D")); // 7 12
        sheet.setCell("B", valueOf(10));
        System.out.println(sheet.getCell("C") + " " + sheet.getCell("D")); // 15 20

        // Repeated references count twice. A missing input can be defined later.
        sheet.setCell("E", List.of("A", "A", "Z"));
        System.out.println(sheet.getCell("E")); // 10
        sheet.setCell("Z", valueOf(4));
        sheet.setCell("A", valueOf(6));
        System.out.println(sheet.getCell("E")); // 16

        // Changing a formula's inputs preserves its downstream links.
        sheet.setCell("C", List.of("Z"));
        sheet.setCell("B", valueOf(20));
        System.out.println(sheet.getCell("C") + " " + sheet.getCell("D")); // 4 10
        sheet.setCell("Z", valueOf(8));
        System.out.println(sheet.getCell("C") + " " + sheet.getCell("D")); // 8 14

        // A literal overwrites the formula and detaches its old inputs.
        sheet.setCell("C", valueOf(100));
        sheet.setCell("Z", valueOf(9));
        System.out.println(sheet.getCell("C") + " " + sheet.getCell("D")); // 100 106

        // A self reference leaves the previous literal in place.
        try {
            sheet.setCell("A", List.of("A"));
        } catch (IllegalArgumentException e) {
            System.out.println("Self cycle rejected");
        }
        System.out.println(sheet.getCell("A")); // 6

        // A failed formula replacement preserves its old dependency edges.
        sheet.setCell("F", List.of("D"));
        try {
            sheet.setCell("D", List.of("F", "unused"));
        } catch (IllegalArgumentException e) {
            System.out.println("Indirect cycle rejected");
        }
        sheet.setCell("C", valueOf(30));
        System.out.println(sheet.getCell("D") + " " + sheet.getCell("F")); // 36 36

        // Rewiring still matters when the current value stays the same.
        sheet.setCell("P", valueOf(2));
        sheet.setCell("Q", valueOf(2));
        sheet.setCell("Equal", List.of("P"));
        sheet.setCell("Equal", List.of("Q"));
        sheet.setCell("P", valueOf(7));
        System.out.println(sheet.getCell("Equal")); // 2
        sheet.setCell("Q", valueOf(9));
        System.out.println(sheet.getCell("Equal")); // 9

        // An empty formula is zero. Sums can exceed a signed long.
        sheet.setCell("Empty", List.of());
        sheet.setCell("Large", valueOf(Long.MAX_VALUE));
        sheet.setCell("Double", List.of("Large", "Large"));
        System.out.println(sheet.getCell("Empty") + " " + sheet.getCell("Double"));
        // 0 18446744073709551614
        sheet.setCell("Large", valueOf(-1));
        System.out.println(sheet.getCell("Double")); // -2

        // A deep chain is updated using queues and supports negative values.
        int length = 10_000;
        for (int i = 1; i <= length; i++) {
            sheet.setCell("node" + i, List.of("node" + (i - 1)));
        }
        sheet.setCell("node0", valueOf(-4));
        System.out.println(sheet.getCell("node" + length)); // -4
    }
}
```

## Python

Python 实现沿用同一张依赖图和更新顺序，使用 Python 3.10 或更高版本运行。整数类型会保留精确结果。安装公式时只统计一次引用列表。

```python
from collections import Counter, deque
from dataclasses import dataclass, field


@dataclass
class Cell:
    value: int = 0
    inputs: set[str] = field(default_factory=set)
    dependents: dict[str, int] = field(default_factory=dict)


class Spreadsheet:
    def __init__(self):
        self.cells: dict[str, Cell] = {}

    def get_cell(self, cell_id: str) -> int:
        cell = self.cells.get(cell_id)
        return cell.value if cell is not None else 0

    def set_cell(self, cell_id: str, value: int | list[str]) -> None:
        if isinstance(value, int):
            literal, weights = value, {}
        else:
            literal, weights = 0, Counter(value)

        # Find downstream cells and count only incoming edges from this set.
        pending = {cell_id: 0}
        queue = deque([cell_id])
        while queue:
            current = queue.popleft()
            if current in weights:
                raise ValueError("Circular reference")
            cell = self.cells.get(current)
            if cell is None:
                continue
            for next_id in cell.dependents:
                pending[next_id] = pending.get(next_id, 0) + 1
                if pending[next_id] == 1:
                    queue.append(next_id)

        # Compute the new root value and replace its incoming edges.
        next_value = literal + sum(
            self.get_cell(source) * weight for source, weight in weights.items()
        )
        if cell_id not in self.cells:
            self.cells[cell_id] = Cell()
        target = self.cells[cell_id]
        for old_source in target.inputs:
            del self.cells[old_source].dependents[cell_id]
        target.inputs = set(weights)
        for source, weight in weights.items():
            if source not in self.cells:
                self.cells[source] = Cell()
            self.cells[source].dependents[cell_id] = weight

        # Forward each net change after all affected inputs have contributed.
        difference = next_value - target.value
        if difference == 0:
            return
        changes = {cell_id: difference}
        queue.append(cell_id)
        while queue:
            current = queue.popleft()
            cell = self.cells[current]
            change = changes[current]
            cell.value += change
            for next_id, weight in cell.dependents.items():
                changes[next_id] = changes.get(next_id, 0) + change * weight
                pending[next_id] -= 1
                if pending[next_id] == 0:
                    queue.append(next_id)


def main() -> None:
    sheet = Spreadsheet()

    # An unknown cell reads as zero. A formula sums its inputs.
    print(sheet.get_cell("missing"))  # 0
    sheet.set_cell("A", 1)
    sheet.set_cell("B", 2)
    sheet.set_cell("C", ["A", "B"])
    print(sheet.get_cell("C"))  # 3

    # D sees the same update through a direct edge and through C.
    sheet.set_cell("D", ["C", "A"])
    sheet.set_cell("A", 5)
    print(sheet.get_cell("C"), sheet.get_cell("D"))  # 7 12
    sheet.set_cell("B", 10)
    print(sheet.get_cell("C"), sheet.get_cell("D"))  # 15 20

    # Repeated references count twice. A missing input can be defined later.
    sheet.set_cell("E", ["A", "A", "Z"])
    print(sheet.get_cell("E"))  # 10
    sheet.set_cell("Z", 4)
    sheet.set_cell("A", 6)
    print(sheet.get_cell("E"))  # 16

    # Changing a formula's inputs preserves its downstream links.
    sheet.set_cell("C", ["Z"])
    sheet.set_cell("B", 20)
    print(sheet.get_cell("C"), sheet.get_cell("D"))  # 4 10
    sheet.set_cell("Z", 8)
    print(sheet.get_cell("C"), sheet.get_cell("D"))  # 8 14

    # A literal overwrites the formula and detaches its old inputs.
    sheet.set_cell("C", 100)
    sheet.set_cell("Z", 9)
    print(sheet.get_cell("C"), sheet.get_cell("D"))  # 100 106

    # A self reference leaves the previous literal in place.
    try:
        sheet.set_cell("A", ["A"])
    except ValueError:
        print("Self cycle rejected")
    print(sheet.get_cell("A"))  # 6

    # A failed formula replacement preserves its old dependency edges.
    sheet.set_cell("F", ["D"])
    try:
        sheet.set_cell("D", ["F", "unused"])
    except ValueError:
        print("Indirect cycle rejected")
    sheet.set_cell("C", 30)
    print(sheet.get_cell("D"), sheet.get_cell("F"))  # 36 36

    # Rewiring still matters when the current value stays the same.
    sheet.set_cell("P", 2)
    sheet.set_cell("Q", 2)
    sheet.set_cell("Equal", ["P"])
    sheet.set_cell("Equal", ["Q"])
    sheet.set_cell("P", 7)
    print(sheet.get_cell("Equal"))  # 2
    sheet.set_cell("Q", 9)
    print(sheet.get_cell("Equal"))  # 9

    # An empty formula is zero. Sums can exceed a signed long.
    sheet.set_cell("Empty", [])
    sheet.set_cell("Large", (1 << 63) - 1)
    sheet.set_cell("Double", ["Large", "Large"])
    print(sheet.get_cell("Empty"), sheet.get_cell("Double"))  # 0 18446744073709551614
    sheet.set_cell("Large", -1)
    print(sheet.get_cell("Double"))  # -2

    # A deep chain is updated using queues and supports negative values.
    length = 10_000
    for i in range(1, length + 1):
        sheet.set_cell(f"node{i}", [f"node{i - 1}"])
    sheet.set_cell("node0", -4)
    print(sheet.get_cell(f"node{length}"))  # -4


if __name__ == "__main__":
    main()
```

## 时间与空间复杂度

设 `L` 是新公式引用列表的长度，`K` 是其中不同 ID 的数量，`D` 是旧公式中不同输入的数量。写入字面整数时，`L` 和 `K` 都为零。设 `R` 是从被修改单元格出发可达的单元格数量，包括它自己，`F` 是这些单元格之间不同依赖边的数量。

- **读取的期望时间是 `O(1)`。** 一次哈希表查询就能返回缓存中的整数。把大整数转成文本打印还有额外开销。
- **按定长算术操作计，写入的期望时间是 `O(L + D + R + F)`。** 统计新引用需要 `O(L)`，拆装边涉及 `D` 个旧输入和 `K` 个新输入。两趟图遍历各只会扫描一次可达的单元格和边。因为 `K ≤ L`，所以复杂度中可以省去 `K`。精确整数运算还有随操作数位数增长的成本。
- **持久存储使用 `O(N + E)` 个条目，每次写入额外使用 `O(K + R)` 个临时条目。** `N` 是已建立的单元格数量，包括占位单元格，`E` 是不同依赖边的数量。这里按条目计数，精确整数的实际空间取决于数值的位数。

立即维护缓存，读取就只需常数时间，写入也只处理本次修改的引用与可达的依赖图。如果一条依赖链上的所有缓存值都发生了变化，维护这些缓存至少要逐个触达这些单元格。若业务经常连续修改、很少读取结果，可以考虑在首次读取时再求值，把多次编辑合并到一次计算中。
