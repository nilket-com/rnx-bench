# rnx vs Scala 3 on optiplex · 2026-12-13

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, pinned to CPU 4) using published rnx `d7442315` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 6.00 | 308.1 | 2,262.1 | 98.79 | rnx 51.4× faster |
| Fib | execution (native) | 15.39 | 312.6 | 2,583.1 | 100.8 | rnx 20.3× faster |
| Loops | execution (native) | 7.30 | 309.4 | 2,578.7 | 102.1 | rnx 42.4× faster |
| Numeric calls | execution (native) | 7.71 | 311.7 | 2,567.7 | 103.2 | rnx 40.4× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.533 | 0.506 | Scala JIT 1.05× faster | 43, 172 | 47, 188 |
| dot | execution (native) | 0.685 | 0.641 | Scala JIT 1.07× faster | 34, 136 | 38, 152 |
| filtered sum | execution (native) | 0.730 | 1.530 | rnx 2.10× faster | 31, 124 | 15, 60 |
| axpy | execution (native) | 0.681 | 0.700 | rnx 1.03× faster | 34, 136 | 33, 132 |
| fused | execution (native) | 0.828 | 0.846 | rnx 1.02× faster | 28, 112 | 27, 108 |
| cumsum | execution (native) | 0.670 | 0.729 | rnx 1.09× faster | 34, 136 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 263.0 | 602.8 | 2,819.8 | 400.4 | rnx 2.29× faster |
| 100M build via Vec | execution (native) | 8,461.6 | 602.8 | 2,856.2 | 399.8 | scala 14.0× faster |
| 100M sum | execution (native) | 339.3 | 656.2 | 2,961.6 | 450.8 | rnx 1.93× faster |
| 100M dot | execution (native) | 582.6 | 951.6 | 3,248.1 | 746.2 | rnx 1.63× faster |
| 100M filtered sum | execution (native) | 362.4 | 646.7 | 3,018.2 | 446.3 | rnx 1.78× faster |
| 100M axpy | execution (native) | 620.0 | 1,003.7 | 3,356.2 | 803.1 | rnx 1.62× faster |
| 100M fused | execution (native) | 712.4 | 1,254.0 | 3,578.2 | 1,049.7 | rnx 1.76× faster |
| 100M cumsum | execution (native) | 412.5 | 928.8 | 3,264.4 | 725.0 | rnx 2.25× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 6.00 (5.39–6.04) | 308.1 (298.9–337.9) | 2,262.1 (2,181.3–2,385.4) | 98.79 (98.33–99.81) |
| Fib | 15.39 (14.86–27.08) | 312.6 (304.4–364.3) | 2,583.1 (2,533.4–2,629.2) | 100.8 (98.30–103.3) |
| Loops | 7.30 (6.25–7.41) | 309.4 (304.5–316.2) | 2,578.7 (2,510.8–2,615.9) | 102.1 (101.0–103.1) |
| Numeric calls | 7.71 (7.59–7.83) | 311.7 (304.7–351.2) | 2,567.7 (2,508.6–2,709.1) | 103.2 (99.79–105.2) |
| 100M build only | 263.0 (262.9–263.6) | 602.8 (595.3–627.4) | 2,819.8 (2,778.1–2,897.4) | 400.4 (399.1–401.1) |
| 100M build via Vec | 8,461.6 (8,460.3–8,612.7) | 602.8 (601.8–606.4) | 2,856.2 (2,811.1–2,947.3) | 399.8 (398.1–420.9) |
| 100M sum | 339.3 (338.6–362.9) | 656.2 (645.9–674.3) | 2,961.6 (2,932.8–3,020.9) | 450.8 (449.4–451.3) |
| 100M dot | 582.6 (581.5–609.7) | 951.6 (944.6–977.7) | 3,248.1 (3,139.4–3,291.3) | 746.2 (743.3–766.1) |
| 100M filtered sum | 362.4 (362.2–363.0) | 646.7 (644.0–651.6) | 3,018.2 (2,905.3–3,046.7) | 446.3 (444.9–446.5) |
| 100M axpy | 620.0 (619.4–644.7) | 1,003.7 (994.9–1,019.2) | 3,356.2 (3,290.7–3,365.9) | 803.1 (797.0–818.4) |
| 100M fused | 712.4 (711.7–734.2) | 1,254.0 (1,246.4–1,266.9) | 3,578.2 (3,557.2–3,644.8) | 1,049.7 (1,047.6–1,075.9) |
| 100M cumsum | 412.5 (411.8–413.1) | 928.8 (920.9–938.3) | 3,264.4 (3,247.8–3,287.6) | 725.0 (722.7–747.1) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.533 (0.533–0.554) | 0.506 (0.487–0.513) | 34 / 688 | 140 / 714 |
| dot | 0.685 (0.679–0.720) | 0.641 (0.617–0.650) | 56 / 699 | 186 / 731 |
| filtered sum | 0.730 (0.720–0.738) | 1.530 (1.487–1.532) | 36 / 679 | 132 / 689 |
| axpy | 0.681 (0.678–0.705) | 0.700 (0.673–0.702) | 63 / 694 | 187 / 693 |
| fused | 0.828 (0.823–0.857) | 0.846 (0.813–0.854) | 61 / 695 | 207 / 685 |
| cumsum | 0.670 (0.668–0.702) | 0.729 (0.720–0.748) | 43 / 684 | 172 / 678 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 308.1 | 255.2 | 2,262.1 | 1,283.7 | 98.79 | 71.21 |
| Fib | 312.6 | 255.7 | 2,583.1 | 1,428.8 | 100.8 | 70.93 |
| Loops | 309.4 | 260.4 | 2,578.7 | 1,427.5 | 102.1 | 75.27 |
| Numeric calls | 311.7 | 256.7 | 2,567.7 | 1,441.3 | 103.2 | 75.63 |
| 100M build only | 602.8 | 550.1 | 2,819.8 | 1,741.1 | 400.4 | 369.9 |
| 100M build via Vec | 602.8 | 546.5 | 2,856.2 | 1,735.7 | 399.8 | 366.0 |
| 100M sum | 656.2 | 598.3 | 2,961.6 | 1,790.5 | 450.8 | 416.7 |
| 100M dot | 951.6 | 902.2 | 3,248.1 | 2,119.9 | 746.2 | 723.7 |
| 100M filtered sum | 646.7 | 593.3 | 3,018.2 | 1,783.4 | 446.3 | 418.3 |
| 100M axpy | 1,003.7 | 957.7 | 3,356.2 | 2,199.5 | 803.1 | 779.4 |
| 100M fused | 1,254.0 | 1,213.3 | 3,578.2 | 2,442.5 | 1,049.7 | 1,034.7 |
| 100M cumsum | 928.8 | 872.7 | 3,264.4 | 2,096.1 | 725.0 | 693.9 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.506 | 0.497 |
| dot | 0.641 | 0.605 |
| filtered sum | 1.530 | 1.529 |
| axpy | 0.700 | 0.674 |
| fused | 0.846 | 0.825 |
| cumsum | 0.729 | 0.664 |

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
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261208`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 749.8 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 316217, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 332850, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 1640, 'package_throttle_count': 12887}, 'cpu5': {'core_throttle_count': 1640, 'package_throttle_count': 12887}, 'cpu6': {'core_throttle_count': 10789, 'package_throttle_count': 12134}, 'cpu7': {'core_throttle_count': 10789, 'package_throttle_count': 12134}}` → `{'cpu4': {'core_throttle_count': 1640, 'package_throttle_count': 12893}, 'cpu5': {'core_throttle_count': 1640, 'package_throttle_count': 12893}, 'cpu6': {'core_throttle_count': 10795, 'package_throttle_count': 12140}, 'cpu7': {'core_throttle_count': 10795, 'package_throttle_count': 12140}}`.
- **Receipt**: `RESULT.json` sha256 `3e5e0b7ddf0a8023f813e07fb4aaba3f3043b1d348f53de4bf4382058e15cc68` (kept outside git).
- **Host**: `optiplex` (`12th Gen Intel(R) Core(TM) i7-12700K`, kernel `7.0.0-48-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo d7442315419980a9e91a6f89cbe9ecf4a29877fd; engine 6f6d6d9bf29a3c231a0718da7dd42021f2aa3375; dirty=false)` (published `main` `d7442315`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `4f5eab46d0b249cd86a51d8046c7c277b849c648856607b74b03d377de7aea53`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 LTS | OpenJDK Runtime Environment Temurin-25.0.5.1+2 (build 25.0.5.1+2-LTS) | OpenJDK 64-Bit Server VM Temurin-25.0.5.1+2 (build 25.0.5.1+2-LTS, mixed mode, sharing)`.

## Java parallel streams on Optiplex in December 2026

This December 14 Optiplex comparison uses native rnx `aac5501e` and Java parallel streams on Temurin 25.0.5.1+2. Both have CPUs 0–15 available. Native rnx uses up to eight participants. Values are median nanoseconds per element over seven rounds. Spread is max/min minus one. See the [multi-core report](optiplex-multicore-2026-12-14-aac5501e.md) for the pass counts, raw sample hashes and method. Java uses a parallel double stream for sum and a parallel index stream with `IntStream.mapToDouble` for dot. Each fresh JVM runs eight warmup passes before the measured passes, with a 3–4 GiB heap and 15 common-pool workers plus the caller.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.098 | 0.212 | 0.9% | 1.0% | 666 / 222 |
| Java parallel streams | 0.154 | 0.233 | 4.5% | 4.0% | 264 / 231 |

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.116 | 0.234 | 0.5% | 1.5% | 44 / 22 |
| Java parallel streams | 0.148 | 0.248 | 6.0% | 8.4% | 48 / 24 |
