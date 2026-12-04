# SIMD crumble · 2026-12-04 · rnx `8e5a840c`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `14de248f`

rnx ADR 0404 lets one native loop region read three packed arrays, one I64 and two F64. The pipeline group's fused source reads `s`, `x` and `y`, and now runs as native code.

- `rnx fused`, pipeline group: 35.0, 35.6, 77.1 and 76.3 ns per row are now 1.41, 1.68, 4.51 and 4.48, 17 to 25 times faster. At 10,000,000 rows and about 50% selected that is 2.1 times faster than numpy's 9.63 and level with pyarrow's 4.56, but 1.6 times scalar C's fused loop at 2.80 and 2.9 times the SIMD-enabled C build with 1,024-row crumbs at 1.52. Every pass completes inside one native region entry.
- `rnx element` stays interpreted, now because its loop calls a user function, which the native region refuses. The crumb and whole-column sources still fall back to the legacy engine. Every other rnx pipeline cell moved by 1.6% or less.
- The primitive group's sources and routes are unchanged. Its rnx cells at 1,000 to 1,000,000 elements and every time to first result moved by 5.1% or less. The native reduction cells at 10,000,000 elements stay noisy within a run (see the previous report), and moved both ways: `sum` 0.777 to 0.58, `count` 1.12 to 1.31, `filtered` 1.24 to 1.12.

## Primitive group · rnx `8e5a840c`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 8e5a840cac68baa106299323305f1af9d280ed05; engine 723045fe15205057a5c89bde8f5df9eab736719a; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 1.27 | 1.04 | 1.84 | 68.9 | 49.9 |
| rnx native off | 36.9 | 48.2 | 35.9 | 55.5 | 60.1 | 65 | 47.5 |
| numpy | 0.397 | 0.447 | 0.193 | 2.82 | 0.666 | 1.04 | 2.33 |
| pyarrow | 1.71 | 3.39 | 1.54 | 8.44 | 5.01 | 3.36 | 3.53 |
| pandas | 4.16 | 14 | 3.33 | 51.2 | 38.8 | 27.7 | 9.09 |
| polars | 0.162 | 0.559 | 0.104 | 3.14 | 3.41 | 2.21 | 15.1 |
| Python | 2.76 | 16.9 | 1.25 | 10.3 | 19.1 | 18.1 | 9.97 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0747 | 0.0789 | 0.186 | 0.0761 | 0.0865 | 0.0823 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.704 | 1.06 | 1.27 | 0.982 | 2.08 | 69 | 50.1 |
| rnx native off | 37 | 48.5 | 35.9 | 55.4 | 60.4 | 65.5 | 48.2 |
| numpy | 0.118 | 0.101 | 0.0263 | 1.82 | 0.216 | 0.458 | 1.57 |
| pyarrow | 0.103 | 0.368 | 0.00391 | 1.34 | 0.42 | 0.432 | 1.54 |
| pandas | 0.263 | 0.322 | 0.243 | 3.18 | 1.24 | 1.31 | 1.96 |
| polars | 0.0435 | 0.182 | 0.000365 | 0.304 | 0.385 | 0.413 | 2.45 |
| Python | 2.74 | 16.5 | 1.22 | 10.3 | 18.3 | 17.4 | 9.32 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.321 | 0.244 | 0.352 |
| C SIMD | 0.0878 | 0.128 | 0.176 | 0.0883 | 0.18 | 0.197 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.712 | 1.09 | 1.28 | 1 | 2.24 | 69.3 | 50.4 |
| rnx native off | 37.1 | 48.7 | 36 | 56 | 61.1 | 65.4 | 48.4 |
| numpy | 0.136 | 0.154 | 0.0429 | 1.82 | 0.493 | 0.752 | 1.55 |
| pyarrow | 0.171 | 0.51 | 0.0705 | 1.26 | 0.721 | 0.808 | 1.5 |
| pandas | 0.279 | 0.18 | 0.195 | 2.67 | 0.99 | 0.783 | 1.98 |
| polars | 0.0855 | 0.398 | 0.000315 | 0.375 | 0.6 | 0.74 | 2.29 |
| Python | 3.35 | 17.9 | 1.24 | 10.4 | 26.5 | 25.5 | 16.3 |
| C scalar | 0.353 | 0.362 | 0.176 | 0.353 | 0.376 | 0.39 | 0.364 |
| C SIMD | 0.101 | 0.193 | 0.176 | 0.109 | 0.243 | 0.318 | 0.363 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.58 | 1.11 | 1.31 | 1.12 | 64.5 | 70.4 | 51.1 |
| rnx native off | 37.1 | 48.5 | 35.6 | 55.1 | 60.1 | 66.8 | 48.9 |
| numpy | 0.345 | 0.455 | 0.0245 | 2.56 | 1.45 | 1.81 | 2.15 |
| pyarrow | 0.389 | 1.13 | 0.00394 | 1.76 | 1.32 | 1.54 | 1.64 |
| pandas | 0.756 | 0.473 | 0.194 | 4.56 | 2.6 | 2.76 | 3.53 |
| polars | 0.268 | 0.997 | ≤0 | 0.94 | 1.33 | 1.46 | 2.44 |
| Python | 2.66 | 17.6 | 1.43 | 11.2 | 26.7 | 29.3 | 20.4 |
| C scalar | 0.537 | 0.661 | 0.178 | 0.562 | 0.779 | 0.858 | 0.72 |
| C SIMD | 0.301 | 0.503 | 0.178 | 0.323 | 0.596 | 0.759 | 0.722 |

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
| rnx | 194.8 | 201.4 | 191.6 | 195.7 | 205.6 | 284.7 | 259.6 |
| rnx native off | 228.9 | 245.9 | 224.3 | 247.9 | 295.7 | 301.3 | 280.4 |
| numpy | 49.7 | 50.2 | 49.8 | 52.0 | 49.4 | 50.0 | 50.8 |
| pyarrow | 178.9 | 181.7 | 177.9 | 182.8 | 182.8 | 182.0 | 182.2 |
| pandas | 185.6 | 185.8 | 184.1 | 192.1 | 187.8 | 187.8 | 188.7 |
| polars | 118.6 | 120.5 | 117.9 | 120.6 | 123.1 | 123.0 | 122.4 |
| Python | 97.8 | 112.3 | 95.8 | 105.5 | 129.4 | 124.3 | 115.7 |
| C scalar | 5.7 | 6.0 | 5.8 | 5.9 | 5.9 | 7.4 | 7.4 |
| C SIMD | 5.6 | 5.9 | 5.5 | 5.5 | 5.9 | 7.1 | 7.3 |

## Pipeline group · rnx `8e5a840c`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo 8e5a840cac68baa106299323305f1af9d280ed05; engine 723045fe15205057a5c89bde8f5df9eab736719a; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.01 | 1.77 | 3.61 | 3.69 |
| C scalar crumb128 | 0.543 | 1.33 | 1.05 | 1.62 |
| C scalar crumb1024 | 0.475 | 1.04 | 1.05 | 1.61 |
| C scalar crumb8192 | 0.494 | 1.01 | 1.21 | 1.78 |
| C scalar column | 0.673 | 1.47 | 2.04 | 3.12 |
| C scalar fused | 0.664 | 1.19 | 2.63 | 2.8 |
| C SIMD element | 0.991 | 1.76 | 3.7 | 3.83 |
| C SIMD crumb128 | 0.601 | 1.4 | 1.03 | 1.62 |
| C SIMD crumb1024 | 0.469 | 1.02 | 0.935 | 1.52 |
| C SIMD crumb8192 | 0.491 | 0.989 | 1.1 | 1.63 |
| C SIMD column | 0.649 | 1.45 | 1.9 | 2.95 |
| C SIMD fused | 0.662 | 1.17 | 2.56 | 2.71 |
| rnx fused | 1.41 | 1.68 | 4.51 | 4.48 |
| rnx native off fused | 35.2 | 35.7 | 75.3 | 75.7 |
| rnx element | 61.5 | 61.6 | 132 | 133 |
| rnx crumb128 | 165 | 166 | 448 | 446 |
| rnx crumb1024 | 160 | 162 | 441 | 443 |
| rnx crumb8192 | 159 | 159 | 441 | 443 |
| rnx column | 159 | 163 | 443 | 444 |
| python | 17.3 | 17 | 31.4 | 31.7 |
| numpy | 2.04 | 2.57 | 7.5 | 9.63 |
| numexpr | 3.51 | 4.34 | 7.4 | 8.23 |
| pyarrow | 0.846 | 1.56 | 4.23 | 4.56 |
| pandas | 1.43 | 2.18 | 5.56 | 9.08 |
| polars-eager | 0.493 | 1.11 | 2.4 | 3.26 |
| polars-lazy | 0.535 | 0.841 | 1.12 | 1.66 |
| polars-streaming | 0.542 | 0.797 | 1.21 | 1.66 |
| duckdb | 1.55 | 1.76 | 2.46 | 2.37 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `8e5a840cac68baa106299323305f1af9d280ed05`, release runner built on strix with Rust 1.98.1 (`cargo build --locked --release --bin rnx`), sha256 `faf2eb29c00879547665352d37c79bc445edd1821d75aa1d785f39fdc7330b64`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `e649b4d6cea5fe4ddfbcb4ade51fe368ee0b8291be26204b64ef9338ff4fd536`, run with the committed run.py, contender.py and vector.c.
- Pipeline group: five rounds, receipt RESULT.json sha256 `1609a225a237cc531cce2373590ffe5de4bd3048285a2605586ab15f2031d4af`, run with the committed pipeline_run.py, pipeline.py and pipeline.c.
- Native routes: an instrumented native-entry witness on `8e5a840c`, outside the timed runs, receipt sha256 `f35915e5ffe6dd65fad92a4b09e17979c7fe98ffeef3b3d8833591b3d5319afd`. The 28 primitive sources are byte-identical to those of the `14de248f` witness and route as it reported. The seven rnx pipeline routes were checked at 10,000,000 rows, threshold 50 and three passes: `rnx fused` ran all three passes through one entry of the three-read region, with one Continue exit, no Fuel, Retry or replay exits and zero staged bytes. All 35 outputs matched scalar C. The harness at rnx-bench `aa0a127c` still printed the `14de248f` routes under the pipeline table; the routes here are the witnessed ones, and pipeline_run.py now prints them.
- Raw samples and receipts stay outside git.
