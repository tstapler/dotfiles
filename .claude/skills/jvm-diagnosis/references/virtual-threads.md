# Virtual Threads: Diagnosis

Sources: [JEP 444](https://openjdk.org/jeps/444) (JDK 21), [JEP 491](https://openjdk.org/jeps/491) (JDK 24), [JDK 21 virtual-threads guide](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html).

## Is a virtual-thread problem even likely?

Virtual threads help tasks that spend most time blocked; the guide says they "aren't intended for long-running CPU-intensive operations", and the scheduler does not time-slice. CPU-bound work needs a CPU profile, not virtual threads.

## Pinning by JDK version

| JDK | `synchronized` pins carrier? | Still pins |
|---|---|---|
| 21–23 | Yes — a virtual thread blocking inside `synchronized` (or a native/foreign frame) holds its carrier | native method / foreign function frames |
| 24+ | No (JEP 491) | native frames that call back into Java which then blocks; blocking during class loading / in a class initializer (listed under JEP 491 "Future Work") |

JEP 444 on severity: pinning "does not make an application incorrect, but it might hinder its scalability"; the scheduler does not compensate by growing parallelism. Fix only *frequent, long-lived* pinning: replace `synchronized` that guards slow I/O with `ReentrantLock` (JDK 21–23). No need to touch infrequent or in-memory-only `synchronized`.

## Detect

```sh
# JDK 21-23 only (removed in 24; setting it then has no effect)
java -Djdk.tracePinnedThreads=full ...     # or =short

# Any version: JFR event (enabled by default, 20 ms threshold)
jcmd <pid> JFR.start settings=profile filename=/tmp/vt.jfr duration=2m
jfr print --events jdk.VirtualThreadPinned --stack-depth 20 /tmp/vt.jfr
jfr print --events jdk.VirtualThreadSubmitFailed /tmp/vt.jfr

# Thread dump including virtual threads
jcmd <pid> Thread.dump_to_file -format=json /tmp/dump.json

# JDK 25 man page only
jcmd <pid> Thread.vthread_scheduler
jcmd <pid> Thread.vthread_pollers
```

- Traditional `Thread.print` omits virtual threads. The JSON dump omits locks/monitors. `ThreadMXBean.findDeadlockedThreads()` does not find deadlocks among virtual threads (JEP 444).
- Carrier saturation signs: `jdk.VirtualThreadPinned` events, `jdk.VirtualThreadSubmitFailed`, scheduler output on JDK 25.

## Scheduler knobs

- `-Djdk.virtualThreadScheduler.parallelism=N` (default: available processors); `-Djdk.virtualThreadScheduler.maxPoolSize=N` bounds temporary parallelism expansion (JEP 491 states a default limit of 256). Some blocking (e.g. many filesystem operations, `Object.wait()`) temporarily expands parallelism rather than unmounting (JEP 444).
- Change these only after measuring; they are system-wide and affect all virtual threads.

## Guidelines (JEP 444)

1. **Never pool virtual threads**; create one per task: `Executors.newVirtualThreadPerTaskExecutor()`.
2. **Limit concurrency with a `Semaphore`**, not a pool:
   ```java
   private static final Semaphore DB_PERMITS = new Semaphore(10);
   DB_PERMITS.acquire();
   try { return query(); } finally { DB_PERMITS.release(); }
   ```
3. **ThreadLocal as a cache of costly objects is an anti-pattern** with many virtual threads; `-Djdk.traceVirtualThreadLocals=true` prints a stack trace when one is set. Prefer passing state explicitly or `ScopedValue` (final in JDK 25 per JEP 506 — verify availability on your JDK).
4. Don't hold locks across blocking I/O — still true on JDK 24+ because it serializes callers (see `java-concurrency`).
5. Use `jdk.VirtualThreadPinned`/dumps to *find* pinning before "fixing" it.

## Not documented

StampedLock/`ReentrantReadWriteLock` behaviour specific to virtual threads is not described in their Javadoc (reviewed 2026-12); treat claims about it as unverified.
