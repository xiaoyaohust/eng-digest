---
title: "Compare Two JSON Objects"
description: "Walk two nested maps together, report every difference as a [op, path, value] row, and handle {}, null, and True == 1 correctly in Java and Python."
date: 2026-12-23
difficulty: medium
patterns: [recursion, depth-first-search, hash-map]
languages: [java, python]
tags: [json, recursion, hash-table, tree-traversal, interview]
socialCover:
  src: /images/coding/compare-two-json-objects/tree-walk-en.svg
  crop: [0, 0.13, 1, 0.6]
draft: false
---

A test fails, and all it tells you is that two large objects are not equal. You want to know which fields differ. This interview problem asks for the helper that answers that question. The core is a short recursion over two nested maps. Most of the discussion with the interviewer is about the values that are easy to mishandle: empty objects, `null`, and values whose type changed.

## Problem statement

You are given two JSON objects, `expected` and `actual`. Assume they are already parsed, so each one is a nested key-value structure: a `Map<String, Object>` in Java or a `dict` in Python. A value is either a primitive (string, number, boolean, or null) or another nested map. You do not need to parse JSON text.

Write a helper that returns a list of all differences between the two objects. Each difference is a flat row `[op, path, value]`, similar to a GitHub diff:

1. A field that exists only in `expected` produces `['-', path, expectedValue]`.
2. A field that exists only in `actual` produces `['+', path, actualValue]`.
3. A field that exists in both with different leaf values produces two rows, `['-', path, expectedValue]` followed by `['+', path, actualValue]`.
4. The path of a nested field joins the keys with dots, such as `account.bank_name`.

The source example compares these two objects:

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

The expected output is:

```text
['-', 'id', 9876]
['+', 'id', 20]
['-', 'last_name', 'Soprano']
['-', 'account.bank_name', 'Bank Of America']
['+', 'account.balance', 500]
```

The prompt then shows a second input, `actual = {}`. Now everything in `expected` is missing, including the whole `account` object. The sample does not show the output for this case, so it is a natural follow-up question, and the edge cases below cover it.

## The key idea: walk two trees together

A nested map is a tree. Each key is an edge, each nested map is an internal node, and each primitive is a leaf. Comparing two objects means walking two trees at the same time, matching children by key.

A tempting shortcut is to turn `account` into a string and compare the strings. That can tell you that `account` changed, but it cannot tell you that `account.bank_name` disappeared while `account.balance` was added. It can also report a difference when only the key order changed. The required output has one row per field, so the comparison has to go inside the nested object.

Recursion fits because every level asks the same question. A function that compares two values at a given path can call itself for each shared key, with that key appended to the path.

<figure>
  <a href="/images/coding/compare-two-json-objects/tree-walk-en.svg" title="View full size"><img src="/images/coding/compare-two-json-objects/tree-walk-en.svg" width="640" height="790" loading="lazy" decoding="async" alt="The expected and actual objects are aligned key by key. id changes from 9876 to 20 and is marked minus and plus. first_name matches. last_name is missing from actual and is marked minus. account exists on both sides and is marked recurse. Inside it, bank_name is missing from actual, account_number matches, and balance exists only in actual. Below, the path account, a dot, and bank_name are joined into account.bank_name. A final panel lists the five diff rows of the source example." /></a>
  <figcaption>Figure 1. Both trees are walked in step. Each key is matched by name, and the path grows by one key per level.</figcaption>
</figure>

## Four branches for every key

For each key at the current level, exactly one of these branches applies:

1. **Only in `expected`.** Call `emitSubtree('-', path, expectedValue)`, which writes one row for every leaf under that value.
2. **Only in `actual`.** Call `emitSubtree('+', path, actualValue)` in the same way.
3. **In both, and both values are maps.** Recurse one level down. No row is written for the object itself.
4. **In both, but at least one value is not a map.** If the values are strictly equal, write nothing. Otherwise call `emitSubtree('-', path, expectedValue)` and then `emitSubtree('+', path, actualValue)`.

Branch 4 covers two leaves with different values, and it also covers a map on one side and a primitive on the other. Because `emitSubtree` accepts either kind of value, a type conflict needs no special code.

<figure>
  <a href="/images/coding/compare-two-json-objects/diff-branches-en.svg" title="View full size"><img src="/images/coding/compare-two-json-objects/diff-branches-en.svg" width="640" height="850" loading="lazy" decoding="async" alt="A decision tree starts with the question which side has the key. Branch 1, only expected, emits the whole subtree with minus. Branch 2, only actual, emits the whole subtree with plus. If both sides have the key, a second question asks whether both values are maps. Yes leads to branch 3, which recurses one level down and appends the key to the path. No leads to branch 4, which writes no row for the same type and value and otherwise emits minus, then plus. A lower panel shows emitSubtree: a non-empty map becomes one row per leaf, an empty map becomes one row with an empty object, and a leaf value becomes one row." /></a>
  <figcaption>Figure 2. Check presence first, then type, then value. The lower panel shows how a missing or added value turns into rows.</figcaption>
</figure>

## Fixed structure versus a generic solution

If the interviewer fixes the shape of the input, a shorter answer is possible:

- With exactly two levels, the top level plus `account`, two flat loops are enough.
- With three to five known fields, you can compare each field by name and write its path as a constant.
- With a fixed output format, `"."`, `"-"`, and `"+"` can be typed directly into the code.

These shortcuts are good for checking the sample by hand. They stop working as soon as a third level or a new field appears. The solution below therefore contains no field names, no depth limit, and no fixed set of keys. The delimiter and the two markers are constructor parameters that default to `"."`, `"-"`, and `"+"`, so the no-argument constructor still matches the prompt.

## Edge cases and questions to confirm

The prompt leaves some behavior open. For each point, state the default you will implement and explain what would change under the other answer.

**Argument order.** The prompt says the helper receives "actual and expected", while the sample uses `-` for `expected` and `+` for `actual`. Both statements are compatible, but the two arguments have the same type, so the compiler will not notice if they are swapped. Confirm the direction, then put it in the signature: `diff(expected, actual)`. Swapping the arguments reverses every sign.

**A whole nested object is missing or added.** This is the `actual = {}` input.

- **Case A (default): expand to leaves.** Write `['-', 'account.bank_name', 'Bank Of America']` and `['-', 'account.account_number', 12345]`. This matches the leaf paths in the sample.
- **Case B: one row for the object.** Write `['-', 'account', {...}]`. This is shorter when large objects disappear. To support it, `emitSubtree` keeps only its last line and never expands a map.

**An empty nested object.** Suppose `expected = { account: {} }` and `actual = {}`. A version of Case A that only loops over children finds none and writes nothing, so a real difference is lost. The solution treats an empty map as a leaf and writes `['-', 'account', {}]`. If both sides have maps at that path, branch 3 applies instead, so `{}` against `{ balance: 500 }` gives only `['+', 'account.balance', 500]`.

**Type conflict.** Suppose `account` is a map in `expected` and `'closed'` or `null` in `actual`.

- **Case A (default): expand the map side.** The rows are `['-', 'account.bank_name', 'BOA']` and `['+', 'account', 'closed']`.
- **Case B: replace the whole value.** The rows are `['-', 'account', {...}]` and `['+', 'account', 'closed']`. Both rows share a path, which makes the replacement easier to see.

**`null` versus a missing key.** `{ last_name: null }` has the key, while `{}` does not. Java's `map.get(key)` and Python's `dict.get(key)` return the same thing for both, so the solution checks presence with `containsKey` and `key in dict`. If the interviewer wants the two treated as equal, skip rows whose value is null when the key is absent on the other side.

**Booleans and numbers.** In Python, `bool` is a subclass of `int`, so `True == 1` and `False == 0` are both true. A plain `!=` would miss the change from `True` to `1`. The Python solution compares `type(expected) is not type(actual)` first. Java has no such trap, because `Boolean.TRUE.equals(1)` is false.

**Numeric types.** The same strict check makes `1` and `1.0` different, and Java's `Objects.equals` agrees because `Integer` and `Double` are different classes. It also separates `Integer` 1 from `Long` 1, which matters if the two maps come from different parsers. If only the numeric value should count, convert both numbers to `BigDecimal` and use `compareTo` in Java. In Python, use `==` for two values that are both numbers and not booleans.

**Output order.** The default visits keys in `expected` order and then the keys that exist only in `actual`, at every level. With `LinkedHashMap` or a Python 3.7+ `dict`, which keep insertion order, this reproduces the sample exactly. A Java `HashMap` or `Map.of` with several keys has no guaranteed order. If the output must be reproducible for such inputs, iterate over sorted keys, at the extra cost shown in the complexity section.

**Null, empty, or identical roots.** Two empty objects or two identical objects return an empty list. If one root is empty, every field of the other is listed. The solution treats a null root as an empty object. If a null root should be an error in your codebase, reject it in `diff` instead.

**Keys that contain the delimiter.** `{ 'a.b': 1 }` and `{ a: { b: 1 } }` both produce the path `a.b`. If keys may contain dots, choose another delimiter, escape it, or return the path as a list of keys.

**Arrays as a follow-up.** The confirmed input has only primitives and nested maps. If arrays are allowed, agree on a strategy first:

- **Case A: compare by index.** Add a list branch that produces paths such as `items[0].name`. It is simple, but one insertion at the front shifts every later index and creates many rows.
- **Case B: treat the array as one value.** The current code already does this, because a list is not a map. In Python, `[True] == [1]` is true, so the boolean trap returns inside lists. Comparing `json.dumps(value, sort_keys=True)` for the two lists avoids it.
- **Case C: align elements.** Match elements by an identifier such as `id`, or use a longest common subsequence (LCS) when order matters. The output is the most readable, but a standard LCS takes `O(m · n)` element comparisons for lists of length `m` and `n`.

## Java solution

Save as `JsonDiffer.java` and run `javac JsonDiffer.java && java JsonDiffer` with Java 17 or later. The class has three core methods. `diff` is the entry point, `compareNodes` walks both trees, and `emitSubtree` turns one missing, added, or replaced value into rows. A null path marks the root, so an empty-string key is still handled correctly.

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

## Python solution

Save as `json_differ.py` and run `python3 json_differ.py` with Python 3.10 or later. It has the same three methods and the same tests as the Java version. The main difference is the explicit type check in `_compare_nodes`.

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

## Verify the output

Both programs were compiled and run, and they print identical output. The printing code shows Java and Python values in the same JSON style, so Python's `None` and `True` appear as `null` and `true`.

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

Test 1 matches the five rows in the prompt, in the same order. Test 2 expands the missing `account` into its two leaf paths. Test 3 shows that depth is not limited to two levels. Test 4 covers a type conflict in both directions. Test 5 keeps the row for an empty object. Test 6 separates null from a missing key, `true` from `1`, and `1` from `1.0`. Test 7 returns an empty list for equal objects. Test 8 changes the delimiter and markers without touching the algorithm. Test 9 starts from a null root.

## Time and space complexity

Define four variables:

- `N` is the total number of key-value pairs in both objects, counted at every level.
- `H` is the maximum nesting depth.
- `L` is the average key length.
- `D` is the number of rows in the output. Each row comes from a different key-value pair, so `D <= N`.

**Time, counting node visits.** Each key-value pair is handled a constant number of times, either by `compareNodes` or by `emitSubtree`. The two never expand the same map: `compareNodes` enters a map only when both sides are maps, and `emitSubtree` takes over otherwise. A hash lookup is `O(1)` on average, so the walk is `O(N)`. This treats joining a path and comparing two leaf values as constant-time operations, which is the usual interview assumption.

**Time, counting path characters.** Strings are immutable in both languages, so appending a key copies the whole prefix. A path at depth `H` has about `H · L` characters. Building one path per pair therefore costs up to `O(N · H · L)`. The bound is reached when a long chain ends in a wide object. For shallow JSON, `H` and `L` are small constants and this reduces to `O(N)`.

**Sorted keys.** If every level is sorted for a reproducible order, add `O(N log K)` key comparisons, where `K` is the largest number of keys in one map.

**Space.**

- The recursion stack holds one frame per level, `O(H)`.
- Each frame also keeps its own path string. Their lengths are about `L, 2L, ..., H · L`, so the live prefixes use up to `O(H² · L)` characters. If path length is treated as constant, the extra space is `O(H)`.
- The output has `D` rows. That is `O(D)` rows, or up to `O(D · H · L)` characters including the paths. In the worst case, when nothing matches, `D` grows in proportion to `N`.

You can avoid most of the copying by keeping one shared list of keys, pushing a key before each recursive call and popping it afterward. The path is then joined only when a row is written. Time becomes `O(N + D · H · L)`, and the current path needs only `O(H)` references to keys. The simpler string version is easier to write and read, and it is fast enough for typical test fixtures.

Very deep input is a separate limit. Python raises `RecursionError` at about 1000 nested calls by default, and Java can throw `StackOverflowError` at larger depths. If the input is untrusted or extremely deep, replace the recursion with an explicit stack. The four branches stay the same.
