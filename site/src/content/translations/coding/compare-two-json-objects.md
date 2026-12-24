---
title: "比较两个 JSON 对象"
description: "同步遍历两个嵌套 Map，把每处差异输出成一行 [op, path, value]，并用 Java 和 Python 正确处理 {}、null 和 True == 1。"
lang: zh-CN
draft: false
---

测试失败了，而你得到的信息只有“两个大对象不相等”。你真正想知道的是哪些字段不同。这道面试题要写的就是回答这个问题的辅助函数。核心是在两个嵌套 Map 上做一段很短的递归。和面试官讨论的重点，大多是那些容易处理错的值：空对象、`null`，以及类型发生变化的值。

## 题目

给定两个 JSON 对象 `expected` 和 `actual`。假设它们已经解析完成，都是嵌套的键值结构：在 Java 中是 `Map<String, Object>`，在 Python 中是 `dict`。每个值要么是原始值（字符串、数字、布尔值或 null），要么是另一个嵌套 Map。不需要自己解析 JSON 文本。

写一个辅助函数，返回两个对象之间所有差异的列表。每处差异是一个扁平的三元组 `[op, path, value]`，风格类似 GitHub 的 diff：

1. 只在 `expected` 中存在的字段，输出 `['-', path, expectedValue]`。
2. 只在 `actual` 中存在的字段，输出 `['+', path, actualValue]`。
3. 两边都有但叶子值不同的字段，输出两行：先是 `['-', path, expectedValue]`，再是 `['+', path, actualValue]`。
4. 嵌套字段的路径用点号把各级键连起来，例如 `account.bank_name`。

原题示例比较的是下面两个对象：

```javascript
expected = {
  id: 9876,
  first_name: 'Tony',
  last_name: 'Soprano',
  account: {
    bank_name: 'Bank Of America',
    account_number: 12345
  }
}

actual = {
  id: 20,
  first_name: 'Tony',
  account: {
    account_number: 12345,
    balance: 500
  }
}
```

期望输出是：

```text
['-', 'id', 9876]
['+', 'id', 20]
['-', 'last_name', 'Soprano']
['-', 'account.bank_name', 'Bank Of America']
['+', 'account.balance', 500]
```

题目接着给出了第二个输入 `actual = {}`。这时 `expected` 中的所有内容都缺失了，包括整个 `account` 对象。示例没有给出这种情况的输出，所以它很自然地成为一个追问，下文的边界情况会讲到。

## 核心思路：两棵树一起遍历

嵌套 Map 就是一棵树。每个键是一条边，每个嵌套 Map 是一个内部节点，每个原始值是一个叶子。比较两个对象，就是同时遍历两棵树，并按键把子节点配对。

有一条很诱人的捷径：把 `account` 转成字符串，直接比较字符串。这样能知道 `account` 变了，却说不出是 `account.bank_name` 消失了、`account.balance` 新增了。如果只是键的顺序不同，它还可能误报差异。题目要求每个字段一行，所以比较必须深入到嵌套对象内部。

递归很适合这道题，因为每一层问的都是同一个问题。一个函数负责比较某条路径上的两个值，遇到两边都有的键时，把键接到路径后面，再调用自己。

<figure>
  <a href="/images/coding/compare-two-json-objects/tree-walk-zh.svg" title="查看原图"><img src="/images/coding/compare-two-json-objects/tree-walk-zh.svg" width="640" height="790" loading="lazy" decoding="async" alt="expected 和 actual 两个对象按键对齐。id 从 9876 变成 20，标记为减号和加号。first_name 相同。last_name 在 actual 中缺失，标记为减号。account 两边都有，标记为递归。在它内部，bank_name 在 actual 中缺失，account_number 相同，balance 只在 actual 中存在。下方把路径 account、点号和 bank_name 拼成 account.bank_name。最后的面板列出原题示例的五行差异。" /></a>
  <figcaption>图 1. 两棵树同步往下走。每个键按名字配对，每深入一层，路径就多接一个键。</figcaption>
</figure>

## 每个键只有四种分支

对当前层的每个键，下面四种分支恰好命中一种：

1. **只在 `expected` 中。** 调用 `emitSubtree('-', path, expectedValue)`，为这个值下面的每个叶子输出一行。
2. **只在 `actual` 中。** 同样调用 `emitSubtree('+', path, actualValue)`。
3. **两边都有，而且两个值都是 Map。** 往下递归一层，不为这个对象本身输出任何行。
4. **两边都有，但至少有一个值不是 Map。** 如果两个值严格相等，什么都不输出。否则先调用 `emitSubtree('-', path, expectedValue)`，再调用 `emitSubtree('+', path, actualValue)`。

分支 4 既覆盖两个叶子值不同的情况，也覆盖一边是 Map、另一边是原始值的情况。`emitSubtree` 两种值都能接受，所以类型冲突不需要特殊代码。

<figure>
  <a href="/images/coding/compare-two-json-objects/diff-branches-zh.svg" title="查看原图"><img src="/images/coding/compare-two-json-objects/diff-branches-zh.svg" width="640" height="850" loading="lazy" decoding="async" alt="决策树从“哪一边有这个键”开始。分支 1，只在 expected 中，整棵子树按减号输出。分支 2，只在 actual 中，整棵子树按加号输出。如果两边都有这个键，再问两个值是否都是 Map。是则进入分支 3，往下递归一层，并把键接到路径后面。否则进入分支 4，类型和值都相同时不输出，否则先输出减号，再输出加号。下方面板展示 emitSubtree：非空 Map 按叶子逐行输出，空 Map 输出一行空对象，叶子值输出一行。" /></a>
  <figcaption>图 2. 先判断键在不在，再看类型，最后看值。下方面板展示缺失或新增的值如何变成输出行。</figcaption>
</figure>

## 固定结构与通用解法

如果面试官把输入的形状定死了，可以写得更短：

- 如果恰好只有两层，也就是顶层加 `account`，两个扁平的循环就够了。
- 如果只有三到五个已知字段，可以按名字逐个比较，把路径写成常量。
- 如果输出格式固定，可以把 `"."`、`"-"` 和 `"+"` 直接写进代码。

这些捷径适合手工验算示例，但只要出现第三层嵌套或一个新字段，它们就失效了。因此下面的解法不包含任何字段名、深度限制或固定的键集合。分隔符和两个标记都是构造函数参数，默认值是 `"."`、`"-"` 和 `"+"`，所以无参构造函数依然符合题目要求。

## 边界情况与需要确认的问题

题目留了一些行为没有说明。对每一点，先说出你默认实现哪种处理，再解释如果答案不同，代码要怎么改。

**参数顺序。** 题目说辅助函数接收 “actual and expected”，而示例中 `-` 对应 `expected`，`+` 对应 `actual`。这两种说法并不矛盾，但两个参数类型相同，传反了编译器也不会发现。先和面试官确认方向，再把它写进签名：`diff(expected, actual)`。参数一旦传反，所有加减号都会颠倒。

**整个嵌套对象缺失或新增。** 这就是 `actual = {}` 的输入。

- **Case A（默认）：展开到叶子。** 输出 `['-', 'account.bank_name', 'Bank Of America']` 和 `['-', 'account.account_number', 12345]`。这与示例中的叶子路径风格一致。
- **Case B：整个对象输出一行。** 输出 `['-', 'account', {...}]`。大对象整体消失时，这样更简短。要支持它，`emitSubtree` 只保留最后一行，不再展开 Map。

**空的嵌套对象。** 假设 `expected = { account: {} }`，而 `actual = {}`。如果 Case A 的实现只会循环子节点，它找不到任何子节点，也就什么都不输出，一处真实的差异就丢了。解法把空 Map 当作叶子，输出 `['-', 'account', {}]`。如果两边在这条路径上都是 Map，走的是分支 3，所以 `{}` 对比 `{ balance: 500 }` 只会输出 `['+', 'account.balance', 500]`。

**类型冲突。** 假设 `account` 在 `expected` 中是 Map，在 `actual` 中是 `'closed'` 或 `null`。

- **Case A（默认）：展开 Map 那一边。** 输出 `['-', 'account.bank_name', 'BOA']` 和 `['+', 'account', 'closed']`。
- **Case B：整块替换。** 输出 `['-', 'account', {...}]` 和 `['+', 'account', 'closed']`。两行路径相同，更容易看出这是一次替换。

**`null` 与缺失的键。** `{ last_name: null }` 有这个键，`{}` 没有。Java 的 `map.get(key)` 和 Python 的 `dict.get(key)` 对两者返回同样的结果，所以解法用 `containsKey` 和 `key in dict` 判断键是否存在。如果面试官希望把两者视为相等，那么当一边没有这个键、另一边的值是 null 时，跳过这一行即可。

**布尔值与数字。** 在 Python 中，`bool` 是 `int` 的子类，所以 `True == 1` 和 `False == 0` 都为真。单用 `!=` 会漏掉从 `True` 到 `1` 的变化。Python 解法会先比较 `type(expected) is not type(actual)`。Java 没有这个陷阱，因为 `Boolean.TRUE.equals(1)` 为假。

**数字类型。** 同样的严格检查会把 `1` 和 `1.0` 视为不同，Java 的 `Objects.equals` 结果一致，因为 `Integer` 和 `Double` 是不同的类。它也会区分 `Integer` 的 1 和 `Long` 的 1，如果两个 Map 来自不同的解析器，就要留意这一点。如果只关心数值是否相等，在 Java 中把两个数都转成 `BigDecimal` 再用 `compareTo` 比较。在 Python 中，当两个值都是数字且都不是布尔值时，用 `==` 比较。

**输出顺序。** 默认在每一层先按 `expected` 的键顺序访问，再访问只在 `actual` 中出现的键。`LinkedHashMap` 和 Python 3.7+ 的 `dict` 都保留插入顺序，用它们可以得到与示例完全一致的输出。Java 的 `HashMap` 或含有多个键的 `Map.of` 不保证顺序。如果对这类输入也要求输出可复现，就按排序后的键遍历，额外代价见复杂度一节。

**根对象为 null、为空或完全相同。** 两个空对象或两个完全相同的对象返回空列表。如果一边的根对象为空，另一边的所有字段都会列出来。解法把为 null 的根对象当作空对象。如果在你的代码库中这应该算错误，就在 `diff` 里直接拒绝。

**键中含有分隔符。** `{ 'a.b': 1 }` 和 `{ a: { b: 1 } }` 得到的路径都是 `a.b`。如果键中可能出现点号，可以换一个分隔符、做转义，或者把路径作为键的列表返回。

**数组追问。** 已确认的输入只包含原始值和嵌套 Map。如果允许数组，先商定策略：

- **Case A：按下标比较。** 增加一个处理列表的分支，生成 `items[0].name` 这样的路径。它很简单，但在开头插入一个元素会让后面所有下标错位，产生很多行。
- **Case B：把数组当作一个整体值。** 当前代码已经是这样，因为列表不是 Map。在 Python 中 `[True] == [1]` 为真，布尔值陷阱会在列表内部再次出现。对两个列表比较 `json.dumps(value, sort_keys=True)` 可以避开它。
- **Case C：对齐元素。** 用 `id` 之类的标识符匹配元素，或者在顺序重要时使用最长公共子序列（LCS）。这种输出最易读，但对长度为 `m` 和 `n` 的列表，标准的 LCS 需要 `O(m · n)` 次元素比较。

## Java 解法

保存为 `JsonDiffer.java`，用 Java 17 或更高版本运行 `javac JsonDiffer.java && java JsonDiffer`。这个类有三个核心方法。`diff` 是入口，`compareNodes` 同步遍历两棵树，`emitSubtree` 把一个缺失、新增或被替换的值变成输出行。路径为 null 表示根节点，所以空字符串作为键也能正确处理。

```java
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.function.BiConsumer;
import java.util.function.Function;
import java.util.stream.Collectors;

public class JsonDiffer {
    private final String delimiter;
    private final String removedOp;
    private final String addedOp;

    public JsonDiffer() {
        this(".", "-", "+");
    }

    public JsonDiffer(String delimiter, String removedOp, String addedOp) {
        this.delimiter = delimiter;
        this.removedOp = removedOp;
        this.addedOp = addedOp;
    }

    // Returns rows of [op, path, value] that turn expected into actual.
    public List<List<Object>> diff(Map<String, Object> expected, Map<String, Object> actual) {
        // Block 1: Treat a null root as an empty object, so every field is reported.
        Map<String, Object> left = expected == null ? Map.of() : expected;
        Map<String, Object> right = actual == null ? Map.of() : actual;

        // Block 2: Walk both trees together. A null path marks the root.
        List<List<Object>> diffs = new ArrayList<>();
        compareNodes(left, right, null, diffs);
        return diffs;
    }

    private void compareNodes(Object expected, Object actual, String path,
                              List<List<Object>> diffs) {
        // Block 1: Both values are nested maps -> recursively compare keys.
        if (expected instanceof Map<?, ?> left && actual instanceof Map<?, ?> right) {
            // Expected keys come first: recurse on shared keys, report missing ones.
            for (Map.Entry<?, ?> entry : left.entrySet()) {
                Object key = entry.getKey();
                String childPath = path == null ? "" + key : path + delimiter + key;
                if (right.containsKey(key)) {
                    compareNodes(entry.getValue(), right.get(key), childPath, diffs);
                } else {
                    emitSubtree(removedOp, childPath, entry.getValue(), diffs);
                }
            }
            // Then report keys that exist only in actual.
            for (Map.Entry<?, ?> entry : right.entrySet()) {
                Object key = entry.getKey();
                if (!left.containsKey(key)) {
                    String childPath = path == null ? "" + key : path + delimiter + key;
                    emitSubtree(addedOp, childPath, entry.getValue(), diffs);
                }
            }
            return;
        }

        // Block 2: Leaf values or type mismatch -> check equality and emit diffs.
        if (!Objects.equals(expected, actual)) {
            emitSubtree(removedOp, path, expected, diffs);
            emitSubtree(addedOp, path, actual, diffs);
        }
    }

    private void emitSubtree(String op, String path, Object value, List<List<Object>> diffs) {
        // Block 1: Non-empty map -> expand every child down to its leaf paths.
        if (value instanceof Map<?, ?> node && !node.isEmpty()) {
            for (Map.Entry<?, ?> entry : node.entrySet()) {
                emitSubtree(op, path + delimiter + entry.getKey(), entry.getValue(), diffs);
            }
            return;
        }

        // Block 2: Leaf or empty map -> emit one row, so {} never disappears.
        // Arrays.asList accepts a null value; List.of would throw.
        diffs.add(Arrays.asList(op, path, value));
    }

    public static void main(String[] args) {
        // Demo-only printing: quote strings so that null, true, and {} stay distinct.
        Function<Object, String> show = v -> v instanceof String ? "'" + v + "'" : String.valueOf(v);
        BiConsumer<String, List<List<Object>>> print = (label, diffs) -> {
            System.out.println(label + ":" + (diffs.isEmpty() ? " []" : ""));
            for (List<Object> row : diffs) {
                String cells = row.stream().map(show).collect(Collectors.joining(", "));
                System.out.println("  [" + cells + "]");
            }
        };

        // LinkedHashMap keeps insertion order, so the rows come out in source order.
        Map<String, Object> expectedAccount = new LinkedHashMap<>();
        expectedAccount.put("bank_name", "Bank Of America");
        expectedAccount.put("account_number", 12345);
        Map<String, Object> expected = new LinkedHashMap<>();
        expected.put("id", 9876);
        expected.put("first_name", "Tony");
        expected.put("last_name", "Soprano");
        expected.put("account", expectedAccount);

        Map<String, Object> actualAccount = new LinkedHashMap<>();
        actualAccount.put("account_number", 12345);
        actualAccount.put("balance", 500);
        Map<String, Object> actual = new LinkedHashMap<>();
        actual.put("id", 20);
        actual.put("first_name", "Tony");
        actual.put("account", actualAccount);

        JsonDiffer differ = new JsonDiffer();

        // Test 1: Source example. Changed, missing, and added fields at two levels.
        print.accept("Test 1", differ.diff(expected, actual));

        // Test 2: Source follow-up, actual = {}. The whole account expands to leaf paths.
        print.accept("Test 2", differ.diff(expected, Map.of()));

        // Test 3: Four levels deep. Only the changed leaf is reported, with its full path.
        Map<String, Object> newYork = Map.of("user",
                Map.of("account", Map.of("branch", Map.of("city", "New York"))));
        Map<String, Object> newark = Map.of("user",
                Map.of("account", Map.of("branch", Map.of("city", "Newark"))));
        print.accept("Test 3", differ.diff(newYork, newark));

        // Test 4: Type conflict. A nested map becomes a string, then null becomes a map.
        Map<String, Object> open = Map.of("account", Map.of("bank_name", "BOA"));
        print.accept("Test 4a", differ.diff(open, Map.of("account", "closed")));
        print.accept("Test 4b", differ.diff(Collections.singletonMap("account", null), open));

        // Test 5: An empty nested object that is missing or added still produces a row.
        Map<String, Object> emptyAccount = Map.of("account", Map.of());
        print.accept("Test 5a", differ.diff(emptyAccount, Map.of()));
        print.accept("Test 5b", differ.diff(Map.of(), emptyAccount));

        // Test 6: null is not a missing key, true is not 1, and 1 is not 1.0.
        print.accept("Test 6a", differ.diff(Collections.singletonMap("last_name", null), Map.of()));
        print.accept("Test 6b", differ.diff(Map.of("flag", true), Map.of("flag", 1)));
        print.accept("Test 6c", differ.diff(Map.of("rate", 1), Map.of("rate", 1.0)));

        // Test 7: Equal nested objects held in separate map instances give no rows.
        Map<String, Object> copy = new LinkedHashMap<>(expected);
        copy.put("account", new LinkedHashMap<>(expectedAccount));
        print.accept("Test 7", differ.diff(expected, copy));

        // Test 8: A custom delimiter and custom markers, passed to the constructor.
        JsonDiffer custom = new JsonDiffer("/", "removed", "added");
        print.accept("Test 8", custom.diff(newYork, newark));

        // Test 9: A null root is treated as an empty object.
        print.accept("Test 9", differ.diff(null, Map.of("id", 20)));
    }
}
```

## Python 解法

保存为 `json_differ.py`，用 Python 3.10 或更高版本运行 `python3 json_differ.py`。它与 Java 版本有同样的三个方法和同样的测试。主要区别是 `_compare_nodes` 中显式的类型检查。

```python
import json
from typing import Any


class JsonDiffer:
    def __init__(self, delimiter: str = ".", removed_op: str = "-", added_op: str = "+") -> None:
        self.delimiter = delimiter
        self.removed_op = removed_op
        self.added_op = added_op

    def diff(self, expected: dict[str, Any] | None,
             actual: dict[str, Any] | None) -> list[list[Any]]:
        """Return rows of [op, path, value] that turn expected into actual."""
        # Block 1: Treat a None root as an empty object, so every field is reported.
        left = {} if expected is None else expected
        right = {} if actual is None else actual

        # Block 2: Walk both trees together. A None path marks the root.
        diffs: list[list[Any]] = []
        self._compare_nodes(left, right, None, diffs)
        return diffs

    def _compare_nodes(self, expected: Any, actual: Any, path: str | None,
                       diffs: list[list[Any]]) -> None:
        # Block 1: Both values are nested dicts -> recursively compare keys.
        if isinstance(expected, dict) and isinstance(actual, dict):
            # Expected keys come first: recurse on shared keys, report missing ones.
            for key, value in expected.items():
                child_path = key if path is None else path + self.delimiter + key
                if key in actual:
                    self._compare_nodes(value, actual[key], child_path, diffs)
                else:
                    self._emit_subtree(self.removed_op, child_path, value, diffs)
            # Then report keys that exist only in actual.
            for key, value in actual.items():
                if key not in expected:
                    child_path = key if path is None else path + self.delimiter + key
                    self._emit_subtree(self.added_op, child_path, value, diffs)
            return

        # Block 2: Leaf values or type mismatch -> check equality and emit diffs.
        # The type check comes first because True == 1 and False == 0 in Python.
        if type(expected) is not type(actual) or expected != actual:
            self._emit_subtree(self.removed_op, path, expected, diffs)
            self._emit_subtree(self.added_op, path, actual, diffs)

    def _emit_subtree(self, op: str, path: str, value: Any, diffs: list[list[Any]]) -> None:
        # Block 1: Non-empty dict -> expand every child down to its leaf paths.
        if isinstance(value, dict) and value:
            for key, child in value.items():
                self._emit_subtree(op, path + self.delimiter + key, child, diffs)
            return

        # Block 2: Leaf or empty dict -> emit one row, so {} never disappears.
        diffs.append([op, path, value])


if __name__ == "__main__":
    # Demo-only printing: quote strings so that null, true, and {} stay distinct.
    def show(label: str, diffs: list[list[Any]]) -> None:
        print(f"{label}:" + ("" if diffs else " []"))
        for row in diffs:
            cells = ", ".join(f"'{v}'" if isinstance(v, str) else json.dumps(v) for v in row)
            print(f"  [{cells}]")

    # A dict keeps insertion order, so the rows come out in source order.
    expected = {
        "id": 9876,
        "first_name": "Tony",
        "last_name": "Soprano",
        "account": {"bank_name": "Bank Of America", "account_number": 12345},
    }
    actual = {
        "id": 20,
        "first_name": "Tony",
        "account": {"account_number": 12345, "balance": 500},
    }

    differ = JsonDiffer()

    # Test 1: Source example. Changed, missing, and added fields at two levels.
    show("Test 1", differ.diff(expected, actual))

    # Test 2: Source follow-up, actual = {}. The whole account expands to leaf paths.
    show("Test 2", differ.diff(expected, {}))

    # Test 3: Four levels deep. Only the changed leaf is reported, with its full path.
    new_york = {"user": {"account": {"branch": {"city": "New York"}}}}
    newark = {"user": {"account": {"branch": {"city": "Newark"}}}}
    show("Test 3", differ.diff(new_york, newark))

    # Test 4: Type conflict. A nested dict becomes a string, then None becomes a dict.
    open_account = {"account": {"bank_name": "BOA"}}
    show("Test 4a", differ.diff(open_account, {"account": "closed"}))
    show("Test 4b", differ.diff({"account": None}, open_account))

    # Test 5: An empty nested object that is missing or added still produces a row.
    empty_account = {"account": {}}
    show("Test 5a", differ.diff(empty_account, {}))
    show("Test 5b", differ.diff({}, empty_account))

    # Test 6: None is not a missing key, True is not 1, and 1 is not 1.0.
    show("Test 6a", differ.diff({"last_name": None}, {}))
    show("Test 6b", differ.diff({"flag": True}, {"flag": 1}))
    show("Test 6c", differ.diff({"rate": 1}, {"rate": 1.0}))

    # Test 7: Equal nested objects held in separate dict instances give no rows.
    copy = {**expected, "account": dict(expected["account"])}
    show("Test 7", differ.diff(expected, copy))

    # Test 8: A custom delimiter and custom markers, passed to the constructor.
    custom = JsonDiffer("/", "removed", "added")
    show("Test 8", custom.diff(new_york, newark))

    # Test 9: A None root is treated as an empty object.
    show("Test 9", differ.diff(None, {"id": 20}))
```

## 验证输出

两个程序都实际编译运行过，输出完全一致。打印代码用同一种 JSON 风格显示 Java 和 Python 的值，所以 Python 的 `None` 和 `True` 显示为 `null` 和 `true`。

```text
Test 1:
  ['-', 'id', 9876]
  ['+', 'id', 20]
  ['-', 'last_name', 'Soprano']
  ['-', 'account.bank_name', 'Bank Of America']
  ['+', 'account.balance', 500]
Test 2:
  ['-', 'id', 9876]
  ['-', 'first_name', 'Tony']
  ['-', 'last_name', 'Soprano']
  ['-', 'account.bank_name', 'Bank Of America']
  ['-', 'account.account_number', 12345]
Test 3:
  ['-', 'user.account.branch.city', 'New York']
  ['+', 'user.account.branch.city', 'Newark']
Test 4a:
  ['-', 'account.bank_name', 'BOA']
  ['+', 'account', 'closed']
Test 4b:
  ['-', 'account', null]
  ['+', 'account.bank_name', 'BOA']
Test 5a:
  ['-', 'account', {}]
Test 5b:
  ['+', 'account', {}]
Test 6a:
  ['-', 'last_name', null]
Test 6b:
  ['-', 'flag', true]
  ['+', 'flag', 1]
Test 6c:
  ['-', 'rate', 1]
  ['+', 'rate', 1.0]
Test 7: []
Test 8:
  ['removed', 'user/account/branch/city', 'New York']
  ['added', 'user/account/branch/city', 'Newark']
Test 9:
  ['+', 'id', 20]
```

测试 1 与题目中的五行完全一致，顺序也相同。测试 2 把缺失的 `account` 展开成两条叶子路径。测试 3 说明嵌套深度不限于两层。测试 4 覆盖两个方向的类型冲突。测试 5 保留了空对象对应的那一行。测试 6 区分 null 与缺失的键、`true` 与 `1`，以及 `1` 与 `1.0`。测试 7 对相等的对象返回空列表。测试 8 不改算法就换掉了分隔符和标记。测试 9 从为 null 的根对象开始。

## 时间与空间复杂度

先定义四个变量：

- `N` 是两个对象在所有层级上的键值对总数。
- `H` 是最大嵌套深度。
- `L` 是键的平均长度。
- `D` 是输出的行数。每一行来自不同的键值对，所以 `D <= N`。

**时间：按节点访问计算。** 每个键值对只会被处理常数次，要么由 `compareNodes` 处理，要么由 `emitSubtree` 处理。两者不会展开同一个 Map：只有两边都是 Map 时 `compareNodes` 才会进入，其余情况由 `emitSubtree` 接手。哈希查找平均是 `O(1)`，所以遍历是 `O(N)`。这里把拼接路径和比较两个叶子值都看作常数时间操作，这也是面试中通常的假设。

**时间：按路径字符计算。** 两种语言中的字符串都不可变，所以每接上一个键都要复制整个前缀。深度为 `H` 的路径大约有 `H · L` 个字符。为每个键值对构造一条路径，最多花费 `O(N · H · L)`。当一条很长的链末端挂着一个很宽的对象时，就会达到这个上界。对于较浅的 JSON，`H` 和 `L` 都是很小的常数，结果就简化为 `O(N)`。

**键排序。** 如果为了可复现的顺序而对每一层排序，要再加上 `O(N log K)` 次键比较，其中 `K` 是单个 Map 中键的最大数量。

**空间。**

- 递归栈每层一个栈帧，`O(H)`。
- 每个栈帧还保存着自己的路径字符串，长度大约是 `L, 2L, ..., H · L`，所以同时存活的前缀最多占用 `O(H² · L)` 个字符。如果把路径长度看作常数，额外空间就是 `O(H)`。
- 输出有 `D` 行。按行数是 `O(D)`，把路径字符算进去最多是 `O(D · H · L)`。最坏情况下没有任何内容匹配，`D` 与 `N` 成正比增长。

想避免大部分复制，可以维护一个共享的键列表，每次递归调用前压入一个键，返回后弹出，只在输出一行时才拼接路径。时间变成 `O(N + D · H · L)`，当前路径只需要 `O(H)` 个键的引用。直接拼字符串的版本更容易写、更容易读，对常见的测试数据也足够快。

嵌套极深的输入是另一个限制。Python 默认在大约 1000 层嵌套调用时抛出 `RecursionError`，Java 在更大的深度也可能抛出 `StackOverflowError`。如果输入不可信或嵌套极深，就用显式的栈代替递归，四种分支保持不变。
