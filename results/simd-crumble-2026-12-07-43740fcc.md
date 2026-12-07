# SIMD crumble · 2026-12-07 · rnx `43740fcc`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `e8652cbf`

rnx ADR 0418 makes the running sum `cumsum` store each tile of a write of 65,536 elements or more straight into the destination array, where it had copied the destination into scratch and the validated rows back, and stops the invocation with an internal error on a malformed native exit instead of replaying. The loop and its additions are unchanged.

- `cumsum` fell from 0.505 to 0.390 ns per element at 65,536 elements and from 0.555 to 0.395 at 1,000,000 (0.77 and 0.71 times), and at 10,000,000 from 1.03 to 0.673 (0.65 times). Scalar C took 0.352, 0.357 and 0.677, so against each run's scalar C rnx moved from 1.4 to 1.1, from 1.5 to 1.1 and from 1.6 to 0.99 times. `cumsum` does not vectorize, and SIMD-enabled C took 0.353, 0.356 and 0.608. At 1,000 elements, below the tiling threshold, rnx read 0.994 then 1.02.
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 1.0, `dot` 1.3, `count` 0.50, `filtered` 1.5, `axpy` 2.4, `fused` 2.1 and `cumsum` 1.1 (was 1.5).
- Every other rnx primitive cell from 1,000 to 1,000,000 elements is within 5.1% of the previous run (`dot` at 1,000,000 read 0.458 against 0.436, `fused` 0.804 against 0.842), and every rnx pipeline cell is within 4.1%.

## Primitive group · rnx `43740fcc`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 43740fcc00bb9c6d766f2fed78f1e451073e0b24; engine 07b8457c938aecdf10cd33cd422f4805744560f8; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.351 | 0.443 | 0.0946 | 0.562 | 1.17 | 1.22 | 1.02 |
| rnx native off | 36.7 | 48.4 | 36.1 | 56.6 | 60.7 | 64.6 | 47.6 |
| numpy | 0.398 | 0.444 | 0.197 | 2.81 | 0.657 | 0.877 | 2.33 |
| pyarrow | 1.7 | 3.4 | 1.56 | 8.28 | 4.8 | 3.34 | 3.45 |
| pandas | 4.08 | 13.9 | 3.37 | 51 | 38.9 | 27.9 | 9.17 |
| polars | 0.156 | 0.567 | 0.105 | 3.1 | 3.45 | 2.16 | 15 |
| Python | 2.77 | 16.7 | 1.26 | 10.3 | 19.2 | 18 | 9.96 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.202 | 0.229 | 0.353 |
| C SIMD | 0.0752 | 0.0788 | 0.186 | 0.0762 | 0.0865 | 0.0823 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.352 | 0.436 | 0.0881 | 0.555 | 0.674 | 0.701 | 0.39 |
| rnx native off | 37 | 48.6 | 36 | 56.9 | 61.2 | 65.3 | 48.4 |
| numpy | 0.118 | 0.0995 | 0.0263 | 1.81 | 0.231 | 0.419 | 1.57 |
| pyarrow | 0.196 | 0.369 | 0.0268 | 1.33 | 0.423 | 0.43 | 1.52 |
| pandas | 0.26 | 0.319 | 0.243 | 3.23 | 1.16 | 1.1 | 1.96 |
| polars | 0.0634 | 0.186 | 0.00161 | 0.314 | 0.389 | 0.407 | 2.44 |
| Python | 2.71 | 16.5 | 1.21 | 10.2 | 18.1 | 17.4 | 9.04 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.287 | 0.242 | 0.352 |
| C SIMD | 0.0879 | 0.126 | 0.176 | 0.0882 | 0.166 | 0.18 | 0.353 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.355 | 0.458 | 0.0882 | 0.545 | 0.724 | 0.804 | 0.395 |
| rnx native off | 37 | 49.5 | 36.1 | 56.9 | 61 | 65.4 | 48.3 |
| numpy | 0.122 | 0.152 | 0.0235 | 1.82 | 0.477 | 0.713 | 1.57 |
| pyarrow | 0.172 | 0.484 | 0.00435 | 1.2 | 0.739 | 0.791 | 1.51 |
| pandas | 0.251 | 0.174 | 0.236 | 2.6 | 0.963 | 0.813 | 1.97 |
| polars | 0.0714 | 0.397 | 0.000121 | 0.322 | 0.608 | 0.705 | 2.26 |
| Python | 3.15 | 16.2 | 1.21 | 10.1 | 23 | 23.5 | 13.4 |
| C scalar | 0.353 | 0.357 | 0.176 | 0.353 | 0.297 | 0.375 | 0.357 |
| C SIMD | 0.0948 | 0.188 | 0.176 | 0.105 | 0.23 | 0.32 | 0.356 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.511 | 0.656 | 0.0885 | 0.666 | 1.17 | 1.33 | 0.673 |
| rnx native off | 37.5 | 48.9 | 36.3 | 57 | 61.9 | 65.5 | 48.8 |
| numpy | 0.292 | 0.443 | 0.0237 | 2.28 | 1.44 | 1.72 | 2.08 |
| pyarrow | 0.323 | 1.02 | 0.0028 | 1.56 | 1.3 | 1.41 | 1.62 |
| pandas | 0.651 | 0.46 | 0.195 | 4.15 | 2.37 | 2.6 | 3.36 |
| polars | 0.211 | 0.957 | ≤0 | 0.846 | 1.34 | 1.47 | 2.34 |
| Python | 3.18 | 16.4 | 1.23 | 10 | 28.3 | 26.9 | 18.6 |
| C scalar | 0.519 | 0.619 | 0.176 | 0.495 | 0.74 | 0.806 | 0.677 |
| C SIMD | 0.295 | 0.481 | 0.177 | 0.313 | 0.555 | 0.726 | 0.608 |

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
| rnx | 195.5 | 201.7 | 192.1 | 195.7 | 201.7 | 219.2 | 210.2 |
| rnx native off | 224.5 | 238.6 | 219.7 | 243.0 | 289.2 | 296.3 | 274.3 |
| numpy | 49.2 | 48.6 | 48.7 | 50.9 | 49.8 | 49.7 | 50.2 |
| pyarrow | 178.8 | 178.4 | 177.3 | 181.0 | 182.5 | 182.5 | 178.7 |
| pandas | 184.7 | 181.4 | 184.9 | 190.0 | 187.7 | 185.6 | 188.2 |
| polars | 115.3 | 118.9 | 117.2 | 119.1 | 122.1 | 122.8 | 121.9 |
| Python | 97.9 | 112.6 | 95.2 | 105.3 | 129.9 | 123.2 | 110.5 |
| C scalar | 5.8 | 5.9 | 5.6 | 5.6 | 6.3 | 7.3 | 7.5 |
| C SIMD | 5.3 | 5.7 | 5.7 | 5.4 | 5.9 | 7.2 | 7.4 |

## Pipeline group · rnx `43740fcc`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 43740fcc00bb9c6d766f2fed78f1e451073e0b24; engine 07b8457c938aecdf10cd33cd422f4805744560f8; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 0.993 | 1.63 | 3.52 | 3.69 |
| C scalar crumb128 | 0.543 | 1.33 | 0.97 | 1.14 |
| C scalar crumb1024 | 0.465 | 0.957 | 0.972 | 1.48 |
| C scalar crumb8192 | 0.48 | 0.961 | 1.16 | 1.63 |
| C scalar column | 0.645 | 1.39 | 1.9 | 2.58 |
| C scalar fused | 0.667 | 1.09 | 2.62 | 2.76 |
| C SIMD element | 0.938 | 1.66 | 3.53 | 3.76 |
| C SIMD crumb128 | 0.567 | 1.32 | 0.934 | 1.33 |
| C SIMD crumb1024 | 0.467 | 0.956 | 0.875 | 1.37 |
| C SIMD crumb8192 | 0.475 | 0.954 | 1.08 | 1.6 |
| C SIMD column | 0.628 | 1.37 | 1.79 | 2.51 |
| C SIMD fused | 0.664 | 1.05 | 2.54 | 2.67 |
| rnx fused | 1.35 | 1.66 | 4.4 | 4.52 |
| rnx native off fused | 35.1 | 35.9 | 76.7 | 76.2 |
| rnx element | 61.6 | 62.7 | 133 | 133 |
| rnx crumb128 | 164 | 164 | 442 | 442 |
| rnx crumb1024 | 158 | 159 | 438 | 441 |
| rnx crumb8192 | 158 | 159 | 437 | 441 |
| rnx column | 158 | 160 | 441 | 440 |
| python | 16.2 | 16.1 | 30.6 | 30.9 |
| numpy | 1.97 | 2.34 | 7.39 | 9.32 |
| numexpr | 3.52 | 4.08 | 7.51 | 7.79 |
| pyarrow | 0.768 | 1.41 | 3.94 | 4.74 |
| pandas | 1.45 | 2.05 | 5.24 | 8.13 |
| polars-eager | 0.465 | 1.04 | 2.05 | 2.99 |
| polars-lazy | 0.471 | 0.769 | 1.18 | 1.44 |
| polars-streaming | 0.511 | 0.783 | 1.17 | 1.42 |
| duckdb | 1.52 | 1.73 | 2.42 | 2.29 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `43740fcc00bb9c6d766f2fed78f1e451073e0b24`. The release runner was built on strix with Rust 1.98.1, the toolchain the repository pins (`cargo build --release -p rnx`), from the published commit itself. Runner sha256 `4569f50421f2078722321ea389165fc917e73332bcab1dbf1a6584d14046bb3c`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `6b49b1c18f672645b010708c9c1a7b1f8af76949fcb5744b6b01bd6fce8b6538`, run with run.py, contender.py and vector.c of rnx-bench 5bea8652 (identical to 5d9b148e), pass counts seeded from the `e8652cbf` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `f7018f8ea30241dca456f941f9e380b1f7dca58909e23304b3ab1db107b326aa`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 5bea8652.
- Native routes: no new witness was run here. The Results of ADR 0418 report its controls and route witnesses; the pipeline routes are those witnessed at `8e5a840c`.
- Raw samples and receipts stay outside git.
