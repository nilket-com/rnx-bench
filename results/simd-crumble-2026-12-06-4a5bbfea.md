# SIMD crumble · 2026-12-06 · rnx `4a5bbfea`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `dc5b3b7d`

rnx ADR 0411 runs a native packed write of 65,536 elements or more through ADR 0408's 1,024-element tiles, which until now served only writes over 8 MiB; smaller writes keep the whole-interval staging.

- At 65,536 elements `axpy` fell from 1.39 to 0.676 ns per element, `fused` from 2.27 to 1.59 and `cumsum` from 1.56 to 1.13 (0.49, 0.70 and 0.72 times). At 1,000,000 elements they fell from 1.63 to 0.739, 2.68 to 1.67 and 2.04 to 1.18 (0.45, 0.62 and 0.58 times). In every one of these six cells each new round is faster than each old round.
- In cache, at 1,000,000 elements, rnx now takes 2.0 times scalar C on `axpy` (was 4.4), 4.3 on `fused` (6.8) and 3.3 on `cumsum` (5.6). rnx is the fastest Python-stack contender on `cumsum` at every size from 65,536 up (1.13, 1.18 and 1.41 ns per element against pyarrow's 1.53, 1.51 and 1.63), and still on `axpy` at 10,000,000 elements (1.30 against polars' 1.32); numpy remains faster on `axpy` at 1,000,000 (0.451 against 0.739).
- At 1,000 elements nothing changed (every rnx cell within 1.5%), as expected below the threshold. Every rnx pipeline cell moved by 6.2% or less.
- At 10,000,000 elements, which ADR 0411 does not change, three rnx native cells read slower with rounds that do not overlap the previous run's: `sum` 0.73 to 0.907, `dot` 1.16 to 1.35 and `axpy` 1.10 to 1.30. The other contenders' 10,000,000-element cells moved by 4% or less except C scalar `sum` (+8%) and C SIMD `cumsum` (+10%), and the rnx reductions at that size have swung both ways across reports with no change to their code (`sum` 0.879 at `e7b03791`, 0.73 at `dc5b3b7d`, 0.907 here). This report records the 10,000,000-element rnx cells as varying between runs, likely in how rnx's large arrays are placed in memory, and does not attribute the movement to ADR 0411; the cause is not yet measured.

## Primitive group · rnx `4a5bbfea`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo ecafebdac1dc3dabd2a5e33830b13b2cf5318459; engine ec535ddf9f36d748566e86e6fbbd632d85e31bab; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot, repeated until one measured window differs by at least 0.3 s, so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 1.27 | 1.04 | 1.15 | 2.06 | 1.62 |
| rnx native off | 36.5 | 48.3 | 35.9 | 55.9 | 60.7 | 64.6 | 47.6 |
| numpy | 0.395 | 0.441 | 0.197 | 2.82 | 0.632 | 0.847 | 2.33 |
| pyarrow | 1.71 | 3.41 | 1.57 | 8.54 | 4.88 | 3.39 | 3.51 |
| pandas | 4.15 | 13.9 | 3.32 | 51.8 | 39.1 | 28.1 | 9.1 |
| polars | 0.16 | 0.564 | 0.104 | 3.12 | 3.41 | 2.15 | 15 |
| Python | 2.76 | 17 | 1.25 | 10.3 | 19.1 | 18 | 10.1 |
| C scalar | 0.326 | 0.332 | 0.188 | 0.345 | 0.202 | 0.229 | 0.353 |
| C SIMD | 0.0752 | 0.0788 | 0.187 | 0.0761 | 0.0865 | 0.0822 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.705 | 1.06 | 1.27 | 0.982 | 0.676 | 1.59 | 1.13 |
| rnx native off | 36.9 | 48.4 | 36.1 | 56.1 | 61 | 65.1 | 48.3 |
| numpy | 0.119 | 0.102 | 0.0264 | 1.79 | 0.218 | 0.473 | 1.57 |
| pyarrow | 0.195 | 0.371 | 0.0271 | 1.37 | 0.413 | 0.433 | 1.53 |
| pandas | 0.262 | 0.313 | 0.244 | 3.23 | 1.26 | 1.37 | 1.96 |
| polars | 0.0628 | 0.19 | 0.00161 | 0.321 | 0.387 | 0.416 | 2.45 |
| Python | 2.73 | 16.5 | 1.22 | 10.3 | 18.5 | 17.3 | 9.38 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.313 | 0.244 | 0.352 |
| C SIMD | 0.0879 | 0.128 | 0.177 | 0.0882 | 0.18 | 0.19 | 0.352 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.714 | 1.09 | 1.28 | 1 | 0.739 | 1.67 | 1.18 |
| rnx native off | 37 | 48.7 | 35.8 | 56.4 | 61.1 | 65.3 | 48.5 |
| numpy | 0.124 | 0.162 | 0.0236 | 1.82 | 0.451 | 0.685 | 1.55 |
| pyarrow | 0.175 | 0.556 | 0.0044 | 1.26 | 0.676 | 0.785 | 1.51 |
| pandas | 0.276 | 0.177 | 0.335 | 2.67 | 1.06 | 0.896 | 1.98 |
| polars | 0.0971 | 0.411 | 0.000113 | 0.368 | 0.618 | 0.736 | 2.29 |
| Python | 3.34 | 17.6 | 1.24 | 10.7 | 26.4 | 25.4 | 16 |
| C scalar | 0.352 | 0.366 | 0.176 | 0.353 | 0.374 | 0.391 | 0.362 |
| C SIMD | 0.0995 | 0.192 | 0.176 | 0.109 | 0.242 | 0.324 | 0.361 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.907 | 1.35 | 1.08 | 1.13 | 1.3 | 2.09 | 1.41 |
| rnx native off | 36.7 | 48.9 | 36.1 | 56.4 | 62.7 | 65.8 | 49.3 |
| numpy | 0.323 | 0.456 | 0.0238 | 2.65 | 1.48 | 1.75 | 2.16 |
| pyarrow | 0.392 | 1.15 | 0.00289 | 1.77 | 1.39 | 1.54 | 1.63 |
| pandas | 0.761 | 0.469 | 0.38 | 4.25 | 2.6 | 2.76 | 3.55 |
| polars | 0.269 | 0.942 | ≤0 | 1.01 | 1.32 | 1.46 | 2.54 |
| Python | 3.13 | 16.3 | 1.42 | 10.4 | 30.2 | 25.1 | 20.3 |
| C scalar | 0.539 | 0.659 | 0.178 | 0.563 | 0.784 | 0.859 | 0.721 |
| C SIMD | 0.303 | 0.505 | 0.178 | 0.323 | 0.599 | 0.758 | 0.722 |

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
| rnx | 195.9 | 204.9 | 190.8 | 196.0 | 205.3 | 218.6 | 212.2 |
| rnx native off | 223.0 | 239.1 | 218.8 | 242.3 | 289.8 | 295.9 | 273.5 |
| numpy | 49.6 | 49.4 | 49.6 | 51.2 | 49.9 | 50.2 | 50.9 |
| pyarrow | 178.8 | 180.9 | 177.8 | 181.2 | 182.9 | 182.2 | 181.2 |
| pandas | 185.5 | 185.1 | 185.0 | 191.3 | 188.1 | 188.7 | 189.2 |
| polars | 118.2 | 120.8 | 117.5 | 119.6 | 122.5 | 122.6 | 123.3 |
| Python | 98.5 | 112.7 | 95.8 | 105.3 | 129.5 | 124.2 | 114.9 |
| C scalar | 5.9 | 6.0 | 5.7 | 5.8 | 6.5 | 7.3 | 7.5 |
| C SIMD | 5.5 | 5.7 | 5.7 | 5.5 | 5.9 | 7.2 | 7.5 |

## Pipeline group · rnx `4a5bbfea`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo ecafebdac1dc3dabd2a5e33830b13b2cf5318459; engine ec535ddf9f36d748566e86e6fbbd632d85e31bab; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.01 | 1.76 | 3.61 | 3.8 |
| C scalar crumb128 | 0.569 | 1.36 | 1.04 | 1.63 |
| C scalar crumb1024 | 0.473 | 1.04 | 1.06 | 1.62 |
| C scalar crumb8192 | 0.494 | 1.01 | 1.23 | 1.78 |
| C scalar column | 0.666 | 1.47 | 2.05 | 3.12 |
| C scalar fused | 0.678 | 1.18 | 2.62 | 2.8 |
| C SIMD element | 0.992 | 1.76 | 3.7 | 3.83 |
| C SIMD crumb128 | 0.591 | 1.41 | 1.02 | 1.61 |
| C SIMD crumb1024 | 0.465 | 1.03 | 0.943 | 1.54 |
| C SIMD crumb8192 | 0.482 | 0.994 | 1.1 | 1.64 |
| C SIMD column | 0.667 | 1.45 | 1.89 | 2.97 |
| C SIMD fused | 0.667 | 1.17 | 2.56 | 2.72 |
| rnx fused | 1.39 | 1.67 | 4.53 | 4.46 |
| rnx native off fused | 35.2 | 36.7 | 75.4 | 75.9 |
| rnx element | 61.8 | 62.7 | 133 | 133 |
| rnx crumb128 | 165 | 165 | 445 | 445 |
| rnx crumb1024 | 160 | 160 | 442 | 443 |
| rnx crumb8192 | 159 | 160 | 440 | 440 |
| rnx column | 159 | 160 | 446 | 444 |
| python | 17.3 | 17.5 | 31.4 | 30.5 |
| numpy | 2.02 | 2.64 | 7.6 | 9.38 |
| numexpr | 3.47 | 4.36 | 7.5 | 8.25 |
| pyarrow | 0.821 | 1.55 | 4.23 | 5.17 |
| pandas | 1.47 | 2.19 | 5.52 | 8.93 |
| polars-eager | 0.496 | 1.1 | 2.38 | 3.44 |
| polars-lazy | 0.533 | 0.842 | 1.25 | 1.66 |
| polars-streaming | 0.558 | 0.831 | 1.18 | 1.67 |
| duckdb | 1.55 | 1.73 | 2.42 | 2.46 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows, from the instrumented native-entry witness at `8e5a840c` (see Provenance): `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `4a5bbfea1d237f9d11ebf1957f557fb28383db9b`. The release runner was built on strix with Rust 1.98.1 (`cargo build --release -p rnx`) from `ecafebdac1dc3dabd2a5e33830b13b2cf5318459`, the signed implementation commit that passed the record's complete final; the published commit has the same tree except the implementation plan's Results section, so the runner reports `ecafebda` in its version line. Runner sha256 `2320e26cbd77c084e0aeb59d9ce4b5d693581bd9cd7adf2b8d5534889cd86a6c`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `e24c58a3691f57a79c7b1212159aadf2b927d6ddfa748d2a0c162196f46fb842`, run with the committed run.py, contender.py and vector.c, pass counts seeded from the `dc5b3b7d` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `1677bfa98f1e25bd0ce096ab580611496d5ed17f0eb875393fd18e6882687898`, run with the committed pipeline_run.py, pipeline.py and pipeline.c.
- Native routes: no new witness was run here. ADR 0411's Results report the frozen-source route witness at 65,535, 65,536 and 65,537 elements. The pipeline routes are those witnessed at `8e5a840c`, and every rnx pipeline cell moved by 6.2% or less.
- Raw samples and receipts stay outside git.
