# Multi-core array operations on Optiplex · rnx `a173bbe4`

Median nanoseconds per element over seven rounds. Lower is faster. Spread is the largest round slope divided by the smallest, minus one. The two k values give the short pass counts in column order.

The i7-12700K had eight performance cores online with two logical CPUs each. Single-CPU rows use CPU 4. All others share CPUs 0–15. Native rnx uses at most eight participants including the caller. Python libraries and OpenMP use their default thread counts, which can be below 16.

## Reductions

The f64 arrays use exact inputs x[j] = (37j mod 64) / 4 − 8 and y[j] = (11j mod 32) / 2 − 8. NumPy uses sum and @, PyArrow uses sum and multiply followed by sum, and Polars uses Series.sum and Series.dot. The inputs give exact totals in every order. The Java rows appear separately below.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.100 | 0.214 | 1.1% | 1.1% | 666 / 222 |
| rnx, one CPU | 0.303 | 0.503 | 2.8% | 1.6% | 168 / 105 |
| NumPy | 0.338 | 0.209 | 2.1% | 3.7% | 165 / 231 |
| PyArrow | 0.367 | 1.115 | 2.8% | 1.1% | 132 / 66 |
| Polars | 0.238 | 1.022 | 43.5% | 3.0% | 198 / 66 |
| C OpenMP | 0.088 | 0.213 | 10.6% | 2.9% | 666 / 222 |
| C SIMD, one CPU | 0.334 | 0.510 | 3.9% | 4.5% | 165 / 99 |

rnx speedup over CPU 4 is 3.04× for `x.sum()` and 2.35× for `x.dot(y)`.

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.117 | 0.236 | 0.8% | 1.2% | 44 / 22 |
| rnx, one CPU | 0.330 | 0.519 | 0.8% | 1.8% | 16 / 10 |
| NumPy | 0.360 | 0.239 | 2.1% | 1.5% | 15 / 21 |
| PyArrow | 0.381 | 1.155 | 4.0% | 1.5% | 15 / 6 |
| Polars | 0.275 | 1.080 | 2.2% | 0.6% | 18 / 6 |
| C OpenMP | 0.119 | 0.239 | 2.0% | 1.8% | 44 / 22 |
| C SIMD, one CPU | 0.337 | 0.520 | 1.5% | 1.5% | 15 / 9 |

rnx speedup over CPU 4 is 2.81× for `x.sum()` and 2.20× for `x.dot(y)`.

## Writers

AXPY updates y in place in rnx with `y[j] = y[j] + 0.5 * x[j]`. Fused writes `z[j] = x[j] * y[j] + x[j]`. Each pass samples output row p modulo n.

### 10,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.315 | 0.337 | 0.7% | 0.4% | 159 / 176 |
| rnx, one CPU | 0.684 | 0.829 | 5.9% | 3.1% | 84 / 63 |
| NumPy | 1.606 | 1.839 | 0.6% | 1.0% | 36 / 27 |
| PyArrow | 1.379 | 1.535 | 2.2% | 1.8% | 36 / 36 |
| Polars | 1.447 | 1.568 | 2.9% | 2.6% | 36 / 36 |
| C OpenMP | 0.325 | 0.365 | 1.0% | 3.4% | 159 / 132 |
| C SIMD, one CPU | 0.579 | 0.784 | 1.8% | 2.7% | 72 / 63 |

rnx speedup over CPU 4 is 2.17× for `AXPY` and 2.46× for `Fused`.

### 100,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.349 | 0.354 | 0.2% | 0.3% | 15 / 16 |
| rnx, one CPU | 0.703 | 0.840 | 0.9% | 0.7% | 8 / 6 |
| NumPy | 1.638 | 1.837 | 0.3% | 0.3% | 3 / 3 |
| PyArrow | 1.406 | 1.547 | 1.0% | 2.1% | 3 / 3 |
| Polars | 1.606 | 1.634 | 2.4% | 2.6% | 3 / 3 |
| C OpenMP | 0.356 | 0.385 | 0.4% | 1.3% | 15 / 16 |
| C SIMD, one CPU | 0.615 | 0.801 | 6.4% | 2.3% | 8 / 6 |

rnx speedup over CPU 4 is 2.01× for `AXPY` and 2.37× for `Fused`.

## Comparison counts

Each pass compares packed i64 values with 32 or a second array filled with 32. At 10M, (37j mod 64) gives half hits. At 100M every x value is 1 and every row matches. The first two rnx rows enter once per full scan. Each parallel scan creates and joins its own helpers. The outer loop adds `j % n` (zero at exit) to prevent combining passes. Both nested rows are context only. Both nests run all passes per 32,768-row slice, allowing cache reuse. The parallel nest also amortizes thread setup. CPU 4 runs the same AVX2 kernel on the caller alone.

### 10,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.095 | 0.213 | 3.2% | 0.9% | 501 / 296 |
| rnx, once per scan on CPU 4 | 0.314 | 0.499 | 19.1% | 2.2% | 168 / 105 |
| NumPy | 0.396 | 0.577 | 2.9% | 0.8% | 132 / 99 |
| PyArrow | 0.446 | 0.605 | 1.6% | 3.7% | 132 / 99 |
| Polars | 0.262 | 0.478 | 6.5% | 1.6% | 198 / 99 |
| C OpenMP | 0.088 | 0.212 | 2.2% | 3.3% | 668 / 296 |
| C SIMD, one CPU | 0.333 | 0.514 | 6.1% | 6.2% | 165 / 99 |
| rnx, repeated scans, cache reuse | 0.011 | 0.018 | 5.9% | 6.9% | 5344 / 3552 |
| rnx, nested on CPU 4 | 0.079 | 0.125 | 27.9% | 4.5% | 672 / 504 |

rnx speedup over CPU 4 is 3.29× for `x[j] < t` and 2.35× for `x[j] < y[j]`.

### 100,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.114 | 0.234 | 0.4% | 0.6% | 51 / 30 |
| rnx, once per scan on CPU 4 | 0.333 | 0.512 | 1.8% | 0.6% | 14 / 10 |
| NumPy | 0.489 | 0.668 | 0.3% | 1.5% | 12 / 9 |
| PyArrow | 0.460 | 0.626 | 2.2% | 1.5% | 12 / 9 |
| Polars | 0.288 | 0.493 | 4.5% | 1.5% | 18 / 12 |
| C OpenMP | 0.119 | 0.238 | 3.8% | 3.1% | 51 / 30 |
| C SIMD, one CPU | 0.349 | 0.508 | 2.1% | 7.3% | 15 / 12 |
| rnx, repeated scans, cache reuse | 0.011 | 0.018 | 7.8% | 10.2% | 544 / 360 |
| rnx, nested on CPU 4 | 0.078 | 0.126 | 36.9% | 7.5% | 64 / 48 |

rnx speedup over CPU 4 is 2.92× for `x[j] < t` and 2.19× for `x[j] < y[j]`.

## Java parallel streams

This block uses the rnx samples from the reductions panel. Each fresh JVM runs eight warmup passes before the measured passes, with a 3–4 GiB heap and 15 common-pool workers plus the caller.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.100 | 0.214 | 1.1% | 1.1% | 666 / 222 |
| Java parallel streams | 0.153 | 0.230 | 3.8% | 14.9% | 264 / 231 |

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.117 | 0.236 | 0.8% | 1.2% | 44 / 22 |
| Java parallel streams | 0.150 | 0.249 | 5.0% | 4.4% | 48 / 21 |

## Method and provenance

Each round shuffles fresh k and 4k processes with a generator seeded at 445. The slope is the elapsed wall-time difference divided by 3kn. It estimates steady-state work by subtracting setup. Each process must match an exact integer or dyadic oracle. Separate small checks compare every writer element.

The untimed witness on CPUs 0–15 recorded 8 active participants per scan across both pass counts.

The untimed witness on CPU 4 recorded 1 active participant per scan across both pass counts.

C SIMD and OpenMP use `-ffast-math`, which permits reassociation in sum and dot. Native rnx `x.sum()` and `x.dot(y)` use the fixed order of ADR 0444, giving bit-for-bit identical results across core counts for these inputs. NumPy, PyArrow and Polars writers allocate a temporary or a new array on each pass. Java uses a parallel double stream for sum and a parallel index stream with `IntStream.mapToDouble` for dot.

Harness [instructions](../scripts/simd_crumble/many/README.md). C SIMD uses GCC with `-O3 -march=native -ffast-math`. OpenMP adds `-fopenmp`.

Python 3.12.13, NumPy 2.5.5, PyArrow 26.0.1, Polars 2.2.0, gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0, Temurin 25.0.5.1+2.

Runner SHA-256 `252f1e81fa90329f4a8b91a281fea7bce86a582315e6bfa489ed3d7fbaf5ec23`.

The counts session interleaved all nine contenders. Separate observations verified one full scan per entry for the headline rows, all passes per entry for the nested rows, AVX2 coverage of every count row and one generated state probe per job. The next two sessions paired a writer with a reduction each. Nano built the clean timed runner with Rust 1.100.1. Optiplex ran all three sessions.

- Counts session (scalar, pair), 834.8 seconds, samples SHA-256 `a98cd005554bfaf1eeb7d2299b3bba95b8bf7e741c8c5385b292c30620c9ff93`.
- First session (axpy, sum), 732.3 seconds, samples SHA-256 `2bf1f0478c6a7e4d8caab0c2ebe9e64ab113596d1d32a49ff8895ef7a5b6734d`.
- Second session (fused, dot), 765.4 seconds, samples SHA-256 `37174c029cab2345b714d2e5464f7aa964c15bd5b47fe4dcd820eb6d6663a923`.
