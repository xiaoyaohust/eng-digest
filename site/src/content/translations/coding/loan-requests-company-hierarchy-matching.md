---
title: "跨公司层级匹配贷款请求"
description: "将商户统一归并到顶层母公司，再用精确复合键索引匹配交易，附经验证的 Java 与 Python 实现。"
socialTitle: "跨公司层级匹配贷款请求"
socialDescription: "先一次性解析公司归属层级，再用精确复合键匹配贷款与交易。"
lang: zh-CN
draft: false
---

一笔贷款记录了发起贷款的商户名称，随后的交易记录里出现的却可能是该商户的母公司或同属一个集团的兄弟子公司。直接比较商户字符串会漏掉本应成立的关联。只要先给每家公司赋予唯一的规范身份（它的顶层母公司），整道题就会变得清晰很多。

解法分为两步：先一次性解析整套公司层级，再按决定匹配的字段为贷款建立索引。即便外围接口包含很多数据模型和解析类，核心的请求处理方法依然非常精简。

## 题目

输入给出每家母公司到其直接子公司列表的映射。作为母公司出现的公司本身也可能是另一家公司的子公司：

```text
company_a -> [company_b, company_c]
company_d -> [company_a]
company_x -> [company_y]
```

贷款请求包含字段 `[loan_id, user_id, merchant, amount]`，交易请求包含对应的字段 `[transaction_id, user_id, merchant, amount]`。文本解析不在算法范围内，实现直接接收请求对象。

1. 将每笔贷款存放在其商户对应的顶层母公司名下。
2. 对每笔交易，返回满足匹配规则的所有贷款。

题面保留了一些开放的业务细节，本文采用以下明确契约：

- 层级结构是一片固定森林：每家公司至多有一个直接母公司，沿父指针向上最终必达根节点。重复出现的相同母子边无害。
- 未出现在层级表中的公司视为独立公司，其根节点为自身；没有母公司的公司同样映射到自身。
- 匹配要求同一用户、同一顶层母公司、且金额完全相等，按插入顺序返回所有匹配的贷款。
- 匹配是只读的候选查询，不会锁定、删除或部分偿还贷款。若期间没有新增贷款，重复查询同一笔交易会返回相同的候选列表。
- 贷款 ID 在整个处理器内唯一。重复的贷款 ID 会在改动内部状态前被拒绝，哪怕其他字段完全相同。
- 标识符均为非空、区分大小写的字符串。金额为单一约定单位与币种下的正整数（例如美分），落在有符号 64 位整数范围内，浮点数金额不在本契约之内。

环路或多个不同母公司违背森林假设，因此构造函数会直接拒绝。如果业务确实存在多母公司归属，就需要补充规则来定义按哪个集团（或哪几个集团）匹配，这属于另一类关系模型，下文会讨论。

## 示例：不同商户名称，归属同一集团

```mermaid
flowchart TB
    D[company_d] --> A[company_a]
    A --> B[company_b]
    A --> C[company_c]
    X[company_x] --> Y[company_y]
```

`company_b` 和 `company_c` 最终都解析为 `company_d`，它们的直接母公司 `company_a` 只是中间一层。

<div class="table-scroll" role="region" aria-label="贷款记录及其规范化匹配键" tabindex="0">

| 贷款 | 用户 | 原始商户 | 金额 | 索引键：用户、顶层公司、金额 |
| --- | --- | --- | ---: | --- |
| loan_1 | user_1 | company_b | 100 | user_1, company_d, 100 |
| loan_2 | user_1 | company_d | 200 | user_1, company_d, 200 |
| loan_3 | user_2 | company_c | 100 | user_2, company_d, 100 |
| loan_4 | user_1 | company_y | 300 | user_1, company_x, 300 |
| loan_5 | user_3 | independent_m | 50 | user_3, independent_m, 50 |
| loan_6 | user_1 | company_c | 100 | user_1, company_d, 100 |

</div>

交易 `[txn_1, user_1, company_c, 100]` 解析为 `(user_1, company_d, 100)`，命中的候选是 `loan_1` 和 `loan_6`。`loan_3` 虽然金额和集团相同，但属于另一个用户；`loan_2` 虽然用户和集团都对，但金额不同。

## 算法：预计算顶层母公司，再建精确索引

### 1. 反转层级关系

输入给出的是从母公司指向子公司的方向，而查找顶层母公司需要反过来。建立 `parent[child] = owner`，同时把每个母公司和子公司都收集到已知公司集合里。

如果某个子公司已经记录了另一个不同的母公司，直接拒绝整个层级输入。如果放任后出现的母公司覆盖前者，结果就会依赖映射的遍历顺序。完全相同的重复边则保持原父节点不变。

### 2. 迭代解析每家已知公司

维护 `roots[company]`，只存放已经完成解析的结果。对每一家尚未解析的公司，沿父指针向上走，同时记录当前路径和路径上的活跃节点集合。

终止条件有三种：

- 当前公司没有母公司，它本身就是顶层根节点。
- 当前公司已在 `roots` 中，直接复用此前算好的根节点。
- 当前公司在本次路径的活跃集合中重复出现，说明存在环路，直接报错。

找到根节点后，把当前路径上的每一家公司都统一映射到这个根节点。之后的遍历只要碰到这些已经完成解析的节点就会立刻停止。这就是固定层级上的记忆化（memoization）。解析期间不修改原始直接父节点映射，语义始终清晰。

例如，解析 `company_b` 时沿 `b -> a -> d` 走一遍，把三者都记为 `company_d`。随后解析 `company_c` 只需走 `c -> a`，发现 `a` 已经解析完就直接结束，不必再走到 `d`。这个过程也会校验所有不连通的分量，包括碰巧没有任何请求引用到的部分。

迭代写法可以处理很深的层级链，不受语言递归栈深度限制。这里不需要按秩合并的并查集（union-by-rank）：并查集选出的任意代表元未必是题目要求的真实顶层母公司。

### 3. 用相同的复合键存储和查询

添加贷款时，查出其商户对应的顶层母公司，把不可变的请求对象追加到：

```text
index[(user_id, root_company, amount)] = loans with exactly this key
```

请求对象内部仍保留原始商户名，规范化只作用于索引键，这样调用方拿到的原始信息不会丢失。

查询交易时，用同样的方法构造复合键，并返回对应桶的一份快照副本；没有命中则返回空列表。另外单独维护一个贷款 ID 集合，以便跨桶检测重复贷款 ID。

复合键应当使用结构化对象。用 `|` 拼接字符串做键，一旦某个标识符自身包含 `|` 就会产生歧义。Java 用不可变 record，Python 用元组。因为所有匹配字段都是精确相等，输出顺序又直接由桶内插入顺序决定，所以整个过程不需要排序。

## 正确性说明

每次根节点解析都严格沿着真实的父指针向上走。如果链路停在没有母公司的节点，它就到达了真实的顶层母公司；如果停在已缓存节点，它就到达与那条已完成路径相同的顶层母公司。把这个根节点赋给整条路径上的所有节点后，性质继续成立。活跃路径集合则保证了环路绝不会被误当成已解析状态。

每笔已存贷款恰好落在由其用户、规范化顶层母公司和金额决定的那个桶里。交易查询只返回自己对应桶的内容，因此返回的每笔贷款都同时满足三条匹配条件；反过来，任何满足这三条条件的已存贷款必然拥有相同的键并位于该桶内。因此查询既不会漏掉合格贷款，也不会混入不合格贷款。

向桶尾追加保持了插入顺序，返回副本防止调用方修改列表从而污染后续查询，查询本身及其返回值也不会消费任何贷款。

## Java 实现

需要 Java 17 或更高版本。保存为 `LoanRequestProcessor.java`，执行 `javac LoanRequestProcessor.java` 和 `java LoanRequestProcessor` 运行。

贷款与交易输入共用同一个不可变 `Request` 结构：添加贷款时 `requestId` 为贷款 ID，查询时为交易 ID。处理器包含构造函数和两个请求处理方法，层级解析完整保留在构造函数内部。

```java
import java.util.*;

public class LoanRequestProcessor {
    public record Request(String requestId, String userId, String merchant, long amount) {
        public Request {
            if (requestId == null || requestId.isEmpty()
                    || userId == null || userId.isEmpty()
                    || merchant == null || merchant.isEmpty() || amount <= 0) {
                throw new IllegalArgumentException("Expected nonempty IDs and a positive amount");
            }
        }
    }

    private record MatchKey(String userId, String root, long amount) {}

    private final Map<String, String> roots;
    private final Map<MatchKey, List<Request>> index = new HashMap<>();
    private final Set<String> loanIds = new HashSet<>();

    public LoanRequestProcessor(Map<String, List<String>> hierarchy) {
        if (hierarchy == null) {
            throw new IllegalArgumentException("Hierarchy cannot be null");
        }
        Map<String, String> parent = new HashMap<>();
        Set<String> companies = new HashSet<>();

        // Reverse and validate direct ownership, without changing the input.
        for (var entry : hierarchy.entrySet()) {
            String owner = entry.getKey();
            List<String> children = entry.getValue();
            if (owner == null || owner.isEmpty() || children == null) {
                throw new IllegalArgumentException("Invalid hierarchy entry");
            }
            companies.add(owner);
            for (String child : children) {
                if (child == null || child.isEmpty()) {
                    throw new IllegalArgumentException("Invalid child company");
                }
                companies.add(child);
                String previous = parent.putIfAbsent(child, owner);
                if (previous != null && !previous.equals(owner)) {
                    throw new IllegalArgumentException("A company has multiple parents");
                }
            }
        }

        // Resolve each node once; active nodes belong only to this traversal.
        Map<String, String> resolved = new HashMap<>();
        for (String company : companies) {
            List<String> path = new ArrayList<>();
            Set<String> active = new HashSet<>();
            String current = company;
            while (!resolved.containsKey(current)) {
                if (!active.add(current)) {
                    throw new IllegalArgumentException("Cycle in company hierarchy");
                }
                path.add(current);
                String next = parent.get(current);
                if (next == null) {
                    resolved.put(current, current);
                    break;
                }
                current = next;
            }
            String root = resolved.get(current);
            for (String node : path) {
                resolved.put(node, root);
            }
        }
        roots = Map.copyOf(resolved);
    }

    public void addLoan(Request loan) {
        if (loan == null || loanIds.contains(loan.requestId())) {
            throw new IllegalArgumentException("Null loan or duplicate loan ID");
        }
        String root = roots.getOrDefault(loan.merchant(), loan.merchant());
        MatchKey key = new MatchKey(loan.userId(), root, loan.amount());
        index.computeIfAbsent(key, ignored -> new ArrayList<>()).add(loan);
        loanIds.add(loan.requestId());
    }

    public List<Request> matchTransaction(Request transaction) {
        if (transaction == null) {
            throw new IllegalArgumentException("Transaction cannot be null");
        }
        String root = roots.getOrDefault(transaction.merchant(), transaction.merchant());
        MatchKey key = new MatchKey(transaction.userId(), root, transaction.amount());
        return List.copyOf(index.getOrDefault(key, List.of()));
    }

    public static void main(String[] args) {
        Map<String, List<String>> hierarchy = Map.of(
                "company_a", List.of("company_b", "company_c"),
                "company_d", List.of("company_a"),
                "company_x", List.of("company_y"));
        LoanRequestProcessor processor = new LoanRequestProcessor(hierarchy);

        // Test setup: multiple groups, users, amounts, and an independent merchant.
        List<Request> loans = List.of(
                new Request("loan_1", "user_1", "company_b", 100),
                new Request("loan_2", "user_1", "company_d", 200),
                new Request("loan_3", "user_2", "company_c", 100),
                new Request("loan_4", "user_1", "company_y", 300),
                new Request("loan_5", "user_3", "independent_m", 50),
                new Request("loan_6", "user_1", "company_c", 100));
        for (Request loan : loans) {
            processor.addLoan(loan);
        }

        List<Request> transactions = List.of(
                // Test 1: sibling merchants produce two candidates in insertion order.
                new Request("txn_1", "user_1", "company_c", 100),
                // Test 2: an intermediate parent resolves to the top-level parent.
                new Request("txn_2", "user_1", "company_a", 200),
                // Test 3: a different user matches only that user's loan.
                new Request("txn_3", "user_2", "company_d", 100),
                // Test 4: another tree remains a separate company group.
                new Request("txn_4", "user_1", "company_x", 300),
                // Test 5: an unknown merchant matches itself.
                new Request("txn_5", "user_3", "independent_m", 50),
                // Test 6: the amount must match exactly.
                new Request("txn_6", "user_1", "company_b", 999),
                // Test 7: the user must match exactly.
                new Request("txn_7", "missing_user", "company_c", 100),
                // Test 8: equal user and amount do not bridge different roots.
                new Request("txn_8", "user_1", "company_x", 100));
        for (Request transaction : transactions) {
            System.out.println(transaction.requestId() + " -> "
                    + processor.matchTransaction(transaction).stream()
                            .map(Request::requestId).toList());
        }

        // Test 9: lookup does not consume candidates.
        System.out.println("Repeat txn_1 -> " + processor.matchTransaction(transactions.get(0))
                .stream().map(Request::requestId).toList());

        // Test 10: a duplicate loan ID is rejected.
        try {
            processor.addLoan(loans.get(0));
        } catch (IllegalArgumentException expected) {
            System.out.println("Duplicate loan ID -> rejected");
        }

        // Test 11: a cycle has no top-level company under this contract.
        try {
            new LoanRequestProcessor(Map.of("a", List.of("b"), "b", List.of("a")));
        } catch (IllegalArgumentException expected) {
            System.out.println("Cycle -> rejected");
        }

        // Test 12: two distinct parents require a different ownership policy.
        try {
            new LoanRequestProcessor(Map.of("a", List.of("c"), "b", List.of("c")));
        } catch (IllegalArgumentException expected) {
            System.out.println("Multiple parents -> rejected");
        }
    }
}
```

## Python 实现

需要 Python 3.9 或更高版本，仅依赖标准库。保存为 `loan_request_processor.py`，执行 `python loan_request_processor.py` 运行。

不可变 `Request` 保存字符串与整数，返回的列表是独立副本，修改它不会影响内部存储的贷款。构造函数复制层级信息并将解析完成的根节点表私有保存。

```python
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    request_id: str
    user_id: str
    merchant: str
    amount: int

    def __post_init__(self):
        if any(not isinstance(value, str) or not value
               for value in (self.request_id, self.user_id, self.merchant)):
            raise ValueError("Expected nonempty string IDs")
        if type(self.amount) is not int or not 0 < self.amount <= (1 << 63) - 1:
            raise ValueError("Amount must be a positive signed 64-bit integer")


class LoanRequestProcessor:
    def __init__(self, hierarchy):
        if not isinstance(hierarchy, Mapping):
            raise ValueError("Hierarchy must be a mapping")
        parent = {}
        companies = set()

        # Reverse and validate direct ownership, without changing the input.
        for owner, children in hierarchy.items():
            if (not isinstance(owner, str) or not owner
                    or not isinstance(children, (list, tuple))):
                raise ValueError("Invalid hierarchy entry")
            companies.add(owner)
            for child in children:
                if not isinstance(child, str) or not child:
                    raise ValueError("Invalid child company")
                companies.add(child)
                if child in parent and parent[child] != owner:
                    raise ValueError("A company has multiple parents")
                parent[child] = owner

        # Resolve each node once; active nodes belong only to this traversal.
        resolved = {}
        for company in companies:
            path = []
            active = set()
            current = company
            while current not in resolved:
                if current in active:
                    raise ValueError("Cycle in company hierarchy")
                active.add(current)
                path.append(current)
                if current not in parent:
                    resolved[current] = current
                    break
                current = parent[current]
            root = resolved[current]
            for node in path:
                resolved[node] = root

        self._roots = resolved
        self._index = {}
        self._loan_ids = set()

    def add_loan(self, loan):
        if not isinstance(loan, Request) or loan.request_id in self._loan_ids:
            raise ValueError("Invalid loan or duplicate loan ID")
        root = self._roots.get(loan.merchant, loan.merchant)
        key = (loan.user_id, root, loan.amount)
        self._index.setdefault(key, []).append(loan)
        self._loan_ids.add(loan.request_id)

    def match_transaction(self, transaction):
        if not isinstance(transaction, Request):
            raise ValueError("Invalid transaction")
        root = self._roots.get(transaction.merchant, transaction.merchant)
        key = (transaction.user_id, root, transaction.amount)
        return list(self._index.get(key, ()))


def main():
    hierarchy = {
        "company_a": ["company_b", "company_c"],
        "company_d": ["company_a"],
        "company_x": ["company_y"],
    }
    processor = LoanRequestProcessor(hierarchy)

    # Test setup: multiple groups, users, amounts, and an independent merchant.
    loans = [
        Request("loan_1", "user_1", "company_b", 100),
        Request("loan_2", "user_1", "company_d", 200),
        Request("loan_3", "user_2", "company_c", 100),
        Request("loan_4", "user_1", "company_y", 300),
        Request("loan_5", "user_3", "independent_m", 50),
        Request("loan_6", "user_1", "company_c", 100),
    ]
    for loan in loans:
        processor.add_loan(loan)

    transactions = [
        # Test 1: sibling merchants produce two candidates in insertion order.
        Request("txn_1", "user_1", "company_c", 100),
        # Test 2: an intermediate parent resolves to the top-level parent.
        Request("txn_2", "user_1", "company_a", 200),
        # Test 3: a different user matches only that user's loan.
        Request("txn_3", "user_2", "company_d", 100),
        # Test 4: another tree remains a separate company group.
        Request("txn_4", "user_1", "company_x", 300),
        # Test 5: an unknown merchant matches itself.
        Request("txn_5", "user_3", "independent_m", 50),
        # Test 6: the amount must match exactly.
        Request("txn_6", "user_1", "company_b", 999),
        # Test 7: the user must match exactly.
        Request("txn_7", "missing_user", "company_c", 100),
        # Test 8: equal user and amount do not bridge different roots.
        Request("txn_8", "user_1", "company_x", 100),
    ]
    for transaction in transactions:
        ids = ", ".join(loan.request_id for loan in processor.match_transaction(transaction))
        print(f"{transaction.request_id} -> [{ids}]")

    # Test 9: lookup does not consume candidates.
    ids = ", ".join(loan.request_id for loan in processor.match_transaction(transactions[0]))
    print(f"Repeat txn_1 -> [{ids}]")

    # Test 10: a duplicate loan ID is rejected.
    try:
        processor.add_loan(loans[0])
    except ValueError:
        print("Duplicate loan ID -> rejected")

    # Test 11: a cycle has no top-level company under this contract.
    try:
        LoanRequestProcessor({"a": ["b"], "b": ["a"]})
    except ValueError:
        print("Cycle -> rejected")

    # Test 12: two distinct parents require a different ownership policy.
    try:
        LoanRequestProcessor({"a": ["c"], "b": ["c"]})
    except ValueError:
        print("Multiple parents -> rejected")


if __name__ == "__main__":
    main()
```

## 预期输出

两份程序经过编译或运行，输出如下：

```text
txn_1 -> [loan_1, loan_6]
txn_2 -> [loan_2]
txn_3 -> [loan_3]
txn_4 -> [loan_4]
txn_5 -> [loan_5]
txn_6 -> []
txn_7 -> []
txn_8 -> []
Repeat txn_1 -> [loan_1, loan_6]
Duplicate loan ID -> rejected
Cycle -> rejected
Multiple parents -> rejected
```

## 复杂度分析

设 `V` 为层级输入中不同公司的总数，`E` 为列出的母子关系条数（包含重复项），`L` 为已存贷款总数，`K` 为单次查询返回的候选贷款数。将长度有界的标识符与定宽金额视为常数大小键。

<div class="table-scroll" role="region" aria-label="层级预处理与请求匹配复杂度" tabindex="0">

| 操作 | 期望时间 | 原因 |
| --- | --- | --- |
| 构造处理器 | O(V + E) | 读遍所有关系；每家尚未解析的公司至多被解析一次 |
| 添加一笔贷款 | 均摊 O(1) | 查缓存得到根节点、检查 ID 唯一性，并追加到对应桶 |
| 匹配一笔交易 | O(1 + K) | 定位单个桶并拷贝其中的 K 条候选 |
| 处理器常驻空间 | O(V + L) | 根节点映射、贷款 ID 集合与索引中的请求引用 |
| 单次返回快照 | O(K) | 返回结果使用独立的列表存储 |

</div>

构造期间的临时直接父映射、当前路径和活跃集合共占用 O(V) 空间。每家公司在被缓存之前至多进入一次未解析路径，已经解析过的起点直接跳过，因此后续请求绝不会重复做整条深链遍历。

在构造处理器、添加 `L` 笔贷款并处理 `Q` 次查询（累计返回 `T` 条候选）的整个过程中，期望总时间为 O(V + E + L + Q + T)。这是输出敏感的：返回 `K` 条引用本身至少需要 O(K) 工作量，读入校验层级以及处理每条请求也都需要与输入规模成正比的时间。

哈希表开销属于期望上界，并非对任意标识符分布的最坏保证，[Java HashMap 文档](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/HashMap.html)说明了相关哈希分布假设。如果字符串长度无界，还需计入哈希计算、相等比较和字符存储开销。查询未知商户不会向根节点表新增条目，也不会创建空索引桶。

## 变体与实现边界

**每笔交易只匹配并消费一笔贷款。** 如果规则要求选出并消耗最早的一笔合格贷款，在每个精确键桶里改用队列即可。从数组列表头部删除是线性时间，而 Java 的 `ArrayDeque` 或 Python 的 `deque` 支持高效的端头操作。消耗式匹配还需要定义交易重放策略。返回所有候选、选定一笔以及执行还款是三类独立操作。

**部分还款或阈值金额匹配。** 如果交易可以匹配更大的未结余额，按精确金额做哈希就不再适用。需要先明确是优先挑最小的足够余额、跨多笔贷款拆分，还是按创建顺序扣减，再选择支持该查询与更新的索引结构。精确匹配实现无法仅凭请求字段猜出这些业务选择。

**多母公司或归属关系变动。** 存在多个母公司的层级可能导出多个候选根节点，或者需要单独定义规范集团；在确定索引键之前必须先商定这条规则。如果公司归属会动态变化，就必须重建根节点映射并一致地重建所有已存贷款的索引；只更新父节点表会让旧桶留在过期键下。本文实现刻意没有提供层级重置方法。

当前处理器是单线程、纯内存的。生产服务还需要在去重检查、插入与消耗式匹配之间做并发协调，并引入持久化与归属版本策略。但这些工程问题并不改变这道面试题的核心操作：先把两端按同一套规则规范化，再比较完整的匹配键。

## 实现参考

- [Java HashMap](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/HashMap.html)：说明基本操作的期望时间开销及并发同步要求。
- [Java List.copyOf](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/List.html#copyOf(java.util.Collection))：返回不可修改的列表快照，同时请求 record 本身也只包含不可变字段。
- [Python dataclasses: frozen instances](https://docs.python.org/3.9/library/dataclasses.html#frozen-instances)：解释请求模型所使用的不可变赋值限制。
