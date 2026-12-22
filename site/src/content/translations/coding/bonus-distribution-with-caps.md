---
title: "带上限的奖金分配"
description: "在每位员工都有奖金上限的前提下尽量平均地分配奖金，把除不尽的余数按名字顺序发出，并用 Java 和 Python 避开 cap == base 陷阱。"
lang: zh-CN
draft: false
---

老板想把一笔奖金尽量平均地分给手下的员工，但每个人都有一个上限。有人拿到上限之后，剩下的钱继续分给其他人。这个业务故事背后是一个经典的分配模式，叫作 water filling（灌水分配）。难点不在思路，而在整数余数，以及一个只差一个字符就会写错的比较。

## 题目

给定一个非负整数 `totalBonus` 和一组员工。每位员工有名字 `name` 和一个非负整数上限 `cap`，表示这位员工最多能拿多少。按以下规则分配奖金：

1. 尽量平均地分。
2. 任何员工拿到的金额都不能超过自己的 `cap`。
3. 有员工达到上限后，剩下的钱在还没达到上限的员工之间继续平分。
4. 金额以整数单位计，例如美元。平分后如果有除不尽的余数，就按名字的字典序（lexicographical order）给剩下的员工每人多发一个单位，直到余数发完。

返回每位员工最终拿到的金额。

题目用同样的五位员工给了两个例子：

<div class="table-scroll" role="region" aria-label="原题示例" tabindex="0">

| 员工 | 上限 | 奖金 1000 时的结果 | 奖金 1001 时的结果 |
| --- | --- | --- | --- |
| A | 100 | 100 | 100 |
| B | 150 | 150 | 150 |
| C | 200 | 200 | 200 |
| D | 500 | 275 | 276 |
| E | 600 | 275 | 275 |

</div>

奖金是 1000 时，直接平分每人应得 200。A 和 B 拿不到 200，只能分别拿 100 和 150，C 正好拿 200。这三人一共用掉 450，剩下的 550 由 D 和 E 平分，每人 275。奖金是 1001 时，剩下的 551 不能被 2 整除。D 和 E 各拿 275，多出的 1 给 D，因为 D 的名字排在 E 前面。

## 核心思路：一条水位线

把每位员工想象成一个桶，桶高就是他的上限。往所有桶里同时灌水，水面在每个桶里以同样的速度上升。矮的桶先灌满就停下，高的桶里水面继续上升，直到钱用完。

整个答案可以用一个整数水位 `x` 来描述：

- 每位员工先拿 `min(cap, x)`。
- `x` 是让 `sum(min(cap, x))` 不超过 `totalBonus` 的最大整数。
- 剩下的 `totalBonus - sum(min(cap, x))` 按名字顺序，每次一个单位，发给上限严格大于 `x` 的员工。

奖金为 1000 时，`x = 275` 正好发出 `100 + 150 + 200 + 275 + 275 = 1000`。奖金为 1001 时，`x = 275` 发出 1000，`x = 276` 则要发 1002，所以水位停在 275，剩下的 1 给 D。

<figure>
  <a href="/images/coding/bonus-distribution-with-caps/water-level-zh.svg" title="查看原图"><img src="/images/coding/bonus-distribution-with-caps/water-level-zh.svg" width="640" height="660" loading="lazy" decoding="async" alt="A 到 E 五个桶的上限分别是 100、150、200、500、600，共分 1001。A、B、C 分别灌满到上限 100、150、200。D 和 E 灌到 275 处的虚线水位。D 顶上有一个标着加一的小块，最终拿到 276。图例区分已封顶的员工（拿满自己的上限）和未封顶的员工（拿到水位值，余数按名字顺序加一）。" /></a>
  <figcaption>图 1. 一条水位线就能描述整个分配结果。上限不超过水位的员工拿满上限，其余员工拿到水位值，除不尽的余数按名字顺序发出。</figcaption>
</figure>

剩下的钱一定少于水位之上的员工人数。否则把水位再抬高一个单位仍然不超预算，这与 `x` 的选法矛盾。所以水位之上的每位员工最多多拿一个单位。

## 求水位的三种做法

**逐轮模拟。** 用剩余的钱除以仍在参与分配的人数得到平均值，把上限不超过平均值的人全部封顶并移出，然后重复。这是对题意最直接的翻译。每一轮可能只移出一个人，如果每轮都重新扫描剩下的人，最坏要 `O(N²)`。维护“谁还在分配中”的过程也容易出错。更糟的写法是在循环里每次只发一个单位，耗时与 `totalBonus` 成正比，预算一大就跑不动。

**二分查找水位。** 发放总额 `f(x) = sum(min(cap, x))` 随 `x` 增大而不减。在 `0..max(cap)` 上二分，找出满足 `f(x) <= totalBonus` 的最大 `x`。每次试探都要扫一遍所有员工，设最大上限为 `C`，代价是 `O(N log C)`。这个做法是对的，但要单独处理 `x = max(cap)` 也不超预算的情况，即所有人都封顶、钱还有剩余；之后还要再做一步余数分配。

**排序加单遍扫描（Sort and Sweep）。** 把员工按上限升序排序。维护剩余的钱 `R` 和尚未确定金额的人数 `k`。每一步用整数除法算出 `base = R / k`，再看剩余员工中最小的上限：

1. 如果 `cap <= base`，这位员工一定会达到上限。直接发给他上限金额，从 `R` 中减掉，继续看下一位。
2. 否则停止扫描。列表已经有序，剩下每位员工的上限都大于 `base`，所以他们共享同一个水位 `base`。每人先拿 `base`，再按名字顺序给其中 `R % k` 位每人多发一个单位。

这个做法只需要一次排序和一次线性扫描。它不受数值大小影响，全程使用精确的整数运算，只有一个循环和一个比较。在面试中，这是三种做法里最容易写对的一种。

<div class="table-scroll" role="region" aria-label="做法对比" tabindex="0">

| 做法 | 时间 | 薄弱点 |
| --- | --- | --- |
| 逐轮模拟 | `O(N²)` | 反复扫描，还要维护参与分配的集合 |
| 每次发一个单位 | `O(totalBonus · N)` | 预算有多大就要跑多久 |
| 二分查找水位 | `O(N log C + N log N)` | 二分边界，以及所有人都封顶的情况 |
| 排序加单遍扫描 | `O(N log N)` | 比较必须写成 `cap <= base` |

</div>

二分查找一行包含了为分配余数而做的按名字排序。扫描为什么和水位的定义给出同样的答案？靠的是下面三点。

1. **平均份额不会下降。** 如果 `cap <= floor(R / k)`，付掉这份上限之后，新的份额 `floor((R - cap) / (k - 1))` 不小于原来的份额，因为这位员工拿走的不超过平均份额。
2. **被封顶的员工确实应当封顶。** 最终水位不低于扫描中出现过的每个份额，所以不低于这位员工的上限。按水位定义，他拿到 `min(cap, x)`，也就是他的上限。
3. **停止的位置就是水位。** 扫描停止时，剩下 `k` 位员工的上限都大于 `base`，所以水位取 `base` 的花费是 `k · base <= R`，水位取 `base + 1` 的花费是 `k · (base + 1) > R`。水位恰好是 `base`，剩余的钱是 `R % k`。

如果扫描把所有人都封顶了，说明剩下的钱超过了上限能容纳的总量。按规则，这部分钱不再分配。

## cap == base 陷阱

扫描中的比较必须是 `cap <= base`，不能写成 `cap < base`。设 `totalBonus = 551`，D 的上限是 275，E 的上限是 600。此时 `base = 551 / 2 = 275`，余数是 1。

- 用 `cap <= base` 时，因为 275 不超过 275，D 封顶拿 275。只剩 E 一人，拿 `276 / 1 = 276`。结果是 `D = 275, E = 276`。
- 用 `cap < base` 时，275 不小于 275，D 仍算未封顶。两人各拿 275，余数 1 按名字先给 D。D 最终拿到 276，比上限多一个单位。

上限正好等于当前份额的员工已经拿满了，绝不能再多拿一个单位。非严格比较恰好会把这些人剔除，所以扫描结束后留下的每位员工都满足 `cap > base`，对整数来说就是 `cap >= base + 1`。余数小于 `k`，留下的员工中任意一部分人都还能再拿一个单位，所以挑名字最靠前的 `R % k` 个人不会让任何人超过上限。

<figure>
  <a href="/images/coding/bonus-distribution-with-caps/sweep-steps-zh.svg" title="查看原图"><img src="/images/coding/bonus-distribution-with-caps/sweep-steps-zh.svg" width="640" height="860" loading="lazy" decoding="async" alt="表格展示奖金 1001 时的扫描过程。第 1 步：R 为 1001，k 为 5，base 为 200，A 的上限 100 不超过 200，A 封顶。第 2 步：R 为 901，k 为 4，base 为 225，B 封顶拿 150。第 3 步：R 为 751，k 为 3，base 为 250，C 封顶拿 200。第 4 步：R 为 551，k 为 2，base 为 275，D 的上限 500 大于 275，扫描停止。最终 D 拿 276，E 拿 275。下方面板对比奖金 551、D 上限 275、E 上限 600 时的两种判断。判断 cap 小于等于 base 时 D 封顶拿 275，E 拿 276，结果正确。判断 cap 小于 base 时 D 仍算未封顶，拿到 276，超过上限。" /></a>
  <figcaption>图 2. 扫描依次让 A、B、C 封顶，在 D 处停下。下方面板说明封顶判断为什么必须包含等号：严格小于的判断会让 D 比上限多拿一个单位。</figcaption>
</figure>

## 固定数字与通用解法

如果面试官给的是固定的小规模输入，比如正好五位员工、奖金 1000 或 1001、以整美元计，你可以在写代码之前先手算出这一题：

- 从直接平均开始，`1001 / 5 = 200`，把上限低于它的人封顶，再给剩下的人重新算平均值。三轮就能算到 275。
- 猜一个水位再验证。`f(275) = 1000`，`f(276) = 1002`，一下子就把 1001 夹在中间。
- 上限只有几百的话，甚至可以把 0 到最大上限的每个水位都试一遍。代价约为 `N · C` 次运算，对这一题微不足道。

这些捷径适合在面试中口头验算答案，但解法本身不应该依赖它们。下面的代码把预算、任意数量的员工（名字和上限任意）以及名字的排序方式都作为输入，不包含任何示例数字。金额表示最小单位的个数，所以同一份代码可以用于美元、美分或积分。

## 边界情况与特殊输入

下面大多数情况都是应该向面试官确认的问题，而不是题目的缺陷。先说明你默认实现哪种处理，再说明如果答案不同，代码要怎么改。

**Case A：预算超过所有上限之和。** 规则规定任何人都不能超过上限，所以默认做法是每人拿满上限，剩下的钱不分配。原题这组员工在预算为 10000 时，所有人都封顶，剩余 8450。解法返回每人的金额，由调用方计算或上报未分配的余额。**Case B：** 如果业务要求必须把预算全部发完，那么在这些上限下输入无解。可以抛出校验错误，或者问清楚剩余的钱是滚入下一周期，还是进入一个没有上限的奖金池。

**上限等于当前份额且余数不为零。** 这就是上面讲的陷阱。非严格比较 `cap <= base` 能正确处理它，下面的测试 3 专门检查这一点。

**零、负数和上限为零的输入。** 预算为 0 时每人拿 0。负的预算或负的上限作为金额没有意义，默认直接抛出异常拒绝。如果面试官更希望容错，也可以把负的上限当作 0。上限为 0 的员工在第一轮就会封顶，因为 0 不超过任何份额，所以他永远分不到余数。

**空列表或只有一位员工。** 空列表返回空结果，整笔预算都不分配。只有一位员工时，他拿 `min(cap, totalBonus)`。

**名字的大小写与重名。** 默认顺序是区分大小写的字典序（按字符编码比较），所以 `"Zoe"` 排在 `"adam"` 前面，因为 ASCII 中的大写字母排在小写字母之前。如果面试官的意思是不区分大小写的字母顺序，在 Java 中传入不区分大小写的比较器，在 Python 中传入 `str.lower` 之类的 key 即可。名字也可能重复。只用名字作为键的 map 会悄悄把两个叫 Sam 的人合并，所以解法返回一个与输入列表位置对齐的数组，名字相同时按输入位置决定先后。如果调用方需要 map，应该要求提供唯一的员工 ID。Java 的 `String.compareTo` 比较 UTF-16 码元，而 Python 比较码点。对于只含基本多文种平面（BMP）字符的名字，两者顺序一致，日常的名字都在这个范围内。

**极大金额与非整数金额。** Java 的 `int` 超过约 21 亿就会溢出，所以金额和上限都用 `long`。扫描只在上限不超过剩余金额时才减去它，输出总额也不会超过预算，所以任何求和都不会让 `long` 溢出。Python 的整数没有固定上限。对于带美分的金额，先换算成最小单位，比如 10.01 美元换成 1001 美分。算法依旧精确，余数会以一美分为单位分出去。不要用浮点数表示金额，舍入误差会同时破坏上限约束和总额。

## Java 解法

保存为 `BonusDistributor.java`，用 Java 17 或更高版本运行 `javac BonusDistributor.java && java BonusDistributor`。这个类有两个核心方法：`distribute` 计算金额，`describe` 把金额连同未分配余额一起格式化输出。构造函数只负责选择名字的排序方式。`distribute` 返回一个与输入列表对齐的 `long[]`，所以输出保持输入顺序，重名的员工也各自独立。

```java
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.StringJoiner;

public class BonusDistributor {
    public record Employee(String name, long cap) {}

    private final Comparator<String> nameOrder;

    public BonusDistributor() {
        this(Comparator.naturalOrder());
    }

    public BonusDistributor(Comparator<String> nameOrder) {
        this.nameOrder = nameOrder;
    }

    // Returns one amount per employee, aligned with the input list order.
    public long[] distribute(long totalBonus, List<Employee> employees) {
        // Step 1: Validate input and sort employee indexes by cap ascending.
        if (totalBonus < 0) {
            throw new IllegalArgumentException("totalBonus must be non-negative");
        }
        int n = employees.size();
        Integer[] byCap = new Integer[n];
        for (int i = 0; i < n; i++) {
            Employee employee = employees.get(i);
            if (employee.name() == null || employee.cap() < 0) {
                throw new IllegalArgumentException("invalid employee at index " + i);
            }
            byCap[i] = i;
        }
        Arrays.sort(byCap, Comparator.comparingLong(i -> employees.get(i).cap()));

        // Step 2: Sweep and cap employees whose cap cannot exceed the fair share.
        // Using cap <= base (not cap < base) guarantees every survivor has cap >= base + 1.
        long[] amounts = new long[n];
        long remaining = totalBonus;
        int next = 0;
        while (next < n) {
            long base = remaining / (n - next);
            long cap = employees.get(byCap[next]).cap();
            if (cap > base) {
                break;
            }
            amounts[byCap[next]] = cap;
            remaining -= cap;
            next++;
        }
        if (next == n) {
            return amounts; // Everyone is capped; any leftover stays unallocated.
        }

        // Step 3: Distribute the base share and the remainder in name order.
        int active = n - next;
        long base = remaining / active;
        long extra = remaining % active;
        Integer[] uncapped = Arrays.copyOfRange(byCap, next, n);
        Arrays.sort(uncapped, Comparator
                .comparing((Integer i) -> employees.get(i).name(), nameOrder)
                .thenComparingInt(i -> i));
        for (int rank = 0; rank < active; rank++) {
            amounts[uncapped[rank]] = base + (rank < extra ? 1 : 0);
        }
        return amounts;
    }

    // Formats amounts in input order and reports money that no cap could absorb.
    public String describe(long totalBonus, List<Employee> employees, long[] amounts) {
        StringJoiner pairs = new StringJoiner(", ", "[", "]");
        long given = 0;
        for (int i = 0; i < employees.size(); i++) {
            pairs.add(employees.get(i).name() + "=" + amounts[i]);
            given += amounts[i];
        }
        return pairs + " unallocated=" + (totalBonus - given);
    }

    public static void main(String[] args) {
        BonusDistributor distributor = new BonusDistributor();
        List<Employee> team = List.of(new Employee("A", 100), new Employee("B", 150),
                new Employee("C", 200), new Employee("D", 500), new Employee("E", 600));

        // Test 1: Source example 1. A, B, and C cap out; D and E split 550 evenly.
        long[] amounts = distributor.distribute(1000, team);
        System.out.println("Test 1: " + distributor.describe(1000, team, amounts));

        // Test 2: Source example 2. The odd dollar goes to D, which sorts before E.
        amounts = distributor.distribute(1001, team);
        System.out.println("Test 2: " + distributor.describe(1001, team, amounts));

        // Test 3: cap == base trap. D's cap equals 551 / 2, so D must not get the +1.
        List<Employee> trap = List.of(new Employee("D", 275), new Employee("E", 600));
        amounts = distributor.distribute(551, trap);
        System.out.println("Test 3: " + distributor.describe(551, trap, amounts));

        // Test 4: Budget above the sum of caps. Everyone gets the cap; 8450 stays unallocated.
        amounts = distributor.distribute(10_000, team);
        System.out.println("Test 4: " + distributor.describe(10_000, team, amounts));

        // Test 5: A zero cap gets nothing; the remainder of 2 goes to Amy and Bob by name.
        List<Employee> small = List.of(new Employee("Cal", 10), new Employee("Zed", 0),
                new Employee("Bob", 10), new Employee("Amy", 10));
        amounts = distributor.distribute(5, small);
        System.out.println("Test 5: " + distributor.describe(5, small, amounts));

        // Test 6: Zero bonus, an empty team, and a single employee below the budget.
        List<Employee> solo = List.of(new Employee("Solo", 50));
        System.out.println("Test 6a: " + distributor.describe(0, team, distributor.distribute(0, team)));
        System.out.println("Test 6b: " + distributor.describe(500, List.of(),
                distributor.distribute(500, List.of())));
        System.out.println("Test 6c: " + distributor.describe(70, solo, distributor.distribute(70, solo)));

        // Test 7: Cascading caps. B (160) is above the first share of 150 but below
        // the raised share of 183 after A caps, so B caps in the second round.
        List<Employee> cascade = List.of(new Employee("A", 50), new Employee("B", 160),
                new Employee("C", 300), new Employee("D", 300));
        amounts = distributor.distribute(600, cascade);
        System.out.println("Test 7: " + distributor.describe(600, cascade, amounts));

        // Test 8: Name order is case-sensitive by default ("Zoe" < "adam"), and a
        // case-insensitive comparator flips it. Duplicate names tie-break by input index.
        List<Employee> names = List.of(new Employee("adam", 5), new Employee("Zoe", 5),
                new Employee("Sam", 5), new Employee("Sam", 5));
        amounts = distributor.distribute(11, names);
        System.out.println("Test 8a: " + distributor.describe(11, names, amounts));
        BonusDistributor caseInsensitive = new BonusDistributor(String.CASE_INSENSITIVE_ORDER);
        amounts = caseInsensitive.distribute(11, names);
        System.out.println("Test 8b: " + caseInsensitive.describe(11, names, amounts));

        // Test 9: Amounts beyond the 32-bit int range stay exact with long arithmetic.
        List<Employee> large = List.of(new Employee("X", 2_000_000_000_000L),
                new Employee("Y", 5_000_000_000_000L));
        amounts = distributor.distribute(6_000_000_000_001L, large);
        System.out.println("Test 9: " + distributor.describe(6_000_000_000_001L, large, amounts));

        // Test 10: A negative cap is rejected instead of producing a negative payout.
        try {
            distributor.distribute(100, List.of(new Employee("Bad", -1)));
        } catch (IllegalArgumentException error) {
            System.out.println("Test 10: error: " + error.getMessage());
        }
    }
}
```

## Python 解法

保存为 `bonus_distributor.py`，用 Python 3.10 或更高版本运行 `python3 bonus_distributor.py`。它与 Java 版本一一对应：同样的两个核心方法、同样的校验和同样的输出格式。Python 的 `sorted` 是稳定排序，`(name key, index)` 作为排序键让平局的处理一目了然。

```python
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Employee:
    name: str
    cap: int


class BonusDistributor:
    def __init__(self, name_key: Callable[[str], object] | None = None) -> None:
        self.name_key = name_key if name_key is not None else (lambda name: name)

    def distribute(self, total_bonus: int, employees: Sequence[Employee]) -> list[int]:
        """Return one amount per employee, aligned with the input order."""
        # Step 1: Validate input and sort employee indexes by cap ascending.
        if total_bonus < 0:
            raise ValueError("totalBonus must be non-negative")
        for i, employee in enumerate(employees):
            if employee.name is None or employee.cap < 0:
                raise ValueError(f"invalid employee at index {i}")
        n = len(employees)
        by_cap = sorted(range(n), key=lambda i: employees[i].cap)

        # Step 2: Sweep and cap employees whose cap cannot exceed the fair share.
        # Using cap <= base (not cap < base) guarantees every survivor has cap >= base + 1.
        amounts = [0] * n
        remaining = total_bonus
        next_index = 0
        while next_index < n:
            base = remaining // (n - next_index)
            cap = employees[by_cap[next_index]].cap
            if cap > base:
                break
            amounts[by_cap[next_index]] = cap
            remaining -= cap
            next_index += 1
        if next_index == n:
            return amounts  # Everyone is capped; any leftover stays unallocated.

        # Step 3: Distribute the base share and the remainder in name order.
        active = n - next_index
        base, extra = divmod(remaining, active)
        uncapped = sorted(by_cap[next_index:],
                          key=lambda i: (self.name_key(employees[i].name), i))
        for rank, i in enumerate(uncapped):
            amounts[i] = base + (1 if rank < extra else 0)
        return amounts

    def describe(self, total_bonus: int, employees: Sequence[Employee],
                 amounts: Sequence[int]) -> str:
        """Format amounts in input order and report money that no cap could absorb."""
        pairs = ", ".join(f"{e.name}={amount}" for e, amount in zip(employees, amounts))
        return f"[{pairs}] unallocated={total_bonus - sum(amounts)}"


if __name__ == "__main__":
    distributor = BonusDistributor()
    team = [Employee("A", 100), Employee("B", 150), Employee("C", 200),
            Employee("D", 500), Employee("E", 600)]

    # Test 1: Source example 1. A, B, and C cap out; D and E split 550 evenly.
    amounts = distributor.distribute(1000, team)
    print("Test 1: " + distributor.describe(1000, team, amounts))

    # Test 2: Source example 2. The odd dollar goes to D, which sorts before E.
    amounts = distributor.distribute(1001, team)
    print("Test 2: " + distributor.describe(1001, team, amounts))

    # Test 3: cap == base trap. D's cap equals 551 // 2, so D must not get the +1.
    trap = [Employee("D", 275), Employee("E", 600)]
    amounts = distributor.distribute(551, trap)
    print("Test 3: " + distributor.describe(551, trap, amounts))

    # Test 4: Budget above the sum of caps. Everyone gets the cap; 8450 stays unallocated.
    amounts = distributor.distribute(10_000, team)
    print("Test 4: " + distributor.describe(10_000, team, amounts))

    # Test 5: A zero cap gets nothing; the remainder of 2 goes to Amy and Bob by name.
    small = [Employee("Cal", 10), Employee("Zed", 0), Employee("Bob", 10), Employee("Amy", 10)]
    amounts = distributor.distribute(5, small)
    print("Test 5: " + distributor.describe(5, small, amounts))

    # Test 6: Zero bonus, an empty team, and a single employee below the budget.
    solo = [Employee("Solo", 50)]
    print("Test 6a: " + distributor.describe(0, team, distributor.distribute(0, team)))
    print("Test 6b: " + distributor.describe(500, [], distributor.distribute(500, [])))
    print("Test 6c: " + distributor.describe(70, solo, distributor.distribute(70, solo)))

    # Test 7: Cascading caps. B (160) is above the first share of 150 but below
    # the raised share of 183 after A caps, so B caps in the second round.
    cascade = [Employee("A", 50), Employee("B", 160), Employee("C", 300), Employee("D", 300)]
    amounts = distributor.distribute(600, cascade)
    print("Test 7: " + distributor.describe(600, cascade, amounts))

    # Test 8: Name order is case-sensitive by default ("Zoe" < "adam"), and a
    # case-insensitive key flips it. Duplicate names tie-break by input index.
    names = [Employee("adam", 5), Employee("Zoe", 5), Employee("Sam", 5), Employee("Sam", 5)]
    amounts = distributor.distribute(11, names)
    print("Test 8a: " + distributor.describe(11, names, amounts))
    case_insensitive = BonusDistributor(str.lower)
    amounts = case_insensitive.distribute(11, names)
    print("Test 8b: " + case_insensitive.describe(11, names, amounts))

    # Test 9: Amounts beyond the 32-bit int range stay exact (Python ints are unbounded).
    large = [Employee("X", 2_000_000_000_000), Employee("Y", 5_000_000_000_000)]
    amounts = distributor.distribute(6_000_000_000_001, large)
    print("Test 9: " + distributor.describe(6_000_000_000_001, large, amounts))

    # Test 10: A negative cap is rejected instead of producing a negative payout.
    try:
        distributor.distribute(100, [Employee("Bad", -1)])
    except ValueError as error:
        print(f"Test 10: error: {error}")
```

## 验证输出

两个程序都实际编译运行过，输出完全一致：

```text
Test 1: [A=100, B=150, C=200, D=275, E=275] unallocated=0
Test 2: [A=100, B=150, C=200, D=276, E=275] unallocated=0
Test 3: [D=275, E=276] unallocated=0
Test 4: [A=100, B=150, C=200, D=500, E=600] unallocated=8450
Test 5: [Cal=1, Zed=0, Bob=2, Amy=2] unallocated=0
Test 6a: [A=0, B=0, C=0, D=0, E=0] unallocated=0
Test 6b: [] unallocated=500
Test 6c: [Solo=50] unallocated=20
Test 7: [A=50, B=160, C=195, D=195] unallocated=0
Test 8a: [adam=2, Zoe=3, Sam=3, Sam=3] unallocated=0
Test 8b: [adam=3, Zoe=2, Sam=3, Sam=3] unallocated=0
Test 9: [X=2000000000000, Y=4000000000001] unallocated=0
Test 10: error: invalid employee at index 0
```

测试 1 和 2 与原题示例一致。测试 3 展示 cap == base 陷阱下 D 正好拿到自己的上限。测试 4 让所有人封顶，并报告 8450 未分配。测试 5 说明上限为 0 的员工被跳过，余数 2 发给 Amy 和 Bob，而输出仍保持输入顺序。测试 7 中 B 在第二轮封顶：B 的上限 160 高于第一轮的份额 150，但低于 A 封顶之后的份额 183。测试 8 把余数 3 发给排在前三的名字。区分大小写时是 Sam、Sam 和 Zoe，不区分大小写时是 adam、Sam 和 Sam。

## 时间与空间复杂度

设 `N` 为员工人数，`L` 为名字的平均长度。比较两个名字最多花 `O(L)`。

**时间。**

- 校验扫描一遍，`O(N)`。
- 按上限对下标排序，比较的是整数，`O(N log N)`。
- 扫描每次迭代要么让一位员工封顶，要么停止，所以最多 `N` 次常数时间的迭代，`O(N)`。
- 对 `M <= N` 位未封顶员工按名字排序，花费 `O(M log M · L)`，最多 `O(N log N · L)`。
- 写入金额是 `O(N)`，`describe` 生成的字符串长度为 `O(N · L)` 加上数字位数。

总计 `O(N log N · L)`。按面试中通常的假设，名字长度有界，就是 `O(N log N)`。两次排序主导了线性扫描的开销。

**空间。** 下标数组、未封顶员工的副本和金额数组各自最多 `N` 项。Java 的对象排序和 Python 的 `sorted` 可能使用最多 `O(N)` 的临时空间。因此不计输入的额外空间是 `O(N)`。打印时，格式化后的输出字符串另占 `O(N · L)`。

按上限排序是判断谁先封顶最简单的办法。余数为 0 时可以跳过按名字排序；余数较小时，可以用堆或选择算法找出名字最靠前的 `R % k` 个人，而不必把所有人排序。基于选择的方法还能在期望线性时间内求出水位，但写起来难得多，对常见的团队规模也省不了多少时间。
