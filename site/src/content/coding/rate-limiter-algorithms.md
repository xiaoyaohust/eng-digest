---
title: "Rate Limiter: Token Bucket, Sliding Window, and Scaling Out"
description: "Build a configurable rate limiter for a coding interview. Compare fixed window, sliding window log, token bucket, and leaky bucket, with runnable Java and Python code and the multi-server follow-up."
date: 2026-12-28
difficulty: medium
patterns: [token-bucket, sliding-window, hash-map]
languages: [java, python]
tags: [rate-limiting, concurrency, consistent-hashing, redis, interview]
draft: false
socialImage:
  src: "/social/rate-limiter-algorithms.png"
  alt: "Rate Limiter: Token Bucket and Sliding Window. A bucket with a capacity of 3 tokens refills at a fixed rate. Three requests pass at once, and the fourth is rejected because the bucket is empty."
  width: 1200
  height: 630
---

A rate limiter decides whether a request may pass now or has come too soon. The first version takes a few lines, which is why the interview moves on quickly. Which algorithm fits the business rule? What happens when the clock jumps? What changes when one server becomes ten? This guide compares four classic algorithms, implements the best general choice, and then covers those follow-ups.

## Problem statement

Design and implement a rate limiter for an API. It provides one operation:

- `allow(key, nowMs)` returns `true` if the request may pass at time `nowMs`, and `false` if it must be rejected.

The `key` says whose quota is used. It can be a user ID, an API key, or an IP address, and every key has its own independent quota. The quota is set when the limiter is created, in one of two forms:

- **A window:** at most `limit` requests per `windowSizeMs` milliseconds.
- **A bucket:** at most `capacity` requests at once, with new quota added at `refillRatePerSecond`.

For example, a rule of 100 requests per 1000 ms means that a user who sends 150 requests at the same moment gets 100 requests through and 50 rejected. A smaller example is easier to follow by hand. With `capacity = 3` and a refill rate of 1 token per second:

1. Three requests at 0 ms all return `true`.
2. A fourth request at 0 ms returns `false`.
3. A request at 500 ms returns `false`, because only half a token has come back.
4. A request at 1000 ms returns `true`.

The caller passes in the time. This makes every test repeatable, because no test has to sleep. In production, the caller passes the current time.

The interviewer will usually ask two more questions. Which algorithm would you choose, and why? And how does the limiter work when requests are spread over many servers?

## Start with fixed numbers

Suppose the interviewer fixes everything: at most 100 requests per second, one global stream, and one thread. Then two variables are enough, a counter and the number of the current second:

```java
// Fixed numbers: at most 100 requests per 1000 ms, one stream, one thread.
static int count = 0;
static long windowId = -1;

static boolean allow(long nowMs) {
    long currentWindowId = nowMs / 1000;
    if (currentWindowId != windowId) { // A new second starts with an empty counter
        windowId = currentWindowId;
        count = 0;
    }
    if (count >= 100) {
        return false;
    }
    count++;
    return true;
}
```

Integer division maps every time from 0 to 999 to window 0, every time from 1000 to 1999 to window 1, and so on. When the window number changes, the counter starts again from zero. There is no map and no refill rate to convert.

This is a good first answer, because it is short and correct for the rule as stated. It is also a complete **fixed window** limiter, the first of the four algorithms below.

## From fixed numbers to any configuration

The short version writes three decisions into the code: the quota, the length of the window, and the fact that everyone shares one counter. For the general version, each of them becomes an input:

<div class="table-scroll" role="region" aria-label="From fixed numbers to parameters" tabindex="0">

| Fixed version | General version | Where it comes from |
| --- | --- | --- |
| `100` requests | `limit` or `capacity` | Constructor |
| `1000` ms | `windowSizeMs` or `refillRatePerSecond` | Constructor |
| One global counter | One state object per `key`, stored in a map | Argument of `allow` |
| The system clock | `nowMs` | Argument of `allow` |

</div>

After this change, a number such as 100 appears only in a test. The one constant left in the solution is `MS_PER_SECOND`, which converts units and is not a limit.

## Four algorithms

### Fixed window

Divide time into windows of equal length and count the requests in each one. If the counter has reached `limit`, reject.

There are two ways to decide where a window starts:

- **Rolling start.** The first request opens a window, and the first request after that window ends opens the next one. If a user's first request arrives at 1234 ms, the first window is `[1234, 2234)`.
- **Aligned to the clock.** The window number is `nowMs / windowSizeMs`, so the windows are `[0, 1000)`, `[1000, 2000)`, and so on. This is the standard definition, and the one to write in an interview. All keys and all servers agree on the boundaries.

The weak point is the **boundary burst**. With `limit = 100`, a client can send 100 requests at 999 ms and another 100 at 1000 ms. Each window is within its limit, yet 200 requests pass in about one millisecond. That is `2 * limit`. A rolling start does not fix this. One request opens the window, 99 more arrive just before it ends, and 100 arrive just after, so 199 requests still pass almost together.

### Sliding window log

Keep the timestamp of every accepted request in a queue. For each new request, remove the timestamps that are at least `windowSizeMs` old, and then check whether the queue holds fewer than `limit` entries. This version is also called a rolling window.

It enforces the rule exactly: no window of `windowSizeMs`, wherever it starts, contains more than `limit` accepted requests. The price is memory. Each key can store up to `limit` timestamps, so a rule of 10,000 requests per hour can mean 10,000 numbers for one user.

A **sliding window counter** is a cheaper approximation. It keeps only two counters, one for the previous aligned window and one for the current window, and weights the previous one by how much of it the sliding window still covers. Suppose the limit is 100, the previous window had 80 requests, the current one has 30 so far, and 25% of the current window has passed. The estimate is `80 * 0.75 + 30 = 90`, so the request passes. The estimate assumes that requests were spread evenly over the previous window, so it can be slightly wrong in either direction.

### Token bucket

A bucket holds up to `capacity` tokens and gains `refillRatePerSecond` tokens every second. Each request takes one token. If less than one token is left, the request is rejected.

A quiet client saves up tokens and can then send a short burst of up to `capacity` requests. Over a longer time, its average rate cannot exceed the refill rate. Real API clients behave this way: nothing for a while, then a page load that sends ten calls at once.

No background timer is needed. The limiter stores the last token count and the time it was saved. When the next request arrives, it calculates how many tokens were added in between. This is called **lazy refill**.

### Leaky bucket

Turn the picture around. Every accepted request adds one unit of `water` to a bucket, and the water leaks out at a fixed rate. If one more unit would overflow the bucket, the request is rejected.

The aim is a smooth output. Accepted requests wait in a queue, and a worker takes them out at the leak rate. The service behind it never sees a burst. The cost falls on the client: a burst has to wait, and once the bucket is full it is rejected.

One detail often surprises candidates. The counting version stores only `water` and has no queue. If it uses the same capacity and rate, it makes **the same decisions as a token bucket**, because `water` always equals `capacity - tokens`. If your code then forwards each accepted request immediately, the burst still reaches the service behind it. The smoothing comes from the queue and its steady worker.

### The same traffic through all four

Seven requests arrive at 700, 800, 900, 1000, 1100, 1200, and 1700 ms. The window limiters allow 3 requests per 1000 ms. The buckets have a capacity of 3 and a rate of 3 per second. In each cell, the number is what the algorithm checks before it decides.

<div class="table-scroll" role="region" aria-label="Seven requests through four algorithms" tabindex="0">

| Request | Fixed window: count | Sliding log: count | Token bucket: tokens | Leaky bucket: water |
| --- | --- | --- | --- | --- |
| 700 ms | 0, pass | 0, pass | 3.0, pass | 0.0, pass |
| 800 ms | 1, pass | 1, pass | 2.3, pass | 0.7, pass |
| 900 ms | 2, pass | 2, pass | 1.6, pass | 1.4, pass |
| 1000 ms | 0, pass | 3, reject | 0.9, reject | 2.1, reject |
| 1100 ms | 1, pass | 3, reject | 1.2, pass | 1.8, pass |
| 1200 ms | 2, pass | 3, reject | 0.5, reject | 2.5, reject |
| 1700 ms | 3, reject | 2, pass | 2.0, pass | 1.0, pass |

</div>

The fixed window lets six requests through in 500 ms, twice its limit, and then rejects a request at 1700 ms after half a second of silence. The sliding log never has more than three in any second. The token bucket allows the first three, and then lets requests pass only as tokens return.

<figure>
  <a href="/images/coding/rate-limiter-algorithms/four-algorithms-en.svg" title="View full size"><img src="/images/coding/rate-limiter-algorithms/four-algorithms-en.svg" width="640" height="930" loading="lazy" decoding="async" alt="Four timelines with the same seven requests at 700, 800, 900, 1000, 1100, 1200, and 1700 ms. Fixed window: the first six pass, three on each side of the 1000 ms boundary, and 1700 is rejected. Sliding window log: 700, 800, and 900 pass, the next three are rejected, and 1700 passes. Token bucket: 700, 800, 900, 1100, and 1700 pass, and the token level falls with each accepted request and rises over time. Leaky bucket: the same five requests are accepted, but they leave at an even pace, at 700, 1033, 1367, 1700, and 2033 ms." /></a>
  <figcaption>Figure 1. The same seven requests through each algorithm. The two buckets accept the same requests, but the leaky bucket's queue releases them at an even pace.</figcaption>
</figure>

### Which one to choose

<div class="table-scroll" role="region" aria-label="Four algorithms compared" tabindex="0">

| Algorithm | Time per call | Space per key | Strength | Weakness | Good for |
| --- | --- | --- | --- | --- | --- |
| Fixed window | `O(1)` | `O(1)` | Shortest code | Up to `2 * limit` around a boundary | A quick first version |
| Sliding window log | Amortized `O(1)`, worst case `O(L)` | `O(L)` | Exact in every window | Stores every accepted timestamp | Strict limits with a small quota |
| Token bucket | `O(1)` | `O(1)` | Controlled bursts and a limited average rate | Two parameters to tune, not a strict window limit | Most public APIs |
| Leaky bucket | `O(1)` | `O(1)` for the counter, plus the queue | Steady output | Bursts wait or are rejected | Protecting a slow service |

</div>

Here `L` is the `limit`. A short version to remember for the interview:

- Strictly at most N requests in **any** window: **sliding window log**.
- Short bursts are fine, but the average must be limited: **token bucket**.
- The service behind it needs a steady flow: **leaky bucket** with a queue.
- Something simple today: **fixed window**.

If the interviewer does not state the rule, choose the token bucket and say why. It needs constant time and memory, and it treats normal bursts kindly.

Be ready for one challenge: "Is a token bucket also at most 100 per second?" Not strictly. In any period of `T` milliseconds, it allows at most `capacity + refillRatePerSecond * T / 1000` requests. With a capacity of 100 and a rate of 100 per second, the busiest second can hold about 200: a full bucket, plus everything refilled during that second. If that is too many, use a smaller capacity, or use the sliding window log.

## Optimal algorithm: token bucket with lazy refill

Each key stores two values, `tokens` and `lastRefillTimeMs`. One call to `allow` does three things:

1. **Find the bucket.** A new key gets a full bucket, created at `nowMs`.
2. **Refill.** Calculate `elapsedMs = nowMs - lastRefillTimeMs`. Add `elapsedMs * refillRatePerSecond / 1000` tokens, but never go above `capacity`.
3. **Decide.** If at least one token is available, take one, save the new values, and return `true`. If not, return `false`.

### Walk through an example

Use `capacity = 3` and 1 token per second. "Available" is the number of tokens after the refill and before the decision.

<div class="table-scroll" role="region" aria-label="Token bucket state for each request" tabindex="0">

| `nowMs` | `elapsedMs` | Available | Decision | Saved `tokens` | Saved `lastRefillTimeMs` |
| --- | --- | --- | --- | --- | --- |
| 0 | new key | 3.0 | pass | 2.0 | 0 |
| 0 | 0 | 2.0 | pass | 1.0 | 0 |
| 0 | 0 | 1.0 | pass | 0.0 | 0 |
| 0 | 0 | 0.0 | reject | 0.0 | 0 |
| 500 | 500 | 0.5 | reject | 0.0 | 0 |
| 1000 | 1000 | 1.0 | pass | 0.0 | 1000 |
| 2500 | 1500 | 1.5 | pass | 0.5 | 2500 |
| 2600 | 100 | 0.6 | reject | 0.5 | 2500 |
| 10000 | 7500 | 3.0 | pass | 2.0 | 10000 |

</div>

In the last row, the calculation gives `0.5 + 7.5 = 8.0` tokens, and the cap reduces it to 3. This cap is what keeps a burst within `capacity` after a long quiet period.

### Why a rejected request saves nothing

Look at the row for 500 ms. The request is rejected, and the saved values stay the same. The next request measures its elapsed time from 0 again.

Many solutions save the refilled amount on every call. That looks harmless, but it adds up small rounding errors. If a client polls every 100 ms, the code adds 0.1 ten times, and in floating-point arithmetic the sum is `0.9999999999999999`. The request at 1000 ms is then rejected although one full second has passed. Saving only when a token is taken avoids this common case, and it also skips a write.

## Edge cases and special inputs

The prompt leaves several cases open. Say which one you assume, and what the other choice would change.

**The clock goes backward.** NTP can correct the system clock, and two threads can arrive with timestamps in the wrong order. **Case A (default):** if `nowMs` is earlier than `lastRefillTimeMs`, treat the elapsed time as `0`. No tokens are removed, and `lastRefillTimeMs` does not move back. If it did move back, the same period would be refilled twice. **Case B:** inside a single process, avoid the problem by reading a monotonic clock, `System.nanoTime()` in Java or `time.monotonic()` in Python, and converting it to milliseconds. Such a clock never goes backward, but its values have no meaning on another server.

**The configuration is zero or negative.** **Case A (default):** the constructor throws `IllegalArgumentException` or `ValueError` if `capacity`, `refillRatePerSecond`, `limit`, or `windowSizeMs` is not positive. A wrong setting then fails at startup, before any traffic arrives. **Case B:** some products use a quota of 0 to mean "block this client". Then accept `capacity = 0` and return `false` for every request. The refill logic already does this, because the available amount can never reach 1.

**The first request of a new key.** **Case A (default):** the bucket starts full, so a new client can use its whole burst at once. **Case B:** if thousands of new clients may arrive together after a restart, start with an empty or half-full bucket. Add a constructor parameter `initialTokens` and use it in the one place where a bucket is created.

**There are very many keys.** **Case A (default):** the map keeps one small bucket for every key it has seen. This is fine for a known set of users. **Case B:** with IP addresses as keys, the map grows without a limit, so remove idle buckets with a time to live (TTL) or a least recently used (LRU) policy. A bucket that has been idle for `capacity / refillRatePerSecond` seconds is full again, exactly like a new one. If the TTL is at least that long, removing the bucket changes no decision.

**Some requests cost more than others.** **Case A (default):** every request takes one token. **Case B:** a batch call or an expensive report takes `cost` tokens. Add a `cost` parameter, compare with `available < cost`, and subtract `cost`. Two inputs need a check: a `cost` that is not positive, and a `cost` above `capacity`, which could never pass no matter how long the client waits.

**Several threads call `allow` at once.** Without a lock, two threads can both read the last token and both pass. **Case A (default):** each bucket has its own lock, so requests for the same key take turns and different keys do not block each other. **Case B:** in Java, put the whole update inside `ConcurrentHashMap.compute(key, ...)`, which runs atomically for that key. This is the better choice once idle buckets are removed, because removal and update then go through the same map operation. In Python, use a fixed array of locks and choose one by the hash of the key, so that the same lock protects both the map entry and the bucket.

A rejected client also wants to know when to try again. The wait is `(1 - available) * 1000 / refillRatePerSecond` milliseconds, rounded up. An HTTP API returns status 429 with a `Retry-After` header, usually given in seconds.

## Java solution

Save as `TokenBucketTest.java` and run `javac TokenBucketTest.java && java TokenBucketTest` with Java 8 or later. The limiter has a constructor and one method, `allow`. The small `replay` helper belongs to the tests.

```java
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

class BucketState {
    double tokens;
    long lastRefillTimeMs;

    BucketState(double tokens, long lastRefillTimeMs) {
        this.tokens = tokens;
        this.lastRefillTimeMs = lastRefillTimeMs;
    }
}

class TokenBucketRateLimiter {
    private static final double MS_PER_SECOND = 1000.0;

    private final int capacity;
    private final double refillRatePerSecond;
    private final Map<String, BucketState> buckets = new ConcurrentHashMap<>();

    TokenBucketRateLimiter(int capacity, double refillRatePerSecond) {
        if (capacity <= 0 || refillRatePerSecond <= 0 || !Double.isFinite(refillRatePerSecond)) {
            throw new IllegalArgumentException("capacity and refill rate must be positive and finite");
        }
        this.capacity = capacity;
        this.refillRatePerSecond = refillRatePerSecond;
    }

    // Returns true and takes one token if the request for this key may pass at nowMs.
    boolean allow(String key, long nowMs) {
        // --- Look up or initialize bucket state for this key ---
        BucketState bucket = buckets.computeIfAbsent(key, unused -> new BucketState(capacity, nowMs));

        synchronized (bucket) { // One lock per key, so different keys do not wait for each other
            // --- Lazily refill tokens based on elapsed time ---
            long elapsedMs = Math.max(0, nowMs - bucket.lastRefillTimeMs); // 0 if the clock went back
            double refilled = elapsedMs * refillRatePerSecond / MS_PER_SECOND;
            double available = Math.min(capacity, bucket.tokens + refilled);

            // --- Consume token if available and update state ---
            if (available < 1) {
                return false; // Nothing is saved, so the next call measures from the same start time
            }
            bucket.tokens = available - 1;
            bucket.lastRefillTimeMs = Math.max(bucket.lastRefillTimeMs, nowMs);
            return true;
        }
    }
}

public class TokenBucketTest {
    // Sends one request per timestamp and lists each decision.
    static String replay(TokenBucketRateLimiter limiter, String key, long... timesMs) {
        List<String> decisions = new ArrayList<>();
        for (long nowMs : timesMs) {
            decisions.add(nowMs + (limiter.allow(key, nowMs) ? " ALLOW" : " REJECT"));
        }
        return "[" + String.join(", ", decisions) + "]";
    }

    public static void main(String[] args) {
        // Test 1: A new bucket is full. It allows a burst of 3, then rejects the 4th request.
        TokenBucketRateLimiter limiter = new TokenBucketRateLimiter(3, 1.0);
        System.out.println("Test 1: " + replay(limiter, "user-a", 0, 0, 0, 0));

        // Test 2: Half a token is not enough. A full token after 1000 ms allows one request.
        System.out.println("Test 2: " + replay(limiter, "user-a", 500, 1000, 1000));
        // Polling every 100 ms must not lose the token to floating-point rounding.
        TokenBucketRateLimiter polled = new TokenBucketRateLimiter(1, 1.0);
        System.out.println("Test 2: polled: "
                + replay(polled, "user-a", 0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000));

        // Test 3: After almost an hour without requests, the bucket holds 3 tokens, not thousands.
        System.out.println("Test 3: " + replay(limiter, "user-a", 3600000, 3600000, 3600000, 3600000));

        // Test 4: Each key has its own bucket. user-a is empty, and user-b can still pass.
        System.out.println("Test 4: user-a: " + replay(limiter, "user-a", 3600000));
        System.out.println("Test 4: user-b: " + replay(limiter, "user-b", 3600000));

        // Test 5: The clock jumps back from 10000 to 4000. No token is lost, and none is added twice.
        TokenBucketRateLimiter regressed = new TokenBucketRateLimiter(2, 1.0);
        System.out.println("Test 5: " + replay(regressed, "user-a", 10000, 4000, 4000, 10500, 11000, 11000));

        // Test 6: Other settings: 2.5 tokens per second, one token every 2 seconds, and 100 per second.
        TokenBucketRateLimiter fractional = new TokenBucketRateLimiter(5, 2.5);
        System.out.println("Test 6: 2.5/s: " + replay(fractional, "user-a", 0, 0, 0, 0, 0, 0, 399, 400));
        TokenBucketRateLimiter slow = new TokenBucketRateLimiter(1, 0.5);
        System.out.println("Test 6: 0.5/s: " + replay(slow, "user-a", 0, 1999, 2000));
        TokenBucketRateLimiter large = new TokenBucketRateLimiter(100, 100.0);
        int allowed = 0;
        for (int i = 0; i < 150; i++) {
            if (large.allow("user-a", 0)) {
                allowed++;
            }
        }
        System.out.println("Test 6: 100/s: allowed " + allowed + " of 150 requests at 0 ms");

        // Test 7: The constructor rejects a capacity or refill rate that is not positive.
        double[][] invalidConfigs = {{0, 1.0}, {-5, 1.0}, {3, 0.0}, {3, -1.0}};
        for (double[] config : invalidConfigs) {
            try {
                new TokenBucketRateLimiter((int) config[0], config[1]);
                System.out.println("Test 7: no error");
            } catch (IllegalArgumentException e) {
                System.out.println("Test 7: capacity=" + (int) config[0] + ", rate=" + config[1] + ": " + e.getMessage());
            }
        }
    }
}
```

`computeIfAbsent` makes sure that two threads with the same new key share one bucket. The `synchronized` block then makes refill and consume a single step.

## Python solution

Save as `token_bucket.py` and run `python3 token_bucket.py` with Python 3.9 or later.

```python
import math
import threading


class BucketState:
    def __init__(self, tokens: float, last_refill_time_ms: int):
        self.tokens = tokens
        self.last_refill_time_ms = last_refill_time_ms
        self.lock = threading.Lock()


class TokenBucketRateLimiter:
    MS_PER_SECOND = 1000.0

    def __init__(self, capacity: int, refill_rate_per_second: float):
        if capacity <= 0 or refill_rate_per_second <= 0 or not math.isfinite(refill_rate_per_second):
            raise ValueError("capacity and refill rate must be positive and finite")
        self.capacity = capacity
        self.refill_rate_per_second = refill_rate_per_second
        self.buckets: dict[str, BucketState] = {}

    def allow(self, key: str, now_ms: int) -> bool:
        """Return True and take one token if the request for this key may pass at now_ms."""
        # --- Look up or initialize bucket state for this key ---
        bucket = self.buckets.get(key)
        if bucket is None:
            # setdefault is atomic in CPython, so racing threads still share one bucket.
            bucket = self.buckets.setdefault(key, BucketState(self.capacity, now_ms))

        with bucket.lock:  # One lock per key, so different keys do not wait for each other
            # --- Lazily refill tokens based on elapsed time ---
            elapsed_ms = max(0, now_ms - bucket.last_refill_time_ms)  # 0 if the clock went back
            refilled = elapsed_ms * self.refill_rate_per_second / self.MS_PER_SECOND
            available = min(self.capacity, bucket.tokens + refilled)

            # --- Consume token if available and update state ---
            if available < 1:
                return False  # Nothing is saved, so the next call measures from the same start time
            bucket.tokens = available - 1
            bucket.last_refill_time_ms = max(bucket.last_refill_time_ms, now_ms)
            return True


def replay(limiter: TokenBucketRateLimiter, key: str, *times_ms: int) -> str:
    """Send one request per timestamp and list each decision."""
    decisions = [f"{now_ms} {'ALLOW' if limiter.allow(key, now_ms) else 'REJECT'}" for now_ms in times_ms]
    return "[" + ", ".join(decisions) + "]"


if __name__ == "__main__":
    # Test 1: A new bucket is full. It allows a burst of 3, then rejects the 4th request.
    limiter = TokenBucketRateLimiter(3, 1.0)
    print("Test 1:", replay(limiter, "user-a", 0, 0, 0, 0))

    # Test 2: Half a token is not enough. A full token after 1000 ms allows one request.
    print("Test 2:", replay(limiter, "user-a", 500, 1000, 1000))
    # Polling every 100 ms must not lose the token to floating-point rounding.
    polled = TokenBucketRateLimiter(1, 1.0)
    print("Test 2: polled:", replay(polled, "user-a", *range(0, 1001, 100)))

    # Test 3: After almost an hour without requests, the bucket holds 3 tokens, not thousands.
    print("Test 3:", replay(limiter, "user-a", 3600000, 3600000, 3600000, 3600000))

    # Test 4: Each key has its own bucket. user-a is empty, and user-b can still pass.
    print("Test 4: user-a:", replay(limiter, "user-a", 3600000))
    print("Test 4: user-b:", replay(limiter, "user-b", 3600000))

    # Test 5: The clock jumps back from 10000 to 4000. No token is lost, and none is added twice.
    regressed = TokenBucketRateLimiter(2, 1.0)
    print("Test 5:", replay(regressed, "user-a", 10000, 4000, 4000, 10500, 11000, 11000))

    # Test 6: Other settings: 2.5 tokens per second, one token every 2 seconds, and 100 per second.
    fractional = TokenBucketRateLimiter(5, 2.5)
    print("Test 6: 2.5/s:", replay(fractional, "user-a", 0, 0, 0, 0, 0, 0, 399, 400))
    slow = TokenBucketRateLimiter(1, 0.5)
    print("Test 6: 0.5/s:", replay(slow, "user-a", 0, 1999, 2000))
    large = TokenBucketRateLimiter(100, 100.0)
    allowed = sum(large.allow("user-a", 0) for _ in range(150))
    print(f"Test 6: 100/s: allowed {allowed} of 150 requests at 0 ms")

    # Test 7: The constructor rejects a capacity or refill rate that is not positive.
    for capacity, rate in [(0, 1.0), (-5, 1.0), (3, 0.0), (3, -1.0)]:
        try:
            TokenBucketRateLimiter(capacity, rate)
            print("Test 7: no error")
        except ValueError as error:
            print(f"Test 7: capacity={capacity}, rate={rate}: {error}")
```

The global interpreter lock (GIL) does not replace the lock in the bucket. A thread switch can still happen between reading `bucket.tokens` and writing it back.

## Verify the output

Both programs were compiled and run, and they print identical output:

```text
Test 1: [0 ALLOW, 0 ALLOW, 0 ALLOW, 0 REJECT]
Test 2: [500 REJECT, 1000 ALLOW, 1000 REJECT]
Test 2: polled: [0 ALLOW, 100 REJECT, 200 REJECT, 300 REJECT, 400 REJECT, 500 REJECT, 600 REJECT, 700 REJECT, 800 REJECT, 900 REJECT, 1000 ALLOW]
Test 3: [3600000 ALLOW, 3600000 ALLOW, 3600000 ALLOW, 3600000 REJECT]
Test 4: user-a: [3600000 REJECT]
Test 4: user-b: [3600000 ALLOW]
Test 5: [10000 ALLOW, 4000 ALLOW, 4000 REJECT, 10500 REJECT, 11000 ALLOW, 11000 REJECT]
Test 6: 2.5/s: [0 ALLOW, 0 ALLOW, 0 ALLOW, 0 ALLOW, 0 ALLOW, 0 REJECT, 399 REJECT, 400 ALLOW]
Test 6: 0.5/s: [0 ALLOW, 1999 REJECT, 2000 ALLOW]
Test 6: 100/s: allowed 100 of 150 requests at 0 ms
Test 7: capacity=0, rate=1.0: capacity and refill rate must be positive and finite
Test 7: capacity=-5, rate=1.0: capacity and refill rate must be positive and finite
Test 7: capacity=3, rate=0.0: capacity and refill rate must be positive and finite
Test 7: capacity=3, rate=-1.0: capacity and refill rate must be positive and finite
```

- Test 1 uses the whole burst of 3 and rejects the fourth request.
- Test 2 continues with the empty bucket. Half a token is rejected, and a full token passes. The polled limiter shows that ten calls at intervals of 100 ms do not lose the token at 1000 ms.
- Test 3 waits for almost an hour and still gets only 3 requests.
- Test 4 sends a request for each of two keys at the same moment. The empty bucket of `user-a` does not affect `user-b`.
- Test 5 moves the clock from 10000 back to 4000. The second token is still there and can be used. At 10500 only half a token has returned since 10000, so the request is rejected. A limiter that moved its saved time back to 4000 would wrongly pass it.
- Test 6 runs three other configurations, including the 100 per second from the problem statement.
- Test 7 covers four invalid configurations.

The Python version was also compared with an exact version that uses fractions, on 20,000 random request sequences. In 29 of them the decisions differed. Each time, the first difference came from a request for which the exact count was 1 and the floating-point count was a tiny bit below it, so that request had to wait one more millisecond. If this matters, count in whole units, for example thousandths of a token, with a whole number added per millisecond. In a separate test, 16 threads shared two buckets of 500 tokens, and both the Java and the Python versions accepted exactly 1000 requests.

## Strict variant: sliding window log

If the interviewer says "never more than N in any second", change the algorithm, and leave the structure as it is: one state object per key, one lock per key, and one `allow` method. The state is now a queue of accepted timestamps.

Save as `SlidingWindowTest.java`:

```java
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

class SlidingWindowRateLimiter {
    private final int limit;
    private final long windowSizeMs;
    private final Map<String, Deque<Long>> logs = new ConcurrentHashMap<>();

    SlidingWindowRateLimiter(int limit, long windowSizeMs) {
        if (limit <= 0 || windowSizeMs <= 0) {
            throw new IllegalArgumentException("limit and window size must be positive");
        }
        this.limit = limit;
        this.windowSizeMs = windowSizeMs;
    }

    // Returns true and records the request if fewer than limit requests passed in the last window.
    boolean allow(String key, long nowMs) {
        // --- Look up or create the log of accepted timestamps for this key ---
        Deque<Long> log = logs.computeIfAbsent(key, unused -> new ArrayDeque<>());

        synchronized (log) {
            // --- Drop timestamps that have left the window ---
            long timeMs = log.isEmpty() ? nowMs : Math.max(nowMs, log.peekLast()); // Never go back
            while (!log.isEmpty() && timeMs - log.peekFirst() >= windowSizeMs) {
                log.pollFirst();
            }

            // --- Record the request if the window still has room ---
            if (log.size() >= limit) {
                return false;
            }
            log.addLast(timeMs);
            return true;
        }
    }
}

public class SlidingWindowTest {
    // Sends one request per timestamp and lists each decision.
    static String replay(SlidingWindowRateLimiter limiter, String key, long... timesMs) {
        List<String> decisions = new ArrayList<>();
        for (long nowMs : timesMs) {
            decisions.add(nowMs + (limiter.allow(key, nowMs) ? " ALLOW" : " REJECT"));
        }
        return "[" + String.join(", ", decisions) + "]";
    }

    public static void main(String[] args) {
        // Test 1: Crossing the 1000 ms boundary gives no extra quota. A slot opens at 700 + 1000.
        SlidingWindowRateLimiter limiter = new SlidingWindowRateLimiter(3, 1000);
        System.out.println("Test 1: " + replay(limiter, "user-a", 700, 800, 900, 1000, 1100, 1200, 1699, 1700));

        // Test 2: Another key has its own log.
        System.out.println("Test 2: " + replay(limiter, "user-b", 1700));

        // Test 3: Another limit and window size, with a clock that jumps back to 200.
        SlidingWindowRateLimiter other = new SlidingWindowRateLimiter(2, 250);
        System.out.println("Test 3: " + replay(other, "user-a", 500, 200, 600, 749, 750));

        // Test 4: The constructor rejects a limit or window size that is not positive.
        int[][] invalidConfigs = {{0, 1000}, {3, 0}};
        for (int[] config : invalidConfigs) {
            try {
                new SlidingWindowRateLimiter(config[0], config[1]);
                System.out.println("Test 4: no error");
            } catch (IllegalArgumentException e) {
                System.out.println("Test 4: limit=" + config[0] + ", window=" + config[1] + ": " + e.getMessage());
            }
        }
    }
}
```

The same limiter in Python, saved as `sliding_window.py`:

```python
import threading
from collections import deque


class RequestLog:
    def __init__(self):
        self.times_ms: deque[int] = deque()
        self.lock = threading.Lock()


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_size_ms: int):
        if limit <= 0 or window_size_ms <= 0:
            raise ValueError("limit and window size must be positive")
        self.limit = limit
        self.window_size_ms = window_size_ms
        self.logs: dict[str, RequestLog] = {}

    def allow(self, key: str, now_ms: int) -> bool:
        """Return True and record the request if fewer than limit requests passed in the last window."""
        # --- Look up or create the log of accepted timestamps for this key ---
        log = self.logs.get(key)
        if log is None:
            log = self.logs.setdefault(key, RequestLog())

        with log.lock:
            # --- Drop timestamps that have left the window ---
            times = log.times_ms
            time_ms = max(now_ms, times[-1]) if times else now_ms  # Never go back
            while times and time_ms - times[0] >= self.window_size_ms:
                times.popleft()

            # --- Record the request if the window still has room ---
            if len(times) >= self.limit:
                return False
            times.append(time_ms)
            return True


def replay(limiter: SlidingWindowRateLimiter, key: str, *times_ms: int) -> str:
    """Send one request per timestamp and list each decision."""
    decisions = [f"{now_ms} {'ALLOW' if limiter.allow(key, now_ms) else 'REJECT'}" for now_ms in times_ms]
    return "[" + ", ".join(decisions) + "]"


if __name__ == "__main__":
    # Test 1: Crossing the 1000 ms boundary gives no extra quota. A slot opens at 700 + 1000.
    limiter = SlidingWindowRateLimiter(3, 1000)
    print("Test 1:", replay(limiter, "user-a", 700, 800, 900, 1000, 1100, 1200, 1699, 1700))

    # Test 2: Another key has its own log.
    print("Test 2:", replay(limiter, "user-b", 1700))

    # Test 3: Another limit and window size, with a clock that jumps back to 200.
    other = SlidingWindowRateLimiter(2, 250)
    print("Test 3:", replay(other, "user-a", 500, 200, 600, 749, 750))

    # Test 4: The constructor rejects a limit or window size that is not positive.
    for limit, window in [(0, 1000), (3, 0)]:
        try:
            SlidingWindowRateLimiter(limit, window)
            print("Test 4: no error")
        except ValueError as error:
            print(f"Test 4: limit={limit}, window={window}: {error}")
```

Both print:

```text
Test 1: [700 ALLOW, 800 ALLOW, 900 ALLOW, 1000 REJECT, 1100 REJECT, 1200 REJECT, 1699 REJECT, 1700 ALLOW]
Test 2: [1700 ALLOW]
Test 3: [500 ALLOW, 200 ALLOW, 600 REJECT, 749 REJECT, 750 ALLOW]
Test 4: limit=0, window=1000: limit and window size must be positive
Test 4: limit=3, window=0: limit and window size must be positive
```

Test 1 is the boundary example from Figure 1. The request at 1699 ms is still rejected, because the one from 700 ms is only 999 ms old. At 1700 ms it leaves the window and a slot opens. In Test 3, the request with the time 200 is recorded as 500, so the queue stays sorted. Rejected requests are not recorded, so a client that keeps retrying does not extend its own wait. The Python version was also compared with a brute-force check, which counts all accepted requests again for every call, and all 20,000 random sequences matched. Both versions passed the thread test described above as well.

## Time and space complexity

Define three variables:

- `K` is the number of active keys.
- `L` is the `limit`, the largest number of accepted requests in one window.
- `N` is the total number of requests.

**Token bucket time: `O(1)` per call**, so `O(N)` for all requests. A call does one hash map lookup, on average constant time, and then a fixed number of arithmetic operations. It never looks at earlier requests, and no background timer runs. The length of the idle period does not matter either, because one multiplication covers an hour as easily as a millisecond.

**Token bucket space: `O(K)`.** Every active key stores two numbers and a lock, which is `O(1)` per key. Neither `capacity` nor the traffic volume changes this.

The other algorithms, for comparison:

- **Fixed window:** `O(1)` time and `O(K)` space. Each key has one counter and one window number.
- **Leaky bucket, counting version:** `O(1)` time and `O(K)` space. Each key has the water level and the time of the last update. A real queue adds space for the waiting requests.
- **Sliding window log:** `O(K * L)` space, because each key can hold `L` timestamps. A single call can take `O(L)` time when a whole window of timestamps expires at once. The amortized time is `O(1)`, because each timestamp is added once and removed at most once. All `N` calls together remove at most `N` timestamps.

## Follow-up: many servers

The code above keeps its state in local memory. Now put ten servers behind a load balancer that uses round-robin. The requests of one user are spread over all ten, and each server sees only a tenth of them. Every server allows the full quota, so together they can allow up to ten times the limit.

There are two direct ways to fix this: send each key to one server, or keep the state in one shared place.

### Local memory with consistent hashing

Hash the rate limit key, for example `userId`, onto a consistent hashing ring, and send the request to the server that owns that part of the ring. All requests of one user reach the same server, so its local bucket sees all of that user's traffic and the count is correct.

Three advantages:

- **Fast.** The check is a memory access, with no network call to a shared store.
- **Easy to scale.** Going from `n` to `n + 1` servers moves only about `1 / (n + 1)` of the keys. With plain `hash(key) % n`, almost all keys would move.
- **Cheap.** There is no shared store to run, and the servers do not need to synchronize their counters.

Four problems to mention before the interviewer asks:

- **Scaling moves some keys.** A moved key gets a new, full bucket on its new server, so that client can send one extra burst. Many products accept this. If not, copy the state during the move or use a shared store.
- **A crash loses the counters.** Local memory is gone when the server stops, and its keys start again with full buckets elsewhere. The limit is too loose for a short time.
- **A hot key stays on one server.** Consistent hashing spreads keys, not requests. One very large customer or one attacking IP address can overload its server. Block abusive traffic earlier at the edge, give large customers their own servers, or split the key into `p` parts with `1 / p` of the quota each.
- **The routing layer must use the same key.** It does not help if only the limiter knows the hash. The gateway, the sidecar, or the service mesh must route by the same key that the limiter counts by, for example a user ID header. If the gateway hashes the IP address and the limiter counts by user, the counts are wrong again.

### Central Redis

All servers can stay stateless if the bucket is stored in Redis. Any server can then handle any request, and scaling the API servers does not reset a bucket.

The update must be atomic. If a server reads the tokens with one command and writes them back with another, two servers can both read the last token. Put the refill, the check, and the write into one Lua script, which Redis runs without interruption. Use the time from Redis instead of each server's own clock, and set an expiry on every key so that idle buckets disappear.

The costs are a network round trip on every request, and a store that must be sharded and kept available. A hot key is still a problem, because one key lives on one shard. Also decide what happens when Redis is unreachable: **fail open** lets requests pass and protects availability, and **fail closed** rejects them and protects the service behind the limiter.

### Two layers in production

Many systems combine both. The gateway applies a coarse limit from local memory, which stops obvious floods at almost no cost. Requests that pass can then reach Redis, but only for the endpoints that need an accurate limit, such as login, payment, or a paid quota. Set the coarse limit higher than the accurate one, so that the first layer does not reject a client that is still within its quota.

<figure>
  <a href="/images/coding/rate-limiter-algorithms/scaling-out-en.svg" title="View full size"><img src="/images/coding/rate-limiter-algorithms/scaling-out-en.svg" width="640" height="1000" loading="lazy" decoding="async" alt="Three designs for many servers. Design 1: a gateway hashes the user ID onto a ring with servers A, B, and C, and each server keeps its buckets in local memory. The risks are that new servers take over some keys with full buckets, a crash loses counters, a hot key overloads one server, and the gateway must hash the same key. Design 2: any server can handle any request, and all of them run one atomic Lua script on a shared Redis. This costs a network round trip and Redis must be sharded and available. Design 3: the gateway applies a coarse local limit first, normal endpoints go straight to the service, and key endpoints such as login and payment also pass an accurate Redis limit." /></a>
  <figcaption>Figure 2. Route each key to one server, share the state in Redis, or use a coarse local limit in front of an accurate shared one.</figcaption>
</figure>

<div class="table-scroll" role="region" aria-label="Distributed designs compared" tabindex="0">

| | Local memory and consistent hashing | Central Redis | Two layers |
| --- | --- | --- | --- |
| Added latency | Almost none | One network round trip | A round trip only for key endpoints |
| Accuracy | Approximate when servers change | One shared count for all servers | Coarse first, accurate where it matters |
| Routing | Must follow the key | Any server | Any server for the Redis check |
| Main risk | Lost counters and hot keys | Redis load and availability | Two sets of limits to maintain |
| Good for | High traffic, small errors are fine | Strict quotas | Most large APIs |

</div>

A complete answer for the interview fits in three sentences: "If the counters are in local memory, I route by the rate limit key with consistent hashing, so each user always reaches the same server. This is fast and moves few keys when I scale, but it is approximate, because a crash or a move resets some buckets. Where the limit must be accurate, I keep the bucket in Redis and update it with an atomic script, usually behind a coarse local limit at the gateway."
