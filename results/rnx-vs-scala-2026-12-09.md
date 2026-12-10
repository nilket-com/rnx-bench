# rnx vs Scala 3 on strix · 2026-12-09

Measured on strix (Intel(R) Core(TM) i9-14900K, pinned to CPU 4) using published rnx `f5cead93` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

**Since the [2026-12-08 report](rnx-vs-scala-2026-12-08.md) at `09d6530f`:** rnx ADR 0430 added `std::num::Array::filled(len, value)`, and every 100M program and crumble setup now allocates with it and assigns each element, instead of pushing to a boxed `Vec` and packing. `100M build only` fell from 7,715.9 to 5,207.4 ms; `100M build via Vec`, the earlier program, measured 7,743.0 ms in this run. The 100M kernel rows fell by 2.6 to 7.8 s each, and Scala's lead on them fell from 12.1–16.0× to 6.1–10.1×. The fill loop itself, `x[i] = f(i)` with no packed source, still runs in checked execution; a native index-fill writer is the next rnx record. The crumble slopes are unchanged within their ranges: rnx's setup halved, so each cell's pass count `k` and slope window are shorter, and `fused` spans 1.160–1.564 ns.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 5.70 | 285.9 | 1,832.2 | 83.71 | rnx 50.2× faster |
| Fib | execution (native) | 14.59 | 290.0 | 2,055.8 | 84.92 | rnx 19.9× faster |
| Loops | execution (native) | 7.01 | 288.4 | 2,042.6 | 86.80 | rnx 41.1× faster |
| Numeric calls | execution (native) | 7.10 | 285.3 | 2,051.5 | 86.83 | rnx 40.2× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.586 | 0.492 | Scala JIT 1.19× faster | 39, 156 | 55, 220 |
| dot | execution (native) | 0.659 | 0.750 | rnx 1.14× faster | 62, 248 | 32, 128 |
| filtered sum | execution (native) | 0.802 | 1.336 | rnx 1.67× faster | 59, 236 | 17, 68 |
| axpy | execution (native) | 0.801 | 0.769 | Scala JIT 1.04× faster | 35, 140 | 30, 120 |
| fused | execution (native) | 1.521 | 0.932 | Scala JIT 1.63× faster | 25, 100 | 25, 100 |
| cumsum | execution (native) | 0.690 | 0.747 | rnx 1.08× faster | 31, 124 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 5,207.4 | 582.7 | 2,349.8 | 380.1 | scala 8.94× faster |
| 100M build via Vec | execution (native) | 7,743.0 | 577.8 | 2,364.7 | 381.9 | scala 13.4× faster |
| 100M sum | execution (native) | 5,510.4 | 650.0 | 2,429.3 | 438.8 | scala 8.48× faster |
| 100M dot | execution (native) | 9,869.6 | 977.9 | 2,786.8 | 779.8 | scala 10.1× faster |
| 100M filtered sum | execution (native) | 5,574.9 | 630.8 | 2,449.4 | 433.5 | scala 8.84× faster |
| 100M axpy | execution (native) | 9,915.5 | 1,014.2 | 2,850.8 | 818.3 | scala 9.78× faster |
| 100M fused | execution (native) | 10,209.3 | 1,286.9 | 3,104.8 | 1,079.6 | scala 7.93× faster |
| 100M cumsum | execution (native) | 5,754.3 | 946.4 | 2,787.5 | 753.0 | scala 6.08× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 5.70 (5.23–5.98) | 285.9 (280.2–294.8) | 1,832.2 (1,797.2–1,872.2) | 83.71 (82.03–84.88) |
| Fib | 14.59 (13.91–14.98) | 290.0 (283.9–308.7) | 2,055.8 (2,024.0–2,109.2) | 84.92 (84.08–86.06) |
| Loops | 7.01 (6.30–7.08) | 288.4 (283.1–310.0) | 2,042.6 (2,026.9–2,082.0) | 86.80 (85.54–98.57) |
| Numeric calls | 7.10 (6.51–7.52) | 285.3 (278.8–313.2) | 2,051.5 (2,030.0–2,137.6) | 86.83 (85.30–87.63) |
| 100M build only | 5,207.4 (5,197.2–5,230.0) | 582.7 (567.9–595.9) | 2,349.8 (2,337.7–2,355.0) | 380.1 (378.2–383.1) |
| 100M build via Vec | 7,743.0 (7,704.6–7,752.6) | 577.8 (564.7–601.6) | 2,364.7 (2,333.6–2,394.8) | 381.9 (379.7–386.8) |
| 100M sum | 5,510.4 (5,507.9–5,574.9) | 650.0 (640.2–656.8) | 2,429.3 (2,411.7–2,446.7) | 438.8 (436.4–441.5) |
| 100M dot | 9,869.6 (9,847.0–9,931.3) | 977.9 (966.5–993.0) | 2,786.8 (2,767.9–2,810.9) | 779.8 (764.7–814.9) |
| 100M filtered sum | 5,574.9 (5,531.7–5,609.1) | 630.8 (627.6–640.0) | 2,449.4 (2,446.4–2,463.0) | 433.5 (423.8–438.6) |
| 100M axpy | 9,915.5 (9,901.2–9,926.7) | 1,014.2 (1,010.3–1,017.6) | 2,850.8 (2,769.8–2,873.9) | 818.3 (787.4–839.2) |
| 100M fused | 10,209.3 (10,173.4–12,052.8) | 1,286.9 (1,239.1–1,304.5) | 3,104.8 (3,037.5–3,148.8) | 1,079.6 (1,045.3–1,097.9) |
| 100M cumsum | 5,754.3 (5,703.8–5,760.5) | 946.4 (922.6–950.9) | 2,787.5 (2,723.1–2,797.8) | 753.0 (746.4–774.8) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.586 (0.489–0.593) | 0.492 (0.429–0.532) | 542 / 685 | 150 / 811 |
| dot | 0.659 (0.627–0.793) | 0.750 (0.725–0.754) | 1006 / 1226 | 165 / 720 |
| filtered sum | 0.802 (0.722–0.877) | 1.336 (1.306–1.337) | 614 / 1419 | 118 / 681 |
| axpy | 0.801 (0.754–1.016) | 0.769 (0.598–0.794) | 1039 / 841 | 171 / 692 |
| fused | 1.521 (1.160–1.564) | 0.932 (0.907–0.967) | 992 / 1141 | 187 / 699 |
| cumsum | 0.690 (0.633–0.831) | 0.747 (0.728–0.777) | 566 / 642 | 154 / 695 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 285.9 | 237.5 | 1,832.2 | 1,040.7 | 83.71 | 59.49 |
| Fib | 290.0 | 240.6 | 2,055.8 | 1,181.5 | 84.92 | 64.19 |
| Loops | 288.4 | 240.4 | 2,042.6 | 1,184.4 | 86.80 | 62.97 |
| Numeric calls | 285.3 | 239.7 | 2,051.5 | 1,183.4 | 86.83 | 61.83 |
| 100M build only | 582.7 | 539.6 | 2,349.8 | 1,476.9 | 380.1 | 360.3 |
| 100M build via Vec | 577.8 | 529.7 | 2,364.7 | 1,503.2 | 381.9 | 355.7 |
| 100M sum | 650.0 | 588.9 | 2,429.3 | 1,539.5 | 438.8 | 408.7 |
| 100M dot | 977.9 | 877.1 | 2,786.8 | 1,853.5 | 779.8 | 703.8 |
| 100M filtered sum | 630.8 | 587.1 | 2,449.4 | 1,536.1 | 433.5 | 408.1 |
| 100M axpy | 1,014.2 | 921.7 | 2,850.8 | 1,891.1 | 818.3 | 750.7 |
| 100M fused | 1,286.9 | 1,194.2 | 3,104.8 | 2,175.7 | 1,079.6 | 1,017.9 |
| 100M cumsum | 946.4 | 860.0 | 2,787.5 | 1,806.8 | 753.0 | 687.0 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.492 | 0.449 |
| dot | 0.750 | 0.572 |
| filtered sum | 1.336 | 1.339 |
| axpy | 0.769 | 0.638 |
| fused | 0.932 | 0.778 |
| cumsum | 0.747 | 0.623 |

## Methodology, Parity, Versions & Thermal

- **Lanes**:
  - `rnx`: `rnx --color=never run --budget 1099511627775 file.rn`, with a persistent pre-extracted `XDG_CACHE_HOME` for its installed engine image (matching `scripts/strix_showdown.py`).
  - `scala run (warm)`: `scala run file.scala` on an unchanged `.scala` file with its `.scala-build` compile cache and Scala CLI's persistent background Bloop compile server already up (the normal edit-run loop). Bloop was started under the same CPU affinity mask as each timed pass.
  - `scala run (cold)`: `scala run --server=false file.scala` in a fresh temporary directory per sample (fresh compile cache, no compile server).
  - `java -jar (prebuilt)`: `java -jar prog.jar` packaged ahead of time with `scala --power package --assembly`, excluding compilation.
- **Output parity rule**: Light rows require exact integer equality. Heavy 100M rows and 10M crumble throughput rows use exact dyadic inputs (`x[i] = ((i * 37 % 64) as f64) * 0.25 - 8.0`, `y[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0`) whose products and sums stay exact in IEEE 754 `f64` (`< 2^53`), so every timed run is checked for exact `f64` equality (`==`, 0.0 ULP difference). Verified end-to-end outputs:
  - `print_42` (Print 42): `42` (`rnx: engine=execution native-requested=on`)
  - `fib` (Fib): `141688` (`rnx: engine=execution native-requested=on`)
  - `loops` (Loops): `7673800` (`rnx: engine=execution native-requested=on`)
  - `numeric_calls` (Numeric calls): `7412377` (`rnx: engine=execution native-requested=on`)
  - `build_100m` (100M build only): `-1.25` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `build_100m_vec` (100M build via Vec): `-1.25` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `sum_100m` (100M sum): `-12500000.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `dot_100m` (100M dot): `-68750000.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `filtered_100m` (100M filtered sum): `193750000.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `axpy_100m` (100M axpy): `-31250000.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `fused_100m` (100M fused): `-81250000.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
  - `cumsum_100m` (100M cumsum): `-610367968744.0` (`rnx: engine=execution native-requested=on | rnx: result=Unit`)
- **Verified crumble multi-pass engine routes** (10M elements; every `k` and `4k` run matched exact analytical `f64` checksums):
  - `sum` (sum): `rnx: engine=execution native-requested=on | rnx: result=Unit`
  - `dot` (dot): `rnx: engine=execution native-requested=on | rnx: result=Unit`
  - `filtered` (filtered sum): `rnx: engine=execution native-requested=on | rnx: result=Unit`
  - `axpy` (axpy): `rnx: engine=execution native-requested=on | rnx: result=Unit`
  - `fused` (fused): `rnx: engine=execution native-requested=on | rnx: result=Unit`
  - `cumsum` (cumsum): `rnx: engine=execution native-requested=on | rnx: result=Unit`
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261210`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 1024.6 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 3960736, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 3979068, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 123254, 'package_throttle_count': 3694394}, 'cpu5': {'core_throttle_count': 123254, 'package_throttle_count': 3694394}, 'cpu6': {'core_throttle_count': 1385309, 'package_throttle_count': 3927634}, 'cpu7': {'core_throttle_count': 1385309, 'package_throttle_count': 3927634}}` → `{'cpu4': {'core_throttle_count': 123254, 'package_throttle_count': 3694394}, 'cpu5': {'core_throttle_count': 123254, 'package_throttle_count': 3694394}, 'cpu6': {'core_throttle_count': 1385309, 'package_throttle_count': 3927634}, 'cpu7': {'core_throttle_count': 1385309, 'package_throttle_count': 3927634}}`.
- **Receipt**: `RESULT.json` sha256 `3a3b47dc700dc069c095c8a15ef10d23ab019d43cbd35ec3bfc430cc0efe7883` (kept outside git).
- **Host**: `strix` (`Intel(R) Core(TM) i9-14900K`, kernel `7.0.0-31-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo f5cead9387df5401d95cba85e1a1a4bdbfcc7e6f; engine c3e81e0137c3b5c28c5825c9cd8716a45d7cf039; dirty=false)` (published `main` `f5cead9387df5401d95cba85e1a1a4bdbfcc7e6f`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `54e644dc759b86d0d8124e1b9d91f0dfaf19935c5d1d4199cde48b873c3ee64d`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 | OpenJDK Runtime Environment (build 25.0.5.1+2-1-26.04.1-Ubuntu) | OpenJDK 64-Bit Server VM (build 25.0.5.1+2-1-26.04.1-Ubuntu, mixed mode, sharing)`.
