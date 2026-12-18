# CI Tiers for Concurrency Checks

The tiering is a **recommendation inferred** from the tools' documented properties (research notes found no official source for tiering). Adjust to your build times.

| Tier | Run | Why |
|---|---|---|
| Every compile | Error Prone with concurrency checks (`GuardedBy`, `SynchronizeOnNonFinalField`, `DoubleCheckedLocking`, `WaitNotInLoop`, `LockNotBeforeTry`) at ERROR | Cheap, deterministic, fails at the source line |
| Per PR | SpotBugs (`spotbugsMain` / Maven `check`) with exclude filter + baseline; unit tests with `@Timeout`; bounded `@RepeatedTest` stress; Lincheck model-checking tests if fast | Fast feedback; model checking is schedule-controlled so reproducible |
| Per PR, annotated modules only | Checker Framework Lock Checker | Needs `@GuardedBy` annotations; slower compile |
| Nightly / scheduled | jcstress with a time budget (`-tb 30m`, per-version check `-h`); Lincheck stress mode; RacerD/Infer (needs build capture) | Probabilistic or slow; jcstress README says long runs are strongly recommended |
| Release / on demand | JMH regression run on a dedicated machine ([../../jvm-diagnosis/references/ci.md](../../jvm-diagnosis/references/ci.md)) | Noise |

## Publishing findings

SpotBugs emits SARIF 2.1.0 from the CLI (`-sarif=file`) and Maven (`sarifOutput`); Gradle SARIF is not in the official docs reviewed. Upload to GitHub code scanning ([docs](https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/uploading-a-sarif-file-to-github)):

```yaml
permissions: { security-events: write, contents: read }
steps:
  - uses: github/codeql-action/upload-sarif@v4
    with:
      sarif_file: spotbugs.sarif
      category: spotbugs            # distinct category per tool, or later uploads replace earlier ones
```
(Pin the action to a SHA per repo policy; see `gha-pin-actions`.)

## jcstress job sketch

```yaml
on: { schedule: [{ cron: "0 3 * * *" }], workflow_dispatch: {} }
jobs:
  jcstress:
    runs-on: ubuntu-latest        # multi-core runner; results still hardware dependent
    steps:
      - uses: actions/checkout@v4
      - run: mvn -q -pl concurrency-tests -am clean verify
      - run: java -jar concurrency-tests/target/jcstress.jar -tb 30m -r jcstress-report
      - uses: actions/upload-artifact@v4
        with: { name: jcstress-report, path: jcstress-report }
```
Verify flags with `-h` for the pinned jcstress version first; fail the job on FORBIDDEN outcomes only after confirming how your version signals them (exit-code behaviour was not verified).

## Rules

- Pin tool versions (Error Prone, SpotBugs, jcstress, Lincheck); upgrades change findings.
- Record JDK version in artifacts; pinning/JMM-relevant behaviour differs across 21 / 24 / 25.
- A flaky concurrency test is a bug report, not noise: capture the seed/trace (Lincheck) or the failing jcstress outcome and keep it as a regression test.
