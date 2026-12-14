# Multi-core array operations on Optiplex · rnx `41245327`

Median nanoseconds per element over seven rounds. Lower is faster. Spread is the largest round slope divided by the smallest, minus one. The two k values give the short pass counts in column order.

The i7-12700K had eight performance cores online with two logical CPUs each. Single-CPU rows use CPU 4. All others share CPUs 0–15. Native rnx uses at most eight participants including the caller. Python libraries and OpenMP use their default thread counts, which can be below 16.

## Reductions

The f64 arrays use exact inputs x[j] = (37j mod 64) / 4 − 8 and y[j] = (11j mod 32) / 2 − 8. NumPy uses sum and @, PyArrow uses sum and multiply followed by sum, and Polars uses Series.sum and Series.dot. The inputs give exact totals in every order. The Java rows appear separately below.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.098 | 0.212 | 1.9% | 0.5% | 666 / 222 |
| rnx, one CPU | 0.302 | 0.500 | 0.6% | 1.1% | 168 / 105 |
| NumPy | 0.337 | 0.208 | 1.0% | 1.7% | 165 / 231 |
| PyArrow | 0.368 | 1.108 | 3.0% | 1.9% | 132 / 66 |
| Polars | 0.238 | 1.025 | 0.5% | 4.0% | 198 / 66 |
| C OpenMP | 0.089 | 0.210 | 6.8% | 2.1% | 666 / 333 |
| C SIMD, one CPU | 0.333 | 0.508 | 4.2% | 3.8% | 165 / 99 |

rnx speedup over CPU 4 is 3.09× for `x.sum()` and 2.36× for `x.dot(y)`.

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.116 | 0.235 | 1.0% | 1.9% | 44 / 22 |
| rnx, one CPU | 0.329 | 0.517 | 0.5% | 1.6% | 16 / 10 |
| NumPy | 0.358 | 0.237 | 2.0% | 1.4% | 15 / 21 |
| PyArrow | 0.379 | 1.149 | 1.3% | 0.8% | 12 / 6 |
| Polars | 0.274 | 1.078 | 0.7% | 1.2% | 18 / 6 |
| C OpenMP | 0.118 | 0.236 | 2.0% | 1.7% | 44 / 22 |
| C SIMD, one CPU | 0.337 | 0.515 | 1.6% | 1.8% | 15 / 9 |

rnx speedup over CPU 4 is 2.82× for `x.sum()` and 2.20× for `x.dot(y)`.

## Writers

AXPY updates y in place in rnx with `y[j] = y[j] + 0.5 * x[j]`. Fused writes `z[j] = x[j] * y[j] + x[j]`. Each pass samples output row p modulo n.

### 10,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.312 | 0.334 | 1.0% | 0.5% | 159 / 176 |
| rnx, one CPU | 0.680 | 0.821 | 5.5% | 2.8% | 84 / 63 |
| NumPy | 1.597 | 1.833 | 0.6% | 1.2% | 36 / 27 |
| PyArrow | 1.382 | 1.522 | 1.1% | 0.9% | 36 / 36 |
| Polars | 1.442 | 1.569 | 3.2% | 2.5% | 36 / 36 |
| C OpenMP | 0.319 | 0.364 | 4.6% | 4.5% | 159 / 132 |
| C SIMD, one CPU | 0.577 | 0.777 | 2.0% | 1.5% | 72 / 63 |

rnx speedup over CPU 4 is 2.18× for `AXPY` and 2.46× for `Fused`.

### 100,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.348 | 0.353 | 1.8% | 1.8% | 15 / 16 |
| rnx, one CPU | 0.699 | 0.837 | 1.2% | 2.0% | 8 / 6 |
| NumPy | 1.631 | 1.824 | 0.6% | 0.7% | 3 / 3 |
| PyArrow | 1.406 | 1.546 | 1.0% | 0.8% | 4 / 3 |
| Polars | 1.605 | 1.633 | 1.9% | 1.9% | 3 / 3 |
| C OpenMP | 0.353 | 0.384 | 1.0% | 0.7% | 15 / 16 |
| C SIMD, one CPU | 0.623 | 0.803 | 2.9% | 3.8% | 8 / 6 |

rnx speedup over CPU 4 is 2.01× for `AXPY` and 2.37× for `Fused`.

## Comparison counts

Each pass compares packed i64 values with 32 or a second array filled with 32. At 10M, (37j mod 64) gives half hits. At 100M every x value is 1 and every row matches. The first two rnx rows enter once per full scan. Each parallel scan creates and joins its own helpers. The outer loop adds `j % n` (zero at exit) to prevent combining passes. Both nested rows are context only. Both nests run all passes per 32,768-row slice, allowing cache reuse. The parallel nest also amortizes thread setup. CPU 4 runs the same AVX2 kernel on the caller alone.

### 10,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.093 | 0.210 | 2.5% | 1.1% | 501 / 296 |
| rnx, once per scan on CPU 4 | 0.311 | 0.495 | 5.5% | 2.1% | 168 / 105 |
| NumPy | 0.394 | 0.577 | 1.0% | 2.2% | 132 / 99 |
| PyArrow | 0.444 | 0.605 | 1.6% | 1.5% | 132 / 99 |
| Polars | 0.253 | 0.476 | 5.1% | 2.9% | 198 / 99 |
| C OpenMP | 0.088 | 0.209 | 1.8% | 4.6% | 668 / 296 |
| C SIMD, one CPU | 0.335 | 0.503 | 4.0% | 8.7% | 165 / 99 |
| rnx, repeated scans, cache reuse | 0.011 | 0.018 | 4.5% | 7.7% | 5344 / 3552 |
| rnx, nested on CPU 4 | 0.077 | 0.126 | 31.0% | 3.6% | 672 / 504 |

rnx speedup over CPU 4 is 3.34× for `x[j] < t` and 2.36× for `x[j] < y[j]`.

### 100,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.113 | 0.232 | 0.2% | 1.0% | 51 / 30 |
| rnx, once per scan on CPU 4 | 0.332 | 0.511 | 0.3% | 0.4% | 14 / 10 |
| NumPy | 0.487 | 0.666 | 0.7% | 1.2% | 12 / 9 |
| PyArrow | 0.459 | 0.622 | 3.7% | 3.7% | 12 / 9 |
| Polars | 0.288 | 0.494 | 4.6% | 1.6% | 18 / 12 |
| C OpenMP | 0.117 | 0.237 | 2.5% | 1.7% | 51 / 30 |
| C SIMD, one CPU | 0.347 | 0.502 | 1.7% | 5.6% | 15 / 12 |
| rnx, repeated scans, cache reuse | 0.011 | 0.018 | 4.6% | 6.8% | 544 / 360 |
| rnx, nested on CPU 4 | 0.077 | 0.126 | 28.4% | 7.1% | 64 / 48 |

rnx speedup over CPU 4 is 2.93× for `x[j] < t` and 2.20× for `x[j] < y[j]`.

## Java parallel streams

This block uses the rnx samples from the reductions panel. Each fresh JVM runs eight warmup passes before the measured passes, with a 3–4 GiB heap and 15 common-pool workers plus the caller.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.098 | 0.212 | 1.9% | 0.5% | 666 / 222 |
| Java parallel streams | 0.154 | 0.232 | 8.8% | 4.7% | 264 / 165 |

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.116 | 0.235 | 1.0% | 1.9% | 44 / 22 |
| Java parallel streams | 0.149 | 0.245 | 22.4% | 6.5% | 48 / 18 |

## Method and provenance

Each round shuffles fresh k and 4k processes with a generator seeded at 445. The slope is the elapsed wall-time difference divided by 3kn. It estimates steady-state work by subtracting setup. Each process must match an exact integer or dyadic oracle. Separate small checks compare every writer element.

The untimed witness on CPUs 0–15 recorded 8 active participants per scan across both pass counts.

The untimed witness on CPU 4 recorded 1 active participant per scan across both pass counts.

C SIMD and OpenMP use `-ffast-math`, which permits reassociation in sum and dot. Native rnx `x.sum()` and `x.dot(y)` use the fixed order of ADR 0444, giving bit-for-bit identical results across core counts for these inputs. NumPy, PyArrow and Polars writers allocate a temporary or a new array on each pass. Java uses a parallel double stream for sum and a parallel index stream with `IntStream.mapToDouble` for dot.

Harness [instructions](../scripts/simd_crumble/many/README.md). C SIMD uses GCC with `-O3 -march=native -ffast-math`. OpenMP adds `-fopenmp`.

Python 3.12.13, NumPy 2.5.5, PyArrow 26.0.1, Polars 2.2.0, gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0, Temurin 25.0.5.1+2.

Runner SHA-256 `0ae6745a96205f219c0bfd7d340cad5f0d4b13203dba7f1ee459134323ade917`.

The counts session interleaved all nine contenders. Separate observations verified one full scan per entry for the headline rows, all passes per entry for the nested rows, AVX2 coverage of every count row and one generated state probe per job. The next two sessions paired a writer with a reduction each. Nano built the clean timed runner with Rust 1.100.1. Optiplex ran all three sessions.

- Counts session (scalar, pair), 830.5 seconds, samples SHA-256 `a7a30de99cb278faa051af6a885a5db8a258ad5b9de9de396dea239948dd45a8`.
- First session (axpy, sum), 741.6 seconds, samples SHA-256 `11c29e9f379acf48c6c75e0d840567035ed3231ce94f17b6ccf5712c0c18a7e7`.
- Second session (fused, dot), 775.8 seconds, samples SHA-256 `30f2f520f3f603383753a72ec8f8eaccb6e2995441d382ea2ce2d10fcca798f9`.
