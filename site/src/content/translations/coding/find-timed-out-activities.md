---
title: "从事件日志找出超时活动"
description: "按查询时刻配对 START 和 END。有序日志只需记录进行中的执行，执行 ID 唯一时，乱序日志也能在线性时间内处理。"
socialTitle: "从日志找出超时活动"
socialDescription: "明确查询时刻，用两种线性算法处理有序和乱序日志。"
lang: zh-CN
draft: false
---

一项活动在时刻 1,000 开始，8,000 结束，超时阈值是 5,000。它虽然最终完成了，仍应记为超时。如果日志只有开始事件，还得知道你想查哪个时刻的状态。明确查询时刻和 ID 的含义后，就可以根据日志的顺序选择算法。

## 题目

给定一批日志事件，每条记录包含执行 ID、时间戳和事件类型，类型为 `START` 或 `END`。再给定非负的超时阈值和查询时刻 `asOf`，返回截至该时刻已经超时的执行 ID 集合。

- 只考虑时间戳小于或等于 `asOf` 的事件。已结束的执行，经过时间为 `endTime - startTime`。
- 已开始且在查询时刻仍未结束的执行，经过时间为 `asOf - startTime`。
- 经过时间**严格大于**阈值才算超时。恰好在阈值时结束算按时。查询时刻之后才发生的开始事件不在这次查询范围内。

时间戳用同一条时间轴上的非负整数，单位与阈值一致。每次执行有唯一 ID、一个开始事件，以及至多一个结束事件。查询范围内的结束事件必须有对应的开始事件，开始时间不晚于结束时间。假设日志已经收齐截至查询时刻发生的事件，仍在执行的活动自然没有结束事件。有序版本要求时间戳非递减。如果同一次执行的开始和结束时间相同，开始记录排在结束记录前。

例如，输入为 `A START 1000`、`B START 2000`、`A END 8000`、`C START 9000`。阈值是 `5000`，查询时刻是 `16000`，结果为 `{A, B, C}`。A 用了 7,000 个时间单位。B 和 C 还在运行，分别已经运行了 14,000 和 7,000 个时间单位。两种解法都把阈值和查询时刻作为参数传入。

## 有序日志只需记录进行中的执行

用哈希表记录每个进行中的执行 ID 和开始时间。遇到 `START` 就登记，遇到 `END` 就取出并删除对应的开始时间，再用经过时间和阈值比较。执行已经结束，开始时间可以释放。读到第一条晚于查询时刻的事件就停止。最后遍历表里剩下的执行，用 `asOf` 判断它们是否已经超时。

处理完任意一条事件后，表里恰好是已读部分中开始了、尚未结束的执行。遇到结束事件时就能算出实际用时。扫描到查询时刻后，仍留在表里的执行都缺少查询范围内的结束事件。两次判断合起来覆盖截至查询时刻的所有执行。

## 乱序日志也能在线性时间内处理

如果每个 ID 唯一对应一次执行，日志里的记录顺序不会影响配对。给每个 ID 留两个时间戳字段，读到查询范围内的事件就写入相应字段。扫描结束后，有结束时间就用结束时间计算，否则用 `asOf`。即使结束记录先出现在列表里，后面读到开始记录时也能补齐。配对是否合法由时间戳决定。

对全部日志排序可以得到一条可按时间回放的记录。这道批处理题只关心同一个 ID 的两个时间戳之间的关系，按 ID 查表就能得到它们。乱序列表里的任意一条记录都可能改变答案，因此最坏情况下至少要读一遍。相比之下，有序方法可以提前停止，而且一对事件配齐后就能判断并释放状态。

两个版本都封装在一个检测器类里，接收可迭代对象。乱序方法会拒绝查询范围内的重复开始或结束事件，以及不合法的配对。有序方法会发现尚未结束时又开始，或找不到开始记录就结束的情况。它依赖执行 ID 全局唯一这个约定。若还要检查结束后的 ID 是否被再次使用，就得保存见过的 ID。如果日志截取自执行中途，可以补上早期的开始记录，或者把经过时间标为未知。

## 时间和空间复杂度

设 `n` 为输入事件数，`p` 为有序扫描时同时处于进行中的执行数峰值，`u` 为查询范围内不同 ID 的数量，`r` 为返回的 ID 数量。假设对执行 ID 进行哈希表操作的期望耗时为常数。

| 输入 | 期望时间 | 除返回集合外的工作空间 |
| --- | --- | --- |
| 有序 | `O(n)`，读到查询时刻后可提前结束 | `O(p)` |
| 乱序，执行 ID 唯一 | `O(n)` | `O(u)` |

每条事件只做常数次哈希表操作。有序版本最后检查一次仍在进行的执行。乱序版本扫描后逐个检查查询范围内的 ID，且 `u <= n`。返回集合占 `O(r)`，所以算上输出，两种方法的空间分别是 `O(p + r)` 和 `O(u + r)`。示例只为方便核对输出而对返回的 ID 排序。

## Java

把代码保存为 `ActivityTimeoutDetector.java`，使用 Java 17 或更高版本运行。示例先输出两次 `[A, B, C]`，然后依次输出 `[]`、`[future, open]` 和 `[]`。

```java
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

public class ActivityTimeoutDetector {
    public enum Kind { START, END }

    public record Event(String id, long time, Kind kind) {}

    private static final class Timestamps {
        Long start;
        Long end;
    }

    public Set<String> findSorted(Iterable<Event> events, long timeout, long asOf) {
        if (timeout < 0 || asOf < 0) {
            throw new IllegalArgumentException("Timeout and cutoff must be nonnegative");
        }

        Map<String, Long> open = new HashMap<>();
        Set<String> timedOut = new HashSet<>();

        // Match each visible END to the START of the same execution.
        for (Event event : events) {
            if (event.time() > asOf) {
                break;
            }
            if (event.kind() == Kind.START) {
                if (open.putIfAbsent(event.id(), event.time()) != null) {
                    throw new IllegalArgumentException("Overlapping START: " + event.id());
                }
            } else {
                Long start = open.remove(event.id());
                if (start == null) {
                    throw new IllegalArgumentException("END without a START: " + event.id());
                }
                if (event.time() - start > timeout) {
                    timedOut.add(event.id());
                }
            }
        }

        // Measure unfinished executions at the requested cutoff.
        for (var entry : open.entrySet()) {
            if (asOf - entry.getValue() > timeout) {
                timedOut.add(entry.getKey());
            }
        }
        return timedOut;
    }

    public Set<String> findUnsorted(Iterable<Event> events, long timeout, long asOf) {
        if (timeout < 0 || asOf < 0) {
            throw new IllegalArgumentException("Timeout and cutoff must be nonnegative");
        }

        // An END can arrive first. Keep each timestamp in its own slot.
        Map<String, Timestamps> byId = new HashMap<>();
        for (Event event : events) {
            if (event.time() > asOf) {
                continue;
            }
            Timestamps times = byId.computeIfAbsent(event.id(), id -> new Timestamps());
            if (event.kind() == Kind.START) {
                if (times.start != null) {
                    throw new IllegalArgumentException("Duplicate START: " + event.id());
                }
                times.start = event.time();
            } else {
                if (times.end != null) {
                    throw new IllegalArgumentException("Duplicate END: " + event.id());
                }
                times.end = event.time();
            }
        }

        // Use the recorded END, or the cutoff if the execution is still open.
        Set<String> timedOut = new HashSet<>();
        for (var entry : byId.entrySet()) {
            Timestamps times = entry.getValue();
            long stop = times.end == null ? asOf : times.end;
            if (times.start == null || stop < times.start) {
                throw new IllegalArgumentException("Invalid event pair: " + entry.getKey());
            }
            if (stop - times.start > timeout) {
                timedOut.add(entry.getKey());
            }
        }
        return timedOut;
    }

    public static void main(String[] args) {
        ActivityTimeoutDetector detector = new ActivityTimeoutDetector();
        long timeout = 5_000;

        Event startA = new Event("A", 1_000, Kind.START);
        Event startB = new Event("B", 2_000, Kind.START);
        Event endA = new Event("A", 8_000, Kind.END);
        Event startC = new Event("C", 9_000, Kind.START);

        // A finishes late, and B and C are overdue at the cutoff.
        System.out.println(new TreeSet<>(detector.findSorted(
                List.of(startA, startB, endA, startC), timeout, 16_000)));

        // The same result holds if A's END appears before its START in the input.
        System.out.println(new TreeSet<>(detector.findUnsorted(
                List.of(endA, startC, startA, startB), timeout, 16_000)));

        var boundary = List.of(
                new Event("exact", 0, Kind.START),
                new Event("open", 0, Kind.START),
                new Event("future", 0, Kind.START),
                new Event("instant", 0, Kind.START),
                new Event("instant", 0, Kind.END),
                new Event("exact", 5_000, Kind.END),
                new Event("future", 8_000, Kind.END));

        // Finishing or remaining open exactly at the limit is allowed.
        System.out.println(new TreeSet<>(detector.findSorted(boundary, timeout, 5_000)));

        // One tick later, two executions are overdue. The later END is outside the snapshot.
        System.out.println(new TreeSet<>(detector.findUnsorted(boundary, timeout, 5_001)));

        // An empty log yields an empty set.
        System.out.println(new TreeSet<>(detector.findSorted(List.of(), timeout, 5_001)));
    }
}
```

## Python

使用 Python 3.10 或更高版本运行。测试用例相同，输出为按字典序排列的列表。

```python
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto


class Kind(Enum):
    START = auto()
    END = auto()


@dataclass(frozen=True)
class Event:
    id: str
    time: int
    kind: Kind


@dataclass
class Timestamps:
    start: int | None = None
    end: int | None = None


class ActivityTimeoutDetector:
    def find_sorted(
        self, events: Iterable[Event], timeout: int, as_of: int
    ) -> set[str]:
        if timeout < 0 or as_of < 0:
            raise ValueError("Timeout and cutoff must be nonnegative")

        open_starts: dict[str, int] = {}
        timed_out: set[str] = set()

        # Match each visible END to the START of the same execution.
        for event in events:
            if event.time > as_of:
                break
            if event.kind is Kind.START:
                if event.id in open_starts:
                    raise ValueError(f"Overlapping START: {event.id}")
                open_starts[event.id] = event.time
            else:
                start = open_starts.pop(event.id, None)
                if start is None:
                    raise ValueError(f"END without a START: {event.id}")
                if event.time - start > timeout:
                    timed_out.add(event.id)

        # Measure unfinished executions at the requested cutoff.
        for execution_id, start in open_starts.items():
            if as_of - start > timeout:
                timed_out.add(execution_id)
        return timed_out

    def find_unsorted(
        self, events: Iterable[Event], timeout: int, as_of: int
    ) -> set[str]:
        if timeout < 0 or as_of < 0:
            raise ValueError("Timeout and cutoff must be nonnegative")

        # An END can arrive first. Keep each timestamp in its own slot.
        by_id: dict[str, Timestamps] = {}
        for event in events:
            if event.time > as_of:
                continue
            times = by_id.get(event.id)
            if times is None:
                times = Timestamps()
                by_id[event.id] = times
            if event.kind is Kind.START:
                if times.start is not None:
                    raise ValueError(f"Duplicate START: {event.id}")
                times.start = event.time
            else:
                if times.end is not None:
                    raise ValueError(f"Duplicate END: {event.id}")
                times.end = event.time

        # Use the recorded END, or the cutoff if the execution is still open.
        timed_out: set[str] = set()
        for execution_id, times in by_id.items():
            stop = as_of if times.end is None else times.end
            if times.start is None or stop < times.start:
                raise ValueError(f"Invalid event pair: {execution_id}")
            if stop - times.start > timeout:
                timed_out.add(execution_id)
        return timed_out


def main() -> None:
    detector = ActivityTimeoutDetector()
    timeout = 5_000

    start_a = Event("A", 1_000, Kind.START)
    start_b = Event("B", 2_000, Kind.START)
    end_a = Event("A", 8_000, Kind.END)
    start_c = Event("C", 9_000, Kind.START)

    # A finishes late, and B and C are overdue at the cutoff.
    print(sorted(detector.find_sorted(
        [start_a, start_b, end_a, start_c], timeout, 16_000
    )))

    # The same result holds if A's END appears before its START in the input.
    print(sorted(detector.find_unsorted(
        [end_a, start_c, start_a, start_b], timeout, 16_000
    )))

    boundary = [
        Event("exact", 0, Kind.START),
        Event("open", 0, Kind.START),
        Event("future", 0, Kind.START),
        Event("instant", 0, Kind.START),
        Event("instant", 0, Kind.END),
        Event("exact", 5_000, Kind.END),
        Event("future", 8_000, Kind.END),
    ]

    # Finishing or remaining open exactly at the limit is allowed.
    print(sorted(detector.find_sorted(boundary, timeout, 5_000)))

    # One tick later, two executions are overdue. The later END is outside the snapshot.
    print(sorted(detector.find_unsorted(boundary, timeout, 5_001)))

    # An empty log yields an empty set.
    print(sorted(detector.find_sorted([], timeout, 5_001)))


if __name__ == "__main__":
    main()
```

## 面试追问

**同一项活动可以运行多次。** 给每次运行一个执行 ID，另存代表活动本身的 ID。如果结果要的是至少超时过一次的活动，就收集超时执行对应的活动 ID。只有可重复使用的活动 ID 时，只要同一活动串行运行，并且时间相同时有明确的处理顺序，就可以按时间回放配对。并发执行则有歧义。例如 1 和 3 时各开始一次，6 和 8 时各结束一次，阈值是 5。按开始顺序配对，经过时间都是 5，没有超时。把第一次开始和最后一次结束配对，经过时间变成 7 和 3，其中一次超时。题目保证先开始的先结束时，可以使用队列。其他情况下需要执行 ID 或明确的配对规则。

**执行还在运行时就要发出超时通知。** 即使没有新事件，也得安排一次定时检查。如果开始事件按时间到达，而且所有执行使用同一阈值，截止时间也按开始顺序排列，用队列就能追踪下一个截止时间。每次执行的阈值不同时，用最小堆找最近的截止时间。哈希表记录仍在执行的 ID，弹出堆元素时跳过已经结束的执行。时间以整数计时，首次超时发生在 `start + timeout` 之后的第一个时间单位。如果日志会迟到，要按事件时间给出最终结论，就需要确认相关时间点之前的事件已经收齐，例如用水位线表示完整性进度。按到达时间计时，系统衡量的是它观察到开始后经过了多久，日志传输延迟会影响结果。

**乱序日志太大，内存装不下。** 先按执行 ID 把事件分到不同的磁盘文件，再逐个分区统计。同一个 ID 的两条记录会落到同一分区。如果还要求按时间回放，则分块在磁盘上排序，多路归并后边读边用有序算法扫描。如果超时 ID 本身也多到装不下，可以逐个写入文件或输出流。
