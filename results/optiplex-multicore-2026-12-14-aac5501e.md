# Multi-core array operations on Optiplex · rnx `aac5501e`

Median nanoseconds per element over seven rounds. Lower is faster. Spread is the largest round slope divided by the smallest, minus one. The two k values give the short pass counts in column order.

The i7-12700K had eight performance cores online with two logical CPUs each. Single-CPU rows use CPU 4. All others share CPUs 0–15. Native rnx uses at most eight participants including the caller. Python libraries and OpenMP use their default thread counts, which can be below 16.

## Reductions

The f64 arrays use exact inputs x[j] = (37j mod 64) / 4 − 8 and y[j] = (11j mod 32) / 2 − 8. NumPy uses sum and @, PyArrow uses sum and multiply followed by sum, and Polars uses Series.sum and Series.dot. The inputs give exact totals in every order. The Java rows appear separately below.

### 10,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.098 | 0.212 | 0.9% | 1.0% | 666 / 222 |
| rnx, one CPU | 0.302 | 0.501 | 6.2% | 3.5% | 168 / 105 |
| NumPy | 0.340 | 0.206 | 3.6% | 3.3% | 165 / 231 |
| PyArrow | 0.367 | 1.106 | 3.0% | 1.6% | 132 / 66 |
| Polars | 0.237 | 1.022 | 3.4% | 2.2% | 231 / 66 |
| C OpenMP | 0.089 | 0.211 | 4.9% | 10.4% | 666 / 222 |
| C SIMD, one CPU | 0.333 | 0.509 | 4.4% | 6.3% | 165 / 99 |

rnx speedup over CPU 4 is 3.10× for `x.sum()` and 2.36× for `x.dot(y)`.

### 100,000,000 elements

| Contender | x.sum() | x.dot(y) | x.sum() spread | x.dot(y) spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.116 | 0.234 | 0.5% | 1.5% | 44 / 22 |
| rnx, one CPU | 0.328 | 0.516 | 0.5% | 1.0% | 16 / 10 |
| NumPy | 0.358 | 0.239 | 5.3% | 3.2% | 15 / 21 |
| PyArrow | 0.376 | 1.151 | 2.1% | 1.9% | 15 / 6 |
| Polars | 0.274 | 1.074 | 1.1% | 1.4% | 18 / 6 |
| C OpenMP | 0.118 | 0.236 | 1.7% | 1.7% | 44 / 22 |
| C SIMD, one CPU | 0.339 | 0.517 | 2.6% | 1.5% | 15 / 9 |

rnx speedup over CPU 4 is 2.82× for `x.sum()` and 2.20× for `x.dot(y)`.

## Writers

AXPY updates y in place in rnx with `y[j] = y[j] + 0.5 * x[j]`. Fused writes `z[j] = x[j] * y[j] + x[j]`. Each pass samples output row p modulo n.

### 10,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.312 | 0.334 | 0.7% | 0.8% | 159 / 176 |
| rnx, one CPU | 0.682 | 0.821 | 1.2% | 0.8% | 84 / 63 |
| NumPy | 1.586 | 1.809 | 2.8% | 1.9% | 36 / 27 |
| PyArrow | 1.378 | 1.513 | 3.8% | 2.8% | 36 / 36 |
| Polars | 1.417 | 1.572 | 5.7% | 2.2% | 36 / 36 |
| C OpenMP | 0.323 | 0.366 | 5.6% | 4.2% | 159 / 132 |
| C SIMD, one CPU | 0.577 | 0.778 | 3.0% | 1.6% | 72 / 63 |

rnx speedup over CPU 4 is 2.18× for `AXPY` and 2.46× for `Fused`.

### 100,000,000 elements

| Contender | AXPY | Fused | AXPY spread | Fused spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx | 0.347 | 0.352 | 1.4% | 1.9% | 15 / 16 |
| rnx, one CPU | 0.698 | 0.835 | 0.7% | 1.3% | 8 / 6 |
| NumPy | 1.623 | 1.824 | 3.1% | 3.3% | 3 / 3 |
| PyArrow | 1.403 | 1.548 | 2.0% | 6.0% | 4 / 3 |
| Polars | 1.581 | 1.647 | 13.1% | 3.9% | 3 / 3 |
| C OpenMP | 0.354 | 0.383 | 1.0% | 2.9% | 15 / 12 |
| C SIMD, one CPU | 0.613 | 0.790 | 5.6% | 2.3% | 8 / 6 |

rnx speedup over CPU 4 is 2.01× for `AXPY` and 2.37× for `Fused`.

## Comparison counts

Each pass compares packed i64 values with 32 or a second array filled with 32. At 10M, (37j mod 64) gives half hits. At 100M every x value is 1 and every row matches. The first two rnx rows enter once per full scan. Each parallel scan creates and joins its own helpers. The outer loop adds `j % n` (zero at exit) to prevent combining passes. Both nested rows are context only. The parallel nest runs all passes per 32,768-row slice, reusing cache and amortizing thread setup. The nested CPU 4 run stays sequential.

### 10,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.155 | 0.233 | 6.8% | 1.9% | 501 / 296 |
| rnx, once per scan on CPU 4 | 0.991 | 1.314 | 6.7% | 5.4% | 63 / 42 |
| NumPy | 0.394 | 0.574 | 4.0% | 2.9% | 132 / 99 |
| PyArrow | 0.444 | 0.605 | 6.4% | 3.8% | 132 / 99 |
| Polars | 0.263 | 0.474 | 5.6% | 3.9% | 198 / 99 |
| C OpenMP | 0.088 | 0.210 | 2.8% | 3.7% | 668 / 296 |
| C SIMD, one CPU | 0.332 | 0.515 | 7.3% | 5.9% | 165 / 99 |
| rnx, repeated scans, cache reuse | 0.164 | 0.192 | 10.0% | 6.2% | 334 / 296 |
| rnx, nested on CPU 4 | 1.185 | 1.380 | 2.0% | 8.0% | 42 / 42 |

rnx speedup over CPU 4 is 6.39× for `x[j] < t` and 5.65× for `x[j] < y[j]`.

### 100,000,000 elements

| Contender | x[j] < t | x[j] < y[j] | x[j] < t spread | x[j] < y[j] spread | k (1 / 2) |
|---|---:|---:|---:|---:|---:|
| rnx, once per scan | 0.158 | 0.240 | 2.0% | 1.1% | 34 / 30 |
| rnx, once per scan on CPU 4 | 1.096 | 1.410 | 1.5% | 1.5% | 6 / 4 |
| NumPy | 0.488 | 0.664 | 2.7% | 2.4% | 12 / 9 |
| PyArrow | 0.464 | 0.622 | 8.6% | 2.9% | 12 / 9 |
| Polars | 0.288 | 0.495 | 6.9% | 1.7% | 21 / 12 |
| C OpenMP | 0.117 | 0.237 | 1.7% | 1.2% | 51 / 30 |
| C SIMD, one CPU | 0.348 | 0.504 | 1.0% | 7.8% | 15 / 12 |
| rnx, repeated scans, cache reuse | 0.165 | 0.192 | 5.9% | 2.9% | 34 / 30 |
| rnx, nested on CPU 4 | 1.231 | 1.444 | 0.4% | 0.7% | 4 / 4 |

rnx speedup over CPU 4 is 6.95× for `x[j] < t` and 5.88× for `x[j] < y[j]`.

## Java parallel streams

This block uses the rnx samples from the reductions panel. Each fresh JVM runs eight warmup passes before the measured passes, with a 3–4 GiB heap and 15 common-pool workers plus the caller.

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

## Method and provenance

Each round shuffles fresh k and 4k processes with a generator seeded at 445. The slope is the elapsed wall-time difference divided by 3kn. It estimates steady-state work by subtracting setup. Each process must match an exact integer or dyadic oracle. Separate small checks compare every writer element.

The untimed witness on CPUs 0–15 recorded 8 active participants per scan across both pass counts.

The untimed witness on CPU 4 recorded 1 active participant per scan across both pass counts.

C SIMD and OpenMP use `-ffast-math`, which permits reassociation in sum and dot. Native rnx `x.sum()` and `x.dot(y)` use the fixed order of ADR 0444, giving bit-for-bit identical results across core counts for these inputs. NumPy, PyArrow and Polars writers allocate a temporary or a new array on each pass. Java uses a parallel double stream for sum and a parallel index stream with `IntStream.mapToDouble` for dot.

Harness [instructions](../scripts/simd_crumble/many/README.md). C SIMD uses GCC with `-O3 -march=native -ffast-math`. OpenMP adds `-fopenmp`.

Python 3.12.13, NumPy 2.5.5, PyArrow 26.0.1, Polars 2.2.0, gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0, Temurin 25.0.5.1+2.

Runner SHA-256 `8879f19b53f4ee4b00ecabbbf3d476042bd1940090f4f00a099528409e93da13`.

The first two sessions supply the writer and reduction panels. The third replaces every count measurement from those sessions, interleaving the new once-per-scan rows with the nested and library rows. The separate witness checked P = 1 on every entry in the new rows.

- First session (axpy, scalar, sum), 1056.4 seconds, samples SHA-256 `6d23f326bc0863cd9488265571a8a86b78318cf349e8511648bf27dc08fea0a3`.
- Second session (fused, pair, dot), 1103.2 seconds, samples SHA-256 `cc99092cd435eac7d767b5c49dc3130d2445eadacac75ce8e965d6d0c39189ad`.
- Counts session (scalar, pair), 846.1 seconds, samples SHA-256 `f7ce74d9021a0507aebea95021b6fd6aad17592b1c1d348a7cb7899733ff04e2`.
