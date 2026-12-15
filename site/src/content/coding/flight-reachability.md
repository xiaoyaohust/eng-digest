---
title: "Flight Reachability with and without a Timetable"
description: "Use BFS for directed routes and an earliest arrival heap for scheduled connections. Includes runnable Java and Python examples for missed transfers, cycles, and overnight flights."
date: 2026-12-15T06:33:06Z
difficulty: medium
patterns: [graph, bfs, priority-queue]
languages: [java, python]
tags: [graph, bfs, dijkstra, interview]
socialTitle: "Flight Reachability and Connections"
socialDescription: "One graph for the routes. An earliest arrival label for each airport when time matters."
lang: en
draft: false
---

A flight takes you from A to B, and another takes you from B to C. That is a path on a route map. If you land at B at 10:00 and the flight to C leaves at 08:30, the itinerary fails. This interview problem has two versions, with a different definition of reachability in each.

## Problem

Each flight is a record `(origin, destination, departureTime, arrivalTime)`. Airport IDs are strings. Given a list of flights, a starting airport, and a target airport, return whether the target can be reached by taking zero or more directed flights.

- **Route reachability.** A flight establishes a directed link from its origin to its destination. Times play no role in this version.
- **Scheduled reachability.** You are at the starting airport at `readyTime`. You may wait at any airport. A flight is boardable when its departure is at or after the time you are available at its origin. Taking it makes you available at its destination at the arrival time.

In the scheduled version, each flight represents one occurrence, with `arrivalTime >= departureTime`. The inputs use one shared timeline, such as minutes from a fixed starting date in UTC. Convert dates and time zones before calling the solver. An overnight flight can land on the next day, and comparing bare clock readings would give the wrong order. When the start equals the target, the empty itinerary qualifies. The examples allow a connection at the exact arrival time. If the question gives no initial time, use a starting time at or before the earliest departure in the input.

## Route reachability uses one visit per airport

Make each airport a vertex. A flight from A to B adds B to A's adjacency list. Reading the lists in this direction respects one way service. Parallel flights can appear more than once, and the visit check keeps them from causing repeated work at their destination.

Put the start in a breadth first search (BFS) queue. When an airport comes out, scan the destinations it can reach in one flight. Queue each destination only on its first visit. Mark it immediately when it goes into the queue, so two predecessors cannot enqueue it twice. If you see the target, return true. If the queue empties, return false.

Consider the routes `A → B`, `A → C`, `B → D`, `C → E`, and `E → F`. Starting at A puts B and C in the queue. B adds D, while C adds E. Expanding E discovers F. Starting at B reaches D and exhausts the queue. If a flight leads back to an airport already seen, the visit check lets the search terminate.

Every airport the search discovers is reachable because it extends an existing route by one flight. If a route to the target exists, each airport on it is eventually discovered from the preceding airport unless the search has already found the target. Depth first search (DFS) has the same reachability guarantee. An iterative traversal keeps long routes off the language's recursion stack.

## Scheduled reachability keeps the earliest arrival

Arriving at B at 10:00 gives you access to every departure you could catch by arriving at 17:00, plus the earlier ones. You can always wait. So for each airport, it is enough to keep its earliest reachable arrival time. This is the reason the algorithm can discard a later arrival at the same airport.

<div class="table-scroll" role="region" aria-label="Flights that make the earlier arrival necessary" tabindex="0">

| Flight | Departure | Arrival |
| --- | --- | --- |
| A to B | 09:00 | 17:00 |
| A to X | 09:00 | 09:30 |
| X to B | 09:30 | 10:00 |
| B to C | 10:00 | 11:00 |

</div>

Directly from A, the initial candidates are B at 17:00 and X at 09:30. Process X first and replace B's candidate time with 10:00. At 10:00, B can catch the flight to C. Marking B visited when it was first discovered at 17:00 would lose that valid itinerary.

Use a min heap of `(arrivalTime, airport)` states and a map of best arrival times. Start with `(readyTime, start)`. Take the earliest state off the heap and skip it if the map already contains a better time for the same airport. Scan the outgoing flights. For every boardable flight that improves its destination's arrival time, update the map and push the new state. The current best entry for the target can return true. If the heap empties, no valid itinerary reaches it.

This is Dijkstra's ordering applied to a timetable. The label is the absolute time you reach an airport. A legal flight always leaves at or after the label at its origin and arrives at or after its own departure. Along any legal itinerary, time therefore never moves backward. Suppose the heap selects a current best state at time `t` and a route arriving at that airport before `t` exists. Follow that route to its first airport the search has yet to finish. Its predecessor has already been processed and was reachable at least as early as on this route. The flight to the first unfinished airport was therefore boardable, and it would already have put an entry in the heap at a time earlier than `t`. That contradicts the heap's choice. Thus each airport's first current entry establishes its earliest arrival, and its outgoing flights only need one scan. Equal times work because the boarding condition is inclusive and only strictly better arrival labels are inserted.

## Time and space complexity

Let `V` be the number of distinct airports in the input and endpoints, and `E` be the number of flight records. Assume expected constant time hash operations on airport IDs.

| Version | Time | Extra space | Reason |
| --- | --- | --- | --- |
| Route BFS | `O(V + E)` | `O(V + E)` | Building the adjacency lists reads every flight. Traversal enqueues each airport at most once and scans each reachable outgoing list once. |
| Scheduled search with a standard binary heap | `O(V + E log(E + 1))` | `O(V + E)` | Each outgoing list is scanned once after its airport is settled. Each flight can contribute at most one improving heap entry. Older entries are skipped when removed, so the heap can hold up to `O(E + 1)` entries. |

The route search is optimal in the worst case for a list of flights. A single record anywhere in an unsorted list could connect the reachable part of the graph to the target. In the scheduled version, a plain queue that reopens an airport when a better time arrives can be correct, but may scan that airport's departures repeatedly. The heap gives a bound on how much search work a long list of parallel flights can cause. An indexed heap that changes an airport's key in place can keep the heap at `O(V)` entries and use `O(V + E log(V + 1))` time. The standard library version below keeps the code shorter.

## Java

Save as `FlightReachability.java`. Java 17 or later can compile and run this example. The two methods implement the two versions, and `main` creates the solver and prints each result.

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

Save as `flight_reachability.py` and run with Python 3.9 or later. All imports come from the standard library. The heap orders tuples by time first and uses the airport string to break ties.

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

## Interview follow-ups

**The timetable arrives sorted by departure.** If all flights have strictly positive duration, a chronological pass can replace the heap. Start with the starting airport's ready time. Scan in departure order and update the destination's earliest arrival whenever you can board. Every flight that can get you to a departure at time `t` must itself depart strictly before `t`, so the earlier legs have already been considered when you reach that flight. The scan takes `O(E + V)` time and `O(V)` extra space with presorted input. Sorting an unsorted list adds `O(E log(E + 1))` time. When flights can have zero duration, handle each group of departures at the same time together. First use reachability among the instantaneous legs to discover which other airports can be reached at that timestamp, then process the remaining departures in the group. A single pass in arbitrary tie order can miss the reversed pair in the code's instantaneous flight test.

**Earliest arrival and fewest stops.** For earliest arrival, return the time on the first current heap entry removed for the target. For the fewest flights in the route version, use BFS levels. A path with three flights has two transfers. If both the timetable and the number of flights matter, an airport may need several labels. A later arrival with fewer flights and an earlier arrival with more flights can each be useful. One approach is to keep the earliest arrival per airport at each flight count and advance one level at a time.

**Connection rules.** A required minimum layover shifts the first boardable departure after landing. Keep the starting airport's initial ready time separate from transfer time, and use the required buffer at the connecting airport. An earlier feasible arrival still has at least the options of a later one when the minimum is fixed for that airport and waiting is allowed. A maximum layover can change that property. An itinerary arriving late may be the only one within the permitted wait for a particular flight, so one earliest arrival label per airport can lose valid options.
