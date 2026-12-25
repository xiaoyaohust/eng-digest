---
title: "寻找最早受支持的库版本"
description: "用分层二分查找和探测结果缓存定位最早受支持的发布版本，附经验证的 Java 与 Python 实现。"
socialTitle: "寻找最早受支持的库版本"
socialDescription: "按主版本、次版本、补丁三级末尾代表做顺序二分，最小化昂贵兼容探测。"
lang: zh-CN
draft: false
---

## 题目

一个项目依赖某个包含已发布版本目录的外部库。你有一个昂贵的黑盒接口，用于判断某个版本是否支持指定特性或工作负载：

```text
isSupported(version) -> boolean
```

请返回目录中数值顺序最早的受支持版本；如果没有任何版本受支持，Java 返回 `null`，Python 返回 `None`。尽量减少对黑盒接口的调用次数。本地解析和建索引的开销远低于为每个发布版本执行编译、部署或兼容性测试。

追问引入了更有意思的情形：当新的次版本（minor）或主版本（major）开始时，支持状态可以重置。题目保证作用于现有发布版本的层级结构上：

1. 在同一个 `(major, minor)` 分组内，支持状态由一段 false 前缀和一段 true 后缀组成（任一段都可以为空）。
2. 在同一个主版本内，“该次版本至少包含一个受支持版本”这一谓词在现有次版本分组上呈从 false 到 true 的单调性。
3. 在所有现有主版本分组上，“该主版本至少包含一个受支持版本”这一谓词呈从 false 到 true 的单调性。

这些是题目给出的输入保证，既不能靠抽测几个成功样本来推断，也不是版本号自身带来的天然性质。如果没有充分的单调性保证，任何未测试的更早版本都仍可能是正确答案。

### 版本格式与输入契约

版本目录已经按数值 `(major, minor, patch)` 严格递增排序。允许存在跳号：`3.2.8` 可以紧跟在 `3.2.0` 后面，主版本 `8` 也可以紧跟在主版本 `3` 后面。算法只搜索目录里给定的版本，不要凭空捏造中间版本号去探测。

本文实现还包含原题附件里可选的简写输入变体：`12` 表示 `12.0.0`，`12.3` 表示 `12.3.0`。允许前导零并在规范化时去掉，因此 `001.002.003` 表示 `1.2.3`。每个分量都是能放入有符号 64 位整数的 ASCII 非负整数。这一共享上界避免了静默整数溢出；如果要支持任意精度分量，则需要换用另一种数值表示。

这是题目特定的数值版本格式。[SemVer 2.0.0](https://semver.org/spec/v2.0.0.html) 要求常规版本必须写满三段且禁止前导零，并定义了预发布与构建元数据后缀，这些后缀不在本题范围内。即使目录严格遵循 SemVer，单调性搜索保证仍需单独给出。

在发起任何 API 探测之前，先拒绝格式错误的字符串、乱序输入和规范化后重复的三元组。特别地，在本契约下 `12` 与 `12.0.0` 不能作为两条独立记录同时出现在目录中。调用探测函数时传入**原始输入字符串**，返回结果则采用规范化的三段式版本号。单次查询期间，在目录、工作负载和构建产物固定的前提下，探测结果必须是确定性的。

## 为什么一次扁平二分不够

线性扫描按数值顺序逐一探测，返回第一个受支持的版本。它对任何支持模式都正确，但最坏可能需要 `N` 次昂贵调用。

如果支持状态在全局单调，一次边界二分查找就能把调用次数降到 `O(log N)`。例如，它适用于：

```text
F F F T T T T
```

但分层问题允许出现下面这种模式：

<div class="table-scroll" role="region" aria-label="带分组重置的库版本支持状态" tabindex="0">

| 版本 | 是否支持 | 所属分组 |
| --- | --- | --- |
| `1.0.0` | false | 主版本 1，次版本 0 |
| `1.0.1` | true | 主版本 1，次版本 0 |
| `1.1.0` | false | 主版本 1，次版本 1 |
| `1.1.1` | false | 主版本 1，次版本 1 |
| `1.1.2` | true | 主版本 1，次版本 1 |
| `2.0.0` | false | 主版本 2，次版本 0 |
| `2.0.1` | true | 主版本 2，次版本 0 |

</div>

拉平后的序列是 `F T F F T F T`。常规扁平二分会先探测 `1.1.1`，看到 false 就丢弃它及之前的所有版本，最终可能返回 `2.0.1`，错过了正确答案 `1.0.1`。

然而，每个补丁分组内部都是单调的，主版本 1 里的两个次版本都包含受支持版本，两个主版本也各自包含受支持版本，全部三条分层保证都成立。

## 分组末尾版本如何回答存在性问题

对同一个次版本，补丁级单调性给出：

```text
minor contains support <=> its last existing patch is supported
```

如果最后一个补丁为 false，该次版本中更早的补丁必然全为 false；如果它为 true，说明这个次版本分组确实包含受支持成员。

对主版本依次套用两条保证：只要某个次版本包含受支持版本，之后所有现存次版本也都包含受支持版本，因此最后一个次版本必然包含；而在该最后次版本中，最后一个补丁必然受支持。于是得到：

```text
major contains support <=> its last existing version is supported
```

分组里的第一个版本不能充当代表，因为分组完全可能以 false 开头、在后面才变为 true。

这一等价性证明正是算法能够整组剪枝的依据。仅有补丁级单调性不足以支持在主版本上二分，否则一个受支持的早期次版本后面可能跟着一个完全不受支持的末尾次版本。两级存在性保证缺一不可。

## 依次执行三次边界二分

解析输入后，在有序目录上维护一个左闭右开候选区间 `[start, end)`。在每一层级，收集当前区间内每个分组的最后一个下标，这些下标构成下一轮二分查找的代表列表。

```mermaid
flowchart LR
    Major["主版本末尾代表<br/>找首个 true"] --> Minor["选中主版本内的<br/>次版本末尾代表"]
    Minor --> Patch["选中次版本内的补丁<br/>找首个 true"]
```

*三次二分依次串联执行，探测次数相加，而不是三层嵌套循环去枚举组合。*

先在主版本末尾代表上二分，锁定第一个代表为 true 的主版本；再在该主版本的次版本末尾代表上二分；最后在选中次版本的补丁版本上二分。在补丁层级，每个不同的补丁本身就是一个分组。

在单次搜索内按目录索引缓存探测结果。同一个版本可能同时是某个主版本、某个次版本以及它自身补丁的代表。缓存下来的 false 结果与 true 结果一样都要复用。如果探测函数抛出异常，直接向上传播；超时不能当作版本不受支持的证据。

实现只为当前候选区间构建末尾下标列表，不需要预先把所有版本号组织成显式树或嵌套字典。最多在逐步缩小的区间上扫描三遍，本地预处理保持线性时间。

### 重置示例推演

<div class="table-scroll" role="region" aria-label="分层库版本查找过程演练" tabindex="0">

| 阶段 | 分组代表 | 支持情况 | 保留范围 |
| --- | --- | --- | --- |
| 主版本 | `1.1.2`、`2.0.1` | `T T` | 主版本 1 全部版本 |
| 主版本 1 内的次版本 | `1.0.1`、`1.1.2` | `T T` | 次版本 1.0 |
| 次版本 1.0 内的补丁 | `1.0.0`、`1.0.1` | `F T` | 版本 `1.0.1` |

</div>

按照下文代码的中点取法，实际发起的新 API 探测依次为 `2.0.1`、`1.1.2`、`1.0.1` 和 `1.0.0`，共 4 次调用。后续阶段直接复用此前测过的代表结果；缓存减少了调用次数，但不会改变被剪枝的范围。

## 为什么返回的一定是最早版本

第一轮二分找出包含任意受支持版本的最小主版本，因此所有更小的主版本都可以排除。在该主版本内，第二轮二分找出包含受支持版本的最小次版本，排除了该主版本中所有更小的次版本。最后一轮二分找出该次版本中最早的受支持补丁。

版本顺序先比主版本、再比次版本、最后比补丁。因此选出的发布版本必然是整个目录里数值最早的受支持三元组。如果主版本二分没有找到任何 true 代表，前述代表等价性证明整个目录里不存在受支持版本。

一旦选定了受支持的父分组，在题目保证下其子层级查找必然成功。代码仍然保留了未找到边界的防御处理，但这并不构成对单调性的完整校验；要验证任意黑盒在整个目录上都满足单调性，需要额外的探测调用。

## Java 实现

保存为 `EarliestSupportedVersion.java`，使用 Java 17 或更高版本运行。核心求解包含两个方法：`findEarliestSupported` 和 `firstTrue`。`Version` 负责输入解析与规范化，`MockChecker` 为昂贵 API 提供可观测的测试替身。

```java
import java.util.*;
import java.util.function.Predicate;

public class EarliestSupportedVersion {
    public record Version(String original, List<Long> parts) implements Comparable<Version> {
        static Version parse(String text) {
            if (text == null || !text.matches("[0-9]+(?:\\.[0-9]+){0,2}")) {
                throw new IllegalArgumentException("Invalid numeric version");
            }
            List<Long> parts = new ArrayList<>();
            for (String part : text.split("\\.")) {
                parts.add(Long.parseLong(part));
            }
            // Three fields are part of the version format, not an input-size limit.
            while (parts.size() < 3) parts.add(0L);
            return new Version(text, List.copyOf(parts));
        }

        @Override
        public int compareTo(Version other) {
            for (int i = 0; i < parts.size(); i++) {
                int comparison = Long.compare(parts.get(i), other.parts.get(i));
                if (comparison != 0) return comparison;
            }
            return 0;
        }

        String canonical() {
            StringJoiner result = new StringJoiner(".");
            for (long part : parts) result.add(Long.toString(part));
            return result.toString();
        }
    }

    public String findEarliestSupported(List<String> catalog, Predicate<String> checker) {
        Objects.requireNonNull(catalog);
        Objects.requireNonNull(checker);

        // Validate and parse everything before spending any API calls.
        List<Version> versions = new ArrayList<>();
        for (String text : catalog) {
            Version version = Version.parse(text);
            if (!versions.isEmpty() && versions.get(versions.size() - 1).compareTo(version) >= 0) {
                throw new IllegalArgumentException("Catalog must be strictly increasing after normalization");
            }
            versions.add(version);
        }
        if (versions.isEmpty()) return null;

        // Each selected parent range contains complete child groups.
        Map<Integer, Boolean> cache = new HashMap<>();
        int start = 0, end = versions.size();
        for (int level = 0; level < versions.get(0).parts.size(); level++) {
            List<Integer> endpoints = new ArrayList<>();
            for (int i = start; i < end; i++) {
                if (i + 1 == end || !versions.get(i).parts.get(level)
                        .equals(versions.get(i + 1).parts.get(level))) {
                    endpoints.add(i);
                }
            }
            int group = firstTrue(endpoints, versions, checker, cache);
            if (group == endpoints.size()) return null;
            start = group == 0 ? start : endpoints.get(group - 1) + 1;
            end = endpoints.get(group) + 1;
        }
        return versions.get(start).canonical();
    }

    private int firstTrue(List<Integer> endpoints, List<Version> versions,
                          Predicate<String> checker, Map<Integer, Boolean> cache) {
        int left = 0, right = endpoints.size();
        while (left < right) {
            int middle = left + (right - left) / 2;
            int index = endpoints.get(middle);
            Boolean supported = cache.get(index);
            if (supported == null) {
                supported = checker.test(versions.get(index).original);
                cache.put(index, supported);
            }
            if (supported) right = middle;
            else left = middle + 1;
        }
        return left;
    }

    public static final class MockChecker implements Predicate<String> {
        private final Set<String> supported;
        private int calls;

        public MockChecker(Set<String> supported) {
            this.supported = Set.copyOf(supported);
        }

        @Override
        public boolean test(String version) {
            calls++;
            return supported.contains(version);
        }

        public int getCalls() {
            return calls;
        }
    }

    public static void main(String[] args) {
        EarliestSupportedVersion solver = new EarliestSupportedVersion();
        List<List<String>> catalogs = new ArrayList<>();
        List<Set<String>> supported = new ArrayList<>();
        List<String> labels = new ArrayList<>();

        // Test 1: Support resets at new minors and majors; flat binary search fails.
        labels.add("Group resets");
        catalogs.add(List.of("1.0.0", "1.0.1", "1.1.0", "1.1.1", "1.1.2", "2.0.0", "2.0.1"));
        supported.add(Set.of("1.0.1", "1.1.2", "2.0.1"));

        // Test 2: Skip an unsupported major and minor; release numbers have gaps.
        labels.add("Sparse releases");
        catalogs.add(List.of("1.0.0", "1.0.5", "3.2.0", "3.2.8", "3.9.1", "3.9.7", "8.0.2", "8.0.4"));
        supported.add(Set.of("3.9.7", "8.0.4"));

        // Test 3: No major contains support; a false last-major representative suffices.
        labels.add("No support");
        catalogs.add(List.of("1.0.0", "1.0.1", "2.0.0"));
        supported.add(Set.of());

        // Test 4: Every release works, so return the first catalog entry.
        labels.add("All supported");
        catalogs.add(List.of("1.0.0", "1.0.1", "2.0.0"));
        supported.add(Set.of("1.0.0", "1.0.1", "2.0.0"));

        // Test 5: Missing fields default to zero; the checker receives original strings.
        labels.add("Abbreviated forms");
        catalogs.add(List.of("11.9.9", "12", "12.0.9", "12.3", "12.3.1", "13"));
        supported.add(Set.of("12", "12.0.9", "12.3.1", "13"));

        // Test 6: Leading zeros are allowed by this numeric-format variant.
        labels.add("Leading zeros");
        catalogs.add(List.of("001.002.000", "001.002.001", "001.003.000", "001.003.002"));
        supported.add(Set.of("001.002.001", "001.003.002"));

        // Test 7: Numeric minor ordering puts 12.10 after 12.9.
        labels.add("Numeric ordering");
        catalogs.add(List.of("12.9.4", "12.10.0", "12.10.1", "13.0.0", "13.0.2"));
        supported.add(Set.of("12.10.1", "13.0.2"));

        // Test 8: One release needs only one probe, despite three search levels.
        labels.add("Single release");
        catalogs.add(List.of("7"));
        supported.add(Set.of("7"));

        // Test 9: An empty catalog needs no API call.
        labels.add("Empty catalog");
        catalogs.add(List.of());
        supported.add(Set.of());

        for (int i = 0; i < catalogs.size(); i++) {
            MockChecker checker = new MockChecker(supported.get(i));
            String result = solver.findEarliestSupported(catalogs.get(i), checker);
            System.out.println(labels.get(i) + ": " + result + " (API calls: " + checker.getCalls() + ")");
        }

        // Test 10: Normalized aliases are rejected before the checker is invoked.
        MockChecker checker = new MockChecker(Set.of());
        try {
            solver.findEarliestSupported(List.of("12", "12.0.0"), checker);
        } catch (IllegalArgumentException expected) {
            System.out.println("Duplicate aliases: rejected (API calls: " + checker.getCalls() + ")");
        }
    }
}
```

## Python 实现

Python 版本需要 Python 3.9 或更高版本，各分量沿用与 Java 相同的有符号 64 位整数上界。代码在转换前先去掉前导零，并在调用 `int` 之前拒绝超长有效数字段，避免依赖解释器的超长十进制字符串转换限制。

```python
from dataclasses import dataclass
import re
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple


@dataclass(frozen=True)
class Version:
    original: str
    parts: Tuple[int, int, int]

    @staticmethod
    def parse(text: str) -> "Version":
        if not isinstance(text, str) or re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,2}", text) is None:
            raise ValueError("Invalid numeric version")
        maximum = (1 << 63) - 1
        parts = []
        for part in text.split("."):
            digits = part.lstrip("0") or "0"
            if len(digits) > len(str(maximum)) or int(digits) > maximum:
                raise ValueError("Version component exceeds the supported integer range")
            parts.append(int(digits))
        # Three fields are part of the version format, not an input-size limit.
        parts.extend([0] * (3 - len(parts)))
        return Version(text, tuple(parts))

    def canonical(self) -> str:
        return ".".join(str(part) for part in self.parts)


class EarliestSupportedVersion:
    def find_earliest_supported(self, catalog: Sequence[str],
                                checker: Callable[[str], bool]) -> Optional[str]:
        if catalog is None or not callable(checker):
            raise ValueError("Catalog and callable checker are required")

        # Validate and parse everything before spending any API calls.
        versions = []
        for text in catalog:
            version = Version.parse(text)
            if versions and versions[-1].parts >= version.parts:
                raise ValueError("Catalog must be strictly increasing after normalization")
            versions.append(version)
        if not versions:
            return None

        # Each selected parent range contains complete child groups.
        cache: Dict[int, bool] = {}
        start, end = 0, len(versions)
        for level in range(len(versions[0].parts)):
            endpoints = [index for index in range(start, end)
                         if index + 1 == end
                         or versions[index].parts[level] != versions[index + 1].parts[level]]
            group = self._first_true(endpoints, versions, checker, cache)
            if group == len(endpoints):
                return None
            start = start if group == 0 else endpoints[group - 1] + 1
            end = endpoints[group] + 1
        return versions[start].canonical()

    def _first_true(self, endpoints: List[int], versions: List[Version],
                    checker: Callable[[str], bool], cache: Dict[int, bool]) -> int:
        left, right = 0, len(endpoints)
        while left < right:
            middle = left + (right - left) // 2
            index = endpoints[middle]
            if index not in cache:
                cache[index] = checker(versions[index].original)
            if cache[index]:
                right = middle
            else:
                left = middle + 1
        return left


class MockChecker:
    def __init__(self, supported: Set[str]):
        self.supported = set(supported)
        self.calls = 0

    def __call__(self, version: str) -> bool:
        self.calls += 1
        return version in self.supported


def main():
    solver = EarliestSupportedVersion()
    cases = []

    # Test 1: Support resets at new minors and majors; flat binary search fails.
    cases.append(("Group resets",
                  ["1.0.0", "1.0.1", "1.1.0", "1.1.1", "1.1.2", "2.0.0", "2.0.1"],
                  {"1.0.1", "1.1.2", "2.0.1"}))

    # Test 2: Skip an unsupported major and minor; release numbers have gaps.
    cases.append(("Sparse releases",
                  ["1.0.0", "1.0.5", "3.2.0", "3.2.8", "3.9.1", "3.9.7", "8.0.2", "8.0.4"],
                  {"3.9.7", "8.0.4"}))

    # Test 3: No major contains support; a false last-major representative suffices.
    cases.append(("No support", ["1.0.0", "1.0.1", "2.0.0"], set()))

    # Test 4: Every release works, so return the first catalog entry.
    cases.append(("All supported", ["1.0.0", "1.0.1", "2.0.0"], {"1.0.0", "1.0.1", "2.0.0"}))

    # Test 5: Missing fields default to zero; the checker receives original strings.
    cases.append(("Abbreviated forms", ["11.9.9", "12", "12.0.9", "12.3", "12.3.1", "13"],
                  {"12", "12.0.9", "12.3.1", "13"}))

    # Test 6: Leading zeros are allowed by this numeric-format variant.
    cases.append(("Leading zeros", ["001.002.000", "001.002.001", "001.003.000", "001.003.002"],
                  {"001.002.001", "001.003.002"}))

    # Test 7: Numeric minor ordering puts 12.10 after 12.9.
    cases.append(("Numeric ordering", ["12.9.4", "12.10.0", "12.10.1", "13.0.0", "13.0.2"],
                  {"12.10.1", "13.0.2"}))

    # Test 8: One release needs only one probe, despite three search levels.
    cases.append(("Single release", ["7"], {"7"}))

    # Test 9: An empty catalog needs no API call.
    cases.append(("Empty catalog", [], set()))

    for label, catalog, supported in cases:
        checker = MockChecker(supported)
        result = solver.find_earliest_supported(catalog, checker)
        print(f"{label}: {'null' if result is None else result} (API calls: {checker.calls})")

    # Test 10: Normalized aliases are rejected before the checker is invoked.
    checker = MockChecker(set())
    try:
        solver.find_earliest_supported(["12", "12.0.0"], checker)
    except ValueError:
        print(f"Duplicate aliases: rejected (API calls: {checker.calls})")


if __name__ == "__main__":
    main()
```

## 预期输出

两份完整程序都会打印：

```text
Group resets: 1.0.1 (API calls: 4)
Sparse releases: 3.9.7 (API calls: 4)
No support: null (API calls: 1)
All supported: 1.0.0 (API calls: 3)
Abbreviated forms: 12.0.0 (API calls: 4)
Leading zeros: 1.2.1 (API calls: 3)
Numeric ordering: 12.10.1 (API calls: 4)
Single release: 7.0.0 (API calls: 1)
Empty catalog: null (API calls: 0)
Duplicate aliases: rejected (API calls: 0)
```

## 复杂度分析

设 `N` 为目录条目总数，`C` 为输入字符串总字符数，`M` 为主版本分组数，`m` 为选中主版本内的次版本数，`p` 为选中次版本内的补丁数。

**昂贵 API 调用次数：** `O(log(M + 1) + log(m + 1) + log(p + 1))`。每个阶段将有序代表列表折半，中点探测次数至多为 `ceil(log2(group_count + 1))`。缓存还能消除跨阶段对同一版本的重复探测。若没有任何主版本受支持，算法在主版本查找后即结束；空目录不发起任何调用。

式中的 `+1` 让分组里只有一个版本时表达式依然有意义：除非上一阶段已经缓存，否则单个版本仍需一次探测。

由于层级固定为三级且每级分组数不超过 `N`，探测次数上界也是 `O(log(N + 1))`。这在最坏情况下已经渐近最优：哪怕在全局单调的特例里，也存在 `N + 1` 种可能答案（每个版本都有可能是首个受支持版本，外加“无支持”）。每次布尔探测至多提供 1 比特信息，因此最坏情况下至少需要 `Omega(log(N + 1))` 次探测。这是渐近意义上的最优结论，并不意味着在每个具体输入上都恰好达到绝对最小调用数。

**本地时间：** 期望 `O(C + N)`（不含探测函数本身的执行时间）。解析与校验线性扫描输入字符串，比较三个有界整数分量是常数开销。构造分组末尾下标时，最多扫描一次完整目录、一次选中主版本、一次选中次版本，总共不超过三遍目录长度。二分查找与哈希缓存的期望开销也落在同一界内，无需排序。对于长度有界的版本字符串，本地时间为 `O(N)`。

**额外空间：** `O(N)` 持久化状态用于保存解析后的版本对象与代表下标，外加 `O(L)` 临时解析空间（`L` 为最长输入字符串长度）。单次搜索缓存的条目数不超过不同探测的次数。代码直接引用原始字符串而不重建目录文本。在字符串长度有界时，总辅助空间为 `O(N)`。

本地的线性扫描是有意为之：优化的真正瓶颈是昂贵的兼容性探测。如果目录本身已经暴露了带索引的层级边界，也可以省去每次搜索时重建边界的开销。

## 写代码前要确认的前提

如果面试官保证全局单调，直接在数值有序目录上做一次找首个 true 的二分即可。如果只有补丁级单调，而次版本或主版本的存在性可以任意交替，上述分层二分就不成立：按顺序探测分组末尾依然有帮助，但最坏可能需要线性次分组探测。如果完全没有任何结构保证，最坏情况下精确查找必须探测全部 `N` 个版本，因为任意跳过的版本都可能是唯一受支持的那个。

如果输入目录未排序，需要先解析再排序，增加 `O(N log N)` 次比较。注意：按数值三元组排序本身不会凭空带来支持状态的单调性。如果别名或带元数据后缀的字符串对应不同构建产物且兼容性可能不同，必须先定义平局打破规则和代表选择规则；本文采用的规范化唯一契约刻意排除了这一歧义。

面向真实远端探测服务时，应在搜索逻辑之外配置超时、重试和限流策略，把重试次数与逻辑探测次数分开统计。做缓存前要固定工作负载和构建产物标识，并确保失败请求与合法的 false 响应严格区分。分组末尾代表是一条有证明支撑的捷径，但仅在约定的层级单调结构成立时有效。
