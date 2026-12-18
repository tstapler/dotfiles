# Immutable Snapshots and Reader Leases

## Immutable snapshot (read-mostly state)

Pattern is **inferred** from JLS §17.4.4 (volatile write synchronizes-with later reads) and §17.5 (immutable objects are safe to share), not a named Javadoc pattern.

```java
final class Router {
    record Table(Map<String, Backend> routes, long version) {
        Table { routes = Map.copyOf(routes); }            // defensive, immutable
    }
    private volatile Table current = new Table(Map.of(), 0);

    Backend lookup(String key) { return current.routes().get(key); }   // one volatile load

    void replace(Map<String, Backend> next) {                           // single writer or externally serialized
        current = new Table(next, current.version() + 1);
    }
    // multiple writers deriving from current: use AtomicReference.updateAndGet(f) with a pure f,
    // or a lock around read-copy-write.
}
```

Rules:
- Never mutate a snapshot after publication; copy on write.
- Readers must read the reference **once** into a local and use that local (two loads can see two versions).
- Writers that derive new state from old need either a lock or `AtomicReference.updateAndGet` with a side-effect-free function (it may re-run).
- Cost model: each write copies; fine for config/routing tables, poor for large, frequently-updated collections (use `ConcurrentHashMap` or a lock).
- `CopyOnWriteArrayList` is the library version for listener lists.

## Reader lease (reference-counted resource)

Use when a writer replaces a resource (index, connection set, mmap'd file, cache segment) and the **old one must stay open until in-flight readers finish**, then be closed exactly once.

**No official Java SE source defines this pattern.** Documented implementations:
- Apache Lucene [`SearcherManager`](https://lucene.apache.org/core/9_11_0/core/org/apache/lucene/search/SearcherManager.html) / [`ReferenceManager`](https://lucene.apache.org/core/9_11_0/core/org/apache/lucene/search/ReferenceManager.html): "ensures each searcher is closed only once all threads have finished using it"; usage `acquire()` … `finally { release(s); }`; abstract hooks `tryIncRef`, `decRef`, `refreshIfNeeded`; the current resource sits in a `volatile` field. (Lucene marks this API experimental.)
- Netty [`ReferenceCounted`](https://netty.io/4.1/api/io/netty/util/ReferenceCounted.html): starts at 1; `retain()` increments, `release()` decrements, deallocated at 0; access after dealloc "will usually result in an access violation".
- Guava was not checked.

Shape (synthesized from the two docs above):
1. The manager owns one reference to `current`; the count starts at 1.
2. Reader: `lease = acquire()` — load `current`, then `tryIncRef()`; **if it fails (count already 0), reload and retry**. Use in `try`, `release` in `finally`, and never touch the resource after release.
3. Writer: build the new resource, swap the volatile reference, then `decRef()` the old one (drops the manager's own reference).
4. The last `decRef()` (reader or writer) closes the resource.

```java
final class Leased<T extends AutoCloseable> {
    private final T resource;
    private final AtomicInteger refs = new AtomicInteger(1);   // the manager's reference
    Leased(T r) { this.resource = r; }

    boolean tryAcquire() {
        for (;;) {
            int n = refs.get();
            if (n <= 0) return false;                          // already closed: caller must reload current
            if (refs.compareAndSet(n, n + 1)) return true;
        }
    }
    T get() { return resource; }
    void release() {
        if (refs.decrementAndGet() == 0) {
            try { resource.close(); } catch (Exception e) { /* log */ }
        }
    }
}

final class Manager<T extends AutoCloseable> implements AutoCloseable {
    private volatile Leased<T> current;
    private volatile boolean closed;
    Manager(T initial) { current = new Leased<>(initial); }

    Leased<T> acquire() {
        for (;;) {
            if (closed) throw new IllegalStateException("manager closed");   // else a closed manager spins forever
            Leased<T> l = current;                             // read once
            if (l.tryAcquire()) return l;                      // else the writer swapped; retry
        }
    }
    // swap/close are serialized: two concurrent swappers would release the same `old` twice.
    synchronized void swap(T next) {
        if (closed) throw new IllegalStateException("manager closed");
        Leased<T> old = current;
        current = new Leased<>(next);
        old.release();                                         // drop manager's ref
    }
    @Override public synchronized void close() {
        if (closed) return;
        closed = true;
        current.release();
    }
}

// reader
Leased<Index> lease = manager.acquire();
try { return lease.get().search(q); } finally { lease.release(); }
```

Choosing between this and alternatives:

| Situation | Choice |
|---|---|
| Readers are short, resource close is cheap, old can be GC'd | immutable snapshot; no lease needed |
| Resource holds native/OS handles that must close deterministically | reader lease |
| Readers are few and brief, writes very rare | `ReentrantReadWriteLock` (writer waits for readers; blocks new readers meanwhile) |
| Need to *wait* for drain before proceeding | lease + `CountDownLatch`/`Phaser`, or RRW write lock |

Pitfalls: forgetting `release` on exceptions; releasing twice (use idempotent handle objects if callers are untrusted); closing inside `release` while holding other locks; unbounded lease lifetime delaying close — expose lease-age metrics.

Test with a stress test and, for the CAS/acquire races, jcstress (see `java-concurrency-verification`).
