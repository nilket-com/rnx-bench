# SIMD crumble · 2026-12-04 · rnx `a02a15e6`

rnx ADR 0401. A **crumb** is the small batch of rows that moves through an arithmetic pipeline together, sized so live inputs, masks and intermediates stay in cache (MonetDB/X100 used 1,024 rows). The **crumbler** is the part of an engine that drives each primitive over one crumb at a time. A **morsel** is the larger unit of work given to one thread. SIMD is how one primitive processes several lanes of a crumb per instruction. This is a progress table: the same kernels and contenders at each published rnx commit, losing cells included.

## Primitive group · rnx `a02a15e6`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo a02a15e69dbd951f4c271d46926eb18ab40c24af; engine b9f5e04c35ed2d7bae13f67e0e2fa20292de4a28; dirty=false). Python 3.14.4 numpy 2.5.5 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.

### 1,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.717 | 1.07 | 1.27 | 1.03 | 57.5 | 71.3 | 42.8 |
| rnx native off | 36.6 | 48.4 | 35.9 | 55.5 | 53.7 | 67.4 | 41.2 |
| numpy | 0.395 | 0.443 | 0.194 | 2.8 | 0.657 | 1.03 | 2.22 |
| pyarrow | 1.69 | 3.43 | 1.55 | 8.35 | 4.9 | 3.43 | 3.47 |
| pandas | 4.14 | 13.6 | 3.52 | 50.4 | 38.4 | 27.3 | 9.25 |
| polars | 0.161 | 0.565 | 0.102 | 3.09 | 3.51 | 2.18 | 15.1 |
| Python | 2.76 | 17.1 | 1.26 | 10.3 | 19.2 | 18.3 | 10.2 |
| C scalar | 0.326 | 0.333 | 0.178 | 0.343 | 0.203 | 0.228 | 0.354 |
| C SIMD | 0.0752 | 0.0773 | 0.178 | 0.0755 | 0.0868 | 0.0823 | 0.353 |

### 65,536 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.704 | 1.06 | 1.27 | 0.98 | 57.7 | 69.9 | 43.4 |
| rnx native off | 36.9 | 48.7 | 35.9 | 55.7 | 54.4 | 67.7 | 41.2 |
| numpy | 0.119 | 0.102 | 0.0263 | 1.81 | 0.22 | 0.475 | 1.55 |
| pyarrow | 0.143 | 0.398 | 0.00276 | 1.35 | 0.412 | 0.429 | 1.52 |
| pandas | 0.266 | 0.286 | 0.172 | 3.23 | 1.19 | 1.29 | 1.97 |
| polars | 0.0436 | 0.187 | 0.00167 | 0.304 | 0.381 | 0.4 | 2.44 |
| Python | 2.74 | 16.5 | 1.22 | 10.2 | 18.3 | 17.5 | 9.3 |
| C scalar | 0.352 | 0.352 | 0.176 | 0.352 | 0.322 | 0.24 | 0.352 |
| C SIMD | 0.0879 | 0.128 | 0.176 | 0.0882 | 0.181 | 0.197 | 0.353 |

### 1,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 0.713 | 1.09 | 1.28 | 1 | 57.6 | 70 | 43 |
| rnx native off | 37.1 | 48.7 | 36.2 | 56.1 | 54.5 | 69.2 | 41.3 |
| numpy | 0.137 | 0.154 | 0.0236 | 1.84 | 0.49 | 0.749 | 1.54 |
| pyarrow | 0.172 | 0.479 | 0.0833 | 1.24 | 0.709 | 0.809 | 1.51 |
| pandas | 0.282 | 0.18 | 0.14 | 2.66 | 1.05 | 0.927 | 3.07 |
| polars | 0.0879 | 0.402 | 0.000559 | 0.369 | 0.63 | 0.712 | 2.28 |
| Python | 3.34 | 17.5 | 1.22 | 10.6 | 26.5 | 25.7 | 16 |
| C scalar | 0.353 | 0.361 | 0.176 | 0.353 | 0.374 | 0.393 | 0.363 |
| C SIMD | 0.102 | 0.197 | 0.176 | 0.108 | 0.242 | 0.324 | 0.361 |

### 10,000,000 elements

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 1.05 | 1.17 | 1.19 | 0.806 | 56.2 | 71 | 42.6 |
| rnx native off | 37.9 | 48.5 | 35.4 | 56.6 | 54.9 | 67.8 | 41.7 |
| numpy | 0.344 | 0.458 | 0.0245 | 2.63 | 1.48 | 1.74 | 2.09 |
| pyarrow | 0.392 | 1.16 | 0.00374 | 1.78 | 1.4 | 1.54 | 1.62 |
| pandas | 0.711 | 0.47 | 0.246 | 4.33 | 2.28 | 2.51 | 3.46 |
| polars | 0.273 | 0.998 | 0.00042 | 1 | 1.32 | 1.47 | 2.4 |
| Python | 3.24 | 16.6 | 1.25 | 11.3 | 27.9 | 26 | 18 |
| C scalar | 0.539 | 0.658 | 0.178 | 0.562 | 0.777 | 0.797 | 0.724 |
| C SIMD | 0.306 | 0.503 | 0.178 | 0.322 | 0.599 | 0.759 | 0.72 |

### Notes

- The timed array-writing kernels are observed through their checksums: `axpy` by the final sum of `y`, `fused` by one changing lane per pass, `cumsum` by its last lane per pass. Timed C also adds a full-array memory barrier per pass. Only a separate untimed control compares the complete final output arrays with scalar C (54 contender, kernel and length cells, all equal).
- `C SIMD` is the SIMD-enabled build (`-O3 -march=native -ffast-math`); its per-kernel instruction choice is not verified.
- `fused` is a multiply followed by an add. The SIMD-enabled C build may contract it to a fused multiply-add; the exact inputs make the two indistinguishable here.
- Polars has the sub-picosecond Boolean `count` cells. Polars and pyarrow both reuse one input Series or Array across passes, so their counts may come from a cached or bitmap count rather than a fresh scan of each value.

### Time to first result, 1,000,000 elements, one pass

Milliseconds from process start to exit, imports and input construction included.

| Contender | sum | dot | count | filtered | axpy | fused | cumsum |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 205.6 | 211.9 | 202.5 | 206.1 | 266.3 | 292.2 | 260.0 |
| rnx native off | 221.9 | 238.5 | 216.9 | 239.9 | 273.4 | 290.5 | 259.3 |
| numpy | 49.1 | 49.3 | 49.0 | 51.3 | 49.6 | 49.7 | 51.0 |
| pyarrow | 176.6 | 178.5 | 176.5 | 180.4 | 180.9 | 181.5 | 180.0 |
| pandas | 183.6 | 183.0 | 183.7 | 189.6 | 186.5 | 185.7 | 187.7 |
| polars | 117.9 | 120.3 | 117.4 | 119.9 | 122.9 | 122.2 | 122.8 |
| Python | 97.7 | 112.2 | 95.2 | 104.4 | 129.1 | 124.5 | 115.5 |
| C scalar | 5.7 | 5.9 | 5.7 | 5.9 | 6.6 | 7.3 | 7.2 |
| C SIMD | 5.4 | 5.9 | 5.6 | 5.5 | 6.1 | 7.2 | 7.5 |

## Pipeline group · rnx `a02a15e6`

Host strix, CPU 4, every process pinned to that one CPU with library threads at 1. rune 0.15.0 (monorepo a02a15e69dbd951f4c271d46926eb18ab40c24af; engine b9f5e04c35ed2d7bae13f67e0e2fa20292de4a28; dirty=false). Python 3.14.4 numpy 2.5.5 numexpr 2.14.2 pyarrow 26.0.1 pandas 3.1.2 polars 2.2.0 duckdb 2.0.1. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round. Every count and total equals scalar C's fused loop.

Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.

| Contender | 1,000,000 rows, about 5% selected | 10,000,000 rows, about 5% selected | 1,000,000 rows, about 50% selected | 10,000,000 rows, about 50% selected |
|---|---:|---:|---:|---:|
| C scalar element | 1.02 | 1.79 | 3.6 | 3.79 |
| C scalar crumb128 | 0.566 | 1.36 | 0.931 | 1.62 |
| C scalar crumb1024 | 0.472 | 1.05 | 1.05 | 1.62 |
| C scalar crumb8192 | 0.493 | 1.01 | 1.22 | 1.78 |
| C scalar column | 0.672 | 1.46 | 2.03 | 3.1 |
| C scalar fused | 0.667 | 1.18 | 2.62 | 2.8 |
| C SIMD element | 0.996 | 1.7 | 3.68 | 3.82 |
| C SIMD crumb128 | 0.593 | 1.41 | 1.05 | 1.62 |
| C SIMD crumb1024 | 0.459 | 1.03 | 0.93 | 1.52 |
| C SIMD crumb8192 | 0.497 | 0.992 | 1.1 | 1.65 |
| C SIMD column | 0.637 | 1.45 | 1.89 | 2.72 |
| C SIMD fused | 0.671 | 1.17 | 2.56 | 2.71 |
| rnx fused | 35.1 | 35.6 | 76.3 | 76.5 |
| rnx native off fused | 35.3 | 34.6 | 75.8 | 75.8 |
| rnx element | 62.1 | 62.7 | 132 | 133 |
| rnx crumb128 | 164 | 165 | 440 | 441 |
| rnx crumb1024 | 156 | 159 | 438 | 437 |
| rnx crumb8192 | 158 | 158 | 436 | 438 |
| rnx column | 157 | 159 | 440 | 439 |
| python | 17.3 | 17.4 | 31.4 | 31.7 |
| numpy | 2.02 | 2.62 | 7.64 | 9.61 |
| numexpr | 3.56 | 4.33 | 7.43 | 8.21 |
| pyarrow | 0.807 | 1.56 | 4.16 | 4.98 |
| pandas | 1.43 | 2.13 | 5.48 | 9.11 |
| polars-eager | 0.513 | 1.11 | 2.4 | 3.57 |
| polars-lazy | 0.519 | 0.837 | 1.17 | 1.67 |
| polars-streaming | 0.593 | 0.832 | 1.22 | 1.65 |
| duckdb | 1.66 | 1.78 | 2.43 | 2.47 |
| rnx Column (Polars adapter) | unavailable | unavailable | unavailable | unavailable |

rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.

Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` and `rnx element` compile to the execution core, but their loops run interpreted because they read a third packed array, beyond the two the native region admits; `rnx native off fused` is the same source with native code disabled; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.

C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): crumb128 at 1,000,000 rows 3,584 bytes, crumb128 at 10,000,000 rows 3,584 bytes, crumb1024 at 1,000,000 rows 28,672 bytes, crumb1024 at 10,000,000 rows 28,672 bytes, crumb8192 at 1,000,000 rows 229,376 bytes, crumb8192 at 10,000,000 rows 229,376 bytes, column at 1,000,000 rows 28,000,000 bytes, column at 10,000,000 rows 280,000,000 bytes

## Provenance

- rnx: published `a02a15e69dbd951f4c271d46926eb18ab40c24af`, release runner built on strix with Rust 1.98.1 (`cargo build --locked --release --bin rnx`), sha256 `e5dca8dfe8185163fd12b2be86242e257525915585a244fc818d76746adbad17`.
- Primitive group: five rounds, receipt RESULT.json sha256 `79fb000be78180e103924e1d63fad83805ee23d4350865bec9977804faf1d772`, run with run.py `5c4f8f09`, contender.py `6d15e280`, vector.c `e1211c7f`, requirements.txt `25cdd734`, README.md `b807e2c0`. That run.py keyed samples by pass count; the smallest k at 1M was 3 and every key holds five samples, so no throughput and first-result samples mixed. The committed run.py stores samples by round and purpose and adds the full-output parity control.
- Full-output parity: the complete final arrays of `axpy`, `fused` and `cumsum` at 1,000 and 4,099 elements after three passes equal scalar C for all nine contenders (54 cells), receipt sha256 `b1724d412c88299aa9551828b034ff275e349d132e4204fe90597c0f6c6f5543`, run with run.py `b79e49cc`, contender.py `ed8b7fcd` and vector.c `e3151819`; the committed contender.py and vector.c are those files, and the committed run.py `fe03fce8` differs from `b79e49cc` only in report wording. An earlier run of the same control with run.py `9a8c7b74` also found 54 equal cells (sha256 `294b9832`); its receipt was deleted in host cleanup before it was archived, so this report cites the rerun.
- Pipeline group: five rounds, receipt RESULT.json sha256 `53247e2b5bd6aefc3d2dd7222a4430d2d376b04f1429e5ffc0574dfabcda6868`, run with pipeline_run.py `46cc0793`, pipeline.py `1275ac08`, pipeline.c `3c85995c`; numexpr 2.14.2 and DuckDB 2.0.1 added to the pinned stack. The committed pipeline_run.py `4cfdb0e5` differs only in report wording and an unused adapter path removed.
- Native routes: instrumented native-entry witnesses outside the timed runs, on `a02a15e6`. Primitive group: `sum`, `dot`, `count` and `filtered` enter native code; the update loops of `axpy`, `fused` and `cumsum` run interpreted. Pipeline group: as stated under the table.
- Raw samples and receipts stay outside git.
