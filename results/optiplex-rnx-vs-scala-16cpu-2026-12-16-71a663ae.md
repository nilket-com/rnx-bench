# rnx vs Scala 3 on 16 CPUs · optiplex · 2026-12-16

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, CPUs 0–15, package power limited to 100 W long term and 100 W short term) with published rnx `71a663ae` and Scala 3.10.1 (Scala CLI 1.18.0) on Temurin OpenJDK 25.0.5.1. Both programs had all 16 CPUs. Scala runs each kernel on JDK parallel streams with the common ForkJoin pool (15 workers plus the calling thread), the multi-core route a Scala 3 program has without extra libraries. rnx ran its native multi-core paths; a witness build of the same commit reported every kernel's route at each size, and each route row below comes from that report.

![rnx and Scala 3 on 16 CPUs](optiplex-rnx-vs-scala-16cpu-2026-12-16-71a663ae.png)

In one process, build arrays once and run `k` and `4k` passes. Each row reports the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × n)`, so startup, input building and JVM JIT compilation cancel. Each cell was sized so `t_4k - t_k >= max(0.6 s, setup)`, with runs capped near 10 s. The Scala program also runs 8 untimed passes before the timed ones. *CPUs busy* is child CPU time over wall time across the `3k` extra passes. *Spread* is the slowest round over the fastest.

## 10,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Scala | Result | CPUs busy (rnx / Scala) | Spread (rnx / Scala) | Passes rnx (k, 4k) | Passes Scala (k, 4k) |
|---|---|---:|---:|---|---:|---:|---|---|
| sum | reduce, 8 workers | 0.099 | 0.162 | rnx 1.65× faster | 7.5 / 13.6 | 0% / 9% | 232, 928 | 130, 520 |
| dot | reduce, 8 workers | 0.212 | 0.231 | rnx 1.09× faster | 7.7 / 14.1 | 1% / 7% | 106, 424 | 124, 496 |
| filtered sum | reduce, 8 workers | 0.098 | 0.117 | rnx 1.19× faster | 7.4 / 15.0 | 1% / 8% | 233, 932 | 198, 792 |
| axpy | parallel writer, 8 workers | 0.314 | 0.328 | rnx 1.04× faster | 7.8 / 14.3 | 1% / 4% | 73, 292 | 64, 256 |
| fused | parallel writer, 8 workers | 0.335 | 0.353 | rnx 1.05× faster | 7.8 / 14.3 | 1% / 3% | 67, 268 | 66, 264 |
| cumsum | live writer, 1 participant | 0.672 | 0.934 | rnx 1.39× faster | 1.0 / 4.8 | 1% / 21% | 34, 136 | 29, 116 |

## 100,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Scala | Result | CPUs busy (rnx / Scala) | Spread (rnx / Scala) | Passes rnx (k, 4k) | Passes Scala (k, 4k) |
|---|---|---:|---:|---|---:|---:|---|---|
| sum | reduce, 8 workers | 0.117 | 0.156 | rnx 1.33× faster | 7.9 / 14.3 | 1% / 5% | 20, 80 | 35, 140 |
| dot | reduce, 8 workers | 0.233 | 0.243 | rnx 1.04× faster | 8.0 / 15.0 | 1% / 1% | 10, 40 | 21, 84 |
| filtered sum | reduce, 8 workers | 0.113 | 0.128 | rnx 1.12× faster | 7.9 / 14.7 | 1% / 2% | 20, 80 | 40, 160 |
| axpy | parallel writer, 8 workers | 0.348 | 0.359 | rnx 1.03× faster | 8.0 / 15.0 | 1% / 1% | 7, 28 | 17, 68 |
| fused | parallel writer, 8 workers | 0.353 | 0.362 | rnx 1.02× faster | 8.0 / 15.1 | 1% / 1% | 6, 24 | 16, 64 |
| cumsum | live writer, 1 participant | 0.681 | 1.024 | rnx 1.50× faster | 1.0 / 5.9 | 1% / 3% | 3, 12 | 8, 32 |

## Programs

Both programs build `x[i] = (i·37 mod 64)·0.25 − 8` and, where needed, `y[i] = (i·11 mod 32)·0.5 − 8`, and print the same checksum as the single-CPU comparison's programs. Every launch was checked against the closed-form checksum. The values are exact in f64, so the summation order cannot change them.

| Kernel | rnx pass | Scala pass |
|---|---|---|
| sum | `x.sum()` | `Arrays.stream(x).parallel().sum()` |
| dot | `x.dot(y)` | `IntStream.range(0, n).parallel().mapToDouble(j => x(j) * y(j)).sum()` |
| filtered sum | `x.iter().sum_if(\|a\| a > 0.0)` | `Arrays.stream(x).parallel().filter(v => v > 0.0).sum()` |
| axpy | loop `y[j] = y[j] + 0.5 * x[j]` | `IntStream.range(0, n).parallel().forEach(j => y(j) = y(j) + 0.5 * x(j))` |
| fused | loop `z[j] = x[j] * y[j] + x[j]` | `IntStream.range(0, n).parallel().forEach(j => z(j) = x(j) * y(j) + x(j))` |
| cumsum | loop `acc += x[j]; c[j] = acc` | `System.arraycopy` then `Arrays.parallelPrefix(z, _ + _)` |

Sources: [`scripts/scala_multicore/suite.py`](../scripts/scala_multicore/suite.py) writes the rnx programs, and [`ParKernel.scala`](../scripts/scala_multicore/ParKernel.scala) is the Scala program.

## Notes

- The single-CPU comparison's sum, dot and filtered loops reduce in source order, which rnx keeps on one core by design. These runs use the array terminals that rnx runs on several cores.
- rnx runs at most 8 workers. The JDK pool uses up to 16 threads.
- cumsum is a scan. Scala uses the JDK's parallel prefix. rnx at this commit runs the loop as a live writer with one participant.
- Thermal throttle counters over the timed rounds: the package counter rose by 1,543 events. Per-core counters rose by at most 969 (CPUs 6, 7). Both programs ran interleaved in every round. The widest spread between a cell's fastest and slowest round was 21% (Scala cumsum at 10M), and for rnx 1%.
- The run took 456 s, including the build, checks and sizing. The run directory keeps `runs.jsonl` (sha256 `9528e890ddebbfd3…`) and `meta.json` with file digests and versions.
