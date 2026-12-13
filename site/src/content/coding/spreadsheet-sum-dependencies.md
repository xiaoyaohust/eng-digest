---
title: "Design a Spreadsheet with Sum Formulas"
description: "Cache cell values, reject circular references, and apply changes in topological order. Includes runnable Java and Python solutions with tests for shared dependencies and formula replacement."
socialTitle: "Design a Spreadsheet with Sum Formulas"
socialDescription: "Use a weighted dependency graph to keep reads constant time and update each affected cell once."
date: 2026-12-13T18:32:00Z
difficulty: medium
patterns: [graph, topological-sort, hash-map]
languages: [java, python]
tags: [graph, topological-sort, data-structure-design, interview]
featured: true
draft: false
---

Suppose `C = A + B` and `D = C + A`. Changing `A` affects `D` directly and through `C`. The spreadsheet needs to account for both paths before publishing a new value for `D`. A dependency graph lets us find those paths and update each affected cell once.

## Problem

Implement a sparse spreadsheet with two operations.

- `setCell(id, value)` replaces the cell at `id` with either an integer or a sum formula. A formula is given as a list of cell IDs. Its value is the sum of their current values.
- `getCell(id)` returns the cell's current value, including the effects of any prior edits to its inputs.

Cell IDs are arbitrary nonnull strings. There is no fixed number of rows or columns. Every appearance of an ID in the list contributes to the sum, so `["A", "A", "B"]` means `2 × A + B`. An empty sum is zero. An undefined cell reads as zero, and a formula that references it updates when that cell is later defined. Reject any edit that introduces a cycle and leave the previous state intact. Assume sequential operations and exact integer arithmetic.

If the interviewer treats the input as a set of children, assign every distinct reference a weight of one. If references to undefined cells should fail, track which cells have been explicitly defined and validate references before applying the edit. The update order is the same under either convention.

## Why a queue alone can give a stale answer

Start with `A = 1` and `B = 2`. Then `C = 3` and `D = 4`. Now set `A = 5`. The correct new values are `C = 7` and `D = 12` because `D` now includes the new `A` twice.

An update that immediately recalculates each dependent when it first sees it can visit `D` before `C`. At that point, `D` uses the new `A = 5` and the old `C = 3`, giving `8`. A visited set can then keep `D` from being recalculated when `C` changes. Recomputing a cell every time it is encountered can fix the final value in a DAG, but the number of paths in a graph can grow exponentially. A cell should become ready after every affected input has contributed.

## Keep a weighted dependency graph

Draw an edge from an input to a formula that uses it. For `C = A + A + B`, store one edge from `A` to `C` with weight two and one from `B` to `C` with weight one. Each materialized cell keeps its cached value, the set of its old input IDs, and a map from its dependent IDs to the weights on those edges. The old input set lets us detach a formula on overwrite. The dependent map lets us follow an edit downstream and preserve repeated references.

For a write to `X`, first count the references in its proposed formula. Visit `X` and everything reachable from it through dependent edges. While visiting, count each cell's incoming edges from within this reachable set. Count each distinct edge once because each source will forward its net change once, regardless of its weight. Edges from outside this set bring unchanged values and require no waiting.

If a proposed input occurs in the reachable set, reject the edit. Installing the new edge from that input to `X` would close a cycle. Removing the old incoming edges into `X` cannot change this check. Any path that starts at `X` and later uses an incoming edge to `X` would already be a cycle. Checking first keeps rejected edits from altering values, edges, or placeholder cells.

## Propagate the difference in topological order

Calculate the new value of `X` from the caches of its proposed inputs, or use the supplied literal. All valid new inputs are outside the affected set, so those caches are current. Detach the old inputs and install the new ones. These edits change only edges entering `X` from outside the affected set, so the dependency counts already collected are still valid.

The change at `X` is its new value minus its old value. Each downstream cell accumulates the changes from its affected inputs, multiplying each change by the edge weight. For example, when `A` rises by four, `D` receives four from `A` directly and four more from `C`. Its cached value rises from four to twelve.

A queue processes a cell when its pending input count reaches zero. At that point, its accumulated difference is complete. It can update its own cache and forward that difference to its dependents. Following this rule is a topological traversal. In topological order, every processed source has already received its full change, so summing the weighted contributions gives the exact change at each formula. In a finite graph without cycles, the queue eventually processes every affected cell.

This works because the formulas are sums. The change in a sum is the sum of the changes in its inputs. That lets a formula with many unchanged inputs reuse its old result. For an operation such as `MAX`, use the same ordering and evaluate the formula from its current inputs, since the sum of deltas would be incorrect. If an edit changes the reference list but leaves the value unchanged, commit the new edges and skip value propagation.

## Java

Save the example as `Spreadsheet.java` and run it with Java 17 or later. Both setters share one update method and use `BigInteger` for exact arithmetic. The main method instantiates the class and prints the result of each case.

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

The Python version uses the same graph and update order. Run it with Python 3.10 or later. Python integers hold exact values, and a list of IDs is counted once when a formula is installed.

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

## Time and space complexity

Let `L` be the length of the new reference list, `K` the number of distinct IDs in that list, and `D` the number of distinct old inputs to the edited cell. For a literal write, `L` and `K` are zero. Let `R` be the number of reachable cells, including the edited one, and `F` the number of distinct edges among those cells.

- **Read time is expected `O(1)`.** Reading a cell is a hash map lookup that returns its cached integer. Converting a large value to text for printing takes additional time.
- **Write time is expected `O(L + D + R + F)` in the usual unit cost arithmetic model.** Counting references costs `O(L)`, rewiring processes `D` old and `K` new inputs, and the two graph passes scan each reachable cell and edge at most once per pass. Since `K ≤ L`, it is included in the bound. Exact integer arithmetic adds a cost that depends on the operand sizes.
- **Space is `O(N + E)` for stored graph entries and `O(K + R)` temporary entries per write.** Here `N` is the number of materialized cells, including placeholders, and `E` is the number of distinct dependency edges. This counts cached values as entries. For exact integers, the space occupied by the digits depends on how large their values grow.

An eager cache gives constant time reads and limits write work to the edited references and reachable graph. A chain in which every cached cell changes requires touching each of those cells. For a workload that performs many edits and rarely reads their results, a lazy cache can defer evaluation to the first read after an edit and combine several edits into one calculation.
