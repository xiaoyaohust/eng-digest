---
title: "设计支持快照的版本化社交图"
description: "用逻辑时钟和边的活跃区间支持 O(1) 快照、历史关注查询、好友推荐和快照差异对比。"
socialTitle: "支持快照的版本化社交图"
socialDescription: "用逻辑时钟与边活跃区间实现 O(1) 快照和历史查询。"
lang: zh-CN
draft: false
---

## 题目

设计一个支持以下操作的社交图：

1. `follow(A, B)` 和 `unfollow(A, B)` 更新从 `A` 指向 `B` 的有向关系。
2. `snapshot()` 返回一个 ID，代表调用时刻的整张图。
3. `getFollowing(snapshotId, user)` 返回 `user` 在该快照中关注的所有人。
4. `recommend(snapshotId, user, limit)` 推荐好友的好友。排除用户本人和已关注的人，按共同好友数降序排列，共同好友数相同时按用户 ID 升序排列。
5. `diff(oldSnapshotId, newSnapshotId, user)` 报告哪些出边关注关系被新增或移除。

本文把关注视为**有向边**。如果面试官把好友关系定义为双向互关，只需在两个方向上调用同样的更新操作，快照设计本身不需要改变。

## 核心观察

最直接的做法是在每次调用 `snapshot()` 时深拷贝整张图。实现起来很容易，但对于 `E` 条边和 `S` 个快照，开销是：

- 每次快照 `O(E)` 时间
- 快照总空间 `O(S × E)`

这种做法很浪费，因为大多数相邻快照之间只相差少数几条边。

更合理的做法是维护一个单调递增的逻辑时钟（logical clock）。只有实际生效的 `follow` 或 `unfollow` 才会推进时钟。创建快照不会改动图结构，只记录当前时钟值，并返回它在快照列表中的下标。

每条边记录自己存在过的时间区间。如果 `A` 在时刻 1 关注 `B`，在时刻 5 取消关注，又在时刻 8 重新关注，它的历史记录就是：

```text
A -> B: [1, 5), [8, infinity)
```

在时刻 `T`，当 `start <= T < end` 时，这条边处于活跃状态。左闭右开区间的边界很关键：在取消关注的那个逻辑时刻，这条边必须已经失效。

如果面试明确保证规模极小且固定（例如只有 3 个用户或 5 个槽位），复制一个小型邻接矩阵也许是合理的捷径。但通用解法不应依赖这些具体数字，因此下面的实现支持任意用户 ID、任意数量的快照，以及调用方传入的推荐数量上限。

## 数据结构

```text
currentFollowing[A] = users currently followed by A

history[A][B] = sorted active intervals for edge A -> B

snapshotTimes[snapshotId] = logical time captured by that snapshot
```

`currentFollowing` 让重复关注和无效取消关注都能在 O(1) 时间内直接忽略。`history` 保留了所有历史版本。由于同一条边的活跃区间按时间顺序追加，用二分查找就能定位起点不晚于快照时刻的最后一个区间。

## 各类查询的实现

### 历史关注列表

先把 `snapshotId` 映射为逻辑时刻 `T`。对源用户历史上曾关注过的每一个用户，在其对应边的区间列表上做二分查找；如果命中的区间包含 `T`，就保留这个用户。

### 好友推荐

先读取用户在目标快照下的直接关注集合。对于集合中的每一位直接好友，都在**同一个快照**下读取他的关注集合。统计每个候选人被多少位直接好友指向，排除用户本人和已经直接关注的人。最后按共同好友数降序、用户 ID 升序排序。

常见错误是在回答历史推荐查询时误读了当前图。遍历过程中的每一次查询都必须传入同一个快照 ID。

### 快照差异

分别读取用户在两个快照下的关注集合：

```text
added   = newFollowing - oldFollowing
removed = oldFollowing - newFollowing
```

## Java 实现

下面的实现只对两个结果类型使用了 Java 17 的 record，所有图操作都放在同一个类中。

```java
import java.util.*;

public class VersionedSocialGraph {
    private static final long OPEN = Long.MAX_VALUE;

    private long clock = 0;
    private final List<Long> snapshotTimes = new ArrayList<>();
    private final Map<String, Set<String>> currentFollowing = new HashMap<>();
    private final Map<String, Map<String, List<Interval>>> history = new HashMap<>();

    private static final class Interval {
        final long start;
        long end;

        Interval(long start, long end) {
            this.start = start;
            this.end = end;
        }
    }

    public record Recommendation(String user, int mutualCount) {
        @Override
        public String toString() {
            return user + "(" + mutualCount + ")";
        }
    }

    public record FriendDiff(Set<String> added, Set<String> removed) {
        @Override
        public String toString() {
            return "added=" + added + ", removed=" + removed;
        }
    }

    public void follow(String follower, String followee) {
        checkUser(follower);
        checkUser(followee);

        // Ignore self-follow and duplicate follow operations.
        Set<String> following = currentFollowing.computeIfAbsent(
                follower, ignored -> new HashSet<>());
        if (follower.equals(followee) || following.contains(followee)) {
            return;
        }

        // Open a new active interval for this directed edge.
        clock++;
        following.add(followee);
        history.computeIfAbsent(follower, ignored -> new HashMap<>())
                .computeIfAbsent(followee, ignored -> new ArrayList<>())
                .add(new Interval(clock, OPEN));
    }

    public void unfollow(String follower, String followee) {
        checkUser(follower);
        checkUser(followee);

        // An absent edge is a no-op and must not advance logical time.
        Set<String> following = currentFollowing.get(follower);
        if (following == null || !following.remove(followee)) {
            return;
        }

        // Close the currently open interval at the new logical time.
        clock++;
        List<Interval> intervals = history.get(follower).get(followee);
        intervals.get(intervals.size() - 1).end = clock;
    }

    public int snapshot() {
        snapshotTimes.add(clock);
        return snapshotTimes.size() - 1;
    }

    public Set<String> getFollowing(int snapshotId, String user) {
        checkUser(user);
        if (snapshotId < 0 || snapshotId >= snapshotTimes.size()) {
            throw new IllegalArgumentException("Invalid snapshot id: " + snapshotId);
        }

        // Check each distinct historical outgoing edge at this snapshot time.
        long time = snapshotTimes.get(snapshotId);
        Set<String> result = new TreeSet<>();
        Map<String, List<Interval>> outgoing = history.get(user);
        if (outgoing == null) {
            return result;
        }

        for (Map.Entry<String, List<Interval>> edge : outgoing.entrySet()) {
            if (isActiveAt(edge.getValue(), time)) {
                result.add(edge.getKey());
            }
        }
        return result;
    }

    public List<Recommendation> recommend(int snapshotId, String user, int limit) {
        checkUser(user);
        if (limit < 0) {
            throw new IllegalArgumentException("Limit cannot be negative");
        }

        // Count how many direct friends lead to each eligible candidate.
        Set<String> direct = getFollowing(snapshotId, user);
        Map<String, Integer> scores = new HashMap<>();
        for (String friend : direct) {
            for (String candidate : getFollowing(snapshotId, friend)) {
                if (!candidate.equals(user) && !direct.contains(candidate)) {
                    scores.merge(candidate, 1, Integer::sum);
                }
            }
        }

        // Rank by mutual count descending, then user ID ascending.
        List<Recommendation> result = new ArrayList<>();
        scores.forEach((candidate, score) ->
                result.add(new Recommendation(candidate, score)));
        result.sort(Comparator.comparingInt(Recommendation::mutualCount)
                .reversed()
                .thenComparing(Recommendation::user));

        return new ArrayList<>(result.subList(0, Math.min(limit, result.size())));
    }

    public FriendDiff diff(int oldSnapshotId, int newSnapshotId, String user) {
        Set<String> oldFollowing = getFollowing(oldSnapshotId, user);
        Set<String> newFollowing = getFollowing(newSnapshotId, user);

        // Set difference gives the two directions of change.
        Set<String> added = new TreeSet<>(newFollowing);
        added.removeAll(oldFollowing);
        Set<String> removed = new TreeSet<>(oldFollowing);
        removed.removeAll(newFollowing);
        return new FriendDiff(
                Collections.unmodifiableSet(added),
                Collections.unmodifiableSet(removed));
    }

    private boolean isActiveAt(List<Interval> intervals, long time) {
        int left = 0;
        int right = intervals.size() - 1;
        int candidate = -1;

        // Find the final interval whose start is no later than time.
        while (left <= right) {
            int middle = left + (right - left) / 2;
            if (intervals.get(middle).start <= time) {
                candidate = middle;
                left = middle + 1;
            } else {
                right = middle - 1;
            }
        }
        return candidate >= 0 && time < intervals.get(candidate).end;
    }

    private void checkUser(String user) {
        if (user == null || user.isBlank()) {
            throw new IllegalArgumentException("User cannot be null or blank");
        }
    }

    public static void main(String[] args) {
        VersionedSocialGraph graph = new VersionedSocialGraph();

        graph.follow("Alice", "Bob");
        graph.follow("Alice", "Carol");
        graph.follow("Bob", "Dave");
        graph.follow("Bob", "Erin");
        graph.follow("Bob", "Alice");
        graph.follow("Bob", "Carol");
        graph.follow("Carol", "Dave");
        graph.follow("Carol", "Frank");
        graph.follow("Carol", "Alice");
        int first = graph.snapshot();

        // Test 1: Read the directed following set at the first snapshot.
        System.out.println("Test 1 following: "
                + graph.getFollowing(first, "Alice"));
        // Expected: [Bob, Carol]

        // Test 2: Rank candidates by mutual count, then alphabetically.
        System.out.println("Test 2 recommendations: "
                + graph.recommend(first, "Alice", 10));
        // Expected: [Dave(2), Erin(1), Frank(1)]

        graph.unfollow("Alice", "Carol");
        graph.follow("Alice", "Grace");
        int second = graph.snapshot();

        // Test 3: Later updates do not mutate the old snapshot.
        System.out.println("Test 3 old snapshot: "
                + graph.getFollowing(first, "Alice"));
        // Expected: [Bob, Carol]

        // Test 4: The new snapshot reflects both removal and addition.
        System.out.println("Test 4 new snapshot: "
                + graph.getFollowing(second, "Alice"));
        // Expected: [Bob, Grace]

        // Test 5: Diff reports only changed relationships.
        System.out.println("Test 5 diff: "
                + graph.diff(first, second, "Alice"));
        // Expected: added=[Grace], removed=[Carol]

        graph.follow("Alice", "Carol");
        int third = graph.snapshot();

        // Test 6: Re-follow creates a new interval without changing history.
        System.out.println("Test 6 re-follow: "
                + graph.diff(second, third, "Alice"));
        // Expected: added=[Carol], removed=[]
    }
}
```

## Python 实现

Python 版本采用相同的模型和渐近复杂度。列表里以可变 `[start, end]` 二元组保存区间，这样取消关注时可以在 O(1) 时间内关闭最近一个区间。

```python
from collections import defaultdict
from math import inf


class VersionedSocialGraph:
    def __init__(self):
        self.clock = 0
        self.snapshot_times = []
        self.current_following = defaultdict(set)
        self.history = defaultdict(lambda: defaultdict(list))

    def follow(self, follower: str, followee: str) -> None:
        self._check_user(follower)
        self._check_user(followee)

        # Ignore self-follow and duplicate follow operations.
        if follower == followee or followee in self.current_following[follower]:
            return

        # Open a new active interval for this directed edge.
        self.clock += 1
        self.current_following[follower].add(followee)
        self.history[follower][followee].append([self.clock, inf])

    def unfollow(self, follower: str, followee: str) -> None:
        self._check_user(follower)
        self._check_user(followee)

        # An absent edge is a no-op and must not advance logical time.
        if followee not in self.current_following.get(follower, set()):
            return

        # Close the currently open interval at the new logical time.
        self.clock += 1
        self.current_following[follower].remove(followee)
        self.history[follower][followee][-1][1] = self.clock

    def snapshot(self) -> int:
        self.snapshot_times.append(self.clock)
        return len(self.snapshot_times) - 1

    def get_following(self, snapshot_id: int, user: str) -> list[str]:
        self._check_user(user)
        if snapshot_id < 0 or snapshot_id >= len(self.snapshot_times):
            raise ValueError(f"Invalid snapshot id: {snapshot_id}")

        # Check each distinct historical outgoing edge at this snapshot time.
        time = self.snapshot_times[snapshot_id]
        result = []
        for followee, intervals in self.history.get(user, {}).items():
            if self._is_active_at(intervals, time):
                result.append(followee)
        return sorted(result)

    def recommend(self, snapshot_id: int, user: str, limit: int) -> list[tuple[str, int]]:
        self._check_user(user)
        if limit < 0:
            raise ValueError("Limit cannot be negative")

        # Count how many direct friends lead to each eligible candidate.
        direct = set(self.get_following(snapshot_id, user))
        scores = defaultdict(int)
        for friend in direct:
            for candidate in self.get_following(snapshot_id, friend):
                if candidate != user and candidate not in direct:
                    scores[candidate] += 1

        # Rank by mutual count descending, then user ID ascending.
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        return ranked[:limit]

    def diff(self, old_snapshot_id: int, new_snapshot_id: int, user: str) -> dict:
        old_following = set(self.get_following(old_snapshot_id, user))
        new_following = set(self.get_following(new_snapshot_id, user))

        # Set difference gives the two directions of change.
        return {
            "added": sorted(new_following - old_following),
            "removed": sorted(old_following - new_following),
        }

    def _is_active_at(self, intervals: list[list[float]], time: int) -> bool:
        left, right, candidate = 0, len(intervals) - 1, -1

        # Find the final interval whose start is no later than time.
        while left <= right:
            middle = left + (right - left) // 2
            if intervals[middle][0] <= time:
                candidate = middle
                left = middle + 1
            else:
                right = middle - 1
        return candidate >= 0 and time < intervals[candidate][1]

    @staticmethod
    def _check_user(user: str) -> None:
        if not isinstance(user, str) or not user.strip():
            raise ValueError("User cannot be null or blank")


if __name__ == "__main__":
    graph = VersionedSocialGraph()

    graph.follow("Alice", "Bob")
    graph.follow("Alice", "Carol")
    graph.follow("Bob", "Dave")
    graph.follow("Bob", "Erin")
    graph.follow("Bob", "Alice")
    graph.follow("Bob", "Carol")
    graph.follow("Carol", "Dave")
    graph.follow("Carol", "Frank")
    graph.follow("Carol", "Alice")
    first = graph.snapshot()

    # Test 1: Read the directed following set at the first snapshot.
    print("Test 1 following:", graph.get_following(first, "Alice"))
    # Expected: ['Bob', 'Carol']

    # Test 2: Rank candidates by mutual count, then alphabetically.
    print("Test 2 recommendations:", graph.recommend(first, "Alice", 10))
    # Expected: [('Dave', 2), ('Erin', 1), ('Frank', 1)]

    graph.unfollow("Alice", "Carol")
    graph.follow("Alice", "Grace")
    second = graph.snapshot()

    # Test 3: Later updates do not mutate the old snapshot.
    print("Test 3 old snapshot:", graph.get_following(first, "Alice"))
    # Expected: ['Bob', 'Carol']

    # Test 4: The new snapshot reflects both removal and addition.
    print("Test 4 new snapshot:", graph.get_following(second, "Alice"))
    # Expected: ['Bob', 'Grace']

    # Test 5: Diff reports only changed relationships.
    print("Test 5 diff:", graph.diff(first, second, "Alice"))
    # Expected: {'added': ['Grace'], 'removed': ['Carol']}

    graph.follow("Alice", "Carol")
    third = graph.snapshot()

    # Test 6: Re-follow creates a new interval without changing history.
    print("Test 6 re-follow:", graph.diff(second, third, "Alice"))
    # Expected: {'added': ['Carol'], 'removed': []}
```

## 复杂度分析

设：

- `d(u)` 为 `u` 历史上曾关注过的不同用户数
- `k` 为单条边保存的活跃区间数上限
- `F` 为目标快照中直接好友的数量
- `C` 为推荐候选人数量
- `M` 为实际生效的关注操作总数
- `S` 为快照总数

| 操作 | 时间复杂度 | 原因 |
|---|---:|---|
| `follow` | 均摊 O(1) | 哈希查找、集合插入以及追加一个区间 |
| `unfollow` | 均摊 O(1) | 哈希查找、集合移除以及关闭最后一个区间 |
| `snapshot` | O(1) | 追加一个逻辑时间戳 |
| `getFollowing` | O(d(u) log k) 加结果排序开销 | 检查每条历史出边，并对区间列表做二分查找 |
| `recommend` | O(所访问历史度数之和 + C log C) | 遍历好友的好友、统计候选人得分并排序 |
| `diff` | 两次历史查询加集合差集 | 对比两个物化后的关注集合 |

总存储空间为 O(M + S)：每次生效的关注操作创建一个区间，每次快照只存一个时间戳。当前图和历史索引都落在这一界内。

## 需要说明的边界情况

- 重复 `follow` 和边不存在时的 `unfollow` 都是空操作，不会推进逻辑时钟。
- 连续两次快照可能映射到相同的逻辑时刻，正确表示两张完全相同的图。
- 取消关注后再次关注会开启新的区间，不会覆盖已有历史。
- 关注自己会被直接忽略。
- 未知用户返回空关注集合，而未知快照 ID 属于非法输入。
- 好友推荐的每一跳都必须使用请求的快照 ID。

## 面试总结

最有力的解释可以非常简短：

> 我不会在每次快照时拷贝整张图。每次实际生效的更新都会推进逻辑时钟，每条有向边记录自己活跃过的时间区间。快照只记录当前时钟，因此耗时 O(1)。历史关注查询通过对边区间做二分查找完成，好友推荐和快照差异都建立在这个带版本号的查询之上。
