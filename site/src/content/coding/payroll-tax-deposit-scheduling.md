---
title: "Payroll Tax Deposit Scheduling"
description: "Turn payrolls into IRS deposits: compute each due date under the monthly or semiweekly rule, merge amounts by due date, and handle edge cases in Java and Python."
date: 2026-12-24
difficulty: easy
patterns: [hash-map, aggregation, date-arithmetic]
languages: [java, python]
tags: [hash-table, aggregation, dates, interview]
socialCover:
  src: /images/coding/payroll-tax-deposit-scheduling/semiweekly-timeline-en.svg
  crop: [0.02, 0.17, 0.96, 0.72]
draft: false
---

Every time a company runs payroll, it withholds federal income tax from employees and must later deposit that money with the IRS. The tax vocabulary makes this question sound harder than it is. Underneath, it asks for two things: a date rule applied to each payroll, and a sum grouped by the resulting date. Most mistakes come from one word in the rules, "following".

## Problem statement

Implement a library that schedules a company's federal withholding tax deposits. The input has two parts:

- a deposit schedule, either `MONTHLY` or `SEMIWEEKLY`
- a list of payrolls, each with a pay date and a federal withholding amount

Return the deposits the company owes to the IRS. Each deposit has a due date and an amount. Payrolls with the same due date must be combined into one deposit.

**Monthly schedule.** Taxes for all payrolls paid during a calendar month are due by the 15th day of the following month. A payroll of 100 on February 3 and one of 300 on February 20 become a single deposit of 400 due March 15. A payroll of 50 on March 5 is due April 15.

<figure>
  <a href="/images/coding/payroll-tax-deposit-scheduling/monthly-rule-en.svg" title="View full size"><img src="/images/coding/payroll-tax-deposit-scheduling/monthly-rule-en.svg" width="640" height="560" loading="lazy" decoding="async" alt="Three rows map a pay month to a deposit. February 2026, with 100 on February 3 and 300 on February 20, maps to 400 due 2026-03-15. March 2026, with 50 on March 5, maps to 50 due 2026-04-15. December 2026, with any payday, maps to 2027-01-15 because the year rolls over." /></a>
  <figcaption>Figure 1. Under the monthly schedule, only the year and month of the pay date matter. December moves into January of the next year.</figcaption>
</figure>

**Semiweekly schedule.** The weekday of the pay date decides the due date:

- Wednesday, Thursday, or Friday: due by the following Wednesday.
- Saturday, Sunday, Monday, or Tuesday: due by the following Friday.

"Following" means strictly after the pay date. A Wednesday payday is due on the next Wednesday, seven days later, and not on the payday itself. January 1, 2026 is a Thursday, so these four payrolls can be checked by hand:

<div class="table-scroll" role="region" aria-label="Semiweekly example" tabindex="0">

| Pay date | Weekday | Tax | Due date |
| --- | --- | --- | --- |
| 2026-01-06 | Tuesday | 100 | 2026-01-09, Friday |
| 2026-01-07 | Wednesday | 200 | 2026-01-14, Wednesday |
| 2026-01-09 | Friday | 300 | 2026-01-14, Wednesday |
| 2026-01-12 | Monday | 150 | 2026-01-16, Friday |

</div>

The second and third payrolls share a due date, so the answer has three deposits: 100 on 2026-01-09, 500 on 2026-01-14, and 150 on 2026-01-16.

<figure>
  <a href="/images/coding/payroll-tax-deposit-scheduling/semiweekly-timeline-en.svg" title="View full size"><img src="/images/coding/payroll-tax-deposit-scheduling/semiweekly-timeline-en.svg" width="640" height="670" loading="lazy" decoding="async" alt="Two calendar strips cover Tuesday January 6 to Friday January 16, 2026. Arrows run from paydays on the top strip to due dates on the bottom strip. The 100 paid on Tuesday January 6 goes to Friday January 9. The 200 paid on Wednesday January 7 and the 300 paid on Friday January 9 both go to Wednesday January 14 and total 500. The 150 paid on Monday January 12 goes to Friday January 16. Two boxes state the rules: Wednesday to Friday paydays are due the following Wednesday, 5 to 7 days later, and Saturday to Tuesday paydays are due the following Friday, 3 to 6 days later." /></a>
  <figcaption>Figure 2. Each payday points to its due date. Two arrows land on January 14, so their amounts are added together.</figcaption>
</figure>

## The key idea: date first, then group

The solution has two steps:

1. Compute the due date of each payroll from the schedule and the pay date.
2. Add the payroll's tax to a running total for that due date.

Returning one row per payroll would skip the second step. In the semiweekly example it would list January 14 twice, once with 200 and once with 300. The company owes one deposit of 500 that day, and code that reads the first matching row would underpay. A map from due date to total makes the merge automatic.

The due date itself is the right grouping key. It is tempting to group by calendar week for the semiweekly schedule, but that splits one deposit in two. Saturday, January 10 and Monday, January 12 fall in different Monday-to-Sunday weeks, and both are due on Friday, January 16.

## Computing the due date

**Monthly.** Take the year and month of the pay date, move forward one month, and use day 15. Work with the month instead of adding 30 days, because 30 days after January 31 is already in March. In Java, `YearMonth.plusMonths(1)` moves December 2026 to January 2027 without a special case. Python's standard library has no month type, so the code uses `year + month // 12` and `month % 12 + 1`. For month 12, the first adds one year and the second gives January. For every other month, the year stays the same.

**Semiweekly.** Pick the target weekday from the two groups, then move to the next one strictly after the pay date. Java has two similar adjusters, and only one is right here:

- `TemporalAdjusters.next(day)` always moves forward by 1 to 7 days.
- `TemporalAdjusters.nextOrSame(day)` may return the pay date itself.

In Python, with Monday as 0, the strict offset is `(target - weekday - 1) % 7 + 1`. The remainder is between 0 and 6, so the offset is between 1 and 7. The more common formula `(target - weekday) % 7` gives 0 when the weekdays match, which is the same-day mistake.

The complete table is short enough to verify aloud:

<div class="table-scroll" role="region" aria-label="Offsets for every payday" tabindex="0">

| Payday | Target | Days later |
| --- | --- | --- |
| Wednesday | Wednesday | 7 |
| Thursday | Wednesday | 6 |
| Friday | Wednesday | 5 |
| Saturday | Friday | 6 |
| Sunday | Friday | 5 |
| Monday | Friday | 4 |
| Tuesday | Friday | 3 |

</div>

Wednesday is the only payday that is also its own target, so it is the only row where the strict and same-day versions disagree. A Friday payday belongs to the first group. Its due date is the next Wednesday, five days later, and not a Friday. That makes a Wednesday payday the most valuable test in the suite.

## Ordered map or sort at the end

The prompt does not fix an output order, but a deposit list is easiest to read and test in date order. Two approaches work, with `n` payrolls and `k` distinct due dates:

- **Ordered map.** Java's `TreeMap` keeps keys sorted during insertion. Each update costs `O(log k)`, so the total is `O(n log k)`.
- **Hash map, then sort.** Each update costs `O(1)` on average, and the `k` totals are sorted once at the end, for `O(n + k log k)`.

The code uses the second approach in both languages. Many payrolls usually share a due date, so `k` is often much smaller than `n` and the single sort is cheap. Python's standard library also has no sorted map, so this choice keeps the two programs parallel. In Java, `TreeMap` is an equally good answer and saves the explicit sort.

## Fixed numbers versus a generic solution

If the interviewer supplies only the few payrolls above, you can solve them by hand. Write the weekday next to each date, mark the two groups, draw an arrow to the next Wednesday or Friday, and add the amounts that land on the same day. That is a good way to confirm the meaning of "following" before you write code.

The program should not depend on those values. It takes any schedule and any number of payrolls, in any order, with any dates and amounts. The sample dates and amounts appear only in the tests.

Three values do stay in the solver: the 15th, the two target weekdays, and the set of weekdays due on Wednesday. They are deposit rules stated in the problem, not features of the sample. The code gives the due day and the weekday set names, so a rule change has one obvious place to go.

## Edge cases and unusual inputs

The prompt gives two clear rules and leaves some real-world situations open. State the default you will implement, then explain how the code would change under the other reading.

**The due date falls on a weekend or a holiday.** March 15, 2026 is a Sunday, and Friday, December 25, 2026 is a holiday. **Case A (default):** return the calendar date the rule produces, because the prompt does not mention moving it. **Case B:** if the interviewer wants business days, pass in a holiday calendar and move the date forward to the next business day inside `dueDateFor`. March 15 would become Monday, March 16. Doing this before grouping matters, because the map must use the final date as its key.

**A large payroll, such as the $100,000 next-day rule.** **Case A (default):** the prompt lists only two schedules, so the code does not include next-day deposits, the lookback period that assigns a schedule, or penalties. **Case B:** if the interviewer adds a threshold, ask which payrolls count toward it, then emit a separate next-day deposit when the running total reaches it. That rule needs a total across payrolls, so it belongs in the grouping step rather than in the date rule.

**The tax is zero.** **Case A (default):** skip the payroll, since there is nothing to deposit. A month with only zero-tax payrolls produces no row. **Case B:** if the caller wants a record of every period, remove the skip and keep rows with a zero amount.

**The tax is negative.** **Case A (default):** reject it as invalid input. **Case B:** if negative amounts represent corrections, allow signed values and still group them by due date. Then ask what a zero or negative total should mean, because a company cannot make a negative deposit.

**An empty list.** No payrolls means no deposits, so the result is an empty list.

**Several payrolls share a due date.** Their amounts are added, whether they fall on the same day or on different days.

**Month and year boundaries.** The monthly rule sends any December payroll to January 15 of the next year. The semiweekly rule uses plain day arithmetic, so Wednesday, December 30, 2026 is due on January 6, 2027.

**One schedule per call.** A company has one assigned schedule, so a call takes one schedule. To compare the two, call the method twice. Mixing them in one result would combine deposits that follow different rules.

**Dates and money.** A pay date is a calendar date with no time or time zone. If the source system stores timestamps, convert them to the company's local date first. Amounts use `BigDecimal` and `Decimal`, because binary floating point cannot represent most cent values exactly.

## Java solution

Save as `PayrollDepositScheduler.java` and run `javac PayrollDepositScheduler.java && java PayrollDepositScheduler` with Java 17 or later. The solver has two methods. `scheduleDeposits` validates, groups, and sorts. `dueDateFor` holds both date rules. The records and the enum only carry data.

```java
import java.math.BigDecimal;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class PayrollDepositScheduler {
    public enum Schedule { MONTHLY, SEMIWEEKLY }

    public record Payroll(LocalDate payDate, BigDecimal withholding) {}

    public record Deposit(LocalDate dueDate, BigDecimal amount) {
        @Override
        public String toString() {
            return dueDate + "=" + amount.toPlainString();
        }
    }

    // These constants are deposit rules from the problem, not sample data.
    private static final int MONTHLY_DUE_DAY = 15;
    private static final Set<DayOfWeek> PAYDAYS_DUE_WEDNESDAY =
            Set.of(DayOfWeek.WEDNESDAY, DayOfWeek.THURSDAY, DayOfWeek.FRIDAY);

    // Returns one deposit per due date, sorted by due date.
    public List<Deposit> scheduleDeposits(Schedule schedule, List<Payroll> payrolls) {
        // Block 1: Reject a missing schedule or a missing payroll list.
        if (schedule == null || payrolls == null) {
            throw new IllegalArgumentException("schedule and payrolls are required");
        }

        // Block 2: Validate each payroll and add its tax to the total for its due date.
        Map<LocalDate, BigDecimal> totals = new HashMap<>();
        for (int i = 0; i < payrolls.size(); i++) {
            Payroll payroll = payrolls.get(i);
            if (payroll == null || payroll.payDate() == null || payroll.withholding() == null
                    || payroll.withholding().signum() < 0) {
                throw new IllegalArgumentException("invalid payroll at index " + i);
            }
            if (payroll.withholding().signum() == 0) {
                continue; // No tax withheld, so there is nothing to deposit.
            }
            LocalDate dueDate = dueDateFor(schedule, payroll.payDate());
            totals.merge(dueDate, payroll.withholding(), BigDecimal::add);
        }

        // Block 3: Turn the totals into deposits and sort them by due date.
        List<Deposit> deposits = new ArrayList<>();
        totals.forEach((dueDate, amount) -> deposits.add(new Deposit(dueDate, amount)));
        deposits.sort(Comparator.comparing(Deposit::dueDate));
        return deposits;
    }

    private LocalDate dueDateFor(Schedule schedule, LocalDate payDate) {
        // Block 1: Monthly. Take the 15th of the next month; December rolls into January.
        if (schedule == Schedule.MONTHLY) {
            return YearMonth.from(payDate).plusMonths(1).atDay(MONTHLY_DUE_DAY);
        }

        // Block 2: Semiweekly. The payday's weekday group decides the target weekday.
        // next() is strict: a Wednesday payday moves to the Wednesday seven days later.
        DayOfWeek target = PAYDAYS_DUE_WEDNESDAY.contains(payDate.getDayOfWeek())
                ? DayOfWeek.WEDNESDAY : DayOfWeek.FRIDAY;
        return payDate.with(TemporalAdjusters.next(target));
    }

    public static void main(String[] args) {
        PayrollDepositScheduler scheduler = new PayrollDepositScheduler();

        // Test 1: Monthly. Two February payrolls merge into March 15; March is due April 15.
        List<Payroll> monthly = List.of(
                new Payroll(LocalDate.of(2026, 2, 3), new BigDecimal("100.00")),
                new Payroll(LocalDate.of(2026, 2, 20), new BigDecimal("300.00")),
                new Payroll(LocalDate.of(2026, 3, 5), new BigDecimal("50.00")));
        System.out.println("Test 1: " + scheduler.scheduleDeposits(Schedule.MONTHLY, monthly));

        // Test 2: Semiweekly walkthrough. Tuesday, Wednesday, Friday, and Monday paydays.
        List<Payroll> semiweekly = List.of(
                new Payroll(LocalDate.of(2026, 1, 6), new BigDecimal("100.00")),
                new Payroll(LocalDate.of(2026, 1, 7), new BigDecimal("200.00")),
                new Payroll(LocalDate.of(2026, 1, 9), new BigDecimal("300.00")),
                new Payroll(LocalDate.of(2026, 1, 12), new BigDecimal("150.00")));
        System.out.println("Test 2: " + scheduler.scheduleDeposits(Schedule.SEMIWEEKLY, semiweekly));

        // Test 3: A Wednesday payday is due the next Wednesday, never the same day.
        List<Payroll> wednesday = List.of(
                new Payroll(LocalDate.of(2026, 3, 4), new BigDecimal("80.25")));
        System.out.println("Test 3: " + scheduler.scheduleDeposits(Schedule.SEMIWEEKLY, wednesday));

        // Test 4: Saturday and Sunday paydays are both due the next Friday.
        List<Payroll> weekend = List.of(
                new Payroll(LocalDate.of(2026, 3, 7), new BigDecimal("60.00")),
                new Payroll(LocalDate.of(2026, 3, 8), new BigDecimal("40.50")));
        System.out.println("Test 4: " + scheduler.scheduleDeposits(Schedule.SEMIWEEKLY, weekend));

        // Test 5: Year boundary. December 2026 is due in January 2027 under both schedules.
        List<Payroll> december = List.of(
                new Payroll(LocalDate.of(2026, 12, 30), new BigDecimal("500.00")));
        System.out.println("Test 5a: " + scheduler.scheduleDeposits(Schedule.MONTHLY, december));
        System.out.println("Test 5b: " + scheduler.scheduleDeposits(Schedule.SEMIWEEKLY, december));

        // Test 6: No payrolls means no deposits.
        System.out.println("Test 6: " + scheduler.scheduleDeposits(Schedule.MONTHLY, List.of()));

        // Test 7: Zero tax, Case A. April creates no row, and May keeps only its real tax.
        List<Payroll> withZeros = List.of(
                new Payroll(LocalDate.of(2026, 4, 10), new BigDecimal("0.00")),
                new Payroll(LocalDate.of(2026, 5, 8), new BigDecimal("75.50")),
                new Payroll(LocalDate.of(2026, 5, 22), new BigDecimal("0.00")));
        System.out.println("Test 7: " + scheduler.scheduleDeposits(Schedule.MONTHLY, withZeros));

        // Test 8: Unsorted input. January 9 and January 7 share a due date, and output is sorted.
        List<Payroll> unsorted = List.of(
                new Payroll(LocalDate.of(2026, 1, 12), new BigDecimal("150.00")),
                new Payroll(LocalDate.of(2026, 1, 9), new BigDecimal("300.00")),
                new Payroll(LocalDate.of(2026, 1, 7), new BigDecimal("200.00")));
        System.out.println("Test 8: " + scheduler.scheduleDeposits(Schedule.SEMIWEEKLY, unsorted));

        // Test 9: Decimal arithmetic stays exact, so 0.10 plus 0.20 is 0.30.
        List<Payroll> cents = List.of(
                new Payroll(LocalDate.of(2026, 6, 1), new BigDecimal("0.10")),
                new Payroll(LocalDate.of(2026, 6, 2), new BigDecimal("0.20")));
        System.out.println("Test 9: " + scheduler.scheduleDeposits(Schedule.MONTHLY, cents));

        // Test 10: Negative tax, Case A. The payroll is rejected as invalid input.
        List<Payroll> negative = List.of(
                new Payroll(LocalDate.of(2026, 6, 1), new BigDecimal("-25.00")));
        try {
            scheduler.scheduleDeposits(Schedule.MONTHLY, negative);
        } catch (IllegalArgumentException error) {
            System.out.println("Test 10: error: " + error.getMessage());
        }
    }
}
```

## Python solution

Save as `payroll_deposit_scheduler.py` and run `python3 payroll_deposit_scheduler.py` with Python 3.10 or later. It has the same two methods, the same tests, and the same output format. The weekday constants come from the standard `calendar` module and match `date.weekday()`, where Monday is 0.

```python
from calendar import FRIDAY, THURSDAY, WEDNESDAY
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum


class Schedule(Enum):
    MONTHLY = "monthly"
    SEMIWEEKLY = "semiweekly"


@dataclass(frozen=True)
class Payroll:
    pay_date: date
    withholding: Decimal


@dataclass(frozen=True)
class Deposit:
    due_date: date
    amount: Decimal

    def __repr__(self) -> str:
        return f"{self.due_date}={self.amount:f}"


class PayrollDepositScheduler:
    # These constants are deposit rules from the problem, not sample data.
    MONTHLY_DUE_DAY = 15
    PAYDAYS_DUE_WEDNESDAY = frozenset({WEDNESDAY, THURSDAY, FRIDAY})

    def schedule_deposits(self, schedule: Schedule, payrolls: Sequence[Payroll]) -> list[Deposit]:
        """Return one deposit per due date, sorted by due date."""
        # Block 1: Reject a missing schedule or a missing payroll list.
        if not isinstance(schedule, Schedule) or payrolls is None:
            raise ValueError("schedule and payrolls are required")

        # Block 2: Validate each payroll and add its tax to the total for its due date.
        totals: dict[date, Decimal] = {}
        for i, payroll in enumerate(payrolls):
            if (payroll is None or payroll.pay_date is None or payroll.withholding is None
                    or payroll.withholding < 0):
                raise ValueError(f"invalid payroll at index {i}")
            if payroll.withholding == 0:
                continue  # No tax withheld, so there is nothing to deposit.
            due_date = self._due_date_for(schedule, payroll.pay_date)
            totals[due_date] = totals.get(due_date, Decimal(0)) + payroll.withholding

        # Block 3: Turn the totals into deposits and sort them by due date.
        return [Deposit(due_date, totals[due_date]) for due_date in sorted(totals)]

    def _due_date_for(self, schedule: Schedule, pay_date: date) -> date:
        # Block 1: Monthly. Take the 15th of the next month; December rolls into January.
        if schedule is Schedule.MONTHLY:
            year = pay_date.year + pay_date.month // 12
            return date(year, pay_date.month % 12 + 1, self.MONTHLY_DUE_DAY)

        # Block 2: Semiweekly. The payday's weekday group decides the target weekday.
        # The offset is always 1 to 7: a Wednesday payday moves to the Wednesday seven days later.
        weekday = pay_date.weekday()
        target = WEDNESDAY if weekday in self.PAYDAYS_DUE_WEDNESDAY else FRIDAY
        return pay_date + timedelta(days=(target - weekday - 1) % 7 + 1)


if __name__ == "__main__":
    scheduler = PayrollDepositScheduler()

    # Test 1: Monthly. Two February payrolls merge into March 15; March is due April 15.
    monthly = [Payroll(date(2026, 2, 3), Decimal("100.00")),
               Payroll(date(2026, 2, 20), Decimal("300.00")),
               Payroll(date(2026, 3, 5), Decimal("50.00"))]
    print("Test 1:", scheduler.schedule_deposits(Schedule.MONTHLY, monthly))

    # Test 2: Semiweekly walkthrough. Tuesday, Wednesday, Friday, and Monday paydays.
    semiweekly = [Payroll(date(2026, 1, 6), Decimal("100.00")),
                  Payroll(date(2026, 1, 7), Decimal("200.00")),
                  Payroll(date(2026, 1, 9), Decimal("300.00")),
                  Payroll(date(2026, 1, 12), Decimal("150.00"))]
    print("Test 2:", scheduler.schedule_deposits(Schedule.SEMIWEEKLY, semiweekly))

    # Test 3: A Wednesday payday is due the next Wednesday, never the same day.
    wednesday = [Payroll(date(2026, 3, 4), Decimal("80.25"))]
    print("Test 3:", scheduler.schedule_deposits(Schedule.SEMIWEEKLY, wednesday))

    # Test 4: Saturday and Sunday paydays are both due the next Friday.
    weekend = [Payroll(date(2026, 3, 7), Decimal("60.00")),
               Payroll(date(2026, 3, 8), Decimal("40.50"))]
    print("Test 4:", scheduler.schedule_deposits(Schedule.SEMIWEEKLY, weekend))

    # Test 5: Year boundary. December 2026 is due in January 2027 under both schedules.
    december = [Payroll(date(2026, 12, 30), Decimal("500.00"))]
    print("Test 5a:", scheduler.schedule_deposits(Schedule.MONTHLY, december))
    print("Test 5b:", scheduler.schedule_deposits(Schedule.SEMIWEEKLY, december))

    # Test 6: No payrolls means no deposits.
    print("Test 6:", scheduler.schedule_deposits(Schedule.MONTHLY, []))

    # Test 7: Zero tax, Case A. April creates no row, and May keeps only its real tax.
    with_zeros = [Payroll(date(2026, 4, 10), Decimal("0.00")),
                  Payroll(date(2026, 5, 8), Decimal("75.50")),
                  Payroll(date(2026, 5, 22), Decimal("0.00"))]
    print("Test 7:", scheduler.schedule_deposits(Schedule.MONTHLY, with_zeros))

    # Test 8: Unsorted input. January 9 and January 7 share a due date, and output is sorted.
    unsorted = [Payroll(date(2026, 1, 12), Decimal("150.00")),
                Payroll(date(2026, 1, 9), Decimal("300.00")),
                Payroll(date(2026, 1, 7), Decimal("200.00"))]
    print("Test 8:", scheduler.schedule_deposits(Schedule.SEMIWEEKLY, unsorted))

    # Test 9: Decimal arithmetic stays exact, so 0.10 plus 0.20 is 0.30.
    cents = [Payroll(date(2026, 6, 1), Decimal("0.10")),
             Payroll(date(2026, 6, 2), Decimal("0.20"))]
    print("Test 9:", scheduler.schedule_deposits(Schedule.MONTHLY, cents))

    # Test 10: Negative tax, Case A. The payroll is rejected as invalid input.
    negative = [Payroll(date(2026, 6, 1), Decimal("-25.00"))]
    try:
        scheduler.schedule_deposits(Schedule.MONTHLY, negative)
    except ValueError as error:
        print("Test 10: error:", error)
```

## Verify the output

Both programs were compiled and run, and they print identical output:

```text
Test 1: [2026-03-15=400.00, 2026-04-15=50.00]
Test 2: [2026-01-09=100.00, 2026-01-14=500.00, 2026-01-16=150.00]
Test 3: [2026-03-11=80.25]
Test 4: [2026-03-13=100.50]
Test 5a: [2027-01-15=500.00]
Test 5b: [2027-01-06=500.00]
Test 6: []
Test 7: [2026-06-15=75.50]
Test 8: [2026-01-14=500.00, 2026-01-16=150.00]
Test 9: [2026-07-15=0.30]
Test 10: error: invalid payroll at index 0
```

Tests 1 and 2 match the examples in the problem statement. Test 3 confirms that a Wednesday payday moves a full week. Test 4 merges a Saturday and a Sunday into one Friday deposit. Test 5 crosses the year boundary under both schedules. Test 7 produces no row for April, and Test 8 shows that input order does not affect the result. Tests 7 and 10 follow the Case A choices for zero and negative tax.

## Time and space complexity

Let `n` be the number of payrolls and `k` the number of distinct due dates, with `k <= n`. Amounts are treated as having a bounded number of digits, so one addition is constant time.

**Time.**

- Computing a due date is `O(1)`: a weekday lookup and a small amount of date arithmetic. There is no loop over days.
- Validating a payroll and updating the hash map is `O(1)` on average, so the full pass is `O(n)`.
- Sorting the deposits is `O(k log k)`.

The total is `O(n + k log k)` on average. Every payroll must be read at least once, so the `O(n)` part cannot be avoided. The worst case is one due date per payroll, where `k = n` and the total is `O(n log n)`. With the `TreeMap` version, the bound is `O(n log k)`.

**Space.** The map holds one total per due date, `O(k)`. The returned list is another `O(k)`, and sorting uses at most `O(k)` temporary space. The total is `O(k)`, and it does not grow when more payrolls land on the same due dates.

In practice `k` is small. The monthly schedule creates at most one due date per month, and the semiweekly schedule at most two per week. For one year of payrolls, the sort handles at most 12 monthly dates or a little over 100 semiweekly dates, no matter how many payrolls the company runs.
