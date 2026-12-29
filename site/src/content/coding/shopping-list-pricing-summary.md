---
title: "Shopping List Pricing Summary"
description: "Turn two input arrays and a shopping list into one discounted total per item. Use hash indexes, ordered counts, and an abstract result class in runnable Java and Python."
date: 2026-12-28
difficulty: medium
patterns: [hash-map, frequency-counting, object-oriented-design]
languages: [java, python]
tags: [hash-map, aggregation, abstract-class, inheritance, interview]
draft: false
socialImage:
  src: "/social/shopping-list-pricing-summary.png"
  alt: "Shopping List Pricing Summary. Index prices and discounts, count items in first-seen order, and price one row per item."
  width: 1200
  height: 630
---

A shopping list can have three cartons of milk, but the receipt needs one milk row with the original unit price and the total for all three. The interview asks you to do two things well. First, turn arrays of prices and discounts into fast lookups and count repeated items in their original order. Then return objects that satisfy an abstract class contract.

## Problem statement

Implement `summarize` for three inputs.

- `priceEntries` is an array of `(item, unitPrice)` records.
- `discountEntries` is a separate array of `(item, discount)` records.
- `shoppingList` is a list of item names and may contain repeats.

Return a list with one `<item, unitPrice, discountedTotal>` row per distinct item in first-seen order. The `unitPrice` is the original unit price. Calculate `discountedTotal = quantity * unitPrice * (1 - discount)`. A discount of `0.20` means 20% off, and a missing discount defaults to `0.0`. Item names are non-null strings, and price and discount values use floating-point numbers.

Each result row must be a `ShoppingItemSummary` that extends `AbstractItemRecord`. The base class owns the private item name and unit price, provides its own constructor and getters, and declares an abstract `format()` method. Write the subclass constructor by hand, call the base constructor, and use the inherited getters in the `format()` override.

For example, take `priceEntries = [(apple, 3.00), (banana, 2.00), (milk, 5.00)]`, `discountEntries = [(apple, 0.10), (milk, 0.20)]`, and `shoppingList = [milk, apple, milk, banana, milk, apple]`. The formatted result is `[<milk, 5.00, 12.00>, <apple, 3.00, 5.40>, <banana, 2.00, 2.00>]`.

## From fixed rules to a general solution

If the interviewer guarantees exactly three known products and a uniform 20% discount, you could give the products slots `0`, `1`, and `2` in a fixed-length count array. Multiply each subtotal by `0.8`. To preserve first-seen order, record each slot when its count first goes up from zero. That shortcut depends on knowing the products and the discount policy up front.

Here the product catalog and discounts come from the two input arrays. The solver also takes `missingDiscount` and `decimalPlaces` as arguments, so callers choose the fallback discount and display precision. The examples pass `0.0` and two decimal places for the standard contract. The `1.0` in `1.0 - discount` is the whole price expressed as a ratio, and each occurrence adds one to the count. Both values come from the meaning of the operations.

### Replace repeated scans with hash lookups

Scanning both arrays for each of the `S` shopping-list entries costs `O(S * (P + D))`. If you also scan the growing result list to find a row to update, the bound becomes `O(S * (P + D + U))`, where `U` is the number of distinct items. A price or discount can be looked up using the item name every time, so index each array once and reuse the index. Every record can affect validation or pricing, and every cart entry can change a quantity. Reading each input once reaches the linear lower bound.

1. **Index prices.** Scan the price array and assign `priceMap[item] = unitPrice` in `O(P)` time.
2. **Index discounts.** Scan the discount array and assign `discountMap[item] = discount` in `O(D)` time.
3. **Count and price.** Scan the cart into an insertion-ordered `countMap` in `O(S)` time. Walk its `U` entries in insertion order. Look up the price and discount, multiply the discounted unit price by the quantity, and construct a summary object in `O(1)` expected time per entry.

<figure>
  <img src="/images/coding/shopping-list-pricing-summary/pricing-flow-en.svg" width="600" height="586" alt="The two entry arrays separately build priceMap and discountMap. The shopping list builds an ordered countMap. All three feed the calculation that produces one summary row per item." loading="lazy" decoding="async" />
  <figcaption>The two indexes supply prices and discounts. The count map supplies both quantity and output order.</figcaption>
</figure>

### Walk through the example

<div class="table-scroll" role="region" aria-label="Lookup maps and quantities" tabindex="0">

| State | Contents | What it gives us |
| --- | --- | --- |
| `priceMap` | `{apple: 3.00, banana: 2.00, milk: 5.00}` | The original price for each item |
| `discountMap` | `{apple: 0.10, milk: 0.20}` | Two explicit discounts. Banana uses the fallback. |
| `countMap` | `{milk: 3, apple: 2, banana: 1}` | Quantities after all six entries, in first-seen order |

</div>

<div class="table-scroll" role="region" aria-label="Example pricing calculations" tabindex="0">

| Item | Calculation | Row |
| --- | --- | --- |
| Milk | `3 * 5.00 * (1 - 0.20) = 12.00` | `<milk, 5.00, 12.00>` |
| Apple | `2 * 3.00 * (1 - 0.10) = 5.40` | `<apple, 3.00, 5.40>` |
| Banana | `1 * 2.00 * (1 - 0.00) = 2.00` | `<banana, 2.00, 2.00>` |

</div>

After each cart entry, its item's count equals the number of occurrences in the prefix scanned so far. Updating an existing key keeps its position. Once the scan is complete, each key has its final quantity and first-seen position. The final pass therefore computes exactly one correctly ordered row per item.

## Four interview pitfalls

1. **Start from both arrays.** The caller gives you records, so the two index-building loops are part of the solution and the complexity analysis.
2. **Count before you emit.** Appending a final row on every visit would split repeated items across rows. A Java `LinkedHashMap` or Python `dict` preserves first insertion order when you update existing counts.
3. **Let the base class own its fields.** The base constructor assigns the item name and unit price. Java `private` keeps the subclass from reading those fields directly. Python's double underscores name-mangle the base attributes, so the subclass also reads them through the base getters.
4. **Write the constructor and implement the abstract method.** In Java, use `abstract class`, `extends`, `super(itemName, unitPrice)`, and `@Override`. In Python, derive the base from `abc.ABC`, mark `format()` with `@abstractmethod`, and call `super().__init__(item_name, unit_price)` in the subclass. Python implements the override by defining a method with the same name. In both versions, a base-class reference can call the subclass's `format()` and the inherited getters.

<figure>
  <img src="/images/coding/shopping-list-pricing-summary/construction-chain-en.svg" width="600" height="552" alt="AbstractItemRecord owns the private item name and unit price, the constructor, the getters, and abstract format. ShoppingItemSummary extends it, calls the base constructor, and overrides format using both getters." loading="lazy" decoding="async" />
  <figcaption>The child constructor passes the shared fields to the parent. The child later reads those fields through the getters when it formats the row.</figcaption>
</figure>

## Edge cases and follow-ups

<div class="table-scroll" role="region" aria-label="Pricing rules and follow-up variants" tabindex="0">

| Decision | Case A in the implementation | Case B you can discuss |
| --- | --- | --- |
| Discount representation | `0.20` is the fraction taken off. Multiply by `1 - discount`. | Divide a whole percent like `20` by 100, or parse `"20%"` first. If `0.8` is the fraction kept, multiply by it directly. For a fixed amount off per unit, such as `$2`, subtract that amount from the unit price before multiplying by quantity and agree on any price floor. |
| Repeated price or discount records | Validate every entry. Among valid records for the same item, the last array entry wins, like a newer catalog price or discount. | Reject duplicate keys in strict mode, or keep the largest rate if the customer should get the best discount. |
| Unknown item in the cart | Throw `IllegalArgumentException` in Java or `ValueError` in Python when there is no price. | Skip it with a warning, or return a separate list of unknown items for the caller to handle. |
| Missing discount record | Use the configured fallback. Pass `0.0` for no discount. | A caller can supply a different fallback when a storewide rate applies to items without an override. |
| Invalid amount or rate | Require finite prices and discounts, nonnegative prices, and rates in `[0, 1]`. Zero-price items and 100% discounts are valid. Reject a total that overflows. | A business may cap rates to `[0, 1]` before pricing, or adopt a stricter price rule if only designated gifts may be priced at zero. |
| Empty inputs | With valid price and discount data, an empty cart returns `[]`. An empty discount array uses the fallback for every item, so the standard fallback charges full price. | A checkout interface may reject an empty cart before calling the solver. |
| Output order | Use first appearance in `shoppingList`. | Sort by item name or by descending discounted total after aggregation for an extra `O(U log U)` time. |
| Numeric precision | Use Java `double` and Python `float` for the calculation, then format at the caller's requested precision. Both programs round the stored floating-point value to nearest, with ties going to even. Formatting leaves the stored values as they are. | For financial billing, calculate with `BigDecimal` from decimal inputs, Python `Decimal`, or integer cents and an explicit discount-rounding policy. |

</div>

## Java solution

Save this as `ShoppingListPricer.java` and run `javac ShoppingListPricer.java` followed by `java ShoppingListPricer` with JDK 17 or newer. The `main` method creates a solver instance and prints each case.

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

## Python solution

Save this as `shopping_list_pricer.py` and run `python3 shopping_list_pricer.py` with Python 3.9 or newer. The input arrays are Python lists. The example driver creates a solver instance and runs the same cases in the same order.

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

## Expected output

Both programs print the same lines. The ninth case also demonstrates rounding a unit price of `1.25` to `1.2` at one decimal place because the tie goes to the even last digit.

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

## Time and space complexity

- `P` is the length of `priceEntries`.
- `D` is the length of `discountEntries`.
- `S` is the length of `shoppingList`.
- `U` is the number of distinct items in `shoppingList`, so `U <= S`.

**Time complexity** is `O(P + D + S)` in expectation for the usual constant-time hash operations. The price and discount scans cost `O(P)` and `O(D)`. Counting costs `O(S)`. Computing and constructing the summaries takes `O(U)` because each distinct item needs a constant number of lookups and arithmetic operations. Since `U <= S`, that final pass fits within the same bound. A sorted-output variant adds `O(U log U)` time. These bounds cover computing the result objects. Printing adds the cost of formatting and writing the output at the chosen precision.

**Space complexity** is `O(P + D + U)` beyond the input arrays and shopping list, including the results. The price map takes at most `O(P)`, the discount map takes at most `O(D)`, and the count map and output list each take `O(U)`. Excluding the output leaves the same auxiliary bound. In the worst case all cart items are distinct, giving `O(P + D + S)`.
