---
title: "IPv4 地址迭代器：一个 32 位游标"
description: "用单个 32 位游标实现惰性 IPv4 迭代器，涵盖进位处理、末地址边界以及 CIDR 和 IPv6 面试追问，附 Java 与 Python 实现。"
socialTitle: "IPv4 地址迭代器：32 位游标"
socialDescription: "一个 32 位整数游标搞定惰性 IPv4 迭代、进位与 CIDR/IPv6 扩展。"
lang: zh-CN
draft: false
---

## 题目

实现一个只向前推进的 IPv4 地址迭代器。每个地址由四个十进制八位组（octet）组成，写作 `A.B.C.D`，每段取值在 0 到 255 之间。构造函数接收 `startIp`。**第一次**调用 `next()` 返回该起始地址，之后每次调用返回数值上的下一个 IPv4 地址。返回 `255.255.255.255` 后，`hasNext()` 变为 false。调用方通常会在调用 `next()` 前先检查 `hasNext()`，本文实现也会在耗尽时明确抛出异常。

例如，从 `255.255.255.253` 开始会依次返回 `255.255.255.253`、`255.255.255.254` 和 `255.255.255.255`，随后停止。这是一个**数值地址迭代器**，而不是可用主机地址列表：它会包含具有特殊网络含义的地址。基础题不包含 CIDR 前缀、子网排除规则或 IPv6 输入。

段数和位宽由 IPv4 协议本身固定，而不是由示例里的数字决定。[RFC 791 将 IPv4 地址定义为四个八位组，即 32 位](https://www.rfc-editor.org/rfc/rfc791.html)。

## 核心思路：只给一个整数加一

你当然可以保存四个八位组并手写进位逻辑：给 `D` 加 1，如果超过 255 就归零并给 `C` 加 1，依次对 `B` 和 `A` 重复。因为恰好只有四个八位组，这也是 `O(1)`，但代码里会多出好几个分支，而且末地址边界也不太利落。

更简洁的做法是把点分地址看作一个无符号 32 位整数：

```text
value = A × 256³ + B × 256² + C × 256 + D
      = (A << 24) | (B << 16) | (C << 8) | D
```

这样推进到下一个地址就只是 `value + 1`，进位会自动发生。例如 `10.20.30.255`，最低 8 位从 `11111111` 变成 `00000000`，相邻的高 8 位组从 30 变成 31，下一个地址自然就是 `10.20.31.0`，不需要按段编写任何进位代码。

迭代器只需保存 `current`，即下一次调用 `next()` 要返回的整数。调用 `next()` 时，先把 `current` 格式化为四个十进制八位组，再把它加 1。最大合法值是 `2³² - 1 = 4,294,967,295`。该值被返回后，`current` 推进到 `2³²`，充当**耗尽哨兵**。因此 `hasNext()` 判断的是 `current <= 2³² - 1`，而不是 `<`。

Java 的有符号 32 位 `int` 无法表示 IPv4 的上半区，所以 Java 版本的游标使用 `long`。Python 的整数原生支持这一范围。两份实现都通过 IPv4 的格式常量构造上界，而不是在算法里散落未经解释的魔数。

| 调用 `next()` 前 | 返回的地址 | 调用后的游标 | 调用后的 `hasNext()` |
| --- | --- | --- | --- |
| `2³² - 3` | `255.255.255.253` | `2³² - 2` | true |
| `2³² - 2` | `255.255.255.254` | `2³² - 1` | true |
| `2³² - 1` | `255.255.255.255` | `2³²` | false |

## Java 实现

把完整程序保存为 `IPv4Iterator.java`。该类只有一个游标字段和三个核心方法：构造函数、`hasNext` 和 `next`。解析留在构造函数里，格式化留在 `next` 里，核心逻辑没有被拆散到一堆辅助函数中。代码按十进制数字解析各段，并在输出时规范化前导零；如果某个 API 要求*仅接受规范格式输入*，额外加一条前导零检查即可。

```java
import java.util.NoSuchElementException;

public class IPv4Iterator {
    private static final int OCTETS = 4;
    private static final int BITS_PER_OCTET = 8;
    private static final int MAX_OCTET = (1 << BITS_PER_OCTET) - 1;
    private static final long MAX_IP = (1L << (OCTETS * BITS_PER_OCTET)) - 1;

    private long current;

    public IPv4Iterator(String startIp) {
        if (startIp == null) {
            throw new IllegalArgumentException("IPv4 address cannot be null");
        }

        // Parse exactly four decimal octets into one unsigned 32-bit value.
        String[] parts = startIp.split("\\.", -1);
        if (parts.length != OCTETS) {
            throw new IllegalArgumentException("Invalid IPv4 address: " + startIp);
        }
        for (String part : parts) {
            if (part.isEmpty()) {
                throw new IllegalArgumentException("Invalid IPv4 address: " + startIp);
            }
            int octet = 0;
            for (int i = 0; i < part.length(); i++) {
                char digit = part.charAt(i);
                if (digit < '0' || digit > '9') {
                    throw new IllegalArgumentException("Invalid IPv4 address: " + startIp);
                }
                octet = octet * 10 + (digit - '0');
                if (octet > MAX_OCTET) {
                    throw new IllegalArgumentException("Invalid IPv4 address: " + startIp);
                }
            }
            current = (current << BITS_PER_OCTET) | octet;
        }
    }

    public boolean hasNext() {
        return current <= MAX_IP;
    }

    public String next() {
        if (!hasNext()) {
            throw new NoSuchElementException("No IPv4 addresses remain");
        }

        // Format the current value, then advance the cursor once.
        long value = current;
        StringBuilder result = new StringBuilder();
        for (int position = OCTETS - 1; position >= 0; position--) {
            if (position != OCTETS - 1) result.append('.');
            result.append((value >>> (position * BITS_PER_OCTET)) & MAX_OCTET);
        }
        current++;
        return result.toString();
    }

    public static void main(String[] args) {
        // Test 1: The first result is the input; ordinary increments change only the last octet.
        IPv4Iterator normal = new IPv4Iterator("192.168.1.10");
        System.out.println(normal.next()); // 192.168.1.10
        System.out.println(normal.next()); // 192.168.1.11

        // Test 2: Crossing 255 carries into the preceding octet.
        IPv4Iterator carry = new IPv4Iterator("10.20.30.254");
        System.out.println(carry.next()); // 10.20.30.254
        System.out.println(carry.next()); // 10.20.30.255
        System.out.println(carry.next()); // 10.20.31.0

        // Test 3: Consecutive 255 octets produce a multi-octet carry.
        IPv4Iterator multiCarry = new IPv4Iterator("10.20.255.255");
        System.out.println(multiCarry.next()); // 10.20.255.255
        System.out.println(multiCarry.next()); // 10.21.0.0

        // Test 4: The last IPv4 address is returned exactly once.
        IPv4Iterator nearEnd = new IPv4Iterator("255.255.255.253");
        while (nearEnd.hasNext()) System.out.println(nearEnd.next());
        System.out.println(nearEnd.hasNext()); // false

        // Test 5: Starting at the maximum still allows one result.
        IPv4Iterator maximum = new IPv4Iterator("255.255.255.255");
        System.out.println(maximum.hasNext()); // true
        System.out.println(maximum.next());    // 255.255.255.255
        System.out.println(maximum.hasNext()); // false

        // Test 6: The minimum address is included, even though it has a special network use.
        IPv4Iterator minimum = new IPv4Iterator("0.0.0.0");
        System.out.println(minimum.next()); // 0.0.0.0
    }
}
```

`split("\\.", -1)` 会保留末尾的空段，因此 `1.2.3.` 会被拒绝。内层逐字符循环还会拒绝正负号、空格、非 ASCII 数字以及大于 255 的数值；在累加过程中检查上界可以防止超长数字段导致 `int` 溢出。`next()` 中的右移每次提取一个固定的 8 位组。这里的 `long` 始终非负，但使用 `>>>` 能更明确地表达无符号位语义。

## Python 实现

Python 版本提供 `has_next()` 和 `next()` 以对应题目要求的接口，并用 `StopIteration` 表示迭代结束。保存为 `ipv4_iterator.py` 并直接运行即可查看测试输出。

```python
class IPv4Iterator:
    OCTETS = 4
    BITS_PER_OCTET = 8
    MAX_OCTET = (1 << BITS_PER_OCTET) - 1
    MAX_IP = (1 << (OCTETS * BITS_PER_OCTET)) - 1

    def __init__(self, start_ip: str):
        if not isinstance(start_ip, str):
            raise ValueError("IPv4 address must be a string")

        # Parse exactly four decimal octets into one integer.
        parts = start_ip.split(".")
        if len(parts) != self.OCTETS:
            raise ValueError(f"Invalid IPv4 address: {start_ip}")
        self.current = 0
        for part in parts:
            if not part:
                raise ValueError(f"Invalid IPv4 address: {start_ip}")
            octet = 0
            for digit in part:
                if not ("0" <= digit <= "9"):
                    raise ValueError(f"Invalid IPv4 address: {start_ip}")
                octet = octet * 10 + (ord(digit) - ord("0"))
                if octet > self.MAX_OCTET:
                    raise ValueError(f"Invalid IPv4 address: {start_ip}")
            self.current = (self.current << self.BITS_PER_OCTET) | octet

    def has_next(self) -> bool:
        return self.current <= self.MAX_IP

    def next(self) -> str:
        if not self.has_next():
            raise StopIteration("No IPv4 addresses remain")

        # Emit four octets from most significant to least significant.
        value = self.current
        address = ".".join(
            str((value >> (position * self.BITS_PER_OCTET)) & self.MAX_OCTET)
            for position in range(self.OCTETS - 1, -1, -1)
        )
        self.current += 1
        return address


if __name__ == "__main__":
    # Test 1: The first result is the input; the last octet increments normally.
    normal = IPv4Iterator("192.168.1.10")
    print(normal.next())  # 192.168.1.10
    print(normal.next())  # 192.168.1.11

    # Test 2: Crossing 255 carries into the preceding octet.
    carry = IPv4Iterator("10.20.30.254")
    print(carry.next())  # 10.20.30.254
    print(carry.next())  # 10.20.30.255
    print(carry.next())  # 10.20.31.0

    # Test 3: Consecutive 255 octets produce a multi-octet carry.
    multi_carry = IPv4Iterator("10.20.255.255")
    print(multi_carry.next())  # 10.20.255.255
    print(multi_carry.next())  # 10.21.0.0

    # Test 4: The final address is emitted once, and then the iterator stops.
    near_end = IPv4Iterator("255.255.255.253")
    while near_end.has_next():
        print(near_end.next())
    print(near_end.has_next())  # False

    # Test 5: Starting at the maximum allows exactly one result.
    maximum = IPv4Iterator("255.255.255.255")
    print(maximum.has_next())  # True
    print(maximum.next())  # 255.255.255.255
    print(maximum.has_next())  # False

    # Test 6: The minimum numeric address is included.
    minimum = IPv4Iterator("0.0.0.0")
    print(minimum.next())  # 0.0.0.0
```

两份程序维护相同的不变量：**`current` 始终是要输出的下一个地址**。这样可以省去一个额外的“是否已开始迭代”标志位，也自然满足首次调用返回起始地址的要求。

## 复杂度以及为何最优

对于合法的 IPv4 地址，构造耗时为 `O(1)`，因为固定只有四个八位组、至多 15 个字符。如果把任意非法输入串也纳入分析，解析时间对长度为 `L` 的输入为 `O(L)`。`hasNext()`/`has_next()` 为 `O(1)`。每次 `next()` 同样为 `O(1)`：提取四个定宽八位组并生成一个至多 15 个字符的字符串。迭代器自身仅保留 `O(1)` 状态，每次输出仅占用 `O(1)` 临时空间。输出 `R` 个地址的总时间是 `O(R)`，这已经达到最优，因为这 `R` 个字符串本身都必须生成。

惰性迭代非常关键。从 `0.0.0.0` 开始一共包含 **2³² 个地址**，全部放进列表内存根本吃不消。游标每次只分配当前输出的字符串，从不物化剩余区间。

## 追问 1：将迭代器限制在 CIDR 网段内

像 `192.168.1.10/30` 这样的 CIDR 前缀固定了高 30 位，留下 2 个主机位。**整个网段**共有 `2^(32 - 30) = 4` 个数值地址：从 `192.168.1.8` 到 `192.168.1.11`。[RFC 4632 将 CIDR 前缀定义为指定长度的有效地址高位](https://www.rfc-editor.org/rfc/rfc4632.html)。

面试时先确认接口约定。*完整网段迭代器*从网络地址 `.8` 开始；*起点到网段末尾迭代器*从传入的 `.10` 开始，到 `.11` 结束。两种设计都合理，但回答的是不同问题。对于完整网段，核心游标方法完全不用改，只需要调整构造函数的边界：

```text
hostBits = ADDRESS_BITS - prefixLength
mask    = (MAX_IP << hostBits) & MAX_IP
network = ip & mask
last    = network | (MAX_IP ^ mask)

current      = network          // full block
endInclusive = last

// Or set current = ip for the start-to-block-end variant.
```

掩码 `mask` 在前缀部分全为 1，在主机部分全为 0。`MAX_IP ^ mask` 正好相反：只在主机位可变化的位上为 1。将它与 `network` 按位或，就得到网段内的最后一个地址。这里 `ADDRESS_BITS` 是 IPv4 的固定位宽 32，`prefixLength` 是输入参数。最后的 `& MAX_IP` 确保 Java `long` 掩码停留在低 32 位内，在 `/0` 时也同样成立。不要在 Java 里写 `1 << 32` 这样的 `int` 移位表达式，它的移位行为并不符合这个公式的含义。

通用前缀长度是 `[0, 32]` 内的**输入变量**，不应写死 `/24` 或 `/30`。`/0` 覆盖整个 IPv4 空间且依然保持惰性，`/32` 只包含一个地址，`/31` 包含两个数值地址。被要求遍历*地址范围*时，不要自动丢弃首尾两个地址：[RFC 3021 明确允许在 IPv4 点对点链路上把这两个地址都用作端点](https://www.rfc-editor.org/rfc/rfc3021.html)。“可用主机地址”是另一套契约，需要单独明确对 `/31`、`/32` 和特殊用途网段的处理策略。

## 追问 2：将思路扩展到 IPv6

核心抽象依然是一个整数游标加一个闭区间上界，只是 IPv6 地址长度为 **128 位**。Java 的 `long` 已经装不下，面试中直接用 `BigInteger` 即可；Python 则可以继续使用内置 `int`。Java 必须把地址字节按无符号数解析，即使用 `new BigInteger(1, bytes)` 而不是 `new BigInteger(bytes)`，否则最高位为 1 的地址会被误读成负数。格式化回 IPv6 字面量前，先补齐到固定的 16 字节宽度。

对于 IPv6 的 CIDR，只需把协议位宽从 32 换成 128，沿用相同的 `network = ip & mask` 和 `last = network | hostMask` 公式即可。最大地址是 `2^128 - 1`。末地址**不是广播地址**：[IPv6 不存在广播地址](https://www.rfc-editor.org/rfc/rfc4291.html)。`/128` 包含一个地址，而 `/0` 在实践中大到根本遍历不完，这更说明必须保持惰性迭代。在 Java 中解析不受信任的 IPv6 字面量时，不要把会触发主机名解析的 API 当作严格的字面量解析器来用。

所有版本最容易栽的坑都是一样的：漏掉闭区间的最后一个地址，或者游标还没来得及表达“已结束”就回绕了。只要把游标建模成足以容纳**最大合法地址加一**的类型，迭代器的其余部分就会一直保持简洁。
