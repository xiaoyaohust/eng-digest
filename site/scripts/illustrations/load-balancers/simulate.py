"""Reproduce the measured numbers in the load balancer field note.

Usage, from site/:

    python scripts/illustrations/load-balancers/simulate.py

Part 1 compares selection rules when 20 balancers share 100 identical backends.
Each backend serves one request at a time from a queue, service times are
exponential with mean 1, and Poisson arrivals run at 80 percent of capacity.
"live" balancers see true queue lengths, "own" balancers count only the requests
they opened themselves, and "every R" balancers share a report of all queue
lengths that is refreshed every R service times.

Part 2 makes 5 of the 100 backends half as fast, at the same request rate.
Part 3 removes one of 10 backends and compares how many keys move.
Part 4 places a few long connections on many backends at random.
"""
import bisect
from concurrent.futures import ProcessPoolExecutor
import hashlib
import heapq
import random
import statistics

BACKENDS, BALANCERS, UTILIZATION, REQUESTS, WARMUP, SEEDS = 100, 20, 0.8, 400_000, 50_000, (1, 2, 3)


def run(task):
    policy, signal, seed, slow = task
    rng = random.Random(seed)
    now, free_at, load, report = 0.0, [0.0] * BACKENDS, [0] * BACKENDS, [0] * BACKENDS
    own = [[0] * BACKENDS for _ in range(BALANCERS)]
    turn = [rng.randrange(BACKENDS) for _ in range(BALANCERS)]
    open_requests, times, longest = [], [], []
    period = signal if isinstance(signal, (int, float)) else None
    next_report = 0.0
    for i in range(REQUESTS):
        now += rng.expovariate(BACKENDS * UTILIZATION)
        while True:
            finish = open_requests[0][0] if open_requests else float("inf")
            if period and next_report <= min(finish, now):
                report, next_report = load[:], next_report + period
            elif finish <= now:
                _, backend, balancer = heapq.heappop(open_requests)
                load[backend] -= 1
                own[balancer][backend] -= 1
            else:
                break
        balancer = rng.randrange(BALANCERS)
        seen = report if period else own[balancer] if signal == "own" else load
        if policy == "random":
            backend = rng.randrange(BACKENDS)
        elif policy == "round robin":
            turn[balancer] = backend = (turn[balancer] + 1) % BACKENDS
        elif policy == "least loaded":
            low = min(seen)
            backend = rng.choice([k for k in range(BACKENDS) if seen[k] == low])
        else:
            first, second = rng.sample(range(BACKENDS), 2)
            backend = first if seen[first] <= seen[second] else second
        free_at[backend] = max(now, free_at[backend]) + rng.expovariate(0.5 if backend < slow else 1)
        load[backend] += 1
        own[balancer][backend] += 1
        heapq.heappush(open_requests, (free_at[backend], backend, balancer))
        if i >= WARMUP:
            times.append(free_at[backend] - now)
            if i % 100 == 0:
                longest.append(max(load))
    times.sort()
    return statistics.fmean(times), times[int(len(times) * 0.99)], statistics.fmean(longest)


def digest(text):
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def ring(backends, points):
    marks = sorted((digest(f"{b}#{p}"), b) for b in backends for p in range(points))
    keys = [mark for mark, _ in marks]
    return lambda key: marks[bisect.bisect(keys, digest(key)) % len(marks)][1]


def maglev(backends, size=65537):
    walk = [(digest(f"offset{b}") % size, digest(f"skip{b}") % (size - 1) + 1) for b in backends]
    table, step, filled = [None] * size, [0] * len(backends), 0
    while True:
        for i, b in enumerate(backends):
            while table[slot := (walk[i][0] + step[i] * walk[i][1]) % size] is not None:
                step[i] += 1
            table[slot], step[i], filled = b, step[i] + 1, filled + 1
            if filled == size:
                return lambda key: table[digest(key) % size]


def keys_moved():
    keys, ten, nine = [f"key{i}" for i in range(100_000)], list(range(10)), list(range(9))
    for name, build in (("modulo", lambda b: lambda key: b[digest(key) % len(b)]), ("ring, 1 point", lambda b: ring(b, 1)),
                        ("ring, 200 points", lambda b: ring(b, 200)), ("Maglev table", maglev)):
        before, after = build(ten), build(nine)
        counts = [0] * 10
        for key in keys:
            counts[before(key)] += 1
        moved = sum(before(key) != after(key) for key in keys) / len(keys)
        print(f"{name:20} moved {moved:6.1%}   busiest over average {max(counts) / 10_000:.2f}")


def long_connections(connections=24, backends=20, trials=100_000):
    rng, idle, most = random.Random(1), 0, 0
    for _ in range(trials):
        counts = [0] * backends
        for _ in range(connections):
            counts[rng.randrange(backends)] += 1
        idle += counts.count(0)
        most += max(counts)
    print(f"{connections} connections on {backends} backends: {idle / trials:.1f} idle, busiest holds {most / trials:.1f}")


if __name__ == "__main__":
    cases = [("random", None), ("round robin", None)] + [
        (policy, signal) for signal in ("live", "own", 0.5, 1, 2, 5, 10) for policy in ("least loaded", "two choices")]
    slow_cases = [("round robin", None), ("least loaded", "own"), ("two choices", "own"), ("two choices", 1)]
    with ProcessPoolExecutor() as pool:
        tasks = [(*case, seed, 0) for case in cases for seed in SEEDS] + [(*case, seed, 5) for case in slow_cases for seed in SEEDS]
        results = list(pool.map(run, tasks))
    print(f"{'rule':16}{'load signal':14}{'mean':>7}{'p99':>7}{'longest queue':>15}")
    for i, (policy, signal) in enumerate(cases + slow_cases):
        if i == len(cases):
            print("With 5 of 100 backends at half speed")
        columns = zip(*results[i * len(SEEDS):(i + 1) * len(SEEDS)])
        label = f"every {signal}" if isinstance(signal, (int, float)) else signal or ""
        print(f"{policy:16}{label:14}" + "".join(f"{statistics.fmean(c):{w}.1f}" for c, w in zip(columns, (7, 7, 15))))
    keys_moved()
    long_connections()
