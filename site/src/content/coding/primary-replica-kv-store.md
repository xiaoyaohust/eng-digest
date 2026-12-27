---
title: "Primary-Replica KV Store"
description: "Build one KV node class that runs as a primary or a replica, with versioned records, tombstones, a replication log, configurable acks, and compare-and-set writes in Java and Python."
date: 2026-12-27
difficulty: medium
patterns: [replication-log, versioning, optimistic-concurrency-control]
languages: [java, python]
tags: [key-value-store, replication, concurrency, distributed-systems, interview]
draft: false
socialImage:
  src: "/social/primary-replica-kv-store.png"
  alt: "Primary-Replica KV Store. A primary sends version 7 to three replicas. Two have acknowledged it and one is still at version 5."
  width: 1200
  height: 630
---

A key-value store on one machine is a hash map. The interview starts when a second machine holds a copy of that map. Now a write can reach one copy and miss the other, two messages can arrive in the wrong order, and a deleted key can come back. This guide builds one small class that handles these cases, and then uses it to answer the three usual follow-up questions: hot keys, synchronization, and concurrency.

## Problem statement

Design a key-value store whose node can run in either of two roles, `PRIMARY` or `REPLICA`. The same code runs in both roles.

- The **primary** accepts reads and writes, and sends every change to its replicas.
- A **replica** accepts reads, and changes its data only when the primary tells it to.

Every node supports three operations:

1. `get(key)` returns the value of a key.
2. `put(key, value)` creates or replaces the value.
3. `delete(key)` removes the key.

While you write the code, the interviewer asks three questions about it:

1. **Hot keys.** What happens when one key receives most of the reads, or most of the writes?
2. **Synchronization.** How do the primary and the replicas stay in sync?
3. **Concurrency.** Is a node safe when many threads call it, and what happens when two clients write the same key at the same time?

State the scope before coding: one shard, one primary, any number of replicas, and data in memory. Sharding, disk storage, and electing a new primary are separate topics. This guide mentions them only where they affect the design.

## API contract

<div class="table-scroll" role="region" aria-label="Operations by role" tabindex="0">

| Call | On the primary | On a replica |
| --- | --- | --- |
| `get(key)` | Returns the newest value and its version. | Returns the local copy, which may be old. |
| `put(key, value, expectedVersion)` | Writes, replicates, and returns a result. | Throws an error. |
| `delete(key, expectedVersion)` | Same as `put`, but writes a tombstone. | Throws an error. |
| `applyReplication(entries)` | Throws an error. | Applies changes sent by the primary. |

</div>

`get` returns the version together with the value, because a client needs it for a conditional write. A key with no live value reads as `not found` with version 0.

`expectedVersion` is optional. Without it, the write always goes through. With it, the write succeeds only if the key is still at that version. Passing 0 means "only if the key has no live value", which gives you create-if-absent.

A write returns one of three statuses:

- `OK`: the primary stored the write and enough replicas confirmed it.
- `UNDER_REPLICATED`: the primary stored the write, but too few replicas confirmed it.
- `VERSION_CONFLICT`: nothing was written. The result carries the current version.

## Solving it with fixed numbers

Suppose the interviewer fixes the setup: one primary and exactly two replicas, `replicaA` and `replicaB`. You could write the two replicas as two fields, and the sync policy as one boolean:

- **`sync = false`.** Update the local map, send the change to both replicas in the background, and return at once.
- **`sync = true`.** Update the local map, send the change to both replicas, and return after both confirm.

A majority is also easy with three nodes. Two of the three must hold the write. The primary is already one of them, so it waits for one replica and does not wait for the other.

Say this first in an interview, because it shows the whole idea in a minute. Its limits are also easy to see. A third replica needs a new field and new code. The boolean can say "none" or "all", but it cannot say "a majority". And neither version says what to do when a replica was offline and missed a change.

## From fixed numbers to a general solution

No replica count or ack threshold belongs in the class. Each one becomes an argument:

<div class="table-scroll" role="region" aria-label="Fixed numbers and their parameters" tabindex="0">

| In the fixed version | In the general version |
| --- | --- |
| Separate primary and replica programs | `role`, a constructor argument |
| Fields `replicaA` and `replicaB` | `replicas`, a list of any length |
| Boolean `sync` | `requiredAcks`, from 0 to the length of `replicas` |
| Threads for exactly two sends | `executor`, supplied by the caller |
| "Always overwrite" | `expectedVersion`, an optional argument of each write |

</div>

With `R` replicas, one number covers all three replication modes:

<div class="table-scroll" role="region" aria-label="Replication modes" tabindex="0">

| Mode | `requiredAcks` | With `R = 3` |
| --- | --- | --- |
| Async | `0` | `0` |
| Majority quorum | `floor((R + 1) / 2)` | `2` |
| Full sync | `R` | `3` |

</div>

The quorum formula counts all `R + 1` nodes. A majority of them is `floor((R + 1) / 2) + 1` copies, and the primary already has one. For three replicas there are four nodes, a majority is three copies, and the primary waits for two acks. For two replicas a majority is two copies, so it waits for only one ack. Forgetting to count the primary is a common mistake here.

Numbers such as 3 replicas and 2 acks appear only in `main`, where the tests create the objects.

## Core design

### A version for every write

The primary keeps one counter, `lastVersion`. Each write takes the next number, so versions follow the order in which the primary accepted the writes. Databases often call this number a log sequence number, or LSN.

Each key maps to a `ValueRecord` with three fields: `value`, `version`, and `deleted`. The version answers the most important question on a replica: is this incoming change newer than what I already have? Clock time cannot answer it safely, because two clocks can disagree and two writes can share a millisecond.

### A tombstone for every delete

If `delete` simply removed the key from the map, the replica would also forget the version. Suppose version 3 is a `put` and version 4 is a `delete` of the same key, and the network delivers version 4 first. The replica removes the key. Then version 3 arrives, the replica sees no record to compare with, and stores the value. The deleted key is back.

So `delete` writes a record with `deleted = true` and its own version. This record is called a **tombstone**. When version 3 arrives late, 3 is less than 4, and the replica ignores it. Readers see a tombstone as `not found`.

A delete is therefore a write like any other, and `delete` is one line that calls `put` with a null value.

### A log of every change

The primary also stores each write as a `LogEntry` under its version number. The entry goes into the log before the map changes. This is the order of a write-ahead log (WAL). In this in-memory version the log is used for replication. On disk, the same log would also rebuild the map after a crash.

The log solves the offline replica. The replica reports the last version it has, and the primary sends the entries after it.

### A replica must track gaps

Here is a bug that is easy to miss. A replica is offline and misses versions 1 and 2. It comes back and receives version 3. If it now reports "my last version is 3", the primary will never send 1 and 2, and the replica stays wrong forever.

So on a replica, `lastVersion` has a strict meaning: **every version up to this number has arrived**. After receiving only version 3, it is still 0. The replica stores version 3 right away, but `lastVersion` moves only when the next number in order is present. When 1 and 2 arrive, it jumps to 3.

### How one write moves through the system

<figure>
  <a href="/images/coding/primary-replica-kv-store/replication-flow-en.svg" title="View full size"><img src="/images/coding/primary-replica-kv-store/replication-flow-en.svg" width="640" height="850" loading="lazy" decoding="async" alt="A client sends put and delete to the primary. Inside the primary, three steps run in order: check expectedVersion under the key's lock, append the entry to the log as version 7, and store the record in the map. The primary then sends version 7 to three replicas. Replica 1 and replica 2 acknowledge it. Replica 3 is offline at version 5 and later catches up from the log with versions 6 and 7. A table shows when the client gets its reply: with requiredAcks 0 right after the local write, with 2 after two acks, and with 3 only after replica 3 fails, which makes the result UNDER_REPLICATED. At the bottom, reads that need the newest value go to the primary, and hot reads that accept old data spread over the replicas." /></a>
  <figcaption>Figure 1. The write path and the read path with three replicas. Only <code>requiredAcks</code> decides how long the client waits.</figcaption>
</figure>

A `put` on the primary has five steps:

1. Check the role and the key.
2. Take exclusive access to this key. If `expectedVersion` was given and does not match, stop here.
3. Take the next version, append the entry to the log, and store the record in the map.
4. Release the key and send the entry to every replica in parallel.
5. Wait until `requiredAcks` replicas have confirmed, or until all have answered. Then return.

Step 4 happens after the key is released. A slow network must not block the next write to the same key. The price is that two entries can reach a replica in the wrong order, and the version check already handles that.

## Follow-up: keeping primary and replicas in sync

**When does the client get its answer?** This is the main choice:

<div class="table-scroll" role="region" aria-label="Comparison of replication modes" tabindex="0">

| Mode | Write latency | If the primary is lost right after `OK` | If one replica is down |
| --- | --- | --- | --- |
| Async | Local work only | The write may be lost. | Writes still return `OK`. |
| Quorum | The slowest ack it needs | At least `requiredAcks` replicas have the write. | Writes return `OK` if enough others answer. |
| Full sync | The slowest replica | Every replica has the write. | No write can return `OK`. |

</div>

**How does a replica stay correct?** `applyReplication` follows two rules for each entry. An entry that has already arrived is skipped, so a retry is harmless. That property is called idempotence. A new entry goes into the log, but it changes the map only when its version is greater than the version stored for that key. With these two rules, replicas that receive the same set of entries end with the same map, in whatever order the entries arrive.

<figure>
  <a href="/images/coding/primary-replica-kv-store/version-check-en.svg" title="View full size"><img src="/images/coding/primary-replica-kv-store/version-check-en.svg" width="640" height="830" loading="lazy" decoding="async" alt="Top panel: a replica receives entries for key k in the order v2, v1, v4, v3. After v2, a put of new, the key is new at v2 and lastVersion is 0 because v1 is missing. v1, a put of old, is older than v2, so the map does not change and lastVersion becomes 2. v4, a delete, leaves a tombstone at v4 and lastVersion stays 2. v3, a put of late, is older than the tombstone, so the key stays deleted and lastVersion becomes 4. Bottom panel: clients A and B both read stock equals 10 at v5. A writes 9 expecting v5 and succeeds with v6. B writes 9 expecting v5 and gets VERSION_CONFLICT with current v6. B reads 9 at v6, writes 8 expecting v6, and succeeds with v7." /></a>
  <figcaption>Figure 2. The same version number protects a replica from late messages and protects two clients from overwriting each other.</figcaption>
</figure>

**How does a lagging replica catch up?** It takes its own `lastVersion`, asks the primary for `entriesAfter(lastVersion)`, and passes the list to `applyReplication`. Live updates, retries, and catch-up all use that one method, so there is only one set of rules to get right. In production the replica would do this when it reconnects, and also on a timer.

**What would production change?** This code starts one task per write and replica. That is short and easy to test, but tasks pile up when a replica is slow. A production system runs one long-lived sender per replica. The sender reads the log in order and sends many entries in one batch. A slow replica then only has an older position in the log.

**What about a new primary?** This class does not elect one. Automatic failover needs two more guarantees: the old primary must be unable to keep writing, and the new one must hold every write that returned `OK`. Consensus protocols such as Raft provide both. Name the problem and offer to go deeper, but do not try to invent a protocol at the whiteboard.

## Follow-up: concurrency

There are two different questions here, and it helps to separate them.

**Is one node thread-safe?** A concurrent map keeps its own structure safe. It does not make "read the version, compare it, then write" one step. Two threads could both read version 5, both pass the check, and both write. The whole sequence must be atomic for that key.

- In Java, `ConcurrentHashMap.compute` runs the whole function while it holds the entry for that key. Updates to other keys rarely wait. They wait only if they fall into the same hash bin.
- In Python, the class keeps one lock per key. A short registry lock protects the creation of those locks, and a short log lock assigns versions.

The version number is assigned inside the exclusive section, and only after the check passes. This matters for two reasons. For one key, the order of versions is the same as the order of writes. And a rejected write uses no version, so it leaves no gap in the log for replicas to wait on.

**What should happen when two clients write the same key?** Both writes are valid, so this is a choice about meaning:

- **Last write wins (LWW).** Leave out `expectedVersion`. The write with the higher version stays. This is fine when a write does not depend on the old value, such as saving a user's latest status.
- **Optimistic concurrency control (OCC).** Read the value and its version, compute the new value, and send it with `expectedVersion`. If someone else wrote in between, the call returns `VERSION_CONFLICT`. The client reads again and retries. This operation is also called compare-and-set (CAS). Use it when the new value depends on the old one, such as reducing a stock count.

With LWW, two clients that both read a stock of 10 and both write 9 have sold two items and counted one. With CAS, the second client is told to try again.

## Follow-up: hot keys

Ask first whether the key is hot for reads or for writes. The answers have little in common.

**Hot reads.** The data can be copied, so add places to read from:

- **Read from replicas.** If one node serves 30,000 reads per second and a key receives 90,000, spreading the reads over three replicas is just enough. The same change removes that load from the primary.
- **Cache the key in the client or in a proxy.** A cache time of even one second turns thousands of reads into one read per second per client. When the cached copy expires, let only one request refresh it, so the others do not all hit the store at once.
- **Add replicas for the shard that holds the hot key.** Other shards stay as they are.

The cost is always the same: a replica or a cache can return an old value. Decide with the interviewer how old is acceptable.

**Hot writes.** Replicas do not help, because every write must go through the primary and then through every replica as well. More replicas mean more work per write. The useful options reduce or split the writes:

- **Process one key in order.** The per-key lock already does this. A queue with one worker per key gives the same order, and it avoids having many threads wait on one lock.
- **Limit the rate.** Put a bound on the waiting requests for each key, and reject the rest quickly with a "try later" error. One hot key then cannot take down the whole node.
- **Merge writes.** Collect the plain writes for one key over a few milliseconds and store only the last one. This works when nobody needs the values in between. CAS writes cannot be merged this way, because each one depends on the exact version before it.
- **Split the key.** A counter can become `likes#0` to `likes#15`. Each increment picks one part, and a read adds all of them. If the parts live on different shards, the writes spread over different primaries. This works only for operations such as addition, where order does not matter. It does not work for a value like a user's address.

## Edge cases and special inputs

The prompt leaves several cases open. Say which one you implement, and what the other choice would change.

**A client writes to a replica.** **Case A (default):** throw an error and leave the data unchanged. The client or a routing layer sends the write to the primary. The replica stays simple, and a wrong routing table is noticed early. **Case B:** the replica forwards the write to the primary and returns its answer. Clients become simpler, but every such write takes an extra network step, and the replica must know where the primary is.

**An old put arrives after a delete.** **Case A (default):** keep the tombstone, and apply an entry only when its version is greater than the stored one. **Case B:** also clean up tombstones, because they use memory. A tombstone at version `v` can be removed once every replica's `lastVersion` is at least `v`. Late retries stay harmless after that, because `applyReplication` skips every version up to `lastVersion`.

**Too few replicas answer.** **Case A (default):** return `UNDER_REPLICATED` with the number of acks. The write stays on the primary and in its log, so the replicas get it when they catch up. This status does not mean that the write failed. A client that retries a CAS write will get `VERSION_CONFLICT`, because its first attempt already changed the version. It should compare the conflict's current version with the version in the first result. **Case B:** hide the write from readers until enough replicas confirm it, or undo it with a two-phase protocol. Another option is hinted handoff, where a healthy node keeps the entry for the one that is down.

**A replica never answers.** The code waits for each send to return or to throw. The object behind `ReplicaLink` must therefore set a network timeout and throw when it expires. Without one, a single silent replica could block a full-sync write forever.

**Two clients write the same key.** **Case A (default):** without `expectedVersion`, the higher version wins. With it, a stale write is rejected. **Case B:** the client takes a distributed lock on the key before it reads. That avoids retries when conflicts are frequent. It also adds a lock service, and a plan for clients that crash while they hold the lock.

**A client reads its own write from a replica.** **Case A (default):** a read that must be current goes to the primary. A read that can be slightly old goes to a replica. **Case B:** the client sends the version from its last write as `minVersion`. A replica answers only when its `lastVersion` has reached that number. Otherwise it waits briefly or passes the read to the primary. The strict meaning of `lastVersion` makes this safe, because no earlier write can be missing.

**The log grows without limit.** **Case A (default):** keep every entry, so any replica can catch up from any point. **Case B:** remove the entries that every replica has received. A new replica, or one that was offline too long, then needs a snapshot of the map first, followed by the entries after the snapshot's version. The primary must detect this case. Returning an empty list would look like "nothing to send".

**Deleting a missing key.** The code writes a tombstone and returns `OK`, so calling `delete` twice is safe. You could also return `NOT_FOUND` and write nothing, which saves space.

**A null value.** In this code, `put` with a null value is the same as `delete`. Kafka uses the same convention in compacted topics. If a null is more likely to be a client bug, reject it in the public `put` and move the shared logic into a private method.

**Invalid arguments.** The constructor rejects a negative `requiredAcks`, and a value greater than the number of replicas, which could never be reached. It also rejects a replica that has replicas of its own. `get`, `put`, and `delete` reject a null or empty key.

## Java solution

Save as `KVNode.java` and run `javac KVNode.java && java KVNode` with Java 21 or later. The class has four main methods: `get`, `put`, `delete`, and `applyReplication`. `lastVersion` and `entriesAfter` only read state. The records and the small interface carry data between them.

```java
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

public class KVNode {
    enum Role { PRIMARY, REPLICA }

    enum Status { OK, UNDER_REPLICATED, VERSION_CONFLICT }

    // The newest state of one key. A deleted key keeps its version as a tombstone.
    record ValueRecord(String value, long version, boolean deleted) {
        // What a reader sees when a key has no live value. No write is ever given version 0.
        static final ValueRecord ABSENT = new ValueRecord(null, 0, true);

        static ValueRecord visible(ValueRecord stored) {
            return stored == null || stored.deleted() ? ABSENT : stored;
        }

        @Override
        public String toString() {
            return deleted ? "not found" : value + "@v" + version;
        }
    }

    // One write in the replication log. The version is also its position in the log.
    record LogEntry(long version, String key, String value, boolean deleted) {}

    // For VERSION_CONFLICT, version is the current one. Otherwise it is the version just written.
    record WriteResult(Status status, long version, int ackCount) {
        @Override
        public String toString() {
            return status + (status == Status.VERSION_CONFLICT
                    ? " current=v" + version : " v" + version + " acks=" + ackCount);
        }
    }

    // The network path to one replica. Returning normally is the acknowledgment.
    interface ReplicaLink {
        void send(List<LogEntry> entries) throws IOException;
    }

    private final Role role;
    private final List<ReplicaLink> replicas;
    private final int requiredAcks;
    private final Executor executor; // Runs the sends. A node without replicas may pass null.
    private final ConcurrentMap<String, ValueRecord> store = new ConcurrentHashMap<>();
    private final ConcurrentMap<Long, LogEntry> log = new ConcurrentHashMap<>();
    // On a PRIMARY: the newest version assigned. On a REPLICA: every version up to here has arrived.
    private final AtomicLong lastVersion = new AtomicLong();

    public KVNode(Role role, List<ReplicaLink> replicas, int requiredAcks, Executor executor) {
        if (role == Role.REPLICA && !replicas.isEmpty()) {
            throw new IllegalArgumentException("a REPLICA cannot have replicas of its own");
        }
        if (requiredAcks < 0 || requiredAcks > replicas.size()) {
            throw new IllegalArgumentException("requiredAcks must be between 0 and the replica count");
        }
        this.role = role;
        this.replicas = List.copyOf(replicas);
        this.requiredAcks = requiredAcks;
        this.executor = executor;
    }

    public ValueRecord get(String key) {
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key is required");
        }
        return ValueRecord.visible(store.get(key));
    }

    // A null expectedVersion writes unconditionally. A null value writes a tombstone.
    public WriteResult put(String key, String value, Long expectedVersion) throws InterruptedException {
        // --- Validate primary role and key ---
        if (role != Role.PRIMARY) {
            throw new IllegalStateException("REPLICA is read-only, send writes to the PRIMARY");
        }
        if (key == null || key.isEmpty()) {
            throw new IllegalArgumentException("key is required");
        }

        // --- Apply atomic local update (with optional CAS), logging the entry before storing it ---
        AtomicReference<LogEntry> appended = new AtomicReference<>();
        ValueRecord stored = store.compute(key, (k, current) -> {
            if (expectedVersion != null && expectedVersion != ValueRecord.visible(current).version()) {
                return current; // Conflict: keep the current record and use no version number.
            }
            LogEntry entry = new LogEntry(lastVersion.incrementAndGet(), key, value, value == null);
            log.put(entry.version(), entry);
            appended.set(entry);
            return new ValueRecord(value, entry.version(), entry.deleted());
        });
        LogEntry entry = appended.get();
        if (entry == null) {
            return new WriteResult(Status.VERSION_CONFLICT, ValueRecord.visible(stored).version(), 0);
        }

        // --- Fan out to every replica in the background ---
        BlockingQueue<Boolean> replies = new LinkedBlockingQueue<>();
        for (ReplicaLink replica : replicas) {
            executor.execute(() -> {
                boolean acked = false;
                try {
                    replica.send(List.of(entry));
                    acked = true;
                } catch (IOException | RuntimeException error) {
                    // The entry stays in the log, so the replica can catch up later.
                } finally {
                    replies.add(acked);
                }
            });
        }

        // --- Wait only until enough replicas acknowledge, or all of them have answered ---
        int ackCount = 0;
        for (int answered = 0; answered < replicas.size() && ackCount < requiredAcks; answered++) {
            if (replies.take()) {
                ackCount++;
            }
        }
        return new WriteResult(ackCount < requiredAcks ? Status.UNDER_REPLICATED : Status.OK,
                entry.version(), ackCount);
    }

    public WriteResult delete(String key, Long expectedVersion) throws InterruptedException {
        return put(key, null, expectedVersion);
    }

    // Handles live entries, retries, and catch-up batches, in any order.
    public synchronized void applyReplication(List<LogEntry> entries) {
        // --- Validate replica role ---
        if (role != Role.REPLICA) {
            throw new IllegalStateException("only a REPLICA applies replicated entries");
        }

        for (LogEntry entry : entries) {
            // --- Skip an entry that has already arrived ---
            if (entry.version() <= lastVersion.get() || log.containsKey(entry.version())) {
                continue;
            }

            // --- Log the entry, then store it only if it is newer than the key's current record ---
            log.put(entry.version(), entry);
            ValueRecord current = store.get(entry.key());
            if (current == null || entry.version() > current.version()) {
                store.put(entry.key(), new ValueRecord(entry.value(), entry.version(), entry.deleted()));
            }
        }

        // --- Advance lastVersion, stopping at the first missing version ---
        while (log.containsKey(lastVersion.get() + 1)) {
            lastVersion.incrementAndGet();
        }
    }

    // Read-only accessors used for catch-up and monitoring.
    public long lastVersion() {
        return lastVersion.get();
    }

    public List<LogEntry> entriesAfter(long version) {
        List<LogEntry> entries = new ArrayList<>();
        for (long next = version + 1; log.containsKey(next); next++) {
            entries.add(log.get(next));
        }
        return entries;
    }

    public static void main(String[] args) throws Exception {
        // Test 1: Async replication (requiredAcks = 0). Writes do not wait, and all replicas converge.
        KVNode r1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode r2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode r3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor()) {
            KVNode primary = new KVNode(Role.PRIMARY,
                    List.of(r1::applyReplication, r2::applyReplication, r3::applyReplication), 0, pool);
            System.out.println("Test 1: put cart: " + primary.put("cart", "apple", null));
            System.out.println("Test 1: put cart: " + primary.put("cart", "pear", null));
            System.out.println("Test 1: put user: " + primary.put("user", "Ada", null));
            System.out.println("Test 1: delete user: " + primary.delete("user", null));
            System.out.println("Test 1: primary: cart=" + primary.get("cart") + " user=" + primary.get("user"));
        } // Closing the pool waits for the background sends to finish.
        for (KVNode replica : List.of(r1, r2, r3)) {
            System.out.println("Test 1: replica: cart=" + replica.get("cart") + " user="
                    + replica.get("user") + " lastVersion=" + replica.lastVersion());
        }

        // Test 2: A replica rejects put and delete from clients, and its data does not change.
        try {
            r1.put("cart", "plum", null);
        } catch (IllegalStateException error) {
            System.out.println("Test 2: put: " + error.getMessage());
        }
        try {
            r1.delete("cart", null);
        } catch (IllegalStateException error) {
            System.out.println("Test 2: delete: " + error.getMessage());
        }
        System.out.println("Test 2: replica: cart=" + r1.get("cart"));

        // Test 3: Entries arrive out of order. An older put neither replaces a newer value
        // nor brings back a deleted key, and a full retry changes nothing.
        KVNode lateReplica = new KVNode(Role.REPLICA, List.of(), 0, null);
        LogEntry v1 = new LogEntry(1, "k", "old", false);
        LogEntry v2 = new LogEntry(2, "k", "new", false);
        LogEntry v3 = new LogEntry(3, "k", "late", false);
        LogEntry v4 = new LogEntry(4, "k", null, true);
        for (List<LogEntry> batch : List.of(
                List.of(v2), List.of(v1), List.of(v4), List.of(v3), List.of(v1, v2, v3, v4))) {
            lateReplica.applyReplication(batch);
            System.out.println("Test 3: received " + batch.stream().map(e -> "v" + e.version()).toList()
                    + ": k=" + lateReplica.get("k") + " lastVersion=" + lateReplica.lastVersion());
        }

        // Test 4: Optimistic concurrency control. A matching expectedVersion writes, a stale one
        // is rejected, and 0 means that the key must have no live value.
        KVNode single = new KVNode(Role.PRIMARY, List.of(), 0, null);
        System.out.println("Test 4: create, expect 0: " + single.put("stock", "10", 0L));
        System.out.println("Test 4: update, expect 1: " + single.put("stock", "9", 1L));
        System.out.println("Test 4: update, expect 1: " + single.put("stock", "8", 1L));
        System.out.println("Test 4: delete, expect 1: " + single.delete("stock", 1L));
        System.out.println("Test 4: stock=" + single.get("stock"));
        System.out.println("Test 4: delete, expect 2: " + single.delete("stock", 2L));
        System.out.println("Test 4: create, expect 0: " + single.put("stock", "5", 0L));

        // Test 5: Quorum replication (requiredAcks = 2 of 3) while replicas go offline and return.
        KVNode q1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode q2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode q3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        Set<KVNode> offline = ConcurrentHashMap.newKeySet();
        List<ReplicaLink> links = new ArrayList<>();
        for (KVNode replica : List.of(q1, q2, q3)) {
            links.add(entries -> {
                if (offline.contains(replica)) {
                    throw new IOException("replica is offline");
                }
                replica.applyReplication(entries);
            });
        }
        KVNode quorumPrimary;
        // One sender thread finishes older sends first, which keeps this output repeatable.
        try (ExecutorService pool = Executors.newSingleThreadExecutor()) {
            quorumPrimary = new KVNode(Role.PRIMARY, links, 2, pool);
            offline.add(q3);
            System.out.println("Test 5: one offline: " + quorumPrimary.put("config", "A", null));
            offline.add(q2);
            System.out.println("Test 5: two offline: " + quorumPrimary.put("config", "B", null));
            offline.clear();
            System.out.println("Test 5: all online: " + quorumPrimary.put("flag", "on", null));
        }
        for (String stage : List.of("before", "after")) {
            for (KVNode replica : List.of(q1, q2, q3)) {
                if (stage.equals("after")) {
                    replica.applyReplication(quorumPrimary.entriesAfter(replica.lastVersion()));
                }
                System.out.println("Test 5: " + stage + " catch-up: config=" + replica.get("config")
                        + " flag=" + replica.get("flag") + " lastVersion=" + replica.lastVersion());
            }
        }

        // Test 6: 8 clients write one hot key at once. First 100 plain puts each, then
        // 50 CAS increments each with retries. No version repeats and no increment is lost.
        KVNode h1 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode h2 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode h3 = new KVNode(Role.REPLICA, List.of(), 0, null);
        KVNode hotPrimary;
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor();
             ExecutorService clients = Executors.newFixedThreadPool(8)) {
            hotPrimary = new KVNode(Role.PRIMARY,
                    List.of(h1::applyReplication, h2::applyReplication, h3::applyReplication), 2, pool);
            KVNode target = hotPrimary;
            List<Callable<List<Long>>> writers = new ArrayList<>();
            List<Callable<Integer>> incrementers = new ArrayList<>();
            for (int i = 0; i < 8; i++) {
                String client = "client" + i;
                writers.add(() -> {
                    List<Long> versions = new ArrayList<>();
                    for (int n = 0; n < 100; n++) {
                        versions.add(target.put("hot", client + "-" + n, null).version());
                    }
                    return versions;
                });
                incrementers.add(() -> {
                    int done = 0;
                    while (done < 50) {
                        ValueRecord seen = target.get("counter");
                        int next = seen.deleted() ? 1 : Integer.parseInt(seen.value()) + 1;
                        if (target.put("counter", String.valueOf(next), seen.version()).status() == Status.OK) {
                            done++;
                        }
                    }
                    return done;
                });
            }
            Set<Long> distinct = new HashSet<>();
            int orderedClients = 0;
            for (Future<List<Long>> future : clients.invokeAll(writers)) {
                List<Long> versions = future.get();
                distinct.addAll(versions);
                orderedClients += versions.equals(versions.stream().distinct().sorted().toList()) ? 1 : 0;
            }
            System.out.println("Test 6: distinctVersions=" + distinct.size() + " orderedClients="
                    + orderedClients + " hotVersion=" + hotPrimary.get("hot").version());
            int increments = 0;
            for (Future<Integer> future : clients.invokeAll(incrementers)) {
                increments += future.get();
            }
            System.out.println("Test 6: increments=" + increments + " counter=" + hotPrimary.get("counter"));
        }
        int matching = 0;
        for (KVNode replica : List.of(h1, h2, h3)) {
            boolean same = replica.lastVersion() == hotPrimary.lastVersion()
                    && replica.get("hot").equals(hotPrimary.get("hot"))
                    && replica.get("counter").equals(hotPrimary.get("counter"));
            matching += same ? 1 : 0;
        }
        System.out.println("Test 6: lastVersion=" + hotPrimary.lastVersion() + " matchingReplicas=" + matching);

        // Test 7: Invalid arguments are rejected: two bad ack counts and an empty key.
        for (int badAcks : new int[] {-1, 4}) {
            try {
                new KVNode(Role.PRIMARY, links, badAcks, null);
            } catch (IllegalArgumentException error) {
                System.out.println("Test 7: requiredAcks=" + badAcks + ": " + error.getMessage());
            }
        }
        try {
            single.put("", "x", null);
        } catch (IllegalArgumentException error) {
            System.out.println("Test 7: empty key: " + error.getMessage());
        }
    }
}
```

Three details are worth explaining in an interview:

- `appended` carries the new entry out of the lambda. If it is empty after `compute`, the version check failed.
- `replies` is a queue, so the caller sees acks in the order they arrive. It stops waiting as soon as it has enough, and the slower sends continue in the background.
- `applyReplication` is `synchronized`, so one replica applies one batch at a time. Reads do not take that lock. They go straight to the concurrent map.

## Python solution

Save as `kv_node.py` and run `python3 kv_node.py` with Python 3.10 or later. It has the same structure, the same tests, and the same output format.

```python
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import Executor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import ClassVar


class Role(Enum):
    PRIMARY = "PRIMARY"
    REPLICA = "REPLICA"


class Status(Enum):
    OK = "OK"
    UNDER_REPLICATED = "UNDER_REPLICATED"
    VERSION_CONFLICT = "VERSION_CONFLICT"


@dataclass(frozen=True)
class ValueRecord:
    """The newest state of one key. A deleted key keeps its version as a tombstone."""
    ABSENT: ClassVar["ValueRecord"]
    value: str | None
    version: int
    deleted: bool

    @staticmethod
    def visible(stored: "ValueRecord | None") -> "ValueRecord":
        return ValueRecord.ABSENT if stored is None or stored.deleted else stored

    def __str__(self) -> str:
        return "not found" if self.deleted else f"{self.value}@v{self.version}"


# What a reader sees when a key has no live value. No write is ever given version 0.
ValueRecord.ABSENT = ValueRecord(None, 0, True)


@dataclass(frozen=True)
class LogEntry:
    """One write in the replication log. The version is also its position in the log."""
    version: int
    key: str
    value: str | None
    deleted: bool


@dataclass(frozen=True)
class WriteResult:
    """For VERSION_CONFLICT, version is the current one. Otherwise it is the version just written."""
    status: Status
    version: int
    ack_count: int

    def __str__(self) -> str:
        if self.status is Status.VERSION_CONFLICT:
            return f"{self.status.value} current=v{self.version}"
        return f"{self.status.value} v{self.version} acks={self.ack_count}"


# The network path to one replica. Returning normally is the acknowledgment.
ReplicaLink = Callable[[list[LogEntry]], None]


class KVNode:
    def __init__(self, role: Role, replicas: Sequence[ReplicaLink] = (), required_acks: int = 0,
                 executor: Executor | None = None) -> None:
        if role is Role.REPLICA and replicas:
            raise ValueError("a REPLICA cannot have replicas of its own")
        if required_acks < 0 or required_acks > len(replicas):
            raise ValueError("requiredAcks must be between 0 and the replica count")
        self.role = role
        self.replicas = tuple(replicas)
        self.required_acks = required_acks
        self.executor = executor  # Runs the sends. A node without replicas may pass None.
        self.store: dict[str, ValueRecord] = {}
        self.log: dict[int, LogEntry] = {}
        # On a PRIMARY: the newest version assigned. On a REPLICA: every version up to here has arrived.
        self.last_version = 0
        self.key_locks: defaultdict[str, Lock] = defaultdict(Lock)
        self.registry_lock = Lock()  # Guards key_locks.
        self.log_lock = Lock()  # Guards last_version and additions to log.

    def get(self, key: str) -> ValueRecord:
        if not key:
            raise ValueError("key is required")
        return ValueRecord.visible(self.store.get(key))

    def put(self, key: str, value: str | None, expected_version: int | None = None) -> WriteResult:
        """No expected_version writes unconditionally. A value of None writes a tombstone."""
        # --- Validate primary role and key ---
        if self.role is not Role.PRIMARY:
            raise PermissionError("REPLICA is read-only, send writes to the PRIMARY")
        if not key:
            raise ValueError("key is required")

        # --- Apply atomic local update (with optional CAS), logging the entry before storing it ---
        with self.registry_lock:
            key_lock = self.key_locks[key]
        with key_lock:
            current_version = ValueRecord.visible(self.store.get(key)).version
            if expected_version is not None and expected_version != current_version:
                return WriteResult(Status.VERSION_CONFLICT, current_version, 0)
            with self.log_lock:
                entry = LogEntry(self.last_version + 1, key, value, value is None)
                self.log[entry.version] = entry
                self.last_version = entry.version
            self.store[key] = ValueRecord(value, entry.version, entry.deleted)

        # --- Fan out to every replica in the background ---
        # A failed send leaves the entry in the log, so the replica can catch up later.
        sends = [self.executor.submit(send, [entry]) for send in self.replicas]

        # --- Wait only until enough replicas acknowledge, or all of them have answered ---
        ack_count = 0
        if self.required_acks > 0:
            for finished in as_completed(sends):
                if finished.exception() is None:
                    ack_count += 1
                if ack_count == self.required_acks:
                    break
        status = Status.UNDER_REPLICATED if ack_count < self.required_acks else Status.OK
        return WriteResult(status, entry.version, ack_count)

    def delete(self, key: str, expected_version: int | None = None) -> WriteResult:
        return self.put(key, None, expected_version)

    def apply_replication(self, entries: list[LogEntry]) -> None:
        """Handles live entries, retries, and catch-up batches, in any order."""
        # --- Validate replica role ---
        if self.role is not Role.REPLICA:
            raise PermissionError("only a REPLICA applies replicated entries")

        with self.log_lock:
            for entry in entries:
                # --- Skip an entry that has already arrived ---
                if entry.version <= self.last_version or entry.version in self.log:
                    continue

                # --- Log the entry, then store it only if it is newer than the key's current record ---
                self.log[entry.version] = entry
                current = self.store.get(entry.key)
                if current is None or entry.version > current.version:
                    self.store[entry.key] = ValueRecord(entry.value, entry.version, entry.deleted)

            # --- Advance last_version, stopping at the first missing version ---
            while self.last_version + 1 in self.log:
                self.last_version += 1

    def entries_after(self, version: int) -> list[LogEntry]:
        """Read-only accessor used for catch-up."""
        entries = []
        while (entry := self.log.get(version + 1)) is not None:
            entries.append(entry)
            version = entry.version
        return entries


if __name__ == "__main__":
    # Test 1: Async replication (requiredAcks = 0). Writes do not wait, and all replicas converge.
    replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    with ThreadPoolExecutor() as pool:
        primary = KVNode(Role.PRIMARY, [r.apply_replication for r in replicas], 0, pool)
        print("Test 1: put cart:", primary.put("cart", "apple"))
        print("Test 1: put cart:", primary.put("cart", "pear"))
        print("Test 1: put user:", primary.put("user", "Ada"))
        print("Test 1: delete user:", primary.delete("user"))
        print(f"Test 1: primary: cart={primary.get('cart')} user={primary.get('user')}")
    # Leaving the with block waits for the background sends to finish.
    for replica in replicas:
        print(f"Test 1: replica: cart={replica.get('cart')} user={replica.get('user')} "
              f"lastVersion={replica.last_version}")

    # Test 2: A replica rejects put and delete from clients, and its data does not change.
    try:
        replicas[0].put("cart", "plum")
    except PermissionError as error:
        print("Test 2: put:", error)
    try:
        replicas[0].delete("cart")
    except PermissionError as error:
        print("Test 2: delete:", error)
    print(f"Test 2: replica: cart={replicas[0].get('cart')}")

    # Test 3: Entries arrive out of order. An older put neither replaces a newer value
    # nor brings back a deleted key, and a full retry changes nothing.
    late_replica = KVNode(Role.REPLICA)
    v1 = LogEntry(1, "k", "old", False)
    v2 = LogEntry(2, "k", "new", False)
    v3 = LogEntry(3, "k", "late", False)
    v4 = LogEntry(4, "k", None, True)
    for batch in [[v2], [v1], [v4], [v3], [v1, v2, v3, v4]]:
        late_replica.apply_replication(batch)
        received = ", ".join(f"v{e.version}" for e in batch)
        print(f"Test 3: received [{received}]: k={late_replica.get('k')} "
              f"lastVersion={late_replica.last_version}")

    # Test 4: Optimistic concurrency control. A matching expected version writes, a stale one
    # is rejected, and 0 means that the key must have no live value.
    single = KVNode(Role.PRIMARY)
    print("Test 4: create, expect 0:", single.put("stock", "10", 0))
    print("Test 4: update, expect 1:", single.put("stock", "9", 1))
    print("Test 4: update, expect 1:", single.put("stock", "8", 1))
    print("Test 4: delete, expect 1:", single.delete("stock", 1))
    print(f"Test 4: stock={single.get('stock')}")
    print("Test 4: delete, expect 2:", single.delete("stock", 2))
    print("Test 4: create, expect 0:", single.put("stock", "5", 0))

    # Test 5: Quorum replication (requiredAcks = 2 of 3) while replicas go offline and return.
    quorum_replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    offline: set[int] = set()

    def make_link(index: int) -> ReplicaLink:
        def send(entries: list[LogEntry]) -> None:
            if index in offline:
                raise ConnectionError("replica is offline")
            quorum_replicas[index].apply_replication(entries)
        return send

    links = [make_link(i) for i in range(3)]
    # One sender thread finishes older sends first, which keeps this output repeatable.
    with ThreadPoolExecutor(max_workers=1) as pool:
        quorum_primary = KVNode(Role.PRIMARY, links, 2, pool)
        offline.add(2)
        print("Test 5: one offline:", quorum_primary.put("config", "A"))
        offline.add(1)
        print("Test 5: two offline:", quorum_primary.put("config", "B"))
        offline.clear()
        print("Test 5: all online:", quorum_primary.put("flag", "on"))
    for stage in ["before", "after"]:
        for replica in quorum_replicas:
            if stage == "after":
                replica.apply_replication(quorum_primary.entries_after(replica.last_version))
            print(f"Test 5: {stage} catch-up: config={replica.get('config')} "
                  f"flag={replica.get('flag')} lastVersion={replica.last_version}")

    # Test 6: 8 clients write one hot key at once. First 100 plain puts each, then
    # 50 CAS increments each with retries. No version repeats and no increment is lost.
    hot_replicas = [KVNode(Role.REPLICA) for _ in range(3)]
    with ThreadPoolExecutor() as pool, ThreadPoolExecutor(max_workers=8) as clients:
        hot_primary = KVNode(Role.PRIMARY, [r.apply_replication for r in hot_replicas], 2, pool)

        def write_hot(client: int) -> list[int]:
            return [hot_primary.put("hot", f"client{client}-{n}").version for n in range(100)]

        def increment(_: int) -> int:
            done = 0
            while done < 50:
                seen = hot_primary.get("counter")
                next_value = 1 if seen.deleted else int(seen.value) + 1
                if hot_primary.put("counter", str(next_value), seen.version).status is Status.OK:
                    done += 1
            return done

        runs = list(clients.map(write_hot, range(8)))
        distinct = {version for run in runs for version in run}
        ordered_clients = sum(run == sorted(set(run)) for run in runs)
        print(f"Test 6: distinctVersions={len(distinct)} orderedClients={ordered_clients} "
              f"hotVersion={hot_primary.get('hot').version}")
        increments = sum(clients.map(increment, range(8)))
        print(f"Test 6: increments={increments} counter={hot_primary.get('counter')}")
    matching = sum(
        replica.last_version == hot_primary.last_version
        and replica.get("hot") == hot_primary.get("hot")
        and replica.get("counter") == hot_primary.get("counter")
        for replica in hot_replicas)
    print(f"Test 6: lastVersion={hot_primary.last_version} matchingReplicas={matching}")

    # Test 7: Invalid arguments are rejected: two bad ack counts and an empty key.
    for bad_acks in [-1, 4]:
        try:
            KVNode(Role.PRIMARY, links, bad_acks)
        except ValueError as error:
            print(f"Test 7: requiredAcks={bad_acks}: {error}")
    try:
        single.put("", "x")
    except ValueError as error:
        print("Test 7: empty key:", error)
```

Python has no built-in equivalent of `compute`, so `put` takes the key's lock itself. The global interpreter lock (GIL) does not replace it, because a thread can be paused between reading the version and storing the new record. `get` needs no lock, since it does one dictionary lookup and the records never change after they are created.

## Verify the output

Both programs were compiled and run, and they print identical output:

```text
Test 1: put cart: OK v1 acks=0
Test 1: put cart: OK v2 acks=0
Test 1: put user: OK v3 acks=0
Test 1: delete user: OK v4 acks=0
Test 1: primary: cart=pear@v2 user=not found
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 1: replica: cart=pear@v2 user=not found lastVersion=4
Test 2: put: REPLICA is read-only, send writes to the PRIMARY
Test 2: delete: REPLICA is read-only, send writes to the PRIMARY
Test 2: replica: cart=pear@v2
Test 3: received [v2]: k=new@v2 lastVersion=0
Test 3: received [v1]: k=new@v2 lastVersion=2
Test 3: received [v4]: k=not found lastVersion=2
Test 3: received [v3]: k=not found lastVersion=4
Test 3: received [v1, v2, v3, v4]: k=not found lastVersion=4
Test 4: create, expect 0: OK v1 acks=0
Test 4: update, expect 1: OK v2 acks=0
Test 4: update, expect 1: VERSION_CONFLICT current=v2
Test 4: delete, expect 1: VERSION_CONFLICT current=v2
Test 4: stock=9@v2
Test 4: delete, expect 2: OK v3 acks=0
Test 4: create, expect 0: OK v4 acks=0
Test 5: one offline: OK v1 acks=2
Test 5: two offline: UNDER_REPLICATED v2 acks=1
Test 5: all online: OK v3 acks=2
Test 5: before catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: before catch-up: config=A@v1 flag=on@v3 lastVersion=1
Test 5: before catch-up: config=not found flag=on@v3 lastVersion=0
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 5: after catch-up: config=B@v2 flag=on@v3 lastVersion=3
Test 6: distinctVersions=800 orderedClients=8 hotVersion=800
Test 6: increments=400 counter=400@v1200
Test 6: lastVersion=1200 matchingReplicas=3
Test 7: requiredAcks=-1: requiredAcks must be between 0 and the replica count
Test 7: requiredAcks=4: requiredAcks must be between 0 and the replica count
Test 7: empty key: key is required
```

- Test 1 returns `acks=0` because an async write does not wait for replies. After the sends finish, all three replicas match the primary.
- Test 2 shows that a replica refuses client writes and keeps its data.
- Test 3 sends versions in the order 2, 1, 4, 3. The late version 3 does not bring back the deleted key, and `lastVersion` waits for the missing numbers.
- Test 4 covers matching and stale versions for both `put` and `delete`. After the delete, expecting 0 creates the key again.
- Test 5 is the offline case. Before catch-up, the third replica holds version 3 but reports `lastVersion=0`, so the primary sends everything after 0 and the two missing entries are filled in.
- Test 6 has 8 threads writing one key. The 800 plain writes get 800 different versions. The 400 increments give a counter of exactly 400. The final version is 1200, so rejected CAS attempts used no numbers.
- Test 7 covers invalid arguments.

A concurrency test can find a bug, but it cannot prove that none exists. The guarantee comes from the reasoning above: the version check, the log append, and the map update all happen while the key is held.

## Time and space complexity

Define four variables:

- `K` is the number of keys stored on a node, including tombstones that have not been removed.
- `R` is the number of replicas.
- `L` is the number of log entries kept.
- `C` is the number of log entries after a lagging replica's `lastVersion`.

**Time.** These are average costs, because every step uses hash tables.

- `get` is `O(1)`: one map lookup.
- `put` and `delete` are `O(1)` for the local update, which is one map update and one log append. Starting the sends adds `O(R)`, one task per replica. The total is `O(R)`. A delete costs the same as a put, because it also writes one record.
- `applyReplication` is `O(1)` amortized for one entry. One call may move `lastVersion` forward many steps, but each version is passed only once in the life of the replica.
- Catching up, often called `syncFrom`, is `O(C)`. The primary reads `C` entries, and the replica applies or skips each of them once. It does not scan the whole log or all the keys.

These bounds count work and not waiting. With `requiredAcks` above 0, the time a client sees is mostly the network round trip to the slowest replica it needs. The sends run in parallel, so that is one round trip and not `R` of them.

**Space.**

- One node uses `O(K + L)`: one record for each key, plus the log. The Python version also keeps one lock per key on the primary, which is `O(K)` and does not change the total.
- The whole group uses `O((R + 1) * (K + L))`, because the primary and each of the `R` replicas hold a full copy of both.

With frequent updates to few keys, `L` is far larger than `K`. One key written a million times has one record and a million log entries. That is why a long-running system shortens its log, as described in the edge cases.
