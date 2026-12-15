# rnx and DuckDB on Optiplex · 2026-12-15

Published rnx `972ed017` and DuckDB 2.0.1. Median ns per row over three paired rounds. Lower is faster. A dash flags a nonpositive slope in at least one round. These are descriptive measurements.

## What the comparison shows

At 100M rows with CPUs 0–15 available, the rnx iterator took **0.233 ns per row** to compute and sum `a×b + 0.5×a − b`. DuckDB took **0.300** and C OpenMP took **0.2375**. The existing rnx loop followed by a sum took **3.195**. The separate rnx trace shows why these paths differ. The iterator used eight workers and reduced the expression directly. The loop used one writer to build an intermediate array, then eight workers to sum it.

DuckDB had the lower median for materializing the same expression at that size and mask, **0.7178 vs 0.9431 ns per row**. The ranges overlapped. DuckDB varied from 0.548 to 1.872 ns per row, while rnx varied from 0.936 to 0.945. The outputs differ in representation. DuckDB writes a table and rnx returns an array. For the separate filtered sum and AXPY kernels, DuckDB also had lower medians at both sizes with CPUs 0–15 available. The rnx trace showed one worker for each of those loops.

Across 20 sum comparisons, the iterator had a lower median than DuckDB in 19. In 17, even its slowest round was faster than DuckDB’s fastest. For collect, the corresponding counts were 15 and 14 out of 20. Treat these as observations on this run. The harness measures DuckDB query time and estimates the other implementations’ per-pass cost from whole processes. The “rnx today” and “rnx iterator” labels describe two programs on the **same binary**. At the Horner and limits rungs the existing loop never reached a tiled writer in the trace. All 40 iterator cases reached the generated two-lane path.

**Variation matters.** Four of 328 cases have a dash. Among the other 324, the slowest round was more than twice the fastest in 66 cases. We kept every round and made no replacements. The dot example below shows why small rankings and even some large differences need care.

### Why the 100M dot numbers differ from ADR 0448

On CPU 4 the direct `x.dot(y)` ladder median was **0.5265 ns per row**, close to the [ADR 0448 result](https://github.com/nilket-com/rnx/blob/972ed0177385d40e234610631b9fdfead52810e0/plans/impl/0448_exact_length_array_iterators_fuse_f64_map_chains_into_one_pass.md#results) of **0.517**. Its sizing pair gave **1.795**. The iterator median here was **1.778** against **0.519** in that record. The separate direct dot kernel also spanned both speed ranges.

| CPU 4, 100M rows | Passes | Round 1 | Round 2 | Round 3 |
|---|---|---:|---:|---:|
| Direct dot, ladder | 1 and 4 | 0.5265 | 0.5177 | 1.488 |
| Iterator dot, ladder | 1 and 4 | 0.5317 | 1.782 | 1.778 |
| Direct dot, kernel | 3 and 12 | 1.786 | 0.5167 | 4.069 |

The iterator’s one-pass process took 520 ms in the first round and about 2,629 ms in each later round. Four passes took 680 ms and then about 3,163 ms. The fitted fixed cost, calculated as `(4 × short − long) / 3`, rose from 467 ms to about 2,451 ms. For the last direct kernel pair the estimate was **−607 ms**, impossible for a real setup cost. That pair shows how unequal process conditions can distort the subtraction even when the resulting slope is positive.

The [ADR 0448 method](../scripts/iter_0448/METHOD.md) filled constant arrays with 2 and 3 and used 6 and 24 passes, three processes per point and 24 rounds. Here a loop fills varying inputs and each round uses one process per point. The shorter pairs are more sensitive to setup variation. Yet identical inputs produced both speed ranges, and a separate untimed two-pass check after the session confirmed the same direct or iterator reduction path with one participant for constant and varying inputs. With CPUs 0–15 available, the two ladder medians were 0.2345 and 0.2340, close to 0.235 for both in ADR 0448.

**Host-wide slow periods explain the gap between the iterator rounds.** After the run we flagged each process whose measured time exceeded 1.5× the fastest of its three repeats for the same implementation, expression, terminal, size, CPU mask and pass count. We used the `ns` field in `samples.jsonl` to flag slow processes. It records the sum of CLI `.timer` query times for DuckDB and whole-process time for the other six implementations. The 166 flagged processes out of 1,968 formed 23 uninterrupted groups of 1–15 processes. Summing the `elapsed` field (whole-process time for all seven implementations) gives 11–54 seconds per group and 917 of 6,882 seconds overall (13.3%). The flagged processes spanned all seven implementations and took 1.7–6.3× as long as their fastest repeats. DuckDB queries themselves slowed, and the one-pass, 10M-row rnx Horner loop and sum on CPU 4 took 12.92 seconds versus 2.05 at its fastest.

For the 100M iterator dot on CPU 4, both the short and long processes fell inside slow periods in rounds 2 and 3. Neither did in round 1. The direct dot kernel’s first pair also fell inside one. In its third pair, the 12-pass process ended a slow period and the three-pass process ran outside it, explaining the negative fitted cost. The direct ladder’s 964 ms four-pass process immediately followed another slow period. We retained every sample. Thermal throttling is consistent with this pattern, but the counters read after the run were cumulative since boot. We lack per-process counter changes to verify it. These rounds cannot establish an iterator regression.

## Fusion ladder

![Fusion ladder, 1 CPU](optiplex-fusion-1-2026-12-15-972ed017.png)

![Fusion ladder, 16 CPUs](optiplex-fusion-16-2026-12-15-972ed017.png)

### 10M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.5101 | 0.4983 | 1.303 | 1.561 | 1.026 | 0.7084 | 0.527 |
| compound (4) | sum | 0.5563 | 3.351 | 1.8 | 3.851 | 1.824 | 1.621 | 0.5496 |
| four (8) | sum | 0.5904 | 3.885 | 2.405 | 4.514 | 2.951 | 2.187 | 0.6099 |
| horner (16) | sum | 0.7563 | 202 | 3.407 | 8.449 | 4.811 | 4.783 | 0.5382 |
| limits (32) | sum | 1.72 | 318.1 | 6.244 | 13.67 | 8.942 | 7.356 | 0.9586 |
| dot (1) | collect | 1.208 | 2.84 | 6.467 | 1.197 | 1.327 | 0.8098 | 2.058 |
| compound (4) | collect | 1.266 | 15.35 | 6.9 | 3.512 | 2.095 | 1.751 | 2.162 |
| four (8) | collect | 1.3 | 3.56 | 7.383 | 4.182 | 3.216 | 2.609 | 2.17 |
| horner (16) | collect | 1.314 | 215 | 8.55 | 8.236 | 5.046 | 5.204 | 2.146 |
| limits (32) | collect | 2.244 | 316.9 | 11.5 | 13.41 | 9.173 | 7.821 | 2.558 |

### 10M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.2115 | 0.2123 | 0.3 | 1.565 | 1.018 | 0.313 | 0.2076 |
| compound (4) | sum | 0.2121 | 3.292 | 0.3659 | 3.878 | 1.759 | 0.8078 | 0.2086 |
| four (8) | sum | 0.2106 | 3.89 | 0.4026 | 4.518 | 2.952 | 0.6313 | 0.2144 |
| horner (16) | sum | 0.1185 | 201.5 | 0.5049 | 8.507 | 4.804 | 2.235 | 0.09747 |
| limits (32) | sum | 0.2411 | 317.6 | 1.2 | 13.58 | 8.889 | 1.466 | 0.1239 |
| dot (1) | collect | 1.857 | 2.856 | 0.7 | 1.231 | 1.179 | 0.3834 | 0.6153 |
| compound (4) | collect | 0.9503 | 3.047 | 0.7794 | 3.466 | 1.17 | 0.9419 | 0.6474 |
| four (8) | collect | 0.954 | 3.575 | 0.8088 | 4.19 | 1.095 | 0.7026 | 0.7005 |
| horner (16) | collect | 0.6438 | — | 0.9039 | 8.206 | 0.9676 | 2.213 | 0.5072 |
| limits (32) | collect | 0.6085 | 316.9 | 1.537 | 13.29 | 1.356 | 1.565 | 0.5094 |

### 100M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 1.778 | 0.5265 | 1.303 | 1.587 | 1.03 | 0.7138 | 0.5143 |
| compound (4) | sum | 0.5728 | 3.403 | 1.76 | — | 1.833 | 1.593 | 0.5491 |
| four (8) | sum | 0.6002 | 3.939 | 2.337 | 4.803 | 2.964 | 2.122 | 0.5956 |
| horner (16) | sum | 0.754 | 201.8 | 3.35 | 9.058 | 4.805 | 4.775 | 0.5386 |
| limits (32) | sum | 1.722 | 317.1 | 6.317 | 14.89 | 8.904 | 7.303 | 0.9716 |
| dot (1) | collect | 1.202 | 2.907 | 6.653 | 1.228 | 1.341 | 1.229 | 2.084 |
| compound (4) | collect | 1.261 | 3.105 | 7.007 | 3.457 | 2.073 | 2.322 | 2.125 |
| four (8) | collect | 1.289 | 3.614 | 7.587 | — | 3.199 | 3.053 | 2.181 |
| horner (16) | collect | 1.328 | 201.4 | 8.663 | 8.684 | 5.08 | 5.438 | 2.134 |
| limits (32) | collect | 2.243 | 316.7 | 11.33 | 14.58 | 9.183 | 8.191 | 2.538 |

### 100M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.234 | 0.2345 | 0.27 | 1.591 | 1.028 | 0.338 | 0.2371 |
| compound (4) | sum | 0.233 | 3.195 | 0.3 | 3.818 | 9.106 | 0.8046 | 0.2375 |
| four (8) | sum | 0.232 | 18.65 | 0.3487 | 4.788 | 2.958 | 0.5945 | 0.2417 |
| horner (16) | sum | 0.1153 | 202.1 | 2.111 | 9.007 | 4.815 | 2.576 | 0.1217 |
| limits (32) | sum | 0.232 | 317.2 | 4.49 | 15.01 | 8.909 | — | 0.1324 |
| dot (1) | collect | 0.9572 | 2.906 | 2.232 | 1.233 | 0.5002 | 0.3746 | 0.5495 |
| compound (4) | collect | 0.9431 | 3.104 | 0.7178 | 3.467 | 0.5173 | 0.8673 | 0.6121 |
| four (8) | collect | 0.9532 | 3.626 | 0.76 | 4.441 | 0.548 | 0.6604 | 0.5902 |
| horner (16) | collect | 0.6342 | 243 | 2.65 | 8.646 | 0.6728 | 2.486 | 0.4397 |
| limits (32) | collect | 0.5955 | 317 | 6.693 | 14.64 | 1.172 | 1.789 | 0.4483 |

## Six kernels and startup

![Kernel and startup results](optiplex-duckdb-2026-12-15-972ed017.png)

| Kernel | Rows | CPUs | rnx | DuckDB |
|---|---|---|---|---|
| sum | 10000000 | 1 | 0.3035 | 0.703 |
| dot | 10000000 | 1 | 0.5016 | 1.303 |
| filtered | 10000000 | 1 | 0.7285 | 1.321 |
| axpy | 10000000 | 1 | 2.198 | 6.611 |
| fused | 10000000 | 1 | 0.8202 | 6.389 |
| cumsum | 10000000 | 1 | 0.6659 | 155.4 |
| sum | 10000000 | 16 | 0.09679 | 0.1018 |
| dot | 10000000 | 16 | 0.2121 | 0.3 |
| filtered | 10000000 | 16 | 0.7287 | 0.1996 |
| axpy | 10000000 | 16 | 2.191 | 0.7 |
| fused | 10000000 | 16 | 0.3349 | 0.7016 |
| cumsum | 10000000 | 16 | 0.6721 | 98.7 |
| sum | 100000000 | 1 | 0.3277 | 0.7067 |
| dot | 100000000 | 1 | 1.786 | 1.305 |
| filtered | 100000000 | 1 | 0.7373 | 1.325 |
| axpy | 100000000 | 1 | 2.219 | 6.817 |
| fused | 100000000 | 1 | 0.8394 | 6.633 |
| cumsum | 100000000 | 1 | 0.6841 | 173.3 |
| sum | 100000000 | 16 | 0.1166 | 0.13 |
| dot | 100000000 | 16 | 0.2335 | 0.2711 |
| filtered | 100000000 | 16 | 0.7351 | 0.161 |
| axpy | 100000000 | 16 | 2.235 | 0.6811 |
| fused | 100000000 | 16 | 0.3524 | 2.7 |
| cumsum | 100000000 | 16 | 0.6784 | 131.2 |

Cold process with warm filesystem cache, CPU 4. Both print 42, rnx from source and DuckDB from SQL. Milliseconds from launch through exit.

| Process | Median ms | All 21 samples in pair order |
|---|---|---|
| rnx today | 6.058 | 6.266, 6.137, 5.957, 6.259, 5.998, 6.546, 5.573, 6.018, 7.043, 6.477, 5.656, 6.026, 6.127, 5.988, 5.846, 6.559, 6.200, 5.382, 5.853, 6.058, 6.339 |
| DuckDB | 23.093 | 23.410, 24.030, 22.541, 23.099, 23.377, 22.231, 22.614, 23.093, 23.620, 22.915, 23.196, 23.052, 22.926, 23.379, 22.614, 23.092, 23.368, 22.674, 22.413, 23.193, 23.359 |

## Method

Host optiplex, 12th Gen Intel(R) Core(TM) i7-12700K, 7.0.0-48-generic. CPU 4 or logical CPUs 0–15. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0. Python, NumPy, NumExpr and Polars versions in that order: 3.12.13 2.5.5 2.14.2 2.2.0. Julia was unavailable.

The five rungs have 1, 4, 8, 16 and 32 arithmetic operations in source, before any optimization. They are a×b, a×b + 0.5×a − b, four maps (a×b+a, v×0.5+1, v×0.75−0.25, v×0.5+2), Horner with coefficients 1 through 9 in descending degree, and four maps adding, subtracting, adding and subtracting eight captures in sequence (0.75, 1.5, 2 through 7). The last returns its input exactly. Inputs a and b are (37i mod 8)×0.5−2 and (11i mod 32)×0.5−8. The six kernels use (37i mod 64)×0.25−8 for a and the same b.

rnx iterator runs a generated F64X2 terminal. The current form uses dot directly for the first sum, otherwise a single while writer into a newly filled array and, for sums, a subsequent array reduction. The six kernels use the sum and dot methods, positive-only filtered sum and cumulative sum loops, independent AXPY into z = b + 0.5×a (no carried mutation), and fused z = a×b+a. Kernel destination buffers are reused by rnx. DuckDB filters with WHERE and uses a Window over ORDER BY i for the cumulative sum. Ordering is included in the query time.

The CLI builds an in-memory table from range before timing. Compression is forced off and every physical input and output segment checked. Real compressible inputs could benefit from DuckDB compression. Every write uses CREATE OR REPLACE TABLE AS SELECT, materializing DuckDB storage. rnx collect allocates an Array. DuckDB time is the sum of CLI .timer real seconds (millisecond resolution), excluding setup, storage checks and checksum queries. Other lanes use process wall time including input construction. Each round pairs fresh k and 4k processes, with pass counts sized once and frozen before measurement. Dividing the difference by 3kn removes constant overhead, though variation in load and startup remains. Timings use three shuffled rounds with seed 448. See all slopes below.

The unmodified rnx runner requests native code. A separate witness checks the generated route and counts workers doing jobs on one pass at each size and mask. The rnx limit is eight. DuckDB settings, Polars pool and NumExpr pool were checked at 1 or 16, which need not mean every worker did work. NumExpr reductions may be serial. NumPy evaluates the dot reduction as `(a*b).sum()` using single-threaded operations. No BLAS `np.dot` call is made. C OpenMP uses static scheduling, 1 or 16 team members, eight explicit reduction lanes and a compiler memory barrier per pass. C collect allocates and frees the destination each pass with plain malloc and free, so the slope includes any first-touch costs. GCC uses -O3 -march=native -ffp-contract=off without fast-math. Disassembly shows 256-bit packed FP instructions on this AVX2 machine.

A rational oracle checks reductions and writer samples exactly for rnx and the other non-SQL lanes. Each pass contributes a rotating output element or the last prefix to the writer checksum. DuckDB checks each reduction or the output row count and sum, with absolute tolerance 1e-9 plus 1e-12 times the absolute reference for totals. Separate 67-row checks compare every output element exactly. The dyadic inputs keep the reductions exact regardless of order. DuckDB does not promise a fixed sum order. The rnx chunk tree preserves its order across both masks. These inputs do not measure rounding sensitivity.

### Limits expression checks

The 67-row controls use DuckDB EXPLAIN, the Polars optimized plan and NumExpr disassembly. Counts describe the displayed expression before execution. Fewer operations can reflect a lane's own optimizations.

| Lane | Terminal | CPUs | Adds | Subtracts |
|---|---|---|---|---|
| DuckDB | sum | 1 | 16 | 16 |
| NumExpr | sum | 1 | 16 | 16 |
| Polars | sum | 1 | 16 | 16 |
| DuckDB | collect | 1 | 16 | 16 |
| NumExpr | collect | 1 | 16 | 16 |
| Polars | collect | 1 | 16 | 16 |
| DuckDB | sum | 16 | 16 | 16 |
| NumExpr | sum | 16 | 16 | 16 |
| Polars | sum | 16 | 16 | 16 |
| DuckDB | collect | 16 | 16 | 16 |
| NumExpr | collect | 16 | 16 | 16 |
| Polars | collect | 16 | 16 | 16 |

## Reproduction

[Harness and replay instructions](../scripts/duckdb_showdown/README.md)

Runner 972ed0177385d40e234610631b9fdfead52810e0, SHA-256 4eb92816e7fd78e9797f9ff6b7be0278b1bd26e96d613cbf5771beb0845dcf02. DuckDB v2.0.1 (Cyanoptera) 8d78114e90, SHA-256 47d96c334a04beb3b6b9d6571eb49b97af9f6ab2d4f96d4d8eb9a3f406962117. Freeze de783c9aeedc7c5c8387cf65390c4ddc79c02d66c55bc2e28fbb240f39d19186.

Build, controls and sizing used `40513bc`. The projection with the margin exceeded the initial two-hour budget. Before the schedule was frozen, [the budget amendment](../scripts/duckdb_showdown/README.md) at `7d8a9bae` raised the cap to 9,900 seconds. The only executable change was the budget constant. All 328 cases, pass counts and the proposed order stayed unchanged. Sizing took 2,031.26 seconds and measurement took 6,883.77 seconds. No pilot contributed to a displayed median.

The freeze binds the amended version manifest, which records the original suite and receipt hashes. The SHA-256 of `suite.py` changed from `85215d23855316e200d96d87fa2e00e25e9bb4cbc6cd267feeeaa583099ed8a8` to `19951cc749374f9fc44b9d85352ff409848417ef922483e992f07a38fd38de9a`. The raw run receipt SHA-256 is `f4d58807eb1ca59345163c9bac8a942287b190294429a8ea03c11c5a682b468c`. The replay scripts generate the graphics, tables and method. The interpretation and the post-run dot check were added separately.

## All slopes and witness routes

Each rnx stage shows the number of active participants in the untimed witness. A missing tiled writer means writer admission was not observed. Rounds are in ns per row.

| Lane | Expression | Terminal | Rows | CPUs | k | Round 1 | Round 2 | Round 3 | Route |
|---|---|---|---|---|---|---|---|---|---|
| rnx iterator | dot | sum | 10000000 | 1 | 8 | 0.510104 | 0.51035 | 0.501403 | F64X2 (1) |
| rnx today | dot | sum | 10000000 | 1 | 30 | 0.500929 | 0.496803 | 0.498271 | reduce (1) |
| DuckDB | dot | sum | 10000000 | 1 | 12 | 1.30278 | 1.30556 | 1.30278 |  |
| NumPy | dot | sum | 10000000 | 1 | 10 | 1.56061 | 1.58304 | 1.54256 |  |
| NumExpr | dot | sum | 10000000 | 1 | 16 | 1.02567 | 1.02442 | 1.02886 |  |
| Polars | dot | sum | 10000000 | 1 | 20 | 0.727653 | 0.708444 | 0.706762 |  |
| C OpenMP | dot | sum | 10000000 | 1 | 29 | 0.527018 | 0.527389 | 0.523158 |  |
| rnx iterator | dot | collect | 10000000 | 1 | 13 | 1.2076 | 1.20494 | 1.20772 | F64X2 (1) |
| rnx today | dot | collect | 10000000 | 1 | 6 | 2.84025 | 2.86223 | 2.835 | staged writer (1) |
| DuckDB | dot | collect | 10000000 | 1 | 3 | 6.46667 | 6.44444 | 6.6 |  |
| NumPy | dot | collect | 10000000 | 1 | 14 | 1.17326 | 1.19652 | 1.22748 |  |
| NumExpr | dot | collect | 10000000 | 1 | 12 | 1.29809 | 1.35023 | 1.32706 |  |
| Polars | dot | collect | 10000000 | 1 | 17 | 0.778697 | 3.17568 | 0.809824 |  |
| C OpenMP | dot | collect | 10000000 | 1 | 8 | 2.0585 | 2.04771 | 2.1087 |  |
| rnx iterator | compound | sum | 10000000 | 1 | 26 | 0.557787 | 0.554813 | 0.556335 | F64X2 (1) |
| rnx today | compound | sum | 10000000 | 1 | 5 | 3.35093 | 3.35343 | 3.3405 | staged writer (1) → reduce (1) |
| DuckDB | compound | sum | 10000000 | 1 | 9 | 1.8 | 1.8 | 1.8 |  |
| NumPy | compound | sum | 10000000 | 1 | 4 | 3.83041 | 3.88887 | 3.8507 |  |
| NumExpr | compound | sum | 10000000 | 1 | 9 | 1.82384 | 1.8233 | 9.19035 |  |
| Polars | compound | sum | 10000000 | 1 | 10 | 1.62966 | 1.61981 | 1.62121 |  |
| C OpenMP | compound | sum | 10000000 | 1 | 33 | 0.557999 | 0.514584 | 0.549629 |  |
| rnx iterator | compound | collect | 10000000 | 1 | 12 | 1.26454 | 5.40509 | 1.26593 | F64X2 (1) |
| rnx today | compound | collect | 10000000 | 1 | 5 | 15.3533 | 15.3585 | 3.05135 | staged writer (1) |
| DuckDB | compound | collect | 10000000 | 1 | 3 | 6.75556 | 38.1889 | 6.9 |  |
| NumPy | compound | collect | 10000000 | 1 | 5 | 3.5238 | 3.48174 | 3.51172 |  |
| NumExpr | compound | collect | 10000000 | 1 | 8 | 2.098 | 1.94291 | 2.09525 |  |
| Polars | compound | collect | 10000000 | 1 | 9 | 1.7141 | 1.75087 | 1.7647 |  |
| C OpenMP | compound | collect | 10000000 | 1 | 8 | 9.61327 | 2.1444 | 2.16198 |  |
| rnx iterator | four | sum | 10000000 | 1 | 25 | 2.27626 | 0.582352 | 0.590444 | F64X2 (1) |
| rnx today | four | sum | 10000000 | 1 | 4 | 3.87984 | 3.89171 | 3.88486 | staged writer (1) → reduce (1) |
| DuckDB | four | sum | 10000000 | 1 | 7 | 2.4 | 3.05238 | 2.40476 |  |
| NumPy | four | sum | 10000000 | 1 | 4 | 4.47188 | 4.51386 | 4.52812 |  |
| NumExpr | four | sum | 10000000 | 1 | 6 | 2.94746 | 2.95476 | 2.95082 |  |
| Polars | four | sum | 10000000 | 1 | 7 | 2.22727 | 2.1357 | 2.18651 |  |
| C OpenMP | four | sum | 10000000 | 1 | 21 | 0.568632 | 0.609939 | 1.87705 |  |
| rnx iterator | four | collect | 10000000 | 1 | 12 | 1.29987 | 4.44626 | 1.2999 | F64X2 (1) |
| rnx today | four | collect | 10000000 | 1 | 5 | 3.56016 | 3.57945 | 3.55583 | staged writer (1) |
| DuckDB | four | collect | 10000000 | 1 | 2 | 7.38333 | 7.36667 | 7.43333 |  |
| NumPy | four | collect | 10000000 | 1 | 4 | 4.12602 | 4.21839 | 4.18181 |  |
| NumExpr | four | collect | 10000000 | 1 | 5 | 3.19932 | 15.7515 | 3.21577 |  |
| Polars | four | collect | 10000000 | 1 | 6 | 2.57136 | 2.60856 | 2.8366 |  |
| C OpenMP | four | collect | 10000000 | 1 | 7 | 2.21016 | 2.1698 | 2.14579 |  |
| rnx iterator | horner | sum | 10000000 | 1 | 20 | 0.756264 | 0.759424 | 0.755131 | F64X2 (1) |
| rnx today | horner | sum | 10000000 | 1 | 1 | 513.765 | 201.653 | 201.988 | no tiled writer (1) → reduce (1) |
| DuckDB | horner | sum | 10000000 | 1 | 5 | 3.52 | 3.39333 | 3.40667 |  |
| NumPy | horner | sum | 10000000 | 1 | 2 | 8.44851 | 8.47032 | 8.42111 |  |
| NumExpr | horner | sum | 10000000 | 1 | 4 | 4.81137 | 4.77681 | 4.82596 |  |
| Polars | horner | sum | 10000000 | 1 | 4 | 4.78343 | 4.81992 | 4.62953 |  |
| C OpenMP | horner | sum | 10000000 | 1 | 34 | 0.538183 | 0.543726 | 0.526027 |  |
| rnx iterator | horner | collect | 10000000 | 1 | 12 | 1.3151 | 1.31353 | 1.31324 | F64X2 (1) |
| rnx today | horner | collect | 10000000 | 1 | 1 | 201.211 | 214.962 | 941.28 | no tiled writer (1) |
| DuckDB | horner | collect | 10000000 | 1 | 2 | 8.55 | 8.63333 | 8.35 |  |
| NumPy | horner | collect | 10000000 | 1 | 2 | 8.14244 | 8.24079 | 8.23601 |  |
| NumExpr | horner | collect | 10000000 | 1 | 3 | 5.04002 | 5.04627 | 5.05941 |  |
| Polars | horner | collect | 10000000 | 1 | 3 | 29.5709 | 5.20359 | 5.13905 |  |
| C OpenMP | horner | collect | 10000000 | 1 | 8 | 2.15189 | 2.14072 | 2.14576 |  |
| rnx iterator | limits | sum | 10000000 | 1 | 9 | 1.71233 | 1.72992 | 1.72027 | F64X2 (1) |
| rnx today | limits | sum | 10000000 | 1 | 1 | 317.67 | 318.108 | 323.784 | no tiled writer (1) → reduce (1) |
| DuckDB | limits | sum | 10000000 | 1 | 3 | 6.03333 | 6.24444 | 6.24444 |  |
| NumPy | limits | sum | 10000000 | 1 | 2 | 13.841 | 13.6719 | 13.6526 |  |
| NumExpr | limits | sum | 10000000 | 1 | 2 | 8.95284 | 8.94154 | 8.93434 |  |
| Polars | limits | sum | 10000000 | 1 | 2 | 7.356 | 8.67852 | 7.27279 |  |
| C OpenMP | limits | sum | 10000000 | 1 | 17 | 0.958617 | 0.960542 | 0.954838 |  |
| rnx iterator | limits | collect | 10000000 | 1 | 7 | 2.2443 | 2.24727 | 2.24231 | F64X2 (1) |
| rnx today | limits | collect | 10000000 | 1 | 1 | 316.956 | 316.89 | 316.27 | no tiled writer (1) |
| DuckDB | limits | collect | 10000000 | 1 | 2 | 66.3333 | 11.0167 | 11.5 |  |
| NumPy | limits | collect | 10000000 | 1 | 2 | 13.218 | 13.4134 | 13.436 |  |
| NumExpr | limits | collect | 10000000 | 1 | 2 | 9.22005 | 9.17283 | 9.14434 |  |
| Polars | limits | collect | 10000000 | 1 | 2 | 9.23369 | 7.82083 | 7.73536 |  |
| C OpenMP | limits | collect | 10000000 | 1 | 6 | 2.54087 | 2.55768 | 2.56155 |  |
| rnx today | sum | kernel | 10000000 | 1 | 50 | 0.303459 | 0.897542 | 0.300804 | reduce (1) |
| DuckDB | sum | kernel | 10000000 | 1 | 22 | 0.704545 | 0.70303 | 0.701515 |  |
| rnx today | dot | kernel | 10000000 | 1 | 31 | 0.499514 | 1.78656 | 0.501579 | reduce (1) |
| DuckDB | dot | kernel | 10000000 | 1 | 12 | 1.29167 | 1.30278 | 1.30278 |  |
| rnx today | filtered | kernel | 10000000 | 1 | 21 | 0.728479 | 2.70937 | 0.728295 | filtered loop (1) |
| DuckDB | filtered | kernel | 10000000 | 1 | 11 | 1.32121 | 1.30303 | 8.03333 |  |
| rnx today | axpy | kernel | 10000000 | 1 | 7 | 2.19757 | 11.9621 | 2.19237 | staged writer (1) |
| DuckDB | axpy | kernel | 10000000 | 1 | 3 | 6.56667 | 6.61111 | 6.68889 |  |
| rnx today | fused | kernel | 10000000 | 1 | 19 | 0.82653 | 0.814973 | 0.820189 | live writer (1) |
| DuckDB | fused | kernel | 10000000 | 1 | 3 | 6.48889 | 6.33333 | 6.38889 |  |
| rnx today | cumsum | kernel | 10000000 | 1 | 23 | 0.667473 | 0.665863 | 0.66528 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 1 | 1 | 155.367 | 78.0333 | 156.567 |  |
| rnx iterator | dot | sum | 10000000 | 16 | 55 | 0.211416 | 0.211542 | 0.212126 | F64X2 (8) |
| rnx today | dot | sum | 10000000 | 16 | 68 | 0.212276 | 0.21255 | 0.212131 | reduce (8) |
| DuckDB | dot | sum | 10000000 | 16 | 50 | 0.3 | 0.3 | 0.300667 |  |
| NumPy | dot | sum | 10000000 | 16 | 10 | 1.5635 | 1.56478 | 1.58591 |  |
| NumExpr | dot | sum | 10000000 | 16 | 14 | 1.01849 | 1.02362 | 1.01547 |  |
| Polars | dot | sum | 10000000 | 16 | 38 | 0.306573 | 0.312978 | 0.333793 |  |
| C OpenMP | dot | sum | 10000000 | 16 | 114 | 0.395537 | 0.202523 | 0.207568 |  |
| rnx iterator | dot | collect | 10000000 | 16 | 16 | 1.85679 | 0.957668 | 1.85759 | F64X2 (8) |
| rnx today | dot | collect | 10000000 | 16 | 6 | 2.8559 | 2.85584 | 2.84544 | staged writer (1) |
| DuckDB | dot | collect | 10000000 | 16 | 22 | 0.7 | 0.698485 | 0.701515 |  |
| NumPy | dot | collect | 10000000 | 16 | 7 | 4.72946 | 1.23112 | 1.22793 |  |
| NumExpr | dot | collect | 10000000 | 16 | 14 | 1.18406 | 1.16614 | 1.17939 |  |
| Polars | dot | collect | 10000000 | 16 | 33 | 0.383434 | 0.423627 | 0.382965 |  |
| C OpenMP | dot | collect | 10000000 | 16 | 25 | 0.613219 | 2.13796 | 0.615315 |  |
| rnx iterator | compound | sum | 10000000 | 16 | 73 | 0.408932 | 0.211849 | 0.212069 | F64X2 (8) |
| rnx today | compound | sum | 10000000 | 16 | 5 | 3.28357 | 3.29777 | 3.29239 | staged writer (1) → reduce (8) |
| DuckDB | compound | sum | 10000000 | 16 | 41 | 0.4 | 0.365854 | 0.362602 |  |
| NumPy | compound | sum | 10000000 | 16 | 4 | 3.8961 | 3.85673 | 3.87816 |  |
| NumExpr | compound | sum | 10000000 | 16 | 9 | 1.75864 | 1.82839 | 1.62213 |  |
| Polars | compound | sum | 10000000 | 16 | 19 | 0.803905 | 0.807824 | 0.81094 |  |
| C OpenMP | compound | sum | 10000000 | 16 | 59 | 0.207074 | 0.20948 | 0.208621 |  |
| rnx iterator | compound | collect | 10000000 | 16 | 16 | 0.948166 | 0.953177 | 0.950283 | F64X2 (8) |
| rnx today | compound | collect | 10000000 | 16 | 5 | 3.04743 | 3.04728 | 3.06473 | staged writer (1) |
| DuckDB | compound | collect | 10000000 | 16 | 21 | 0.779365 | 0.755556 | 0.798413 |  |
| NumPy | compound | collect | 10000000 | 16 | 5 | 3.46573 | 3.51832 | 3.45239 |  |
| NumExpr | compound | collect | 10000000 | 16 | 12 | 1.18317 | 1.17009 | 1.15792 |  |
| Polars | compound | collect | 10000000 | 16 | 16 | 0.941919 | 1.70791 | 0.871287 |  |
| C OpenMP | compound | collect | 10000000 | 16 | 27 | 0.646867 | 0.647435 | 0.688542 |  |
| rnx iterator | four | sum | 10000000 | 16 | 74 | 0.210891 | 0.21058 | 0.20949 | F64X2 (8) |
| rnx today | four | sum | 10000000 | 16 | 4 | 4.51296 | 3.89004 | 3.79093 | staged writer (1) → reduce (8) |
| DuckDB | four | sum | 10000000 | 16 | 38 | 0.399123 | 1.87281 | 0.402632 |  |
| NumPy | four | sum | 10000000 | 16 | 4 | 4.56783 | 4.51818 | 4.50191 |  |
| NumExpr | four | sum | 10000000 | 16 | 5 | 2.95155 | 2.97873 | 2.93803 |  |
| Polars | four | sum | 10000000 | 16 | 27 | 0.631294 | 0.600458 | 0.754003 |  |
| C OpenMP | four | sum | 10000000 | 16 | 67 | 0.214428 | 0.215974 | 0.208285 |  |
| rnx iterator | four | collect | 10000000 | 16 | 16 | 1.8393 | 0.951633 | 0.954008 | F64X2 (8) |
| rnx today | four | collect | 10000000 | 16 | 5 | 3.5747 | 3.57618 | 3.56732 | staged writer (1) |
| DuckDB | four | collect | 10000000 | 16 | 19 | 0.808772 | 0.808772 | 0.801754 |  |
| NumPy | four | collect | 10000000 | 16 | 4 | 4.16192 | 4.19022 | 4.19937 |  |
| NumExpr | four | collect | 10000000 | 16 | 14 | 1.09524 | 1.07456 | 1.10742 |  |
| Polars | four | collect | 10000000 | 16 | 20 | 0.702643 | 0.762471 | 0.695432 |  |
| C OpenMP | four | collect | 10000000 | 16 | 24 | 0.700518 | 2.24951 | 0.685253 |  |
| rnx iterator | horner | sum | 10000000 | 16 | 114 | 0.159687 | 0.118456 | 0.117659 | F64X2 (8) |
| rnx today | horner | sum | 10000000 | 16 | 1 | 201.499 | 201.501 | 202.606 | no tiled writer (1) → reduce (8) |
| DuckDB | horner | sum | 10000000 | 16 | 27 | 0.504938 | 0.502469 | 0.604938 |  |
| NumPy | horner | sum | 10000000 | 16 | 2 | 8.50674 | 8.53555 | 8.45602 |  |
| NumExpr | horner | sum | 10000000 | 16 | 3 | 4.8036 | 4.81941 | 4.79341 |  |
| Polars | horner | sum | 10000000 | 16 | 8 | 2.18611 | 2.23454 | 2.27182 |  |
| C OpenMP | horner | sum | 10000000 | 16 | 89 | 0.12269 | 0.0974725 | 0.0906561 |  |
| rnx iterator | horner | collect | 10000000 | 16 | 23 | 0.643763 | 0.643022 | 0.649622 | F64X2 (8) |
| rnx today | horner | collect | 10000000 | 16 | 1 | 201.259 | 201.619 | -6.87304 | no tiled writer (1) |
| DuckDB | horner | collect | 10000000 | 16 | 17 | 0.9 | 0.905882 | 0.903922 |  |
| NumPy | horner | collect | 10000000 | 16 | 2 | 8.63319 | 8.15485 | 8.20579 |  |
| NumExpr | horner | collect | 10000000 | 16 | 16 | 0.94105 | 0.987408 | 0.967603 |  |
| Polars | horner | collect | 10000000 | 16 | 7 | 2.1636 | 2.21276 | 2.57861 |  |
| C OpenMP | horner | collect | 10000000 | 16 | 31 | 0.507208 | 0.456577 | 2.1393 |  |
| rnx iterator | limits | sum | 10000000 | 16 | 63 | 0.241808 | 0.240906 | 0.241071 | F64X2 (8) |
| rnx today | limits | sum | 10000000 | 16 | 1 | 317.575 | 317.311 | 318.211 | no tiled writer (1) → reduce (8) |
| DuckDB | limits | sum | 10000000 | 16 | 14 | 1.2 | 1.1 | 1.21905 |  |
| NumPy | limits | sum | 10000000 | 16 | 2 | 13.0371 | 13.67 | 13.5835 |  |
| NumExpr | limits | sum | 10000000 | 16 | 2 | 8.25499 | 8.91636 | 8.88917 |  |
| Polars | limits | sum | 10000000 | 16 | 10 | 1.40951 | 1.46636 | 1.60531 |  |
| C OpenMP | limits | sum | 10000000 | 16 | 200 | 0.122611 | 0.123863 | 0.12463 |  |
| rnx iterator | limits | collect | 10000000 | 16 | 24 | 0.608536 | 0.629052 | 0.606101 | F64X2 (8) |
| rnx today | limits | collect | 10000000 | 16 | 1 | 316.538 | 317.894 | 316.88 | no tiled writer (1) |
| DuckDB | limits | collect | 10000000 | 16 | 10 | 1.54 | 1.48667 | 1.53667 |  |
| NumPy | limits | collect | 10000000 | 16 | 2 | 13.294 | 13.4822 | 13.233 |  |
| NumExpr | limits | collect | 10000000 | 16 | 12 | 1.36807 | 1.34172 | 1.35561 |  |
| Polars | limits | collect | 10000000 | 16 | 10 | 1.54933 | 1.58603 | 1.56474 |  |
| C OpenMP | limits | collect | 10000000 | 16 | 26 | 0.509413 | 0.535906 | 0.487788 |  |
| rnx today | sum | kernel | 10000000 | 16 | 133 | 0.0976414 | 0.0966314 | 0.096785 | reduce (8) |
| DuckDB | sum | kernel | 10000000 | 16 | 113 | 0.100295 | 0.505015 | 0.10177 |  |
| rnx today | dot | kernel | 10000000 | 16 | 85 | 0.212222 | 0.21208 | 0.211238 | reduce (8) |
| DuckDB | dot | kernel | 10000000 | 16 | 50 | 0.3 | 0.3 | 0.3 |  |
| rnx today | filtered | kernel | 10000000 | 16 | 22 | 0.727681 | 0.735455 | 0.728709 | filtered loop (1) |
| DuckDB | filtered | kernel | 10000000 | 16 | 75 | 0.198667 | 0.200889 | 0.199556 |  |
| rnx today | axpy | kernel | 10000000 | 16 | 8 | 2.1753 | 11.9463 | 2.19104 | staged writer (1) |
| DuckDB | axpy | kernel | 10000000 | 16 | 21 | 0.7 | 0.7 | 0.703175 |  |
| rnx today | fused | kernel | 10000000 | 16 | 49 | 0.337116 | 0.334866 | 0.334506 | parallel writer (8) |
| DuckDB | fused | kernel | 10000000 | 16 | 21 | 0.698413 | 0.701587 | 0.701587 |  |
| rnx today | cumsum | kernel | 10000000 | 16 | 24 | 0.672052 | 2.57964 | 0.663141 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 16 | 1 | 98.7 | 130.967 | 23.3 |  |
| rnx iterator | dot | sum | 100000000 | 1 | 1 | 0.531693 | 1.78184 | 1.77831 | F64X2 (1) |
| rnx today | dot | sum | 100000000 | 1 | 1 | 0.526497 | 0.517698 | 1.48782 | reduce (1) |
| DuckDB | dot | sum | 100000000 | 1 | 1 | 1.30333 | 1.3 | 1.30667 |  |
| NumPy | dot | sum | 100000000 | 1 | 1 | 1.57231 | 1.58848 | 1.58713 |  |
| NumExpr | dot | sum | 100000000 | 1 | 2 | 1.02969 | 1.03383 | 1.02845 |  |
| Polars | dot | sum | 100000000 | 1 | 3 | 3.24332 | 0.713846 | 0.70564 |  |
| C OpenMP | dot | sum | 100000000 | 1 | 3 | 0.51495 | 0.514298 | 0.512381 |  |
| rnx iterator | dot | collect | 100000000 | 1 | 2 | 1.20386 | 1.20181 | 1.19884 | F64X2 (1) |
| rnx today | dot | collect | 100000000 | 1 | 1 | 2.89477 | 2.90653 | 13.825 | staged writer (1) |
| DuckDB | dot | collect | 100000000 | 1 | 1 | 6.7 | 6.65 | 6.65333 |  |
| NumPy | dot | collect | 100000000 | 1 | 2 | 4.55427 | 1.22762 | 1.22499 |  |
| NumExpr | dot | collect | 100000000 | 1 | 2 | 1.33605 | 1.39849 | 1.34059 |  |
| Polars | dot | collect | 100000000 | 1 | 2 | 8.00862 | 1.22898 | 1.21763 |  |
| C OpenMP | dot | collect | 100000000 | 1 | 1 | 2.08269 | 2.084 | 2.08619 |  |
| rnx iterator | compound | sum | 100000000 | 1 | 3 | 0.572757 | 0.570683 | 0.572883 | F64X2 (1) |
| rnx today | compound | sum | 100000000 | 1 | 1 | 3.40843 | 3.40278 | 3.39954 | staged writer (1) → reduce (1) |
| DuckDB | compound | sum | 100000000 | 1 | 1 | 1.76 | 1.75 | 1.76667 |  |
| NumPy | compound | sum | 100000000 | 1 | 1 | 3.82527 | -0.507083 | 3.83897 |  |
| NumExpr | compound | sum | 100000000 | 1 | 1 | 1.83325 | 1.82859 | 9.17174 |  |
| Polars | compound | sum | 100000000 | 1 | 1 | 8.18146 | 1.59095 | 1.59266 |  |
| C OpenMP | compound | sum | 100000000 | 1 | 3 | 0.549126 | 1.83076 | 0.542352 |  |
| rnx iterator | compound | collect | 100000000 | 1 | 2 | 1.26054 | 1.25344 | 4.2039 | F64X2 (1) |
| rnx today | compound | collect | 100000000 | 1 | 1 | 3.09869 | 15.2169 | 3.10487 | staged writer (1) |
| DuckDB | compound | collect | 100000000 | 1 | 1 | 7.00333 | 7.03 | 7.00667 |  |
| NumPy | compound | collect | 100000000 | 1 | 1 | 3.45699 | 3.45133 | 3.46806 |  |
| NumExpr | compound | collect | 100000000 | 1 | 1 | 2.02227 | 2.09578 | 2.07311 |  |
| Polars | compound | collect | 100000000 | 1 | 1 | 2.46029 | 2.32215 | 2.27317 |  |
| C OpenMP | compound | collect | 100000000 | 1 | 1 | 2.15646 | 2.12004 | 2.125 |  |
| rnx iterator | four | sum | 100000000 | 1 | 3 | 0.598247 | 0.600227 | 0.608713 | F64X2 (1) |
| rnx today | four | sum | 100000000 | 1 | 1 | 3.93927 | 3.93794 | 3.97233 | staged writer (1) → reduce (1) |
| DuckDB | four | sum | 100000000 | 1 | 1 | 2.34 | 2.32667 | 2.33667 |  |
| NumPy | four | sum | 100000000 | 1 | 1 | 4.79386 | 4.80335 | 4.80929 |  |
| NumExpr | four | sum | 100000000 | 1 | 1 | 2.95371 | 16.0314 | 2.96433 |  |
| Polars | four | sum | 100000000 | 1 | 1 | 2.40427 | 2.10693 | 2.12225 |  |
| C OpenMP | four | sum | 100000000 | 1 | 3 | 0.592549 | 0.602725 | 0.595621 |  |
| rnx iterator | four | collect | 100000000 | 1 | 2 | 1.28595 | 1.2985 | 1.28916 | F64X2 (1) |
| rnx today | four | collect | 100000000 | 1 | 1 | 3.60881 | 3.61453 | 3.61425 | staged writer (1) |
| DuckDB | four | collect | 100000000 | 1 | 1 | 7.58 | 7.6 | 7.58667 |  |
| NumPy | four | collect | 100000000 | 1 | 1 | 25.2472 | 4.44143 | -2.9104 |  |
| NumExpr | four | collect | 100000000 | 1 | 1 | 3.19767 | 3.19902 | 3.20221 |  |
| Polars | four | collect | 100000000 | 1 | 1 | 2.99006 | 3.05272 | 3.20833 |  |
| C OpenMP | four | collect | 100000000 | 1 | 1 | 2.1571 | 2.1917 | 2.18142 |  |
| rnx iterator | horner | sum | 100000000 | 1 | 3 | 0.754018 | 0.754904 | 0.752586 | F64X2 (1) |
| rnx today | horner | sum | 100000000 | 1 | 1 | 201.821 | 201.546 | 202.016 | no tiled writer (1) → reduce (1) |
| DuckDB | horner | sum | 100000000 | 1 | 1 | 3.4 | 3.35 | 3.34 |  |
| NumPy | horner | sum | 100000000 | 1 | 1 | 9.02375 | 28.1213 | 9.05803 |  |
| NumExpr | horner | sum | 100000000 | 1 | 1 | 4.80924 | 4.80545 | 4.80404 |  |
| Polars | horner | sum | 100000000 | 1 | 1 | 4.77466 | 4.74962 | 30.4158 |  |
| C OpenMP | horner | sum | 100000000 | 1 | 3 | 0.538635 | 0.544836 | 0.536843 |  |
| rnx iterator | horner | collect | 100000000 | 1 | 2 | 1.31689 | 1.32751 | 1.32849 | F64X2 (1) |
| rnx today | horner | collect | 100000000 | 1 | 1 | 201.393 | 201.217 | 202.06 | no tiled writer (1) |
| DuckDB | horner | collect | 100000000 | 1 | 1 | 8.50667 | 8.66333 | 8.70667 |  |
| NumPy | horner | collect | 100000000 | 1 | 1 | 8.66043 | 8.68375 | 27.0501 |  |
| NumExpr | horner | collect | 100000000 | 1 | 1 | 5.07439 | 5.08048 | 5.08393 |  |
| Polars | horner | collect | 100000000 | 1 | 1 | 35.3646 | 5.43769 | 5.39741 |  |
| C OpenMP | horner | collect | 100000000 | 1 | 1 | 2.1344 | 2.12667 | 2.16026 |  |
| rnx iterator | limits | sum | 100000000 | 1 | 1 | 1.72032 | 1.72192 | 1.72385 | F64X2 (1) |
| rnx today | limits | sum | 100000000 | 1 | 1 | 317.12 | 372.515 | 317.122 | no tiled writer (1) → reduce (1) |
| DuckDB | limits | sum | 100000000 | 1 | 1 | 6.31667 | 6.41667 | 6.16333 |  |
| NumPy | limits | sum | 100000000 | 1 | 1 | 14.8948 | 14.9432 | 0.0349973 |  |
| NumExpr | limits | sum | 100000000 | 1 | 1 | 8.90267 | 8.90433 | 8.90796 |  |
| Polars | limits | sum | 100000000 | 1 | 1 | 7.30339 | 8.57694 | 7.01212 |  |
| C OpenMP | limits | sum | 100000000 | 1 | 2 | 0.985311 | 0.971623 | 0.964317 |  |
| rnx iterator | limits | collect | 100000000 | 1 | 1 | 2.23848 | 2.24281 | 2.24743 | F64X2 (1) |
| rnx today | limits | collect | 100000000 | 1 | 1 | 316.668 | 320.444 | 316.316 | no tiled writer (1) |
| DuckDB | limits | collect | 100000000 | 1 | 1 | 11.33 | 11.21 | 11.49 |  |
| NumPy | limits | collect | 100000000 | 1 | 1 | 14.5397 | 14.6165 | 14.5755 |  |
| NumExpr | limits | collect | 100000000 | 1 | 1 | 9.1826 | 9.17162 | 53.5859 |  |
| Polars | limits | collect | 100000000 | 1 | 1 | 8.19117 | 8.13129 | 8.3755 |  |
| C OpenMP | limits | collect | 100000000 | 1 | 1 | 2.56291 | 2.53809 | 2.52504 |  |
| rnx today | sum | kernel | 100000000 | 1 | 5 | 0.326873 | 0.327704 | 0.327908 | reduce (1) |
| DuckDB | sum | kernel | 100000000 | 1 | 3 | 0.706667 | 3.56778 | 0.701111 |  |
| rnx today | dot | kernel | 100000000 | 1 | 3 | 1.7856 | 0.516747 | 4.06866 | reduce (1) |
| DuckDB | dot | kernel | 100000000 | 1 | 2 | 1.31333 | 1.305 | 1.30167 |  |
| rnx today | filtered | kernel | 100000000 | 1 | 3 | 0.739877 | 0.73733 | 0.734861 | filtered loop (1) |
| DuckDB | filtered | kernel | 100000000 | 1 | 2 | 1.325 | 1.32667 | 1.32167 |  |
| rnx today | axpy | kernel | 100000000 | 1 | 1 | 2.21897 | 2.23025 | 2.21532 | staged writer (1) |
| DuckDB | axpy | kernel | 100000000 | 1 | 1 | 6.81667 | 6.81667 | 6.86333 |  |
| rnx today | fused | kernel | 100000000 | 1 | 2 | 2.89785 | 0.839356 | 0.830934 | live writer (1) |
| DuckDB | fused | kernel | 100000000 | 1 | 1 | 6.63333 | 43.25 | 6.61333 |  |
| rnx today | cumsum | kernel | 100000000 | 1 | 3 | 2.58968 | 0.679326 | 0.684078 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 1 | 1 | 173.64 | 173.133 | 173.273 |  |
| rnx iterator | dot | sum | 100000000 | 16 | 7 | 0.234853 | 0.234022 | 0.23335 | F64X2 (8) |
| rnx today | dot | sum | 100000000 | 16 | 7 | 0.237621 | 0.233766 | 0.234495 | reduce (8) |
| DuckDB | dot | sum | 100000000 | 16 | 6 | 0.27 | 0.270556 | 0.268333 |  |
| NumPy | dot | sum | 100000000 | 16 | 1 | 1.58568 | 1.59078 | 1.60847 |  |
| NumExpr | dot | sum | 100000000 | 16 | 2 | 1.01693 | 1.02844 | 1.03856 |  |
| Polars | dot | sum | 100000000 | 16 | 5 | 0.337987 | 0.346768 | 0.321382 |  |
| C OpenMP | dot | sum | 100000000 | 16 | 8 | 0.235951 | 0.422962 | 0.237143 |  |
| rnx iterator | dot | collect | 100000000 | 16 | 2 | 1.76916 | 0.947226 | 0.957202 | F64X2 (8) |
| rnx today | dot | collect | 100000000 | 16 | 1 | 13.8722 | 2.90611 | 2.90503 | staged writer (1) |
| DuckDB | dot | collect | 100000000 | 16 | 3 | 0.672222 | 3.31556 | 2.23222 |  |
| NumPy | dot | collect | 100000000 | 16 | 2 | 1.23229 | 4.65446 | 1.23261 |  |
| NumExpr | dot | collect | 100000000 | 16 | 4 | 0.500074 | 0.503341 | 0.500239 |  |
| Polars | dot | collect | 100000000 | 16 | 4 | 0.378026 | 0.373057 | 0.374571 |  |
| C OpenMP | dot | collect | 100000000 | 16 | 3 | 0.583588 | 0.549452 | 0.533286 |  |
| rnx iterator | compound | sum | 100000000 | 16 | 7 | 0.232383 | 0.233073 | 0.233015 | F64X2 (8) |
| rnx today | compound | sum | 100000000 | 16 | 1 | 3.21327 | 3.1949 | 3.19423 | staged writer (1) → reduce (8) |
| DuckDB | compound | sum | 100000000 | 16 | 5 | 0.3 | 0.3 | 0.3 |  |
| NumPy | compound | sum | 100000000 | 16 | 1 | 3.81664 | 3.81762 | 3.82019 |  |
| NumExpr | compound | sum | 100000000 | 16 | 1 | 9.13141 | 9.10628 | 1.83638 |  |
| Polars | compound | sum | 100000000 | 16 | 2 | 0.860083 | 0.804614 | 0.781513 |  |
| C OpenMP | compound | sum | 100000000 | 16 | 7 | 0.2419 | 0.237536 | 0.23406 |  |
| rnx iterator | compound | collect | 100000000 | 16 | 2 | 0.936404 | 0.945076 | 0.943081 | F64X2 (8) |
| rnx today | compound | collect | 100000000 | 16 | 1 | 3.10313 | 3.10418 | 3.12299 | staged writer (1) |
| DuckDB | compound | collect | 100000000 | 16 | 3 | 0.717778 | 1.87222 | 0.547778 |  |
| NumPy | compound | collect | 100000000 | 16 | 1 | 3.46705 | 3.46188 | 3.46683 |  |
| NumExpr | compound | collect | 100000000 | 16 | 3 | 0.517346 | 0.519578 | 0.51455 |  |
| Polars | compound | collect | 100000000 | 16 | 2 | 0.867273 | 0.871188 | 0.858715 |  |
| C OpenMP | compound | collect | 100000000 | 16 | 3 | 0.615409 | 0.568868 | 0.612086 |  |
| rnx iterator | four | sum | 100000000 | 16 | 7 | 0.231953 | 0.231707 | 0.425075 | F64X2 (8) |
| rnx today | four | sum | 100000000 | 16 | 1 | 10.2137 | 18.6469 | 18.8609 | staged writer (1) → reduce (8) |
| DuckDB | four | sum | 100000000 | 16 | 5 | 0.348667 | 0.346 | 0.35 |  |
| NumPy | four | sum | 100000000 | 16 | 1 | 4.78754 | 4.79808 | 4.78591 |  |
| NumExpr | four | sum | 100000000 | 16 | 1 | 2.95786 | 2.95913 | 2.95157 |  |
| Polars | four | sum | 100000000 | 16 | 3 | 0.562695 | 0.594514 | 0.699881 |  |
| C OpenMP | four | sum | 100000000 | 16 | 7 | 0.242299 | 0.234809 | 0.241721 |  |
| rnx iterator | four | collect | 100000000 | 16 | 2 | 0.948711 | 0.953184 | 0.957344 | F64X2 (8) |
| rnx today | four | collect | 100000000 | 16 | 1 | 3.62743 | 3.59247 | 3.62638 | staged writer (1) |
| DuckDB | four | collect | 100000000 | 16 | 2 | 0.76 | 2.77167 | 0.755 |  |
| NumPy | four | collect | 100000000 | 16 | 1 | 4.44093 | 4.42503 | 4.44928 |  |
| NumExpr | four | collect | 100000000 | 16 | 1 | 0.548023 | 0.547055 | 0.551019 |  |
| Polars | four | collect | 100000000 | 16 | 1 | 0.658397 | 0.908121 | 0.660383 |  |
| C OpenMP | four | collect | 100000000 | 16 | 1 | 0.590224 | 2.00166 | 0.550777 |  |
| rnx iterator | horner | sum | 100000000 | 16 | 2 | 0.122043 | 0.114896 | 0.115314 | F64X2 (8) |
| rnx today | horner | sum | 100000000 | 16 | 1 | 202.138 | 307.919 | 201.222 | no tiled writer (1) → reduce (8) |
| DuckDB | horner | sum | 100000000 | 16 | 4 | 2.11083 | 2.92583 | 1.83 |  |
| NumPy | horner | sum | 100000000 | 16 | 1 | 8.99164 | 9.06101 | 9.00675 |  |
| NumExpr | horner | sum | 100000000 | 16 | 1 | 4.81811 | 4.81539 | 4.80378 |  |
| Polars | horner | sum | 100000000 | 16 | 1 | 2.58191 | 2.56485 | 2.57553 |  |
| C OpenMP | horner | sum | 100000000 | 16 | 12 | 0.121663 | 0.278741 | 0.120575 |  |
| rnx iterator | horner | collect | 100000000 | 16 | 3 | 0.633685 | 0.642383 | 0.634159 | F64X2 (8) |
| rnx today | horner | collect | 100000000 | 16 | 1 | 325.237 | 243.002 | 203.447 | no tiled writer (1) |
| DuckDB | horner | collect | 100000000 | 16 | 1 | 1.29 | 2.65 | 4.37 |  |
| NumPy | horner | collect | 100000000 | 16 | 1 | 8.64518 | 8.64615 | 8.68394 |  |
| NumExpr | horner | collect | 100000000 | 16 | 1 | 0.672777 | 0.675872 | 0.655341 |  |
| Polars | horner | collect | 100000000 | 16 | 1 | 2.50016 | 2.45928 | 2.4864 |  |
| C OpenMP | horner | collect | 100000000 | 16 | 1 | 0.315711 | 0.546945 | 0.439712 |  |
| rnx iterator | limits | sum | 100000000 | 16 | 2 | 0.233628 | 0.230111 | 0.232026 | F64X2 (8) |
| rnx today | limits | sum | 100000000 | 16 | 1 | 316.85 | 317.163 | 317.607 | no tiled writer (1) → reduce (8) |
| DuckDB | limits | sum | 100000000 | 16 | 1 | 4.49 | 5.81667 | 4.40333 |  |
| NumPy | limits | sum | 100000000 | 16 | 1 | 14.8658 | 15.0087 | 54.178 |  |
| NumExpr | limits | sum | 100000000 | 16 | 1 | 8.90894 | 8.918 | 8.90428 |  |
| Polars | limits | sum | 100000000 | 16 | 1 | 3.09927 | 1.5843 | -7.28205 |  |
| C OpenMP | limits | sum | 100000000 | 16 | 14 | 0.128684 | 0.13273 | 0.132432 |  |
| rnx iterator | limits | collect | 100000000 | 16 | 3 | 0.60388 | 0.595494 | 0.592313 | F64X2 (8) |
| rnx today | limits | collect | 100000000 | 16 | 1 | 316.645 | 316.986 | 317.448 | no tiled writer (1) |
| DuckDB | limits | collect | 100000000 | 16 | 1 | 6.69333 | 6.67333 | 6.81667 |  |
| NumPy | limits | collect | 100000000 | 16 | 1 | 14.6376 | 14.6576 | 14.5518 |  |
| NumExpr | limits | collect | 100000000 | 16 | 1 | 1.17248 | 1.18079 | 1.07678 |  |
| Polars | limits | collect | 100000000 | 16 | 1 | 1.75324 | 1.78862 | 1.84091 |  |
| C OpenMP | limits | collect | 100000000 | 16 | 4 | 0.497257 | 0.422333 | 0.44835 |  |
| rnx today | sum | kernel | 100000000 | 16 | 13 | 0.116626 | 0.116689 | 0.11651 | reduce (8) |
| DuckDB | sum | kernel | 100000000 | 16 | 12 | 0.13 | 0.3125 | 0.13 |  |
| rnx today | dot | kernel | 100000000 | 16 | 7 | 0.233463 | 0.235421 | 0.233505 | reduce (8) |
| DuckDB | dot | kernel | 100000000 | 16 | 6 | 0.27 | 0.271111 | 0.271667 |  |
| rnx today | filtered | kernel | 100000000 | 16 | 3 | 0.735206 | 0.734285 | 0.73509 | filtered loop (1) |
| DuckDB | filtered | kernel | 100000000 | 16 | 10 | 0.16 | 0.844333 | 0.161 |  |
| rnx today | axpy | kernel | 100000000 | 16 | 1 | 2.23461 | 2.22809 | 11.9725 | staged writer (1) |
| DuckDB | axpy | kernel | 100000000 | 16 | 3 | 0.681111 | 0.681111 | 0.681111 |  |
| rnx today | fused | kernel | 100000000 | 16 | 5 | 0.352439 | 0.350415 | 0.356841 | parallel writer (8) |
| DuckDB | fused | kernel | 100000000 | 16 | 3 | 3.56556 | 2.7 | 0.683333 |  |
| rnx today | cumsum | kernel | 100000000 | 16 | 3 | 0.688932 | 0.678408 | 0.676808 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 16 | 1 | 128.51 | 153.083 | 131.247 |  |
