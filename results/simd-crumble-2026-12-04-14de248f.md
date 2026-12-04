# SIMD crumble · 2026-12-04 · rnx `14de248f`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `a02a15e6`

rnx ADR 0402 made a packed array assignable and ADR 0403 runs the counted update `y[j] = y[j] + a * x[j]` over two packed float arrays as native code, writing a private staged copy of the destination and publishing it after validation.

- `axpy`, rnx: 57.5, 57.7 and 57.6 ns per element at 1,000, 65,536 and 1,000,000 elements are now 1.89, 2.10 and 2.36, native, 24 to 30 times faster. At 1,000,000 that is 5.3 times numpy's 0.447 and 6.3 times scalar C's 0.373. At 10,000,000 the 80,000,000-byte destination exceeds the 8 MiB staging cap, the loop takes the checked interpreted route, and the cell went from 56.2 to 63.7.
- rnx now holds every array packed, the `axpy`, `fused` and `cumsum` destinations included (see Notes). A checked packed store costs more than an ordinary vector store, so the interpreted rows that write packed destinations rose: `cumsum` from 42.6 to 43.4 to 49.2 to 51.0, `rnx native off` `axpy` from 53.7 to 54.9 to 60.2 to 61.6. `fused` moved by 5.0% or less, all faster.
- The rnx native reduction cells at 10,000,000 elements are noisy within a run: `filtered`'s five slopes spread from 0.66 to 1.15 at `a02a15e6` and from 1.06 to 1.50 here, because every process first builds its 10,000,000-element inputs one push at a time, which is long next to the timed difference. Their medians moved both ways with unchanged sources and routes (`sum` 1.05 to 0.777, `filtered` 0.806 to 1.24) and are not comparable across runs.
- The pipeline group is unchanged: its sources and routes are the same, and every rnx cell moved by 3.6% or less.

## Primitive group · rnx `14de248f`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 14de248f0f1d3600bd72d5aea708020e7a8b67b3; engine cce91e4cc398562d577e6730d4110f886173a1e0; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 1.27 | 1.04 | 1.89 | 68.1 | 49.2 |
| rnx native off | 36.6 | 48.2 | 36 | 55.3 | 60.2 | 65.8 | 47.5 |
| numpy | 0.398 | 0.443 | 0.193 | 2.81 | 0.655 | 1.06 | 2.32 |
| pyarrow | 1.69 | 3.4 | 1.56 | 8.29 | 4.86 | 3.39 | 3.48 |
| pandas | 4.21 | 14 | 3.43 | 51 | 38.8 | 27.8 | 9.19 |
| polars | 0.161 | 0.561 | 0.102 | 3.16 | 3.39 | 2.15 | 15.1 |
| Python | 2.77 | 16.9 | 1.27 | 10.3 | 19 | 18 | 9.99 |
| C scalar | 0.326 | 0.332 | 0.187 | 0.345 | 0.202 | 0.229 | 0.353 |
| C SIMD | 0.0744 | 0.079 | 0.186 | 0.0764 | 0.0864 | 0.0823 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.705 | 1.06 | 1.26 | 0.98 | 2.1 | 69.6 | 50.5 |
| rnx native off | 36.9 | 48.6 | 35.9 | 55.2 | 60.6 | 66.5 | 48.6 |
| numpy | 0.118 | 0.102 | 0.0264 | 1.82 | 0.219 | 0.468 | 1.57 |
| pyarrow | 0.197 | 0.413 | 0.0253 | 1.35 | 0.422 | 0.357 | 1.54 |
| pandas | 0.27 | 0.315 | 0.172 | 3.26 | 1.29 | 1.14 | 1.96 |
| polars | 0.0459 | 0.254 | 0.00161 | 0.302 | 0.385 | 0.414 | 2.46 |
| Python | 2.73 | 16.5 | 1.22 | 10.3 | 18.3 | 17.3 | 9.29 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.246 | 0.352 |
| C SIMD | 0.0878 | 0.127 | 0.176 | 0.0882 | 0.18 | 0.19 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.713 | 1.09 | 1.28 | 1 | 2.36 | 68.3 | 51 |
| rnx native off | 37 | 48.6 | 35.9 | 55.7 | 61.6 | 65.7 | 48.3 |
| numpy | 0.136 | 0.155 | 0.0231 | 1.82 | 0.447 | 0.769 | 1.55 |
| pyarrow | 0.119 | 0.533 | 0.0044 | 1.26 | 0.661 | 0.93 | 1.51 |
| pandas | 0.281 | 0.179 | 0.334 | 2.64 | 1.04 | 0.897 | 1.97 |
| polars | 0.0857 | 0.391 | 0.0147 | 0.361 | 0.62 | 0.729 | 2.27 |
| Python | 3.25 | 17.6 | 1.23 | 10.6 | 26.4 | 24 | 15.5 |
| C scalar | 0.353 | 0.362 | 0.176 | 0.352 | 0.373 | 0.396 | 0.362 |
| C SIMD | 0.101 | 0.186 | 0.176 | 0.109 | 0.242 | 0.325 | 0.36 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.777 | 1.08 | 1.12 | 1.24 | 63.7 | 69.2 | 50 |
| rnx native off | 37.7 | 48.2 | 36.6 | 55.7 | 60.6 | 66.1 | 49.2 |
| numpy | 0.343 | 0.436 | 0.0245 | 2.63 | 1.48 | 1.77 | 2.14 |
| pyarrow | 0.391 | 1.07 | 0.00277 | 1.77 | 1.4 | 1.51 | 1.63 |
| pandas | 0.69 | 0.472 | 0.195 | 4.5 | 2.57 | 2.74 | 3.51 |
| polars | 0.269 | 1 | 1.29e-06 | 1.01 | 1.32 | 1.45 | 2.45 |
| Python | 3.8 | 16.4 | 1.12 | 10.6 | 28.8 | 26.8 | 18.5 |
| C scalar | 0.542 | 0.65 | 0.178 | 0.559 | 0.779 | 0.86 | 0.719 |
| C SIMD | 0.303 | 0.503 | 0.178 | 0.322 | 0.597 | 0.763 | 0.7 |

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
| rnx | 192.3 | 199.6 | 189.4 | 194.2 | 203.2 | 282.0 | 258.2 |
| rnx native off | 228.6 | 244.8 | 223.8 | 247.4 | 294.6 | 301.2 | 279.1 |
| numpy | 49.5 | 49.8 | 49.2 | 51.0 | 49.8 | 50.1 | 50.6 |
| pyarrow | 178.8 | 181.4 | 177.2 | 182.7 | 182.2 | 182.9 | 181.6 |
| pandas | 184.3 | 184.8 | 184.1 | 190.7 | 187.9 | 188.1 | 188.9 |
| polars | 118.2 | 121.1 | 117.7 | 119.9 | 122.9 | 123.9 | 122.3 |
| Python | 97.5 | 112.4 | 95.4 | 105.1 | 129.8 | 124.1 | 115.4 |
| C scalar | 5.5 | 6.1 | 5.7 | 5.8 | 6.0 | 7.3 | 7.3 |
| C SIMD | 5.5 | 5.8 | 5.7 | 5.4 | 5.8 | 7.3 | 7.5 |

## Pipeline group · rnx `14de248f`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 14de248f0f1d3600bd72d5aea708020e7a8b67b3; engine cce91e4cc398562d577e6730d4110f886173a1e0; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.77 | 3.6 | 3.79 |
| C scalar crumb128 | 0.556 | 1.33 | 1.05 | 1.63 |
| C scalar crumb1024 | 0.474 | 1.04 | 1.05 | 1.62 |
| C scalar crumb8192 | 0.487 | 1.01 | 1.24 | 1.78 |
| C scalar column | 0.66 | 1.47 | 2.08 | 2.69 |
| C scalar fused | 0.681 | 1.17 | 2.63 | 2.8 |
| C SIMD element | 0.971 | 1.75 | 3.7 | 3.72 |
| C SIMD crumb128 | 0.586 | 1.4 | 1.02 | 1.62 |
| C SIMD crumb1024 | 0.467 | 1.04 | 0.963 | 1.52 |
| C SIMD crumb8192 | 0.489 | 0.964 | 1.1 | 1.65 |
| C SIMD column | 0.645 | 1.45 | 1.93 | 2.96 |
| C SIMD fused | 0.649 | 1.2 | 2.56 | 2.74 |
| rnx fused | 35 | 35.6 | 77.1 | 76.3 |
| rnx native off fused | 35.2 | 35.6 | 75.4 | 75.5 |
| rnx element | 61.5 | 62.2 | 132 | 133 |
| rnx crumb128 | 166 | 167 | 450 | 450 |
| rnx crumb1024 | 162 | 162 | 448 | 446 |
| rnx crumb8192 | 161 | 161 | 446 | 447 |
| rnx column | 160 | 162 | 444 | 446 |
| python | 17.3 | 16.3 | 31.4 | 31.7 |
| numpy | 2.01 | 2.56 | 7.52 | 9.57 |
| numexpr | 3.55 | 4.46 | 7.46 | 8.04 |
| pyarrow | 0.841 | 1.51 | 4.11 | 5.17 |
| pandas | 1.5 | 2.19 | 5.45 | 8.91 |
| polars-eager | 0.451 | 1.08 | 2.36 | 3.3 |
| polars-lazy | 0.493 | 0.779 | 1.17 | 1.66 |
| polars-streaming | 0.516 | 0.836 | 1.14 | 1.66 |
| duckdb | 1.51 | 1.69 | 2.34 | 2.44 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` and `rnx element` compile to the execution core, but their loops run interpreted because they read a third packed array, beyond the two the native region admits; `rnx native off fused` is the same source with native code disabled; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `14de248f0f1d3600bd72d5aea708020e7a8b67b3`, release runner built on strix with Rust 1.98.1 (`cargo build --locked --release --bin rnx`), sha256 `e0e040f9f1bfd18aea370f5aa6d83e612eadf451b1e6ffd8a3aa6bc78fe5d53a`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `e5d334fb5f1a696f385d292a811c5f09181890e862d30221bcf2f1655ce2beba`, run with the committed run.py, contender.py and vector.c.
- Pipeline group: five rounds, receipt RESULT.json sha256 `4d7f20065fc1d2df4ae8136035acd23bfdb710a671ab3535962530a135876ae3`, run with the committed pipeline_run.py, pipeline.py and pipeline.c.
- Native routes: an instrumented native-entry witness of the 28 primitive sources (seven kernels at four sizes, three passes) on `14de248f`, outside the timed runs, receipt sha256 `2ec9261522ff375efbff69a3352f2d3652a5e28a0a3223b3d296d5ac9cab98d8`. `sum`, `dot`, `count` and `filtered` enter native code at every size. `axpy` enters native code once per pass at 1,000, 65,536 and 1,000,000 elements, staging and committing 24,000, 1,572,864 and 24,000,000 bytes over three passes, and has no native update entry at 10,000,000. The updates of `fused` and `cumsum` run interpreted at every size. Every checksum matched scalar C. The six rnx pipeline sources were rechecked at 4,096 rows and route as stated under the pipeline table.
- Raw samples and receipts stay outside git.
