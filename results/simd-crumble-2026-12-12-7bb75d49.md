# SIMD crumble · 2026-12-12 · rnx `7bb75d49`

**Pipeline refresh only.** [New pipeline tables](#pipeline-group--rnx-7bb75d49) follow the unchanged [December 12 primitive measurements](simd-crumble-2026-12-12-ae5e5175.md) at `ae5e5175`.

At 10M rows and 50% selected, rnx fused had the lowest median at **1.20 ns per row**, down from 4.52 on December 7. C SIMD with 128-row crumbs took 1.30, Polars lazy 1.66 and DuckDB 2.46. At 5% selected, Polars lazy led at 0.774 and rnx fused took 1.21.

At 1M rows and 50% selected, rnx fused went from 4.51 to 1.12 ns per row. C SIMD with 1,024-row crumbs led at 0.950. At 5%, rnx fused went from 1.39 to 1.21 at 1M and from 1.67 to 1.21 at 10M. These comparisons with [December 7](simd-crumble-2026-12-07-5860be67.md) span multiple releases and include run-to-run variation.

## Primitive group · rnx `ae5e5175` · unchanged from 2026-12-12

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo ae5e517536f0612e515353304a6082134fb90300; engine 654c8b01a7bfc907dde89c8695dd87c7b9133679; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.351 | 0.433 | 0.0947 | 0.562 | 0.811 | 0.86 | 0.989 |
| rnx native off | 36.6 | 50.9 | 37.2 | 56.4 | 63.3 | 69.3 | 47.3 |
| numpy | 0.4 | 0.442 | 0.196 | 2.92 | 0.638 | 0.85 | 2.33 |
| pyarrow | 1.7 | 3.38 | 1.55 | 8.38 | 4.8 | 3.4 | 3.48 |
| pandas | 4.04 | 14 | 3.32 | 51.5 | 38.9 | 27.5 | 9.1 |
| polars | 0.16 | 0.561 | 0.105 | 3.1 | 3.43 | 2.17 | 15.1 |
| Python | 2.75 | 16.8 | 1.24 | 10.3 | 19 | 17.9 | 10.1 |
| C scalar | 0.326 | 0.332 | 0.188 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0751 | 0.0791 | 0.188 | 0.0761 | 0.0866 | 0.0822 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.352 | 0.426 | 0.0882 | 0.575 | 0.199 | 0.214 | 0.357 |
| rnx native off | 37.1 | 50.4 | 37.2 | 56.4 | 62.9 | 70 | 48.2 |
| numpy | 0.118 | 0.102 | 0.0266 | 1.83 | 0.266 | 0.604 | 1.57 |
| pyarrow | 0.196 | 0.365 | 0.0266 | 1.33 | 0.414 | 0.429 | 1.53 |
| pandas | 0.262 | 0.315 | 0.242 | 3.32 | 1.24 | 1.29 | 1.96 |
| polars | 0.0362 | 0.191 | 0.00155 | 0.305 | 0.396 | 0.413 | 2.45 |
| Python | 2.73 | 16.5 | 1.22 | 10.3 | 18.1 | 17.3 | 9.21 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.239 | 0.352 |
| C SIMD | 0.0878 | 0.128 | 0.176 | 0.0882 | 0.181 | 0.193 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.356 | 0.45 | 0.0882 | 0.6 | 0.246 | 0.358 | 0.372 |
| rnx native off | 37 | 50.3 | 37.2 | 56.8 | 63.1 | 68.7 | 48.1 |
| numpy | 0.132 | 0.153 | 0.0236 | 1.83 | 0.437 | 0.695 | 1.55 |
| pyarrow | 0.174 | 0.622 | 0.00437 | 1.23 | 0.795 | 0.757 | 1.52 |
| pandas | 0.263 | 0.178 | 0.25 | 2.69 | 1.07 | 1.01 | 1.98 |
| polars | 0.0871 | 0.402 | 0.000119 | 0.362 | 0.615 | 0.717 | 2.28 |
| Python | 3.32 | 17 | 1.23 | 10.6 | 25.5 | 24.6 | 14.1 |
| C scalar | 0.352 | 0.364 | 0.176 | 0.353 | 0.37 | 0.395 | 0.359 |
| C SIMD | 0.101 | 0.183 | 0.176 | 0.108 | 0.241 | 0.32 | 0.364 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.485 | 0.608 | 0.089 | 0.635 | 0.637 | 0.785 | 0.644 |
| rnx native off | 37.1 | 51 | 37.2 | 57.4 | 63.9 | 68.9 | 48.4 |
| numpy | 0.325 | 0.459 | 0.0245 | 2.61 | 1.47 | 1.78 | 2.14 |
| pyarrow | 0.391 | 1.16 | 0.0029 | 1.77 | 1.41 | 1.53 | 1.63 |
| pandas | 0.72 | 0.468 | 0.272 | 4.6 | 2.42 | 2.6 | 3.52 |
| polars | 0.268 | 0.983 | 1.73e-05 | 0.972 | 1.32 | 1.48 | 2.45 |
| Python | 3.25 | 16.6 | 1.42 | 11.1 | 27.8 | 27.5 | 18.7 |
| C scalar | 0.54 | 0.651 | 0.178 | 0.565 | 0.777 | 0.86 | 0.717 |
| C SIMD | 0.302 | 0.499 | 0.178 | 0.321 | 0.597 | 0.759 | 0.719 |

### Notes

- The timed array-writing kernels are observed through their checksums: `axpy` by the final sum of `y`, `fused` by one changing lane per pass, `cumsum` by its last lane per pass. Timed C also adds a full-array memory barrier per pass. Only a separate untimed control compares the complete final output arrays with scalar C (54 contender, kernel and length cells, all equal).
- rnx holds every array as a packed `std::num::Array`, the destinations of `axpy`, `fused` and `cumsum` included. Reports before rnx `14de248f` used ordinary vectors for those destinations, because a packed array could not be assigned into before ADR 0402.
- `C SIMD` is the SIMD-enabled build (`-O3 -march=native -ffast-math`); its per-kernel instruction choice is not verified.
- `fused` is a multiply followed by an add. The SIMD-enabled C build may contract it to a fused multiply-add; the exact inputs make the two indistinguishable here.
- Polars has the sub-picosecond Boolean `count` cells. Polars and pyarrow both reuse one input Series or Array across passes, so their counts may come from a cached or bitmap count rather than a fresh scan of each value.

### Time to first result, 1,000,000 elements, one pass

Milliseconds from process start to exit, imports and input construction included.

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 201.6 | 208.3 | 198.7 | 202.1 | 207.9 | 223.5 | 218.2 |
| rnx native off | 218.6 | 236.5 | 216.1 | 238.5 | 288.0 | 293.8 | 268.1 |
| numpy | 49.3 | 49.5 | 49.5 | 51.3 | 49.9 | 50.1 | 50.6 |
| pyarrow | 180.7 | 182.5 | 179.2 | 182.9 | 184.8 | 184.3 | 182.8 |
| pandas | 186.2 | 187.3 | 185.6 | 192.8 | 188.7 | 189.4 | 191.2 |
| polars | 119.1 | 121.3 | 118.1 | 120.2 | 123.2 | 123.6 | 123.4 |
| Python | 96.9 | 111.8 | 94.2 | 104.5 | 128.2 | 122.8 | 114.1 |
| C scalar | 5.7 | 6.0 | 5.8 | 5.7 | 6.5 | 7.4 | 7.3 |
| C SIMD | 5.5 | 5.7 | 5.5 | 5.4 | 5.9 | 7.2 | 7.4 |

## Pipeline group · rnx `7bb75d49`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 7bb75d492dc0a78b1e4d2578a2967035ff78db12; engine d5985b1f95f8a3c6cbfba646253c6d0c30991070; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 0.956 | 1.75 | 3.61 | 3.81 |
| C scalar crumb128 | 0.562 | 1.29 | 1.04 | 1.62 |
| C scalar crumb1024 | 0.473 | 0.997 | 1.05 | 1.62 |
| C scalar crumb8192 | 0.497 | 1.01 | 1.23 | 1.78 |
| C scalar column | 0.654 | 1.43 | 2.02 | 3.06 |
| C scalar fused | 0.678 | 1.19 | 2.64 | 2.79 |
| C SIMD element | 0.991 | 1.76 | 3.7 | 3.83 |
| C SIMD crumb128 | 0.593 | 1.4 | 1.02 | 1.3 |
| C SIMD crumb1024 | 0.465 | 1.03 | 0.95 | 1.52 |
| C SIMD crumb8192 | 0.481 | 0.992 | 1.1 | 1.64 |
| C SIMD column | 0.655 | 1.45 | 1.91 | 2.88 |
| C SIMD fused | 0.663 | 1.18 | 2.56 | 2.72 |
| rnx fused | 1.21 | 1.21 | 1.12 | 1.2 |
| rnx native off fused | 36.3 | 36.8 | 79.7 | 78.5 |
| rnx element | 62.4 | 63.1 | 134 | 135 |
| rnx crumb128 | 163 | 164 | 438 | 440 |
| rnx crumb1024 | 158 | 159 | 436 | 439 |
| rnx crumb8192 | 156 | 158 | 437 | 437 |
| rnx column | 157 | 160 | 436 | 438 |
| python | 16.7 | 16.4 | 31.6 | 32 |
| numpy | 1.99 | 2.63 | 7.66 | 9.69 |
| numexpr | 3.42 | 4.33 | 7.38 | 8.21 |
| pyarrow | 0.879 | 1.55 | 4.12 | 5.17 |
| pandas | 1.49 | 2.22 | 5.34 | 8.97 |
| polars-eager | 0.525 | 1.04 | 1.91 | 3.38 |
| polars-lazy | 0.495 | 0.774 | 1.14 | 1.66 |
| polars-streaming | 0.523 | 0.827 | 1.2 | 1.66 |
| duckdb | 1.54 | 1.78 | 2.48 | 2.46 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

ADR 0443 documented native execution of the fused pipeline on the implementation tree. This refresh timed the published runner without collecting a new native-entry trace.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- The December 12 kernel run used published rnx `ae5e517536f0612e515353304a6082134fb90300` built on strix with Rust 1.100.1. Runner SHA-256 `39f95d034889f0acce7084b0624a923e31c18d861ec7deb4d5856a40aabe26b1`.
- The primitive harness at rnx-bench `0d832ca` used five rounds and seeded pass counts for matching contenders from December 7. Primitive receipt SHA-256 `50358b7990932b902c0b422d35554d49c2d912a47f7d5e191e9d5e61614403d5`. No new native-entry witness was collected.
- The new pipeline measurements used published rnx `7bb75d492dc0a78b1e4d2578a2967035ff78db12` built with Rust 1.100.1. Runner SHA-256 `066a2673edf62ac3d65cb6a2fe8b8a3bb7eeee5d7b11602de5d58ea939635e47`.
- The pipeline harness at rnx-bench `e53b8c6b` sized fresh pass counts for each cell and ran five rounds with seed 20261204. Pipeline receipt SHA-256 `60d56c681fc71c978f8ece04f51cbdd368c5582f08951bb403ace6309c1918c7`. Raw receipts stay outside Git.
