---
title: "Payroll 税款存款排期"
description: "把一组 payroll 变成要交给 IRS 的存款：按 monthly 或 semiweekly 规则算出 due date，再按 due date 合并金额，并用 Java 和 Python 处理边界情况。"
lang: zh-CN
draft: false
---

公司每次发薪（payroll）都要从员工工资里预扣联邦所得税，之后再把这笔钱存给 IRS（美国国税局）。税务名词让这道题听起来比实际更难。剥掉这层外壳，题目只要求两件事：对每笔 payroll 套用一条日期规则，再按得到的日期分组求和。大多数错误都出在规则里的一个词上，也就是 following（下一个）。

## 题目

实现一个库，为一家公司安排联邦预扣税（federal withholding tax）的存款。输入有两部分：

- 存款排期 schedule，取值为 `MONTHLY` 或 `SEMIWEEKLY`
- 一组 payroll，每笔包含发薪日（pay date）和联邦预扣税金额

返回这家公司应交给 IRS 的存款（deposit）。每笔存款有到期日（due date）和金额。due date 相同的 payroll 必须合并成一笔存款。

**Monthly 排期。** 一个自然月内所有 payroll 的税款，最晚在下个月 15 日存入。2 月 3 日的 100 和 2 月 20 日的 300 合并成一笔 400，3 月 15 日到期。3 月 5 日的 50 在 4 月 15 日到期。

<figure>
  <a href="/images/coding/payroll-tax-deposit-scheduling/monthly-rule-zh.svg" title="查看原图"><img src="/images/coding/payroll-tax-deposit-scheduling/monthly-rule-zh.svg" width="640" height="560" loading="lazy" decoding="async" alt="三行从发薪月份指向存款。2026 年 2 月有 2 月 3 日的 100 和 2 月 20 日的 300，对应 2026-03-15 到期的 400。2026 年 3 月有 3 月 5 日的 50，对应 2026-04-15 到期的 50。2026 年 12 月的任意发薪日对应 2027-01-15，自动跨到下一年。" /></a>
  <figcaption>图 1. 在 monthly 排期下，只有发薪日的年份和月份起作用。12 月会进入下一年的 1 月。</figcaption>
</figure>

**Semiweekly 排期。** 由发薪日是星期几决定 due date：

- 周三、周四或周五：最晚在下一个周三存入。
- 周六、周日、周一或周二：最晚在下一个周五存入。

“下一个”指严格晚于发薪日。周三发薪，要到七天后的下一个周三才到期，不是发薪当天。2026 年 1 月 1 日是周四，所以下面四笔 payroll 可以直接手算核对：

<div class="table-scroll" role="region" aria-label="Semiweekly 示例" tabindex="0">

| 发薪日 | 星期 | 税额 | Due date |
| --- | --- | --- | --- |
| 2026-01-06 | 周二 | 100 | 2026-01-09，周五 |
| 2026-01-07 | 周三 | 200 | 2026-01-14，周三 |
| 2026-01-09 | 周五 | 300 | 2026-01-14，周三 |
| 2026-01-12 | 周一 | 150 | 2026-01-16，周五 |

</div>

第二笔和第三笔的 due date 相同，所以答案是三笔存款：2026-01-09 存 100，2026-01-14 存 500，2026-01-16 存 150。

<figure>
  <a href="/images/coding/payroll-tax-deposit-scheduling/semiweekly-timeline-zh.svg" title="查看原图"><img src="/images/coding/payroll-tax-deposit-scheduling/semiweekly-timeline-zh.svg" width="640" height="670" loading="lazy" decoding="async" alt="上下两条日历带，覆盖 2026 年 1 月 6 日周二到 1 月 16 日周五。箭头从上方的发薪日指向下方的 due date。1 月 6 日周二的 100 指向 1 月 9 日周五。1 月 7 日周三的 200 和 1 月 9 日周五的 300 都指向 1 月 14 日周三，合计 500。1 月 12 日周一的 150 指向 1 月 16 日周五。下方两个方框写明规则：周三到周五发薪，下一个周三存入，相隔 5 到 7 天；周六到周二发薪，下一个周五存入，相隔 3 到 6 天。" /></a>
  <figcaption>图 2. 每个发薪日指向自己的 due date。有两个箭头落在 1 月 14 日，所以这两笔金额相加。</figcaption>
</figure>

## 核心思路：先算日期，再分组

解法只有两步：

1. 根据排期和发薪日，算出每笔 payroll 的 due date。
2. 把这笔 payroll 的税额累加到该 due date 的总额上。

如果每笔 payroll 直接返回一行，就漏掉了第二步。在 semiweekly 的例子里，1 月 14 日会出现两次，一次 200，一次 300。公司当天应存的是一笔 500，调用方如果只读到第一条匹配的记录，就会少交税。用一个从 due date 到总额的 map，合并就自然完成了。

分组的键应该就是 due date 本身。处理 semiweekly 时，很容易想到按自然周分组，但这样会把一笔存款拆成两笔。1 月 10 日周六和 1 月 12 日周一分属两个“周一到周日”的自然周，而它们的 due date 都是 1 月 16 日周五。

## 计算 due date

**Monthly。** 取发薪日的年份和月份，往后推一个月，日期固定用 15 日。要按月份推算，不要直接加 30 天，因为 1 月 31 日加 30 天已经到了 3 月。在 Java 里，`YearMonth.plusMonths(1)` 会把 2026 年 12 月推到 2027 年 1 月，不需要特殊处理。Python 标准库没有表示月份的类型，所以代码用 `year + month // 12` 和 `month % 12 + 1`。月份为 12 时，前者让年份加一，后者得到 1 月。其他月份的年份保持不变。

**Semiweekly。** 先根据两组星期几选出目标日，再移动到严格晚于发薪日的下一个目标日。Java 有两个相似的调整器，这里只有一个是对的：

- `TemporalAdjusters.next(day)` 总是往后移动 1 到 7 天。
- `TemporalAdjusters.nextOrSame(day)` 可能返回发薪日当天。

在 Python 里，周一记为 0，严格往后的偏移量是 `(target - weekday - 1) % 7 + 1`。余数在 0 到 6 之间，所以偏移量在 1 到 7 之间。更常见的写法 `(target - weekday) % 7` 在星期几相同时得到 0，这正是“当天就到期”的错误。

完整的对照表很短，可以当场口头核对：

<div class="table-scroll" role="region" aria-label="每个发薪日的偏移天数" tabindex="0">

| 发薪日 | 目标日 | 相隔天数 |
| --- | --- | --- |
| 周三 | 周三 | 7 |
| 周四 | 周三 | 6 |
| 周五 | 周三 | 5 |
| 周六 | 周五 | 6 |
| 周日 | 周五 | 5 |
| 周一 | 周五 | 4 |
| 周二 | 周五 | 3 |

</div>

只有周三既是发薪日又是自己的目标日，所以“严格往后”和“可以是当天”两种写法只在这一行结果不同。周五发薪属于第一组，due date 是五天后的下一个周三，而不是某个周五。因此，周三发薪是整套测试里最有价值的一个用例。

## 用有序 map，还是最后再排序

题目没有规定输出顺序，但存款列表按日期排列最容易阅读和测试。设有 `n` 笔 payroll、`k` 个不同的 due date，有两种可行的做法：

- **有序 map。** Java 的 `TreeMap` 在插入时就保持键有序。每次更新花费 `O(log k)`，总计 `O(n log k)`。
- **先用哈希表，再排序。** 每次更新平均花费 `O(1)`，最后对 `k` 个总额排一次序，总计 `O(n + k log k)`。

两种语言的代码都采用第二种做法。通常有很多笔 payroll 共用一个 due date，所以 `k` 往往远小于 `n`，只排一次序的代价很低。Python 标准库也没有有序 map，这样选能让两个程序的结构保持一致。在 Java 里，`TreeMap` 同样是很好的答案，还省去了显式排序。

## 固定数字与通用解

如果面试官只给了上面那几笔 payroll，完全可以手算。在每个日期旁边写上星期几，标出两个分组，画箭头指向下一个周三或周五，再把落在同一天的金额相加。写代码之前，用这个办法确认“下一个”的含义很合适。

程序不应该依赖这些具体数值。它接受任意一种排期和任意多笔 payroll，顺序、日期和金额都不受限制。样例里的日期和金额只出现在测试中。

求解代码里确实保留了三类固定值：15 日、两个目标星期几，以及周三到期的那组星期几。它们是题目写明的存款规则，不是样例的特征。代码给 15 日和这组星期几起了名字，规则变化时，要改哪里一目了然。

## 边界情况与特殊输入

题目给出了两条清楚的规则，也留下了一些现实中会遇到的情况没有说明。先讲清楚默认实现哪一种，再说明换一种理解时代码怎么改。

**Due date 落在周末或假日。** 2026 年 3 月 15 日是周日，2026 年 12 月 25 日周五是假日。**Case A（默认）：** 直接返回规则算出的日历日期，因为题目没有提到顺延。**Case B：** 如果面试官要求工作日，就传入一份假日日历，在 `dueDateFor` 里把日期顺延到下一个工作日。3 月 15 日会变成 3 月 16 日周一。顺延必须在分组之前完成，因为 map 要用最终日期做键。

**税额很大，例如 $100,000 次日存款规则。** **Case A（默认）：** 题目只列出两种排期，所以代码不包含次日存款、用来确定排期的 lookback period（回溯期），也不计算罚金。**Case B：** 如果面试官加上一个阈值，先问清楚哪些 payroll 计入阈值，再在累计金额达到阈值时单独生成一笔次日存款。这条规则需要跨 payroll 累计，所以应该放在分组步骤里，而不是放在日期规则里。

**税额为零。** **Case A（默认）：** 跳过这笔 payroll，因为没有钱需要存。如果某个月只有税额为零的 payroll，结果里就没有这一行。**Case B：** 如果调用方希望每个周期都有记录，就去掉跳过逻辑，保留金额为零的行。

**税额为负。** **Case A（默认）：** 当作非法输入拒绝。**Case B：** 如果负数表示更正，就允许带符号的金额，仍然按 due date 分组。接着要问清楚总额为零或为负时代表什么，因为公司不可能存入一笔负数。

**空列表。** 没有 payroll 就没有存款，返回空列表。

**多笔 payroll 的 due date 相同。** 不论发薪日是否是同一天，金额都相加。

**跨月与跨年。** 按 monthly 规则，12 月的任何一笔 payroll 都在下一年 1 月 15 日到期。Semiweekly 规则只做普通的天数加法，所以 2026 年 12 月 30 日周三的 due date 是 2027 年 1 月 6 日。

**每次调用只用一种排期。** 一家公司只被指定一种排期，所以一次调用只接收一种。想比较两种排期，就调用两次。把它们混在一个结果里，会把遵循不同规则的存款合到一起。

**日期与金额。** 发薪日是一个日历日期，不带时间，也不带时区。如果源系统存的是时间戳，先换算成公司所在地的日期。金额使用 `BigDecimal` 和 `Decimal`，因为二进制浮点数无法精确表示大多数以分为单位的金额。

## Java 解法

保存为 `PayrollDepositScheduler.java`，用 Java 17 或更高版本运行 `javac PayrollDepositScheduler.java && java PayrollDepositScheduler`。求解类有两个方法。`scheduleDeposits` 负责校验、分组和排序，`dueDateFor` 包含两条日期规则。几个 record 和枚举只用来承载数据。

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

## Python 解法

保存为 `payroll_deposit_scheduler.py`，用 Python 3.10 或更高版本运行 `python3 payroll_deposit_scheduler.py`。它有同样的两个方法、同样的测试和同样的输出格式。星期几的常量来自标准库的 `calendar` 模块，与 `date.weekday()` 一致，周一为 0。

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

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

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

测试 1 和测试 2 与题目中的例子一致。测试 3 确认周三发薪会往后移动整整一周。测试 4 把周六和周日的两笔合并为一笔周五到期的存款。测试 5 在两种排期下都跨过了年份边界。测试 7 没有为 4 月生成记录，测试 8 说明输入顺序不影响结果。测试 7 和测试 10 分别采用税额为零和税额为负时的 Case A。

## 时间和空间复杂度

设 `n` 为 payroll 的笔数，`k` 为不同 due date 的个数，`k <= n`。假设金额的位数有上限，一次加法就是常数时间。

**时间。**

- 计算一个 due date 是 `O(1)`：查一次星期几，再做少量日期运算，不需要逐天循环。
- 校验一笔 payroll 并更新哈希表平均是 `O(1)`，所以整趟遍历是 `O(n)`。
- 对存款排序是 `O(k log k)`。

总时间平均为 `O(n + k log k)`。每笔 payroll 至少要读一次，所以 `O(n)` 这部分省不掉。最坏情况是每笔 payroll 各有一个 due date，此时 `k = n`，总时间为 `O(n log n)`。如果改用 `TreeMap`，上界是 `O(n log k)`。

**空间。** map 为每个 due date 保存一个总额，占 `O(k)`。返回的列表另占 `O(k)`，排序最多使用 `O(k)` 的临时空间。总空间为 `O(k)`，即使有更多 payroll 落在相同的 due date 上，也不会增加。

实际场景里 `k` 很小。Monthly 排期每个月最多产生一个 due date，semiweekly 排期每周最多产生两个。对一年的 payroll 来说，不论公司发薪多少次，排序最多只需处理 12 个 monthly 日期，或略多于 100 个 semiweekly 日期。
