---
name: java-concurrency
description: Choose and apply the right Java concurrency primitive and reason about the Java Memory Model — synchronized, ReentrantLock, ReentrantReadWriteLock, StampedLock, atomics/LongAdder/CAS, ConcurrentHashMap, immutable snapshots via volatile/AtomicReference, reader leases (reference counting), Semaphore, and virtual-thread-era rules. Use when designing shared mutable state, reviewing thread-safety, diagnosing lock contention (with jvm-diagnosis), or deciding whether a "faster" lock is justified. Not for profiling workflow (jvm-diagnosis) or race testing/static analysis (java-concurrency-verification).
---

# Java Concurrency: Primitive Selection and the Memory Model

Pairs with `jvm-diagnosis` (prove contention exists), `java-concurrency-verification` (prove the fix is correct), and `jvm-performance/references/lock-contention.md` (code-level fixes once a lock profile points at a hotspot). Java analogue of `golang-concurrency`.

## Core Rules

1. **Correctness before speed.** A data race means the JMM permits surprising visibility/ordering results; you cannot benchmark that away. JLS 17.4.5: two conflicting accesses (at least one a write) not ordered by happens-before are a data race ([JLS §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)).
2. **Plain `synchronized` / `ReentrantLock` is the default.** Move to a fancier primitive only when a lock profile (JFR `jdk.JavaMonitorEnter`/`jdk.ThreadPark`, `asprof -e lock`) shows contention on that lock *and* a JMH/load test shows the alternative wins. Official Javadoc makes only qualitative performance claims, with no numbers ([evidence](references/primitives-and-semantics.md#what-the-javadoc-claims-about-performance)); blog speedups are unofficial.
3. **Never hold a lock across I/O or an alien call** (callbacks, listeners, overridable methods). It serializes callers for the I/O duration and invites lock-order deadlocks. This stays true on JDK 24+ even though virtual threads no longer pin on `synchronized`.
4. **Share immutable data, confine mutable data, guard the rest with one lock per invariant** (the Java Concurrency in Practice principles; book citation, not re-verified here).

## The Ladder

Rungs 1–5 and 9–10 are an escalation path: stop at the first that works. Rungs 6–8 are special-purpose structures (map, lease, throttle) chosen by problem shape, not escalation.

1. **Share nothing.** Confine state to one thread/task, communicate through a `BlockingQueue` or return values.
2. **Immutable objects.** All-`final` fields, safely constructed; JLS §17.5 guarantees final-field visibility even across a race ([JLS §17.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.5)), but the JSR-133 FAQ still advises synchronization for general publication, so default to publishing via `volatile`/lock/concurrent collection. Don't leak `this` from the constructor.
3. **Single counter/flag/reference** → `AtomicInteger/Long/Boolean/Reference`; hot, write-heavy statistics counter → `LongAdder`.
4. **Read-mostly composite state** → *immutable snapshot* in a `volatile` field / `AtomicReference`: writers build a new object and swap; readers do one load.
5. **Compound invariants over several fields, mixed access** → `synchronized` or `ReentrantLock` (rung 5 is where most code should land).
6. **Concurrent map** → `ConcurrentHashMap` with atomic `compute*/merge`, short functions.
7. **Resource that is swapped/closed while readers use it** → reader lease (reference counting).
8. **Throttle concurrency** → `Semaphore` (also for virtual threads).
9. **Many readers, long read sections, rare writers, profile shows RW benefit** → `ReentrantReadWriteLock`; **very short read-only sections where the lock is the profiled bottleneck** → `StampedLock` optimistic reads.
10. **Lock-free structures / custom CAS loops** only when everything above is measured and insufficient.

## Decision Tree

```
What is shared?
│
├── One number / flag / reference
│   ├── just correctness, low contention ─────────► Atomic*  (or volatile if only a single writer)
│   └── contended statistics counter, read rarely ► LongAdder / LongAccumulator
│
├── A small config/state object read constantly, replaced rarely
│   └── immutable snapshot + volatile/AtomicReference  (writers: copy, modify, swap)
│
├── Several fields that must change together
│   ├── plain mutual exclusion ───────────────────► synchronized / ReentrantLock
│   ├── need tryLock, timeout, interruptible, Condition ► ReentrantLock
│   └── read sections ≫ writers AND long enough to amortize AND profiled ► ReentrantReadWriteLock
│       └── tiny read-only sections, lock proven hot ► StampedLock optimistic read (+ fallback)
│
├── Keyed shared map
│   └── ConcurrentHashMap (merge/compute for atomic updates; never touch the map inside the function)
│
├── Resource that a writer replaces/closes while readers still use the old one
│   └── reader lease: acquire/release with reference counting (references/snapshots-and-leases.md)
│
├── Limit parallelism (DB permits, outbound calls)
│   └── Semaphore (not a pool of virtual threads)
│
└── Coordinate phases of work
    └── CountDownLatch (one-shot) / CyclicBarrier / Phaser / Future/Structured concurrency
```

## Primitive Cheat Sheet (semantics from Javadoc)

| Primitive | Use when | Gotchas (documented) |
|---|---|---|
| `synchronized` | default mutual exclusion; JDK 24+ no longer pins virtual threads ([JEP 491](https://openjdk.org/jeps/491)) | JDK 21–23: blocking inside pins the carrier thread |
| `ReentrantLock` | need `tryLock`, timeouts, `lockInterruptibly`, multiple `Condition`s, fairness | always `lock(); try { … } finally { unlock(); }`; fair mode is "often much slower"; untimed `tryLock()` barges past fairness |
| `ReentrantReadWriteLock` | read-heavy, large/expensive read sections | **cannot upgrade read→write** ("will never succeed" — self-block); downgrade write→read is allowed; read lock has no `Condition`; max 65535 holds; non-fair can starve |
| `StampedLock` | short read-only sections; optimistic reads | **not reentrant**, no `Condition`, no owner (can unlock from another thread), optimistic reads may see inconsistent fields until `validate(stamp)`; stamp `0` = failure; not a `Lock` |
| `AtomicX` / CAS | single-variable updates | `updateAndGet`/`accumulateAndGet` functions must be side-effect-free (may re-run); no `equals/hashCode`; ABA → `AtomicStampedReference` |
| `LongAdder` | contended counters/sums | `sum()` is not an atomic snapshot; not for fine-grained synchronization control |
| `ConcurrentHashMap` | concurrent keyed access | compute/merge must be short and must not update the map; `size()`/status methods are estimates; no nulls |
| `CopyOnWriteArrayList` | traversals ≫ mutations (listeners) | every mutation copies; iterator is a snapshot, doesn't see later changes |
| `Semaphore` | bound concurrency; works with virtual threads | no ownership; untimed `tryAcquire` ignores fairness |
| `ThreadLocal` | per-thread context | don't use as a pool of costly objects with virtual threads; prefer `ScopedValue` (final in JDK 25, [JEP 506](https://openjdk.org/jeps/506)) for immutable context |
| `StructuredTaskScope` | structured fan-out/fan-in | preview in JDK 25–27 per JEPs 505/525/533 (JEP 543 finalizes in 28); needs `--enable-preview` — check your JDK |

Full quotes and URLs: [references/primitives-and-semantics.md](references/primitives-and-semantics.md).

## JMM in Ten Lines

- Happens-before edges that matter: unlock → later lock of the same monitor; volatile write → later volatile read of the same variable; `Thread.start()` → thread's actions; thread's actions → `join()` return; actions before putting into a concurrent collection → actions after retrieving ([package summary](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/package-summary.html#MemoryVisibility)).
- Publication needs an edge: writes *before* a volatile write are visible after the matching volatile read; writes *after* it are not.
- Non-volatile `long`/`double` writes may tear into two 32-bit writes (JLS §17.7); references are always atomic; use `volatile` or a lock for shared 64-bit values.
- `final` fields are visible correctly after construction **if `this` doesn't escape** (JLS §17.5).
- Double-checked locking is correct only with a `volatile` field (JSR-133 FAQ); prefer holder class or eager init.
- `volatile` gives visibility/ordering, **not** atomicity of compound actions: `count++` on a volatile is still a race.
- VarHandle modes, weakest→strongest: plain < opaque < acquire/release < volatile; use only in library-grade code after reading [references/memory-model.md](references/memory-model.md).

## Reading a Lock Profile → Choosing the Fix

```
Contended lock found (JFR/async-profiler)?
├── Critical section does I/O or heavy work ──────► shrink it / move work outside (usually the real fix)
├── Many threads, tiny section, counter ──────────► LongAdder / atomic
├── Read-mostly object ───────────────────────────► immutable snapshot (no lock on read)
├── Large keyed state ────────────────────────────► ConcurrentHashMap or striping by key
├── Reads long, writes rare ──────────────────────► ReentrantReadWriteLock (re-profile; reader overhead is real)
└── Still the bottleneck after all that ──────────► StampedLock optimistic read, behind a benchmark and a stress test
```

## Pitfalls

- Read→write lock upgrade in `ReentrantReadWriteLock` (self-deadlock). Release read, take write, **recheck state** (Javadoc's `CachedData` sample).
- Calling a `StampedLock` method that re-acquires the same lock (non-reentrant).
- Dereferencing a field read in optimistic mode before `validate`.
- Mutating a snapshot after publishing it.
- Lock-ordering inversions; acquire in one global order, or use `tryLock` with timeout.
- `ConcurrentHashMap.compute` that calls back into the same map.
- Sharing a `SimpleDateFormat`-style non-thread-safe object "because it's read-only".
- `parallelStream()` / `CompletableFuture.supplyAsync` doing blocking I/O on `ForkJoinPool.commonPool()` (async methods without an executor use the common pool; the blocking risk is inferred, not stated in the Javadoc).
- Pooling virtual threads or using ThreadLocals as an object cache (see `jvm-diagnosis/references/virtual-threads.md`).
- Detecting deadlock: `jcmd <pid> Thread.print` (`-l` for j.u.c locks) and `ThreadMXBean.findDeadlockedThreads()` — the latter covers **platform threads only**.
