# Concurrency Tests: jcstress, Lincheck, Stress, Waiting

Verified 2026-12-18 via a page-summarizing fetch tool for most items; re-open sources before quoting.

## jcstress

Source: [openjdk/jcstress](https://github.com/openjdk/jcstress). "The experimental harness and a suite of tests to aid the research in the correctness of concurrency support in the JVM, class libraries, and hardware." Build needs JDK 11+; compiling all tests needs JDK 17+.

Each `@Actor` runs in its own thread against a shared `@State`; `*_Result` classes carry observed values; `@Outcome(id=...)` grades each. Official sample style ([BasicJMM_01_DataRaces](https://raw.githubusercontent.com/openjdk/jcstress/master/jcstress-samples/src/main/java/org/openjdk/jcstress/samples/jmm/basic/BasicJMM_01_DataRaces.java)):

```java
@JCStressTest
@Outcome(id = "null",                   expect = ACCEPTABLE, desc = "Not seeing the object yet")
@Outcome(id = "class java.lang.Object", expect = ACCEPTABLE, desc = "Seeing the object, valid class")
@Outcome(                               expect = FORBIDDEN,  desc = "Other cases are illegal")
@State
public class BasicJMM_01_DataRaces {
    Object o;
    @Actor public void writer() { o = new Object(); }
    @Actor public void reader(L_Result r) {
        Object lo = o;
        r.r1 = (lo != null) ? lo.getClass() : null;
    }
}
```

Grading (`Expect` enum): `ACCEPTABLE`, `ACCEPTABLE_INTERESTING` (highlighted in reports), `FORBIDDEN` ("Should never be present"), `UNKNOWN` (internal, don't use). `@Arbiter` runs after all actors and sees all their effects — use it to read final state.

Applying it to a publication idiom: a snapshot swap (`volatile Table current`) test has one writer actor that builds a table and stores it, one reader actor that loads it and checks both fields; forbid an outcome where the reader sees the reference but a stale field. Make the field non-volatile first to confirm the test *can* fail on your hardware; if it never fails, that proves nothing (see below).

Running:

```sh
# official Maven archetype
mvn archetype:generate -DinteractiveMode=false -DarchetypeGroupId=org.openjdk.jcstress \
  -DarchetypeArtifactId=jcstress-java-test-archetype -DgroupId=org.sample -DartifactId=test -Dversion=1.0
cd test && mvn clean verify
java -jar target/jcstress.jar -h                       # ALWAYS check options for your version
java -jar target/jcstress.jar -t 'MyTest.*' -tb 10m    # regexp selector + time budget
```

- **Version conflict**: the README still shows `-m quick`, but current `Options.java` says `-m` is deprecated/unsupported ("please use -tb"), and `-tb` accepts s/m/h/d suffixes ([Options.java](https://raw.githubusercontent.com/openjdk/jcstress/master/jcstress-core/src/main/java/org/openjdk/jcstress/Options.java)). `-m default|tough` appears in no source reviewed. Pin the version and run `-h`.
- Other options from source: `-t` test regexp, `-v` verbose, `-c` CPU count, `-l` list tests, `-r` report destination, `-jvmArgs`, `-hs` heap MB per fork.
- Gradle: the official README does not mention Gradle. A community plugin exists (`io.github.reyerizo.gradle.jcstress`, **unofficial**, [repo](https://github.com/reyerizo/jcstress-gradle-plugin)). Prefer a small separate Maven/Gradle module that builds the jcstress jar, and add a plugin only if the project already standardizes on Gradle.
- Samples to read: `jcstress-samples/.../samples/{api,jmm,primitives,problems}`; `jmm/basic` has `BasicJMM_01_DataRaces` … `_10_OOTA` (access atomicity, word tearing, coherence, causality, finals, benign races).

Limitations:
- Probabilistic; results depend on CPU, sample counts and JIT. Longer runs strongly recommended (README).
- Multi-core need is inferred (actors need hardware threads to interleave), not stated in the README.
- Too slow for per-PR; schedule nightly (see [ci.md](ci.md)).
- Tests the *memory model behaviour*, not your whole system; keep tests tiny (2–3 actors).

## Lincheck (schedule-controlled)

Source: [JetBrains/lincheck](https://github.com/JetBrains/lincheck), [guide](https://kotlinlang.org/docs/lincheck-guide.html). "Deterministic and robust concurrent tests on JVM." Model-checking mode "controls scheduling by inserting explicit thread switch instructions" at synchronization points and shared memory accesses, giving a **reproducible interleaving trace**; stress mode lets the OS schedule ("executes each scenario multiple times"). Default check is linearizability. The documented examples are Kotlin; Java usage and minimum JDK were not verified.

```kotlin
// testImplementation("org.jetbrains.lincheck:lincheck:4.0")
@Test fun test() = Lincheck.runConcurrentTest {
    var counter = 0
    val t1 = thread { counter++ }
    val t2 = thread { counter++ }
    t1.join(); t2.join()
    assertEquals(2, counter)      // fails; prints the interleaving
}
// data structures: ModelCheckingOptions().check(this::class)  /  StressOptions().check(this::class)
```

Use it for queues, maps, counters, lease managers (check acquire/release/close-exactly-once). Model checking is bounded, not a proof.

## Deterministic vs stress-only

| Approach | Controls the schedule? |
|---|---|
| Lincheck model checking | Yes |
| Lincheck stress, jcstress, `@RepeatedTest`, parallel JUnit | No (OS/JIT decide) |
| Awaitility, `@Timeout` | Not a race finder at all |
| Thread-weaver, rr chaos mode | Not researched; don't recommend without checking |

## Awaitility

Source: [awaitility.org](https://www.awaitility.org/docs/usage/basics/). `testImplementation("org.awaitility:awaitility:4.4.0")` (version as documented at fetch time).

```java
await().atMost(5, SECONDS).until(() -> repo.size() == 1);
```

Defaults: 10 s timeout, 100 ms poll interval/delay ([defaults](https://www.awaitility.org/docs/usage/defaults/)); override with `-Dawaitility.defaultTimeout=PT5S`. Replace `Thread.sleep` waits with it; it helps flakiness, it does not find races.

## JUnit 5 guards

Sources: [timeouts](https://docs.junit.org/5.14.1/writing-tests/timeouts.html), [repeated tests](https://docs.junit.org/5.14.1/writing-tests/repeated-tests.html), [parallel execution](https://docs.junit.org/5.14.1/writing-tests/parallel-execution.html). JUnit 5 requires Java 8+ at runtime (the 5.14.1 docs); JUnit 6 requires 17+.

```java
@Timeout(value = 5, unit = TimeUnit.SECONDS)                         // fail a hang instead of wedging CI
@RepeatedTest(50) void noLostUpdates() { /* N threads × M increments; assert total */ }
// junit-platform.properties: junit.jupiter.execution.parallel.enabled=true
//                            junit.jupiter.execution.parallel.mode.default=concurrent
```

- `ThreadMode.SEPARATE_THREAD` behaves like `assertTimeoutPreemptively` and can cause side effects with thread-bound resources.
- Parallel execution flag alone is "only the first step"; guard shared state with `@ResourceLock`.
- A hand-rolled stress test must start all threads together (`CountDownLatch` start gate), join with timeout, and assert an *invariant* (sum, uniqueness), not "no exception".

## Virtual threads in tests

Docs give diagnostics rather than a test methodology ([guide](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html)): `-Djdk.tracePinnedThreads=full|short` (JDK 21–23), JFR `jdk.VirtualThreadPinned` (20 ms threshold), `jcmd <pid> Thread.dump_to_file -format=json`. See `jvm-diagnosis/references/virtual-threads.md`. Write tests with `Executors.newVirtualThreadPerTaskExecutor()` when production uses it; JDK 21–23 vs 24+ pinning behaviour differs.
