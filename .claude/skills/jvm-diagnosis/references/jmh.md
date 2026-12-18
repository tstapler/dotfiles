# JMH: Rules for Valid Microbenchmarks

Sources: [JMH README](https://github.com/openjdk/jmh/blob/master/README.md), [official samples](https://github.com/openjdk/jmh/tree/master/jmh-samples/src/main/java/org/openjdk/jmh/samples), [CLI options source](https://github.com/openjdk/jmh/blob/master/jmh-core/src/main/java/org/openjdk/jmh/runner/options/CommandLineOptions.java). Latest on Maven Central when checked: 1.37.

**Use JMH only for isolated code questions** ("is this parser faster than that one?"). For service latency or throughput use a load test plus a profile. Never trust JMH numbers as production numbers.

Official sources have no single sentence forbidding `main()` + `System.nanoTime()` loops. The argument is assembled from the samples below: dead-code elimination, constant folding, loop merging, profile pollution, warmup.

## Rules (each tied to a sample)

| Rule | Why | Sample |
|---|---|---|
| Return the result or `Blackhole.consume` it | Compilers remove unused computations ("Dead-Code Elimination") | `JMHSample_08_DeadCode`, `_09_Blackholes` |
| Read inputs from non-`final` `@State` fields | Otherwise "constant-folding" computes the answer at compile time | `_10_ConstantFold` |
| No manual loops in `@Benchmark`; use `@OperationsPerInvocation` if unavoidable | Iterations merge; "the larger the repetitions count, the lower the perceived cost" | `_11_Loops`, `_34_SafeLooping` |
| Keep forking on (`@Fork(≥1)`, default); never `-f 0` for real numbers | Without forks "different tests can mix their profiles together"; JMH warns disabling forking harms reliability | `_12_Forking` |
| Declare `@State(Scope.Thread/Benchmark/Group)` for data | Controls sharing across benchmark threads | `_03_States` |
| Parameterize sizes with `@Param` | Cost often changes shape with input size | `_27_Params` |
| Run from the CLI jar, not the IDE | "uncontrolled environment" (README) | README |
| Report mean ± error across forks | Run-to-run variance is real | `_13_RunToRun` |

## Minimal benchmark

```java
@BenchmarkMode(Mode.AverageTime)
@OutputTimeUnit(TimeUnit.NANOSECONDS)
@State(Scope.Thread)
@Warmup(iterations = 5, time = 1)
@Measurement(iterations = 10, time = 1)
@Fork(3)
public class ParseBench {
    @Param({"16", "1024"}) int size;
    String input;                                  // non-final state field

    @Setup public void setup() { input = "x".repeat(size); }

    @Benchmark public int parse() { return Parser.parse(input); }   // returned => consumed
}
```

## Running

```sh
# Maven archetype (README's recommended setup)
mvn archetype:generate -DinteractiveMode=false -DarchetypeGroupId=org.openjdk.jmh \
  -DarchetypeArtifactId=jmh-java-benchmark-archetype -DgroupId=org.sample -DartifactId=bench -Dversion=1.0

java -jar target/benchmarks.jar ParseBench -wi 5 -i 10 -f 3 -rf json -rff result.json
java -jar target/benchmarks.jar -lprof          # list profilers
java -jar target/benchmarks.jar ParseBench -prof gc          # alloc B/op, GC counts
java -jar target/benchmarks.jar ParseBench -prof stack       # crude thread-stack sampler
java -jar target/benchmarks.jar ParseBench -prof perfasm -f 1   # Linux; assembly hot spots
java -jar target/benchmarks.jar ParseBench -prof async:help     # print async-profiler wrapper options
```

Options (from `CommandLineOptions.java`): `-wi/-i` warmup/measurement iterations, `-w/-r` time per iteration, `-f` forks, `-t` threads, `-bm` mode, `-tu` unit, `-p name=value`, `-e` exclude, `-prof`, `-jvmArgs`, `-rf` format, `-rff` file.

Gradle: the community plugin `me.champeau.jmh` ([README](https://github.com/melix/jmh-gradle-plugin/blob/master/README.adoc), not an OpenJDK project) provides `./gradlew jmh --jmhArgs="-wi 5 -i 10"` and a `jmhJar` task. Use it only if the project already uses Gradle; do not add it solely for a demo.

## Profilers

- JMH ships `gc`, `stack`, `cl`, `comp`, `perf`, `perfnorm`, `perfasm` (Linux), `xperfasm` (Windows), `dtraceasm` (macOS), `async` — per `JMHSample_35_Profilers` and `AsyncProfiler.java` in the source tree. The sample says these are "not the substitute for full-fledged external profilers".
- `-prof async` needs the async-profiler native library (`libPath=`). The exact option string is not given in an official doc; run `-prof async:help`.
- `-prof gc` is the right tool for "this change allocates less" claims; compare `gc.alloc.rate.norm` (B/op).

## Reading results

- Compare means only when confidence intervals do not overlap and the same JDK/hardware/flags were used.
- Suspiciously fast (sub-nanosecond) = dead-code elimination or constant folding; fix before believing.
- Benchmarks on shared CI runners are noisy — see [ci.md](ci.md).
