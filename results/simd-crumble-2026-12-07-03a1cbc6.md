# SIMD crumble · 2026-12-07 · rnx `03a1cbc6`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `43740fcc`

rnx ADR 0419 makes `axpy`, `y[j] = y[j] + a * x[j]`, store each tile of a write of 65,536 elements or more straight into the destination array, as ADR 0418 did for `cumsum`, after a certificate proves that each row reads its old value once and stores once, at the same row, and stops the invocation on a malformed native exit instead of replaying. The loop and its arithmetic are unchanged.

- `axpy` fell from 0.674 to 0.568 ns per element at 65,536 elements and from 0.724 to 0.600 at 1,000,000 (0.84 and 0.83 times), and at 10,000,000 from 1.17 to 0.805 (0.69 times). At 10,000,000 it now leads numpy (1.48), pyarrow (1.41) and polars (1.32), level with scalar C's 0.777; SIMD-enabled C took 0.595. At 1,000 elements, below the tiling threshold, rnx read 1.17 then 1.14.
- At 10,000,000 elements rnx's `cumsum`, 0.678 against 0.673 last run, is the fastest contender this time, because both C builds read slower (0.718 and 0.719 against 0.677 and 0.608), within the bimodal 10M spread noted below.
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 1.0, `dot` 1.3, `count` 0.50, `filtered` 1.7, `axpy` 1.9 (was 2.4), `fused` 2.2 and `cumsum` 1.1.
- The other rnx primitive cells did not change route, yet three in-cache cells read higher than last run: `filtered` 0.601 against 0.545 at 1,000,000 and 0.585 against 0.555 at 65,536, and `fused` 0.858 against 0.804 at 1,000,000. Every other rnx primitive cell from 1,000 to 1,000,000 elements is within 4.8% of the previous run, and every rnx pipeline cell is within 3.2%.

## Primitive group · rnx `03a1cbc6`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 03a1cbc6720fd29af403cab524328e43f9cbf515; engine ce6aae80c947bda103b452e3a1c1254fb0576333; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.351 | 0.443 | 0.0946 | 0.562 | 1.14 | 1.18 | 0.998 |
| rnx native off | 36.6 | 48.4 | 36.2 | 56.7 | 60.9 | 64.6 | 48.2 |
| numpy | 0.396 | 0.442 | 0.197 | 2.83 | 0.657 | 0.858 | 2.32 |
| pyarrow | 1.71 | 3.5 | 1.56 | 8.3 | 5.12 | 3.38 | 3.48 |
| pandas | 4.17 | 13.8 | 3.47 | 50.8 | 39 | 28.1 | 9.2 |
| polars | 0.155 | 0.564 | 0.105 | 3.13 | 3.44 | 2.17 | 15 |
| Python | 2.79 | 16.9 | 1.25 | 10.3 | 19.2 | 18 | 9.95 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0746 | 0.0788 | 0.186 | 0.0761 | 0.0865 | 0.0823 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.352 | 0.436 | 0.0882 | 0.585 | 0.568 | 0.707 | 0.39 |
| rnx native off | 36.9 | 48.8 | 36.2 | 57 | 61.9 | 66.2 | 48.3 |
| numpy | 0.118 | 0.102 | 0.0265 | 1.83 | 0.227 | 0.606 | 1.57 |
| pyarrow | 0.194 | 0.377 | 0.027 | 1.34 | 0.418 | 0.43 | 1.53 |
| pandas | 0.263 | 0.312 | 0.351 | 3.23 | 1.25 | 1.22 | 1.95 |
| polars | 0.0703 | 0.189 | 0.00159 | 0.321 | 0.381 | 0.412 | 2.44 |
| Python | 2.75 | 16.5 | 1.22 | 10.3 | 18.3 | 17.4 | 9.38 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.244 | 0.353 |
| C SIMD | 0.0878 | 0.128 | 0.176 | 0.0883 | 0.18 | 0.193 | 0.353 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.36 | 0.474 | 0.0883 | 0.601 | 0.6 | 0.858 | 0.414 |
| rnx native off | 37.1 | 48.9 | 36.2 | 57.1 | 61.3 | 65.3 | 48.3 |
| numpy | 0.131 | 0.157 | 0.0236 | 1.82 | 0.455 | 0.651 | 1.55 |
| pyarrow | 0.177 | 0.481 | 0.00437 | 1.27 | 0.687 | 0.801 | 1.47 |
| pandas | 0.262 | 0.184 | 0.261 | 2.69 | 1.08 | 0.987 | 1.97 |
| polars | 0.0965 | 0.383 | 0.000111 | 0.364 | 0.605 | 0.717 | 2.27 |
| Python | 3.34 | 17.6 | 1.24 | 10.6 | 25.7 | 24.8 | 14 |
| C scalar | 0.352 | 0.36 | 0.176 | 0.353 | 0.322 | 0.384 | 0.365 |
| C SIMD | 0.101 | 0.193 | 0.176 | 0.109 | 0.243 | 0.322 | 0.363 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.507 | 0.616 | 0.0881 | 0.665 | 0.805 | 1.34 | 0.678 |
| rnx native off | 37.6 | 49 | 35.7 | 57.6 | 61.4 | 65.4 | 48.2 |
| numpy | 0.338 | 0.458 | 0.0244 | 2.59 | 1.48 | 1.78 | 2.15 |
| pyarrow | 0.383 | 1.07 | 0.00292 | 1.78 | 1.41 | 1.48 | 1.63 |
| pandas | 0.728 | 0.468 | 0.201 | 4.6 | 2.58 | 2.48 | 3.56 |
| polars | 0.265 | 1 | 1.71e-06 | 1.01 | 1.32 | 1.45 | 2.44 |
| Python | 3.31 | 15.7 | 1.43 | 11.2 | 27.7 | 27.2 | 19.6 |
| C scalar | 0.536 | 0.657 | 0.178 | 0.558 | 0.777 | 0.855 | 0.718 |
| C SIMD | 0.303 | 0.494 | 0.178 | 0.323 | 0.595 | 0.755 | 0.719 |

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
| rnx | 195.6 | 202.4 | 192.0 | 196.0 | 202.4 | 217.7 | 212.1 |
| rnx native off | 224.1 | 241.7 | 219.5 | 243.7 | 291.3 | 298.0 | 274.0 |
| numpy | 49.8 | 49.6 | 49.9 | 51.4 | 49.9 | 49.9 | 51.0 |
| pyarrow | 178.8 | 180.1 | 178.1 | 181.8 | 182.8 | 183.6 | 182.0 |
| pandas | 186.0 | 185.2 | 184.5 | 191.2 | 189.0 | 187.6 | 188.7 |
| polars | 119.1 | 120.7 | 117.9 | 120.1 | 123.0 | 122.7 | 123.4 |
| Python | 98.5 | 112.7 | 95.6 | 106.2 | 129.8 | 124.3 | 115.8 |
| C scalar | 5.8 | 6.1 | 5.7 | 5.7 | 6.6 | 7.3 | 7.5 |
| C SIMD | 5.5 | 5.8 | 5.8 | 5.4 | 5.8 | 7.4 | 7.4 |

## Pipeline group · rnx `03a1cbc6`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 03a1cbc6720fd29af403cab524328e43f9cbf515; engine ce6aae80c947bda103b452e3a1c1254fb0576333; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.77 | 3.61 | 3.79 |
| C scalar crumb128 | 0.573 | 1.38 | 1.07 | 1.62 |
| C scalar crumb1024 | 0.475 | 1.04 | 1.07 | 1.61 |
| C scalar crumb8192 | 0.497 | 1.01 | 1.21 | 1.78 |
| C scalar column | 0.655 | 1.47 | 2.05 | 3.11 |
| C scalar fused | 0.677 | 1.19 | 2.63 | 2.77 |
| C SIMD element | 0.973 | 1.75 | 3.7 | 3.84 |
| C SIMD crumb128 | 0.606 | 1.4 | 1.03 | 1.62 |
| C SIMD crumb1024 | 0.473 | 1.03 | 0.945 | 1.51 |
| C SIMD crumb8192 | 0.477 | 0.997 | 1.1 | 1.64 |
| C SIMD column | 0.647 | 1.45 | 1.89 | 2.98 |
| C SIMD fused | 0.611 | 1.17 | 2.56 | 2.72 |
| rnx fused | 1.38 | 1.69 | 4.48 | 4.5 |
| rnx native off fused | 35.2 | 35.9 | 75.7 | 76.2 |
| rnx element | 61.6 | 62.1 | 132 | 133 |
| rnx crumb128 | 165 | 166 | 446 | 451 |
| rnx crumb1024 | 161 | 161 | 444 | 444 |
| rnx crumb8192 | 160 | 160 | 443 | 443 |
| rnx column | 163 | 163 | 445 | 446 |
| python | 17.3 | 17.5 | 31.4 | 31.8 |
| numpy | 2.06 | 2.58 | 7.66 | 9.66 |
| numexpr | 3.62 | 4.32 | 7.4 | 8.16 |
| pyarrow | 0.876 | 1.55 | 4.1 | 5.17 |
| pandas | 1.47 | 2.12 | 5.57 | 9.02 |
| polars-eager | 0.498 | 1.1 | 2.42 | 3.34 |
| polars-lazy | 0.517 | 0.836 | 1.22 | 1.52 |
| polars-streaming | 0.524 | 0.839 | 1.23 | 1.67 |
| duckdb | 1.58 | 1.69 | 2.45 | 2.47 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `03a1cbc6720fd29af403cab524328e43f9cbf515`. The release runner was built on strix with Rust 1.98.1, the toolchain the repository pins (`cargo build --release -p rnx`), from the published commit itself. Runner sha256 `7c54ae4c00dffc5f453481aa0fc5e7ecf07332dc2d4d23addf653cb22c8bc96d`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `edd2569cc65f22405b8b703532006e97f9f4181fac334ae5484e11c188126704`, run with run.py, contender.py and vector.c of rnx-bench 66ef2914 (identical to 5bea8652), pass counts seeded from the `43740fcc` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `06566c42ec37a3acbc3e0cb8373916ee11fe469dc61b3e348ef64c5fa2d2b83d`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 66ef2914.
- Native routes: no new witness was run here. The Results of ADR 0419 report its controls and route witnesses; the pipeline routes are those witnessed at `8e5a840c`.
- Raw samples and receipts stay outside git.
