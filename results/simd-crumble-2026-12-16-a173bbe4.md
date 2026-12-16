# SIMD crumble · 2026-12-16 · rnx `a173bbe4`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

**First run on Optiplex.** Earlier SIMD crumble reports ran on strix (Intel Core i9-14900K). This one ran on Optiplex (Intel Core i7-12700K), CPU 4, so a difference from an earlier report mixes host and engine changes, and no since-comparison is drawn.

At 10M elements rnx took 0.534 ns per element for sum, 0.734 for filtered, 0.684 for axpy, 0.828 for fused and 0.672 for cumsum. The SIMD-enabled C build took 0.336, 0.35, 0.607, 0.759 and 0.666. At 10M rows and 50% selected, C with 128-row crumbs took 1.28 ns per row in the SIMD build and 1.34 in the scalar build, rnx fused took 1.37, Polars lazy 1.85 and DuckDB 2.49. At 5% selected, Polars lazy led at 0.873 and rnx fused took 1.37.

## Primitive group · rnx `a173bbe4`

Host optiplex, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo a173bbe4af0a9142908c7b6c391bed1214800d1c; engine 3fd99a71bbc587749e7e5f865a2b9e57f42510b0; dirty=false). Python 3.12.13 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

Windows are sized to at least each cell's setup time so that round-to-round spread is not amplified (see `results/simd-crumble-10m-variance-2026-12-06.md` for the bimodal 10M case on strix).

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.401 | 0.489 | 0.108 | 0.642 | 0.937 | 0.981 | 1.14 |
| numpy | 0.482 | 0.538 | 0.239 | 3.23 | 0.759 | 0.879 | 2.66 |
| pyarrow | 2 | 4 | 1.8 | 9.71 | 5.79 | 3.97 | 3.99 |
| pandas | 4.58 | 16.8 | 3.72 | 53.3 | 39.4 | 27.4 | 10.5 |
| polars | 0.197 | 0.749 | 0.134 | 3.94 | 4.23 | 2.7 | 17.6 |
| Python | 1.91 | 20.1 | 2.13 | 11.3 | 21.2 | 20.4 | 11.1 |
| C scalar | 0.373 | 0.379 | 0.215 | 0.395 | 0.232 | 0.261 | 0.403 |
| C SIMD | 0.0854 | 0.092 | 0.215 | 0.0867 | 0.101 | 0.0958 | 0.405 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.403 | 0.485 | 0.101 | 0.636 | 0.243 | 0.288 | 0.411 |
| numpy | 0.136 | 0.127 | 0.0306 | 2.09 | 0.732 | 0.832 | 1.81 |
| pyarrow | 0.226 | 0.554 | 0.0311 | 1.58 | 0.677 | 0.731 | 1.77 |
| pandas | 0.304 | 0.458 | 0.275 | 3.87 | 1.37 | 1.35 | 2.35 |
| polars | 0.0441 | 0.333 | 0.00206 | 0.377 | 0.622 | 0.687 | 2.87 |
| Python | 1.97 | 22.8 | 2.17 | 11.6 | 22.1 | 22.2 | 10.9 |
| C scalar | 0.402 | 0.403 | 0.201 | 0.402 | 0.346 | 0.305 | 0.403 |
| C SIMD | 0.1 | 0.15 | 0.201 | 0.101 | 0.205 | 0.261 | 0.405 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.404 | 0.518 | 0.101 | 0.635 | 0.331 | 0.579 | 0.424 |
| numpy | 0.138 | 0.183 | 0.027 | 2.11 | 0.793 | 0.974 | 1.8 |
| pyarrow | 0.198 | 0.692 | 0.00495 | 1.38 | 0.985 | 1.08 | 1.73 |
| pandas | 0.266 | 0.207 | 0.225 | 3.13 | 1.43 | 1.17 | 2.33 |
| polars | 0.0859 | 0.549 | 0.000147 | 0.362 | 0.917 | 1.05 | 2.61 |
| Python | 2.47 | 20.2 | 2.2 | 11 | 26.3 | 25.4 | 14.3 |
| C scalar | 0.403 | 0.427 | 0.201 | 0.404 | 0.401 | 0.547 | 0.422 |
| C SIMD | 0.103 | 0.224 | 0.202 | 0.108 | 0.31 | 0.434 | 0.423 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.534 | 0.678 | 0.101 | 0.734 | 0.684 | 0.828 | 0.672 |
| numpy | 0.339 | 0.487 | 0.0267 | 2.7 | 1.58 | 1.84 | 2.37 |
| pyarrow | 0.369 | 1.11 | 0.00345 | 1.69 | 1.39 | 1.52 | 1.72 |
| pandas | 0.73 | 0.506 | 0.269 | 4.59 | 2.62 | 2.82 | 3.81 |
| polars | 0.239 | 1.03 | 1.09e-05 | 0.947 | 1.45 | 1.6 | 2.62 |
| Python | 2.64 | 19.9 | 2.21 | 11.1 | 31.2 | 29 | 21.1 |
| C scalar | 0.51 | 0.61 | 0.202 | 0.544 | 0.728 | 0.83 | 0.669 |
| C SIMD | 0.336 | 0.521 | 0.202 | 0.35 | 0.607 | 0.759 | 0.666 |

### Notes

- The timed array-writing kernels are observed through their checksums: `axpy` by the final sum of `y`, `fused` by one changing lane per pass, `cumsum` by its last lane per pass. Timed C also adds a full-array memory barrier per pass. Only a separate untimed control compares the complete final output arrays with scalar C (48 contender, kernel and length cells, all equal).
- rnx holds every array as a packed `std::num::Array`, the destinations of `axpy`, `fused` and `cumsum` included. Reports before rnx `14de248f` used ordinary vectors for those destinations, because a packed array could not be assigned into before ADR 0402.
- `C SIMD` is the SIMD-enabled build (`-O3 -march=native -ffast-math`); its per-kernel instruction choice is not verified.
- `fused` is a multiply followed by an add. The SIMD-enabled C build may contract it to a fused multiply-add; the exact inputs make the two indistinguishable here.
- Polars has the sub-picosecond Boolean `count` cells. Polars and pyarrow both reuse one input Series or Array across passes, so their counts may come from a cached or bitmap count rather than a fresh scan of each value.

### Time to first result, 1,000,000 elements, one pass

Milliseconds from process start to exit, imports and input construction included.

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 234.1 | 239.2 | 231.0 | 234.8 | 240.3 | 257.3 | 252.5 |
| numpy | 56.5 | 57.1 | 56.5 | 59.0 | 57.7 | 57.8 | 58.3 |
| pyarrow | 199.4 | 202.4 | 199.5 | 203.6 | 204.4 | 204.6 | 203.1 |
| pandas | 204.6 | 204.0 | 204.9 | 211.0 | 207.6 | 206.3 | 208.2 |
| polars | 133.6 | 136.3 | 133.5 | 135.7 | 137.8 | 138.8 | 138.2 |
| Python | 112.8 | 130.0 | 111.1 | 120.7 | 143.3 | 138.7 | 131.6 |
| C scalar | 6.7 | 6.9 | 6.2 | 6.6 | 7.3 | 8.5 | 8.2 |
| C SIMD | 6.3 | 6.4 | 6.2 | 6.5 | 6.6 | 8.2 | 8.1 |

## Pipeline group · rnx `a173bbe4`

Host optiplex, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo a173bbe4af0a9142908c7b6c391bed1214800d1c; engine 3fd99a71bbc587749e7e5f865a2b9e57f42510b0; dirty=false). Python 3.12.13 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

Windows are sized to at least each cell's setup time so that round-to-round spread is not amplified (see `results/simd-crumble-10m-variance-2026-12-06.md` for the bimodal 10M case on strix).

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.13 | 1.48 | 4.04 | 4.18 |
| C scalar crumb128 | 0.663 | 1.36 | 1.12 | 1.34 |
| C scalar crumb1024 | 0.564 | 1.03 | 1.26 | 1.53 |
| C scalar crumb8192 | 0.58 | 1.02 | 1.41 | 1.72 |
| C scalar column | 0.825 | 1.51 | 2.45 | 2.84 |
| C scalar fused | 0.733 | 1.14 | 2.98 | 3.11 |
| C SIMD element | 1.11 | 1.49 | 4.12 | 4.29 |
| C SIMD crumb128 | 0.69 | 1.4 | 1.08 | 1.28 |
| C SIMD crumb1024 | 0.545 | 1.04 | 1.13 | 1.41 |
| C SIMD crumb8192 | 0.556 | 1 | 1.26 | 1.56 |
| C SIMD column | 0.819 | 1.5 | 2.3 | 2.74 |
| C SIMD fused | 0.732 | 1.14 | 2.9 | 3.03 |
| rnx fused | 1.24 | 1.37 | 1.24 | 1.37 |
| python | 16.5 | 16.6 | 32.5 | 32.7 |
| numpy | 2.38 | 2.71 | 8.77 | 10.5 |
| numexpr | 4.14 | 4.46 | 8.68 | 9.01 |
| pyarrow | 1.12 | 1.59 | 4.93 | 5.36 |
| pandas | 1.85 | 2.33 | 5.74 | 9.03 |
| polars-eager | 0.698 | 1.17 | 2.72 | 3.21 |
| polars-lazy | 0.616 | 0.873 | 1.69 | 1.85 |
| polars-streaming | 0.628 | 0.878 | 1.7 | 1.86 |
| duckdb | 1.87 | 1.79 | 2.87 | 2.49 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

No native-entry witness was collected at this commit, so this report states no routes for the rnx rows.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- Both groups used published rnx `a173bbe4af0a9142908c7b6c391bed1214800d1c` built clean on nano with Rust 1.100.1, the runner of the [December 16 multi-core report](optiplex-multicore-2026-12-16-a173bbe4.md). Runner SHA-256 `252f1e81fa90329f4a8b91a281fea7bce86a582315e6bfa489ed3d7fbaf5ec23`.
- The harness at rnx-bench `aac372b` ran on Optiplex in one session after the multi-core session, kernels from 04:28 and the pipeline from 05:22 local time, 1 h 13 min in all. Both groups sized fresh pass counts for each cell and ran five rounds with seed 20261204.
- Primitive receipt SHA-256 `77269dacb9fc75b419a86bfa927a32b5fdbcf04b741ed31a014ea93e0d9048df`. Pipeline receipt SHA-256 `92967baea76a3456e79f51a05862590c1b866063784c6b0948c49fe318d4f399`. Raw receipts stay outside Git.
- No native-entry witness was collected at this commit.
