# SIMD crumble · 2026-12-05 · rnx `cf4de5d1`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `8e5a840c`

rnx ADR 0405 lets a native loop write a running sum into a packed array, and ADR 0406 lets it write one packed array from two others. The primitive group's `cumsum` and `fused` sources now run as native code up to the 8 MiB staging cap. ADR 0407 changed only the final test tool, not rnx, so this report also stands for `34a57162`.

- `rnx fused`, primitive group: 68.9, 69 and 69.3 ns per element at 1,000, 65,536 and 1,000,000 elements are now 2.1, 2.14 and 2.22, 31 to 33 times faster. At 1,000,000 elements that is 5.8 times scalar C's 0.383 and 3.1 times numpy's 0.705.
- `rnx cumsum`: 49.9, 50.1 and 50.4 are now 1.66, 1.82 and 1.91, 26 to 30 times faster. At 1,000,000 elements that is 5.3 times scalar C's 0.361 and 1.2 times numpy's 1.56.
- At 10,000,000 elements the destinations are 80 MB, over the staging cap, and `fused`, `cumsum` and `axpy` stay interpreted at 72.9, 51.6 and 63.9. Bounded staging tiles are the next item on the numerics roadmap.
- Time to first result at 1,000,000 elements fell from 284.7 to 223.1 ms for `fused` and from 259.6 to 217.4 ms for `cumsum`.
- Every other rnx primitive cell moved by 5.4% or less, except the two noisy native reductions at 10,000,000 elements: `sum` 0.58 to 0.751 and `count` 1.31 to 1.08. Every rnx pipeline cell moved by 3.8% or less; the pipeline routes are unchanged.
- The harness now seeds each cell's pass counts from the previous run on the same host and confirms them with one timed window, caps every pass count so the scalar C reference at the same count finishes within 10 s, and saves each cell and sample so an interrupted run resumes. The kernels, contenders, sizes and timing method are unchanged.

## Primitive group · rnx `cf4de5d1`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo cf4de5d1541fda5c1f51b54ecea16233b0208aa1; engine 8f86eb9402942196c30bcf611a3de611ce1d5217; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot, repeated until one measured window differs by at least 0.3 s, so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 1.27 | 1.05 | 1.9 | 2.1 | 1.66 |
| rnx native off | 36.6 | 48.2 | 36 | 56 | 60.2 | 65.1 | 47.5 |
| numpy | 0.396 | 0.441 | 0.197 | 2.81 | 0.658 | 0.924 | 2.36 |
| pyarrow | 1.68 | 3.45 | 1.54 | 8.36 | 4.95 | 3.43 | 3.46 |
| pandas | 4.09 | 13.9 | 3.38 | 51.2 | 38.5 | 27.7 | 9.11 |
| polars | 0.16 | 0.562 | 0.104 | 3.08 | 3.46 | 2.18 | 15.1 |
| Python | 2.78 | 16.9 | 1.26 | 10.3 | 19.1 | 18 | 10.1 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.203 | 0.229 | 0.353 |
| C SIMD | 0.0745 | 0.0789 | 0.186 | 0.0761 | 0.0865 | 0.0823 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.704 | 1.06 | 1.26 | 0.982 | 2.02 | 2.14 | 1.82 |
| rnx native off | 37 | 48.6 | 36 | 56 | 60.7 | 65.3 | 48.1 |
| numpy | 0.118 | 0.102 | 0.0264 | 1.82 | 0.218 | 0.579 | 1.57 |
| pyarrow | 0.192 | 0.373 | 0.0268 | 1.35 | 0.411 | 0.428 | 1.53 |
| pandas | 0.262 | 0.322 | 0.243 | 3.25 | 1.17 | 1.4 | 1.96 |
| polars | 0.0438 | 0.185 | 0.00163 | 0.305 | 0.384 | 0.402 | 2.44 |
| Python | 2.72 | 16.5 | 1.22 | 10.1 | 18.3 | 17.4 | 9.36 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.263 | 0.243 | 0.352 |
| C SIMD | 0.0879 | 0.127 | 0.176 | 0.0883 | 0.178 | 0.181 | 0.354 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.7 | 1.09 | 1.28 | 0.999 | 2.36 | 2.22 | 1.91 |
| rnx native off | 37.3 | 49.4 | 35.9 | 56.6 | 60.6 | 65.2 | 48.1 |
| numpy | 0.135 | 0.154 | 0.0236 | 1.82 | 0.479 | 0.705 | 1.56 |
| pyarrow | 0.174 | 0.48 | 0.00439 | 1.25 | 0.727 | 0.795 | 1.49 |
| pandas | 0.269 | 0.176 | 0.26 | 2.63 | 1.02 | 0.939 | 1.99 |
| polars | 0.0871 | 0.397 | 0.000108 | 0.368 | 0.633 | 0.686 | 2.3 |
| Python | 3.14 | 17.6 | 1.25 | 10.6 | 26.5 | 25.4 | 13.9 |
| C scalar | 0.353 | 0.36 | 0.176 | 0.353 | 0.376 | 0.383 | 0.361 |
| C SIMD | 0.098 | 0.194 | 0.176 | 0.104 | 0.243 | 0.322 | 0.359 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.751 | 1.1 | 1.08 | 1.18 | 63.9 | 72.9 | 51.6 |
| rnx native off | 36.9 | 49 | 34.8 | 57.1 | 60.9 | 65.6 | 48.9 |
| numpy | 0.34 | 0.457 | 0.0242 | 2.58 | 1.45 | 1.78 | 2.14 |
| pyarrow | 0.371 | 0.981 | 0.00293 | 1.75 | 1.38 | 1.51 | 1.65 |
| pandas | 0.692 | 0.451 | 0.334 | 4.49 | 2.55 | 2.44 | 3.42 |
| polars | 0.267 | 0.989 | ≤0 | 0.989 | 1.33 | 1.46 | 2.46 |
| Python | 4.29 | 16.4 | 1.41 | 10.2 | 29 | 26.6 | 18.4 |
| C scalar | 0.536 | 0.65 | 0.178 | 0.537 | 0.782 | 0.859 | 0.671 |
| C SIMD | 0.304 | 0.495 | 0.178 | 0.31 | 0.571 | 0.761 | 0.716 |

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
| rnx | 198.0 | 203.9 | 194.1 | 198.6 | 207.8 | 223.1 | 217.4 |
| rnx native off | 226.5 | 244.5 | 222.4 | 245.7 | 292.8 | 297.6 | 275.6 |
| numpy | 49.4 | 49.3 | 49.2 | 51.4 | 49.8 | 50.2 | 50.9 |
| pyarrow | 178.6 | 179.7 | 177.6 | 181.9 | 181.8 | 181.9 | 180.9 |
| pandas | 184.6 | 185.7 | 184.9 | 191.0 | 188.3 | 187.7 | 189.8 |
| polars | 118.5 | 120.8 | 117.8 | 120.2 | 122.9 | 122.4 | 122.3 |
| Python | 98.1 | 111.9 | 95.0 | 105.2 | 129.1 | 123.9 | 114.9 |
| C scalar | 5.9 | 6.2 | 5.7 | 5.7 | 6.5 | 7.2 | 7.4 |
| C SIMD | 5.5 | 5.9 | 5.7 | 5.4 | 5.9 | 7.4 | 7.4 |

## Pipeline group · rnx `cf4de5d1`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo cf4de5d1541fda5c1f51b54ecea16233b0208aa1; engine 8f86eb9402942196c30bcf611a3de611ce1d5217; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1 | 1.77 | 3.53 | 3.78 |
| C scalar crumb128 | 0.545 | 1.37 | 1.01 | 1.62 |
| C scalar crumb1024 | 0.47 | 0.993 | 1.04 | 1.47 |
| C scalar crumb8192 | 0.498 | 1.01 | 1.23 | 1.75 |
| C scalar column | 0.649 | 1.46 | 1.88 | 3.09 |
| C scalar fused | 0.663 | 1.16 | 2.62 | 2.79 |
| C SIMD element | 0.966 | 1.75 | 3.7 | 3.82 |
| C SIMD crumb128 | 0.579 | 1.34 | 1.02 | 1.6 |
| C SIMD crumb1024 | 0.46 | 1.03 | 0.946 | 1.53 |
| C SIMD crumb8192 | 0.478 | 0.932 | 0.983 | 1.63 |
| C SIMD column | 0.655 | 1.41 | 1.9 | 2.95 |
| C SIMD fused | 0.665 | 1.15 | 2.57 | 2.71 |
| rnx fused | 1.39 | 1.63 | 4.34 | 4.49 |
| rnx native off fused | 35.1 | 36.2 | 75.5 | 75 |
| rnx element | 61.2 | 61.7 | 132 | 133 |
| rnx crumb128 | 165 | 165 | 443 | 450 |
| rnx crumb1024 | 161 | 160 | 444 | 442 |
| rnx crumb8192 | 159 | 159 | 442 | 442 |
| rnx column | 158 | 160 | 442 | 445 |
| python | 17.1 | 16.3 | 31.8 | 30.4 |
| numpy | 2.12 | 2.57 | 7.59 | 9.74 |
| numexpr | 3.44 | 4.32 | 7.34 | 8.22 |
| pyarrow | 0.796 | 1.42 | 4.16 | 5.27 |
| pandas | 1.49 | 2.14 | 5.45 | 9.13 |
| polars-eager | 0.485 | 1.11 | 2.34 | 3.16 |
| polars-lazy | 0.517 | 0.835 | 1.13 | 1.79 |
| polars-streaming | 0.497 | 0.835 | 1.22 | 1.71 |
| duckdb | 1.53 | 1.74 | 2.53 | 2.27 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows, from the instrumented native-entry witness at `8e5a840c` (see Provenance): `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `cf4de5d1541fda5c1f51b54ecea16233b0208aa1`, release runner built on strix with Rust 1.98.1 (`cargo build --locked --release --bin rnx`), sha256 `49eb5c591d28a78b224d62fe039d3745e69c54ffa00952088eca4a438debe2f6`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `7a1093e1d7967e29bf3a8b70599e5507f912fb680817d663599789a37e26ebab`, run with the committed run.py, contender.py and vector.c, pass counts seeded from the `8e5a840c` receipt.
- Pipeline group: five rounds, receipt RESULT.json sha256 `5f162e6acbd3bb32ac2f663ff86342678eab57088b290cd37ba0e1251fc019ee`, run with the committed pipeline_run.py, pipeline.py and pipeline.c.
- Native routes: no new witness was run at `cf4de5d1`. The pipeline routes are those witnessed at `8e5a840c`; ADR 0405 and 0406 changed no rule that the pipeline's sources meet, and every rnx pipeline cell moved by 3.8% or less. The primitive `cumsum` and `fused` routes are the ones the ADR 0405 and ADR 0406 Results report from their own native-entry witnesses: native at 1,000,000 elements, and over the staging cap at 10,000,000 elements, where the region makes no native entry.
- Raw samples and receipts stay outside git.
