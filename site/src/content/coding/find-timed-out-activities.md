---
title: "Find Timed Out Activities in an Event Log"
description: "Pair START and END events at a given cutoff. Scan sorted logs with an open execution map, or match unordered logs in linear time when execution IDs are unique."
date: 2026-12-19T06:42:54Z
difficulty: medium
patterns: [hash-map, event-processing]
languages: [java, python]
tags: [hash-table, event-processing, object-oriented-design, interview]
socialTitle: "Find Timed Out Activities"
socialDescription: "One cutoff, two linear time solutions, and the assumptions that make each work."
lang: en
draft: false
---

An activity starts at time 1,000 and ends at 8,000. With a timeout of 5,000, it timed out even though it eventually finished. For an activity with only a start event, you also need to know the time at which to check it. Once you define that cutoff and what an ID identifies, the algorithm follows from the order of the log.

## Problem

You are given a batch of events. Each event has an execution ID, a timestamp, and a kind, either `START` or `END`. Given a nonnegative timeout and a snapshot time `asOf`, return the set of execution IDs that have timed out by that time.

- Consider events whose timestamps are at or before `asOf`. For an execution that has ended, its elapsed time is `endTime - startTime`.
- For an execution that has started and is still open at the cutoff, its elapsed time is `asOf - startTime`.
- An execution times out when its elapsed time is **strictly greater** than the timeout. An execution that finishes exactly at the limit is on time. A start after the cutoff is outside the snapshot.

Use nonnegative integer timestamps on one timeline and in the same unit as the timeout. Each execution has a unique ID, one start event, and at most one end event. A visible end must have a matching start at or before its timestamp. Assume the log contains all events through the cutoff, except that an unfinished execution naturally has no end yet. For the sorted version, timestamps are nondecreasing, and an execution's start precedes its own end when both have the same timestamp.

For example, take `A START 1000`, `B START 2000`, `A END 8000`, and `C START 9000`. With timeout `5000` and cutoff `16000`, the result is `{A, B, C}`. A took 7,000 units. B and C are still open and have been running for 14,000 and 7,000 units, respectively. The timeout and cutoff are inputs to both solutions.

## Sorted logs need only the open executions

Keep a hash map from each open execution ID to its start time. Add the ID on `START`. On `END`, remove the start from the map and compare the duration with the threshold. The execution is complete, so the start timestamp can be released. Stop when the next timestamp is past the cutoff. For every execution still in the map, compare its start time with `asOf`.

After each event, the map contains exactly the executions that have started and have yet to end in the processed prefix. An end event gives the final duration immediately. At the cutoff, every visible start that still lacks a visible end is in the map. Together these two checks cover every execution in the snapshot.

## Unordered logs can also take linear time

If each ID uniquely identifies one execution, log order plays no role in matching the events. Keep two timestamp slots per ID. Fill the start or end slot as each visible event arrives. Once the scan is over, use the recorded end when present and `asOf` otherwise. If an end appears first in the list, its start will fill the other slot later. The timestamps still determine whether the pair is valid.

Sorting the whole log would give a chronological replay. For this batch query the only order that matters is the relationship between the two timestamps for one ID. The map already gives us both. Every unordered event may affect the answer, so reading the input once is optimal in the worst case. The sorted method can stop sooner and keep less state because a matched pair can be evaluated and discarded immediately.

Both implementations group behavior in one detector class and accept iterables. The unordered method rejects duplicate visible start or end events and invalid pairs. The sorted method catches an overlapping start or an end without an open start. It assumes IDs are unique across completed executions. Checking for reuse after completion would require retaining seen IDs. If a file starts in the middle of an execution, supply the start from earlier history or explicitly treat that duration as unknown.

## Time and space complexity

Let `n` be the number of input events, `p` the maximum number of executions open at once during the sorted scan, `u` the number of distinct IDs visible at the cutoff, and `r` the number of IDs returned. Assume expected constant time hash operations on execution IDs.

| Input | Expected time | Working space besides the returned set |
| --- | --- | --- |
| Sorted | `O(n)`, with early exit at the cutoff | `O(p)` |
| Unordered, with unique execution IDs | `O(n)` | `O(u)` |

Each event does a constant number of map operations. The sorted scan checks the remaining open IDs once. The unordered scan checks each visible ID once, and `u <= n`. Both return a set of size `r`, so including output gives `O(p + r)` or `O(u + r)` space. The example programs sort only the returned IDs for predictable display.

## Java

Save as `ActivityTimeoutDetector.java` and run with Java 17 or later. The sample prints `[A, B, C]` twice, then `[]`, `[future, open]`, and `[]`.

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

Run with Python 3.10 or later. The test cases print the same IDs as sorted lists.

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

## Follow ups

**A logical activity can run more than once.** Give each run an execution ID and keep the logical activity ID as a separate field. To report that a logical activity timed out at least once, collect the logical IDs of the timed out executions. If all you have is a reused logical ID, chronological replay can pair serial runs given a rule for ties. For overlapping runs, consider two starts at 1 and 3 and two ends at 6 and 8. With a threshold of 5, pairing each end with the earliest open start gives durations 5 and 5. Pairing the first start with the last end gives durations 7 and 3. The first interpretation yields no timeout, and the second yields one. A queue works if the problem guarantees that ends follow the order of starts. Otherwise an execution ID or another pairing rule is needed.

**Timeouts must be announced while executions are running.** Schedule a check even when no new log event arrives. If starts arrive in timestamp order and use the same timeout, their deadlines are in start order, so a queue suffices to track the next deadline. With per execution timeouts, use a min heap to find the next deadline. Keep active executions in a map and skip heap entries that are already complete. In integer time, the first overdue tick is one tick after `start + timeout`. With delayed logs, emitting a final outcome in event time requires a completeness guarantee through the relevant timestamp, such as a watermark. A timer based on arrival time measures elapsed time since the system observed the start, so log delivery delays can change the result.

**An unordered log is too large for memory.** Route records to files by execution ID, then aggregate one partition at a time. Both events for an ID land in the same partition. If the task requires chronological replay, sort chunks on disk and merge them into the sorted scan. For a very large output, emit timed out IDs to a stream or a file.
