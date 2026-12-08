# rnx vs Scala 3 on strix · 2026-12-08

Measured on strix (Intel(R) Core(TM) i9-14900K, pinned to CPU 4) using published rnx `09d6530f` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 5.72 | 285.6 | 1,832.2 | 83.74 | rnx 49.9× faster |
| Fib | execution (native) | 14.19 | 285.3 | 2,075.6 | 84.56 | rnx 20.1× faster |
| Loops | execution (native) | 6.83 | 288.9 | 2,057.4 | 85.78 | rnx 42.3× faster |
| Numeric calls | execution (native) | 7.29 | 289.0 | 2,077.8 | 86.70 | rnx 39.7× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.555 | 0.530 | Scala JIT 1.05× faster | 70, 280 | 43, 172 |
| dot | execution (native) | 0.651 | 0.718 | rnx 1.10× faster | 105, 420 | 31, 124 |
| filtered sum | execution (native) | 0.827 | 1.331 | rnx 1.61× faster | 43, 172 | 16, 64 |
| axpy | execution (native) | 0.758 | 0.737 | Scala JIT 1.03× faster | 82, 328 | 39, 156 |
| fused | execution (native) | 1.315 | 0.935 | Scala JIT 1.41× faster | 45, 180 | 24, 96 |
| cumsum | execution (native) | 0.752 | 0.710 | Scala JIT 1.06× faster | 79, 316 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly: at `09d6530f`, `rnx` lacks a packed `Array` constructor on `execution` so 100M inputs pass through a boxed `Vec` before `std::num::Array::from_f64_vec`, whereas Scala allocates primitive `new Array[Double](100_000_000)` directly.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 7,715.9 | 566.5 | 2,339.0 | 364.9 | scala 13.6× faster |
| 100M sum | execution (native) | 8,105.0 | 620.5 | 2,408.3 | 421.9 | scala 13.1× faster |
| 100M dot | execution (native) | 14,838.6 | 924.6 | 2,805.3 | 732.9 | scala 16.0× faster |
| 100M filtered sum | execution (native) | 8,131.6 | 621.1 | 2,414.2 | 418.5 | scala 13.1× faster |
| 100M axpy | execution (native) | 14,889.9 | 989.1 | 2,776.7 | 775.6 | scala 15.1× faster |
| 100M fused | execution (native) | 17,961.2 | 1,215.3 | 3,061.5 | 1,020.6 | scala 14.8× faster |
| 100M cumsum | execution (native) | 11,156.1 | 921.8 | 2,735.8 | 707.4 | scala 12.1× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 5.72 (4.88–5.87) | 285.6 (275.2–300.7) | 1,832.2 (1,775.2–1,853.8) | 83.74 (82.78–85.15) |
| Fib | 14.19 (13.45–15.95) | 285.3 (279.1–311.7) | 2,075.6 (2,038.7–2,107.4) | 84.56 (83.07–86.35) |
| Loops | 6.83 (6.06–7.10) | 288.9 (282.1–308.5) | 2,057.4 (1,996.6–2,082.4) | 85.78 (84.80–86.10) |
| Numeric calls | 7.29 (7.07–7.59) | 289.0 (280.6–291.9) | 2,077.8 (2,023.9–2,081.6) | 86.70 (85.79–87.32) |
| 100M build only | 7,715.9 (7,707.9–7,748.9) | 566.5 (555.8–600.5) | 2,339.0 (2,291.2–2,353.7) | 364.9 (362.3–387.8) |
| 100M sum | 8,105.0 (8,034.2–8,254.2) | 620.5 (614.1–640.4) | 2,408.3 (2,377.8–2,449.3) | 421.9 (416.9–434.0) |
| 100M dot | 14,838.6 (14,793.8–15,163.7) | 924.6 (923.2–948.1) | 2,805.3 (2,736.9–2,898.9) | 732.9 (694.3–768.8) |
| 100M filtered sum | 8,131.6 (8,046.7–8,140.1) | 621.1 (613.3–623.0) | 2,414.2 (2,406.8–2,468.0) | 418.5 (414.1–433.2) |
| 100M axpy | 14,889.9 (14,880.0–14,933.6) | 989.1 (942.4–998.5) | 2,776.7 (2,742.6–2,803.2) | 775.6 (770.9–790.5) |
| 100M fused | 17,961.2 (17,923.3–18,018.4) | 1,215.3 (1,178.0–1,241.7) | 3,061.5 (2,995.9–3,078.6) | 1,020.6 (1,001.8–1,048.6) |
| 100M cumsum | 11,156.1 (11,143.5–11,207.6) | 921.8 (871.7–944.8) | 2,735.8 (2,641.9–2,798.4) | 707.4 (680.8–725.3) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.555 (0.490–0.571) | 0.530 (0.425–0.544) | 835 / 1166 | 131 / 683 |
| dot | 0.651 (0.610–0.736) | 0.718 (0.550–0.757) | 1587 / 2050 | 191 / 667 |
| filtered sum | 0.827 (0.592–0.842) | 1.331 (1.297–1.343) | 846 / 1067 | 117 / 639 |
| axpy | 0.758 (0.736–0.920) | 0.737 (0.597–0.794) | 1727 / 1864 | 190 / 862 |
| fused | 1.315 (1.241–1.338) | 0.935 (0.924–0.943) | 1943 / 1776 | 184 / 673 |
| cumsum | 0.752 (0.698–0.783) | 0.710 (0.675–0.772) | 1185 / 1782 | 166 / 660 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 285.6 | 239.3 | 1,832.2 | 1,053.7 | 83.74 | 59.78 |
| Fib | 285.3 | 241.4 | 2,075.6 | 1,172.5 | 84.56 | 60.74 |
| Loops | 288.9 | 239.0 | 2,057.4 | 1,182.5 | 85.78 | 60.89 |
| Numeric calls | 289.0 | 242.4 | 2,077.8 | 1,183.3 | 86.70 | 60.91 |
| 100M build only | 566.5 | 512.8 | 2,339.0 | 1,461.9 | 364.9 | 341.3 |
| 100M sum | 620.5 | 559.5 | 2,408.3 | 1,528.7 | 421.9 | 384.9 |
| 100M dot | 924.6 | 830.3 | 2,805.3 | 1,817.7 | 732.9 | 665.6 |
| 100M filtered sum | 621.1 | 553.8 | 2,414.2 | 1,532.6 | 418.5 | 381.0 |
| 100M axpy | 989.1 | 891.9 | 2,776.7 | 1,851.8 | 775.6 | 710.0 |
| 100M fused | 1,215.3 | 1,137.8 | 3,061.5 | 2,109.7 | 1,020.6 | 962.6 |
| 100M cumsum | 921.8 | 824.4 | 2,735.8 | 1,776.2 | 707.4 | 648.8 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.530 | 0.437 |
| dot | 0.718 | 0.567 |
| filtered sum | 1.331 | 1.348 |
| axpy | 0.737 | 0.636 |
| fused | 0.935 | 0.789 |
| cumsum | 0.710 | 0.628 |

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
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261208`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 1181.2 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 3244002, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 3261149, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 121953, 'package_throttle_count': 3626164}, 'cpu5': {'core_throttle_count': 121953, 'package_throttle_count': 3626164}, 'cpu6': {'core_throttle_count': 1364122, 'package_throttle_count': 3855601}, 'cpu7': {'core_throttle_count': 1364122, 'package_throttle_count': 3855601}}` → `{'cpu4': {'core_throttle_count': 121953, 'package_throttle_count': 3626164}, 'cpu5': {'core_throttle_count': 121953, 'package_throttle_count': 3626164}, 'cpu6': {'core_throttle_count': 1364122, 'package_throttle_count': 3855601}, 'cpu7': {'core_throttle_count': 1364122, 'package_throttle_count': 3855601}}`.
- **Receipt**: `RESULT.json` sha256 `9eae315cf84af35150220d20beb77497cf49cbd2037119b9f46a89c80a628f22` (kept outside git).
- **Host**: `strix` (`Intel(R) Core(TM) i9-14900K`, kernel `7.0.0-31-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo 09d6530f2ef007c3edaed6e3697958a9a030dc0c; engine 7f0fd863ffc20606405f0c74ccc035da0385bdc2; dirty=false)` (published `main` `09d6530f2ef007c3edaed6e3697958a9a030dc0c`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `54e644dc759b86d0d8124e1b9d91f0dfaf19935c5d1d4199cde48b873c3ee64d`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 | OpenJDK Runtime Environment (build 25.0.5.1+2-1-26.04.1-Ubuntu) | OpenJDK 64-Bit Server VM (build 25.0.5.1+2-1-26.04.1-Ubuntu, mixed mode, sharing)`.
