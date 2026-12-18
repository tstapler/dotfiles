# Tool Commands and Version Notes

Commands are quoted from the docs linked per section. JDK differences are called out; verify with `jcmd <pid> help` on the target JVM.

## jcmd

Source: [jcmd man page (JDK 21)](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html), [JDK 25](https://docs.oracle.com/en/java/javase/25/docs/specs/man/jcmd.html), [diagnostic tools guide](https://docs.oracle.com/en/java/javase/21/troubleshoot/diagnostic-tools.html).

Run on the same machine, as the same effective user as the target JVM. Oracle suggests jcmd over `jstack`/`jmap`/`jinfo`. The man page lists an **Impact** per command.

| Goal | Command | Impact |
|---|---|---|
| List JVMs | `jcmd -l` | — |
| Thread dump with j.u.c locks | `jcmd <pid> Thread.print -l` | Medium |
| Dump incl. virtual threads | `jcmd <pid> Thread.dump_to_file -format=json /tmp/dump.json` | Medium |
| Heap summary | `jcmd <pid> GC.heap_info` | Medium |
| Class histogram | `jcmd <pid> GC.class_histogram` (`-all` includes unreachable; otherwise full GC first) | High |
| Heap dump | `jcmd <pid> GC.heap_dump -gz=1 /tmp/heap.hprof.gz` | High |
| Flags | `jcmd <pid> VM.flags -all` | — |
| Native memory | `jcmd <pid> VM.native_memory baseline`, later `summary.diff` / `detail.diff` | Medium |
| JIT queue / code cache | `jcmd <pid> Compiler.queue`, `Compiler.codecache` | — |

Notes:
- `Thread.print` does **not** include virtual threads ([JEP 444](https://openjdk.org/jeps/444)). The JSON dump has no monitor/lock info and does not pause the app.
- `Thread.dump_to_file` is missing from the JDK 21 man page but is documented for 21 in JEP 444 and the [JDK 21 virtual-threads guide](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html). The guide spells the format `text`, the JDK 25 man page `plain` — try both.
- `JFR.view`, `Thread.vthread_scheduler` and `Thread.vthread_pollers` appear in the JDK 25 man page, not the 21 one.
- NMT needs `-XX:NativeMemoryTracking=summary|detail` at JVM start (default off). That it cannot be enabled later is inferred, not quoted.

## JFR

Source: jcmd man pages above, [jfr man page](https://docs.oracle.com/en/java/javase/25/docs/specs/man/jfr.html).

```sh
# attach to a running JVM, profile settings (10 ms sampling), 3 minutes
jcmd <pid> JFR.start name=diag settings=profile duration=3m filename=/tmp/diag.jfr

# continuous low-overhead ring buffer; dump the last 15 min on demand
java -XX:StartFlightRecording:disk=true,maxage=6h,settings=default -XX:FlightRecorderOptions=repository=/tmp ...
jcmd <pid> JFR.dump name=1 begin=-15m filename=/tmp/last15m.jfr

jcmd <pid> JFR.check verbose=true
jcmd <pid> JFR.stop name=diag          # data is discarded unless a filename was set at start or is passed here

# override a single event setting
jcmd <pid> JFR.start settings=profile jdk.ThreadPark#threshold=5ms filename=/tmp/park.jfr
```

Reading a recording:

```sh
jfr summary diag.jfr                         # which events exist and their counts
jfr view hot-methods diag.jfr                # JDK 21+; `jfr --help view` lists views
jfr print --events jdk.GarbageCollection --stack-depth 10 diag.jfr
jfr scrub --exclude-events 'jdk.*Socket*' diag.jfr clean.jfr   # before sharing
```

Event map and defaults (from the `default.jfc` / `profile.jfc` files at the JDK `jdk-21-ga` and `jdk-25-ga` tags in [openjdk/jdk](https://github.com/openjdk/jdk/tree/master/src/jdk.jfr/share/conf/jfr)):

| Problem | Events | Default threshold (JDK 21 → 25) |
|---|---|---|
| CPU (Java) | `jdk.ExecutionSample` | 20 ms (profile 10 ms) |
| CPU (native) | `jdk.NativeMethodSample` | 20 ms |
| CPU time, Linux, experimental | `jdk.CPUTimeSample` (JDK 25, off by default, [JEP 509](https://openjdk.org/jeps/509)) | throttle 500/s |
| Allocation | `jdk.ObjectAllocationSample` | throttle 150/s (profile 300/s) |
| GC | `jdk.GarbageCollection`, `jdk.GCPhasePause`, `jdk.GCHeapSummary` | enabled |
| Monitor / park | `jdk.JavaMonitorEnter`, `jdk.JavaMonitorWait`, `jdk.ThreadPark` | 20 ms (profile 10 ms) |
| I/O | `jdk.SocketRead/Write`, `jdk.FileRead/Write` | **20 ms on 21; 1 ms + 100/s throttle on 25** |
| Virtual threads | `jdk.VirtualThreadPinned` (20 ms), `jdk.VirtualThreadSubmitFailed` | enabled; Start/End off |
| Leaks | `jdk.OldObjectSample` (+ `path-to-gc-roots=true` on start/dump; JDK 21 man page spells it `path-to-gc-root` — confirm with `jcmd <pid> help JFR.dump`) | enabled, no stack in default |
| Safepoints | `jdk.SafepointBegin/End` | 10 ms |
| Method timing, JDK 25 | `jdk.MethodTiming`, `jdk.MethodTrace` ([JEP 520](https://openjdk.org/jeps/520)) | needs explicit `filter` |

JDK 25 sampling: [JEP 518](https://openjdk.org/jeps/518) cooperative sampler; its text says the approach "does not entirely avoid safepoint bias". JEP 509 says the older sampler only samples threads executing Java code, may miss samples silently, and is less accurate on ~1-minute recordings.

## async-profiler

Source: [README](https://github.com/async-profiler/async-profiler), [docs/](https://github.com/async-profiler/async-profiler/tree/master/docs) (GettingStarted, ProfilingModes, ProfilerOptions, Troubleshooting, ProfilingInContainer). Third-party; Linux and macOS builds; not part of the JDK.

```sh
asprof -d 30 -f cpu.html <pid>                        # CPU flamegraph (.html selects flamegraph)
asprof -e wall -t -i 50ms -f wall.html <pid>          # all threads incl. sleeping/blocked, per-thread
asprof -e lock -t --lock 5ms -f lock.html <pid>       # contended monitors/j.u.c. locks
asprof -e alloc --alloc 2m -f alloc.html <pid>        # TLAB-sampled allocations
asprof start -e nativemem -f app.jfr <pid>            # malloc/free tracking
jfrconv --total --nativemem --leak app.jfr leak.html  # leak report
asprof -e cpu,alloc,lock -f profile.jfr <pid>         # several events, one JFR
asprof -e ctimer -d 30 -f cpu.html <pid>              # no perf_events needed (no kernel stacks)
asprof --loop 1h -f /var/log/profile-%t.jfr <pid>     # continuous; keep timestamp in the name
```

- Output `-o collapsed` gives the format used by `jfr-profiling`; `-o jfr` for JFR tooling; `--jfrsync <config>` merges regular JFR events with async-profiler execution samples.
- **Startup**: when attaching at runtime also set `-XX:+UnlockDiagnosticVMOptions -XX:+DebugNonSafepoints` on the target JVM, or simple inlined methods are missing (Troubleshooting doc).
- **perf_events**: non-root kernel stacks need `kernel.perf_event_paranoid=1` and `kernel.kptr_restrict=0`. If unavailable (paranoid ≥ 2, seccomp, VM without PMU, WSL) use `-e ctimer`.
- **Containers**: Docker's default seccomp blocks `perf_event_open`; options are a custom seccomp profile / `--security-opt seccomp=unconfined`, `--fdtransfer`, or `-e ctimer`. The output file is written *by the target JVM*, so the `-f` path must exist and be writable inside the container.
- Attach requires the same user/group as the JVM, a surviving `/tmp/.java_pid<N>` socket, and no `-XX:+DisableAttachMechanism`.
- `-e itimer` is not covered in the current async-profiler docs reviewed (only `ctimer`); don't rely on it without checking `asprof --help`.

## GC logging and flags

Source: [`java` man page](https://docs.oracle.com/en/java/javase/21/docs/specs/man/java.html), [GC tuning guide](https://docs.oracle.com/en/java/javase/21/gctuning/available-collectors.html).

```sh
-Xlog:gc*:file=gc.log:uptime,level,tags         # replaces -Xloggc
-Xlog:gc*,safepoint:file=gc.log                  # composed from the documented syntax
-Xlog:os+container=trace                         # container detection
-XX:MaxRAMPercentage=75 -XX:ActiveProcessorCount=4
```

- Collector choice per Oracle's guide: Parallel for throughput where pauses of ≥1 s are acceptable; G1 (default on most hardware) when response time matters; ZGC for low latency ("under a millisecond" max pauses). Tune heap/generation sizes first.
- Generational ZGC: JDK 21 `-XX:+UseZGC -XX:+ZGenerational` ([JEP 439](https://openjdk.org/jeps/439)); default from JDK 23 ([JEP 474](https://openjdk.org/jeps/474)). Generational Shenandoah is a product feature in JDK 25 ([JEP 521](https://openjdk.org/jeps/521)).
- `MaxRAMPercentage` default is **25%**.

## Version availability

| JDK | Relevant |
|---|---|
| 11 | JFR in OpenJDK ([JEP 328](https://openjdk.org/jeps/328)) |
| 14 | JFR event streaming ([JEP 349](https://openjdk.org/jeps/349)) |
| 21 | Virtual threads final; `jfr view`; I/O event threshold 20 ms |
| 23 | Generational ZGC default |
| 24 | `synchronized` no longer pins; `jdk.tracePinnedThreads` removed ([JEP 491](https://openjdk.org/jeps/491)) |
| 25 | `jdk.CPUTimeSample`, cooperative sampling, method timing/tracing, I/O threshold 1 ms |
| 8 / 17 | Not verified from primary sources in this pass |
