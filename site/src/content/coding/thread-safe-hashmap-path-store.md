---
title: "Thread-Safe HashMap Path Store at Scale"
description: "Build an in-memory path store with createPath and get, make it safe for many threads with striped locks, and explain what large data changes: not the average Big-O, but the real latency."
date: 2026-12-28
difficulty: medium
patterns: [hash-map, lock-striping, check-then-act]
languages: [java, python]
tags: [hash-map, concurrency, file-system, scalability, interview]
draft: false
socialImage:
  src: "/social/thread-safe-hashmap-path-store.png"
  alt: "Thread-Safe HashMap Path Store at Scale. Creates under /x and /a use two different lock stripes above one shared map, and a second create of /a/b waits and returns false."
  width: 1200
  height: 630
---

A hash map from path to value solves the first version of this problem in a few lines. The interview is about the two questions that come next: what happens when many threads use the map, and what happens when it holds a huge number of paths. "Use `ConcurrentHashMap`" and "it is still `O(1)`" are both good first sentences. This guide explains what to say after them, and builds one small class that puts the answers into code.

## Problem statement

Design an in-memory key-value store whose keys are paths, like a very small file system. It supports two operations:

- `createPath(path, value)` creates a new path and binds an integer to it. The parent path must already exist, and the path itself must not exist yet. Return `true` if the path was created, and `false` otherwise.
- `get(path)` returns the value of a path, or a "not found" marker if the path was never created.

A path is a list of names, each with a `/` in front, such as `/a` or `/a/b`. The parent of `/a/b` is `/a`. The parent of `/a` is the root, which always exists and holds no value.

For example, starting from an empty store:

1. `createPath("/a", 1)` returns `true`.
2. `createPath("/a/b", 2)` returns `true`, because `/a` exists.
3. `createPath("/x/y", 3)` returns `false`, because `/x` does not exist.
4. `createPath("/a", 9)` returns `false`, because `/a` is taken. Its value is still 1.
5. `get("/a/b")` returns 2, and `get("/x/y")` finds nothing.

The interviewer then asks two follow-up questions:

1. **Multi-threading.** How do you make this store thread-safe under high concurrency? Why is it not enough to replace `HashMap` with `ConcurrentHashMap`?
2. **Large data.** If the number of stored paths grows very large, does the time complexity of `get` and `createPath` change? What gets slower in production, and how do you work around it?

## Solving it with fixed numbers

Suppose the interviewer fixes everything: the delimiter is always `/`, the map starts with room for 1024 paths, and a single lock is good enough. Then `createPath` is short:

1. Find the last `/` and take everything before it as the parent.
2. Take the one lock on the whole store.
3. If the parent is missing or the path exists, return `false`. Otherwise store the value and return `true`.

If the interviewer says "use 16 locks", the only new line picks one of the 16 by the hash of the parent path.

This is a good thing to say first, because it is correct and takes a minute. Its limits come from the constants. A store for ten million paths grows its table again and again from 1024. Sixteen locks may be too few for one machine and more than another one needs. And a store for names such as `.com.shop` needs a different delimiter.

## From fixed numbers to a general solution

None of these constants belongs in the class. Each one becomes a constructor argument:

<div class="table-scroll" role="region" aria-label="Fixed numbers and their parameters" tabindex="0">

| In the fixed version | In the general version | How to choose it |
| --- | --- | --- |
| Room for 1024 paths | `initialCapacity` | The number of paths you expect to store |
| One lock, or 16 locks | `stripeCount` | A few times the number of threads that write at once |
| The character `/` | `delimiter`, a string of any length | The path format of the caller |

</div>

With `stripeCount = 1`, the general class behaves like the version with one lock for all creates. Concrete numbers appear only in `main`, where the tests create the objects.

## Core design

The store is one hash map from the full path to its value. `createPath` has three steps.

**Validate the path.** Scan from left to right, from one delimiter to the next. If two delimiters touch, or if nothing follows the last one, a name is empty and the path is invalid. The same scan remembers where the last delimiter starts.

**Find the parent.** The parent is everything before the last delimiter. For `/a/b` it is `/a`. For `/a` it is the empty string, which stands for the root, so there is nothing to look up.

**Check and insert.** The parent must be in the map and the path must not be. Then store the value.

`get` is a single lookup. It does not need to validate its input, because an invalid path is never stored and is therefore never found.

With one thread, this is the complete solution. The third step is where threads cause trouble.

## Follow-up: multi-threading

### Why ConcurrentHashMap alone is not enough

A plain `HashMap` is unsafe as soon as one thread writes while others read or write. Updates can get lost, and readers can miss entries during a resize. `ConcurrentHashMap` fixes that: each single call, such as `get` or `put`, is safe. For `get(path)` nothing more is needed.

`createPath` is different, because it makes several calls. This code still has a bug, even when `map` is a `ConcurrentHashMap`:

```java
if (!map.containsKey(path)) {
    map.put(path, value);
    return true;
}
return false;
```

Two threads create `/a` at the same time. Both call `containsKey`, and both see that the path is free. Both call `put`. The second value replaces the first, and both callers are told that they created the path. This pattern is called **check-then-act**: each call is atomic, but the pair is not.

`putIfAbsent(path, value)` closes this gap. It checks and inserts in one atomic step, and exactly one caller gets `null` back. But its guarantee covers one key. `createPath` also depends on a second key, the parent, and no single map call covers both.

### Three levels of locking

<div class="table-scroll" role="region" aria-label="Three levels of locking" tabindex="0">

| Level | How it works | Reads | Creates | When it fits |
| --- | --- | --- | --- | --- |
| 1. One lock | `synchronized` around every method | Wait for everyone | One at a time | Low traffic, or the first draft |
| 2. Read-write lock | `get` takes the read lock, `createPath` takes the write lock | Run together, but wait for a writer | One at a time | Many reads, few creates |
| 3. Striped locks | `ConcurrentHashMap`, one lock per group of parents, `putIfAbsent` | Never wait for a stripe | Run together under different parents | Many reads and many creates |

</div>

The code in this guide uses level 3. It keeps an array of `stripeCount` locks. To create `/a/b`, hash the parent `/a`, use the result to pick one lock, and hold only that lock during the check and the insert. To create `/x/y`, do the same with `/x`. The two calls usually pick different locks and run at the same time.

<figure>
  <a href="/images/coding/thread-safe-hashmap-path-store/striped-locks-en.svg" title="View full size"><img src="/images/coding/thread-safe-hashmap-path-store/striped-locks-en.svg" width="640" height="790" loading="lazy" decoding="async" alt="Four threads use one store with four lock stripes. T3 creates /x/y, and its parent /x hashes to stripe 1. T1 and T2 both create /a/b, and their parent /a hashes to stripe 2. T4 calls get for /a/b and goes straight to the ConcurrentHashMap without a stripe. A timeline below shows T1 holding stripe 2 and returning true, while T2 waits, then holds stripe 2, finds the path taken, and returns false. T3 holds stripe 1 at the same time as T1 and returns true. T4 reads without waiting." /></a>
  <figcaption>Figure 1. Creates under different parents run at the same time. Two creates of the same path meet at the same stripe, and only the first one wins.</figcaption>
</figure>

Three details are worth saying out loud:

- **Two parents can share a stripe.** There are more parents than locks, so this will happen. The two creates then wait for each other, which costs time but is still correct. More stripes make it rarer.
- **The same path always uses the same stripe**, because it always has the same parent. Two creates of one path can never check at the same moment.
- **Readers skip the stripes.** `ConcurrentHashMap.get` does not lock, and it sees every create that finished before it started.

### Does this version need the stripe lock?

A strong interviewer may ask this. Paths are only added here and never removed. Once a parent exists, it exists forever, so `containsKey(parent)` followed by `putIfAbsent(path, value)` would be correct in Java even without the lock.

The lock is still a good default. The rule "the parent exists at the moment the child is inserted" then holds by design, and not because of a missing feature. The first person who adds `deletePath`, a rename, or a limit on the number of children would otherwise break it without noticing. The lock is also what makes the Python version correct, because it checks and inserts in two steps. If profiling shows that this lock is the bottleneck and the store will stay append-only, you can remove it in Java and explain why that is safe.

## Follow-up: very large data

### Does the time complexity change?

On average, no. A hash map grows its table together with its entries, so the average bucket stays about as full with a hundred million paths as with a hundred. `get` and `createPath` still visit a constant number of buckets. If you count the characters of the path, both are `O(L)` for a path of length `L`, because hashing and comparing a string reads all of it.

You may hear that `get` and `put` "approach `O(log N)`" when the map is large. That mixes up one bucket with the whole table. Since Java 8, `HashMap` and `ConcurrentHashMap` turn a bucket from a linked list into a red-black tree when it grows past 8 entries and the table has at least 64 buckets. A lookup inside that bucket then takes `O(log k)` comparisons, where `k` is the number of entries **in that bucket**, not the total `N`. With a normal hash distribution almost no bucket gets that full. Only if every key landed in the same bucket would `k` equal `N`.

So a precise answer is: "The average stays constant in `N`. One overloaded bucket costs `O(log k)` in Java. What changes with size is the cost of each step."

<figure>
  <a href="/images/coding/thread-safe-hashmap-path-store/scale-costs-en.svg" title="View full size"><img src="/images/coding/thread-safe-hashmap-path-store/scale-costs-en.svg" width="640" height="860" loading="lazy" decoding="async" alt="Top panel: in a normal bucket a lookup visits about one entry, which is O(1). In an overloaded bucket with k entries, Java builds a red-black tree and a lookup takes O(log k) comparisons. The average over the whole table stays O(1) bucket visits, or O(L) with the characters of the path. Bottom panel: five costs that do grow, each with a fix. Resizing moves every entry, so set initialCapacity. Long path keys fill memory, so share prefixes in a trie. Cache misses and garbage collection slow every lookup, so use fewer and smaller objects. A hot directory makes creates wait, so split it, batch writes, and cache reads. Data beyond one machine adds network and disk time, so shard and use a storage engine." /></a>
  <figcaption>Figure 2. The formula stays the same as the store grows. The cost of each step does not.</figcaption>
</figure>

### What gets slower, and what to do about it

**Resizing.** When the table is too full, the map allocates a larger one and moves every entry. The cost is `O(N)` in total but `O(1)` per insert when averaged over many inserts. A plain `HashMap` makes one unlucky `put` do all the work. `ConcurrentHashMap` moves the table in parts, and writers that arrive during the move help with it. Either way, latency jumps while it happens. If you know the approximate size, pass it as `initialCapacity` and most resizes disappear. In `ConcurrentHashMap` this argument means the number of entries to make room for. In the `HashMap` constructor it means the number of buckets, and the map resizes at 75% of that.

**Long path keys.** Every key stores its full path, so `/a/b/c/d` repeats all of `/a/b/c`. In a quick measurement on a 64-bit JDK 23, one million paths of 59 characters used about 170 bytes each, and only 59 of those are the characters. At that rate, 100 million paths need about 17 GB. A trie, covered below, stores each shared prefix once.

**Cache misses and garbage collection.** A small table fits in the CPU cache. A large one does not, and a lookup follows pointers from the table to an entry, then to the string, then to its characters. Each step can be a read from main memory, which takes around 100 nanoseconds instead of a few. The garbage collector also has to visit all these objects while they are alive. Storing fewer and smaller objects helps with both. For very large stores, that can mean encoding names as integer ids or keeping the data outside the Java heap.

**Hot directories.** If thousands of threads create files under `/tmp`, they all need the stripe of `/tmp`. Adding stripes does not help, because one parent always maps to one stripe. These changes do help:

- Split the directory into parts such as `/tmp/00` to `/tmp/ff`, and choose the part by a hash of the file name.
- Make each stripe a read-write lock. Creates share the read lock of the parent and rely on `putIfAbsent`. Only an operation that removes the parent takes the write lock.
- Collect creates for a few milliseconds and apply them as one batch under one lock.
- If the hot traffic is reads, keep a small local cache in each client. A value never changes in this version, so a cached value cannot be out of date.

**More data than one machine can hold.** Now the problem is a distributed system, and hash map lookups are no longer the main cost:

- **Shard the paths** over many machines with consistent hashing, so that adding a machine moves only a small share of the keys. Hashing the full path spreads the load evenly. Hashing the parent path keeps a directory together, which makes listing it cheap but puts a hot directory on one shard. With either choice the parent may live on another shard, so the parent check can need a network call.
- **Persist the data** in a storage engine such as RocksDB, or in a database, so it can be larger than memory and survive a restart.
- **Add a read cache** in front for the paths that are read most.
- **Separate metadata from data.** Paths and attributes go to a metadata service, and large file contents go to a separate storage service.

Each node still does constant work per lookup. The latency a client sees now comes from the network, the disk, and serialization.

### HashMap or trie?

A trie keeps one node per name. The node for `/a/b/c/d` stores only `d`, because its position in the tree already says `/a/b/c`.

<div class="table-scroll" role="region" aria-label="HashMap and trie compared" tabindex="0">

| | HashMap of full paths | Trie of names |
| --- | --- | --- |
| `get` | One hash of the whole path, then about one bucket | One child lookup per level, also `O(L)` |
| Parent check | A second lookup, with a new substring | Already done, because you walk through the parent |
| List or delete a directory | Scans all `N` keys, unless you keep an extra index | Visits only that subtree |
| Memory for keys | The full path for every entry | One name for every entry, plus a child map in each directory |
| Locking | Striped by parent | One lock per directory node |

</div>

Choose the hash map when the main operation is an exact `get` and paths are short. Choose the trie when paths are long and share deep prefixes, or when the store must list, move, or delete directories. The child maps in a trie also cost memory, so with short paths it can use more memory than the hash map.

## Edge cases and special inputs

The prompt leaves several cases open. Say which one you implement, and what the other choice would change.

**Two threads create the same path.** **Case A (default):** they take the same stripe, and `putIfAbsent` stores only the first value. Exactly one call returns `true`. The other returns `false` and changes nothing. **Case B:** if the interviewer wants the last write to win (an upsert), use an atomic `put`. To keep a version number as well, use `compute`, which reads the old version and writes the new one in a single step.

**A parent and its child are created at the same time.** Thread 1 creates `/a` while thread 2 creates `/a/b`. **Case A (default):** if thread 2 checks before `/a` is visible, it returns `false`. If it checks after, it returns `true`. Both results are correct, because each matches one order in which the two calls could have run one after the other. This property is called linearizability. **Case B:** if missing parents should be created automatically, like `mkdir -p`, walk from the top down. For each missing ancestor, take the stripe of its parent, insert it, and release the stripe before moving on. No thread holds two locks, so there is no deadlock. Agree on the value that these new parents get.

**The store later supports `deletePath`.** **Case A (default):** there is no delete, so one stripe per create is enough. Nothing can remove the parent between the check and the insert. **Case B:** deleting `/a` must block creates under `/a`, which use the stripe of `/a`. It must also block other changes to `/a` itself, which use the stripe of its parent. Take both locks in ascending index order, and only once if the two indexes are equal. A fixed order prevents deadlock. Holding the stripe of `/a` prevents an orphan, which is a child inserted just after its parent was deleted. With both locks held, refuse the delete if `/a` still has children, which is easy to check if each directory keeps a child count. Deleting a whole subtree needs the stripe of every directory in it. The simple way is to take all stripes in ascending order.

**The path format is unusual.** Examples are an empty string, `a/b` without the leading delimiter, the root `/` alone, `/a/` with a trailing delimiter, and `/a//b` with an empty name. **Case A (default):** reject all of them. `createPath` returns `false`, and `get` finds nothing. Each value then has exactly one spelling of its key. **Case B:** if the interviewer wants to accept `/a/` as `/a`, normalize the path once at the start of both methods. Do it before computing the hash, or two spellings of one path would use different keys.

**The "not found" marker.** **Case A (default):** return `null` in Java and `None` in Python, because any integer can be a stored value. **Case B:** if values are never negative, return `-1` instead. This is common in interview templates.

**Many keys collide on purpose.** An attacker can choose paths with the same hash code. In Java this is easy, because `String.hashCode` is public and fixed: `"Aa"` and `"BB"` collide. **Case A (default):** rely on the tree buckets, which reduce the worst lookup from `O(k)` to `O(log k)` comparisons. Python has no tree buckets, but its string hashes use a random seed in each process, controlled by `PYTHONHASHSEED`, so collisions are hard to prepare. **Case B:** if the paths come from untrusted users, also limit the path length and the number of paths per user.

**Size during writes.** `size` is exact when no create is running. While creates run, the Java version returns an estimate, which is fine for monitoring. If a limit depends on the exact count, keep a separate atomic counter and reserve a place in it before the insert.

**Invalid constructor arguments.** A capacity or stripe count of zero or less, or an empty delimiter, throws `IllegalArgumentException` in Java and `ValueError` in Python. An empty delimiter would make every position a boundary, and zero stripes would divide by zero.

## Java solution

Save as `ConcurrentPathStore.java` and run `javac ConcurrentPathStore.java && java ConcurrentPathStore` with Java 21 or later. The class has three methods: `createPath`, `get`, and `size`.

```java
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;

public class ConcurrentPathStore {
    private final ConcurrentHashMap<String, Integer> values;
    private final Object[] stripes; // stripes[i] guards creation under every parent that hashes to i
    private final String delimiter;

    public ConcurrentPathStore(int initialCapacity, int stripeCount, String delimiter) {
        if (initialCapacity <= 0) {
            throw new IllegalArgumentException("initialCapacity must be positive");
        }
        if (stripeCount <= 0) {
            throw new IllegalArgumentException("stripeCount must be positive");
        }
        if (delimiter == null || delimiter.isEmpty()) {
            throw new IllegalArgumentException("delimiter must not be empty");
        }
        this.values = new ConcurrentHashMap<>(initialCapacity);
        this.stripes = new Object[stripeCount];
        for (int i = 0; i < stripeCount; i++) {
            stripes[i] = new Object();
        }
        this.delimiter = delimiter;
    }

    // Returns true only if this call created the path.
    public boolean createPath(String path, int value) {
        // --- Validate path format ---
        // One left-to-right scan rejects empty names and remembers the last delimiter.
        if (path == null || !path.startsWith(delimiter)) {
            return false;
        }
        int lastDelimiter = 0;
        int nameStart = delimiter.length();
        int next;
        while ((next = path.indexOf(delimiter, nameStart)) >= 0) {
            if (next == nameStart) {
                return false; // Two delimiters in a row
            }
            lastDelimiter = next;
            nameStart = next + delimiter.length();
        }
        if (nameStart == path.length()) {
            return false; // Root only, or a trailing delimiter
        }

        // --- Resolve parent path and acquire stripe lock ---
        // The parent of a top-level path is the empty string, which stands for the root.
        String parent = path.substring(0, lastDelimiter);
        synchronized (stripes[Math.floorMod(parent.hashCode(), stripes.length)]) {
            // --- Verify parent existence and insert atomically ---
            if (!parent.isEmpty() && !values.containsKey(parent)) {
                return false;
            }
            return values.putIfAbsent(path, value) == null;
        }
    }

    // Returns null when the path is not stored. Takes no stripe lock.
    public Integer get(String path) {
        return path == null ? null : values.get(path); // An invalid path is never stored
    }

    // Exact when no create is running, otherwise an estimate.
    public long size() {
        return values.mappingCount();
    }

    public static void main(String[] args) throws Exception {
        Function<Integer, String> show = value -> value == null ? "not found" : value.toString();

        // Test 1: Basic sequential calls: a top-level path, a nested child, a missing parent,
        // and a duplicate that must not overwrite the first value.
        ConcurrentPathStore basic = new ConcurrentPathStore(16, 4, "/");
        System.out.println("Test 1: create /a = 1: " + basic.createPath("/a", 1));
        System.out.println("Test 1: create /a/b = 2: " + basic.createPath("/a/b", 2));
        System.out.println("Test 1: create /x/y = 3: " + basic.createPath("/x/y", 3));
        System.out.println("Test 1: create /a = 9: " + basic.createPath("/a", 9));
        for (String path : List.of("/a", "/a/b", "/x/y")) {
            System.out.println("Test 1: get " + path + ": " + show.apply(basic.get(path)));
        }
        System.out.println("Test 1: size=" + basic.size());

        // Test 2: Invalid paths: empty, no leading delimiter, root only, trailing delimiter,
        // and consecutive delimiters. Each one is rejected and nothing is stored.
        for (String path : List.of("", "a/b", "/", "/a/", "/a//b")) {
            System.out.println("Test 2: create \"" + path + "\": " + basic.createPath(path, 7)
                    + ", get: " + show.apply(basic.get(path)));
        }
        System.out.println("Test 2: size=" + basic.size());

        // Test 3: Custom constructor arguments: small capacities, an odd stripe count, one single
        // stripe, and delimiters of one and two characters.
        ConcurrentPathStore dotted = new ConcurrentPathStore(5, 3, ".");
        System.out.println("Test 3: create .com = 10: " + dotted.createPath(".com", 10));
        System.out.println("Test 3: create .com.shop = 20: " + dotted.createPath(".com.shop", 20));
        System.out.println("Test 3: create .com..shop = 30: " + dotted.createPath(".com..shop", 30));
        System.out.println("Test 3: create /com = 40: " + dotted.createPath("/com", 40));
        System.out.println("Test 3: get .com.shop: " + show.apply(dotted.get(".com.shop")));
        ConcurrentPathStore doubleColon = new ConcurrentPathStore(1, 1, "::");
        System.out.println("Test 3: create ::std = 50: " + doubleColon.createPath("::std", 50));
        System.out.println("Test 3: create ::std::map = 60: " + doubleColon.createPath("::std::map", 60));
        System.out.println("Test 3: size=" + dotted.size() + " and " + doubleColon.size());

        // Test 4: 8 threads create the same path at the same moment, in 1000 separate rounds.
        // Each round must have exactly one winner, and get must return the winner's value.
        int racers = 8;
        int rounds = 1000;
        int oneWinner = 0;
        int winnerValueKept = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(racers)) {
            for (int round = 0; round < rounds; round++) {
                ConcurrentPathStore shared = new ConcurrentPathStore(16, 4, "/");
                shared.createPath("/shared", -1);
                AtomicInteger ready = new AtomicInteger();
                List<Callable<Boolean>> race = new ArrayList<>();
                for (int id = 0; id < racers; id++) {
                    int threadId = id;
                    race.add(() -> {
                        ready.incrementAndGet();
                        while (ready.get() < racers) {
                            Thread.yield(); // Spinning starts the threads closer together than a latch
                        }
                        return shared.createPath("/shared/item", threadId);
                    });
                }
                List<Future<Boolean>> results = pool.invokeAll(race);
                List<Integer> winners = new ArrayList<>();
                for (int id = 0; id < racers; id++) {
                    if (results.get(id).get()) {
                        winners.add(id);
                    }
                }
                oneWinner += winners.size() == 1 ? 1 : 0;
                winnerValueKept += winners.contains(shared.get("/shared/item")) ? 1 : 0;
            }
        }
        System.out.println("Test 4: rounds=" + rounds + " oneWinner=" + oneWinner
                + " winnerValueKept=" + winnerValueKept);

        // Test 5: 8 threads each create their own directory and 250 files inside it.
        // Different parents do not conflict, so every call must succeed.
        int directories = 8;
        int filesPerDirectory = 250;
        ConcurrentPathStore separate = new ConcurrentPathStore(4096, 16, "/");
        List<Callable<Integer>> owners = new ArrayList<>();
        for (int id = 0; id < directories; id++) {
            String directory = "/dir" + id;
            owners.add(() -> {
                int created = separate.createPath(directory, 0) ? 1 : 0;
                for (int file = 0; file < filesPerDirectory; file++) {
                    created += separate.createPath(directory + "/file" + file, file) ? 1 : 0;
                }
                return created;
            });
        }
        int createdByOwners = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(directories)) {
            for (Future<Integer> result : pool.invokeAll(owners)) {
                createdByOwners += result.get();
            }
        }
        System.out.println("Test 5: created=" + createdByOwners + " size=" + separate.size());

        // Test 6: Bulk load into a pre-sized store. 8 workers share 20000 files spread over
        // 100 directories, so many workers write into the same directory. Check every value.
        int workers = 8;
        int bulkDirectories = 100;
        int bulkFiles = 20000;
        ConcurrentPathStore bulk = new ConcurrentPathStore(bulkDirectories + bulkFiles, 64, "/");
        for (int directory = 0; directory < bulkDirectories; directory++) {
            bulk.createPath("/bulk" + directory, directory);
        }
        List<Callable<Integer>> loaders = new ArrayList<>();
        for (int id = 0; id < workers; id++) {
            int firstFile = id;
            loaders.add(() -> {
                int created = 0;
                for (int file = firstFile; file < bulkFiles; file += workers) {
                    created += bulk.createPath("/bulk" + file % bulkDirectories + "/file" + file, file) ? 1 : 0;
                }
                return created;
            });
        }
        int loaded = 0;
        try (ExecutorService pool = Executors.newFixedThreadPool(workers)) {
            for (Future<Integer> result : pool.invokeAll(loaders)) {
                loaded += result.get();
            }
        }
        int correct = 0;
        for (int file = 0; file < bulkFiles; file++) {
            Integer stored = bulk.get("/bulk" + file % bulkDirectories + "/file" + file);
            correct += stored != null && stored == file ? 1 : 0;
        }
        System.out.println("Test 6: created=" + loaded + " size=" + bulk.size() + " correctValues=" + correct);
        for (String path : List.of("/bulk0/file0", "/bulk99/file19999", "/bulk0/file20000")) {
            System.out.println("Test 6: get " + path + ": " + show.apply(bulk.get(path)));
        }

        // Test 7: Invalid constructor arguments: zero capacity, zero stripes, empty delimiter.
        List<Callable<ConcurrentPathStore>> invalid = List.of(
                () -> new ConcurrentPathStore(0, 4, "/"),
                () -> new ConcurrentPathStore(16, 0, "/"),
                () -> new ConcurrentPathStore(16, 4, ""));
        for (Callable<ConcurrentPathStore> constructor : invalid) {
            try {
                constructor.call();
            } catch (IllegalArgumentException error) {
                System.out.println("Test 7: " + error.getMessage());
            }
        }
    }
}
```

`Math.floorMod` matters here. `hashCode` can be negative, and the `%` operator would then give a negative index. `size` calls `mappingCount`, which returns a `long`, because an `int` is too small for more than about two billion entries.

## Python solution

Save as `path_store.py` and run `python3 path_store.py` with Python 3.9 or later. It has the same structure, the same tests, and the same output format.

```python
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Optional


class ConcurrentPathStore:
    def __init__(self, initial_capacity: int, stripe_count: int, delimiter: str) -> None:
        if initial_capacity <= 0:
            raise ValueError("initialCapacity must be positive")
        if stripe_count <= 0:
            raise ValueError("stripeCount must be positive")
        if not delimiter:
            raise ValueError("delimiter must not be empty")
        # A Python dict cannot reserve space, so initial_capacity is only validated here.
        # The parameter keeps the constructor the same as the Java version.
        self._values: dict[str, int] = {}
        # stripes[i] guards creation under every parent that hashes to i.
        self._stripes = [threading.Lock() for _ in range(stripe_count)]
        self._delimiter = delimiter

    # Returns True only if this call created the path.
    def create_path(self, path: Optional[str], value: int) -> bool:
        # --- Validate path format ---
        # One left-to-right scan rejects empty names and remembers the last delimiter.
        if path is None or not path.startswith(self._delimiter):
            return False
        last_delimiter = 0
        name_start = len(self._delimiter)
        while (next_delimiter := path.find(self._delimiter, name_start)) >= 0:
            if next_delimiter == name_start:
                return False  # Two delimiters in a row
            last_delimiter = next_delimiter
            name_start = next_delimiter + len(self._delimiter)
        if name_start == len(path):
            return False  # Root only, or a trailing delimiter

        # --- Resolve parent path and acquire stripe lock ---
        # The parent of a top-level path is the empty string, which stands for the root.
        parent = path[:last_delimiter]
        with self._stripes[hash(parent) % len(self._stripes)]:
            # --- Verify parent existence and insert atomically ---
            if parent and parent not in self._values:
                return False
            # Every create of this path takes this same lock, so check-then-set is safe here.
            if path in self._values:
                return False
            self._values[path] = value
            return True

    # Returns None when the path is not stored. Takes no stripe lock.
    def get(self, path: Optional[str]) -> Optional[int]:
        return self._values.get(path)  # An invalid path is never stored

    def size(self) -> int:
        return len(self._values)


if __name__ == "__main__":
    # Print results in the same form as the Java version.
    def show(result: Optional[int]) -> str:
        if isinstance(result, bool):
            return str(result).lower()
        return "not found" if result is None else str(result)

    # Test 1: Basic sequential calls: a top-level path, a nested child, a missing parent,
    # and a duplicate that must not overwrite the first value.
    basic = ConcurrentPathStore(16, 4, "/")
    print("Test 1: create /a = 1:", show(basic.create_path("/a", 1)))
    print("Test 1: create /a/b = 2:", show(basic.create_path("/a/b", 2)))
    print("Test 1: create /x/y = 3:", show(basic.create_path("/x/y", 3)))
    print("Test 1: create /a = 9:", show(basic.create_path("/a", 9)))
    for path in ["/a", "/a/b", "/x/y"]:
        print(f"Test 1: get {path}: {show(basic.get(path))}")
    print(f"Test 1: size={basic.size()}")

    # Test 2: Invalid paths: empty, no leading delimiter, root only, trailing delimiter,
    # and consecutive delimiters. Each one is rejected and nothing is stored.
    for path in ["", "a/b", "/", "/a/", "/a//b"]:
        print(f'Test 2: create "{path}": {show(basic.create_path(path, 7))}, get: {show(basic.get(path))}')
    print(f"Test 2: size={basic.size()}")

    # Test 3: Custom constructor arguments: small capacities, an odd stripe count, one single
    # stripe, and delimiters of one and two characters.
    dotted = ConcurrentPathStore(5, 3, ".")
    print("Test 3: create .com = 10:", show(dotted.create_path(".com", 10)))
    print("Test 3: create .com.shop = 20:", show(dotted.create_path(".com.shop", 20)))
    print("Test 3: create .com..shop = 30:", show(dotted.create_path(".com..shop", 30)))
    print("Test 3: create /com = 40:", show(dotted.create_path("/com", 40)))
    print("Test 3: get .com.shop:", show(dotted.get(".com.shop")))
    double_colon = ConcurrentPathStore(1, 1, "::")
    print("Test 3: create ::std = 50:", show(double_colon.create_path("::std", 50)))
    print("Test 3: create ::std::map = 60:", show(double_colon.create_path("::std::map", 60)))
    print(f"Test 3: size={dotted.size()} and {double_colon.size()}")

    # Test 4: 8 threads create the same path at the same moment, in 1000 separate rounds.
    # Each round must have exactly one winner, and get must return the winner's value.
    racers = 8
    rounds = 1000
    one_winner = 0
    winner_value_kept = 0
    with ThreadPoolExecutor(max_workers=racers) as pool:
        for _ in range(rounds):
            shared = ConcurrentPathStore(16, 4, "/")
            shared.create_path("/shared", -1)
            start = threading.Barrier(racers)

            def race(thread_id: int) -> bool:
                start.wait()
                return shared.create_path("/shared/item", thread_id)

            results = list(pool.map(race, range(racers)))
            winners = [thread_id for thread_id in range(racers) if results[thread_id]]
            one_winner += len(winners) == 1
            winner_value_kept += shared.get("/shared/item") in winners
    print(f"Test 4: rounds={rounds} oneWinner={one_winner} winnerValueKept={winner_value_kept}")

    # Test 5: 8 threads each create their own directory and 250 files inside it.
    # Different parents do not conflict, so every call must succeed.
    directories = 8
    files_per_directory = 250
    separate = ConcurrentPathStore(4096, 16, "/")

    def fill_directory(owner: int) -> int:
        directory = f"/dir{owner}"
        created = int(separate.create_path(directory, 0))
        for file in range(files_per_directory):
            created += separate.create_path(f"{directory}/file{file}", file)
        return created

    with ThreadPoolExecutor(max_workers=directories) as pool:
        created_by_owners = sum(pool.map(fill_directory, range(directories)))
    print(f"Test 5: created={created_by_owners} size={separate.size()}")

    # Test 6: Bulk load into a pre-sized store. 8 workers share 20000 files spread over
    # 100 directories, so many workers write into the same directory. Check every value.
    workers = 8
    bulk_directories = 100
    bulk_files = 20000
    bulk = ConcurrentPathStore(bulk_directories + bulk_files, 64, "/")
    for directory_id in range(bulk_directories):
        bulk.create_path(f"/bulk{directory_id}", directory_id)

    def load_files(first_file: int) -> int:
        return sum(bulk.create_path(f"/bulk{file % bulk_directories}/file{file}", file)
                   for file in range(first_file, bulk_files, workers))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        loaded = sum(pool.map(load_files, range(workers)))
    correct = sum(bulk.get(f"/bulk{file % bulk_directories}/file{file}") == file for file in range(bulk_files))
    print(f"Test 6: created={loaded} size={bulk.size()} correctValues={correct}")
    for path in ["/bulk0/file0", "/bulk99/file19999", "/bulk0/file20000"]:
        print(f"Test 6: get {path}: {show(bulk.get(path))}")

    # Test 7: Invalid constructor arguments: zero capacity, zero stripes, empty delimiter.
    for arguments in [(0, 4, "/"), (16, 0, "/"), (16, 4, "")]:
        try:
            ConcurrentPathStore(*arguments)
        except ValueError as error:
            print("Test 7:", error)
```

Two things differ from Java. A Python `dict` has no way to reserve space, so `initial_capacity` is checked but has no other effect. And `dict` has no direct match for `putIfAbsent`, so the check and the insert are two steps, and the stripe lock makes them one unit. Do not rely on the global interpreter lock (GIL) for this. It protects each single `dict` operation, but a thread can lose the GIL between two of them. The GIL also means that Python threads do not run this code in parallel, so striping makes the Python version correct but not faster.

## Verify the output

Both programs were compiled and run, and they print identical output:

```text
Test 1: create /a = 1: true
Test 1: create /a/b = 2: true
Test 1: create /x/y = 3: false
Test 1: create /a = 9: false
Test 1: get /a: 1
Test 1: get /a/b: 2
Test 1: get /x/y: not found
Test 1: size=2
Test 2: create "": false, get: not found
Test 2: create "a/b": false, get: not found
Test 2: create "/": false, get: not found
Test 2: create "/a/": false, get: not found
Test 2: create "/a//b": false, get: not found
Test 2: size=2
Test 3: create .com = 10: true
Test 3: create .com.shop = 20: true
Test 3: create .com..shop = 30: false
Test 3: create /com = 40: false
Test 3: get .com.shop: 20
Test 3: create ::std = 50: true
Test 3: create ::std::map = 60: true
Test 3: size=2 and 2
Test 4: rounds=1000 oneWinner=1000 winnerValueKept=1000
Test 5: created=2008 size=2008
Test 6: created=20000 size=20100 correctValues=20000
Test 6: get /bulk0/file0: 0
Test 6: get /bulk99/file19999: 19999
Test 6: get /bulk0/file20000: not found
Test 7: initialCapacity must be positive
Test 7: stripeCount must be positive
Test 7: delimiter must not be empty
```

- Test 1 follows the example from the problem statement. The duplicate create of `/a` returns `false`, and the value stays 1.
- Test 2 covers the five invalid formats. The size is still 2 afterwards.
- Test 3 changes all three constructor arguments. With `.` as the delimiter, `/com` is invalid.
- Test 4 is the race on one path. All 1000 rounds have exactly one winner, and `get` returns that winner's value.
- Test 5 has 8 threads working in 8 directories. All `8 * 251 = 2008` creates succeed.
- Test 6 loads 20,000 files into a store that was sized for them. With the 100 directories, the final size is 20,100, and every value is correct.
- Test 7 covers the invalid constructor arguments.

It is worth checking that Test 4 can fail. With the locked block in Java replaced by the `containsKey` and `put` version from above, about 500 to 700 of the 1000 rounds had more than one winner on a 14-core laptop. The same change in Python still passed, because the GIL makes that race very rare. A passing concurrency test is a good sign, but the proof is the reasoning about the lock.

## Time and space complexity

Define four variables:

- `N` is the number of stored paths.
- `L` is the length of a path in characters.
- `S` is the number of lock stripes, `stripeCount`.
- `k` is the number of keys that share one bucket.

**Time.** These are average costs, and they do not include time spent waiting for a lock. The delimiter is treated as a short string of constant length.

- `get` is `O(L)`. Hashing the path reads `L` characters, and comparing it with the stored key reads up to `L` more. The number of buckets visited is `O(1)`. In an overloaded bucket, Java needs `O(log k)` comparisons. This applies to that bucket only and does not turn the average into `O(log N)`.
- `createPath` is `O(L)`. The validation scan, the parent substring, the hash that picks the stripe, the parent lookup, and `putIfAbsent` each read at most `L` characters. An insert that triggers a resize costs more, but the cost is `O(1)` per insert when averaged over all inserts.
- `size` does not depend on `N`. Python reads one number. Java adds up a small set of counters.

**Space.** The store uses `O(N * L + S)`, where `L` is now the average path length. That is `N` full paths with their values, plus `S` locks. Creating a path also needs `O(L)` temporary space for the parent string.

A trie would store one node per path, because every parent must exist as a path of its own. Each node holds only its last name. If the average name has `M` characters, the names take `O(N * M)` instead of `O(N * L)`. For paths that are ten levels deep, `L` is about ten times `M`, so the saving is large. For paths with one or two levels, the extra child maps can cost more than the shared prefixes save.
