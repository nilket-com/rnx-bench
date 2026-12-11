# rnx vs Scala 3 on strix · 2026-12-10 at rnx f2577eba

Measured on strix (Intel(R) Core(TM) i9-14900K, pinned to CPU 4) using published rnx `f2577eba` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.

**Since the [2026-12-10 report at `f684fa70`](rnx-vs-scala-2026-12-10-f684fa70.md):** two rnx records. ADR 0435 runs the native `axpy` loop two rows per 128-bit vector instruction, and ADR 0436 does the same for the two-source `fused` writer; both keep the scalar order of operations, so every result is bit-for-bit unchanged. In the 10M kernel slopes `axpy` fell from 0.946 to 0.807 ns/element against Scala's 0.799, and `fused` from 1.018 to 0.948 against 0.946; the other four kernels are within their ranges of the previous run. Scala's own `sum` slope moved from 0.459 to 0.531 between runs on unchanged Scala, which is the JIT's run-to-run variation, not an rnx change. Against the C2 JIT, rnx now wins `filtered sum` by 1.69× and Scala wins `cumsum` by 1.04× with no overlap in their ranges; `sum`, `dot`, `axpy` and `fused` are within 1% with overlapping ranges. A plain C SSE2 loop on the same core runs `axpy` at 0.627 and `fused` at 0.877 ns/element at 10M ([streaming bandwidth on strix](strix-bandwidth-2026-12-10.md)), so `fused` is within about 8% of that streaming floor while `axpy` still has a gap of about a quarter to explain. The 100M programs spend most of their time building inputs and moved little: `axpy` 585.9 to 573.5 ms and `fused` 662.2 to 655.2 ms. Every 100M row still beats the prebuilt Scala jar, by 1.30× (`filtered sum`) to 2.00× (`cumsum`), and warm `scala run` by 1.78× to 2.54×. The light scripts are unchanged within their ranges.

## Light scripts: source to process exit (CPU 4, median ms)

Median of 9 shuffled samples (lower is faster).

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| Print 42 | execution (native) | 5.71 | 284.5 | 1,836.7 | 83.90 | rnx 49.8× faster |
| Fib | execution (native) | 14.45 | 284.8 | 2,064.2 | 84.17 | rnx 19.7× faster |
| Loops | execution (native) | 6.81 | 293.1 | 2,048.7 | 86.58 | rnx 43.1× faster |
| Numeric calls | execution (native) | 7.08 | 283.2 | 2,069.2 | 86.86 | rnx 40.0× faster |

## Kernel throughput: 10,000,000 f64 elements, crumble slope (CPU 4, median ns/element)

In one process, build arrays once and run `k` and `4k` passes; report the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × 10,000,000)` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.

| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |
|---|---|---:|---:|---:|---|---|
| sum | execution (native) | 0.532 | 0.531 | Scala JIT 1.00× faster | 43, 172 | 42, 168 |
| dot | execution (native) | 0.722 | 0.712 | Scala JIT 1.01× faster | 32, 128 | 31, 124 |
| filtered sum | execution (native) | 0.789 | 1.338 | rnx 1.69× faster | 29, 116 | 17, 68 |
| axpy | execution (native) | 0.807 | 0.799 | Scala JIT 1.01× faster | 29, 116 | 28, 112 |
| fused | execution (native) | 0.948 | 0.946 | Scala JIT 1.00× faster | 24, 96 | 31, 124 |
| cumsum | execution (native) | 0.773 | 0.745 | Scala JIT 1.04× faster | 30, 120 | 31, 124 |

## Build 100M f64 array + one pass: source to process exit (CPU 4, median ms)

Median of 5 shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.

| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |
|---|---|---:|---:|---:|---:|---:|
| 100M build only | execution (native) | 230.7 | 586.8 | 2,373.6 | 386.6 | rnx 2.54× faster |
| 100M build via Vec | execution (native) | 7,588.1 | 578.7 | 2,361.5 | 385.3 | scala 13.1× faster |
| 100M sum | execution (native) | 311.0 | 646.6 | 2,459.2 | 440.9 | rnx 2.08× faster |
| 100M dot | execution (native) | 520.6 | 970.2 | 2,787.6 | 780.1 | rnx 1.86× faster |
| 100M filtered sum | execution (native) | 335.0 | 638.8 | 2,455.0 | 436.7 | rnx 1.91× faster |
| 100M axpy | execution (native) | 573.5 | 1,020.8 | 2,838.1 | 827.5 | rnx 1.78× faster |
| 100M fused | execution (native) | 655.2 | 1,289.8 | 3,105.3 | 1,083.7 | rnx 1.97× faster |
| 100M cumsum | execution (native) | 380.9 | 953.1 | 2,790.0 | 761.3 | rnx 2.50× faster |

## Spread (CPU 4, median and min–max)

### End-to-end (ms)

| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |
|---|---:|---:|---:|---:|
| Print 42 | 5.71 (4.80–5.96) | 284.5 (279.3–290.9) | 1,836.7 (1,790.6–1,862.9) | 83.90 (82.83–84.80) |
| Fib | 14.45 (13.84–14.59) | 284.8 (280.3–297.6) | 2,064.2 (2,039.2–2,079.7) | 84.17 (83.22–85.34) |
| Loops | 6.81 (6.08–7.02) | 293.1 (279.9–311.7) | 2,048.7 (2,002.9–2,093.9) | 86.58 (84.86–97.91) |
| Numeric calls | 7.08 (6.40–7.25) | 283.2 (279.9–318.3) | 2,069.2 (2,041.7–2,117.3) | 86.86 (85.87–87.44) |
| 100M build only | 230.7 (229.3–231.4) | 586.8 (576.9–589.6) | 2,373.6 (2,337.0–2,404.8) | 386.6 (385.1–387.5) |
| 100M build via Vec | 7,588.1 (7,552.7–7,645.2) | 578.7 (572.1–583.8) | 2,361.5 (2,339.9–2,380.0) | 385.3 (382.6–388.1) |
| 100M sum | 311.0 (298.6–311.3) | 646.6 (638.9–656.4) | 2,459.2 (2,456.5–2,501.0) | 440.9 (440.4–446.9) |
| 100M dot | 520.6 (499.0–522.1) | 970.2 (938.7–1,007.3) | 2,787.6 (2,744.4–2,821.4) | 780.1 (745.6–789.5) |
| 100M filtered sum | 335.0 (334.2–353.8) | 638.8 (623.9–648.6) | 2,455.0 (2,397.8–2,499.9) | 436.7 (431.5–462.1) |
| 100M axpy | 573.5 (566.1–595.6) | 1,020.8 (1,016.7–1,045.3) | 2,838.1 (2,803.6–2,850.8) | 827.5 (792.5–846.2) |
| 100M fused | 655.2 (642.1–656.1) | 1,289.8 (1,263.0–1,307.9) | 3,105.3 (3,076.6–3,192.2) | 1,083.7 (1,067.5–1,088.7) |
| 100M cumsum | 380.9 (368.0–381.7) | 953.1 (939.9–975.2) | 2,790.0 (2,784.7–2,824.7) | 761.3 (757.2–773.9) |

### Kernel throughput (ns/element)

| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |
|---|---:|---:|---:|---:|
| sum | 0.532 (0.461–0.560) | 0.531 (0.530–0.558) | 35 / 687 | 129 / 669 |
| dot | 0.722 (0.648–0.724) | 0.712 (0.608–0.754) | 51 / 693 | 172 / 662 |
| filtered sum | 0.789 (0.789–0.820) | 1.338 (1.316–1.340) | 32 / 687 | 118 / 682 |
| axpy | 0.807 (0.790–0.835) | 0.799 (0.788–0.799) | 53 / 703 | 168 / 671 |
| fused | 0.948 (0.887–0.961) | 0.946 (0.743–0.955) | 56 / 683 | 183 / 880 |
| cumsum | 0.773 (0.771–0.805) | 0.745 (0.714–0.749) | 37 / 696 | 160 / 692 |

## JVM 4-CPU sensitivity check (CPUs 4–7 vs CPU 4)

Every lane in the main tables is pinned to CPU 4 (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to CPUs 4–7 (Bloop restarted on CPUs 4–7; 7 light / 5 heavy samples; 3 crumble rounds).

### End-to-end (median ms)

| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |
|---|---:|---:|---:|---:|---:|---:|
| Print 42 | 284.5 | 240.4 | 1,836.7 | 1,068.5 | 83.90 | 62.31 |
| Fib | 284.8 | 239.9 | 2,064.2 | 1,191.4 | 84.17 | 64.39 |
| Loops | 293.1 | 242.8 | 2,048.7 | 1,162.7 | 86.58 | 64.74 |
| Numeric calls | 283.2 | 239.0 | 2,069.2 | 1,190.3 | 86.86 | 60.31 |
| 100M build only | 586.8 | 543.5 | 2,373.6 | 1,502.3 | 386.6 | 364.9 |
| 100M build via Vec | 578.7 | 542.7 | 2,361.5 | 1,478.2 | 385.3 | 362.6 |
| 100M sum | 646.6 | 579.6 | 2,459.2 | 1,536.7 | 440.9 | 408.7 |
| 100M dot | 970.2 | 881.0 | 2,787.6 | 1,841.7 | 780.1 | 707.9 |
| 100M filtered sum | 638.8 | 590.8 | 2,455.0 | 1,541.8 | 436.7 | 409.4 |
| 100M axpy | 1,020.8 | 936.1 | 2,838.1 | 1,916.5 | 827.5 | 751.4 |
| 100M fused | 1,289.8 | 1,198.5 | 3,105.3 | 2,181.8 | 1,083.7 | 1,028.8 |
| 100M cumsum | 953.1 | 871.0 | 2,790.0 | 1,832.2 | 761.3 | 692.4 |

### Kernel throughput (Scala steady-state JIT, median ns/element)

| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |
|---|---:|---:|
| sum | 0.531 | 0.447 |
| dot | 0.712 | 0.566 |
| filtered sum | 1.338 | 1.333 |
| axpy | 0.799 | 0.641 |
| fused | 0.946 | 0.785 |
| cumsum | 0.745 | 0.628 |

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
- **Schedule & pinning**: Main pass ran on CPU 4 (seed `20261210`): 2 warmup + 9 light blocks, 1 warmup + 5 heavy blocks, and 5 crumble slope rounds. Sensitivity pass ran on CPUs 4–7. Total timed duration: 667.4 s.
- **Bloop affinity observed**: 1-CPU `{'running': True, 'pids': [{'pid': 364299, 'cpus_allowed_list': '4'}]}`; 4-CPU `{'running': True, 'pids': [{'pid': 382444, 'cpus_allowed_list': '4-7'}]}`.
- **Thermal throttle counters**: `{'cpu4': {'core_throttle_count': 126754, 'package_throttle_count': 3775845}, 'cpu5': {'core_throttle_count': 126754, 'package_throttle_count': 3775845}, 'cpu6': {'core_throttle_count': 1407788, 'package_throttle_count': 4013155}, 'cpu7': {'core_throttle_count': 1407788, 'package_throttle_count': 4013155}}` → `{'cpu4': {'core_throttle_count': 126754, 'package_throttle_count': 3775845}, 'cpu5': {'core_throttle_count': 126754, 'package_throttle_count': 3775845}, 'cpu6': {'core_throttle_count': 1407788, 'package_throttle_count': 4013155}, 'cpu7': {'core_throttle_count': 1407788, 'package_throttle_count': 4013155}}`.
- **Receipt**: `RESULT.json` sha256 `65abc5f02a40e25217231533d983e28a9952c08bf1cb8f00dce264e693b846e4` (kept outside git).
- **Host**: `strix` (`Intel(R) Core(TM) i9-14900K`, kernel `7.0.0-31-generic`, `no_turbo=0`, `governor=powersave`).
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo f2577ebae60519b869d3164d7d7f1f2194d7ad6a; engine de59ae51abe23533cc876ef5576b0b4c618607fe; dirty=false)` (published `main` `f2577ebae60519b869d3164d7d7f1f2194d7ad6a`).
- **Scala**: `Scala code runner version: 1.18.0 / Scala version (default): 3.10.1` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `54e644dc759b86d0d8124e1b9d91f0dfaf19935c5d1d4199cde48b873c3ee64d`).
- **JDK**: `openjdk version "25.0.5.1" 2026-11-17 | OpenJDK Runtime Environment (build 25.0.5.1+2-1-26.04.1-Ubuntu) | OpenJDK 64-Bit Server VM (build 25.0.5.1+2-1-26.04.1-Ubuntu, mixed mode, sharing)`.
