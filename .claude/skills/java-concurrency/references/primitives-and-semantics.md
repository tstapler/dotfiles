# Primitive Semantics (Javadoc evidence)

Quotes were extracted from the linked pages (JDK 21 for RRWL/StampedLock/VarHandle, JDK 25 elsewhere) on 2026-12-18. Re-open before quoting in a published doc; semantics are expected stable across 21–25 but versions were not diffed.

## ReentrantLock

[Javadoc](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/locks/ReentrantLock.html)
- "It is recommended practice to always immediately follow a call to lock with a try block, and to always immediately call unlock as the first statement in the finally block".
- Fair mode: "may display lower overall throughput (i.e., are slower; often much slower)" but "guarantee lack of starvation". Untimed `tryLock()` "does not honor the fairness setting" (barging).
- Condition: always wait in a loop; spurious wakeups are permitted ([Condition](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/locks/Condition.html)).

```java
private final ReentrantLock lock = new ReentrantLock();
void update() {
    lock.lock();
    try { /* mutate guarded state */ } finally { lock.unlock(); }
}
boolean tryUpdate(Duration d) throws InterruptedException {
    if (!lock.tryLock(d.toMillis(), TimeUnit.MILLISECONDS)) return false;
    try { /* ... */ return true; } finally { lock.unlock(); }
}
```

## ReentrantReadWriteLock

[Javadoc](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/locks/ReentrantReadWriteLock.html)
- "a writer can acquire the read lock, but not vice-versa ... If a reader tries to acquire the write lock it will never succeed." Upgrade is not possible. (The Javadoc never uses the word "deadlock"; the effect is the thread blocking forever on itself.)
- Downgrade: acquire write, then read, then release write.
- "The read lock does not support a Condition" (`newCondition()` throws `UnsupportedOperationException`).
- Limits: 65535 recursive write holds and 65535 read holds.
- Non-fair "may indefinitely postpone one or more reader or writer threads, but will normally have higher throughput".
- Worthwhile "only when the collections are expected to be large, accessed by more reader threads than writer threads, and entail operations with overhead that outweighs synchronization overhead."
- The page does not discuss virtual threads.

Upgrade pattern from the Javadoc sample (release read, take write, **recheck**):

```java
rwl.readLock().lock();
if (!cacheValid) {
    rwl.readLock().unlock();
    rwl.writeLock().lock();
    try {
        if (!cacheValid) { data = load(); cacheValid = true; }   // recheck
        rwl.readLock().lock();                                    // downgrade
    } finally { rwl.writeLock().unlock(); }
}
try { use(data); } finally { rwl.readLock().unlock(); }
```

## StampedLock

[Javadoc](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/locks/StampedLock.html)
- Three modes: writing, reading, optimistic reading. `try` methods "may instead return the special value zero to represent failure".
- Optimistic read: `tryOptimisticRead()` returns non-zero only if not write-locked; `validate(stamp)` is true if no write lock was acquired since. "its use is inherently fragile. Optimistic read sections should only read fields and hold them in local variables for later use after validation. Fields read while in optimistic read mode may be wildly inconsistent".
- "not reentrant, so locked bodies should not call other unknown methods that may try to re-acquire locks".
- "no notion of ownership. Locks acquired in one thread can be released or converted in another."
- "does not directly implement the Lock or ReadWriteLock interfaces" (views via `asReadLock()` etc.; those views have no `Condition`).
- "does not consistently prefer readers over writers or vice versa".
- Stamp values "may recycle after (no sooner than) one year of continuous operation."
- Performance statement, in full: optimistic mode for short read-only segments "often reduces contention and improves throughput". No numbers. Virtual-thread behaviour is not documented.

Canonical pattern (adapted from the Javadoc `Point` sample):

```java
double distanceFromOrigin() {
    long stamp = sl.tryOptimisticRead();
    double cx = x, cy = y;                 // copy to locals only
    if (!sl.validate(stamp)) {             // a writer intervened: fall back
        stamp = sl.readLock();
        try { cx = x; cy = y; } finally { sl.unlockRead(stamp); }
    }
    return Math.hypot(cx, cy);
}
```

Upgrade: `long w = sl.tryConvertToWriteLock(stamp); if (w == 0L) { sl.unlockRead(stamp); w = sl.writeLock(); /* recheck */ }`.

## Atomics

[package summary](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/atomic/package-summary.html), [AtomicInteger](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/atomic/AtomicInteger.html), [LongAdder](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/atomic/LongAdder.html), [LongAccumulator](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/atomic/LongAccumulator.html)
- `updateAndGet`: "The function should be side-effect-free, since it may be re-applied when attempted updates fail due to contention among threads."
- LongAdder: "under high contention, expected throughput of this class is significantly higher, at the expense of higher space consumption"; "usually preferable to AtomicLong when multiple threads update a common sum ... such as collecting statistics, not for fine-grained synchronization control". `sum()` "is NOT an atomic snapshot".
- LongAccumulator function should be associative and commutative; order is not guaranteed.
- `AtomicStampedReference` pairs reference and integer stamp (the Javadoc does not use the term "ABA"; the use is inferred from the design).

```java
// CAS loop only when no higher-level method fits; function must be pure
long next = counter.updateAndGet(v -> Math.min(v + 1, MAX));
// contended metric
private final LongAdder requests = new LongAdder();
requests.increment();            // hot path
long approx = requests.sum();    // not a snapshot
```

## ConcurrentHashMap

[Javadoc](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/ConcurrentHashMap.html)
- "Some attempted update operations on this map by other threads may be blocked while computation is in progress, so the computation should be short and simple, and must not attempt to update any other mappings of this Map."
- Status methods "reflect transient states that may be adequate for monitoring or estimation purposes, but not for program control". Prefer `mappingCount()` (an estimate).
- No null keys/values. Iterators are weakly consistent and never throw `ConcurrentModificationException`. Bulk operations are not atomic over the whole map.
- The "Recursive update" `IllegalStateException` is implementation behaviour not stated in the Javadoc page reviewed.

## CopyOnWriteArrayList

Iterator is a snapshot ("This array never changes during the lifetime of the iterator"), "ordinarily too costly, but may be more efficient than alternatives when traversal operations vastly outnumber mutations". [Javadoc](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/CopyOnWriteArrayList.html)

## Semaphore and coordination

- [Semaphore](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/Semaphore.html): no ownership, can be released by another thread; `release()` happens-before a subsequent successful `acquire`.
- [CountDownLatch](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/CountDownLatch.html): "one-shot phenomenon -- the count cannot be reset". [CyclicBarrier](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/CyclicBarrier.html): all-or-none breakage. [Phaser](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/Phaser.html): max 65535 parties.
- [BlockingQueue](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/BlockingQueue.html): no nulls; `LinkedBlockingQueue` default capacity `Integer.MAX_VALUE` (unbounded, a memory risk); `Executors.newFixedThreadPool` uses a "shared unbounded queue".

## Executors, futures, virtual threads

- `ExecutorService.close()` (JDK 19+): shuts down and waits; if interrupted, behaves like `shutdownNow()` then keeps waiting ([Javadoc](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/ExecutorService.html)). Use try-with-resources.
- `CompletableFuture`: "All async methods without an explicit Executor argument ... are performed using the ForkJoinPool.commonPool()". `cancel` is equivalent to `completeExceptionally(new CancellationException())` and does not interrupt the computation ([Javadoc](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/CompletableFuture.html)). The page has no explicit "don't block the common pool" warning; that advice is inferred. `ForkJoinPool.managedBlock` can arrange spare threads for blocking sections ([ForkJoinPool](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/ForkJoinPool.html)).
- `Executors.newVirtualThreadPerTaskExecutor()` (JDK 21+): unbounded thread count; bound work with a `Semaphore`.
- ScopedValue is final in JDK 25 ([JEP 506](https://openjdk.org/jeps/506)); StructuredTaskScope remained preview in JDK 25–27 (JEP 505/525/533) and JEP 543 targets finalization in JDK 28 (status "Integrated" when checked 2026-12-18).

## What the Javadoc claims about performance

| Claim in official docs | Quantified? |
|---|---|
| StampedLock optimistic reads "often reduce contention and improve throughput" | No |
| LongAdder throughput "significantly higher" under high contention | No |
| Fair ReentrantLock "often much slower" | No |
| Non-fair RRWL "will normally have higher throughput than a fair lock" | No |
| CopyOnWriteArrayList "ordinarily too costly" | No |

Any "N× faster" claim for one lock over another is unofficial; benchmark your workload.

## Lock-free progress guarantees

No Java SE document defines obstruction-free / lock-free / wait-free. The atomic package calls itself "lock-free thread-safe programming on single variables". Standard definitions (Herlihy & Shavit, *The Art of Multiprocessor Programming*, not re-verified here): lock-free = some thread always completes in finite steps; wait-free = every thread does.
