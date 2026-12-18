# CI for JVM Performance Work

The tiering below is a recommendation, not an official standard. Concurrency-correctness checks live in `java-concurrency-verification/references/ci.md`.

## What belongs where

| Tier | Run | Gate? |
|---|---|---|
| Per PR | Unit tests; allocation/latency *smoke* assertions with generous bounds | Yes, only on large regressions |
| Nightly, dedicated runner | JMH suite with fixed JDK/flags, `-rf json` output, compared to a stored baseline | Alert, don't block |
| Nightly/weekly | Load test with JFR (`settings=profile`) or async-profiler → collapsed stacks → diff (see `jfr-profiling` Step 4–5) | Report |
| Always-on (prod/staging) | Continuous JFR (`disk=true,maxage=…`), GC logs | n/a |

## Noise

Official statement found: the `github-action-benchmark` README says benchmark "amplitude ... is about +- 10~20%" on shared runners and suggests self-hosted runners ([README](https://github.com/benchmark-action/github-action-benchmark)). That action supports `tool: "jmh"`; its `alert-threshold` default is "200%". Vendor measurements (CodSpeed: 2.66% CV on GitHub-hosted vs 0.56% on bare metal) are unofficial. No official JMH/GitHub statement on runner noise was found.

Consequences:
- Set regression thresholds above the noise floor you measure on *your* runner (run the same commit several times first).
- Compare against a baseline produced on the same runner class and JDK.
- Prefer allocation-per-op (`-prof gc`, `gc.alloc.rate.norm`) as a gate — it is far less noisy than time.

## JMH job sketch

```sh
java -jar target/benchmarks.jar -wi 5 -i 10 -f 3 -prof gc -rf json -rff jmh-result.json
# compare jmh-result.json to baseline with the project's script or benchmark-action
```

JMH options and rules: [jmh.md](jmh.md). Commit baselines only from the dedicated runner.

## Profiling artifacts

- Store the `.jfr` or collapsed-stack file from nightly runs as CI artifacts (collapsed stacks are ~1–2% of JFR size per `jfr-profiling`).
- Use `jfr scrub` to remove sensitive events before sharing a recording externally.
- Note the JDK version in the artifact name; JFR event defaults changed between 21 and 25 (see [tool-commands.md](tool-commands.md)).
