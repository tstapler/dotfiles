---
name: jvm-diagnosis
description: Measurement-first workflow for diagnosing Java/JVM performance problems — pick the right tool (jcmd, JFR, async-profiler, JMH, GC logs, thread dumps) by symptom, then classify CPU, allocation/GC, lock, thread-pool, I/O, native-memory, and virtual-thread problems. Use when a Java service is slow, CPU-bound, GC-bound, blocked, leaking, or when someone proposes an optimization without a profile or benchmark. Hands off to jfr-profiling (collapsed-stack workflow) and jvm-performance (code fixes).
---

# JVM Diagnosis: Measure First, Then Fix

Entry point for "this Java thing is slow / uses too much memory / hangs". It chooses the tool and classifies the bottleneck; it does not repeat the existing skills.

| Need | Skill |
|---|---|
| Collect JFR via Gradle, convert to collapsed stacks, A/B diff | `jfr-profiling` |
| Known hotspot → concrete code change (boxing, GC flags, JIT blockers, JDBC) | `jvm-performance` |
| Shared-state design, locks vs atomics vs snapshots | `java-concurrency` |
| Race / visibility bugs, jcstress, Error Prone, SpotBugs, RacerD | `java-concurrency-verification` |
| Tool commands, flags, JDK-version differences | [references/tool-commands.md](references/tool-commands.md) |
| Virtual-thread pinning/scheduler | [references/virtual-threads.md](references/virtual-threads.md) |
| JMH rules and harness | [references/jmh.md](references/jmh.md) |
| CI tiers and regression gates | [references/ci.md](references/ci.md) |

---

## The Rule: Profile or Benchmark Before You Optimize

> **No optimization without evidence of where time/memory goes, and no "it's faster" claim without a benchmark that survives the JMH rules.**

1. **State the symptom with a number** — p99 latency, CPU%, allocation rate, pause time, RSS. "Feels slow" is not a symptom.
2. **Reproduce under realistic load** — profile production-shaped traffic; a unit-test profile finds unit-test hotspots.
3. **Profile first, change one thing, re-measure.** Revert changes that don't move the number.
4. **Micro-optimizations need JMH**, not `System.nanoTime()` around a loop (see jmh reference). Hand-rolled timing is defeated by JIT warmup, dead-code elimination and constant folding (JMH samples 08, 10, 11, 12 — cited in the reference).
5. **Check the tool can see the problem.** JFR's `ExecutionSample` records only threads running Java code ([JEP 509](https://openjdk.org/jeps/509)); a mostly-blocked service looks idle in a CPU profile. That means "the profile is empty", not "nothing is wrong".

Anti-patterns: tuning GC flags before reducing allocation; swapping `synchronized` for `StampedLock` without a lock profile; adding a cache before knowing the hit-rate math; "optimizing" cold code; comparing benchmark runs from different machines/JDKs.

---

## Step 1 — Classify the Symptom

```
What does the dashboard / the box show?
│
├── High CPU, threads RUNNABLE ─────────────► CPU profile (§ CPU)
├── Low CPU, high latency / timeouts ───────► Waiting: wall-clock + lock + I/O (§ Blocked)
├── Long or frequent GC pauses, high alloc ─► GC logs + allocation profile (§ Alloc/GC)
├── Heap grows, never shrinks, OOM ─────────► Leak: histogram diffs, OldObjectSample (§ Leak)
├── RSS >> heap ────────────────────────────► Native memory: NMT / async nativemem (§ Native)
├── Throughput flat as load rises ──────────► Pool/lock saturation (§ Pools)
├── Virtual-thread service stalls ──────────► references/virtual-threads.md
├── Slow only right after start ────────────► JIT warmup; check Compiler.queue, CodeCache
└── Nothing obvious ────────────────────────► Take JFR (profile settings) for 2–5 min under load, `jfr summary`, then follow the biggest event class
```

---

## Step 2 — Pick the Tool

| Question | First tool | Why / limit |
|---|---|---|
| What is the process doing right now? | `jcmd <pid> Thread.print -l` (several dumps, seconds apart) | Medium impact per the man page (scales with thread count); omits virtual threads — use `Thread.dump_to_file -format=json` for those |
| Low-overhead always-on evidence | **JFR** (`jcmd <pid> JFR.start settings=profile ...`) | Built into JDK 11+; designed for low overhead (`default` settings; `profile` samples more — measure it); samples only running Java threads (JDK ≤24 caveats in reference) |
| CPU with native/kernel frames, waits, locks, allocation, native memory | **async-profiler** (`asprof`) | Not an OpenJDK tool; needs perf_events or `-e ctimer`; run as the JVM's user; see container notes in reference |
| Where is *waiting* time? | `asprof -e wall -t`, JFR `jdk.JavaMonitorEnter`/`jdk.ThreadPark`/`jdk.SocketRead` | Wall mode samples all threads, including sleeping and blocked |
| Allocation by site | JFR `jdk.ObjectAllocationSample` or `asprof -e alloc` | Sampled — fine for ranking, not for exact counts. JMH `-prof gc` for B/op in a microbenchmark |
| GC behaviour | `-Xlog:gc*` log, JFR `jdk.GarbageCollection` | Log first; flags last |
| Heap contents | `jcmd <pid> GC.class_histogram` (diff two) then `GC.heap_dump` | **High impact**; forces full GC unless `-all` |
| Off-heap growth | `-XX:NativeMemoryTracking=summary` + `VM.native_memory` | Must be enabled at JVM start |
| Is change X really faster? | **JMH** | Only valid for isolated code; confirm in system-level load test too |

Exact commands and flags: [references/tool-commands.md](references/tool-commands.md).

---

## Step 3 — Diagnose by Class

### CPU
1. `JFR.start settings=profile` (10 ms sampling) for 2–5 min, or `asprof -d 60 -f cpu.html <pid>`.
2. Convert to collapsed stacks and rank leaf frames → `jfr-profiling`.
3. Top self-time frame decides the next step: your code → algorithm/data structure; `String.format`/regex/serialization → look for repeated work; `Unsafe.park`/`Object.wait` is *not* CPU; GC threads in the profile → alloc/GC branch.
4. Inlining-sensitive results need `-XX:+UnlockDiagnosticVMOptions -XX:+DebugNonSafepoints` when async-profiler attaches at runtime (otherwise simple inlined methods vanish — async-profiler Troubleshooting doc).

### Allocation / GC
1. Enable GC log: `-Xlog:gc*:file=gc.log` (unified logging; replaces `-Xloggc`).
2. Compute allocation rate and promotion rate from the log; read pause distribution, not the average.
3. Rank allocation sites (JFR allocation samples or `asprof -e alloc`). Fix the top site first → `jvm-performance/references/allocation-gc-pressure.md`.
4. Only then touch collector/heap flags → `jvm-performance/references/gc-configuration.md`. Oracle's guidance is to size heap/generations before switching collectors.
5. Containers: default max heap is 25% of container RAM (`-XX:MaxRAMPercentage`); a "tiny heap" is often just this default.

### Leak (heap grows)
1. `GC.class_histogram` twice, minutes apart under steady load; diff by class.
2. JFR `jdk.OldObjectSample` with `path-to-gc-roots=true` on `JFR.dump` (spelling per JDK 26 `jcmd help`; check `jcmd <pid> help JFR.dump` on yours) shows what retains sampled objects.
3. Only if needed: `GC.heap_dump -gz=1` and open in a heap analyzer. Large pause + disk cost; do it on one instance drained from traffic.
4. Check unbounded caches, listeners never removed, `ThreadLocal` in pooled threads, `ClassLoader` leaks (Metaspace).

### Native memory (RSS ≫ heap)
`-XX:NativeMemoryTracking=summary` at start, `VM.native_memory baseline`, later `summary.diff`. Direct buffers, thread stacks, code cache, Metaspace and malloc arenas appear there; JNI/third-party native libraries do not — use `asprof -e nativemem` for those.

### Blocked (low CPU, high latency)
1. Three thread dumps 5 s apart. Classify with `Thread.State` semantics: many `BLOCKED` on one monitor → monitor contention; many `WAITING` in `LockSupport.park` under a `ReentrantLock`/`Semaphore`/queue → j.u.c. contention (use `Thread.print -l` to find owners); many `RUNNABLE` in `socketRead0` → waiting on the network (`RUNNABLE` includes OS-blocked I/O).
2. Confirm with events: `jdk.JavaMonitorEnter`, `jdk.ThreadPark`, `jdk.SocketRead` (thresholds in reference — JDK 21 defaults drop reads < 20 ms).
3. Fix categories: shrink critical sections, never hold a lock across I/O, change the structure (→ `java-concurrency`), or fix the slow dependency.

### Pools
Throughput plateaus + queue depth rising + CPU low → pool too small or tasks blocking inside it. Check active/queued counts (JMX / metrics), look for tasks that block on other tasks in the same pool (starvation deadlock), and `CompletableFuture` chains running on `ForkJoinPool.commonPool()` doing blocking I/O (inferred risk: the Javadoc only says async methods without an executor use the common pool).

### Virtual threads
See [references/virtual-threads.md](references/virtual-threads.md). Short form: JDK 21–23 `synchronized` pins the carrier; JDK 24+ ([JEP 491](https://openjdk.org/jeps/491)) removes that, leaving native-frame/class-init pinning. Never pool virtual threads; bound concurrency with `Semaphore`.

---

## Step 4 — Verify the Fix

1. Re-run the **same** load and capture the same metric; report before/after with units.
2. For code-level claims, add a JMH benchmark (fork ≥ 1, `-prof gc` for allocation claims) and keep it only if it will be run again.
3. Check the neighbours: lower CPU but higher p99? Lower allocation but more lock hold time?
4. Record tool, JDK version, flags and command in the PR — numbers without that context rot.

---

## Tool Limitations (read before trusting a result)

- **JFR sampling** is sampling: ~20 ms default period (10 ms `profile`), a subset of threads per tick, Java frames only for `ExecutionSample`. Short recordings (≈1 min) are least accurate (JEP 509 text). JDK 25 adds cooperative sampling ([JEP 518](https://openjdk.org/jeps/518)) that still "does not entirely avoid safepoint bias", plus experimental Linux-only `jdk.CPUTimeSample` (JEP 509).
- **async-profiler** avoids safepoint bias but is third-party, uses internal JVM interfaces (JEP 509 calls such interfaces inherently unsafe), and in containers `perf_event_open` is blocked by default Docker seccomp → use `-e ctimer` (no kernel stacks) or adjust the seccomp profile.
- **jcmd** must run as the same user as the JVM on the same host/container; `Thread.print` impact is "Medium", heap dump/histogram "High" per the man page.
- **Heap dumps and class histograms** pause the app; never run them on the only healthy instance.
- **JMH results** apply to that JVM, hardware and input; they are not production numbers.
- **Version drift**: JFR event defaults, `jcmd` command sets and pinning behaviour differ across JDK 21/24/25 — see the version matrix in the reference.

---

## Pitfalls

- Reading a JFR CPU flamegraph for a blocked service and concluding "nothing is hot".
- Comparing a "before" profile on JDK 21 with an "after" on JDK 25.
- Profiling with debug logging, tracing, or a profiler agent that changes the timing you're measuring.
- Declaring a lock "contended" from one thread dump; sample repeatedly or use lock events.
- Tuning `-Xmx` in containers without checking `MaxRAMPercentage` and non-heap usage.
- Treating a benchmark delta inside run-to-run noise as a win (JMH reports error bars; use them).
