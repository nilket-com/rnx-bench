# SIMD crumble · 2026-12-06 · rnx `5bafe064`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `b95c2d6b`

rnx ADR 0413 extends ADR 0410's proven scalar prefix to the two-source writer: `fused`, `z[j] = x[j] * y[j] + x[j]`, computes one bound from the limit, all three array lengths and the fuel, then runs without per-element fuel or bounds checks, keeping the separate multiply and add.

- `fused` fell from 1.59 to 0.705 ns per element at 65,536 elements, from 1.67 to 0.831 at 1,000,000 and from 2.09 to 1.19 at 1,000 (0.44, 0.50 and 0.57 times). At 10,000,000 it read 1.93 then 1.31 (0.68 times); 10M cells carry the round-to-round prefetcher spread described in the variance write-up.
- At 10,000,000 elements rnx is now the fastest Python-stack contender on `fused` (1.31, against polars 1.48, pyarrow 1.53 and numpy 1.80), as on `axpy` and `cumsum`. At 1,000,000 it is behind numpy (0.690), polars (0.711) and pyarrow (0.761).
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 2.0, `dot` 3.0, `count` 0.50, `filtered` 2.8, `axpy` 2.2, `fused` 2.2 (was 4.4) and `cumsum` 3.3.
- Every other rnx native primitive cell from 1,000 to 1,000,000 elements is within 1.0% of the previous run. Every rnx pipeline cell is within 1.8% except `fused` at 5% kept and 1,000,000 rows, 1.40 to 1.32 with overlapping rounds.
- This run uses rnx-bench 3884bf5c, which removes the 2 s pause of the previous run: a correction in the variance write-up shows the pause did not hold the fast prefetcher state, and that setup-sized windows were what narrowed rnx's 10M spread.

## Primitive group · rnx `5bafe064`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 5bafe064b1bf22cda9cc9cdf2aaa9126fb9c0b5a; engine df674d3c56b6e7fadc453d87b13edb6cc55fffc7; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 0.0946 | 1.04 | 1.15 | 1.19 | 1.61 |
| rnx native off | 36.6 | 48.2 | 35.9 | 55.9 | 60.5 | 64.8 | 47.5 |
| numpy | 0.395 | 0.432 | 0.197 | 2.81 | 0.66 | 0.899 | 2.31 |
| pyarrow | 1.69 | 3.44 | 1.55 | 8.25 | 4.93 | 3.41 | 3.46 |
| pandas | 4.17 | 14.2 | 3.36 | 51.1 | 39.1 | 28.2 | 9.05 |
| polars | 0.162 | 0.563 | 0.105 | 3.08 | 3.5 | 2.12 | 15.1 |
| Python | 2.79 | 16.8 | 1.26 | 10.3 | 19.3 | 18 | 10 |
| C scalar | 0.326 | 0.332 | 0.187 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0753 | 0.0788 | 0.187 | 0.0761 | 0.0865 | 0.0822 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.705 | 1.06 | 0.0881 | 0.98 | 0.678 | 0.705 | 1.13 |
| rnx native off | 36.9 | 48.6 | 35.9 | 56.1 | 61 | 65.2 | 48.8 |
| numpy | 0.118 | 0.102 | 0.0265 | 1.81 | 0.218 | 0.602 | 1.57 |
| pyarrow | 0.196 | 0.373 | 0.0268 | 1.34 | 0.412 | 0.426 | 1.54 |
| pandas | 0.264 | 0.32 | 0.243 | 3.23 | 1.16 | 1.33 | 1.95 |
| polars | 0.0703 | 0.179 | 0.0016 | 0.321 | 0.387 | 0.41 | 2.46 |
| Python | 2.75 | 16.5 | 1.22 | 10.3 | 18.3 | 17.1 | 9.4 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.246 | 0.352 |
| C SIMD | 0.0878 | 0.127 | 0.176 | 0.0882 | 0.18 | 0.193 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.709 | 1.09 | 0.0883 | 1 | 0.74 | 0.831 | 1.17 |
| rnx native off | 37.1 | 48.6 | 36.1 | 56.1 | 61.1 | 65 | 48.3 |
| numpy | 0.136 | 0.155 | 0.0235 | 1.83 | 0.458 | 0.69 | 1.55 |
| pyarrow | 0.176 | 0.475 | 0.00442 | 1.25 | 0.698 | 0.761 | 1.51 |
| pandas | 0.257 | 0.177 | 0.199 | 2.64 | 1.09 | 1.06 | 1.98 |
| polars | 0.0968 | 0.401 | 0.00011 | 0.364 | 0.608 | 0.711 | 2.29 |
| Python | 3.36 | 17.6 | 1.24 | 10.6 | 26.2 | 25.5 | 14.7 |
| C scalar | 0.352 | 0.359 | 0.176 | 0.353 | 0.336 | 0.385 | 0.358 |
| C SIMD | 0.101 | 0.192 | 0.176 | 0.109 | 0.24 | 0.324 | 0.364 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.765 | 1.14 | 0.0883 | 0.968 | 1.16 | 1.31 | 1.53 |
| rnx native off | 37.3 | 48.5 | 35.9 | 56.6 | 61.7 | 65.8 | 48.5 |
| numpy | 0.345 | 0.453 | 0.0244 | 2.64 | 1.46 | 1.8 | 2.14 |
| pyarrow | 0.39 | 1.16 | 0.0029 | 1.78 | 1.4 | 1.53 | 1.57 |
| pandas | 0.743 | 0.471 | 0.247 | 4.59 | 2.6 | 2.78 | 3.54 |
| polars | 0.265 | 0.92 | 1.43e-05 | 1 | 1.35 | 1.48 | 2.44 |
| Python | 3.1 | 16.4 | 1.34 | 10.2 | 28.1 | 29.3 | 20.3 |
| C scalar | 0.54 | 0.659 | 0.178 | 0.561 | 0.778 | 0.854 | 0.718 |
| C SIMD | 0.303 | 0.501 | 0.178 | 0.322 | 0.6 | 0.758 | 0.721 |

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
| rnx | 195.0 | 200.3 | 189.3 | 194.2 | 200.4 | 216.0 | 210.0 |
| rnx native off | 223.3 | 239.0 | 218.5 | 241.5 | 290.5 | 296.7 | 273.4 |
| numpy | 49.5 | 49.4 | 49.5 | 51.7 | 50.0 | 50.4 | 50.9 |
| pyarrow | 178.9 | 181.5 | 179.4 | 182.2 | 183.0 | 183.8 | 181.7 |
| pandas | 186.1 | 185.8 | 185.2 | 191.9 | 188.4 | 188.3 | 190.0 |
| polars | 119.3 | 120.7 | 117.8 | 120.5 | 123.0 | 122.6 | 123.4 |
| Python | 98.1 | 112.9 | 95.7 | 105.8 | 130.0 | 124.9 | 115.2 |
| C scalar | 5.9 | 6.1 | 5.7 | 5.7 | 6.7 | 7.4 | 7.3 |
| C SIMD | 5.3 | 6.0 | 5.8 | 5.5 | 5.9 | 7.4 | 7.4 |

## Pipeline group · rnx `5bafe064`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 5bafe064b1bf22cda9cc9cdf2aaa9126fb9c0b5a; engine df674d3c56b6e7fadc453d87b13edb6cc55fffc7; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.01 | 1.77 | 3.61 | 3.78 |
| C scalar crumb128 | 0.574 | 1.36 | 1.04 | 1.62 |
| C scalar crumb1024 | 0.47 | 1.03 | 1.05 | 1.61 |
| C scalar crumb8192 | 0.494 | 1.01 | 1.23 | 1.78 |
| C scalar column | 0.657 | 1.46 | 2.03 | 3.06 |
| C scalar fused | 0.673 | 1.18 | 2.62 | 2.79 |
| C SIMD element | 0.953 | 1.75 | 3.7 | 3.84 |
| C SIMD crumb128 | 0.601 | 1.37 | 1.01 | 1.62 |
| C SIMD crumb1024 | 0.464 | 1.03 | 0.969 | 1.53 |
| C SIMD crumb8192 | 0.484 | 0.992 | 1.08 | 1.63 |
| C SIMD column | 0.659 | 1.37 | 1.96 | 2.96 |
| C SIMD fused | 0.673 | 1.17 | 2.56 | 2.71 |
| rnx fused | 1.32 | 1.67 | 4.55 | 4.52 |
| rnx native off fused | 35 | 35.9 | 75.4 | 75.7 |
| rnx element | 62.1 | 62.2 | 132 | 132 |
| rnx crumb128 | 165 | 167 | 449 | 446 |
| rnx crumb1024 | 160 | 160 | 441 | 441 |
| rnx crumb8192 | 160 | 161 | 441 | 442 |
| rnx column | 159 | 161 | 443 | 444 |
| python | 17.3 | 15.9 | 31.4 | 31.8 |
| numpy | 2.15 | 2.56 | 7.68 | 9.66 |
| numexpr | 3.48 | 4.45 | 7.32 | 8.1 |
| pyarrow | 0.864 | 1.52 | 4.09 | 5.18 |
| pandas | 1.47 | 2.2 | 5.51 | 9.09 |
| polars-eager | 0.494 | 1.07 | 2.09 | 3.46 |
| polars-lazy | 0.531 | 0.835 | 1.28 | 1.69 |
| polars-streaming | 0.541 | 0.813 | 1.29 | 1.66 |
| duckdb | 1.54 | 1.83 | 2.38 | 2.48 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `5bafe064b1bf22cda9cc9cdf2aaa9126fb9c0b5a`. The release runner was built on strix with Rust 1.98.1 (`cargo build --release -p rnx`) from the published commit itself. Runner sha256 `a795c24ea31a8d143770d24445ffaf68cca0be15f744fec72c40b4c3760315f9`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `bbbe0e6940f1c7b69129e82bcf4c84c8a27450ded9e2acee54eb1f588371d41b`, run with run.py, contender.py and vector.c of rnx-bench 3884bf5c, pass counts seeded from the `b95c2d6b` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `e1bb7d631251a54b14a69b69c1305238879c50598b2d4efb81140dabfbe8daf4`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 3884bf5c.
- Native routes: no new witness was run here. ADR 0413's Results report the prefix's controls and its scalar-route witnesses; the pipeline routes are those witnessed at `8e5a840c`.
- Raw samples and receipts stay outside git.
