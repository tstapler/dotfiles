# Static Analysis for Concurrency

Add a tool only if it will run in CI and someone owns triage. Facts verified 2026-12-18 via a page-summarizing fetch tool; items marked INFERRED or UNVERIFIED were not confirmed against docs.

## Error Prone

Source: [bug patterns index](https://errorprone.info/bugpatterns), [install](https://errorprone.info/docs/installation), [flags](https://errorprone.info/docs/flags). Each check: `https://errorprone.info/bugpattern/<Name>`.

Concurrency-relevant checks and their default severity (from the index):

| Check | Default | What |
|---|---|---|
| `GuardedBy` | ERROR | unguarded access to `@GuardedBy` fields/methods |
| `Immutable` | ERROR | type annotated `@Immutable` isn't |
| `DeadThread` | ERROR | thread created but not started |
| `SynchronizeOnNonFinalField` | WARNING | sync on non-final field is unsafe |
| `DoubleCheckedLocking` | WARNING | DCL on non-volatile field |
| `WaitNotInLoop` | WARNING | `wait()` outside loop (spurious wakeups) |
| `LockNotBeforeTry` | WARNING | `lock()` not immediately followed by `try` releasing it |
| `NonAtomicVolatileUpdate` | WARNING | non-atomic update of a volatile |
| `StaticGuardedByInstance` | WARNING | static field write guarded by an instance lock |
| `UnsynchronizedOverridesSynchronized` | WARNING | |
| `ThreadPriorityCheck` | WARNING | relying on scheduler priority |
| `ThreadJoinLoop`, `ThreadLocalUsage`, `FutureReturnValueIgnored`, `ImmutableEnumChecker`, `JdkObsolete` | WARNING | |
| `ThreadSafe` | off by default (experimental); ERROR when enabled | `@ThreadSafe` type isn't |

`MutableConstantField` is an alias of `PreferredInterfaceType`, not a concurrency check. `UnlockMethod` / `GuardedByChecker` / `ThreadSafeChecker` were not found in the index text reviewed — don't cite them.

**Runtime requirement**: "must be run on JDK 21 or newer"; last versions for older JDKs: 2.10.0 (JDK 8), 2.31.0 (JDK 11), 2.42.0 (JDK 17); `--release` can still target older bytecode.

Gradle ([net.ltgt.errorprone](https://github.com/tbroyer/gradle-errorprone-plugin), external to Error Prone; minimum JDK/Gradle depend on the Error Prone version — read its README):

```kotlin
plugins { id("net.ltgt.errorprone") version "<plugin version>" }
dependencies { errorprone("com.google.errorprone:error_prone_core:$errorproneVersion") }
tasks.withType<JavaCompile>().configureEach {
    options.errorprone {
        error("GuardedBy", "SynchronizeOnNonFinalField", "DoubleCheckedLocking", "WaitNotInLoop")
    }
}
```
The plugin forks the compiler and passes the needed JVM args on JDK 16+. Severities: DEFAULT, OFF, WARN, ERROR (`warn`, `disable`, `enable`, `check(name, severity)` also exist).

Maven (from the install page): `compilerArgs` `-XDcompilePolicy=simple`, `--should-stop=ifError=FLOW`, `-Xplugin:ErrorProne` (plus `-XDaddTypeAnnotationsToSymbol=true` on JDK 21 only), and `annotationProcessorPaths` with `com.google.errorprone:error_prone_core`. On JDK 16+ add `-J--add-exports=jdk.compiler/com.sun.tools.javac.api=ALL-UNNAMED` (and the other `javac` packages listed on the page: file, main, model, parser, processing, tree, util; `--add-opens` for code and comp) or put the non-`-J` forms in `.mvn/jvm.config`.

Flags: `-Xep:<Check>[:OFF|WARN|ERROR]`, last wins, e.g. `-Xep:GuardedBy:ERROR`. Blanket: `-XepDisableAllChecks`, `-XepAllErrorsAsWarnings`, etc. Promoting a concurrency check this way follows the documented syntax; the exact command was not run here.

Limits: pattern-based, javac-plugin only (needs compilable code), checks `@GuardedBy` discipline only where annotated.

## SpotBugs

Source: [bug descriptions](https://spotbugs.readthedocs.io/en/stable/bugDescriptions.html) "Multithreaded correctness (MT_CORRECTNESS): Code flaws having to do with threads, locks, and volatiles."

Patterns confirmed in that category: `IS2_INCONSISTENT_SYNC`, `DC_DOUBLECHECK`, `UL_UNRELEASED_LOCK`, `UL_UNRELEASED_LOCK_EXCEPTION_PATH`, `NN_NAKED_NOTIFY`, `WA_NOT_IN_LOOP`, `JLM_JSR166_LOCK_MONITORENTER`, `VO_VOLATILE_INCREMENT`, `SC_START_IN_CTOR`, `ESync_EMPTY_SYNC`, `DL_SYNCHRONIZATION_ON_BOXED_PRIMITIVE`, `DL_SYNCHRONIZATION_ON_SHARED_CONSTANT`, `STCAL_STATIC_SIMPLE_DATE_FORMAT_INSTANCE`, `LI_LAZY_INIT_STATIC`, `UG_SYNC_SET_UNSYNC_GET`, `SWL_SLEEP_WITH_LOCK_HELD`, `RS_READOBJECT_SYNC`, `IS_FIELD_NOT_GUARDED`. (Descriptions came via a summarizer; check the page for exact wording.)

Gradle ([plugin README](https://github.com/spotbugs/spotbugs-gradle-plugin), id `com.github.spotbugs`; needs Gradle 7+; Kotlin-DSL options need 8.2+):

```kotlin
spotbugs {
    effort = Effort.DEFAULT            // CLI: -effort:min|less|default|more|max
    reportLevel = Confidence.DEFAULT   // CLI: -low | -medium (default) | -high
    excludeFilter = file("config/spotbugs-exclude.xml")
    baselineFile  = file("config/spotbugs-baseline.xml")   // bugs in this file are not reported
}
```

Exclude filter ([filter docs](https://spotbugs.readthedocs.io/en/stable/filter.html)):

```xml
<FindBugsFilter>
  <Match><Class name="com.example.Legacy" /><Bug pattern="IS2_INCONSISTENT_SYNC" /></Match>
</FindBugsFilter>
```

SARIF: CLI `-sarif=path/to/spotbugs.sarif` (SARIF 2.1.0, path form since 4.5.0); Maven `sarifOutput` (boolean, default false, `spotbugs.sarifOutput`). Gradle SARIF is **not in the official docs reviewed** (community posts show `reports { sarif { ... } }`; UNVERIFIED). SpotBugs is bytecode-based — INFERRED from its class-dir inputs; the docs reviewed do not state this or false-positive rates, so use baselines and triage.

## RacerD (Infer)

Source: [RacerD](https://fbinfer.com/docs/checker-racerd), [starvation](https://fbinfer.com/docs/checker-starvation), [getting started](https://fbinfer.com/docs/getting-started) (docs for v1.3.0).

```sh
infer --racerd-only -- javac File.java       # RacerD only
infer --racerd-only -- gradle build          # build capture: UNVERIFIED exact form; check Infer's "analyzing apps/projects" docs
infer --starvation-only -- ...               # starvation/deadlock checker; docs say activate with --starvation; -only form UNVERIFIED
```

- Checks classes annotated `@ThreadSafe` or using `synchronized`; reports races between non-private methods of the same class. Other annotations: `@ThreadConfined`, `@Functional`, `@ReturnsOwnership`, `@VisibleForTesting`; `@ThreadSafe(enableChecks = false)` suppresses.
- Issue types: `GUARDEDBY_VIOLATION`, `INTERFACE_NOT_THREAD_SAFE`, `LOCK_CONSISTENCY_VIOLATION`, `THREAD_SAFETY_VIOLATION`.
- Documented limits: not exhaustive (false negatives); compares only syntactically identical access paths; models locks as one boolean (different locks go unnoticed); doesn't reason about weak memory or `volatile`; doesn't check deadlock, atomicity, check-then-act.
- Install: binary release, source build, or Docker image. Homebrew/Windows not covered by the page reviewed.

## Checker Framework Lock Checker

Source: [manual, Lock Checker chapter](https://checkerframework.org/manual/#lock-checker), [source](https://raw.githubusercontent.com/typetools/checker-framework/master/docs/manual/lock-checker.tex).

- "prevents certain concurrency errors by enforcing a locking discipline": a value with a `@GuardedBy` type is dereferenced only while the named locks are held.
- Annotations: `@GuardedBy`, `@GuardedByUnknown`, `@GuardSatisfied`; contracts `@Holding`, `@EnsuresLockHeld`, `@EnsuresLockHeldIf`; side effects `@LockingFree`, `@ReleasesNoLocks`, `@MayReleaseLocks`. `net.jcip` and `javax.annotation.concurrent` `@GuardedBy` map to `@GuardedBy` (fields) or `@Holding` (methods).
- Limits: other concurrency errors remain; deadlock is not prevented (lock ordering listed as possible extension); "does not track aliasing"; unannotated library methods default to `@MayReleaseLocks`; default qualifier `@GuardedBy({})` forces `@GuardSatisfied` annotations on method signatures. No cost data found.
- Requirements: JDK 17+; Gradle plugin needs Gradle 7.3+ and Java 17+ ([plugin](https://github.com/typetools/checker-framework-gradle-plugin)).

```kotlin
plugins { id("org.checkerframework") version "1.0.2" }          // version as documented at fetch time
checkerFramework { checkers = listOf("org.checkerframework.checker.lock.LockChecker") }   // Lock Checker entry by analogy to the README's Nullness example
```
javac form (by analogy to the documented Nullness example, not shown verbatim for Lock): `-processor org.checkerframework.checker.lock.LockChecker`. Maven needs `<fork>true</fork>` and the `-J--add-exports/--add-opens` args from the manual's `external-tools` chapter.

## Triage Policy

1. New findings in changed code block the PR; existing findings go to a baseline (SpotBugs `baselineFile`, Error Prone per-check `WARN`).
2. A suppression needs a comment saying *why the access is safe* (which lock/happens-before covers it).
3. Re-run suppressed cases with jcstress/Lincheck when the justification is a memory-model argument.
