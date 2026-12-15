---
title: "航班可达性与合法转机"
description: "用 BFS 判断有向航线是否连通，再用最早到达时间判断航班能否衔接。附 Java 和 Python 可运行示例，覆盖错过转机、环和跨天航班。"
socialTitle: "航班可达性与合法转机"
socialDescription: "先用有向图判断航线，再用最早到达时间筛选能衔接的航班。"
lang: zh-CN
draft: false
---

从 A 有航班去 B，从 B 也有航班去 C，在航线图上就能画出一条路径。如果你 10:00 才到 B，去 C 的航班却在 08:30 就起飞了，这个行程就走不通。这道面试题有两个版本，各自对「能到达」的定义不同。

## 题目

每个航班由一条记录 `(origin, destination, departureTime, arrivalTime)` 表示，分别是出发机场、到达机场、起飞时间和到达时间。机场用字符串标识。给定一组航班、起点和终点，返回能否乘坐零段或多段有向航班到达终点。

- **航线可达性。** 每个航班在出发机场和到达机场之间提供一条有向边。这个版本只判断有没有路径。
- **按时刻表的可达性。** 你在 `readyTime` 时已经在起点机场，可以在任何机场等待。只要航班的起飞时间大于或等于你在该机场可出发的时间，就能搭乘。到达后，下一段航班可以从这班的到达时刻开始衔接。

在时刻表版本中，每条记录代表一次已经安排的航班，满足 `arrivalTime >= departureTime`。所有时间使用同一条时间轴，例如从某个固定日期起算的 UTC 分钟数。先统一日期和时区，再调用求解器。跨夜航班可能在次日降落，直接比较钟面时间会排错先后。起点等于终点时，空行程也算到达。示例允许抵达时刻恰好等于下一班的起飞时刻。如果题目未给初始时间，可以把就绪时间设在输入中最早起飞时刻或更早。

## 只考虑航线时，每个机场访问一次

把机场当成节点。从 A 到 B 的航班，就把 B 加进 A 的邻接表。按这个方向查找，符合航班的单向性。同一条航线可以有多班飞机，访问标记会防止终点机场被重复扩展。

用广度优先搜索（BFS），先把起点放入队列。每次取出一个机场，查看从这里能直达的地点。第一次发现一个机场时才把它加入队列，并在入队时标记已访问。这样就算两个机场都能直飞同一个地方，它也只会入队一次。发现终点就返回真，队列耗尽后还未发现就返回假。

例如，航线是 `A → B`、`A → C`、`B → D`、`C → E` 和 `E → F`。从 A 出发，先把 B 和 C 放进队列。扩展 B 会找到 D，扩展 C 会找到 E，再扩展 E 就能发现 F。从 B 出发只会到 D，然后队列耗尽。如果某班飞机返回已经访问过的机场，访问标记可以保证搜索结束。

搜索发现的每个机场都有合法的航线路径，因为它是从另一个已知可达的机场再飞一段得到的。如果起点到终点有路径，路径上的每个机场都会从前一个机场被发现，终点也就能被发现。深度优先搜索（DFS）对可达性有同样的保证。迭代写法还可以避免长路径占满语言的递归栈。

## 考虑时刻表时，保留最早到达时间

10:00 到 B 的人能搭乘 17:00 到 B 的人能搭乘的所有航班，还能赶上更早的班次，因为他可以在机场等。因此，只需为每个机场记录目前能够到达的最早时刻。同一机场的较晚到达方案可以舍去。

<div class="table-scroll" role="region" aria-label="必须更早到达才能衔接的航班" tabindex="0">

| 航线 | 起飞 | 到达 |
| --- | --- | --- |
| A 到 B | 09:00 | 17:00 |
| A 到 X | 09:00 | 09:30 |
| X 到 B | 09:30 | 10:00 |
| B 到 C | 10:00 | 11:00 |

</div>

从 A 出发，最初发现两个候选状态，分别是 17:00 到 B 和 09:30 到 X。先处理较早到达的 X，就能把 B 的候选时间提前到 10:00。此时正好能搭上 B 到 C 的航班。如果初次发现会在 17:00 抵达 B 时就将它标记为已访问，这条可行的行程就会被漏掉。

用一个最小堆存放 `(到达时间, 机场)`，另用一个哈希表记录各机场的最早到达时间。把 `(readyTime, start)` 放进堆。每次取出最早的状态，如果表里已有这个机场的更早时间，就跳过旧条目。否则遍历从这个机场起飞的航班。对于赶得上、而且能让目的地更早可达的航班，更新表并把新状态放进堆。如果取出的是终点当前有效的状态，就返回真。搜索耗尽时返回假。

这个过程把 Dijkstra 的处理顺序用在了时刻表上，标签是到机场的绝对时刻。一次合法飞行的起飞时刻不早于你到达它出发机场的时刻，降落也不早于起飞。因此，任何合法行程的时间都不会倒退。假设堆顶当前有效状态的时间是 `t`，却存在一条能在 `t` 之前到这个机场的行程。沿着那条行程找第一个还没处理完的机场。它的前一个机场已经处理过，而且当时的已知到达时间至少和这条行程一样早，因此两者之间的航班可以搭乘，堆里早就应该有一条时间早于 `t` 的候选条目。这和现在取出的是 `t` 矛盾。所以，每个机场第一次取出的有效状态就是它的最早到达时间，只需扫描一次从它出发的航班。两个时间相等时也成立，因为允许恰好衔接，而且只有严格提前的候选时间才会入堆。

## 时间与空间复杂度

令 `V` 为航班记录及起点、终点中不同机场的总数，`E` 为航班条数。假设对机场 ID 的哈希操作期望为常数时间。

| 版本 | 时间 | 额外空间 | 原因 |
| --- | --- | --- | --- |
| 航线版 BFS | `O(V + E)` | `O(V + E)` | 建邻接表读取所有航班。搜索时每个机场最多入队一次，每个可达机场的出发列表最多扫描一次。 |
| 时刻表版，使用标准二叉堆 | `O(V + E log(E + 1))` | `O(V + E)` | 确定一个机场的最早到达时间后，只扫描一次它的出发列表。每个航班最多产生一条改进时间的入堆记录。旧条目在出堆时跳过，所以堆最多有 `O(E + 1)` 个条目。 |

对于以航班列表为输入的航线版，BFS 的最坏情况时间已经最优。连接可达区域与终点的唯一航班可以出现在未排序列表的任意位置。时刻表版如果用普通队列，在发现更早到达时间后重新处理机场，也可以做对，但同一机场的出发航班可能被反复扫描。按到达时间排序的堆能给搜索工作量一个更清楚的上界。用支持原地减小优先级的索引堆，可以把堆的条目数控制在 `O(V)`，时间为 `O(V + E log(V + 1))`。下面使用标准库的堆，代码更短。

## Java

保存为 `FlightReachability.java`，使用 Java 17 或更新版本编译运行。两个方法分别对应两种题意。`main` 创建求解器并打印每个用例的结果。

```java
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.Set;

public class FlightReachability {
    public record Flight(String origin, String destination,
                         long departureTime, long arrivalTime) {}

    private record State(String airport, long arrivalTime) {}

    public boolean canReach(List<Flight> flights, String start, String target) {
        if (start.equals(target)) {
            return true;
        }

        // Build directed links between airports.
        Map<String, List<String>> neighbors = new HashMap<>();
        for (Flight flight : flights) {
            neighbors.computeIfAbsent(flight.origin(), key -> new ArrayList<>())
                     .add(flight.destination());
        }

        // Mark airports when they enter the queue.
        ArrayDeque<String> queue = new ArrayDeque<>();
        Set<String> visited = new HashSet<>();
        queue.addLast(start);
        visited.add(start);

        while (!queue.isEmpty()) {
            String airport = queue.removeFirst();
            for (String next : neighbors.getOrDefault(airport, List.of())) {
                if (next.equals(target)) {
                    return true;
                }
                if (visited.add(next)) {
                    queue.addLast(next);
                }
            }
        }
        return false;
    }

    public boolean canReachOnSchedule(List<Flight> flights, String start,
                                      String target, long readyTime) {
        if (start.equals(target)) {
            return true;
        }

        // Index the timetable without changing the caller's list.
        Map<String, List<Flight>> departures = new HashMap<>();
        for (Flight flight : flights) {
            departures.computeIfAbsent(flight.origin(), key -> new ArrayList<>())
                      .add(flight);
        }

        // A better arrival replaces the label and adds a new heap entry.
        Map<String, Long> earliest = new HashMap<>();
        PriorityQueue<State> pending =
            new PriorityQueue<>(Comparator.comparingLong(State::arrivalTime));
        earliest.put(start, readyTime);
        pending.add(new State(start, readyTime));

        while (!pending.isEmpty()) {
            State current = pending.remove();
            if (current.arrivalTime() != earliest.get(current.airport())) {
                continue;
            }
            if (current.airport().equals(target)) {
                return true;
            }

            // Only consider flights the traveler can still board.
            for (Flight flight : departures.getOrDefault(current.airport(), List.of())) {
                if (flight.departureTime() < current.arrivalTime()) {
                    continue;
                }
                Long previous = earliest.get(flight.destination());
                if (previous == null || flight.arrivalTime() < previous) {
                    earliest.put(flight.destination(), flight.arrivalTime());
                    pending.add(new State(flight.destination(), flight.arrivalTime()));
                }
            }
        }
        return false;
    }

    public static void main(String[] args) {
        FlightReachability solver = new FlightReachability();
        int hour = 60;
        int day = 24 * hour;

        // The sample has a path from A to F through C and E.
        List<Flight> routes = List.of(
            new Flight("A", "B", 9 * hour, 10 * hour),
            new Flight("A", "C", 9 * hour + 30, 10 * hour + 30),
            new Flight("B", "D", 11 * hour, 12 * hour),
            new Flight("C", "E", 12 * hour, 13 * hour),
            new Flight("E", "F", 14 * hour, 15 * hour)
        );
        System.out.println("A to F by route = " + solver.canReach(routes, "A", "F")); // true
        System.out.println("A to F on schedule = "
            + solver.canReachOnSchedule(routes, "A", "F", 9 * hour)); // true

        // Starting at B only reaches D.
        System.out.println("B to F by route = " + solver.canReach(routes, "B", "F")); // false

        // The route exists, but B to C leaves before A to B arrives.
        List<Flight> missed = List.of(
            new Flight("A", "B", 9 * hour, 10 * hour),
            new Flight("B", "C", 8 * hour + 30, 9 * hour + 30)
        );
        System.out.println("A to C by route = " + solver.canReach(missed, "A", "C")); // true
        System.out.println("Missed connection = "
            + solver.canReachOnSchedule(missed, "A", "C", 9 * hour)); // false

        // A detour reaches B earlier and catches an exact-time connection.
        List<Flight> detour = List.of(
            new Flight("A", "B", 9 * hour, 17 * hour),
            new Flight("A", "X", 9 * hour, 9 * hour + 30),
            new Flight("X", "B", 9 * hour + 30, 10 * hour),
            new Flight("B", "C", 10 * hour, 11 * hour)
        );
        System.out.println("Earlier arrival via X = "
            + solver.canReachOnSchedule(detour, "A", "C", 9 * hour)); // true

        // The first departure is unavailable when the traveler starts late.
        System.out.println("Late start = "
            + solver.canReachOnSchedule(detour, "A", "C", 9 * hour + 1)); // false

        // A cycle does not make an isolated destination reachable.
        List<Flight> cycle = List.of(
            new Flight("A", "B", 8 * hour, 9 * hour),
            new Flight("B", "A", 9 * hour, 10 * hour)
        );
        System.out.println("Cycle with no route to C = "
            + solver.canReach(cycle, "A", "C")); // false

        // The first flight lands at midnight and the next departs that day.
        List<Flight> overnight = List.of(
            new Flight("A", "B", 23 * hour + 30, day),
            new Flight("B", "C", day + hour, day + 2 * hour)
        );
        System.out.println("Overnight connection = "
            + solver.canReachOnSchedule(overnight, "A", "C", 23 * hour)); // true

        // Instantaneous legs at one timestamp can be listed in any order.
        List<Flight> sameTime = List.of(
            new Flight("B", "C", 0, 0),
            new Flight("A", "B", 0, 0)
        );
        System.out.println("Two instantaneous legs = "
            + solver.canReachOnSchedule(sameTime, "A", "C", 0)); // true

        // An empty itinerary already reaches the starting airport.
        System.out.println("Already at A = "
            + solver.canReachOnSchedule(List.of(), "A", "A", 0)); // true
    }
}
```

## Python

保存为 `flight_reachability.py`，使用 Python 3.9 或更新版本运行。依赖均来自标准库。最小堆先按到达时间排序，时间相同时比较机场字符串。

```python
import heapq
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Flight:
    origin: str
    destination: str
    departure_time: int
    arrival_time: int


class FlightReachability:
    def can_reach(self, flights: list[Flight], start: str, target: str) -> bool:
        if start == target:
            return True

        # Build directed links between airports.
        neighbors = defaultdict(list)
        for flight in flights:
            neighbors[flight.origin].append(flight.destination)

        # Mark airports when they enter the queue.
        queue = deque([start])
        visited = {start}

        while queue:
            airport = queue.popleft()
            for next_airport in neighbors.get(airport, ()):
                if next_airport == target:
                    return True
                if next_airport not in visited:
                    visited.add(next_airport)
                    queue.append(next_airport)
        return False

    def can_reach_on_schedule(
        self, flights: list[Flight], start: str, target: str, ready_time: int
    ) -> bool:
        if start == target:
            return True

        # Index the timetable without changing the caller's list.
        departures = defaultdict(list)
        for flight in flights:
            departures[flight.origin].append(flight)

        # The heap orders states by time, with the airport breaking ties.
        earliest = {start: ready_time}
        pending = [(ready_time, start)]

        while pending:
            arrival_time, airport = heapq.heappop(pending)
            if arrival_time != earliest[airport]:
                continue
            if airport == target:
                return True

            # Only consider flights the traveler can still board.
            for flight in departures.get(airport, ()):
                if flight.departure_time < arrival_time:
                    continue
                previous = earliest.get(flight.destination)
                if previous is None or flight.arrival_time < previous:
                    earliest[flight.destination] = flight.arrival_time
                    heapq.heappush(pending, (flight.arrival_time, flight.destination))
        return False


def main():
    solver = FlightReachability()
    hour = 60
    day = 24 * hour

    # The sample has a path from A to F through C and E.
    routes = [
        Flight("A", "B", 9 * hour, 10 * hour),
        Flight("A", "C", 9 * hour + 30, 10 * hour + 30),
        Flight("B", "D", 11 * hour, 12 * hour),
        Flight("C", "E", 12 * hour, 13 * hour),
        Flight("E", "F", 14 * hour, 15 * hour),
    ]
    print("A to F by route =", solver.can_reach(routes, "A", "F"))  # True
    print("A to F on schedule =", solver.can_reach_on_schedule(routes, "A", "F", 9 * hour))  # True

    # Starting at B only reaches D.
    print("B to F by route =", solver.can_reach(routes, "B", "F"))  # False

    # The route exists, but B to C leaves before A to B arrives.
    missed = [
        Flight("A", "B", 9 * hour, 10 * hour),
        Flight("B", "C", 8 * hour + 30, 9 * hour + 30),
    ]
    print("A to C by route =", solver.can_reach(missed, "A", "C"))  # True
    print("Missed connection =", solver.can_reach_on_schedule(missed, "A", "C", 9 * hour))  # False

    # A detour reaches B earlier and catches an exact-time connection.
    detour = [
        Flight("A", "B", 9 * hour, 17 * hour),
        Flight("A", "X", 9 * hour, 9 * hour + 30),
        Flight("X", "B", 9 * hour + 30, 10 * hour),
        Flight("B", "C", 10 * hour, 11 * hour),
    ]
    print("Earlier arrival via X =", solver.can_reach_on_schedule(detour, "A", "C", 9 * hour))  # True

    # The first departure is unavailable when the traveler starts late.
    print("Late start =", solver.can_reach_on_schedule(detour, "A", "C", 9 * hour + 1))  # False

    # A cycle does not make an isolated destination reachable.
    cycle = [
        Flight("A", "B", 8 * hour, 9 * hour),
        Flight("B", "A", 9 * hour, 10 * hour),
    ]
    print("Cycle with no route to C =", solver.can_reach(cycle, "A", "C"))  # False

    # The first flight lands at midnight and the next departs that day.
    overnight = [
        Flight("A", "B", 23 * hour + 30, day),
        Flight("B", "C", day + hour, day + 2 * hour),
    ]
    print("Overnight connection =", solver.can_reach_on_schedule(overnight, "A", "C", 23 * hour))  # True

    # Instantaneous legs at one timestamp can be listed in any order.
    same_time = [Flight("B", "C", 0, 0), Flight("A", "B", 0, 0)]
    print("Two instantaneous legs =", solver.can_reach_on_schedule(same_time, "A", "C", 0))  # True

    # An empty itinerary already reaches the starting airport.
    print("Already at A =", solver.can_reach_on_schedule([], "A", "A", 0))  # True


if __name__ == "__main__":
    main()
```

## 面试追问

**航班已经按起飞时间排序。** 如果每班飞机的飞行时间都严格大于零，可以顺序扫描一次，省掉最小堆。先把起点的最早可用时间设为 `readyTime`。按起飞时刻遍历航班，能搭乘时就尝试更新目的地的最早到达时间。能让你赶上时刻 `t` 的航班的上一段，必然在 `t` 之前起飞，所以扫描到这一段时，可能的前序航班都已经处理完。输入有序时，扫描耗时 `O(E + V)`，额外空间 `O(V)`。如果要先排序，则需要另加 `O(E log(E + 1))` 的时间。如果允许零时长航班，把同一时刻起飞的航班按组处理。先沿组内的零时长航班找齐这个时刻能到达的机场，再处理组内其余航班。代码里的零时长测试故意把两段航班倒着列出，说明同一时刻内随意扫一遍会漏掉行程。

**最早到达与最少转机。** 如果要求最早到达时间，第一次取出终点的有效堆条目时返回该时间即可。只看航线而且要求最少飞行段数，就按 BFS 层数计算。三段航班对应两次转机。如果既考虑时刻表又要求最少段数，一个机场可能需要保留多个状态。飞得少但到得晚，或者多坐一班但到得早，都可能有价值。一种做法是按已飞段数逐层推进，在每一层对各机场只保留最早到达时间。

**转机规则。** 如果规定了最短转机时间，落地后要等满这段时间才能搭乘下一班。初始就绪时间和转机规则可以分开计算，缓冲时间按转机机场的要求取值。如果等待不限时，且一个机场的最短转机时间固定，更早的到达仍能赶上后来到达可以搭乘的航班。如果还有最长转机时间，这个性质就会改变。较晚抵达的行程可能刚好在允许的等待区间内，因此只记每个机场的最早时间可能漏掉可行解。
