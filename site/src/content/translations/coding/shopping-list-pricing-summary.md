---
title: "购物清单折后计价汇总"
description: "把价格数组、折扣数组和购物清单汇总成每种商品一条折后账单。用哈希索引、保序计数和抽象结果类实现，附可运行的 Java 和 Python 代码。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/shopping-list-pricing-summary.zh-CN.png"
  alt: "购物清单折后计价汇总。分别建立价格与折扣索引，按首次出现的顺序计数，每种商品输出一条计价结果。"
  width: 1200
  height: 630
---

购物清单里可能有三盒牛奶，小票上只需要一条牛奶记录，写上原单价和三盒的折后总价。这道面试题考两件事。先把价格数组和折扣数组整理成可以快速查询的索引，再按商品首次出现的顺序统计数量。最后，返回符合抽象类约定的结果对象。

## 题目

实现 `summarize`，接收三份输入。

- `priceEntries` 是价格数组，每项为 `(item, unitPrice)`。
- `discountEntries` 是独立的折扣数组，每项为 `(item, discount)`。
- `shoppingList` 是商品名称列表，允许重复。

按商品首次出现的顺序返回汇总列表，每种商品对应一条 `<item, unitPrice, discountedTotal>` 记录。`unitPrice` 保留原单价，`discountedTotal = quantity * unitPrice * (1 - discount)`。折扣为 `0.20` 表示减免 20%，缺少折扣记录时默认为 `0.0`。商品名是字符串，不能为 `null` 或 `None`，价格和折扣用浮点数表示。

每条结果都是继承 `AbstractItemRecord` 的 `ShoppingItemSummary` 对象。父类保存私有商品名和单价，提供自己的构造器和 getter，并声明抽象方法 `format()`。子类要手写构造器，调用父类构造器，并在重写的 `format()` 中使用继承来的 getter。

例如，`priceEntries = [(apple, 3.00), (banana, 2.00), (milk, 5.00)]`，`discountEntries = [(apple, 0.10), (milk, 0.20)]`，购物清单为 `shoppingList = [milk, apple, milk, banana, milk, apple]`。格式化后的结果是 `[<milk, 5.00, 12.00>, <apple, 3.00, 5.40>, <banana, 2.00, 2.00>]`。

## 从固定规则到通用解法

如果面试官保证只有三种已知商品，而且全部减免 20%，可以用定长数组的 `0`、`1`、`2` 号位置分别计数，再把每种商品的小计乘以 `0.8`。如果还要保留首次出现的顺序，就在每个位置的计数第一次从零增加时记下它。这个简便写法依赖事先知道商品和折扣规则。

这道题的商品和折扣来自两份输入数组。求解方法还接收 `missingDiscount` 和 `decimalPlaces`，供调用方指定缺省折扣和展示精度。标准题意的示例传入 `0.0` 和两位小数。`1.0 - discount` 中的 `1.0` 代表完整原价的比例，每出现一次就给计数加一。这两个数都来自运算本身的含义。

### 用哈希查表替代重复扫描

如果购物清单里的 `S` 条记录每条都去扫描两份数组，耗时为 `O(S * (P + D))`。如果还要扫描不断增长的结果列表，找出需要更新的行，时间上界就变成 `O(S * (P + D + U))`，其中 `U` 是不同商品的数量。每次都可以用商品名查询价格和折扣，所以各扫一遍建好索引，后面直接复用。每条价格或折扣记录都可能影响校验或计价，购物清单里的每条记录也都可能改变数量。每份输入只读一遍，就达到了线性时间下界。

1. **建立价格索引。** 遍历价格数组，写入 `priceMap[item] = unitPrice`，耗时 `O(P)`。
2. **建立折扣索引。** 遍历折扣数组，写入 `discountMap[item] = discount`，耗时 `O(D)`。
3. **计数并计价。** 用 `O(S)` 时间扫描购物清单，把数量记入保留插入顺序的 `countMap`。再按插入顺序遍历其中的 `U` 项。查到原单价和折扣后，计算折后单价并乘以数量，再构造汇总对象，每项期望耗时 `O(1)`。

<figure>
  <img src="/images/coding/shopping-list-pricing-summary/pricing-flow-zh.svg" width="600" height="586" alt="价格数组和折扣数组分别建立 priceMap 和 discountMap，购物清单生成保序 countMap。三个表一起参与计算，每种商品生成一条汇总记录。" loading="lazy" decoding="async" />
  <figcaption>两个索引提供价格和折扣。计数表同时提供数量和输出顺序。</figcaption>
</figure>

### 用示例走一遍

<div class="table-scroll" role="region" aria-label="价格索引、折扣索引和商品计数" tabindex="0">

| 中间状态 | 内容 | 用途 |
| --- | --- | --- |
| `priceMap` | `{apple: 3.00, banana: 2.00, milk: 5.00}` | 每种商品的原单价 |
| `discountMap` | `{apple: 0.10, milk: 0.20}` | 两条显式折扣记录，香蕉使用缺省折扣。 |
| `countMap` | `{milk: 3, apple: 2, banana: 1}` | 扫完六条记录后的数量，按首次出现的顺序排列 |

</div>

<div class="table-scroll" role="region" aria-label="示例计价过程" tabindex="0">

| 商品 | 计算 | 结果行 |
| --- | --- | --- |
| 牛奶 | `3 * 5.00 * (1 - 0.20) = 12.00` | `<milk, 5.00, 12.00>` |
| 苹果 | `2 * 3.00 * (1 - 0.10) = 5.40` | `<apple, 3.00, 5.40>` |
| 香蕉 | `1 * 2.00 * (1 - 0.00) = 2.00` | `<banana, 2.00, 2.00>` |

</div>

每读到一条购物记录，该商品的计数就等于它在已扫描部分出现的次数。更新已有键的计数时，键的位置保持不变。扫完后，每个键都对应最终数量和首次出现的位置。最后遍历计数表，就能按正确顺序为每种商品生成一条结果。

## 面试里常见的四个坑

1. **从两份数组开始。** 调用方传入的是记录数组。建索引的两次遍历要写进代码，也要算进复杂度。
2. **先计数，再生成结果。** 每读一条购物记录就生成一条结果，会把同一种商品拆成多行。Java 的 `LinkedHashMap` 和 Python 的 `dict` 都会在更新已有计数时保留原来的插入顺序。
3. **共享字段交给父类管理。** 商品名和原单价由父类构造器赋值。Java 的 `private` 让子类无法直接读取这些字段。Python 会对双下划线开头的父类属性做名称改写，所以子类也通过父类的 getter 读取。
4. **手写构造器并实现抽象方法。** Java 使用 `abstract class`、`extends`、`super(itemName, unitPrice)` 和 `@Override`。Python 让父类继承 `abc.ABC`，用 `@abstractmethod` 标记 `format()`，并在子类构造器里调用 `super().__init__(item_name, unit_price)`。在 Python 子类中定义同名方法即可完成重写。两种语言都可以通过父类引用调用子类的 `format()` 和继承来的 getter。

<figure>
  <img src="/images/coding/shopping-list-pricing-summary/construction-chain-zh.svg" width="600" height="552" alt="AbstractItemRecord 定义私有商品名与原单价、构造器、getter 和抽象 format 方法。ShoppingItemSummary 继承它，通过 super 调用父类构造器，并在重写 format 时使用两个 getter。" loading="lazy" decoding="async" />
  <figcaption>子类构造器把共享字段交给父类初始化。格式化结果时，子类再通过 getter 读取这些字段。</figcaption>
</figure>

## 边界条件和追问

<div class="table-scroll" role="region" aria-label="计价规则与追问变体" tabindex="0">

| 问题 | 情况 A（代码采用） | 情况 B（面试追问） |
| --- | --- | --- |
| 折扣怎么表示 | `0.20` 是减免比例，实付乘以 `1 - discount`。 | 整数百分数如 `20` 要除以 100，`"20%"` 要先解析。如果 `0.8` 表示实付比例，就直接乘以它。如果每件减固定金额，例如 `$2`，就先从单价减去该金额，再乘数量，并约定最低售价。 |
| 价格或折扣记录重复 | 校验每条记录。同一商品有多条有效记录时，使用数组里的最后一条，模拟较新的价格或促销覆盖旧记录。 | 严格模式可以拒绝重复键。如果业务要比较促销力度，可以保留减免比例最大的一条。 |
| 清单里有未知商品 | 找不到价格时，Java 抛出 `IllegalArgumentException`，Python 抛出 `ValueError`。 | 跳过并记录告警，或另返未知商品列表供调用方处理。 |
| 缺少折扣记录 | 使用调用方配置的缺省折扣。传 `0.0` 表示无折扣。 | 如果店内统一优惠适用于没有单独折扣的商品，调用方可以传入不同的缺省比例。 |
| 金额或折扣异常 | 单价和折扣必须为有限数，单价不能为负，折扣须在 `[0, 1]` 内。零元商品和 100% 折扣有效，折后总价溢出时抛错。 | 可以先把折扣钳制到 `[0, 1]` 再计价。若只有指定赠品可以标零元，也可以收紧单价规则。 |
| 输入为空 | 价格和折扣数据有效时，空清单返回 `[]`。空折扣数组让每种商品都用缺省折扣，采用标准缺省值时全部按原价计费。 | 结账界面可以先拦截空清单，再调用求解方法。 |
| 输出顺序 | 按商品在 `shoppingList` 中首次出现的顺序输出。 | 汇总后可以按商品名字典序或折后总价降序排序，额外耗时 `O(U log U)`。 |
| 数字精度 | Java 用 `double`，Python 用 `float` 计算，再按调用方指定的精度展示。两份代码都对已存储的浮点值舍入，正好居中时取偶数。格式化不会改变已存储的数值。 | 财务计费用十进制输入构造 `BigDecimal` 或 Python 的 `Decimal`，也可以用整数分，并明确折扣的舍入规则。 |

</div>

## Java 解法

保存为 `ShoppingListPricer.java`，使用 JDK 17 或更高版本，依次运行 `javac ShoppingListPricer.java` 和 `java ShoppingListPricer`。`main` 方法会创建求解器实例并打印各用例的结果。

```java
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

record PriceEntry(String item, double unitPrice) {}
record DiscountEntry(String item, double discount) {}

abstract class AbstractItemRecord {
    private final String itemName;
    private final double unitPrice;

    protected AbstractItemRecord(String itemName, double unitPrice) {
        this.itemName = itemName;
        this.unitPrice = unitPrice;
    }

    public String getItemName() {
        return itemName;
    }

    public double getUnitPrice() {
        return unitPrice;
    }

    public abstract String format();
}

final class ShoppingItemSummary extends AbstractItemRecord {
    private final double discountedTotal;
    private final int decimalPlaces;

    public ShoppingItemSummary(String itemName, double unitPrice,
                               double discountedTotal, int decimalPlaces) {
        super(itemName, unitPrice);
        this.discountedTotal = discountedTotal;
        this.decimalPlaces = decimalPlaces;
    }

    public double getDiscountedTotal() {
        return discountedTotal;
    }

    @Override
    public String format() {
        return "<" + getItemName() + ", " + formatAmount(getUnitPrice())
                + ", " + formatAmount(discountedTotal) + ">";
    }

    private String formatAmount(double amount) {
        // Round the exact value of the double, with ties going to even.
        return new BigDecimal(amount).setScale(decimalPlaces, RoundingMode.HALF_EVEN)
                .toPlainString();
    }

    @Override
    public String toString() {
        return format();
    }
}

public class ShoppingListPricer {
    public List<ShoppingItemSummary> summarize(
            PriceEntry[] priceEntries, DiscountEntry[] discountEntries,
            List<String> shoppingList, double missingDiscount, int decimalPlaces) {
        if (!Double.isFinite(missingDiscount) || missingDiscount < 0 || missingDiscount > 1) {
            throw new IllegalArgumentException("Invalid missing-item discount");
        }
        if (decimalPlaces < 0) {
            throw new IllegalArgumentException("Decimal places must be nonnegative");
        }

        // Index unit prices from the price array.
        Map<String, Double> priceMap = new HashMap<>();
        for (PriceEntry entry : priceEntries) {
            if (!Double.isFinite(entry.unitPrice()) || entry.unitPrice() < 0) {
                throw new IllegalArgumentException("Invalid unit price for item: " + entry.item());
            }
            priceMap.put(entry.item(), entry.unitPrice());
        }

        // Index discounts from the discount array.
        Map<String, Double> discountMap = new HashMap<>();
        for (DiscountEntry entry : discountEntries) {
            if (!Double.isFinite(entry.discount()) || entry.discount() < 0 || entry.discount() > 1) {
                throw new IllegalArgumentException("Invalid discount for item: " + entry.item());
            }
            discountMap.put(entry.item(), entry.discount());
        }

        // Aggregate item quantities in first-seen order.
        Map<String, Integer> countMap = new LinkedHashMap<>();
        for (String item : shoppingList) {
            countMap.merge(item, 1, Integer::sum);
        }

        // Compute discounted totals and build subclass summaries.
        List<ShoppingItemSummary> result = new ArrayList<>(countMap.size());
        for (Map.Entry<String, Integer> entry : countMap.entrySet()) {
            String item = entry.getKey();
            Double unitPrice = priceMap.get(item);
            if (unitPrice == null) {
                throw new IllegalArgumentException("Price not found for item: " + item);
            }
            double discount = discountMap.getOrDefault(item, missingDiscount);
            double discountedTotal = (unitPrice * (1.0 - discount)) * entry.getValue();
            if (!Double.isFinite(discountedTotal)) {
                throw new IllegalArgumentException("Total is too large for item: " + item);
            }
            result.add(new ShoppingItemSummary(item, unitPrice, discountedTotal, decimalPlaces));
        }
        return result;
    }

    public static void main(String[] args) {
        ShoppingListPricer pricer = new ShoppingListPricer();
        double noDiscount = 0.0;
        int decimalPlaces = 2;
        PriceEntry[] prices = {
            new PriceEntry("apple", 3.00),
            new PriceEntry("banana", 2.00),
            new PriceEntry("milk", 5.00)
        };
        DiscountEntry[] discounts = {
            new DiscountEntry("apple", 0.10),
            new DiscountEntry("milk", 0.20)
        };
        List<String> basket = List.of("milk", "apple", "milk", "banana", "milk", "apple");

        // Test 1: Duplicates, partial discounts, and first-seen order.
        List<ShoppingItemSummary> mixed = pricer.summarize(
                prices, discounts, basket, noDiscount, decimalPlaces);
        System.out.println("Test 1: " + mixed);

        // Test 2: An empty shopping list returns an empty result.
        System.out.println("Test 2: " + pricer.summarize(
                prices, discounts, List.of(), noDiscount, decimalPlaces));

        // Test 3: An empty discount array charges full price.
        System.out.println("Test 3: " + pricer.summarize(
                prices, new DiscountEntry[] {}, basket, noDiscount, decimalPlaces));

        // Test 4: Later price and discount entries both win.
        System.out.println("Test 4: " + pricer.summarize(
                new PriceEntry[] {new PriceEntry("tea", 3.00), new PriceEntry("tea", 4.00)},
                new DiscountEntry[] {new DiscountEntry("tea", 0.10), new DiscountEntry("tea", 0.25)},
                List.of("tea", "tea"), noDiscount, decimalPlaces));

        // Test 5: Explicit 0% and 100% discounts and a zero unit price.
        System.out.println("Test 5: " + pricer.summarize(
                new PriceEntry[] {new PriceEntry("bread", 4.00), new PriceEntry("jam", 5.00),
                                  new PriceEntry("sample", 0.00)},
                new DiscountEntry[] {new DiscountEntry("bread", 0.0), new DiscountEntry("jam", 1.0)},
                List.of("bread", "jam", "sample"), noDiscount, decimalPlaces));

        // Test 6: A requested item with no price raises an error.
        try {
            pricer.summarize(prices, discounts, List.of("coffee"), noDiscount, decimalPlaces);
            throw new AssertionError("Expected a missing price error");
        } catch (IllegalArgumentException error) {
            System.out.println("Test 6: " + error.getMessage());
        }

        // Test 7: A negative price and a discount over 100% each raise an error.
        try {
            pricer.summarize(new PriceEntry[] {new PriceEntry("tea", -1.0)},
                    discounts, List.of("tea"), noDiscount, decimalPlaces);
            throw new AssertionError("Expected an invalid price error");
        } catch (IllegalArgumentException error) {
            System.out.println("Test 7a: " + error.getMessage());
        }
        try {
            pricer.summarize(prices, new DiscountEntry[] {new DiscountEntry("apple", 1.25)},
                    basket, noDiscount, decimalPlaces);
            throw new AssertionError("Expected an invalid discount error");
        } catch (IllegalArgumentException error) {
            System.out.println("Test 7b: " + error.getMessage());
        }

        // Test 8: A base-class reference dispatches format() to the subclass.
        AbstractItemRecord record = mixed.get(0);
        System.out.println("Test 8: " + record.format() + " | "
                + record.getItemName() + " | " + record.getUnitPrice());

        // Test 9: A caller can choose the fallback rate and display precision.
        System.out.println("Test 9: " + pricer.summarize(
                new PriceEntry[] {new PriceEntry("tea", 1.25)},
                new DiscountEntry[] {}, List.of("tea"), 0.125, 1));
    }
}
```

## Python 解法

保存为 `shopping_list_pricer.py`，使用 Python 3.9 或更高版本运行 `python3 shopping_list_pricer.py`。两份输入数组在 Python 中用列表表示。示例会创建求解器实例，按相同顺序运行同一组用例。

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class PriceEntry:
    item: str
    unit_price: float


@dataclass(frozen=True)
class DiscountEntry:
    item: str
    discount: float


class AbstractItemRecord(ABC):
    def __init__(self, item_name: str, unit_price: float):
        self.__item_name = item_name
        self.__unit_price = unit_price

    def get_item_name(self) -> str:
        return self.__item_name

    def get_unit_price(self) -> float:
        return self.__unit_price

    @abstractmethod
    def format(self) -> str:
        ...


class ShoppingItemSummary(AbstractItemRecord):
    def __init__(
        self, item_name: str, unit_price: float,
        discounted_total: float, decimal_places: int,
    ):
        super().__init__(item_name, unit_price)
        self.__discounted_total = discounted_total
        self.__decimal_places = decimal_places

    def get_discounted_total(self) -> float:
        return self.__discounted_total

    def format(self) -> str:
        places = self.__decimal_places
        # Fixed-point formatting rounds ties to even. Adding zero clears signed zero.
        unit_price = self.get_unit_price() + 0.0
        total = self.__discounted_total + 0.0
        return f"<{self.get_item_name()}, {unit_price:.{places}f}, {total:.{places}f}>"

    def __repr__(self) -> str:
        return self.format()


class ShoppingListPricer:
    def summarize(
        self, price_entries: list[PriceEntry], discount_entries: list[DiscountEntry],
        shopping_list: list[str], missing_discount: float, decimal_places: int,
    ) -> list[ShoppingItemSummary]:
        if not isfinite(missing_discount) or not 0 <= missing_discount <= 1:
            raise ValueError("Invalid missing-item discount")
        if decimal_places < 0:
            raise ValueError("Decimal places must be nonnegative")

        # Index unit prices from the price array.
        price_map: dict[str, float] = {}
        for entry in price_entries:
            if not isfinite(entry.unit_price) or entry.unit_price < 0:
                raise ValueError(f"Invalid unit price for item: {entry.item}")
            price_map[entry.item] = entry.unit_price

        # Index discounts from the discount array.
        discount_map: dict[str, float] = {}
        for entry in discount_entries:
            if not isfinite(entry.discount) or not 0 <= entry.discount <= 1:
                raise ValueError(f"Invalid discount for item: {entry.item}")
            discount_map[entry.item] = entry.discount

        # Aggregate item quantities in first-seen order.
        count_map: dict[str, int] = {}
        for item in shopping_list:
            count_map[item] = count_map.get(item, 0) + 1

        # Compute discounted totals and build subclass summaries.
        result: list[ShoppingItemSummary] = []
        for item, quantity in count_map.items():
            if item not in price_map:
                raise ValueError(f"Price not found for item: {item}")
            unit_price = price_map[item]
            discount = discount_map.get(item, missing_discount)
            discounted_total = (unit_price * (1.0 - discount)) * quantity
            if not isfinite(discounted_total):
                raise ValueError(f"Total is too large for item: {item}")
            result.append(ShoppingItemSummary(item, unit_price, discounted_total, decimal_places))
        return result


if __name__ == "__main__":
    pricer = ShoppingListPricer()
    no_discount = 0.0
    decimal_places = 2
    prices = [
        PriceEntry("apple", 3.00),
        PriceEntry("banana", 2.00),
        PriceEntry("milk", 5.00),
    ]
    discounts = [DiscountEntry("apple", 0.10), DiscountEntry("milk", 0.20)]
    basket = ["milk", "apple", "milk", "banana", "milk", "apple"]

    # Test 1: Duplicates, partial discounts, and first-seen order.
    mixed = pricer.summarize(prices, discounts, basket, no_discount, decimal_places)
    print(f"Test 1: {mixed}")

    # Test 2: An empty shopping list returns an empty result.
    print(f"Test 2: {pricer.summarize(prices, discounts, [], no_discount, decimal_places)}")

    # Test 3: An empty discount array charges full price.
    print(f"Test 3: {pricer.summarize(prices, [], basket, no_discount, decimal_places)}")

    # Test 4: Later price and discount entries both win.
    overrides = pricer.summarize(
        [PriceEntry("tea", 3.00), PriceEntry("tea", 4.00)],
        [DiscountEntry("tea", 0.10), DiscountEntry("tea", 0.25)],
        ["tea", "tea"], no_discount, decimal_places,
    )
    print(f"Test 4: {overrides}")

    # Test 5: Explicit 0% and 100% discounts and a zero unit price.
    edges = pricer.summarize(
        [PriceEntry("bread", 4.00), PriceEntry("jam", 5.00), PriceEntry("sample", 0.00)],
        [DiscountEntry("bread", 0.0), DiscountEntry("jam", 1.0)],
        ["bread", "jam", "sample"], no_discount, decimal_places,
    )
    print(f"Test 5: {edges}")

    # Test 6: A requested item with no price raises an error.
    try:
        pricer.summarize(prices, discounts, ["coffee"], no_discount, decimal_places)
        raise AssertionError("Expected a missing price error")
    except ValueError as error:
        print(f"Test 6: {error}")

    # Test 7: A negative price and a discount over 100% each raise an error.
    try:
        pricer.summarize([PriceEntry("tea", -1.0)], discounts, ["tea"], no_discount, decimal_places)
        raise AssertionError("Expected an invalid price error")
    except ValueError as error:
        print(f"Test 7a: {error}")
    try:
        pricer.summarize(prices, [DiscountEntry("apple", 1.25)], basket, no_discount, decimal_places)
        raise AssertionError("Expected an invalid discount error")
    except ValueError as error:
        print(f"Test 7b: {error}")

    # Test 8: A base-class reference dispatches format() to the subclass.
    record: AbstractItemRecord = mixed[0]
    print(f"Test 8: {record.format()} | {record.get_item_name()} | {record.get_unit_price()}")

    # Test 9: A caller can choose the fallback rate and display precision.
    configurable = pricer.summarize([PriceEntry("tea", 1.25)], [], ["tea"], 0.125, 1)
    print(f"Test 9: {configurable}")
```

## 预期输出

两个程序逐行输出相同。第九组还演示了一位小数的舍入规则。单价 `1.25` 恰好居中，最后一位取偶数，所以显示为 `1.2`。

```text
Test 1: [<milk, 5.00, 12.00>, <apple, 3.00, 5.40>, <banana, 2.00, 2.00>]
Test 2: []
Test 3: [<milk, 5.00, 15.00>, <apple, 3.00, 6.00>, <banana, 2.00, 2.00>]
Test 4: [<tea, 4.00, 6.00>]
Test 5: [<bread, 4.00, 4.00>, <jam, 5.00, 0.00>, <sample, 0.00, 0.00>]
Test 6: Price not found for item: coffee
Test 7a: Invalid unit price for item: tea
Test 7b: Invalid discount for item: apple
Test 8: <milk, 5.00, 12.00> | milk | 5.0
Test 9: [<tea, 1.2, 1.1>]
```

## 时间与空间复杂度

- `P` 是 `priceEntries` 的长度。
- `D` 是 `discountEntries` 的长度。
- `S` 是 `shoppingList` 的长度。
- `U` 是 `shoppingList` 中不同商品的数量，因此 `U <= S`。

**时间复杂度**的期望值为 `O(P + D + S)`，假设哈希操作的期望耗时为常数。扫描价格和折扣数组分别耗时 `O(P)` 和 `O(D)`。扫描购物清单计数耗时 `O(S)`。每种商品只需常数次查表和算术运算，因此计算并构造结果对象耗时 `O(U)`。由于 `U <= S`，最后这次遍历包含在总上界内。需要排序时额外增加 `O(U log U)`。这些复杂度针对结果对象的计算过程，打印还需按指定精度格式化并写出结果。

**空间复杂度**为 `O(P + D + U)`，这里不计输入数组和购物清单，计入结果。价格索引最多占 `O(P)`，折扣索引最多占 `O(D)`，计数表和输出列表各占 `O(U)`。即使不计输出，辅助空间仍是同样的上界。最坏情况下清单里所有商品都不同，此时为 `O(P + D + S)`。
