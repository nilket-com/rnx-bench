# rnx vs Scala 3 on strix · 2026-12-10

Measured on strix (Intel(R) Core(TM) i9-14900K, pinned to CPU 4) using published rnx `a90000a3` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

**Since the [2026-12-09 report](rnx-vs-scala-2026-12-09.md) at `f5cead93`:** rnx ADR 0431 compiles a loop that fills one packed F64 array from its index, `x[i] = f(i)`, to native code. `100M build only` fell from 5,207.4 to 351.2 ms, below the prebuilt jar (380.5 ms) and warm `scala run` (577.7 ms). The programs that fill one input and then run a kernel fell by 5.1 s each: `100M sum` from 5,510.4 to 436.2 ms, `100M filtered sum` from 5,574.9 to 459.0 ms and `100M cumsum` from 5,754.3 to 639.5 ms, and each now beats warm `scala run`. `100M dot`, `axpy` and `fused` fill two inputs in one loop, which this writer does not admit; they are unchanged at 9.8 to 10.1 s, and a native two-array fill is the next rnx record. rnx's crumble setup for the one-input kernels fell from 542–614 ms to 41–71 ms, which shortens each cell's slope window; every slope's range overlaps the previous run's.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 5.74 | 285.0 | 1,826.7 | 84.02 | rnx 49.7× faster |
| Fib | execution (native) | 14.40 | 282.8 | 2,068.6 | 84.49 | rnx 19.6× faster |
| Loops | execution (native) | 6.88 | 288.6 | 2,066.8 | 86.37 | rnx 41.9× faster |
| Numeric calls | execution (native) | 7.19 | 283.9 | 2,058.8 | 87.05 | rnx 39.5× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.572 | 0.530 | Scala JIT 1.08× faster | 41, 164 | 45, 180 |
| dot | execution (native) | 0.742 | 0.750 | rnx 1.01× faster | 47, 188 | 28, 112 |
| filtered sum | execution (native) | 0.822 | 1.337 | rnx 1.63× faster | 28, 112 | 17, 68 |
| axpy | execution (native) | 1.003 | 0.791 | Scala JIT 1.27× faster | 35, 140 | 34, 136 |
| fused | execution (native) | 1.530 | 0.909 | Scala JIT 1.68× faster | 21, 84 | 29, 116 |
| cumsum | execution (native) | 0.784 | 0.750 | Scala JIT 1.04× faster | 29, 116 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 351.2 | 577.7 | 2,366.5 | 380.5 | rnx 1.64× faster |
| 100M build via Vec | execution (native) | 7,693.4 | 576.9 | 2,378.6 | 380.7 | scala 13.3× faster |
| 100M sum | execution (native) | 436.2 | 638.6 | 2,464.9 | 436.1 | rnx 1.46× faster |
| 100M dot | execution (native) | 9,849.3 | 973.0 | 2,778.1 | 775.9 | scala 10.1× faster |
| 100M filtered sum | execution (native) | 459.0 | 636.4 | 2,411.7 | 436.9 | rnx 1.39× faster |
| 100M axpy | execution (native) | 9,911.9 | 1,016.9 | 2,849.7 | 820.6 | scala 9.75× faster |
| 100M fused | execution (native) | 10,123.8 | 1,277.7 | 3,073.2 | 1,079.3 | scala 7.92× faster |
| 100M cumsum | execution (native) | 639.5 | 952.1 | 2,764.9 | 750.2 | rnx 1.49× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 5.74 (4.94–5.77) | 285.0 (278.8–291.2) | 1,826.7 (1,809.3–1,911.8) | 84.02 (82.87–103.5) |
| Fib | 14.40 (13.90–16.78) | 282.8 (280.8–295.6) | 2,068.6 (1,997.9–2,097.9) | 84.49 (83.84–86.05) |
| Loops | 6.88 (6.03–7.12) | 288.6 (278.5–308.6) | 2,066.8 (2,032.5–2,083.7) | 86.37 (84.75–88.07) |
| Numeric calls | 7.19 (6.48–7.44) | 283.9 (279.2–313.5) | 2,058.8 (2,035.0–2,132.6) | 87.05 (86.78–96.37) |
| 100M build only | 351.2 (345.2–355.5) | 577.7 (572.3–582.6) | 2,366.5 (2,347.1–2,374.2) | 380.5 (373.7–391.8) |
| 100M build via Vec | 7,693.4 (7,681.8–7,718.7) | 576.9 (569.6–595.6) | 2,378.6 (2,350.8–2,416.0) | 380.7 (378.3–381.7) |
| 100M sum | 436.2 (424.5–457.6) | 638.6 (633.3–642.7) | 2,464.9 (2,385.5–2,485.3) | 436.1 (429.1–437.9) |
| 100M dot | 9,849.3 (9,829.2–9,969.0) | 973.0 (939.7–988.6) | 2,778.1 (2,769.0–2,804.1) | 775.9 (768.9–777.5) |
| 100M filtered sum | 459.0 (443.4–479.2) | 636.4 (632.7–657.8) | 2,411.7 (2,401.4–2,457.3) | 436.9 (430.4–438.9) |
| 100M axpy | 9,911.9 (9,890.8–10,002.9) | 1,016.9 (1,011.7–1,029.7) | 2,849.7 (2,821.7–2,879.5) | 820.6 (815.2–839.7) |
| 100M fused | 10,123.8 (10,106.1–10,132.0) | 1,277.7 (1,235.8–1,295.8) | 3,073.2 (3,061.6–3,125.2) | 1,079.3 (1,060.9–1,098.1) |
| 100M cumsum | 639.5 (634.0–641.6) | 952.1 (915.4–971.9) | 2,764.9 (2,756.9–2,787.1) | 750.2 (745.3–752.9) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.572 (0.506–0.592) | 0.530 (0.494–0.535) | 41 / 703 | 126 / 716 |
| dot | 0.742 (0.656–0.790) | 0.750 (0.590–0.774) | 1007 / 1046 | 162 / 630 |
| filtered sum | 0.822 (0.618–0.847) | 1.337 (1.332–1.380) | 44 / 691 | 115 / 682 |
| axpy | 1.003 (0.758–1.019) | 0.791 (0.787–0.830) | 973 / 1053 | 173 / 807 |
| fused | 1.530 (1.297–1.553) | 0.909 (0.792–0.933) | 987 / 964 | 194 / 791 |
| cumsum | 0.784 (0.675–0.813) | 0.750 (0.677–0.760) | 71 / 682 | 154 / 698 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 285.0 | 242.4 | 1,826.7 | 1,050.7 | 84.02 | 58.21 |
| Fib | 282.8 | 243.0 | 2,068.6 | 1,174.7 | 84.49 | 59.45 |
| Loops | 288.6 | 239.0 | 2,066.8 | 1,174.5 | 86.37 | 62.96 |
| Numeric calls | 283.9 | 237.0 | 2,058.8 | 1,179.6 | 87.05 | 60.67 |
| 100M build only | 577.7 | 540.2 | 2,366.5 | 1,457.2 | 380.5 | 363.5 |
| 100M build via Vec | 576.9 | 532.7 | 2,378.6 | 1,476.6 | 380.7 | 358.6 |
| 100M sum | 638.6 | 580.2 | 2,464.9 | 1,520.7 | 436.1 | 407.7 |
| 100M dot | 973.0 | 877.2 | 2,778.1 | 1,849.7 | 775.9 | 697.8 |
| 100M filtered sum | 636.4 | 577.4 | 2,411.7 | 1,537.4 | 436.9 | 406.9 |
| 100M axpy | 1,016.9 | 922.0 | 2,849.7 | 1,895.0 | 820.6 | 748.6 |
| 100M fused | 1,277.7 | 1,194.9 | 3,073.2 | 2,164.3 | 1,079.3 | 1,017.4 |
| 100M cumsum | 952.1 | 857.5 | 2,764.9 | 1,811.5 | 750.2 | 689.0 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.530 | 0.444 |
| dot | 0.750 | 0.573 |
| filtered sum | 1.337 | 1.343 |
| axpy | 0.791 | 0.631 |
| fused | 0.909 | 0.788 |
| cumsum | 0.750 | 0.623 |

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
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261210`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 875.9 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 390034, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 408245, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 123734, 'package_throttle_count': 3703869}, 'cpu5': {'core_throttle_count': 123734, 'package_throttle_count': 3703869}, 'cpu6': {'core_throttle_count': 1387441, 'package_throttle_count': 3937546}, 'cpu7': {'core_throttle_count': 1387441, 'package_throttle_count': 3937546}}` → `{'cpu4': {'core_throttle_count': 123734, 'package_throttle_count': 3703869}, 'cpu5': {'core_throttle_count': 123734, 'package_throttle_count': 3703869}, 'cpu6': {'core_throttle_count': 1387441, 'package_throttle_count': 3937546}, 'cpu7': {'core_throttle_count': 1387441, 'package_throttle_count': 3937546}}`.
- **Receipt**: `RESULT.json` sha256 `468d153437b5445123a1e536af0eaeb02f739099d5b05facedd73897419e3b30` (kept outside git).
- **Host**: `strix` (`Intel(R) Core(TM) i9-14900K`, kernel `7.0.0-31-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo a90000a342701f5a90db29c6ef8487381289c963; engine 35a9d8a2a108f53187293eb8765ea90493db4c9b; dirty=false)` (published `main` `a90000a342701f5a90db29c6ef8487381289c963`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `54e644dc759b86d0d8124e1b9d91f0dfaf19935c5d1d4199cde48b873c3ee64d`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 | OpenJDK Runtime Environment (build 25.0.5.1+2-1-26.04.1-Ubuntu) | OpenJDK 64-Bit Server VM (build 25.0.5.1+2-1-26.04.1-Ubuntu, mixed mode, sharing)`.
