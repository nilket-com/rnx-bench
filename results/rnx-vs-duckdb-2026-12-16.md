# rnx and DuckDB on Optiplex · 2026-12-16

Published rnx `a173bbe4` and DuckDB 2.0.1. Median ns per row over three paired rounds. Lower is faster. A dash flags a nonpositive slope in at least one round. These are descriptive measurements.

## Fusion ladder

![Fusion ladder, 1 CPU](optiplex-fusion-1-2026-12-16-a173bbe4.png)

![Fusion ladder, 16 CPUs](optiplex-fusion-16-2026-12-16-a173bbe4.png)

### 10M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.5038 | 0.5052 | 1.303 | 1.566 | 1.018 | 0.7049 | 0.5047 |
| compound (4) | sum | 0.5509 | 2.844 | 1.8 | 3.831 | 1.824 | 1.625 | 0.5343 |
| four (8) | sum | 0.5863 | 3.332 | 2.4 | 4.543 | 2.935 | 2.079 | 0.5737 |
| horner (16) | sum | 0.7592 | 3.803 | 3.4 | 8.487 | 4.792 | 4.797 | 0.5306 |
| limits (32) | sum | 1.728 | 5.697 | 6.2 | 13.74 | 8.891 | 7.409 | 0.9606 |
| dot (1) | collect | 1.207 | 2.343 | 6.511 | 1.184 | 1.343 | 0.8322 | 2.091 |
| compound (4) | collect | 1.262 | 2.54 | 6.844 | 3.483 | 2.001 | 1.834 | 2.129 |
| four (8) | collect | 1.301 | 3.023 | 7.433 | 4.214 | 3.191 | 2.545 | 2.168 |
| horner (16) | collect | 1.314 | 3.483 | 8.433 | 8.159 | 5.033 | 5.212 | 2.174 |
| limits (32) | collect | 2.244 | 5.352 | 11.4 | 13.33 | 9.169 | 7.78 | 2.558 |

### 10M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.214 | 0.2136 | 0.3 | 1.574 | 1.015 | 0.3369 | 0.2076 |
| compound (4) | sum | 0.2128 | 1.334 | 0.4 | 3.879 | 1.799 | 0.7986 | 0.2066 |
| four (8) | sum | 0.2116 | 1.345 | 0.4509 | 4.498 | 2.942 | 0.6672 | 0.212 |
| horner (16) | sum | 0.1231 | 1.3 | 0.6025 | 8.548 | 4.789 | 2.365 | 0.0918 |
| limits (32) | sum | 0.2462 | 1.553 | 1.247 | 13.64 | 8.868 | 1.633 | 0.1343 |
| dot (1) | collect | 0.9451 | 1.207 | 0.7227 | 1.22 | 1.178 | 0.3861 | 0.6524 |
| compound (4) | collect | 0.9452 | 1.212 | 0.8037 | 3.508 | 1.174 | 0.8824 | 0.6492 |
| four (8) | collect | 0.9478 | 1.225 | 0.8981 | 4.197 | 1.108 | 0.7076 | 0.6411 |
| horner (16) | collect | 0.6438 | 1.178 | 1 | 8.171 | 1.024 | 2.303 | 0.4864 |
| limits (32) | collect | 0.6356 | 1.43 | 1.7 | 13.23 | 1.467 | 1.841 | 0.5204 |

### 100M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.5197 | 0.5183 | 1.302 | 1.59 | 1.03 | 0.7028 | 0.5253 |
| compound (4) | sum | 0.5747 | 2.874 | 1.757 | 3.815 | 1.837 | 1.585 | 0.5429 |
| four (8) | sum | 0.6032 | 3.351 | 2.333 | 4.814 | 2.948 | 2.153 | 0.5926 |
| horner (16) | sum | 0.7528 | 3.827 | 3.343 | 9.025 | 4.512 | 4.751 | 0.5375 |
| limits (32) | sum | 1.726 | 5.704 | 6.437 | 14.94 | 8.908 | 7.198 | 0.9717 |
| dot (1) | collect | 1.205 | 2.345 | 6.653 | 1.232 | 1.336 | 1.274 | 2.097 |
| compound (4) | collect | 1.259 | 2.537 | 7.033 | 3.451 | 2.083 | 2.277 | 2.144 |
| four (8) | collect | 1.3 | 3.023 | 7.603 | 4.446 | 3.186 | 3.093 | 2.206 |
| horner (16) | collect | 1.328 | 3.502 | 8.71 | 8.669 | 5.05 | 5.453 | 2.151 |
| limits (32) | collect | 2.254 | 5.372 | 11.68 | 14.58 | 9.169 | 8.215 | 2.562 |

### 100M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.2366 | 0.2357 | 0.2744 | 1.592 | 1.035 | 0.3328 | 0.2376 |
| compound (4) | sum | 0.234 | 1.375 | 0.31 | 3.825 | 1.814 | 0.803 | 0.2394 |
| four (8) | sum | 0.2319 | 1.373 | 0.376 | 4.809 | 2.947 | 0.5821 | 0.2404 |
| horner (16) | sum | 0.1191 | 1.3 | 0.495 | 9.03 | 4.804 | 2.611 | 0.1208 |
| limits (32) | sum | 0.2353 | 1.535 | 1.1 | 14.95 | 8.914 | 1.909 | 0.1372 |
| dot (1) | collect | 0.9526 | 1.259 | 0.7167 | 1.226 | 0.5016 | 0.373 | 0.5941 |
| compound (4) | collect | 0.9536 | 1.259 | 0.75 | 3.462 | 0.5149 | 0.8779 | 0.6299 |
| four (8) | collect | 0.9511 | 1.258 | 0.8217 | 4.439 | 0.5569 | 0.6661 | 0.574 |
| horner (16) | collect | 0.6211 | 1.181 | 0.9467 | 8.67 | 0.7501 | 2.573 | 0.4332 |
| limits (32) | collect | 0.6051 | 1.422 | 1.593 | 14.57 | 1.317 | 1.906 | 0.493 |

## Six kernels and startup

![Kernel and startup results](optiplex-duckdb-2026-12-16-a173bbe4.png)

| Kernel | Rows | CPUs | rnx | DuckDB |
|---|---|---|---|---|
| sum | 10000000 | 1 | 0.3022 | 0.703 |
| dot | 10000000 | 1 | 0.5024 | 1.303 |
| filtered | 10000000 | 1 | 0.7347 | 1.333 |
| axpy | 10000000 | 1 | 1.654 | 6.678 |
| fused | 10000000 | 1 | 0.8215 | 6.411 |
| cumsum | 10000000 | 1 | 0.6685 | 155.9 |
| sum | 10000000 | 16 | 0.09845 | 0.104 |
| dot | 10000000 | 16 | 0.2126 | 0.3 |
| filtered | 10000000 | 16 | 0.73 | 0.2013 |
| axpy | 10000000 | 16 | 0.4365 | 0.7095 |
| fused | 10000000 | 16 | 0.338 | 0.7394 |
| cumsum | 10000000 | 16 | 0.6791 | 24.9 |
| sum | 100000000 | 1 | 0.3302 | 0.7067 |
| dot | 100000000 | 1 | 0.5166 | 1.31 |
| filtered | 100000000 | 1 | 0.7388 | 1.325 |
| axpy | 100000000 | 1 | 1.655 | 6.847 |
| fused | 100000000 | 1 | 0.8347 | 6.65 |
| cumsum | 100000000 | 1 | 0.6805 | 173.6 |
| sum | 100000000 | 16 | 0.1172 | 0.13 |
| dot | 100000000 | 16 | 0.2354 | 0.2739 |
| filtered | 100000000 | 16 | 0.741 | 0.1807 |
| axpy | 100000000 | 16 | 0.4643 | 0.7356 |
| fused | 100000000 | 16 | 0.3547 | 0.7322 |
| cumsum | 100000000 | 16 | 0.6882 | 30.39 |

Cold process with warm filesystem cache, CPU 4. Both print 42, rnx from source and DuckDB from SQL. Milliseconds from launch through exit.

| Process | Median ms | All 21 samples in pair order |
|---|---|---|
| rnx today | 6.155 | 6.285, 6.648, 5.808, 5.628, 6.637, 6.031, 5.427, 6.294, 6.459, 5.962, 6.184, 6.155, 6.766, 6.883, 5.949, 6.463, 6.104, 6.111, 6.198, 5.813, 6.081 |
| DuckDB | 22.692 | 22.872, 22.426, 22.379, 22.959, 22.560, 22.512, 23.236, 22.441, 22.704, 22.305, 23.181, 22.756, 22.835, 23.146, 22.646, 23.698, 22.264, 22.649, 22.244, 22.692, 22.961 |

## Thermal throttle counters

Counter increases occurred around 0 of 656 kept sizing launches and 38 of 2010 kept measurement launches including startup. Every kept sample remains in the analysis. A counter increase can reflect other work on a shared core or package. It does not establish that the child ran more slowly.

Each row identifies a process by its monotonic start time in nanoseconds. The last columns list logical CPUs reporting an increase. Several CPUs can report the same event. Startup rounds are one-based pair numbers.

| Start ns | Lane | Expression | Terminal | Rows | CPUs | Round | Passes | Core CPUs | Package CPUs |
|---|---|---|---|---|---|---|---|---|---|
| 4395917998475 | NumExpr | horner | collect | 10000000 | 16 | 2 | 16 | 0, 1 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 4476174450373 | NumExpr | limits | collect | 100000000 | 16 | 2 | 2 | 0, 1 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 4505234018676 | Polars | compound | collect | 10000000 | 16 | 2 | 16 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 4505639780362 | Polars | compound | collect | 10000000 | 16 | 2 | 64 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 4848409765209 | C OpenMP | compound | collect | 100000000 | 16 | 2 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 4883854481096 | Polars | dot | collect | 100000000 | 16 | 2 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5003056766793 | NumExpr | dot | collect | 100000000 | 16 | 2 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5119188719942 | DuckDB | cumsum | kernel | 100000000 | 16 | 2 | 4 | 0, 1, 6, 7, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5132898978372 | DuckDB | cumsum | kernel | 100000000 | 16 | 2 | 1 | 0, 1, 4, 5, 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5139583681838 | DuckDB | four | collect | 100000000 | 16 | 3 | 8 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5164887295239 | DuckDB | axpy | kernel | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5187989969854 | DuckDB | dot | collect | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5217751201429 | Polars | four | collect | 10000000 | 16 | 3 | 19 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5525929863435 | NumExpr | horner | collect | 10000000 | 16 | 3 | 16 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5528919663932 | NumPy | dot | sum | 10000000 | 16 | 3 | 40 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5533037245097 | NumPy | limits | collect | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5596016302205 | Polars | compound | sum | 100000000 | 16 | 3 | 2 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5635852546533 | DuckDB | cumsum | kernel | 100000000 | 16 | 3 | 1 | 4, 5 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5640209916211 | DuckDB | cumsum | kernel | 100000000 | 16 | 3 | 4 | 0, 1, 4, 5, 6, 7, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5654053854008 | DuckDB | horner | collect | 100000000 | 16 | 3 | 2 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5655329244817 | DuckDB | horner | collect | 100000000 | 16 | 3 | 8 | 0, 1, 6, 7, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5659622890978 | Polars | horner | collect | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5661440016746 | Polars | horner | collect | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5662577732441 | Polars | compound | sum | 10000000 | 1 | 3 | 10 | 4 | 4 |
| 5663967697620 | DuckDB | fused | kernel | 100000000 | 16 | 3 | 12 | 0, 1, 4, 5, 6, 7, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5673638209410 | DuckDB | cumsum | kernel | 10000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5675561694094 | C OpenMP | dot | collect | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5698368032360 | NumPy | horner | collect | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5746317884864 | C OpenMP | horner | collect | 100000000 | 16 | 3 | 16 | 4, 5, 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5750890182383 | NumExpr | four | collect | 100000000 | 16 | 3 | 3 | 10, 11 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5759803266551 | NumExpr | dot | collect | 100000000 | 16 | 3 | 16 | 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5823628725532 | NumExpr | horner | collect | 100000000 | 16 | 3 | 3 | 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5824629182000 | C OpenMP | limits | collect | 100000000 | 16 | 3 | 16 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5841645614678 | Polars | four | sum | 100000000 | 16 | 3 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5843155126060 | Polars | four | sum | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5914618781854 | Polars | horner | sum | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5916438572517 | Polars | horner | sum | 100000000 | 16 | 3 | 1 | 4, 5 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 5928333185509 | NumPy | limits | sum | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |

## Host-speed gate

A fixed check of 50,000,000 dependent integer steps runs on CPU 4 before and after every timed pair, in sizing and in measurement. A pair starts after the first check within 1.25 times the fastest check so far or after 24 checks 5 s apart, whichever comes first. Measurement starts from the fastest sizing check. A pair is retaken once unless the checks before and after it were both fast, and the retake is kept. Both attempts remain in the receipts. Startup samples run without the gate.

| Phase | Checks | Slow checks | Fastest ms | Pairs | Retaken | Kept without a fast check on both sides |
|---|---|---|---|---|---|---|
| Sizing | 665 | 0 | 41.58 | 328 | 0 | 0 |
| Measurement | 1977 | 0 | 41.55 | 984 | 0 | 0 |

## Method

Host optiplex, 12th Gen Intel(R) Core(TM) i7-12700K, 7.0.0-48-generic. CPU 4 or logical CPUs 0–15. Package power limits 100 W long term and 100 W short term. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0. Python, NumPy, NumExpr and Polars versions in that order: 3.12.13 2.5.5 2.14.2 2.2.0. Julia was unavailable. 

The five rungs have 1, 4, 8, 16 and 32 arithmetic operations in source, before any optimization. They are a×b, a×b + 0.5×a − b, four maps (a×b+a, v×0.5+1, v×0.75−0.25, v×0.5+2), Horner with coefficients 1 through 9 in descending degree, and four maps adding, subtracting, adding and subtracting eight captures in sequence (0.75, 1.5, 2 through 7). The last returns its input exactly. Inputs a and b are (37i mod 8)×0.5−2 and (11i mod 32)×0.5−8. The six kernels use (37i mod 64)×0.25−8 for a and the same b.

rnx iterator runs a generated F64X2 terminal. The current form uses dot directly for the first sum, otherwise a single while writer into a newly filled array and, for sums, a subsequent array reduction. The six kernels use the sum and dot methods, positive-only filtered sum and cumulative sum loops, independent AXPY into z = b + 0.5×a (no carried mutation), and fused z = a×b+a. Kernel destination buffers are reused by rnx. DuckDB filters with WHERE and uses a Window over ORDER BY i for the cumulative sum. Ordering is included in the query time.

The CLI builds an in-memory table from range before timing. Compression is forced off and every physical input and output segment checked. Real compressible inputs could benefit from DuckDB compression. Every write uses CREATE OR REPLACE TABLE AS SELECT, materializing DuckDB storage. rnx collect allocates an Array. DuckDB time is the sum of CLI .timer real seconds (millisecond resolution), excluding setup, storage checks and checksum queries. Other lanes use process wall time including input construction. Each round pairs fresh k and 4k processes, with pass counts sized once and frozen before measurement. Each pair runs between two host-speed checks, described above. Dividing the difference by 3kn removes constant overhead, though variation in load and startup remains. Timings use three shuffled rounds with seed 448. See all slopes below.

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

Runner a173bbe4af0a9142908c7b6c391bed1214800d1c, SHA-256 0cf0c7c5805de2f735d990da26eb206aa2b7f6e40d38b4af218a0d8a544f3361. DuckDB v2.0.1 (Cyanoptera) 8d78114e90, SHA-256 47d96c334a04beb3b6b9d6571eb49b97af9f6ab2d4f96d4d8eb9a3f406962117. Freeze 0b629edb63fdf9475366d224dcc942df4a4e8c3e97e4145a242e324396cee397.

## All slopes and witness routes

Each rnx stage shows the number of active participants in the untimed witness. A missing tiled writer means writer admission was not observed. Rounds are in ns per row.

| Lane | Expression | Terminal | Rows | CPUs | k | Round 1 | Round 2 | Round 3 | Route |
|---|---|---|---|---|---|---|---|---|---|
| rnx iterator | dot | sum | 10000000 | 1 | 11 | 0.503781 | 0.496115 | 0.507145 | F64X2 (1) |
| rnx today | dot | sum | 10000000 | 1 | 29 | 0.505185 | 0.499644 | 0.505785 | reduce (1) |
| DuckDB | dot | sum | 10000000 | 1 | 12 | 1.30278 | 1.30278 | 1.30278 |  |
| NumPy | dot | sum | 10000000 | 1 | 15 | 1.56594 | 1.56042 | 1.57289 |  |
| NumExpr | dot | sum | 10000000 | 1 | 16 | 1.0249 | 1.01779 | 1.01591 |  |
| Polars | dot | sum | 10000000 | 1 | 20 | 0.838564 | 0.704896 | 0.70395 |  |
| C OpenMP | dot | sum | 10000000 | 1 | 30 | 0.504704 | 0.497609 | 0.512998 |  |
| rnx iterator | dot | collect | 10000000 | 1 | 13 | 1.20521 | 1.2171 | 1.20679 | F64X2 (1) |
| rnx today | dot | collect | 10000000 | 1 | 7 | 2.33634 | 2.34619 | 2.34315 | live writer (1) |
| DuckDB | dot | collect | 10000000 | 1 | 3 | 6.51111 | 6.54444 | 6.48889 |  |
| NumPy | dot | collect | 10000000 | 1 | 13 | 1.1836 | 1.17871 | 1.22041 |  |
| NumExpr | dot | collect | 10000000 | 1 | 12 | 1.34273 | 1.34972 | 1.33716 |  |
| Polars | dot | collect | 10000000 | 1 | 10 | 0.824531 | 0.876544 | 0.832182 |  |
| C OpenMP | dot | collect | 10000000 | 1 | 8 | 2.09128 | 2.04879 | 2.16809 |  |
| rnx iterator | compound | sum | 10000000 | 1 | 27 | 0.543972 | 0.55297 | 0.550929 | F64X2 (1) |
| rnx today | compound | sum | 10000000 | 1 | 6 | 2.8439 | 2.85744 | 2.8433 | live writer (1) → reduce (1) |
| DuckDB | compound | sum | 10000000 | 1 | 9 | 1.8 | 1.8 | 1.8 |  |
| NumPy | compound | sum | 10000000 | 1 | 4 | 3.89794 | 3.83137 | 3.8226 |  |
| NumExpr | compound | sum | 10000000 | 1 | 9 | 1.81429 | 1.84515 | 1.82404 |  |
| Polars | compound | sum | 10000000 | 1 | 10 | 1.62537 | 1.62196 | 1.6305 |  |
| C OpenMP | compound | sum | 10000000 | 1 | 21 | 0.538775 | 0.518696 | 0.534315 |  |
| rnx iterator | compound | collect | 10000000 | 1 | 12 | 1.26235 | 1.26655 | 1.2622 | F64X2 (1) |
| rnx today | compound | collect | 10000000 | 1 | 6 | 2.52139 | 2.5576 | 2.54003 | live writer (1) |
| DuckDB | compound | collect | 10000000 | 1 | 3 | 6.84444 | 6.84444 | 6.85556 |  |
| NumPy | compound | collect | 10000000 | 1 | 5 | 3.4826 | 3.47105 | 3.48442 |  |
| NumExpr | compound | collect | 10000000 | 1 | 8 | 1.9667 | 2.00099 | 2.04689 |  |
| Polars | compound | collect | 10000000 | 1 | 8 | 1.69253 | 1.83928 | 1.83395 |  |
| C OpenMP | compound | collect | 10000000 | 1 | 8 | 2.12903 | 2.20258 | 2.12826 |  |
| rnx iterator | four | sum | 10000000 | 1 | 26 | 0.588702 | 0.586284 | 0.585972 | F64X2 (1) |
| rnx today | four | sum | 10000000 | 1 | 5 | 3.33158 | 3.33234 | 3.32045 | live writer (1) → reduce (1) |
| DuckDB | four | sum | 10000000 | 1 | 7 | 2.4 | 2.4 | 2.4 |  |
| NumPy | four | sum | 10000000 | 1 | 4 | 4.54264 | 4.54545 | 4.44623 |  |
| NumExpr | four | sum | 10000000 | 1 | 6 | 2.93471 | 2.94204 | 2.92801 |  |
| Polars | four | sum | 10000000 | 1 | 8 | 2.0071 | 2.079 | 2.19387 |  |
| C OpenMP | four | sum | 10000000 | 1 | 27 | 0.573721 | 0.576244 | 0.57298 |  |
| rnx iterator | four | collect | 10000000 | 1 | 12 | 1.30175 | 1.30089 | 1.30088 | F64X2 (1) |
| rnx today | four | collect | 10000000 | 1 | 5 | 3.02374 | 3.02226 | 3.02323 | live writer (1) |
| DuckDB | four | collect | 10000000 | 1 | 3 | 7.46667 | 7.43333 | 7.34444 |  |
| NumPy | four | collect | 10000000 | 1 | 4 | 4.23626 | 4.13895 | 4.21365 |  |
| NumExpr | four | collect | 10000000 | 1 | 5 | 3.19125 | 3.18698 | 3.19114 |  |
| Polars | four | collect | 10000000 | 1 | 6 | 2.54471 | 2.53953 | 2.99173 |  |
| C OpenMP | four | collect | 10000000 | 1 | 7 | 2.17683 | 2.16717 | 2.16838 |  |
| rnx iterator | horner | sum | 10000000 | 1 | 20 | 0.759153 | 0.757097 | 0.76026 | F64X2 (1) |
| rnx today | horner | sum | 10000000 | 1 | 4 | 3.78107 | 3.80321 | 3.80968 | live writer (1) → reduce (1) |
| DuckDB | horner | sum | 10000000 | 1 | 5 | 3.4 | 3.39333 | 3.4 |  |
| NumPy | horner | sum | 10000000 | 1 | 2 | 8.48714 | 8.54043 | 8.48272 |  |
| NumExpr | horner | sum | 10000000 | 1 | 4 | 4.79176 | 4.79016 | 4.79625 |  |
| Polars | horner | sum | 10000000 | 1 | 4 | 4.61764 | 4.79741 | 4.92672 |  |
| C OpenMP | horner | sum | 10000000 | 1 | 29 | 0.530608 | 0.556191 | 0.527283 |  |
| rnx iterator | horner | collect | 10000000 | 1 | 12 | 1.31898 | 1.31431 | 1.31136 | F64X2 (1) |
| rnx today | horner | collect | 10000000 | 1 | 5 | 3.48257 | 3.49448 | 3.47994 | live writer (1) |
| DuckDB | horner | collect | 10000000 | 1 | 2 | 8.43333 | 8.25 | 8.73333 |  |
| NumPy | horner | collect | 10000000 | 1 | 2 | 8.15897 | 8.13514 | 8.21911 |  |
| NumExpr | horner | collect | 10000000 | 1 | 3 | 5.03286 | 5.02109 | 5.04469 |  |
| Polars | horner | collect | 10000000 | 1 | 3 | 5.26488 | 5.17756 | 5.21191 |  |
| C OpenMP | horner | collect | 10000000 | 1 | 8 | 2.17362 | 2.18815 | 2.16458 |  |
| rnx iterator | limits | sum | 10000000 | 1 | 9 | 1.72761 | 1.74416 | 1.72654 | F64X2 (1) |
| rnx today | limits | sum | 10000000 | 1 | 3 | 5.69719 | 5.68012 | 5.70846 | live writer (1) → reduce (1) |
| DuckDB | limits | sum | 10000000 | 1 | 3 | 6.2 | 6.24444 | 6.02222 |  |
| NumPy | limits | sum | 10000000 | 1 | 2 | 13.7396 | 13.7559 | 13.5229 |  |
| NumExpr | limits | sum | 10000000 | 1 | 2 | 8.90349 | 8.89071 | 8.85294 |  |
| Polars | limits | sum | 10000000 | 1 | 3 | 7.7064 | 7.40857 | 6.92116 |  |
| C OpenMP | limits | sum | 10000000 | 1 | 17 | 0.963888 | 0.960632 | 0.959353 |  |
| rnx iterator | limits | collect | 10000000 | 1 | 7 | 2.24412 | 2.24841 | 2.23575 | F64X2 (1) |
| rnx today | limits | collect | 10000000 | 1 | 3 | 5.30383 | 5.3519 | 5.36775 | live writer (1) |
| DuckDB | limits | collect | 10000000 | 1 | 2 | 11.4 | 11.1333 | 11.4833 |  |
| NumPy | limits | collect | 10000000 | 1 | 2 | 13.1653 | 13.3293 | 13.4558 |  |
| NumExpr | limits | collect | 10000000 | 1 | 2 | 9.16873 | 9.20732 | 9.13514 |  |
| Polars | limits | collect | 10000000 | 1 | 2 | 12.0298 | 7.76732 | 7.78006 |  |
| C OpenMP | limits | collect | 10000000 | 1 | 6 | 2.55406 | 2.55783 | 2.56582 |  |
| rnx today | sum | kernel | 10000000 | 1 | 52 | 0.302195 | 0.302222 | 0.299853 | reduce (1) |
| DuckDB | sum | kernel | 10000000 | 1 | 22 | 0.70303 | 0.70303 | 0.709091 |  |
| rnx today | dot | kernel | 10000000 | 1 | 38 | 0.503271 | 0.50235 | 0.502317 | reduce (1) |
| DuckDB | dot | kernel | 10000000 | 1 | 12 | 1.3 | 1.30278 | 1.30278 |  |
| rnx today | filtered | kernel | 10000000 | 1 | 21 | 0.737669 | 0.732189 | 0.734741 | filtered loop (1) |
| DuckDB | filtered | kernel | 10000000 | 1 | 12 | 1.35278 | 1.325 | 1.33333 |  |
| rnx today | axpy | kernel | 10000000 | 1 | 9 | 1.65359 | 1.65427 | 1.65115 | live writer (1) |
| DuckDB | axpy | kernel | 10000000 | 1 | 3 | 6.67778 | 6.61111 | 6.76667 |  |
| rnx today | fused | kernel | 10000000 | 1 | 18 | 0.818762 | 0.826223 | 0.821516 | live writer (1) |
| DuckDB | fused | kernel | 10000000 | 1 | 3 | 6.36667 | 6.41111 | 6.44444 |  |
| rnx today | cumsum | kernel | 10000000 | 1 | 23 | 0.668498 | 0.666243 | 0.674122 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 1 | 1 | 155.633 | 155.867 | 156.367 |  |
| rnx iterator | dot | sum | 10000000 | 16 | 73 | 0.214015 | 0.214263 | 0.212823 | F64X2 (8) |
| rnx today | dot | sum | 10000000 | 16 | 71 | 0.213627 | 0.213736 | 0.212304 | reduce (8) |
| DuckDB | dot | sum | 10000000 | 16 | 50 | 0.299333 | 0.301333 | 0.3 |  |
| NumPy | dot | sum | 10000000 | 16 | 10 | 1.57366 | 1.57731 | 1.57388 |  |
| NumExpr | dot | sum | 10000000 | 16 | 15 | 1.01017 | 1.01514 | 1.01809 |  |
| Polars | dot | sum | 10000000 | 16 | 46 | 0.332965 | 0.339708 | 0.336872 |  |
| C OpenMP | dot | sum | 10000000 | 16 | 71 | 0.21469 | 0.2076 | 0.207152 |  |
| rnx iterator | dot | collect | 10000000 | 16 | 15 | 0.945086 | 0.958836 | 0.940785 | F64X2 (8) |
| rnx today | dot | collect | 10000000 | 16 | 12 | 1.20681 | 1.21151 | 1.20398 | parallel writer (8) |
| DuckDB | dot | collect | 10000000 | 16 | 22 | 0.722727 | 0.70303 | 0.751515 |  |
| NumPy | dot | collect | 10000000 | 16 | 13 | 1.22285 | 1.21974 | 1.21632 |  |
| NumExpr | dot | collect | 10000000 | 16 | 13 | 1.17639 | 1.17811 | 1.21166 |  |
| Polars | dot | collect | 10000000 | 16 | 35 | 0.389297 | 0.386081 | 0.383257 |  |
| C OpenMP | dot | collect | 10000000 | 16 | 27 | 0.65241 | 0.650924 | 0.701587 |  |
| rnx iterator | compound | sum | 10000000 | 16 | 61 | 0.212869 | 0.212828 | 0.212203 | F64X2 (8) |
| rnx today | compound | sum | 10000000 | 16 | 11 | 1.32303 | 1.33417 | 1.33937 | parallel writer (8) → reduce (8) |
| DuckDB | compound | sum | 10000000 | 16 | 41 | 0.403252 | 0.4 | 0.4 |  |
| NumPy | compound | sum | 10000000 | 16 | 4 | 3.89035 | 3.86663 | 3.87948 |  |
| NumExpr | compound | sum | 10000000 | 16 | 9 | 1.78879 | 1.79947 | 1.80998 |  |
| Polars | compound | sum | 10000000 | 16 | 21 | 0.798593 | 0.797719 | 0.823918 |  |
| C OpenMP | compound | sum | 10000000 | 16 | 74 | 0.229292 | 0.202328 | 0.206573 |  |
| rnx iterator | compound | collect | 10000000 | 16 | 16 | 0.945222 | 0.949459 | 0.945143 | F64X2 (8) |
| rnx today | compound | collect | 10000000 | 16 | 12 | 1.1965 | 1.21215 | 1.22509 | parallel writer (8) |
| DuckDB | compound | collect | 10000000 | 16 | 18 | 0.796296 | 0.814815 | 0.803704 |  |
| NumPy | compound | collect | 10000000 | 16 | 5 | 3.50815 | 3.52868 | 3.43867 |  |
| NumExpr | compound | collect | 10000000 | 16 | 14 | 1.17083 | 1.17428 | 1.17443 |  |
| Polars | compound | collect | 10000000 | 16 | 16 | 0.901069 | 0.881908 | 0.882431 |  |
| C OpenMP | compound | collect | 10000000 | 16 | 22 | 0.649171 | 0.639146 | 0.68158 |  |
| rnx iterator | four | sum | 10000000 | 16 | 65 | 0.21161 | 0.211559 | 0.210888 | F64X2 (8) |
| rnx today | four | sum | 10000000 | 16 | 12 | 1.35536 | 1.33684 | 1.3452 | parallel writer (8) → reduce (8) |
| DuckDB | four | sum | 10000000 | 16 | 38 | 0.450877 | 0.440351 | 0.455263 |  |
| NumPy | four | sum | 10000000 | 16 | 4 | 4.50345 | 4.49825 | 4.25634 |  |
| NumExpr | four | sum | 10000000 | 16 | 6 | 2.94355 | 2.94191 | 2.92397 |  |
| Polars | four | sum | 10000000 | 16 | 19 | 0.667159 | 0.616234 | 0.72819 |  |
| C OpenMP | four | sum | 10000000 | 16 | 48 | 0.211975 | 0.213309 | 0.206942 |  |
| rnx iterator | four | collect | 10000000 | 16 | 16 | 0.947782 | 0.950278 | 0.945009 | F64X2 (8) |
| rnx today | four | collect | 10000000 | 16 | 12 | 1.22483 | 1.22843 | 1.22137 | parallel writer (8) |
| DuckDB | four | collect | 10000000 | 16 | 18 | 0.903704 | 0.898148 | 0.877778 |  |
| NumPy | four | collect | 10000000 | 16 | 4 | 4.21973 | 4.19715 | 4.18797 |  |
| NumExpr | four | collect | 10000000 | 16 | 14 | 1.11128 | 1.03176 | 1.10799 |  |
| Polars | four | collect | 10000000 | 16 | 19 | 0.691972 | 0.707601 | 0.714802 |  |
| C OpenMP | four | collect | 10000000 | 16 | 27 | 0.641054 | 0.623484 | 0.68138 |  |
| rnx iterator | horner | sum | 10000000 | 16 | 129 | 0.122616 | 0.123094 | 0.1234 | F64X2 (8) |
| rnx today | horner | sum | 10000000 | 16 | 12 | 1.29979 | 1.30537 | 1.29787 | parallel writer (8) → reduce (8) |
| DuckDB | horner | sum | 10000000 | 16 | 27 | 0.602469 | 0.6 | 0.611111 |  |
| NumPy | horner | sum | 10000000 | 16 | 2 | 8.54793 | 8.50812 | 8.581 |  |
| NumExpr | horner | sum | 10000000 | 16 | 4 | 4.8072 | 4.78903 | 4.78239 |  |
| Polars | horner | sum | 10000000 | 16 | 8 | 2.29473 | 2.61428 | 2.36469 |  |
| C OpenMP | horner | sum | 10000000 | 16 | 138 | 0.0917983 | 0.0898255 | 0.094201 |  |
| rnx iterator | horner | collect | 10000000 | 16 | 23 | 0.659702 | 0.643755 | 0.637712 | F64X2 (8) |
| rnx today | horner | collect | 10000000 | 16 | 13 | 1.17784 | 1.16802 | 1.17804 | parallel writer (8) |
| DuckDB | horner | collect | 10000000 | 16 | 16 | 0.995833 | 1 | 1 |  |
| NumPy | horner | collect | 10000000 | 16 | 2 | 8.17146 | 8.15243 | 8.22191 |  |
| NumExpr | horner | collect | 10000000 | 16 | 16 | 1.02438 | 1.01539 | 1.07879 |  |
| Polars | horner | collect | 10000000 | 16 | 7 | 2.30257 | 2.30088 | 2.32791 |  |
| C OpenMP | horner | collect | 10000000 | 16 | 24 | 0.486363 | 0.484799 | 0.517061 |  |
| rnx iterator | limits | sum | 10000000 | 16 | 64 | 0.24544 | 0.24623 | 0.247108 | F64X2 (8) |
| rnx today | limits | sum | 10000000 | 16 | 10 | 1.56419 | 1.54121 | 1.55281 | parallel writer (8) → reduce (8) |
| DuckDB | limits | sum | 10000000 | 16 | 12 | 1.24722 | 1.21667 | 1.30278 |  |
| NumPy | limits | sum | 10000000 | 16 | 2 | 13.7156 | 13.3775 | 13.6386 |  |
| NumExpr | limits | sum | 10000000 | 16 | 2 | 8.46906 | 8.91124 | 8.86762 |  |
| Polars | limits | sum | 10000000 | 16 | 8 | 1.63321 | 1.54456 | 1.63726 |  |
| C OpenMP | limits | sum | 10000000 | 16 | 200 | 0.133592 | 0.136592 | 0.13434 |  |
| rnx iterator | limits | collect | 10000000 | 16 | 23 | 0.639371 | 0.635628 | 0.626974 | F64X2 (8) |
| rnx today | limits | collect | 10000000 | 16 | 11 | 1.4355 | 1.4266 | 1.42998 | parallel writer (8) |
| DuckDB | limits | collect | 10000000 | 16 | 10 | 1.73333 | 1.7 | 1.69333 |  |
| NumPy | limits | collect | 10000000 | 16 | 2 | 13.2198 | 13.2307 | 13.3054 |  |
| NumExpr | limits | collect | 10000000 | 16 | 11 | 1.46668 | 1.44527 | 1.4922 |  |
| Polars | limits | collect | 10000000 | 16 | 9 | 1.66207 | 2.04189 | 1.8412 |  |
| C OpenMP | limits | collect | 10000000 | 16 | 32 | 0.502956 | 0.520379 | 0.668128 |  |
| rnx today | sum | kernel | 10000000 | 16 | 139 | 0.0986994 | 0.0978681 | 0.0984521 | reduce (8) |
| DuckDB | sum | kernel | 10000000 | 16 | 75 | 0.104889 | 0.102222 | 0.104 |  |
| rnx today | dot | kernel | 10000000 | 16 | 66 | 0.212584 | 0.214261 | 0.211974 | reduce (8) |
| DuckDB | dot | kernel | 10000000 | 16 | 50 | 0.302 | 0.3 | 0.3 |  |
| rnx today | filtered | kernel | 10000000 | 16 | 19 | 0.731288 | 0.728814 | 0.730004 | filtered loop (1) |
| DuckDB | filtered | kernel | 10000000 | 16 | 75 | 0.201333 | 0.200444 | 0.204 |  |
| rnx today | axpy | kernel | 10000000 | 16 | 36 | 0.434801 | 0.436593 | 0.436506 | parallel writer (8) |
| DuckDB | axpy | kernel | 10000000 | 16 | 21 | 0.707937 | 0.709524 | 0.720635 |  |
| rnx today | fused | kernel | 10000000 | 16 | 37 | 0.336509 | 0.339272 | 0.338002 | parallel writer (8) |
| DuckDB | fused | kernel | 10000000 | 16 | 22 | 0.727273 | 0.80303 | 0.739394 |  |
| rnx today | cumsum | kernel | 10000000 | 16 | 22 | 0.679095 | 0.657319 | 0.679941 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 16 | 1 | 24.9 | 24.5 | 25.3 |  |
| rnx iterator | dot | sum | 100000000 | 1 | 3 | 0.519738 | 0.520298 | 0.519337 | F64X2 (1) |
| rnx today | dot | sum | 100000000 | 1 | 3 | 0.51829 | 0.519894 | 0.516635 | reduce (1) |
| DuckDB | dot | sum | 100000000 | 1 | 2 | 1.30167 | 1.3 | 1.30333 |  |
| NumPy | dot | sum | 100000000 | 1 | 1 | 1.59364 | 1.5901 | 1.58633 |  |
| NumExpr | dot | sum | 100000000 | 1 | 2 | 1.03037 | 1.02445 | 1.03316 |  |
| Polars | dot | sum | 100000000 | 1 | 3 | 0.700066 | 0.709819 | 0.702772 |  |
| C OpenMP | dot | sum | 100000000 | 1 | 4 | 0.522245 | 0.530362 | 0.52534 |  |
| rnx iterator | dot | collect | 100000000 | 1 | 2 | 1.2049 | 1.20591 | 1.20328 | F64X2 (1) |
| rnx today | dot | collect | 100000000 | 1 | 1 | 2.35139 | 2.34402 | 2.34547 | live writer (1) |
| DuckDB | dot | collect | 100000000 | 1 | 1 | 6.67 | 6.65333 | 6.65333 |  |
| NumPy | dot | collect | 100000000 | 1 | 2 | 1.22677 | 1.23354 | 1.2321 |  |
| NumExpr | dot | collect | 100000000 | 1 | 2 | 1.34315 | 1.32789 | 1.33579 |  |
| Polars | dot | collect | 100000000 | 1 | 2 | 1.27391 | 1.29752 | 1.15754 |  |
| C OpenMP | dot | collect | 100000000 | 1 | 1 | 2.08363 | 2.09739 | 2.12129 |  |
| rnx iterator | compound | sum | 100000000 | 1 | 3 | 0.582017 | 0.574686 | 0.574626 | F64X2 (1) |
| rnx today | compound | sum | 100000000 | 1 | 1 | 2.87393 | 2.87099 | 2.88416 | live writer (1) → reduce (1) |
| DuckDB | compound | sum | 100000000 | 1 | 1 | 1.75667 | 1.75667 | 1.75333 |  |
| NumPy | compound | sum | 100000000 | 1 | 1 | 3.81531 | 3.81531 | 3.81796 |  |
| NumExpr | compound | sum | 100000000 | 1 | 1 | 1.83737 | 1.84132 | 1.8294 |  |
| Polars | compound | sum | 100000000 | 1 | 1 | 1.58488 | 1.56572 | 1.59071 |  |
| C OpenMP | compound | sum | 100000000 | 1 | 3 | 0.536561 | 0.542905 | 0.544519 |  |
| rnx iterator | compound | collect | 100000000 | 1 | 2 | 1.25579 | 1.26288 | 1.25941 | F64X2 (1) |
| rnx today | compound | collect | 100000000 | 1 | 1 | 2.53729 | 2.52805 | 2.54575 | live writer (1) |
| DuckDB | compound | collect | 100000000 | 1 | 1 | 7.03333 | 7.02333 | 7.05667 |  |
| NumPy | compound | collect | 100000000 | 1 | 1 | 3.45108 | 3.46178 | 3.446 |  |
| NumExpr | compound | collect | 100000000 | 1 | 1 | 2.08346 | 2.01165 | 2.08363 |  |
| Polars | compound | collect | 100000000 | 1 | 1 | 2.25799 | 2.32153 | 2.27671 |  |
| C OpenMP | compound | collect | 100000000 | 1 | 1 | 2.14419 | 2.15957 | 2.12013 |  |
| rnx iterator | four | sum | 100000000 | 1 | 3 | 0.603157 | 0.602549 | 0.611021 | F64X2 (1) |
| rnx today | four | sum | 100000000 | 1 | 1 | 3.35142 | 3.35639 | 3.34725 | live writer (1) → reduce (1) |
| DuckDB | four | sum | 100000000 | 1 | 1 | 2.34333 | 2.33333 | 2.33333 |  |
| NumPy | four | sum | 100000000 | 1 | 1 | 4.81029 | 4.81719 | 4.81423 |  |
| NumExpr | four | sum | 100000000 | 1 | 1 | 2.94786 | 2.94737 | 2.948 |  |
| Polars | four | sum | 100000000 | 1 | 1 | 2.4099 | 2.153 | 2.06693 |  |
| C OpenMP | four | sum | 100000000 | 1 | 3 | 0.586478 | 0.606011 | 0.592591 |  |
| rnx iterator | four | collect | 100000000 | 1 | 2 | 1.30017 | 1.30121 | 1.29385 | F64X2 (1) |
| rnx today | four | collect | 100000000 | 1 | 1 | 3.02275 | 3.0252 | 3.0227 | live writer (1) |
| DuckDB | four | collect | 100000000 | 1 | 1 | 7.61 | 7.59 | 7.60333 |  |
| NumPy | four | collect | 100000000 | 1 | 1 | 4.43962 | 4.44569 | 4.44906 |  |
| NumExpr | four | collect | 100000000 | 1 | 1 | 3.16231 | 3.18564 | 3.18927 |  |
| Polars | four | collect | 100000000 | 1 | 1 | 3.09289 | 3.07952 | 3.17004 |  |
| C OpenMP | four | collect | 100000000 | 1 | 1 | 2.1672 | 2.20577 | 2.22555 |  |
| rnx iterator | horner | sum | 100000000 | 1 | 2 | 0.755259 | 0.752758 | 0.752121 | F64X2 (1) |
| rnx today | horner | sum | 100000000 | 1 | 1 | 3.831 | 3.8271 | 3.82523 | live writer (1) → reduce (1) |
| DuckDB | horner | sum | 100000000 | 1 | 1 | 3.34333 | 3.9 | 3.33667 |  |
| NumPy | horner | sum | 100000000 | 1 | 1 | 8.99581 | 9.02535 | 9.02589 |  |
| NumExpr | horner | sum | 100000000 | 1 | 1 | 4.51246 | 4.5114 | 4.81239 |  |
| Polars | horner | sum | 100000000 | 1 | 1 | 4.42736 | 4.76328 | 4.75057 |  |
| C OpenMP | horner | sum | 100000000 | 1 | 3 | 0.54485 | 0.537331 | 0.537531 |  |
| rnx iterator | horner | collect | 100000000 | 1 | 2 | 1.32855 | 1.32828 | 1.32751 | F64X2 (1) |
| rnx today | horner | collect | 100000000 | 1 | 1 | 3.50361 | 3.48812 | 3.50206 | live writer (1) |
| DuckDB | horner | collect | 100000000 | 1 | 1 | 8.71 | 8.72667 | 8.69667 |  |
| NumPy | horner | collect | 100000000 | 1 | 1 | 8.66995 | 8.66877 | 8.66262 |  |
| NumExpr | horner | collect | 100000000 | 1 | 1 | 5.04533 | 5.05794 | 5.04962 |  |
| Polars | horner | collect | 100000000 | 1 | 1 | 5.453 | 5.47819 | 5.41776 |  |
| C OpenMP | horner | collect | 100000000 | 1 | 1 | 2.13265 | 2.15124 | 2.15193 |  |
| rnx iterator | limits | sum | 100000000 | 1 | 1 | 1.7277 | 1.72556 | 1.72579 | F64X2 (1) |
| rnx today | limits | sum | 100000000 | 1 | 1 | 5.70305 | 5.7038 | 5.70409 | live writer (1) → reduce (1) |
| DuckDB | limits | sum | 100000000 | 1 | 1 | 6.6 | 6.43667 | 6.11667 |  |
| NumPy | limits | sum | 100000000 | 1 | 1 | 14.9602 | 14.9423 | 14.9123 |  |
| NumExpr | limits | sum | 100000000 | 1 | 1 | 8.903 | 8.90847 | 8.9133 |  |
| Polars | limits | sum | 100000000 | 1 | 1 | 7.19842 | 6.93407 | 7.4721 |  |
| C OpenMP | limits | sum | 100000000 | 1 | 2 | 0.987263 | 0.971745 | 0.963484 |  |
| rnx iterator | limits | collect | 100000000 | 1 | 1 | 2.2543 | 2.24619 | 2.25724 | F64X2 (1) |
| rnx today | limits | collect | 100000000 | 1 | 1 | 5.37165 | 5.37322 | 5.37137 | live writer (1) |
| DuckDB | limits | collect | 100000000 | 1 | 1 | 11.68 | 11.6833 | 11.2133 |  |
| NumPy | limits | collect | 100000000 | 1 | 1 | 14.6229 | 14.5763 | 14.5272 |  |
| NumExpr | limits | collect | 100000000 | 1 | 1 | 9.16922 | 9.16534 | 9.17967 |  |
| Polars | limits | collect | 100000000 | 1 | 1 | 8.21503 | 8.1871 | 9.12074 |  |
| C OpenMP | limits | collect | 100000000 | 1 | 1 | 2.58398 | 2.56155 | 2.55992 |  |
| rnx today | sum | kernel | 100000000 | 1 | 5 | 0.330443 | 0.330206 | 0.329244 | reduce (1) |
| DuckDB | sum | kernel | 100000000 | 1 | 3 | 0.708889 | 0.7 | 0.706667 |  |
| rnx today | dot | kernel | 100000000 | 1 | 3 | 0.516607 | 0.517477 | 0.514813 | reduce (1) |
| DuckDB | dot | kernel | 100000000 | 1 | 2 | 1.31 | 1.31333 | 1.30167 |  |
| rnx today | filtered | kernel | 100000000 | 1 | 3 | 0.739779 | 0.738848 | 0.736505 | filtered loop (1) |
| DuckDB | filtered | kernel | 100000000 | 1 | 2 | 1.325 | 1.32833 | 1.31833 |  |
| rnx today | axpy | kernel | 100000000 | 1 | 1 | 1.65496 | 1.65486 | 1.65618 | live writer (1) |
| DuckDB | axpy | kernel | 100000000 | 1 | 1 | 6.84667 | 6.83333 | 6.89667 |  |
| rnx today | fused | kernel | 100000000 | 1 | 2 | 0.834036 | 0.836512 | 0.834689 | live writer (1) |
| DuckDB | fused | kernel | 100000000 | 1 | 1 | 6.71333 | 6.65 | 6.63333 |  |
| rnx today | cumsum | kernel | 100000000 | 1 | 3 | 0.680999 | 0.680548 | 0.676643 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 1 | 1 | 173.59 | 173.5 | 174.57 |  |
| rnx iterator | dot | sum | 100000000 | 16 | 7 | 0.236698 | 0.236613 | 0.235807 | F64X2 (8) |
| rnx today | dot | sum | 100000000 | 16 | 7 | 0.235713 | 0.235566 | 0.235813 | reduce (8) |
| DuckDB | dot | sum | 100000000 | 16 | 6 | 0.28 | 0.274444 | 0.271111 |  |
| NumPy | dot | sum | 100000000 | 16 | 1 | 1.58803 | 1.59246 | 1.5959 |  |
| NumExpr | dot | sum | 100000000 | 16 | 2 | 1.03474 | 1.03544 | 1.0517 |  |
| Polars | dot | sum | 100000000 | 16 | 5 | 0.332796 | 0.321688 | 0.334823 |  |
| C OpenMP | dot | sum | 100000000 | 16 | 7 | 0.237618 | 0.244242 | 0.234764 |  |
| rnx iterator | dot | collect | 100000000 | 16 | 2 | 0.952581 | 0.960496 | 0.947258 | F64X2 (8) |
| rnx today | dot | collect | 100000000 | 16 | 2 | 1.25921 | 1.25333 | 1.25883 | parallel writer (8) |
| DuckDB | dot | collect | 100000000 | 16 | 3 | 0.711111 | 0.716667 | 0.717778 |  |
| NumPy | dot | collect | 100000000 | 16 | 2 | 1.23116 | 1.22619 | 1.2265 |  |
| NumExpr | dot | collect | 100000000 | 16 | 4 | 0.501566 | 0.501445 | 0.504986 |  |
| Polars | dot | collect | 100000000 | 16 | 4 | 0.366716 | 0.373047 | 0.373193 |  |
| C OpenMP | dot | collect | 100000000 | 16 | 3 | 0.604817 | 0.585393 | 0.594141 |  |
| rnx iterator | compound | sum | 100000000 | 16 | 7 | 0.234143 | 0.234019 | 0.233907 | F64X2 (8) |
| rnx today | compound | sum | 100000000 | 16 | 2 | 1.38029 | 1.37532 | 1.37453 | parallel writer (8) → reduce (8) |
| DuckDB | compound | sum | 100000000 | 16 | 5 | 0.31 | 0.31 | 0.31 |  |
| NumPy | compound | sum | 100000000 | 16 | 1 | 3.82491 | 3.81208 | 3.83077 |  |
| NumExpr | compound | sum | 100000000 | 16 | 1 | 1.8142 | 1.81173 | 1.81999 |  |
| Polars | compound | sum | 100000000 | 16 | 2 | 0.795729 | 0.81998 | 0.803027 |  |
| C OpenMP | compound | sum | 100000000 | 16 | 7 | 0.245184 | 0.239401 | 0.232835 |  |
| rnx iterator | compound | collect | 100000000 | 16 | 2 | 0.953642 | 0.958254 | 0.948147 | F64X2 (8) |
| rnx today | compound | collect | 100000000 | 16 | 2 | 1.26001 | 1.25855 | 1.25919 | parallel writer (8) |
| DuckDB | compound | collect | 100000000 | 16 | 2 | 0.745 | 0.75 | 0.753333 |  |
| NumPy | compound | collect | 100000000 | 16 | 1 | 3.46181 | 3.4511 | 3.46613 |  |
| NumExpr | compound | collect | 100000000 | 16 | 3 | 0.509724 | 0.514892 | 0.519241 |  |
| Polars | compound | collect | 100000000 | 16 | 2 | 0.877872 | 0.887444 | 0.874137 |  |
| C OpenMP | compound | collect | 100000000 | 16 | 3 | 0.720432 | 0.574628 | 0.629859 |  |
| rnx iterator | four | sum | 100000000 | 16 | 7 | 0.235254 | 0.231399 | 0.231865 | F64X2 (8) |
| rnx today | four | sum | 100000000 | 16 | 2 | 1.37633 | 1.37305 | 1.37178 | parallel writer (8) → reduce (8) |
| DuckDB | four | sum | 100000000 | 16 | 5 | 0.373333 | 0.376 | 0.378 |  |
| NumPy | four | sum | 100000000 | 16 | 1 | 4.81274 | 4.80891 | 4.80364 |  |
| NumExpr | four | sum | 100000000 | 16 | 1 | 2.95026 | 2.94721 | 2.9371 |  |
| Polars | four | sum | 100000000 | 16 | 3 | 0.582076 | 0.600851 | 0.576755 |  |
| C OpenMP | four | sum | 100000000 | 16 | 6 | 0.240564 | 0.236122 | 0.240442 |  |
| rnx iterator | four | collect | 100000000 | 16 | 2 | 0.946349 | 0.951106 | 0.951762 | F64X2 (8) |
| rnx today | four | collect | 100000000 | 16 | 2 | 1.25757 | 1.25621 | 1.26147 | parallel writer (8) |
| DuckDB | four | collect | 100000000 | 16 | 2 | 0.836667 | 0.82 | 0.821667 |  |
| NumPy | four | collect | 100000000 | 16 | 1 | 4.34892 | 4.44278 | 4.4391 |  |
| NumExpr | four | collect | 100000000 | 16 | 3 | 0.556891 | 0.560308 | 0.556353 |  |
| Polars | four | collect | 100000000 | 16 | 3 | 0.666102 | 0.767153 | 0.663855 |  |
| C OpenMP | four | collect | 100000000 | 16 | 3 | 0.55799 | 0.587226 | 0.57403 |  |
| rnx iterator | horner | sum | 100000000 | 16 | 13 | 0.118846 | 0.119191 | 0.119068 | F64X2 (8) |
| rnx today | horner | sum | 100000000 | 16 | 2 | 1.30027 | 1.29741 | 1.29991 | parallel writer (8) → reduce (8) |
| DuckDB | horner | sum | 100000000 | 16 | 4 | 0.495 | 0.4925 | 0.5275 |  |
| NumPy | horner | sum | 100000000 | 16 | 1 | 9.00376 | 9.03351 | 9.03015 |  |
| NumExpr | horner | sum | 100000000 | 16 | 1 | 4.80382 | 4.78133 | 4.81008 |  |
| Polars | horner | sum | 100000000 | 16 | 1 | 2.62974 | 2.58247 | 2.61099 |  |
| C OpenMP | horner | sum | 100000000 | 16 | 11 | 0.122324 | 0.117544 | 0.120786 |  |
| rnx iterator | horner | collect | 100000000 | 16 | 3 | 0.636601 | 0.617585 | 0.62109 | F64X2 (8) |
| rnx today | horner | collect | 100000000 | 16 | 2 | 1.17975 | 1.18205 | 1.18074 | parallel writer (8) |
| DuckDB | horner | collect | 100000000 | 16 | 2 | 0.958333 | 0.925 | 0.946667 |  |
| NumPy | horner | collect | 100000000 | 16 | 1 | 8.68623 | 8.54946 | 8.66962 |  |
| NumExpr | horner | collect | 100000000 | 16 | 3 | 0.743065 | 0.750058 | 0.753138 |  |
| Polars | horner | collect | 100000000 | 16 | 1 | 2.57584 | 2.5727 | 2.55202 |  |
| C OpenMP | horner | collect | 100000000 | 16 | 4 | 0.433181 | 0.445843 | 0.429432 |  |
| rnx iterator | limits | sum | 100000000 | 16 | 7 | 0.233651 | 0.235348 | 0.237059 | F64X2 (8) |
| rnx today | limits | sum | 100000000 | 16 | 1 | 1.53327 | 1.53546 | 1.53491 | parallel writer (8) → reduce (8) |
| DuckDB | limits | sum | 100000000 | 16 | 2 | 1.09333 | 1.11333 | 1.1 |  |
| NumPy | limits | sum | 100000000 | 16 | 1 | 15.0006 | 14.9483 | 14.9327 |  |
| NumExpr | limits | sum | 100000000 | 16 | 1 | 8.90212 | 8.91442 | 9.01741 |  |
| Polars | limits | sum | 100000000 | 16 | 1 | 2.20948 | 1.90886 | 1.85997 |  |
| C OpenMP | limits | sum | 100000000 | 16 | 11 | 0.136024 | 0.13717 | 0.137394 |  |
| rnx iterator | limits | collect | 100000000 | 16 | 3 | 0.6048 | 0.613577 | 0.605123 | F64X2 (8) |
| rnx today | limits | collect | 100000000 | 16 | 2 | 1.41803 | 1.42397 | 1.42172 | parallel writer (8) |
| DuckDB | limits | collect | 100000000 | 16 | 1 | 1.59333 | 1.57667 | 1.60333 |  |
| NumPy | limits | collect | 100000000 | 16 | 1 | 14.5311 | 14.6375 | 14.5697 |  |
| NumExpr | limits | collect | 100000000 | 16 | 2 | 1.31901 | 1.31578 | 1.31747 |  |
| Polars | limits | collect | 100000000 | 16 | 1 | 1.90286 | 1.95369 | 1.90642 |  |
| C OpenMP | limits | collect | 100000000 | 16 | 4 | 0.548493 | 0.432684 | 0.492971 |  |
| rnx today | sum | kernel | 100000000 | 16 | 13 | 0.117737 | 0.11706 | 0.117164 | reduce (8) |
| DuckDB | sum | kernel | 100000000 | 16 | 12 | 0.13 | 0.13 | 0.13 |  |
| rnx today | dot | kernel | 100000000 | 16 | 7 | 0.235144 | 0.235448 | 0.235977 | reduce (8) |
| DuckDB | dot | kernel | 100000000 | 16 | 6 | 0.271111 | 0.277222 | 0.273889 |  |
| rnx today | filtered | kernel | 100000000 | 16 | 3 | 0.739472 | 0.747308 | 0.741021 | filtered loop (1) |
| DuckDB | filtered | kernel | 100000000 | 16 | 9 | 0.180741 | 0.18 | 0.180741 |  |
| rnx today | axpy | kernel | 100000000 | 16 | 4 | 0.463166 | 0.466586 | 0.464299 | parallel writer (8) |
| DuckDB | axpy | kernel | 100000000 | 16 | 3 | 0.725556 | 0.735556 | 0.736667 |  |
| rnx today | fused | kernel | 100000000 | 16 | 5 | 0.354688 | 0.353475 | 0.355483 | parallel writer (8) |
| DuckDB | fused | kernel | 100000000 | 16 | 3 | 0.722222 | 0.732222 | 0.738889 |  |
| rnx today | cumsum | kernel | 100000000 | 16 | 3 | 0.688204 | 0.690987 | 0.685467 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 16 | 1 | 29.8267 | 30.3867 | 30.6833 |  |

