# SIMD crumble · 2026-12-06 · rnx `e9be733d`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `701376e0`

rnx ADR 0415 runs the two-source reduction `dot`, `s = s + x[j] * y[j]` inside a pass loop, over a proven inner prefix on the edge from the outer pass header: one bound from the limit, both array lengths and the fuel, no per-element fuel or bounds checks, and the sum in a register with one rounded multiply and one rounded add per row in the original order.

- `dot` fell from 1.07 to 0.442 ns per element at 1,000 elements, from 1.06 to 0.437 at 65,536 and from 1.10 to 0.470 at 1,000,000 (0.41, 0.41 and 0.43 times). At 10,000,000 it read 1.12 then 0.662 (0.59 times); 10M cells carry the round-to-round prefetcher spread described in the variance write-up.
- On `dot` rnx now passes pyarrow at 1,000,000 (0.470 against 0.497) and pyarrow and polars at 10,000,000 (0.662 against 1.16 and 0.992), where it is level with scalar C's 0.653. numpy (0.157 at 1,000,000), pandas, SIMD-enabled C, scalar C (0.364) and polars (0.399) remain ahead in cache.
- In cache, at 1,000,000 elements, rnx ÷ scalar C now reads `sum` 2.0, `dot` 1.3 (was 3.1), `count` 0.50, `filtered` 2.8, `axpy` 2.0, `fused` 2.2 and `cumsum` 1.6.
- Every other rnx primitive cell from 1,000 to 1,000,000 elements is within 1.9% of the previous run, and every rnx pipeline cell within 2.2%. ADR 0416, which takes `sum` to about scalar C on nano, was published after this run and is not measured here.

## Primitive group · rnx `e9be733d`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo e9be733d0fe8a53adce8b146292564dac1a8a50f; engine c062264ebaa5d881cfc9bd5b488bb07245c02f87; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

At 10,000,000 elements strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.711 | 0.442 | 0.0946 | 1.03 | 1.15 | 1.21 | 1.02 |
| rnx native off | 36.5 | 48.2 | 35.9 | 56.2 | 61.6 | 65.9 | 47.6 |
| numpy | 0.395 | 0.443 | 0.198 | 2.82 | 0.659 | 0.913 | 2.31 |
| pyarrow | 1.72 | 3.44 | 1.55 | 8.39 | 5 | 3.35 | 3.51 |
| pandas | 4.18 | 13.9 | 3.42 | 50.8 | 38.6 | 28.4 | 9.08 |
| polars | 0.157 | 0.561 | 0.105 | 3.07 | 3.45 | 2.16 | 15 |
| Python | 2.79 | 17 | 1.26 | 10.3 | 19.1 | 17.9 | 10 |
| C scalar | 0.326 | 0.332 | 0.187 | 0.345 | 0.203 | 0.23 | 0.353 |
| C SIMD | 0.075 | 0.079 | 0.186 | 0.0761 | 0.0865 | 0.0824 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.705 | 0.437 | 0.0881 | 0.977 | 0.675 | 0.71 | 0.506 |
| rnx native off | 37.4 | 49.3 | 36 | 56.5 | 61.9 | 66.1 | 48.3 |
| numpy | 0.118 | 0.102 | 0.0265 | 1.81 | 0.224 | 0.49 | 1.57 |
| pyarrow | 0.196 | 0.373 | 0.0269 | 1.37 | 0.414 | 0.431 | 1.53 |
| pandas | 0.264 | 0.316 | 0.244 | 3.24 | 1.26 | 1.21 | 1.95 |
| polars | 0.0703 | 0.194 | 0.00162 | 0.322 | 0.38 | 0.409 | 2.45 |
| Python | 2.76 | 16.5 | 1.22 | 10.3 | 18.2 | 17.5 | 9.4 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.245 | 0.352 |
| C SIMD | 0.0878 | 0.128 | 0.176 | 0.0883 | 0.181 | 0.197 | 0.353 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.713 | 0.47 | 0.088 | 1 | 0.74 | 0.863 | 0.577 |
| rnx native off | 37 | 48.9 | 35.9 | 56.7 | 61 | 64.6 | 49 |
| numpy | 0.137 | 0.157 | 0.0235 | 1.82 | 0.448 | 0.695 | 1.55 |
| pyarrow | 0.173 | 0.497 | 0.00441 | 1.26 | 0.694 | 0.84 | 1.51 |
| pandas | 0.273 | 0.178 | 0.285 | 2.66 | 1.18 | 0.919 | 1.98 |
| polars | 0.0866 | 0.399 | 0.000104 | 0.371 | 0.615 | 0.717 | 2.28 |
| Python | 3.33 | 17.6 | 1.23 | 10.7 | 26 | 25.5 | 14.7 |
| C scalar | 0.353 | 0.364 | 0.176 | 0.353 | 0.373 | 0.4 | 0.363 |
| C SIMD | 0.0991 | 0.195 | 0.176 | 0.109 | 0.242 | 0.321 | 0.366 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.776 | 0.662 | 0.0885 | 0.989 | 1.12 | 1.33 | 1.01 |
| rnx native off | 37.5 | 48.4 | 35.6 | 56.4 | 61.5 | 65.8 | 48.1 |
| numpy | 0.348 | 0.454 | 0.0244 | 2.44 | 1.48 | 1.81 | 2.14 |
| pyarrow | 0.381 | 1.16 | 0.00292 | 1.8 | 1.39 | 1.54 | 1.63 |
| pandas | 0.75 | 0.467 | 0.18 | 4.53 | 2.59 | 2.89 | 3.55 |
| polars | 0.265 | 0.992 | 1.58e-05 | 1.01 | 1.33 | 1.47 | 2.5 |
| Python | 3.42 | 18.1 | 1.3 | 11 | 26.6 | 27.1 | 18.7 |
| C scalar | 0.539 | 0.653 | 0.178 | 0.558 | 0.779 | 0.852 | 0.729 |
| C SIMD | 0.302 | 0.491 | 0.178 | 0.321 | 0.597 | 0.755 | 0.722 |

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
| rnx | 200.2 | 206.7 | 196.3 | 200.6 | 207.5 | 222.8 | 215.8 |
| rnx native off | 223.2 | 239.8 | 219.6 | 243.5 | 290.8 | 294.5 | 276.5 |
| numpy | 49.7 | 49.9 | 49.9 | 51.8 | 50.1 | 49.4 | 50.8 |
| pyarrow | 179.7 | 181.1 | 178.3 | 182.1 | 182.9 | 182.9 | 181.0 |
| pandas | 185.5 | 185.1 | 184.5 | 191.5 | 187.5 | 188.8 | 190.1 |
| polars | 118.7 | 120.8 | 117.9 | 119.4 | 123.1 | 122.9 | 123.1 |
| Python | 98.9 | 113.1 | 96.2 | 105.6 | 130.5 | 124.1 | 116.0 |
| C scalar | 5.7 | 6.0 | 5.7 | 5.8 | 6.6 | 7.4 | 7.3 |
| C SIMD | 5.3 | 5.9 | 5.7 | 5.3 | 5.9 | 7.3 | 7.6 |

## Pipeline group · rnx `e9be733d`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo e9be733d0fe8a53adce8b146292564dac1a8a50f; engine c062264ebaa5d881cfc9bd5b488bb07245c02f87; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max(0.6 s, setup) under the 10 s per-process cap. Every count and total equals scalar C's fused loop.

At 10,000,000 rows strix's hardware prefetcher is bimodal from run to run (`results/simd-crumble-10m-variance-2026-12-06.md`), so 10M cells carry more round-to-round spread than smaller sizes, and windows are sized to at least each cell's setup time to keep that spread from being amplified.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.77 | 3.59 | 3.78 |
| C scalar crumb128 | 0.549 | 1.35 | 1.07 | 1.43 |
| C scalar crumb1024 | 0.481 | 1.03 | 1.05 | 1.61 |
| C scalar crumb8192 | 0.487 | 1.01 | 1.22 | 1.75 |
| C scalar column | 0.655 | 1.47 | 2.05 | 3.11 |
| C scalar fused | 0.67 | 1.2 | 2.63 | 2.8 |
| C SIMD element | 0.985 | 1.75 | 3.7 | 3.88 |
| C SIMD crumb128 | 0.573 | 1.4 | 1.02 | 1.61 |
| C SIMD crumb1024 | 0.479 | 1.02 | 0.945 | 1.53 |
| C SIMD crumb8192 | 0.49 | 0.998 | 1.09 | 1.63 |
| C SIMD column | 0.654 | 1.45 | 1.86 | 2.98 |
| C SIMD fused | 0.669 | 1.17 | 2.56 | 2.71 |
| rnx fused | 1.39 | 1.67 | 4.55 | 4.52 |
| rnx native off fused | 35.2 | 35.4 | 75.4 | 76 |
| rnx element | 62 | 62.3 | 130 | 132 |
| rnx crumb128 | 165 | 166 | 444 | 444 |
| rnx crumb1024 | 159 | 160 | 438 | 441 |
| rnx crumb8192 | 158 | 159 | 441 | 439 |
| rnx column | 158 | 160 | 440 | 441 |
| python | 17.3 | 16 | 31.1 | 31.9 |
| numpy | 2.14 | 2.56 | 7.68 | 9.45 |
| numexpr | 3.52 | 4.34 | 7.48 | 8.21 |
| pyarrow | 0.784 | 1.55 | 4.18 | 5.2 |
| pandas | 1.48 | 2.21 | 5.42 | 9.07 |
| polars-eager | 0.496 | 1.1 | 2.43 | 3.37 |
| polars-lazy | 0.502 | 0.839 | 1.22 | 1.68 |
| polars-streaming | 0.517 | 0.786 | 1.23 | 1.66 |
| duckdb | 1.58 | 1.78 | 2.47 | 2.3 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `e9be733d0fe8a53adce8b146292564dac1a8a50f`. The release runner was built on strix with Rust 1.98.1, the toolchain the repository pins (`cargo build --release -p rnx`), from the published commit itself. Runner sha256 `3b55b97340d510bd9ecad3400985a2dff5cb2406a5b9e6409036eeabfd8b6887`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `357b072aa0fe45587904a0896ff0c0c62465d9b8645105074163b02ce1c75e34`, run with run.py, contender.py and vector.c of rnx-bench 18eec07e (identical to 321d31d5), pass counts seeded from the `701376e0` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `40c4a5a2752d84f81e4e2a673fa6286aca521450e07aec97e7696531b8bad8a3`, run with pipeline_run.py, pipeline.py and pipeline.c of rnx-bench 18eec07e.
- Native routes: no new witness was run here. ADR 0415's Results report the prefix's controls and its route witnesses; the pipeline routes are those witnessed at `8e5a840c`.
- Raw samples and receipts stay outside git.
