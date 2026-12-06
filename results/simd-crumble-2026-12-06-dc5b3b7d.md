# SIMD crumble · 2026-12-06 · rnx `dc5b3b7d`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Since `e7b03791`

rnx ADR 0410 runs the AXPY writer's native loop as a proven scalar prefix: one bound computed before the loop from both array lengths, the loop limit and the remaining fuel, one shared speculation-safe index per element, and no per-element fuel check; the remaining elements and any fuel stop take the unchanged one-element path. ADR 0409 changed only the test tooling, so this is the first report since `e7b03791` with a different rnx binary. The graphic gains a line with rnx's in-cache gap to scalar C at 1,000,000 elements.

- `axpy` fell at every size, from 1.85 to 1.15 ns per element at 1,000 elements, 2.1 to 1.39 at 65,536, 2.35 to 1.63 at 1,000,000 and 1.89 to 1.1 at 10,000,000 (0.62, 0.66, 0.69 and 0.58 times). Every new round is below every old round at each size. rnx now takes 4.3 times scalar C at 65,536 elements and 4.4 times at 1,000,000 (was 6.5 and 6.3), and 1.4 times at 10,000,000, where rnx is now the fastest Python-stack contender on `axpy`, ahead of polars (1.33), pyarrow (1.39), numpy (1.47) and pandas (2.58).
- In cache, at 1,000,000 elements, rnx takes 2.0 (`sum`) to 7.2 (`count`) times scalar C: `sum` 2.0, `dot` 2.9, `count` 7.2, `filtered` 2.8, `axpy` 4.4, `fused` 6.8, `cumsum` 5.6.
- No other kernel changed route. Three other rnx cells moved by more than 6%, each within the spread of its own rounds: `cumsum` at 65,536 elements 1.81 to 1.56 (new rounds 1.52 to 1.82, split between two levels), and at 10,000,000 elements `sum` 0.879 to 0.73 (old rounds 0.776 to 1.09, new 0.617 to 0.81) and `fused` 1.71 to 2.09 (old rounds 1.64 to 2.30, new 1.82 to 2.28). Every other rnx primitive cell moved by 6.5% or less, and every rnx pipeline cell by 4.3% or less.

## Primitive group · rnx `dc5b3b7d`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo c1b7646ee233b4118efa3a3b3e98f79d08c8e28d; engine 773e467f2ae7fe2d85c1e8c75518b5f4d5c9bbda; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot, repeated until one measured window differs by at least 0.3 s, so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.71 | 1.07 | 1.27 | 1.03 | 1.15 | 2.09 | 1.62 |
| rnx native off | 37 | 48.2 | 35.9 | 55.8 | 61.1 | 64.4 | 47.8 |
| numpy | 0.398 | 0.442 | 0.197 | 2.82 | 0.633 | 0.84 | 2.33 |
| pyarrow | 1.71 | 3.41 | 1.55 | 8.42 | 4.83 | 3.39 | 3.45 |
| pandas | 4.09 | 13.7 | 3.42 | 51.1 | 38.7 | 27.8 | 9.08 |
| polars | 0.156 | 0.563 | 0.104 | 3.09 | 3.34 | 2.12 | 15.1 |
| Python | 2.76 | 17.1 | 1.25 | 10.3 | 19.2 | 18 | 9.95 |
| C scalar | 0.326 | 0.332 | 0.186 | 0.345 | 0.203 | 0.23 | 0.353 |
| C SIMD | 0.0749 | 0.0792 | 0.187 | 0.0761 | 0.0864 | 0.0822 | 0.354 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.705 | 1.06 | 1.27 | 0.982 | 1.39 | 2.27 | 1.56 |
| rnx native off | 36.9 | 48.4 | 35.9 | 56 | 60.9 | 65.4 | 48.3 |
| numpy | 0.119 | 0.101 | 0.0265 | 1.8 | 0.218 | 0.479 | 1.57 |
| pyarrow | 0.196 | 0.366 | 0.0269 | 1.34 | 0.414 | 0.433 | 1.55 |
| pandas | 0.265 | 0.322 | 0.243 | 3.19 | 1.19 | 1.31 | 1.96 |
| polars | 0.0628 | 0.187 | 0.00163 | 0.306 | 0.387 | 0.417 | 2.46 |
| Python | 2.72 | 16.5 | 1.22 | 10.3 | 18.5 | 17.4 | 9.45 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.323 | 0.245 | 0.352 |
| C SIMD | 0.0879 | 0.127 | 0.176 | 0.0882 | 0.18 | 0.199 | 0.353 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.711 | 1.07 | 1.27 | 0.997 | 1.63 | 2.68 | 2.04 |
| rnx native off | 36.9 | 48.7 | 36 | 56.1 | 61 | 65.2 | 49.3 |
| numpy | 0.136 | 0.154 | 0.0236 | 1.81 | 0.455 | 0.667 | 1.56 |
| pyarrow | 0.175 | 0.546 | 0.00444 | 1.27 | 0.747 | 0.868 | 1.5 |
| pandas | 0.25 | 0.18 | 0.271 | 2.64 | 1.08 | 0.89 | 1.98 |
| polars | 0.0944 | 0.406 | 0.000125 | 0.372 | 0.615 | 0.732 | 2.28 |
| Python | 3.35 | 17.6 | 1.22 | 10.6 | 26.4 | 25.4 | 15.8 |
| C scalar | 0.353 | 0.363 | 0.176 | 0.353 | 0.373 | 0.397 | 0.362 |
| C SIMD | 0.101 | 0.192 | 0.176 | 0.109 | 0.241 | 0.324 | 0.363 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.73 | 1.16 | 1.12 | 1.16 | 1.1 | 2.09 | 1.55 |
| rnx native off | 37.2 | 48.7 | 35.8 | 56 | 61.4 | 65.8 | 48.5 |
| numpy | 0.343 | 0.453 | 0.0245 | 2.57 | 1.47 | 1.81 | 2.13 |
| pyarrow | 0.394 | 1.16 | 0.00291 | 1.79 | 1.39 | 1.54 | 1.6 |
| pandas | 0.716 | 0.474 | 0.266 | 4.56 | 2.58 | 2.75 | 3.56 |
| polars | 0.268 | 0.946 | 1.81e-05 | 1.01 | 1.33 | 1.45 | 2.45 |
| Python | 3.77 | 18 | 1.25 | 11.2 | 27.9 | 28.1 | 22.1 |
| C scalar | 0.5 | 0.657 | 0.178 | 0.563 | 0.776 | 0.86 | 0.721 |
| C SIMD | 0.303 | 0.504 | 0.178 | 0.32 | 0.596 | 0.755 | 0.658 |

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
| rnx | 198.4 | 201.8 | 194.9 | 194.8 | 207.8 | 221.2 | 214.9 |
| rnx native off | 223.0 | 243.2 | 218.9 | 242.6 | 289.7 | 294.6 | 275.5 |
| numpy | 49.4 | 48.8 | 49.9 | 51.3 | 50.2 | 50.0 | 51.0 |
| pyarrow | 178.7 | 180.8 | 177.9 | 182.8 | 182.1 | 183.1 | 182.7 |
| pandas | 185.8 | 185.3 | 184.2 | 191.9 | 188.6 | 187.9 | 188.8 |
| polars | 118.7 | 120.1 | 117.9 | 120.1 | 123.1 | 122.9 | 123.0 |
| Python | 98.2 | 112.4 | 95.6 | 105.0 | 129.7 | 123.8 | 114.8 |
| C scalar | 5.8 | 6.1 | 5.5 | 5.7 | 6.4 | 7.3 | 7.3 |
| C SIMD | 5.5 | 5.9 | 5.7 | 5.3 | 5.8 | 7.3 | 7.5 |

## Pipeline group · rnx `dc5b3b7d`
Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo c1b7646ee233b4118efa3a3b3e98f79d08c8e28d; engine 773e467f2ae7fe2d85c1e8c75518b5f4d5c9bbda; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 0.956 | 1.6 | 3.5 | 3.65 |
| C scalar crumb128 | 0.536 | 1.28 | 0.891 | 1.2 |
| C scalar crumb1024 | 0.468 | 0.963 | 0.992 | 1.48 |
| C scalar crumb8192 | 0.484 | 0.945 | 1.14 | 1.66 |
| C scalar column | 0.644 | 1.4 | 1.81 | 2.79 |
| C scalar fused | 0.627 | 1.1 | 2.56 | 2.76 |
| C SIMD element | 0.935 | 1.64 | 3.58 | 3.76 |
| C SIMD crumb128 | 0.572 | 1.32 | 0.91 | 1.16 |
| C SIMD crumb1024 | 0.453 | 0.954 | 0.89 | 1.31 |
| C SIMD crumb8192 | 0.47 | 0.935 | 1 | 1.49 |
| C SIMD column | 0.628 | 1.38 | 1.7 | 2.57 |
| C SIMD fused | 0.615 | 1.03 | 2.48 | 2.62 |
| rnx fused | 1.34 | 1.63 | 4.27 | 4.58 |
| rnx native off fused | 35.6 | 35.4 | 75.6 | 76 |
| rnx element | 61.9 | 61.8 | 132 | 133 |
| rnx crumb128 | 165 | 166 | 445 | 447 |
| rnx crumb1024 | 160 | 160 | 441 | 443 |
| rnx crumb8192 | 159 | 160 | 440 | 441 |
| rnx column | 159 | 161 | 444 | 442 |
| python | 16.2 | 16.1 | 30.1 | 31 |
| numpy | 1.98 | 2.39 | 7.37 | 9.2 |
| numexpr | 3.36 | 4.16 | 7.38 | 8.03 |
| pyarrow | 0.814 | 1.4 | 3.97 | 4.77 |
| pandas | 1.44 | 2.05 | 5.25 | 7.94 |
| polars-eager | 0.554 | 1.04 | 2.21 | 2.92 |
| polars-lazy | 0.482 | 0.775 | 1.19 | 1.45 |
| polars-streaming | 0.52 | 0.774 | 1.19 | 1.42 |
| duckdb | 1.57 | 1.66 | 2.23 | 2.25 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows, from the instrumented native-entry witness at `8e5a840c` (see Provenance): `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `dc5b3b7d67dd2e78c621cbea42beeb8015307e57`. The release runner was built on strix with Rust 1.98.1 (`cargo build --release -p rnx`) from `c1b7646ee233b4118efa3a3b3e98f79d08c8e28d`, the signed implementation commit that passed the record's complete final; the published commit has the same tree except the implementation plan's Results section, so the runner reports `c1b7646e` in its version line. Runner sha256 `22ae0a0c359dd6b3fe14a913d3f07733d8748f4775e4f9b6843aefa908f69876`.
- Primitive group: five rounds with the full-output parity control, receipt RESULT.json sha256 `164989509e729c79475dcb669f580cd1c559144033e31e8185067a525f189f38`, run with the committed run.py, contender.py and vector.c, pass counts seeded from the `e7b03791` receipt (rnx cells sized again for the new revision).
- Pipeline group: five rounds, receipt RESULT.json sha256 `b2fd6eb49e0443ff80c21d539aa78dacd0fb4682da3aad690593ef986e73fd96`, run with the committed pipeline_run.py, pipeline.py and pipeline.c.
- Native routes: no new witness was run here. ADR 0410 changes only the native lowering of the AXPY writer; its Results report the audited listing and the paired timing. The pipeline routes are those witnessed at `8e5a840c`, and every rnx pipeline cell moved by 4.3% or less.
- Raw samples and receipts stay outside git.
