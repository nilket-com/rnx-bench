# rnx vs Scala 3 on optiplex · 2026-12-16

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, pinned to CPU 4) using published rnx `a173bbe4` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 5.85 | 310.5 | 2,254.5 | 98.79 | rnx 53.1× faster |
| Fib | execution (native) | 15.69 | 310.6 | 2,569.9 | 100.8 | rnx 19.8× faster |
| Loops | execution (native) | 7.25 | 311.2 | 2,565.2 | 101.4 | rnx 42.9× faster |
| Numeric calls | execution (native) | 7.65 | 311.6 | 2,574.0 | 102.7 | rnx 40.7× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.541 | 0.503 | Scala JIT 1.07× faster | 44, 176 | 53, 212 |
| dot | execution (native) | 0.681 | 0.647 | Scala JIT 1.05× faster | 34, 136 | 37, 148 |
| filtered sum | execution (native) | 0.731 | 1.536 | rnx 2.10× faster | 32, 128 | 15, 60 |
| axpy | execution (native) | 0.683 | 0.716 | rnx 1.05× faster | 34, 136 | 32, 128 |
| fused | execution (native) | 0.826 | 0.846 | rnx 1.02× faster | 28, 112 | 27, 108 |
| cumsum | execution (native) | 0.666 | 0.724 | rnx 1.09× faster | 34, 136 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 133.7 | 600.4 | 2,837.1 | 393.9 | rnx 4.49× faster |
| 100M build via Vec | execution (native) | 8,463.2 | 598.3 | 2,819.8 | 393.3 | scala 14.1× faster |
| 100M sum | execution (native) | 209.5 | 649.4 | 2,905.8 | 445.8 | rnx 3.10× faster |
| 100M dot | execution (native) | 366.7 | 944.2 | 3,271.1 | 734.9 | rnx 2.58× faster |
| 100M filtered sum | execution (native) | 232.1 | 645.2 | 2,945.8 | 439.1 | rnx 2.78× faster |
| 100M axpy | execution (native) | 404.0 | 999.0 | 3,336.7 | 789.0 | rnx 2.47× faster |
| 100M fused | execution (native) | 496.4 | 1,266.9 | 3,584.5 | 1,041.5 | rnx 2.55× faster |
| 100M cumsum | execution (native) | 283.0 | 917.4 | 3,276.0 | 714.0 | rnx 3.24× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 5.85 (5.47–6.19) | 310.5 (297.8–339.0) | 2,254.5 (2,227.7–2,283.4) | 98.79 (97.64–99.48) |
| Fib | 15.69 (15.05–17.63) | 310.6 (299.7–341.4) | 2,569.9 (2,547.4–2,628.1) | 100.8 (98.87–102.9) |
| Loops | 7.25 (6.61–7.30) | 311.2 (300.8–338.1) | 2,565.2 (2,487.8–2,680.7) | 101.4 (101.0–102.7) |
| Numeric calls | 7.65 (7.46–7.73) | 311.6 (303.3–362.5) | 2,574.0 (2,525.8–2,693.6) | 102.7 (101.6–104.1) |
| 100M build only | 133.7 (133.0–133.8) | 600.4 (595.2–637.0) | 2,837.1 (2,816.9–2,882.5) | 393.9 (393.3–395.2) |
| 100M build via Vec | 8,463.2 (8,453.5–8,518.2) | 598.3 (587.2–623.5) | 2,819.8 (2,805.1–2,917.3) | 393.3 (392.3–393.7) |
| 100M sum | 209.5 (209.1–209.9) | 649.4 (644.8–666.5) | 2,905.8 (2,891.7–2,955.5) | 445.8 (442.8–447.7) |
| 100M dot | 366.7 (366.6–368.0) | 944.2 (933.2–976.6) | 3,271.1 (3,218.3–3,308.2) | 734.9 (733.4–735.4) |
| 100M filtered sum | 232.1 (231.8–314.3) | 645.2 (637.1–690.5) | 2,945.8 (2,933.9–2,993.2) | 439.1 (437.5–463.3) |
| 100M axpy | 404.0 (403.1–405.7) | 999.0 (984.7–1,025.4) | 3,336.7 (3,310.6–3,356.1) | 789.0 (787.1–789.6) |
| 100M fused | 496.4 (494.6–576.0) | 1,266.9 (1,241.9–1,273.6) | 3,584.5 (3,580.8–3,651.9) | 1,041.5 (1,038.7–1,057.9) |
| 100M cumsum | 283.0 (282.5–305.8) | 917.4 (912.3–940.0) | 3,276.0 (3,219.4–3,323.7) | 714.0 (713.3–715.6) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.541 (0.531–0.553) | 0.503 (0.482–0.505) | 17 / 714 | 143 / 800 |
| dot | 0.681 (0.674–0.697) | 0.647 (0.635–0.721) | 37 / 695 | 177 / 718 |
| filtered sum | 0.731 (0.729–0.757) | 1.536 (1.528–1.585) | 22 / 702 | 128 / 691 |
| axpy | 0.683 (0.671–0.710) | 0.716 (0.692–0.741) | 41 / 697 | 181 / 688 |
| fused | 0.826 (0.793–0.857) | 0.846 (0.841–0.863) | 42 / 694 | 202 / 686 |
| cumsum | 0.666 (0.645–0.740) | 0.724 (0.716–0.804) | 31 / 680 | 170 / 674 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 310.5 | 253.5 | 2,254.5 | 1,289.1 | 98.79 | 74.18 |
| Fib | 310.6 | 256.1 | 2,569.9 | 1,474.2 | 100.8 | 71.38 |
| Loops | 311.2 | 252.8 | 2,565.2 | 1,441.0 | 101.4 | 76.31 |
| Numeric calls | 311.6 | 255.9 | 2,574.0 | 1,441.7 | 102.7 | 71.63 |
| 100M build only | 600.4 | 546.9 | 2,837.1 | 1,734.8 | 393.9 | 366.5 |
| 100M build via Vec | 598.3 | 548.0 | 2,819.8 | 1,718.0 | 393.3 | 367.3 |
| 100M sum | 649.4 | 596.6 | 2,905.8 | 1,803.8 | 445.8 | 415.2 |
| 100M dot | 944.2 | 895.9 | 3,271.1 | 2,098.1 | 734.9 | 714.3 |
| 100M filtered sum | 645.2 | 590.9 | 2,945.8 | 1,823.3 | 439.1 | 413.0 |
| 100M axpy | 999.0 | 951.3 | 3,336.7 | 2,182.1 | 789.0 | 768.9 |
| 100M fused | 1,266.9 | 1,206.3 | 3,584.5 | 2,434.9 | 1,041.5 | 1,027.6 |
| 100M cumsum | 917.4 | 862.9 | 3,276.0 | 2,078.0 | 714.0 | 688.9 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.503 | 0.478 |
| dot | 0.647 | 0.602 |
| filtered sum | 1.536 | 1.531 |
| axpy | 0.716 | 0.678 |
| fused | 0.846 | 0.824 |
| cumsum | 0.724 | 0.668 |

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
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261208`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 741.1 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 9693, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 26300, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu5': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu6': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu7': {'core_throttle_count': 0, 'package_throttle_count': 0}}` → `{'cpu4': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu5': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu6': {'core_throttle_count': 0, 'package_throttle_count': 0}, 'cpu7': {'core_throttle_count': 0, 'package_throttle_count': 0}}`.
- **Receipt**: `RESULT.json` sha256 `8ee2aca19fac667194a4861add8a45b83118d6ea27aa596714f850a825c74fd1` (kept outside git).
- **Host**: `optiplex` (`12th Gen Intel(R) Core(TM) i7-12700K`, kernel `7.0.0-48-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo a173bbe4af0a9142908c7b6c391bed1214800d1c; engine 3fd99a71bbc587749e7e5f865a2b9e57f42510b0; dirty=false)` (published `main` `a173bbe4af0a9142908c7b6c391bed1214800d1c`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `54e644dc759b86d0d8124e1b9d91f0dfaf19935c5d1d4199cde48b873c3ee64d`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 LTS | OpenJDK Runtime Environment Temurin-25.0.5.1+2 (build 25.0.5.1+2-LTS) | OpenJDK 64-Bit Server VM Temurin-25.0.5.1+2 (build 25.0.5.1+2-LTS, mixed mode, sharing)`.
