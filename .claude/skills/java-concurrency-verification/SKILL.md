---
name: java-concurrency-verification
description: Verify Java concurrent code is correct — choose between stress tests, jcstress, Lincheck model checking, Awaitility/JUnit timeouts, and static analysis (Error Prone, SpotBugs, RacerD/Infer, Checker Framework Lock Checker), and tier them in CI. Use when writing or reviewing tests for thread-safe code, investigating a suspected race/visibility bug, adding concurrency checks to a build, or deciding what evidence a lock/atomic/snapshot change needs. Complements java-concurrency (design) and jvm-diagnosis (performance).
---

# Verifying Java Concurrent Code

Companion to `java-concurrency` (which primitive) and `jvm-diagnosis` (is it slow). Same job as `golang-testing`'s race-detector and goleak guidance, but Java has no built-in race detector: you combine static analysis, schedule-controlled tests and probabilistic stress tests, and be honest about what each can prove.

## Rule: Absence of Failure Is Not Proof

Stress tests and jcstress are probabilistic: jcstress's README says most tests "need substantial time to catch every case" ([README](https://github.com/openjdk/jcstress)). RacerD "is not exhaustive: it has false negatives" ([docs](https://fbinfer.com/docs/checker-racerd)). The Checker Framework's guarantee "holds only if you run the checker on every part of your program" ([manual §2.3](https://checkerframework.org/manual/)). Report what was checked and how long; never write "verified thread-safe".

## Which Tool for Which Question

| Question | Tool | Kind | Limits |
|---|---|---|---|
| Does this method's locking follow a declared discipline? | Checker Framework Lock Checker (`@GuardedBy`, `@Holding`) | static, sound *within its model* | needs annotations; JDK 17+; no aliasing tracking; no deadlock prevention |
| Cheap bug patterns at compile time (DCL w/o volatile, `wait` not in loop, unlocked `@GuardedBy` access) | Error Prone | static | pattern-based; JDK 21+ for current releases |
| Inconsistent sync, unreleased locks, volatile `++` in bytecode | SpotBugs `MT_CORRECTNESS` | static | bytecode; false positives (docs don't state this explicitly — use filters/baseline) |
| Data races between methods of a `@ThreadSafe`/`synchronized` class | RacerD (Infer) | static, compositional | unsound; compares syntactically identical access paths; ignores `volatile`; not deadlocks |
| Lock-order cycles / starvation | Infer `--starvation` | static | Java/C++; capture the build |
| Is my lock-free/volatile code legal under the JMM? Which outcomes can occur? | **jcstress** | stress, probabilistic | hardware/JIT dependent; needs long runs; absence ≠ proof |
| Is my concurrent data structure linearizable? | **Lincheck** model checking | schedule-controlled (deterministic, reproducible trace) | bounded exploration; docs are Kotlin, Java API and JDK floor unverified — pilot before adopting; fall back to jcstress + stress test |
| Does an async result eventually appear? | Awaitility (`await().atMost(5, SECONDS).until(...)`) | polling helper | not a race finder; default timeout 10 s, poll 100 ms |
| Does the test hang? | JUnit `@Timeout` | guard | `SEPARATE_THREAD` mode breaks ThreadLocal/transaction-bound code |
| Flaky once in N runs? | `@RepeatedTest`, JUnit parallel execution | stress | OS scheduling decides; add `@ResourceLock` for shared state |

Commands, config and examples per tool:
- Tests: [references/testing.md](references/testing.md)
- Static analysis: [references/static-analysis.md](references/static-analysis.md)
- CI tiers: [references/ci.md](references/ci.md)

## Decision Tree

```
What are you verifying?
│
├── A lock/synchronized design (fields guarded by a lock)
│   ├── Error Prone GuardedBy + SpotBugs IS2_INCONSISTENT_SYNC (Error Prone every compile, SpotBugs per PR)
│   ├── @GuardedBy-annotated codebase? ──► Checker Framework Lock Checker (gate)
│   └── Class is @ThreadSafe? ───────────► RacerD nightly
│
├── Lock-free / volatile / VarHandle / publication idiom (DCL, snapshot swap, CAS loop)
│   └── jcstress (@Actor writers/readers, forbid the broken outcome)
│
├── A concurrent collection or queue you wrote
│   ├── Lincheck model checking (deterministic; per-PR if fast)
│   └── Lincheck stress / jcstress nightly
│
├── Async orchestration (futures, executors, listeners)
│   └── Awaitility + @Timeout + bounded @RepeatedTest; assert on outcomes, never Thread.sleep
│
└── Suspected production race / hang
    ├── hang  → thread dumps (jvm-diagnosis), jcmd Thread.print -l, deadlock report
    └── wrong value → write the minimal jcstress/Lincheck reproduction BEFORE fixing
```

## Workflow for a Concurrency Change

1. **State the invariant** ("`version` and `routes` change together", "resource closed exactly once").
2. **Pick the primitive** with `java-concurrency`; write down why (profile evidence if performance-motivated).
3. **Encode the discipline**: `@GuardedBy("lock")` on fields, immutable snapshot records, `final` fields.
4. **Static analysis** on the change (Error Prone + SpotBugs in the normal build).
5. **Targeted test**: jcstress for memory-model-sensitive code; Lincheck or a stress test for data structures; deterministic unit test for single-threaded logic.
6. **Before/after profile** only if the change was for speed (`jvm-diagnosis`).
7. Record in the PR what ran, for how long, on which JDK, and what was *not* covered.

## Pitfalls

- `Thread.sleep(n)` as synchronization in tests; use latches, `Phaser`, Awaitility.
- A passing stress test with 2 threads on a laptop. jcstress runs actors on their own threads against shared state across many iterations and JVM modes; hand-rolled loops don't.
- Treating RacerD/SpotBugs silence as proof; treating their findings as certain bugs (triage; some are false positives).
- Annotating `@Immutable`/`@ThreadSafe` (Error Prone) and expecting it checks everything — `ThreadSafe` is experimental and off by default.
- Running Error Prone on a JDK/plugin combination it doesn't support (current Error Prone requires JDK 21+ to run; older JDKs need older versions). Check the install page.
- Adding a tool only to demonstrate it. Add one when it will run in CI and someone owns triage.
