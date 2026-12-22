---
title: "Bonus Distribution with Caps"
description: "Split a bonus as evenly as possible under per-employee caps, hand out the indivisible remainder by name, and avoid the cap == base trap in Java and Python."
date: 2026-12-21
difficulty: medium
patterns: [greedy, sorting, water-filling]
languages: [java, python]
tags: [greedy, sorting, fair-allocation, interview]
socialCover:
  src: /images/coding/bonus-distribution-with-caps/water-level-en.svg
  crop: [0, 0.18, 1, 0.74]
draft: false
---

A manager wants to split a bonus pool as evenly as possible, but every employee has a ceiling. Once someone reaches their ceiling, the rest of the money keeps flowing to everyone else. The business story hides a classic allocation pattern called water filling. The difficult part is not the idea. It is the integer remainder, and one comparison that is easy to get wrong by a single character.

## Problem statement

You are given a non-negative integer `totalBonus` and a list of employees. Each employee has a `name` and a non-negative integer `cap`, the most that employee may receive. Distribute the bonus under these rules:

1. Split the money as evenly as possible.
2. No employee may receive more than their `cap`.
3. When some employees reach their caps, split the money that is left evenly among the employees who have not reached their caps.
4. Amounts are whole units, such as dollars. When an even split leaves an indivisible remainder, give one extra unit to each of the remaining employees in lexicographical order of their names until the remainder runs out.

Return the amount each employee receives.

The prompt gives two examples with the same five employees:

<div class="table-scroll" role="region" aria-label="Source examples" tabindex="0">

| Employee | Cap | Result for 1000 | Result for 1001 |
| --- | --- | --- | --- |
| A | 100 | 100 | 100 |
| B | 150 | 150 | 150 |
| C | 200 | 200 | 200 |
| D | 500 | 275 | 276 |
| E | 600 | 275 | 275 |

</div>

With 1000, a plain even split would give everyone 200. A and B cannot take 200, so they stop at 100 and 150, and C takes exactly 200. That uses 450, and the remaining 550 is split between D and E, 275 each. With 1001, the remaining 551 does not divide evenly by 2. D and E each get 275, and the leftover unit goes to D because D comes before E.

## The key idea: one water level

Picture each employee as a bucket whose height is their cap, and pour the bonus in so that the water rises at the same rate in every bucket. Short buckets fill first and stop. The water in the taller buckets keeps rising until the money runs out.

The whole answer can be described by a single integer level `x`:

- Every employee first receives `min(cap, x)`.
- `x` is the largest integer for which `sum(min(cap, x))` does not exceed `totalBonus`.
- The leftover `totalBonus - sum(min(cap, x))` goes out one unit at a time, in name order, to employees whose cap is strictly greater than `x`.

For 1000, `x = 275` pays exactly `100 + 150 + 200 + 275 + 275 = 1000`. For 1001, `x = 275` pays 1000 and `x = 276` would pay 1002, so the level stays at 275 and one unit is left for D.

<figure>
  <a href="/images/coding/bonus-distribution-with-caps/water-level-en.svg" title="View full size"><img src="/images/coding/bonus-distribution-with-caps/water-level-en.svg" width="640" height="660" loading="lazy" decoding="async" alt="Five buckets labeled A to E with caps 100, 150, 200, 500, and 600 share a bonus of 1001. A, B, and C are filled to their caps of 100, 150, and 200. D and E are filled to a dashed water level at 275. A small block marked plus one sits on top of D, which ends at 276. A legend separates capped employees, who get their full cap, from active employees, who get the level plus one unit of remainder in name order." /></a>
  <figcaption>Figure 1. One level describes the whole allocation. Employees with caps at or below the level are filled to their caps. The rest share the level, and the indivisible remainder goes out in name order.</figcaption>
</figure>

The leftover is always smaller than the number of employees above the level. If it were not, raising the level by one unit would still fit in the budget, which contradicts the choice of `x`. That is why each of those employees receives at most one extra unit.

## Three ways to find the level

**Round-by-round simulation.** Compute the average of the money left over the active employees, cap everyone whose cap is at most that average, remove them, and repeat. This is the most literal reading of the prompt. A round can remove a single employee, so rescanning the active set every round costs `O(N²)` in the worst case. The bookkeeping of who is still active also invites mistakes. A worse variant hands out one unit at a time in a loop, which costs time proportional to `totalBonus` and stalls on a large budget.

**Binary search on the level.** The payout `f(x) = sum(min(cap, x))` never decreases as `x` grows. Binary search over `0..max(cap)` for the largest `x` with `f(x) <= totalBonus`. Each probe scans every employee, so the cost is `O(N log C)` for a maximum cap `C`. It is correct, but you must handle the case where even `x = max(cap)` fits, which means everyone is capped and money is left over, and you still need the remainder step afterward.

**Sort and sweep.** Sort employees by cap in ascending order. Keep `R`, the money left, and `k`, the number of employees not yet decided. At each step compute `base = R / k` with integer division and look at the smallest remaining cap:

1. If `cap <= base`, that employee will certainly reach their cap. Pay the cap, subtract it from `R`, and move on.
2. Otherwise, stop. Every remaining employee has a cap greater than `base`, because the list is sorted, so they all share the same level `base`. Give each of them `base`, then give `R % k` of them one extra unit in name order.

This version needs one sort and one linear pass. It never depends on the size of the numbers, uses only exact integer arithmetic, and has a single loop with one comparison. That makes it the easiest of the three to write correctly in an interview.

<div class="table-scroll" role="region" aria-label="Approach comparison" tabindex="0">

| Approach | Time | Weak spot |
| --- | --- | --- |
| Round-by-round simulation | `O(N²)` | Repeated scans and active-set bookkeeping |
| Hand out one unit at a time | `O(totalBonus · N)` | Runs as long as the budget is large |
| Binary search on the level | `O(N log C + N log N)` | Bounds of the search and the all-capped case |
| Sort and sweep | `O(N log N)` | Needs the comparison to be `cap <= base` |

</div>

The binary search row includes the name sort for the remainder. Why does the sweep give the same answer as the level definition? Three facts make it work.

1. **The fair share never drops.** If `cap <= floor(R / k)`, then after paying that cap the new share `floor((R - cap) / (k - 1))` is at least the old one, because the employee took no more than an average share.
2. **A capped employee belongs at their cap.** The final level is at least every share seen so far, so it is at least this employee's cap. Their payout under the level definition, `min(cap, x)`, is their cap.
3. **The stopping point finds the level.** When the sweep stops, all `k` remaining caps exceed `base`, so level `base` costs `k · base <= R` and level `base + 1` would cost `k · (base + 1) > R`. The level is exactly `base` and the leftover is `R % k`.

If the sweep caps everyone, the money left over is more than the caps can absorb. Under the rules, it stays unallocated.

## The cap == base trap

The comparison in the sweep must be `cap <= base`, not `cap < base`. Take `totalBonus = 551` with `D` capped at 275 and `E` capped at 600. Then `base = 551 / 2 = 275` and the remainder is 1.

- With `cap <= base`, D is capped at 275 because 275 is at most 275. E is the only employee left, and gets `276 / 1 = 276`. The result is `D = 275, E = 276`.
- With `cap < base`, D stays active because 275 is not less than 275. Both get 275, and the remainder of 1 goes to D first by name. D ends at 276, one unit above the cap.

An employee whose cap equals the current share is already full and must not receive an extra unit. The non-strict test removes exactly those employees, so every employee left after the sweep satisfies `cap > base`, which for integers means `cap >= base + 1`. Since the remainder is smaller than `k`, any subset of the remaining employees can take one more unit, and choosing the first `R % k` names never breaks a cap.

<figure>
  <a href="/images/coding/bonus-distribution-with-caps/sweep-steps-en.svg" title="View full size"><img src="/images/coding/bonus-distribution-with-caps/sweep-steps-en.svg" width="640" height="860" loading="lazy" decoding="async" alt="A table traces the sweep for a bonus of 1001. Step 1: R 1001, k 5, base 200, A's cap 100 is at most 200, so A is capped. Step 2: R 901, k 4, base 225, B is capped at 150. Step 3: R 751, k 3, base 250, C is capped at 200. Step 4: R 551, k 2, base 275, D's cap 500 is greater than 275, so the sweep stops. The final split gives D 276 and E 275. A lower panel compares two tests for a bonus of 551 with D capped at 275 and E at 600. Testing cap at most base caps D at 275 and gives E 276, which is correct. Testing cap less than base keeps D active and gives D 276, above its cap." /></a>
  <figcaption>Figure 2. The sweep caps A, B, and C, then stops at D. The lower panel shows why the cap test must include equality: a strict test pays D one unit above its cap.</figcaption>
</figure>

## Fixed numbers versus a generic solution

When an interviewer gives fixed small inputs, such as exactly five employees, a budget of 1000 or 1001, and whole dollars, you can solve the instance by hand before writing code:

- Start from the plain average, `1001 / 5 = 200`, cap everyone below it, and recompute the average for the rest. Three short rounds reach 275.
- Guess the level and check it. `f(275) = 1000` and `f(276) = 1002` bracket 1001 immediately.
- With caps no larger than a few hundred, you could even try every level from 0 to the largest cap. That costs about `N · C` operations, which is trivial for this instance.

These shortcuts are useful for checking an answer aloud. The solution itself should not depend on them. The code below takes the budget, any number of employees with any names and caps, and the name order as inputs. It contains none of the sample numbers. Money is a count of the smallest unit, so the same code works for dollars, cents, or reward points.

## Edge cases and unusual inputs

Most of these are questions to ask the interviewer rather than flaws in the prompt. State the default you will implement and how the code would change under the other answer.

**Case A: the budget exceeds the sum of all caps.** The rules say no one may go above their cap, so the default is to pay every employee their full cap and leave the rest unallocated. For the source team with a budget of 10000, everyone is capped and 8450 remains. The solution returns the amounts and lets the caller compute or report the unallocated balance. **Case B:** if the business requires the whole budget to be paid, the input is infeasible under the caps. Throw a validation error, or ask whether the leftover should roll into the next cycle or go to a pool without caps.

**Cap equal to the current share with a nonzero remainder.** This is the trap described above. The non-strict test `cap <= base` handles it, and test 3 below checks it.

**Zero, negative, and zero-cap inputs.** A budget of 0 gives everyone 0. A negative budget or a negative cap has no meaning as money, so the default is to reject it with an exception. If the interviewer prefers, a negative cap could be clamped to 0 instead. An employee with cap 0 is capped in the first round, because 0 is at most any share, and therefore never receives part of the remainder.

**Empty list or a single employee.** An empty list returns an empty result, and the whole budget is unallocated. A single employee receives `min(cap, totalBonus)`.

**Case-sensitive names and duplicate names.** The default order is case-sensitive ordinal order, so `"Zoe"` comes before `"adam"` because uppercase ASCII letters sort before lowercase ones. If the interviewer means alphabetical order regardless of case, pass a case-insensitive comparator in Java or a key such as `str.lower` in Python. Names may also repeat. A map keyed only by name would silently merge two people called Sam, so the solution returns an array aligned with the input list and breaks name ties by input position. If the caller needs a map, ask for a unique employee ID. Java's `String.compareTo` compares UTF-16 code units while Python compares code points. The two orders agree for names made of Basic Multilingual Plane characters, which covers ordinary names.

**Very large amounts and fractional money.** In Java, `int` overflows above about 2.1 billion, so amounts and caps use `long`. The sweep subtracts each cap only when it is at most the money left, and the output total never exceeds the budget, so no sum can overflow `long`. Python integers have no fixed limit. For amounts with cents, convert to the smallest unit first. For example, 10.01 dollars become 1001 cents. The algorithm stays exact, and any remainder is distributed one cent at a time. Avoid floating-point money, because rounding errors would break both the caps and the total.

## Java solution

Save as `BonusDistributor.java` and run `javac BonusDistributor.java && java BonusDistributor` with Java 17 or later. The class has two core methods: `distribute` computes the amounts, and `describe` formats them with the unallocated balance. The constructors only choose the name order. `distribute` returns a `long[]` aligned with the input list, so the output keeps the input order and duplicate names stay separate.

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

## Python solution

Save as `bonus_distributor.py` and run `python3 bonus_distributor.py` with Python 3.10 or later. It mirrors the Java version: the same two core methods, the same validation, and the same output format. Python's `sorted` is stable, and the `(name key, index)` sort key makes ties explicit.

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

## Verify the output

Both programs were compiled and run, and they print identical output:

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

Tests 1 and 2 match the source examples. Test 3 shows the cap == base trap paying D exactly its cap. Test 4 caps everyone and reports 8450 unallocated. Test 5 shows that the zero-cap employee is skipped and the remainder of 2 goes to Amy and Bob, while the output keeps the input order. Test 7 caps B in the second round: B's cap of 160 is above the first share of 150 but below the share of 183 after A is capped. Test 8 hands a remainder of 3 to the first three names. With case-sensitive order those are Sam, Sam, and Zoe, and with case-insensitive order they are adam, Sam, and Sam.

## Time and space complexity

Let `N` be the number of employees and `L` the average name length. Comparing two names costs up to `O(L)`.

**Time.**

- Validation is one pass, `O(N)`.
- Sorting indexes by cap compares integers, `O(N log N)`.
- The sweep caps one employee per iteration or stops, so it runs at most `N` iterations of constant work, `O(N)`.
- Sorting the `M <= N` uncapped employees by name costs `O(M log M · L)`, at most `O(N log N · L)`.
- Writing the amounts is `O(N)`, and `describe` builds a string of length `O(N · L)` plus digits.

The total is `O(N log N · L)`. With names of bounded length, the usual interview assumption, that is `O(N log N)`. Both sorts dominate the linear sweep.

**Space.** The index arrays, the uncapped copy, and the amounts array each hold at most `N` entries. Java's object sort and Python's `sorted` may use up to `O(N)` temporary space. Extra space is therefore `O(N)`, excluding the input. The formatted output string adds `O(N · L)` when you print it.

Sorting by cap is the simplest way to learn who caps first. When the remainder is 0, the name sort can be skipped, and when it is small, a heap or a selection step can find the first `R % k` names without sorting all of them. A selection-based search can also find the level in expected linear time, but it is much harder to write and saves little at typical team sizes.
