# SIMD crumble · 2026-12-06 · rnx `b95c2d6b`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `4a5bbfea`

rnx ADR 0412 counts a packed Boolean array a byte at a time: a native conditional count over a packed `Bool` view runs a proven prefix of whole bytes, eight rows per step with portable integer bit counting, before handing the tail to the existing loop.

- `count` fell to between 0.088 and 0.095 ns per element at every size, from 1.27 at 1,000, 65,536 and 1,000,000 elements (0.07 times) and from 1.08 at 10,000,000. At 1,000,000 elements rnx now takes 0.50 times scalar C, which reads one byte per Boolean, and the SIMD C build, which does not vectorize this loop, is no faster than scalar C (0.176). numpy (0.024) and pandas (0.200) bracket it; pyarrow and polars reuse one input across passes and may count a cached bitmap.
- Every other rnx primitive cell from 1,000 to 1,000,000 elements is within 1.5% of the previous run, and every rnx pipeline cell within 2.2%, as expected: the prefix admits only the conditional count.
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 2.0, `dot` 3.0, `count` 0.50, `filtered` 2.8, `axpy` 2.5, `fused` 4.4 and `cumsum` 3.3. `axpy` read 2.0 last time with the same rnx time (0.739 and 0.738); scalar C moved from 0.374 to 0.295.
- This is the first run under rnx-bench 5dafc58e, which pauses 2 s before every process at 10,000,000 elements and sizes each window to at least its setup time (`results/simd-crumble-10m-variance-2026-12-06.md`). Most rnx 10,000,000-element cells read lower than last time (`sum` 0.907 to 0.799, `dot` 1.35 to 1.12, `axpy` 1.30 to 1.11), but they are not comparable with earlier runs: within this harness the pause narrowed some round spreads (rnx `sum` 29% to 13% of its median, `axpy` 18% to 7%) and widened others (scalar C `dot` 5% to 19%, `axpy` 3% to 14%, pyarrow `dot` 5% to 20%). That is being investigated.

## Primitive group · rnx `b95c2d6b`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 7eb3f428f48ee9bdd73d90514dedb4aaa6f3678d; engine b060c94e9879c06132724a687afd9ffd7e1c2798; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

Every process at 10,000,000 elements or more pauses 2 s before launch, for every contender alike. On strix's i9-14900K, back-to-back processes that stream beyond L3 otherwise fall into a slower hardware-prefetcher state in some runs and not others (`results/simd-crumble-10m-variance-2026-12-06.md`). The pause is meant to give every contender the fast state; within this harness it narrowed some 10M spreads and widened others, so compare 10M cells with care, and not with the 10M cells of earlier crumbles.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 0.0946 | 1.04 | 1.14 | 2.09 | 1.6 |
| rnx native off | 36.5 | 48.8 | 36 | 55.8 | 60.6 | 65.8 | 47.5 |
| numpy | 0.396 | 0.442 | 0.197 | 2.83 | 0.653 | 0.901 | 2.31 |
| pyarrow | 1.69 | 3.44 | 1.55 | 8.59 | 4.91 | 3.37 | 3.45 |
| pandas | 4.08 | 14.3 | 3.43 | 50.9 | 39 | 27.7 | 9.11 |
| polars | 0.164 | 0.564 | 0.105 | 3.14 | 3.47 | 2.19 | 15.2 |
| Python | 2.81 | 16.9 | 1.25 | 10.3 | 19.1 | 18 | 9.99 |
| C scalar | 0.326 | 0.332 | 0.184 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0751 | 0.079 | 0.186 | 0.0761 | 0.0865 | 0.0822 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.704 | 1.06 | 0.0881 | 0.978 | 0.676 | 1.59 | 1.13 |
| rnx native off | 37.4 | 48.6 | 36 | 56.1 | 60.9 | 65.2 | 48.5 |
| numpy | 0.121 | 0.103 | 0.0265 | 1.82 | 0.225 | 0.505 | 1.56 |
| pyarrow | 0.195 | 0.367 | 0.0268 | 1.37 | 0.414 | 0.43 | 1.53 |
| pandas | 0.262 | 0.312 | 0.244 | 3.27 | 1.23 | 1.14 | 1.95 |
| polars | 0.0654 | 0.18 | 0.00164 | 0.322 | 0.384 | 0.414 | 2.46 |
| Python | 2.73 | 16.5 | 1.22 | 10.3 | 18.3 | 17.4 | 9.38 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.323 | 0.241 | 0.352 |
| C SIMD | 0.0878 | 0.128 | 0.176 | 0.0882 | 0.179 | 0.197 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.715 | 1.08 | 0.0882 | 0.999 | 0.738 | 1.67 | 1.18 |
| rnx native off | 37.4 | 49.4 | 35.8 | 56.3 | 61 | 65 | 48.8 |
| numpy | 0.136 | 0.157 | 0.0236 | 1.82 | 0.452 | 0.639 | 1.57 |
| pyarrow | 0.175 | 0.508 | 0.00438 | 1.25 | 0.771 | 0.779 | 1.51 |
| pandas | 0.28 | 0.172 | 0.2 | 2.69 | 1.06 | 0.95 | 1.98 |
| polars | 0.083 | 0.396 | 8.84e-05 | 0.329 | 0.625 | 0.739 | 2.27 |
| Python | 3.33 | 17.5 | 1.24 | 10.6 | 25.1 | 25.4 | 14.8 |
| C scalar | 0.353 | 0.361 | 0.176 | 0.353 | 0.295 | 0.381 | 0.362 |
| C SIMD | 0.0965 | 0.191 | 0.176 | 0.108 | 0.243 | 0.323 | 0.363 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.799 | 1.12 | 0.0886 | 0.989 | 1.11 | 1.93 | 1.5 |
| rnx native off | 37 | 49.1 | 36 | 56.2 | 61.7 | 65.5 | 48.6 |
| numpy | 0.349 | 0.449 | 0.0245 | 2.57 | 1.47 | 1.77 | 2.09 |
| pyarrow | 0.393 | 1.15 | 0.00292 | 1.78 | 1.35 | 1.47 | 1.6 |
| pandas | 0.653 | 0.462 | 0.194 | 3.89 | 2.61 | 2.59 | 3.53 |
| polars | 0.245 | 0.976 | ≤0 | 0.905 | 1.34 | 1.47 | 2.24 |
| Python | 3.95 | 18 | 1.3 | 10.8 | 27.9 | 27 | 19.4 |
| C scalar | 0.547 | 0.664 | 0.177 | 0.559 | 0.752 | 0.865 | 0.722 |
| C SIMD | 0.304 | 0.496 | 0.178 | 0.32 | 0.586 | 0.758 | 0.719 |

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
| rnx | 192.9 | 200.1 | 189.8 | 194.7 | 200.5 | 216.8 | 210.8 |
| rnx native off | 222.9 | 239.7 | 218.5 | 241.4 | 290.7 | 295.1 | 269.7 |
| numpy | 49.8 | 49.4 | 49.9 | 51.7 | 50.5 | 49.9 | 50.9 |
| pyarrow | 179.0 | 180.8 | 178.0 | 181.5 | 182.2 | 183.1 | 181.2 |
| pandas | 184.7 | 185.1 | 184.2 | 191.3 | 187.8 | 186.5 | 189.0 |
| polars | 118.6 | 120.9 | 117.7 | 120.4 | 123.0 | 123.2 | 122.8 |
| Python | 98.8 | 112.7 | 95.4 | 105.3 | 129.9 | 123.5 | 114.9 |
| C scalar | 5.8 | 6.1 | 5.7 | 5.8 | 6.4 | 7.4 | 7.6 |
| C SIMD | 5.5 | 5.9 | 5.6 | 5.5 | 5.9 | 7.2 | 7.6 |

## Pipeline group · rnx `b95c2d6b`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 7eb3f428f48ee9bdd73d90514dedb4aaa6f3678d; engine b060c94e9879c06132724a687afd9ffd7e1c2798; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

Every process at 10,000,000 rows or more pauses 2 s before launch, for every contender alike. On strix's i9-14900K, back-to-back processes that stream beyond L3 otherwise fall into a slower hardware-prefetcher state in some runs and not others (`results/simd-crumble-10m-variance-2026-12-06.md`). The pause is meant to give every contender the fast state; within this harness it narrowed some 10M spreads and widened others, so compare 10M cells with care, and not with the 10M cells of earlier crumbles.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.76 | 3.6 | 3.78 |
| C scalar crumb128 | 0.558 | 1.36 | 0.953 | 1.62 |
| C scalar crumb1024 | 0.471 | 1.01 | 1.06 | 1.61 |
| C scalar crumb8192 | 0.491 | 1.01 | 1.2 | 1.79 |
| C scalar column | 0.631 | 1.47 | 2.05 | 3.11 |
| C scalar fused | 0.669 | 1.12 | 2.61 | 2.79 |
| C SIMD element | 0.981 | 1.75 | 3.7 | 3.85 |
| C SIMD crumb128 | 0.59 | 1.4 | 1.02 | 1.61 |
| C SIMD crumb1024 | 0.465 | 1.03 | 0.964 | 1.53 |
| C SIMD crumb8192 | 0.483 | 0.995 | 1.09 | 1.62 |
| C SIMD column | 0.634 | 1.45 | 1.87 | 2.96 |
| C SIMD fused | 0.668 | 1.17 | 2.53 | 2.71 |
| rnx fused | 1.4 | 1.68 | 4.53 | 4.5 |
| rnx native off fused | 35.1 | 35.9 | 76.7 | 76.9 |
| rnx element | 62.2 | 61.8 | 132 | 133 |
| rnx crumb128 | 163 | 165 | 442 | 443 |
| rnx crumb1024 | 159 | 160 | 437 | 439 |
| rnx crumb8192 | 158 | 159 | 438 | 438 |
| rnx column | 158 | 160 | 444 | 439 |
| python | 16.3 | 17.6 | 31.3 | 33.3 |
| numpy | 2.18 | 2.54 | 7.66 | 9.62 |
| numexpr | 3.41 | 4.25 | 7.4 | 8.09 |
| pyarrow | 0.839 | 1.56 | 4.16 | 5.06 |
| pandas | 1.46 | 1.97 | 5.52 | 9.05 |
| polars-eager | 0.478 | 1.03 | 2.15 | 2.82 |
| polars-lazy | 0.448 | 0.836 | 1.25 | 1.66 |
| polars-streaming | 0.515 | 0.838 | 1.15 | 1.66 |
| duckdb | 1.58 | 1.81 | 2.44 | 2.45 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `b95c2d6be4b2c9ae3d22a6b198dc4e38ddc352ee`. The release runner was built on strix with Rust 1.98.1 (`cargo build --release -p rnx`) from `7eb3f428f48ee9bdd73d90514dedb4aaa6f3678d`, the signed implementation commit that passed the record's complete final; the published commit has the same tree except the implementation plan's Results section, so the runner reports `7eb3f428` in its version line. Runner sha256 `d50d91eeadd11192512801efa0a5ee64dc202f6b8ade966e5cec770fcc603efb`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `37f55a48d6615ac89c3ee1a1a485702033bb3676e1edbcca27053730c067752a`, run with run.py, contender.py and vector.c of rnx-bench 5dafc58e, pass counts seeded from the `4a5bbfea` receipt (rnx cells, and every 10,000,000-element cell under the new pause, sized again).
- Pipeline group: five rounds, receipt RESULT.json sha256 `9ebd1a12b0395067ace60dbeb7f5c0968f349842e324a159b48bca45924fe2c3`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 5dafc58e.
- Native routes: no new witness was run here. ADR 0412's Results report the byte prefix's controls; the pipeline routes are those witnessed at `8e5a840c`, and every rnx pipeline cell moved by 2.2% or less.
- Raw samples and receipts stay outside git. The reports were rendered with the current note on the 10,000,000-element pause.
