# SIMD crumble · 2026-12-07 · rnx `e8652cbf`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `e9be733d`

rnx ADR 0416 runs the reduction `sum`, `s = s + x[j]` inside a pass loop, over a proven inner prefix, and ADR 0417 runs the filtered sum, which adds `x[j]` only when `x[j] > 0.0`, over a proven masked prefix that adds either the lane or +0.0 through a select, with no branch per row. Both keep the sum in a register with one rounded add per row in the original order.

- `sum` fell from 0.711 to 0.351 ns per element at 1,000 elements, from 0.705 to 0.352 at 65,536 and from 0.713 to 0.360 at 1,000,000 (0.49, 0.50 and 0.50 times), level with scalar C's 0.326, 0.352 and 0.353. At 10,000,000 it read 0.776 then 0.512 (0.66 times), against scalar C's 0.490. Polars, numpy, pyarrow, pandas and SIMD-enabled C remain ahead from 65,536 up; rnx keeps scalar C's order of additions.
- `filtered` fell from 1.03 to 0.562 at 1,000 elements, from 0.977 to 0.575 at 65,536 and from 1.00 to 0.553 at 1,000,000 (0.54, 0.59 and 0.55 times), and at 10,000,000 from 0.989 to 0.665 (0.67 times). rnx is now ahead of numpy, pyarrow and pandas at every size and of polars at 1,000 and 10,000,000 elements (0.665 against 0.802); in cache polars (0.343 at 1,000,000), scalar C (0.353) and SIMD-enabled C (0.105) remain ahead.
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 1.0 (was 2.0), `dot` 1.2, `count` 0.50, `filtered` 1.6 (was 2.8), `axpy` 2.3, `fused` 2.2 and `cumsum` 1.5. The `axpy` ratio rose from 2.0 because scalar C's cell read 0.311 against 0.373 last run; rnx's read 0.729 against 0.740.
- Every other rnx primitive cell from 1,000 to 1,000,000 elements is within 3.8% of the previous run except `dot` at 1,000,000, which read 0.436 against 0.470, and every rnx pipeline cell is within 1.6%.

## Primitive group · rnx `e8652cbf`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo e8652cbf87aa775dc27aa39020713919c4f2a21d; engine 313d71d152e0e6da91f733ceac63a3c3bcb182f2; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.351 | 0.443 | 0.0946 | 0.562 | 1.14 | 1.17 | 0.994 |
| rnx native off | 36.9 | 48.2 | 36 | 56.3 | 60.5 | 65.9 | 47.5 |
| numpy | 0.395 | 0.441 | 0.197 | 2.82 | 0.659 | 0.93 | 2.33 |
| pyarrow | 1.7 | 3.4 | 1.54 | 8.51 | 4.97 | 3.4 | 3.46 |
| pandas | 4.04 | 13.8 | 3.4 | 51.1 | 38.6 | 27.6 | 9.05 |
| polars | 0.156 | 0.565 | 0.105 | 3.08 | 3.41 | 2.19 | 14.8 |
| Python | 2.79 | 16.8 | 1.26 | 10.3 | 19.1 | 18 | 9.95 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.202 | 0.229 | 0.353 |
| C SIMD | 0.0744 | 0.0788 | 0.186 | 0.0762 | 0.0865 | 0.0824 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.352 | 0.436 | 0.0881 | 0.575 | 0.676 | 0.71 | 0.505 |
| rnx native off | 36.9 | 48.7 | 36 | 57.1 | 61 | 65.1 | 48.2 |
| numpy | 0.118 | 0.0996 | 0.0264 | 1.81 | 0.218 | 0.431 | 1.58 |
| pyarrow | 0.198 | 0.372 | 0.0267 | 1.37 | 0.419 | 0.428 | 1.53 |
| pandas | 0.259 | 0.314 | 0.334 | 3.2 | 1.13 | 0.99 | 1.96 |
| polars | 0.0676 | 0.196 | 0.00161 | 0.321 | 0.391 | 0.409 | 2.45 |
| Python | 2.73 | 16.5 | 1.22 | 10.1 | 18.2 | 17.1 | 9.2 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.302 | 0.242 | 0.352 |
| C SIMD | 0.0878 | 0.127 | 0.176 | 0.0883 | 0.169 | 0.195 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.36 | 0.436 | 0.088 | 0.553 | 0.729 | 0.842 | 0.555 |
| rnx native off | 37 | 48.6 | 35.9 | 56.2 | 60.8 | 65.1 | 48.6 |
| numpy | 0.136 | 0.158 | 0.0234 | 1.82 | 0.437 | 0.674 | 1.55 |
| pyarrow | 0.174 | 0.485 | 0.00439 | 1.24 | 0.72 | 0.713 | 1.51 |
| pandas | 0.272 | 0.175 | 0.197 | 2.6 | 1.03 | 0.858 | 1.98 |
| polars | 0.0792 | 0.391 | 0.000139 | 0.343 | 0.6 | 0.738 | 2.28 |
| Python | 3.02 | 16.4 | 1.23 | 10.1 | 26.2 | 23 | 12.5 |
| C scalar | 0.353 | 0.359 | 0.176 | 0.353 | 0.311 | 0.378 | 0.36 |
| C SIMD | 0.1 | 0.191 | 0.176 | 0.105 | 0.223 | 0.32 | 0.363 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.512 | 0.656 | 0.0884 | 0.665 | 1.17 | 1.33 | 1.03 |
| rnx native off | 37.2 | 48.9 | 35.9 | 56.7 | 61.9 | 66.7 | 48.6 |
| numpy | 0.294 | 0.442 | 0.0247 | 2.58 | 1.42 | 1.66 | 2.13 |
| pyarrow | 0.377 | 1.14 | 0.00268 | 1.56 | 1.36 | 1.58 | 1.5 |
| pandas | 0.682 | 0.453 | 0.195 | 4.29 | 2.27 | 2.66 | 3.33 |
| polars | 0.215 | 0.927 | 0.000107 | 0.802 | 1.34 | 1.48 | 2.34 |
| Python | 3.41 | 16.6 | 1.25 | 9.85 | 29.1 | 27 | 18.5 |
| C scalar | 0.49 | 0.635 | 0.176 | 0.535 | 0.749 | 0.813 | 0.634 |
| C SIMD | 0.293 | 0.495 | 0.177 | 0.322 | 0.596 | 0.717 | 0.618 |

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
| rnx | 196.0 | 202.8 | 191.9 | 196.6 | 203.4 | 217.4 | 212.6 |
| rnx native off | 223.2 | 239.9 | 217.7 | 240.7 | 289.8 | 295.0 | 273.1 |
| numpy | 49.8 | 48.9 | 49.6 | 50.9 | 49.8 | 49.8 | 51.1 |
| pyarrow | 179.6 | 180.0 | 178.7 | 179.8 | 182.3 | 183.1 | 182.0 |
| pandas | 185.4 | 185.2 | 185.1 | 191.4 | 187.0 | 187.8 | 188.8 |
| polars | 118.8 | 118.7 | 117.4 | 119.7 | 122.9 | 122.8 | 122.6 |
| Python | 98.3 | 111.7 | 94.9 | 105.3 | 129.8 | 124.1 | 115.1 |
| C scalar | 5.8 | 6.0 | 5.5 | 5.8 | 6.5 | 7.3 | 7.3 |
| C SIMD | 5.3 | 5.9 | 5.7 | 5.4 | 5.9 | 7.1 | 7.3 |

## Pipeline group · rnx `e8652cbf`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo e8652cbf87aa775dc27aa39020713919c4f2a21d; engine 313d71d152e0e6da91f733ceac63a3c3bcb182f2; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.76 | 3.61 | 3.79 |
| C scalar crumb128 | 0.547 | 1.37 | 1.04 | 1.59 |
| C scalar crumb1024 | 0.469 | 1.04 | 1.07 | 1.62 |
| C scalar crumb8192 | 0.491 | 1.01 | 1.21 | 1.78 |
| C scalar column | 0.674 | 1.46 | 1.92 | 3.12 |
| C scalar fused | 0.673 | 1.18 | 2.62 | 2.79 |
| C SIMD element | 0.989 | 1.75 | 3.69 | 3.84 |
| C SIMD crumb128 | 0.593 | 1.41 | 1.01 | 1.62 |
| C SIMD crumb1024 | 0.464 | 1.04 | 0.935 | 1.52 |
| C SIMD crumb8192 | 0.492 | 0.991 | 1.08 | 1.55 |
| C SIMD column | 0.651 | 1.45 | 1.77 | 2.61 |
| C SIMD fused | 0.67 | 1.17 | 2.56 | 2.71 |
| rnx fused | 1.39 | 1.66 | 4.59 | 4.51 |
| rnx native off fused | 35.2 | 35.8 | 75.6 | 76.2 |
| rnx element | 61.3 | 61.9 | 132 | 134 |
| rnx crumb128 | 166 | 167 | 445 | 447 |
| rnx crumb1024 | 160 | 161 | 443 | 442 |
| rnx crumb8192 | 160 | 161 | 440 | 441 |
| rnx column | 160 | 162 | 441 | 445 |
| python | 17.3 | 16.3 | 31.5 | 31.3 |
| numpy | 2.12 | 2.57 | 7.65 | 9.66 |
| numexpr | 3.47 | 4.3 | 7.54 | 8.21 |
| pyarrow | 0.959 | 1.55 | 4.18 | 5.17 |
| pandas | 1.47 | 2.07 | 5.56 | 9.06 |
| polars-eager | 0.483 | 1.1 | 2.4 | 3.25 |
| polars-lazy | 0.488 | 0.837 | 1.19 | 1.67 |
| polars-streaming | 0.504 | 0.809 | 1.08 | 1.57 |
| duckdb | 1.54 | 1.81 | 2.35 | 2.46 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `e8652cbf87aa775dc27aa39020713919c4f2a21d`. The release runner was built on strix with Rust 1.98.1, the toolchain the repository pins (`cargo build --release -p rnx`), from the published commit itself. Runner sha256 `676966f2fe9758f32cb1470eeb4b05960a998102adbe0a56aeab7611dd8125d9`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `fe2ca5a1e531e82c663e59a2e6903de30c572aea0b429036eace63dcd9500c5f`, run with run.py, contender.py and vector.c of rnx-bench 5d9b148e (identical to 18eec07e), pass counts seeded from the `e9be733d` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `6c7b89b54e70226f400db04c76f2701770b5886cb938826b8c0d14cc1c11ec4a`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 5d9b148e.
- Native routes: no new witness was run here. The Results of ADRs 0416 and 0417 report their prefixes' controls and route witnesses; the pipeline routes are those witnessed at `8e5a840c`.
- Raw samples and receipts stay outside git.
