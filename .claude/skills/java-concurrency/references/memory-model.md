# Java Memory Model Reference

Normative: [JLS ch. 17](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html). Non-normative but useful: [Doug Lea's JSR-133 Cookbook](https://gee.cs.oswego.edu/dl/jmm/cookbook.html) ("a set of recommended recipes for complying to JSR-133"), [JSR-133 FAQ](https://www.cs.umd.edu/~pugh/java/memoryModel/jsr-133-faq.html), Aleksey Shipilev's [JMM Pragmatics](https://shipilev.net/blog/2014/jmm-pragmatics/) and [Close Encounters of the JMM Kind](https://shipilev.net/blog/2016/close-encounters-of-jmm-kind/).

## Happens-before (JLS §17.4.5)

If `hb(x, y)`, y sees x's effects. Edges used day to day (verbatim from the JLS):
- Program order within a thread.
- "An unlock on a monitor happens-before every subsequent lock on that monitor."
- "A write to a volatile field happens-before every subsequent read of that field."
- "A call to start() on a thread happens-before any actions in the started thread."
- "All actions in a thread happen-before any other thread successfully returns from a join() on that thread."
- Transitivity.
- j.u.c. additions ([package summary](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/util/concurrent/package-summary.html#MemoryVisibility)): placing an object in a concurrent collection happens-before access/removal in another thread; submitting a `Runnable` to an `Executor` happens-before its execution; `Semaphore.release` before a later `acquire`.

**Data race**: "two conflicting accesses that are not ordered by a happens-before relationship". Programs without data races behave as if sequentially consistent (SC-DRF; Shipilev's explanation).

## Release/acquire intuition

Shipilev: unlock and volatile write are "release"; lock and volatile read are "acquire". Ordering that is guaranteed: `some writes → volatile write → volatile read → some reads`. A write placed *after* the volatile write is **not** published by it.

```java
class Holder {
    int a; int b;                 // plain
    volatile boolean ready;
    void writer() { a = 1; b = 2; ready = true; }          // a,b published by ready
    void reader() { if (ready) { use(a, b); } }            // guaranteed to see 1, 2
}
```

## Final fields and safe publication (§17.5)

- A thread that sees an object only after construction finishes is guaranteed to see its `final` fields correctly (and objects reachable through them at least as fresh), even if the reference was passed by a data race.
- Rule: set finals in the constructor; do not let `this` escape before the constructor ends.
- The JSR-133 FAQ adds that you still "typically need to use synchronization" when you want to ensure other threads see the *object* correctly in general. Reconciling that wording with §17.5 for fully-immutable objects was not resolved in this review; safe default: publish through a volatile/final field, a lock, or a concurrent collection.
- Safe publication options: static initializer, `volatile`/`AtomicReference`, `final` field of a properly constructed object, guarded by a lock, or a concurrent collection / executor handoff.

## Double-checked locking

JSR-133 FAQ: the pre-1.5 idiom fails; "making the instance field volatile will 'fix' the problems with double-checked locking". It also notes brief synchronization "gotten a LOT less expensive". Prefer eager initialization, an initialization-on-demand holder class (relies on class-initialization locking, JLS §12.4.2 — not re-verified here), or a plain lock.

```java
private volatile Resource instance;                // volatile is mandatory
Resource get() {
    Resource r = instance;
    if (r == null) {
        synchronized (this) {
            r = instance;
            if (r == null) instance = r = new Resource();
        }
    }
    return r;
}
```

Holder idiom blocking inside a class initializer can pin virtual threads (JEP 491 future work list).

## Atomicity facts (§17.6, §17.7)

- No word tearing for byte/array elements or fields.
- Non-volatile `long`/`double` writes "treated as two separate writes"; "Writes and reads of volatile long and double values are always atomic"; reference reads/writes are always atomic.
- `volatile` does not make `x++`, check-then-act, or read-modify-write atomic.

## VarHandle access modes

[VarHandle Javadoc](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/invoke/VarHandle.html), ladder from weakest to strongest:

| Mode | Methods | Guarantee (Javadoc) |
|---|---|---|
| Plain | `get/set` | bitwise atomic only for references and primitives ≤ 32 bits; no ordering constraints for other threads |
| Opaque | `getOpaque/setOpaque` | bitwise atomic; coherent per variable; "no assurance of memory ordering effects with respect to other threads" |
| Acquire/Release | `getAcquire/setRelease` | acquire reads (and later accesses) ordered after matching release writes (and earlier accesses) |
| Volatile | `getVolatile/setVolatile`, `compareAndSet` | totally ordered; "compatible with memory_order_seq_cst" |

`weakCompareAndSet*` "may fail spuriously". Mixed-mode access: "extreme care should be taken since the Java Memory Model may permit surprising results." Use these only in library code with jcstress coverage (see `java-concurrency-verification`); application code should stay with `volatile`, locks and atomics.

## Cookbook barrier notes (non-normative)

Volatile store followed by volatile load needs StoreLoad; normal store before volatile store needs StoreStore; the final-field freeze needs `StoreStore` between the field write and publication of the reference. These are implementer recipes, not rules application code should code to.
