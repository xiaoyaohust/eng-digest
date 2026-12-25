---
title: "用异步消息统计分布式树的节点总数"
description: "用 Java 与 Python 实现消息数最优的分布式树节点统计，涵盖请求隔离、重复抑制、超时重试以及拓扑导出等面试追问。"
socialTitle: "异步消息统计分布式树节点"
socialDescription: "分布式后序聚合：按请求 ID 隔离状态，实现去重、重试与并发统计。"
lang: zh-CN
draft: false
---

## 题目

一个网络按有根树组织。每个节点代表一台机器，只知道自己的 ID 以及直接子节点的 ID。给定一个根节点和一条异步消息发送接口：

```text
sendAsyncMessage(nodeId, message)
```

实现 `receiveMessage(fromNodeId, message)`，使根节点最终能够得到以自己为根的子树节点总数（包含自身）。节点不能直接读取其他机器的子节点列表，也不能直接调用对方的方法，所有通信都必须通过消息完成。

后续追问包括：导出树拓扑、处理故障与重试、支持并发请求，以及编写可运行的异步传输层测试。

计数解法假定网络是一棵有限、静态、节点 ID 唯一的树。从内部节点发起的查询统计的是该节点的子树，单个节点返回 1。如果根节点能够到达所有节点，子树节点数就是整个网络的节点总数；断开连接的机器则需要额外的根节点或成员关系信息。

代码接受任意整数 ID 以及由调用方传入的拓扑、超时时间、重试间隔和并发配置。示例中的 6 个节点只是测试数据，并未写死在算法中。

## 核心算法：请求向下，汇总向上

每个节点计算：

```text
subtreeCount = 1 + sum(childSubtreeCounts)
```

内部节点向每个子节点发送请求，然后等待它们的响应。叶子节点立刻回复 1。一旦内部节点收齐所有子节点的汇总结果，就把自己的总数发回给调用方，根节点最终把总数返回给客户端。

在下面的例子中，节点 2 收到两个 1 后返回 3，节点 3 收到一个 1 后返回 2，根节点计算出 `1 + 3 + 2 = 6`。

```mermaid
flowchart BT
    N4["节点 4：1"] -->|"RESPONSE: 1"| N2["节点 2：1 + 1 + 1 = 3"]
    N5["节点 5：1"] -->|"RESPONSE: 1"| N2
    N6["节点 6：1"] -->|"RESPONSE: 1"| N3["节点 3：1 + 1 = 2"]
    N2 -->|"RESPONSE: 3"| N1["根节点 1：1 + 3 + 2 = 6"]
    N3 -->|"RESPONSE: 2"| N1
```

在图中响应向上汇聚之前，请求沿着同样的边向下分发。整个过程就是一次分布式后序遍历。由于加法与顺序无关，子节点的响应可以按任意顺序到达。

## 协议与状态设计

消息分为三种类型：

- `REQUEST(requestId)`：计算该子树的节点数。
- `RESPONSE(requestId, count)`：返回精确的子树节点数。
- `FAILED(requestId)`：该子树未能在截止时间内完成，附带的任何部分计数都会被忽略。

每个节点维护两张表：

```text
active[requestId] = {
    caller,
    pendingChildren,
    partialCount = 1,
    localDeadline
}

completed[requestId] = cached response or failure
```

必须在发送任何子请求之前，先把完整的待响应子节点集合初始化完毕。否则响应较快的子节点可能在父节点登记完等待列表之前就把结果发回来了。

收到响应时，先检查发送方是否仍在待响应集合中；若在，将其移除并累加计数。重复或意料之外的发送方不会产生任何影响。只有当待响应集合为空时，当前节点才算完成。

收到重复请求分两种情况：如果该请求正在进行中，保持状态不变；如果该请求已经完成，就重新发送缓存的结果。如果简单丢弃已完成请求的重复消息，原始响应丢失时就无法恢复。

请求 ID 标识一次逻辑操作及其选定的根节点。重试沿用同一个 ID，独立的查询使用不同的 ID。在线上服务中，这类 ID 通常由客户端生成（例如使用 UUID）；本文测试使用便于阅读的描述性 ID。

## 并发控制与故障处理

两次查询可能在节点 2 上同时重叠：一次统计整棵树，另一次只统计节点 2 的子树。前者的结果要发给节点 1，后者的结果要直接发给客户端。节点在拓扑上只有一个父节点，但在不同的请求上下文里会有不同的调用方。

按请求 ID 建索引的映射表可以防止不同请求互相覆盖，但并不能阻止同一个请求下两个子节点的响应发生竞态。Java 版本按节点粒度对完整状态转移加锁；Python 版本中所有回调都在同一个事件循环里运行且不包含 `await`，因此回调不会打断彼此的状态转移。

超时重试只针对尚未回复的子节点。每个节点维护本地单调截止时间，客户端也会限制总等待时间。如果消息只是暂时丢失，重试可以取回已缓存的响应；如果通信持续不可达，查询会报告超时或向上传播失败。

超时只能证明操作没有完成，不能证明失联子树为空。统计所有已配置节点与只统计当前可达节点是两种不同的需求，面试时要和面试官确认需要哪一种语义。

## Java 实现

把代码保存为 `DistributedTreeCount.java`，使用 Java 17 或更高版本运行：

```text
javac DistributedTreeCount.java
java DistributedTreeCount
```

`Node` 类包含三个核心方法：接收消息、结束一次计算、重试待响应子节点。`Network` 类提供本地测试传输层，使用可配置的工作线程池做延迟投递，节点绝不会在工作线程内阻塞等待子节点。

这里的传输层显式传入发送方 ID。在原始双参数 API 的真实实现中，发送方由当前节点的连接或邮箱上下文提供。

```java
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public class DistributedTreeCount {
    enum Kind { REQUEST, RESPONSE, FAILED }

    record Message(String requestId, Kind kind, long count) {}

    interface DropRule {
        boolean drop(Integer from, Integer to, Message message);
    }

    static final class State {
        final Integer parent;
        final Set<Integer> pending;
        final long deadline;
        long count = 1;

        State(Integer parent, List<Integer> children, long timeoutMillis) {
            this.parent = parent;
            this.pending = new HashSet<>(children);
            this.deadline = System.nanoTime()
                    + TimeUnit.MILLISECONDS.toNanos(timeoutMillis);
        }
    }

    static final class Node {
        final int id;
        final List<Integer> children;
        final Network network;
        final Map<String, State> active = new HashMap<>();
        final Map<String, Message> completed = new HashMap<>();

        Node(int id, List<Integer> children, Network network) {
            this.id = id;
            this.children = List.copyOf(children);
            this.network = network;
        }

        synchronized void receiveMessage(Integer from, Message message) {
            if (network.closed) {
                return;
            }
            String requestId = message.requestId();
            State state;

            if (message.kind() == Kind.REQUEST) {
                // A completed retry gets the original response.
                Message cached = completed.get(requestId);
                if (cached != null) {
                    network.sendAsyncMessage(id, from, cached);
                    return;
                }
                if (active.containsKey(requestId)) {
                    return;
                }

                // Install all pending children before sending any request.
                state = new State(from, children, network.timeoutMillis);
                active.put(requestId, state);
                for (int child : children) {
                    network.sendAsyncMessage(id, child, message);
                }
                if (!state.pending.isEmpty()) {
                    network.timer.schedule(() -> retryPending(requestId),
                            network.retryMillis, TimeUnit.MILLISECONDS);
                }
            } else {
                state = active.get(requestId);
                // Removing the sender also deduplicates its response.
                if (state == null || !state.pending.remove(from)) {
                    return;
                }
                if (message.kind() == Kind.FAILED) {
                    finish(requestId, state, Kind.FAILED);
                    return;
                }
                state.count = Math.addExact(state.count, message.count());
            }

            // Leaves finish immediately; internal nodes finish after all replies.
            if (state.pending.isEmpty()) {
                finish(requestId, state, Kind.RESPONSE);
            }
        }

        void finish(String requestId, State state, Kind kind) {
            // Called only while holding this node's monitor.
            Message response = new Message(requestId, kind, state.count);
            active.remove(requestId);
            completed.put(requestId, response);
            network.sendAsyncMessage(id, state.parent, response);
        }

        synchronized void retryPending(String requestId) {
            State state = active.get(requestId);
            if (state == null || network.closed) {
                return;
            }
            if (System.nanoTime() >= state.deadline) {
                finish(requestId, state, Kind.FAILED);
                return;
            }
            // Retry only missing children, keeping the same logical request ID.
            Message request = new Message(requestId, Kind.REQUEST, 0);
            for (int child : state.pending) {
                network.sendAsyncMessage(id, child, request);
            }
            network.timer.schedule(() -> retryPending(requestId),
                    network.retryMillis, TimeUnit.MILLISECONDS);
        }
    }

    record Query(int rootId, CompletableFuture<Long> future) {}

    static final class Network implements AutoCloseable {
        final Map<Integer, Node> nodes = new HashMap<>();
        final ConcurrentMap<String, Query> queries = new ConcurrentHashMap<>();
        final ExecutorService workers;
        final ScheduledExecutorService timer;
        final long timeoutMillis;
        final long retryMillis;
        final int deliveryCopies;
        final DropRule dropRule;
        volatile boolean closed;

        Network(Map<Integer, List<Integer>> topology, int workerCount,
                long timeoutMillis, long retryMillis, int deliveryCopies,
                DropRule dropRule) {
            if (workerCount <= 0 || timeoutMillis <= 0 || retryMillis <= 0
                    || deliveryCopies <= 0) {
                throw new IllegalArgumentException("Configuration must be positive");
            }
            // Validate registration; the input is assumed to be a static tree/forest.
            for (List<Integer> children : topology.values()) {
                if (new HashSet<>(children).size() != children.size()
                        || !topology.keySet().containsAll(children)) {
                    throw new IllegalArgumentException("Invalid child list");
                }
            }
            this.timeoutMillis = timeoutMillis;
            this.retryMillis = retryMillis;
            this.deliveryCopies = deliveryCopies;
            this.dropRule = dropRule;
            workers = Executors.newFixedThreadPool(workerCount);
            timer = Executors.newSingleThreadScheduledExecutor();
            topology.forEach((id, children) ->
                    nodes.put(id, new Node(id, children, this)));
        }

        void sendAsyncMessage(Integer from, Integer to, Message message) {
            if (closed || dropRule.drop(from, to, message)) {
                return;
            }
            // Enqueue delivery; never invoke another node inline.
            for (int copy = 0; copy < deliveryCopies; copy++) {
                workers.execute(() -> {
                    if (closed) {
                        return;
                    }
                    if (to == null) {
                        Query query = queries.get(message.requestId());
                        if (query != null) {
                            if (message.kind() == Kind.FAILED) {
                                query.future().completeExceptionally(
                                        new TimeoutException("Subtree did not finish"));
                            } else {
                                query.future().complete(message.count());
                            }
                        }
                    } else {
                        nodes.get(to).receiveMessage(from, message);
                    }
                });
            }
        }

        CompletableFuture<Long> countNodes(int rootId, String requestId) {
            if (closed || !nodes.containsKey(rootId) || requestId == null
                    || requestId.isBlank()) {
                throw new IllegalArgumentException("Invalid query");
            }
            Query fresh = new Query(rootId, new CompletableFuture<>());
            Query existing = queries.putIfAbsent(requestId, fresh);
            if (existing != null) {
                if (existing.rootId() != rootId) {
                    throw new IllegalArgumentException("Request ID belongs to another root");
                }
                return existing.future();
            }
            fresh.future().orTimeout(timeoutMillis, TimeUnit.MILLISECONDS);
            sendAsyncMessage(null, rootId, new Message(requestId, Kind.REQUEST, 0));
            return fresh.future();
        }

        public void close() {
            closed = true;
            // Let in-progress node transitions finish before stopping their timers.
            for (Node node : nodes.values()) {
                synchronized (node) {
                    node.active.clear();
                }
            }
            timer.shutdownNow();
            workers.shutdownNow();
            queries.values().forEach(query -> query.future().cancel(false));
        }
    }

    public static void main(String[] args) throws Exception {
        int workerCount = 4;
        long timeoutMillis = 2000;
        long retryMillis = 20;
        DropRule noLoss = (from, to, message) -> false;
        Map<Integer, List<Integer>> tree = Map.of(
                1, List.of(2, 3), 2, List.of(4, 5), 3, List.of(6),
                4, List.of(), 5, List.of(), 6, List.of());

        try (Network network = new Network(tree, workerCount,
                timeoutMillis, retryMillis, 1, noLoss)) {
            // Test 1: The entire example tree contains six nodes.
            System.out.println("Whole tree: " + network.countNodes(1, "whole").get());

            // Test 2: Node 2 and its two children form a three-node subtree.
            System.out.println("Subtree: " + network.countNodes(2, "subtree").get());

            // Test 3: A leaf counts itself.
            System.out.println("Leaf: " + network.countNodes(4, "leaf").get());

            // Test 4: Start both queries before waiting; node 2 participates in both.
            CompletableFuture<Long> whole = network.countNodes(1, "overlap-whole");
            CompletableFuture<Long> subtree = network.countNodes(2, "overlap-subtree");
            System.out.println("Overlapping requests: " + whole.get() + ", " + subtree.get());
        }

        // Test 5: Drop one leaf reply and duplicate all delivered messages.
        AtomicBoolean dropped = new AtomicBoolean();
        DropRule loseFirstReply = (from, to, message) ->
                message.kind() == Kind.RESPONSE
                && Objects.equals(from, 4) && Objects.equals(to, 2)
                && dropped.compareAndSet(false, true);
        int deliveryCopies = 2;
        try (Network network = new Network(tree, workerCount,
                timeoutMillis, retryMillis, deliveryCopies, loseFirstReply)) {
            System.out.println("Retry + duplicates: " + network.countNodes(1, "retry").get());
            if (!dropped.get()) {
                throw new AssertionError("The loss injection did not run");
            }

            // Test 6: Replay a completed request through the message transport.
            network.sendAsyncMessage(null, 1, new Message("retry", Kind.REQUEST, 0));
            System.out.println("Replay completed request: "
                    + network.countNodes(1, "retry").get());
        }

        // Test 7: Negative IDs are valid; null identifies the external client.
        try (Network network = new Network(Map.of(-7, List.of()), workerCount,
                timeoutMillis, retryMillis, 1, noLoss)) {
            System.out.println("Single node with a negative ID: "
                    + network.countNodes(-7, "single").get());
        }

        // Test 8: Chain length is an input variable, not part of the algorithm.
        int chainLength = 40;
        Map<Integer, List<Integer>> chain = new HashMap<>();
        for (int id = 0; id < chainLength; id++) {
            chain.put(id, id + 1 < chainLength ? List.of(id + 1) : List.of());
        }
        try (Network network = new Network(chain, workerCount,
                timeoutMillis, retryMillis, 1, noLoss)) {
            System.out.println("Chain of " + chainLength + " nodes: "
                    + network.countNodes(0, "chain").get());
        }

        // Test 9: A permanently unreachable subtree cannot yield an exact count.
        long failureTimeoutMillis = 150;
        DropRule loseChildRequests = (from, to, message) ->
                message.kind() == Kind.REQUEST && Objects.equals(to, 2);
        try (Network network = new Network(tree, workerCount,
                failureTimeoutMillis, retryMillis, 1, loseChildRequests)) {
            try {
                network.countNodes(1, "failure").get();
                throw new AssertionError("Expected a timeout");
            } catch (ExecutionException error) {
                if (!(error.getCause() instanceof TimeoutException)) {
                    throw error;
                }
                System.out.println("Permanent failure: timeout");
            }
        }
    }
}
```

客户端截止时间使用 [Java 的 `CompletableFuture.orTimeout`](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/concurrent/CompletableFuture.html)。已完成的查询 Future 在本次测试会话内保持缓存，因此用相同的根节点和请求 ID 重复查询会返回原有结果。

## Python 实现

Python 版本需要 Python 3.9 或更高版本，使用 `asyncio` 排队投递消息回调并调度重试。[`loop.call_soon`](https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.call_soon) 把回调推迟到事件循环的后续迭代中执行，无需为每个节点开一个线程即可实现异步投递。

客户端的完成状态检查放在投递回调内部。如果在入队前检查，两条重复到达的响应就可能同时把完成操作排入队列。

```python
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Message:
    request_id: str
    kind: str
    count: int = 0


@dataclass
class State:
    parent: int | None
    pending: set[int]
    deadline: float
    count: int = 1
    timer: asyncio.TimerHandle | None = field(default=None, repr=False)


class Node:
    def __init__(self, node_id, children, network):
        self.node_id = node_id
        self.children = tuple(children)
        self.network = network
        self.active = {}
        self.completed = {}

    def receiveMessage(self, from_node_id, message):
        request_id = message.request_id
        if message.kind == "REQUEST":
            # Replays after completion return the cached response.
            if request_id in self.completed:
                self.network.sendAsyncMessage(
                    self.node_id, from_node_id, self.completed[request_id]
                )
                return
            if request_id in self.active:
                return

            # Install every pending child before any asynchronous delivery.
            state = State(
                from_node_id, set(self.children),
                self.network.loop.time() + self.network.timeout
            )
            self.active[request_id] = state
            for child in self.children:
                self.network.sendAsyncMessage(self.node_id, child, message)
            if state.pending:
                state.timer = self.network.loop.call_later(
                    self.network.retry_interval, self.retryPending, request_id
                )
        else:
            state = self.active.get(request_id)
            if state is None or from_node_id not in state.pending:
                return
            state.pending.remove(from_node_id)
            if message.kind == "FAILED":
                self.finish(request_id, state, "FAILED")
                return
            state.count += message.count

        if not state.pending:
            self.finish(request_id, state, "RESPONSE")

    def finish(self, request_id, state, kind):
        # All handlers run serially on the same event loop without await.
        response = Message(request_id, kind, state.count)
        del self.active[request_id]
        if state.timer is not None:
            state.timer.cancel()
        self.completed[request_id] = response
        self.network.sendAsyncMessage(self.node_id, state.parent, response)

    def retryPending(self, request_id):
        state = self.active.get(request_id)
        if state is None or self.network.closed:
            return
        if self.network.loop.time() >= state.deadline:
            self.finish(request_id, state, "FAILED")
            return
        request = Message(request_id, "REQUEST")
        for child in state.pending:
            self.network.sendAsyncMessage(self.node_id, child, request)
        state.timer = self.network.loop.call_later(
            self.network.retry_interval, self.retryPending, request_id
        )


class Network:
    def __init__(self, topology, timeout, retry_interval,
                 delivery_copies=1, drop_rule=None):
        if timeout <= 0 or retry_interval <= 0 or delivery_copies <= 0:
            raise ValueError("Configuration must be positive")
        # Registration checks; a static tree/forest is an input precondition.
        for children in topology.values():
            if len(set(children)) != len(children) or any(
                child not in topology for child in children
            ):
                raise ValueError("Invalid child list")
        self.loop = asyncio.get_running_loop()
        self.timeout = timeout
        self.retry_interval = retry_interval
        self.delivery_copies = delivery_copies
        self.drop_rule = drop_rule
        self.closed = False
        self.queries = {}
        self.nodes = {
            node_id: Node(node_id, children, self)
            for node_id, children in topology.items()
        }

    def sendAsyncMessage(self, from_node_id, to_node_id, message):
        if self.closed or (
            self.drop_rule and self.drop_rule(from_node_id, to_node_id, message)
        ):
            return
        # Queue a callback; its completion check runs at delivery time.
        def deliver():
            if self.closed:
                return
            if to_node_id is None:
                query = self.queries.get(message.request_id)
                if query is not None and not query[1].done():
                    if message.kind == "FAILED":
                        query[1].set_exception(TimeoutError("Subtree did not finish"))
                    else:
                        query[1].set_result(message.count)
            else:
                self.nodes[to_node_id].receiveMessage(from_node_id, message)

        for _ in range(self.delivery_copies):
            self.loop.call_soon(deliver)

    def countNodes(self, root_id, request_id):
        if self.closed or root_id not in self.nodes or not isinstance(
            request_id, str
        ) or not request_id.strip():
            raise ValueError("Invalid query")
        if request_id in self.queries:
            original_root, future, _ = self.queries[request_id]
            if original_root != root_id:
                raise ValueError("Request ID belongs to another root")
            return future

        future = self.loop.create_future()
        # An expired deadline is an explicit failure, never a partial count.
        deadline = self.loop.call_later(
            self.timeout,
            lambda: None if future.done() else future.set_exception(
                TimeoutError("Query deadline expired")
            )
        )
        future.add_done_callback(lambda _: deadline.cancel())
        self.queries[request_id] = (root_id, future, deadline)
        self.sendAsyncMessage(None, root_id, Message(request_id, "REQUEST"))
        return future

    def close(self):
        self.closed = True
        for _, future, deadline in self.queries.values():
            deadline.cancel()
            if not future.done():
                future.cancel()
        for node in self.nodes.values():
            for state in node.active.values():
                if state.timer is not None:
                    state.timer.cancel()


async def main():
    timeout = 2.0
    retry_interval = 0.02
    tree = {1: [2, 3], 2: [4, 5], 3: [6], 4: [], 5: [], 6: []}
    network = Network(tree, timeout, retry_interval)
    try:
        # Test 1: Count all six nodes in the example tree.
        print("Whole tree:", await network.countNodes(1, "whole"))

        # Test 2: Count node 2 and its two children.
        print("Subtree:", await network.countNodes(2, "subtree"))

        # Test 3: A leaf counts itself.
        print("Leaf:", await network.countNodes(4, "leaf"))

        # Test 4: Both queries start before either is awaited.
        whole = network.countNodes(1, "overlap-whole")
        subtree = network.countNodes(2, "overlap-subtree")
        first, second = await asyncio.gather(whole, subtree)
        print(f"Overlapping requests: {first}, {second}")
    finally:
        network.close()

    # Test 5: Drop one reply and duplicate every delivered message.
    dropped = False

    def lose_first_reply(from_id, to_id, message):
        nonlocal dropped
        if not dropped and message.kind == "RESPONSE" and from_id == 4 and to_id == 2:
            dropped = True
            return True
        return False

    delivery_copies = 2
    network = Network(tree, timeout, retry_interval, delivery_copies, lose_first_reply)
    try:
        print("Retry + duplicates:", await network.countNodes(1, "retry"))
        assert dropped, "The loss injection did not run"

        # Test 6: Replay the completed request through the transport.
        network.sendAsyncMessage(None, 1, Message("retry", "REQUEST"))
        print("Replay completed request:", await network.countNodes(1, "retry"))
        await asyncio.sleep(0)
    finally:
        network.close()

    # Test 7: None identifies the client, so a negative node ID is valid.
    network = Network({-7: []}, timeout, retry_interval)
    try:
        print("Single node with a negative ID:", await network.countNodes(-7, "single"))
    finally:
        network.close()

    # Test 8: Build a chain using a caller-chosen length.
    chain_length = 40
    chain = {
        node_id: [node_id + 1] if node_id + 1 < chain_length else []
        for node_id in range(chain_length)
    }
    network = Network(chain, timeout, retry_interval)
    try:
        print(f"Chain of {chain_length} nodes:", await network.countNodes(0, "chain"))
    finally:
        network.close()

    # Test 9: Permanently dropped child requests yield no exact result.
    failure_timeout = 0.15
    network = Network(
        tree, failure_timeout, retry_interval,
        drop_rule=lambda from_id, to_id, message:
            message.kind == "REQUEST" and to_id == 2
    )
    try:
        try:
            await network.countNodes(1, "failure")
            raise AssertionError("Expected a timeout")
        except TimeoutError:
            print("Permanent failure: timeout")
    finally:
        network.close()


if __name__ == "__main__":
    asyncio.run(main())
```

## 预期测试输出

两份程序都会实例化网络、调用其方法，并打印：

```text
Whole tree: 6
Subtree: 3
Leaf: 1
Overlapping requests: 6, 3
Retry + duplicates: 6
Replay completed request: 6
Single node with a negative ID: 1
Chain of 40 nodes: 40
Permanent failure: timeout
```

丢包与重复测试会丢弃一条叶子响应，并把其余每条消息都投递两份。携带相同 ID 的重试会取回叶子缓存的结果，而父节点依然只会把该子节点的贡献累加一次。

模拟器需要整棵拓扑来注册机器，但计数协议本身绝不读取这份全局配置：每个节点只根据自己直接子节点的 ID 进行通信。

## 时间、消息数与空间复杂度

设 `N` 为从选定根节点可达的节点数，`H` 为树高。

在不发生重试和重复投递的情况下：

- **总处理开销：O(N)。** 每个节点初始化一次状态，每个子节点的贡献被接受一次，所有子节点列表长度之和为 `N − 1`。
- **树内消息数：2(N − 1)。** 每条边承载一条下行请求和一条上行响应，外加常数次客户端通信。
- **理想通信深度：O(H)。** 子节点并行执行。如果单条消息耗时 `L` 且本地处理耗时可忽略，最长依赖路径约为 `2HL`。有限的线程池、锁竞争或不均匀延迟都会拉长实际耗时。
- **单次查询的协议总状态：O(N)。** 每个节点保存一份简短结果和一个待响应子节点集合，全树待响应条目总数不超过 `N − 1`。拥有 `d` 个子节点的节点在该次查询中占用 O(d + 1) 状态。

对于首次精确计数且没有预存子树大小的场景，每个可达节点都可能影响答案，因此线性总工作量已经达到渐近最优。

如果用 `M` 统计包括重试与重复在内的全部消息投递次数，在常数时间哈希操作、有界 ID 长度和有界计数值的前提下，协议工作量为 O(N + M)。在延迟无界的网络下不存在固定的完成时间上界，由配置的截止时间限制客户端的最长等待。

两份示例程序都会保留完成记录，直到网络对象被销毁。如果处理了 `Q` 次全树查询，保留的协议缓存可能占用 O(QN) 空间，传输队列还会带来额外内存开销。生产实现需要准入限流、背压机制，以及覆盖允许重试窗口的缓存淘汰策略。过早驱逐缓存结果会让迟到的重试触发第二次重复计算。

## 追问：返回整棵树的拓扑结构

同一套协调机制也能生成有序的拓扑字符串：

```text
1(2(4,5),3(6))
```

叶子节点返回自己的 ID。内部节点按子节点 ID 暂存每个子节点的返回字符串，收齐后按原始子节点列表顺序拼接。节点 3 即使先回复，也不能排到节点 2 前面。

反复向上转发完整子树字符串是有代价的：一个后代节点的文本每经过一层祖先就会被复制一次。总序列化和传输字符数可达 O(NH)，在节点 ID 长度有界时，一条链可能需要 O(N²) 工作量。仅仅消息数是线性的，并不意味着字符串拼接版本也是线性的。

如果面试官要求渐近高效的拓扑导出，且任意节点都能通过给定接口直接向根节点发消息，可以增加一条独立的 `ADJACENCY` 上报：

1. 在请求中附带原始根节点 ID。每个被访问到的节点直接向该根节点上报自己的 ID 和有序直接子节点列表。
2. 计数聚合逻辑保持不变。根节点按发送方 ID 对邻接上报去重。
3. 根节点同时等待最终计数 `N` 和恰好 `N` 条不同的邻接上报（包含根节点自身的上报）。上报可能在计数完成后才到达。
4. 用迭代遍历序列化收集到的邻接表，收集片段后一次性拼接。

对于一棵树，这些上报共包含 `N` 个节点 ID 和 `N − 1` 条子引用。该方案只使用 O(N) 条逻辑消息、O(N) 条标识记录以及 O(N + K) 的根节点侧处理开销（`K` 为输出长度）。如果底层传输不提供直达寻址，物理路由可能会增加跳数。

为了保证可靠导出，需要逐条确认邻接上报，并用相同的请求 ID 独立重试。即使根节点已经收齐最终计数，只要还有上报缺失，就必须继续等待或明确报错。

## 追问：节点崩溃与拓扑变化

上面的实现模拟了消息延迟、丢失和重复，状态都保存在内存中，并未覆盖进程丢失内存后的崩溃恢复。

如果要求支持崩溃重启，就必须持久化足以恢复请求上下文、已接收子节点响应和最终结果的状态，或者在保留的不可变拓扑版本下重新计算，并且要在确认对应进度之前先把状态落盘。这样重启后的子节点仍能重放结果，父节点也依然能拒绝重复贡献。

永久性故障会带来另一层限制。如果缺失子树的成员未知且机器永不恢复，就无法从沉默中推断出精确的当前总数。接口要么返回失败，要么在返回部分计数的同时列出未解析的分支，必须明确区分返回的是哪一种结果。

如果查询期间允许增删节点，就需要指定拓扑版本号或一致性快照。否则遍历过程可能会跨代观察到不同版本的树，拼出一个在任何单一时刻都不曾存在过的结果。

## 追问：DAG 或一般图

在有向无环图（DAG）里，共享后代会被子树求和重复计算；在有环图里，节点之间会陷入互相等待。单靠请求 ID 解决不了这两种情况。

遇到树题时，先明确树的假设并使用上述线性聚合。如果追问扩展到一般图，首先要定义如何发现生成树、哪条请求拥有一个新访问的节点，以及已访问边如何确认完成。分布式发现还需要明确的终止规则。一旦所有权规则保证每个可达节点恰好只有一个负责汇总的父节点，同一套聚合协议就可以跑在这棵生成树上。
