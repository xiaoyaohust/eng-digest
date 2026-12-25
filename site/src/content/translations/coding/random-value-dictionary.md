---
title: "支持随机取值的字典：按频次采样与去重均匀采样"
description: "实现支持常数时间随机采样的可变字典，再扩展为对不同值均匀采样，附经验证的 Java 与 Python 实现。"
socialTitle: "支持随机取值的字典"
socialDescription: "两种采样规则共用一套紧凑设计：稠密槽位、引用计数与尾元素交换删除。"
lang: zh-CN
draft: false
---

一个字典里存放着 `{a: 5, b: 5, c: 6, d: 5}`。“返回一个随机值”可能对应两种不同含义：如果对已存储的键均匀采样，返回 5 的概率是 6 的三倍；如果对不同的值均匀采样，两个值的概率则完全相等。

数据结构必须在键被不断插入、覆盖和删除的过程中持续维持目标分布。稠密数组让随机采样很简单，真正的难点在于每次修改后保持数组内部状态一致。

## 题目

实现以下四个操作：

- `put(key, value)`：插入新键，或替换已有键的值。
- `delete(key)`：删除指定键，并返回该键原先是否存在。
- `get(key)`：返回当前分配给该键的值。
- `get_rand_val()`：从当前字典中返回一个随机值。

基础题按每个值在当前键中的出现频次加权采样；追问要求所有不同值以相等概率被采中。

<div class="table-scroll" role="region" aria-label="按频次加权与去重均匀采样的概率对比" tabindex="0">

| 采样策略 | 随机池中代表的结果 | 采到 5 的概率 | 采到 6 的概率 |
| --- | --- | ---: | ---: |
| 原题：按频次加权 | `[5, 5, 6, 5]` | 3/4 | 1/4 |
| 追问：去重后均匀 | `[5, 6]` | 1/2 | 1/2 |

</div>

以值相等性（value equality）界定一个不同结果。更新已有键只是替换一次出现，不会新增键；对同一键反复写入相同的值也不能增加它的频次。值可以是负数、字符串或其他合适的值对象，实现不依赖示例中的数字。

为了保证 API 语义精确，`get` 查不到键时在 Java 中抛出 `NoSuchElementException`，在 Python 中抛出 `KeyError`。删除不存在的键返回 `false` 或 `False`。对空字典随机采样会抛出异常。`null`/`None` 键和值一律拒绝，避免任何哨兵值与正常存储结果混淆。

键需要具备稳定的哈希与相等性行为。去重模式下的值也需要这一性质，Python 要求它们可哈希；按频次模式则不对值求哈希。相等的对象代表同一种采样结果，而 `get` 依然返回分配给该具体键的原始值对象。实现面向单线程使用。

## 从按键均匀采样出发

遍历字典去定位随机选中的键需要线性时间。只维护一个不同值列表会破坏原题的按频次分布。维护频次表再扫描前缀累积权重，单次采样的时间也会与不同值的个数呈线性关系。

更直接的做法是在一个稠密数组里为每个键分配一个槽位。在 `0` 到 `size − 1` 之间均匀随机选一个下标，返回该槽位的值。如果某个值出现在 `n` 个键中的 `c` 个键下，那么恰好有 `c` 个等概率槽位返回它，概率正好是 `c/n`。

带空洞的下标数组需要拒绝采样或额外簿记；从数组中间删除并前移后缀又需要线性时间。应当采用**尾元素交换删除（swap-with-last deletion）**：用最后一个槽位填补被删空位，更新该槽位记录的下标，再弹出数组末尾元素。槽位顺序没有任何 API 语义，移动它不影响正确性。

## 用槽位对象让移动代价降到常数

每个槽位对象保存值、当前数组下标和引用计数。每个键的绑定记录分配给该键的值以及指向其槽位的引用。把键自身的值单独保存下来，可以保证即便相等的值共享同一个采样槽位，`get` 的行为也与普通字典一致。

在按频次模式下，每个键拥有自己独立的槽位，计数恒为 1，只需键映射和稠密采样池即可。在去重模式下，所有值相等的键共享同一个槽位，并增加一张值映射表按值定位槽位，槽位的计数记录当前有多少个键指向它。

```mermaid
flowchart LR
    A["键 a"] --> F["值 5 槽位<br/>计数 3 / 下标 0"]
    B["键 b"] --> F
    D["键 d"] --> F
    C["键 c"] --> S["值 6 槽位<br/>计数 1 / 下标 1"]
```

*去重模式：四个键绑定指向两个采样槽位。稠密采样池中每个槽位只出现一次，值映射表按值查找槽位。*

当某个槽位在数组里发生移动时，只需更新它的 `index` 字段。所有指向它的键绑定引用的本来就是同一个对象，因此无需扫描，也不用反查它的归属键，就能立刻看到新下标。这避免了一个常见陷阱：只在数组里裸存值本身，结果移动后不知道该去修哪个键记录的下标。

执行 `put` 时，先校验输入，如果该键原本存在就先移除旧绑定，再挂载新绑定。直接复用 `delete` 可以把出现次数的维护集中在一处，少写一套重复逻辑。哪怕给键写入同一个值也是安全的：先减一次引用再加一次引用，字典的逻辑内容丝毫不变。

执行 `delete` 时，把对应槽位的引用计数减 1。在去重模式下，可能还有其他键在使用该槽位，此时采样池保持不动；只有计数从 1 降到 0 时，才从采样池中删掉该槽位并移除值映射表里的条目。

## 更新与删除推演

从最初四个键的例子出发，删除 `b`，字典剩下 `{a: 5, c: 6, d: 5}`。按频次模式现在以 `2/3` 概率返回 5；去重模式仍然保留两个结果，概率各为 `1/2`，因为删掉一个键并没有删掉值 5。

接着把 `a` 覆盖为 6。现在仍有三个键，其中 6 出现两次、5 出现一次。按频次模式以 `2/3` 概率返回 6，去重模式依然以 `1/2` 概率返回 6。

最后删除 `d`，值 5 彻底消失，两种模式现在都会恒定返回 6。此时再次执行 `put(a, 6)` 既不会增加键数，也不会改变概率。

再看物理槽位移动：假设去重模式下的槽位数组是 `[10, 20, 30]`，此时删掉最后一个使用 20 的键。把 30 对应的槽位移到下标 1，把它的 `index` 改为 1，再弹出旧的末尾位置。之后如果再删掉最后一个使用 30 的键，必须用到修复后的下标 1。哪怕第一次删除表面上没报错，未更新的过期下标也会在后续删除中暴露成功能缺陷。

## Java 实现

构造函数确定采样策略：`false` 对应原题的按频次模式，`true` 对应追问的去重均匀模式。对外暴露的四个数据结构操作就是 `put`、`delete`、`get` 和 `getRandVal`，紧凑的 record 和内部槽位类只负责保存状态，没有冗长的维护辅助链。

保存为 `RandomValueDictionary.java`，需要 Java 17 及以上版本，仅使用标准库。通过构造函数注入随机数生成器，方便做可控测试。

```java
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Random;
import java.util.Set;

public final class RandomValueDictionary<K, V> {
    private static final class Slot<V> {
        final V value;
        int index;
        int count;

        Slot(V value, int index) {
            this.value = value;
            this.index = index;
        }
    }

    private record Binding<V>(V value, Slot<V> slot) {}

    private final Map<K, Binding<V>> byKey = new HashMap<>();
    private final ArrayList<Slot<V>> pool = new ArrayList<>();
    private final Map<V, Slot<V>> byValue;
    private final Random random;

    public RandomValueDictionary(boolean uniformDistinct, Random random) {
        this.byValue = uniformDistinct ? new HashMap<>() : null;
        this.random = Objects.requireNonNull(random);
    }

    public void put(K key, V value) {
        Objects.requireNonNull(key);
        Objects.requireNonNull(value);
        delete(key);

        // Reuse a value slot only for the distinct-value policy.
        Slot<V> slot = byValue == null ? null : byValue.get(value);
        if (slot == null) {
            slot = new Slot<>(value, pool.size());
            pool.add(slot);
            if (byValue != null) byValue.put(value, slot);
        }
        slot.count++;
        byKey.put(key, new Binding<>(value, slot));
    }

    public boolean delete(K key) {
        Objects.requireNonNull(key);
        Binding<V> binding = byKey.remove(key);
        if (binding == null) return false;
        Slot<V> slot = binding.slot();
        if (--slot.count > 0) return true;

        // Move the last slot into the hole and repair its shared index.
        Slot<V> last = pool.remove(pool.size() - 1);
        if (slot.index < pool.size()) {
            pool.set(slot.index, last);
            last.index = slot.index;
        }
        if (byValue != null) byValue.remove(slot.value);
        return true;
    }

    public V get(K key) {
        Objects.requireNonNull(key);
        Binding<V> binding = byKey.get(key);
        if (binding == null) throw new NoSuchElementException("Missing key");
        return binding.value();
    }

    public V getRandVal() {
        if (pool.isEmpty()) throw new NoSuchElementException("Dictionary is empty");
        return pool.get(random.nextInt(pool.size())).value;
    }

    public static void main(String[] args) {
        // Test 1: Repeated values occupy separate slots in frequency mode.
        var weighted = new RandomValueDictionary<String, Integer>(false, new Random(7));
        weighted.put("a", 5);
        weighted.put("b", 5);
        weighted.put("c", 6);
        weighted.put("d", 5);
        System.out.println("get a: " + weighted.get("a"));
        System.out.println("frequency sample is current: "
            + Set.of(5, 6).contains(weighted.getRandVal()));

        // Test 2: Overwrites do not add keys, including a same-value update.
        weighted.put("a", 6);
        weighted.put("a", 6);
        System.out.println("overwrite a: " + weighted.get("a"));
        weighted.delete("a");
        weighted.delete("b");
        weighted.delete("d");
        System.out.println("delete missing: " + weighted.delete("missing"));
        System.out.println("frequency singleton: " + weighted.getRandVal());

        // Test 3: A shared value stays until its final key is removed.
        var distinct = new RandomValueDictionary<String, Integer>(true, new Random(9));
        distinct.put("x", 5);
        distinct.put("y", 5);
        distinct.put("z", 6);
        distinct.delete("x");
        System.out.println("shared value remains: " + distinct.get("y"));
        distinct.put("y", 6);
        distinct.put("y", 6);
        System.out.println("distinct after merge: " + distinct.getRandVal());

        // Test 4: Delete a middle slot, then the slot moved into its place.
        var moved = new RandomValueDictionary<String, Integer>(true, new Random(3));
        moved.put("x", 10);
        moved.put("y", 20);
        moved.put("z", 30);
        moved.delete("y");
        moved.delete("z");
        System.out.println("distinct after swap: " + moved.getRandVal());

        // Test 5: Keys and values are generic, with no fixed numeric domain.
        var generic = new RandomValueDictionary<Integer, String>(false, new Random(4));
        generic.put(101, "alpha");
        System.out.println("generic value: " + generic.getRandVal());

        // Test 6: Empty sampling and missing lookups fail explicitly.
        weighted.delete("c");
        try {
            weighted.getRandVal();
        } catch (NoSuchElementException expected) {
            System.out.println("empty random rejected: true");
        }
        try {
            weighted.get("c");
        } catch (NoSuchElementException expected) {
            System.out.println("missing get rejected: true");
        }
    }
}
```

## Python 实现

Python 版本采用相同的表示法，用二元组 `(assigned_value, slot)` 记录每个键的绑定。需要 Python 3.9+ 且不依赖第三方包。去重模式下，在移除旧绑定之前先检查新值是否可哈希，防止非法输入破坏已有数据。

```python
import random


class _Slot:
    __slots__ = ("value", "index", "count")

    def __init__(self, value, index):
        self.value = value
        self.index = index
        self.count = 0


class RandomValueDictionary:
    def __init__(self, uniform_distinct=False, rng=None):
        if not isinstance(uniform_distinct, bool):
            raise ValueError("Sampling policy must be a boolean")
        self._by_key = {}
        self._pool = []
        self._by_value = {} if uniform_distinct else None
        self._rng = random.Random() if rng is None else rng

    def put(self, key, value):
        if key is None or value is None:
            raise ValueError("Keys and values must not be None")
        if self._by_value is not None:
            hash(value)
        self.delete(key)

        # Reuse a value slot only for the distinct-value policy.
        slot = None if self._by_value is None else self._by_value.get(value)
        if slot is None:
            slot = _Slot(value, len(self._pool))
            self._pool.append(slot)
            if self._by_value is not None:
                self._by_value[value] = slot
        slot.count += 1
        self._by_key[key] = (value, slot)

    def delete(self, key):
        if key is None:
            raise ValueError("Key must not be None")
        binding = self._by_key.pop(key, None)
        if binding is None:
            return False
        slot = binding[1]
        slot.count -= 1
        if slot.count > 0:
            return True

        # Move the last slot into the hole and repair its shared index.
        last = self._pool.pop()
        if slot.index < len(self._pool):
            self._pool[slot.index] = last
            last.index = slot.index
        if self._by_value is not None:
            del self._by_value[slot.value]
        return True

    def get(self, key):
        if key is None:
            raise ValueError("Key must not be None")
        return self._by_key[key][0]

    def get_rand_val(self):
        if not self._pool:
            raise LookupError("Dictionary is empty")
        return self._pool[self._rng.randrange(len(self._pool))].value


def main():
    # Test 1: Repeated values occupy separate slots in frequency mode.
    weighted = RandomValueDictionary(False, random.Random(7))
    weighted.put("a", 5)
    weighted.put("b", 5)
    weighted.put("c", 6)
    weighted.put("d", 5)
    print("get a:", weighted.get("a"))
    print("frequency sample is current:",
          str(weighted.get_rand_val() in {5, 6}).lower())

    # Test 2: Overwrites do not add keys, including a same-value update.
    weighted.put("a", 6)
    weighted.put("a", 6)
    print("overwrite a:", weighted.get("a"))
    weighted.delete("a")
    weighted.delete("b")
    weighted.delete("d")
    print("delete missing:", str(weighted.delete("missing")).lower())
    print("frequency singleton:", weighted.get_rand_val())

    # Test 3: A shared value stays until its final key is removed.
    distinct = RandomValueDictionary(True, random.Random(9))
    distinct.put("x", 5)
    distinct.put("y", 5)
    distinct.put("z", 6)
    distinct.delete("x")
    print("shared value remains:", distinct.get("y"))
    distinct.put("y", 6)
    distinct.put("y", 6)
    print("distinct after merge:", distinct.get_rand_val())

    # Test 4: Delete a middle slot, then the slot moved into its place.
    moved = RandomValueDictionary(True, random.Random(3))
    moved.put("x", 10)
    moved.put("y", 20)
    moved.put("z", 30)
    moved.delete("y")
    moved.delete("z")
    print("distinct after swap:", moved.get_rand_val())

    # Test 5: Keys and values are generic, with no fixed numeric domain.
    generic = RandomValueDictionary(False, random.Random(4))
    generic.put(101, "alpha")
    print("generic value:", generic.get_rand_val())

    # Test 6: Empty sampling and missing lookups fail explicitly.
    weighted.delete("c")
    try:
        weighted.get_rand_val()
    except LookupError:
        print("empty random rejected: true")
    try:
        weighted.get("c")
    except KeyError:
        print("missing get rejected: true")


if __name__ == "__main__":
    main()
```

## 预期输出

两份程序都会打印如下输出。由于两种语言的随机流不同，多值测试检查成员归属而不是硬求完全相同的抽样序列，而单元素池的结果是确定的。

```text
get a: 5
frequency sample is current: true
overwrite a: 6
delete missing: false
frequency singleton: 6
shared value remains: 5
distinct after merge: 6
distinct after swap: 10
generic value: alpha
empty random rejected: true
missing get rejected: true
```

这些示例用于验证行为正确性，而不是统计学证明；几次抽样不足以证明概率分布。编写单元测试时，可以注入一个依次访问每个有效下标一次的生成器，在不引入随机抖动的前提下精确验证采样池里的重数分布。

## 正确性说明

数据结构始终维持三条不变量：每个键恰好有一条绑定；每个存活槽位恰好在其记录的下标处出现一次；每个槽位的计数等于指向它的绑定数量。去重模式额外维持：每个值等价类恰好对应一个槽位，并由值映射表索引。

插入绑定时只给对应槽位计数加 1。覆盖已有键时先移除旧绑定，因此历史赋值不会残留额外的频次。删除时只要共享槽位的计数仍为正就保留它；当计数降为 0 时，尾元素交换删除只移除该槽位并修复被移动槽位的 `index`。因为所有绑定引用的都是槽位对象本身，移动后不会出现任何过期的键引用。这些操作完整保持了全部不变量。

于是，按频次模式下共有 `n` 个槽位（每键一个），出现 `c` 次的值占据 `c` 个槽位，被抽中的概率为 `c/n`。去重模式下共有 `d` 个槽位（每个不同值一个），每个值被抽中的概率为 `1/d`。这一结论假定有界随机下标生成器均匀分布且字典非空。

生成有界随机下标应使用 [Java 的 `Random.nextInt(bound)`](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/Random.html#nextInt(int)) 或 [Python 的 `randrange(stop)`](https://docs.python.org/3/library/random.html#random.randrange)，不要用 `% size` 截断任意随机整数，以免引入取模偏差（modulo bias）。默认伪随机数生成器适合面试编程题，但不适用于安全敏感场景。

## 复杂度分析

设 `n` 为当前键数，`d` 为当前不同值的数量，满足 `d ≤ n`。假定哈希分布良好且哈希与相等比较的代价有界。动态数组扩容与哈希表重建需要均摊分析。

<div class="table-scroll" role="region" aria-label="随机字典的操作时间与活跃存储复杂度" tabindex="0">

| 操作或资源 | 按频次模式 | 去重模式 | 原因 |
| --- | --- | --- | --- |
| `put` | 期望均摊 O(1) | 期望均摊 O(1) | 常数次哈希表操作和采样池更新 |
| `delete` | 期望均摊 O(1) | 期望均摊 O(1) | 更新计数并至多移动一个槽位 |
| `get` | 期望 O(1) | 期望 O(1) | 单次键哈希表查找 |
| 随机取值 | 期望 O(1) | 期望 O(1) | 一次有界随机下标生成加数组访问 |
| 逻辑活跃状态 | O(n) | O(n + d) = O(n) | 键绑定、活跃采样槽位以及可选的值映射表 |

</div>

这些界限并非面对任意哈希分布、高昂值比较或无界代价随机源的最坏保证。[ArrayList 文档说明了均摊扩容](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/ArrayList.html)，而 [HashMap 的查找界限依赖于良好的哈希函数](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/HashMap.html)。单次插入仍可能触发线性时间的扩容重建。有界随机整数生成内部可能采用拒绝采样，因此常规复杂度是期望常数时间。

大量删除之后，底层已分配容量可能仍高于当前存活大小：Java 的映射表和数组会保留先前容量，Python 容器也可能保留已分配空间。设 `N` 为对象生命周期内同时存活的最大键数，保留的峰值容量存储为 O(N)（不含调用方持有的键和值对象本身）。定期重建或主动缩容可以用额外计算换取内存回收。

在上述假设下，这套可变随机采样契约的期望常数时间界限已达到渐近最优，因为每个操作至少需要常数工作量。前缀和树（cumulative-frequency tree）适用于任意数值权重采样，但会引入额外复杂度和对数级更新，本题基于出现次数的采样并不需要它。
