# rnx and DuckDB on Optiplex · 2026-12-16

Published rnx `71a663ae` and DuckDB 2.0.1. Median ns per row over three paired rounds. Lower is faster. A dash flags a nonpositive slope in at least one round. These are descriptive measurements.

## Fusion ladder

![Fusion ladder, 1 CPU](optiplex-fusion-1-2026-12-16-71a663ae.png)

![Fusion ladder, 16 CPUs](optiplex-fusion-16-2026-12-16-71a663ae.png)

### 10M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.5015 | 0.5024 | 1.306 | 1.536 | 1.02 | 0.704 | 0.5215 |
| compound (4) | sum | 0.5525 | 2.833 | 1.8 | 3.867 | 1.82 | 1.622 | 0.5371 |
| four (8) | sum | 0.5914 | 3.369 | 2.4 | 4.541 | 2.935 | 2.169 | 0.5773 |
| horner (16) | sum | 0.7581 | 3.814 | 3.393 | 8.462 | 4.788 | 4.851 | 0.5345 |
| limits (32) | sum | 1.731 | 5.678 | 6.067 | 13.6 | 8.897 | 6.988 | 0.9603 |
| dot (1) | collect | 1.21 | 2.343 | 6.4 | 1.229 | 1.304 | 0.8478 | 2.059 |
| compound (4) | collect | 1.264 | 2.525 | 6.833 | 3.507 | 2.068 | 1.862 | 2.142 |
| four (8) | collect | 1.298 | 3.029 | 7.483 | 4.158 | 3.185 | 2.588 | 2.187 |
| horner (16) | collect | 1.314 | 3.492 | 8.55 | 8.149 | 5.091 | 5.172 | 2.217 |
| limits (32) | collect | 2.245 | 5.356 | 11.15 | 13.24 | 9.17 | 7.893 | 2.571 |

### 10M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.2142 | 0.2141 | 0.3 | 1.58 | 1.007 | 0.3403 | 0.2046 |
| compound (4) | sum | 0.2122 | 1.34 | 0.4009 | 3.892 | 1.804 | 0.8231 | 0.2096 |
| four (8) | sum | 0.2118 | 1.346 | 0.4816 | 4.505 | 2.954 | 0.6521 | 0.2075 |
| horner (16) | sum | 0.1238 | 1.298 | 0.6025 | 8.522 | 4.786 | 2.35 | 0.09367 |
| limits (32) | sum | 0.2464 | 1.546 | 1.318 | 13.61 | 8.869 | 1.519 | 0.1336 |
| dot (1) | collect | 0.9539 | 1.208 | 0.7183 | 1.212 | 1.178 | 0.3906 | 0.6474 |
| compound (4) | collect | 0.9423 | 1.214 | 0.8017 | 3.503 | 1.161 | 0.8825 | 0.6774 |
| four (8) | collect | 0.9453 | 1.222 | 0.8833 | 4.185 | 1.116 | 0.7054 | 0.6396 |
| horner (16) | collect | 0.6595 | 1.185 | 1.002 | 8.238 | 1.029 | 2.309 | 0.5265 |
| limits (32) | collect | 0.6277 | 1.448 | 1.674 | 13.32 | 1.469 | 1.804 | 0.5397 |

### 100M rows · CPU 4

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.5217 | 0.52 | 1.302 | 1.601 | 1.028 | 0.7017 | 0.533 |
| compound (4) | sum | 0.5748 | 2.871 | 1.76 | 3.823 | 1.83 | 1.591 | 0.5348 |
| four (8) | sum | 0.601 | 3.367 | 2.333 | 4.792 | 2.951 | 2.188 | 0.598 |
| horner (16) | sum | 0.7549 | 3.829 | 3.333 | 9.031 | 4.802 | 4.736 | 0.5457 |
| limits (32) | sum | 1.729 | 5.704 | 6.167 | 14.91 | 8.899 | 8.155 | 0.9724 |
| dot (1) | collect | 1.204 | 2.353 | 6.7 | 1.233 | 1.342 | 1.507 | 2.123 |
| compound (4) | collect | 1.26 | 2.545 | 7.043 | 3.454 | 2.034 | 2.312 | 2.162 |
| four (8) | collect | 1.298 | 3.039 | 7.64 | 4.461 | 3.177 | 3.126 | 2.212 |
| horner (16) | collect | 1.331 | 3.503 | 8.697 | 8.69 | 5.11 | 5.433 | 2.16 |
| limits (32) | collect | 2.249 | 5.377 | 11.48 | 14.56 | 9.167 | 8.378 | 2.57 |

### 100M rows · CPUs 0–15

| Expression | End | rnx iterator | rnx today | DuckDB | NumPy | NumExpr | Polars | C OpenMP |
|---|---|---|---|---|---|---|---|---|
| dot (1) | sum | 0.2358 | 0.2359 | 0.2744 | 1.594 | 1.032 | 0.3346 | 0.2381 |
| compound (4) | sum | 0.2345 | 1.377 | 0.31 | 3.83 | 1.83 | 0.8309 | 0.2405 |
| four (8) | sum | 0.2323 | 1.377 | 0.3773 | 4.791 | 2.939 | 0.6114 | 0.2396 |
| horner (16) | sum | 0.1189 | 1.302 | 0.4944 | 8.997 | 4.797 | 2.578 | 0.1188 |
| limits (32) | sum | 0.2359 | 1.541 | 1.115 | 14.97 | 8.93 | 1.805 | 0.1361 |
| dot (1) | collect | 0.9569 | 1.256 | 0.7211 | 1.23 | 0.5025 | 0.369 | 0.583 |
| compound (4) | collect | 0.9405 | 1.262 | 0.75 | 3.46 | 0.5199 | 0.8856 | 0.6409 |
| four (8) | collect | 0.9522 | 1.26 | 0.8333 | 4.446 | 0.5562 | 0.6682 | 0.5958 |
| horner (16) | collect | 0.6423 | 1.188 | 0.93 | 8.681 | 0.7506 | 2.541 | 0.4441 |
| limits (32) | collect | 0.6023 | 1.427 | 1.607 | 14.68 | 1.317 | 1.965 | 0.4952 |

## Six kernels and startup

![Kernel and startup results](optiplex-duckdb-2026-12-16-71a663ae.png)

| Kernel | Rows | CPUs | rnx | DuckDB |
|---|---|---|---|---|
| sum | 10000000 | 1 | 0.3022 | 0.7015 |
| dot | 10000000 | 1 | 0.5009 | 1.311 |
| filtered | 10000000 | 1 | 0.3426 | 1.309 |
| axpy | 10000000 | 1 | 1.661 | 6.711 |
| fused | 10000000 | 1 | 0.8245 | 6.511 |
| cumsum | 10000000 | 1 | 0.6727 | 155.8 |
| sum | 10000000 | 16 | 0.09857 | 0.1041 |
| dot | 10000000 | 16 | 0.2128 | 0.3007 |
| filtered | 10000000 | 16 | 0.09722 | 0.2009 |
| axpy | 10000000 | 16 | 0.4357 | 0.727 |
| fused | 10000000 | 16 | 0.3378 | 0.7397 |
| cumsum | 10000000 | 16 | 0.6897 | 25.13 |
| sum | 100000000 | 1 | 0.3285 | 0.7033 |
| dot | 100000000 | 1 | 0.5173 | 1.313 |
| filtered | 100000000 | 1 | 0.3612 | 1.327 |
| axpy | 100000000 | 1 | 1.655 | 6.853 |
| fused | 100000000 | 1 | 0.8365 | 6.663 |
| cumsum | 100000000 | 1 | 0.6798 | 173.7 |
| sum | 100000000 | 16 | 0.1173 | 0.13 |
| dot | 100000000 | 16 | 0.2354 | 0.2728 |
| filtered | 100000000 | 16 | 0.1134 | 0.1804 |
| axpy | 100000000 | 16 | 0.4654 | 0.7256 |
| fused | 100000000 | 16 | 0.3531 | 0.7278 |
| cumsum | 100000000 | 16 | 0.6863 | 29.67 |

Cold process with warm filesystem cache, CPU 4. Both print 42, rnx from source and DuckDB from SQL. Milliseconds from launch through exit.

| Process | Median ms | All 21 samples in pair order |
|---|---|---|
| rnx today | 6.199 | 6.374, 6.611, 5.871, 6.094, 6.147, 6.889, 5.344, 6.661, 6.085, 5.919, 5.476, 5.878, 6.614, 6.031, 6.325, 6.820, 7.555, 6.199, 6.211, 6.111, 6.231 |
| DuckDB | 22.853 | 23.667, 22.316, 22.234, 22.933, 22.278, 23.484, 22.545, 23.258, 22.960, 21.640, 22.350, 23.553, 22.547, 22.853, 22.406, 23.010, 22.680, 23.369, 23.028, 22.238, 23.059 |

## Thermal throttle counters

Counter increases occurred around 0 of 656 kept sizing launches and 69 of 2010 kept measurement launches including startup. Every kept sample remains in the analysis. A counter increase can reflect other work on a shared core or package. It does not establish that the child ran more slowly.

Each row identifies a process by its monotonic start time in nanoseconds. The last columns list logical CPUs reporting an increase. Several CPUs can report the same event. Startup rounds are one-based pair numbers.

| Start ns | Lane | Expression | Terminal | Rows | CPUs | Round | Passes | Core CPUs | Package CPUs |
|---|---|---|---|---|---|---|---|---|---|
| 10090534456291 | Polars | dot | sum | 10000000 | 16 | 2 | 36 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10099328191535 | NumExpr | horner | collect | 10000000 | 16 | 2 | 64 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10100112164133 | NumExpr | horner | collect | 10000000 | 16 | 2 | 16 | 4, 5 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10118397461918 | C OpenMP | four | collect | 100000000 | 16 | 2 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10129742145463 | rnx today | four | sum | 10000000 | 1 | 2 | 20 | 4 | 4 |
| 10133640669343 | rnx today | compound | sum | 100000000 | 1 | 2 | 4 | 4 | 4 |
| 10181341208215 | rnx today | four | collect | 100000000 | 1 | 2 | 4 | 4 | 4 |
| 10182825607567 | rnx today | four | collect | 100000000 | 1 | 2 | 1 | 4 | 4 |
| 10209341615629 | Polars | compound | collect | 10000000 | 16 | 2 | 17 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10209757444876 | Polars | compound | collect | 10000000 | 16 | 2 | 68 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10456157625719 | rnx today | four | collect | 10000000 | 1 | 2 | 20 | 4 | 4 |
| 10470005414456 | Polars | horner | sum | 100000000 | 16 | 2 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10538818946252 | NumPy | compound | sum | 100000000 | 16 | 2 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10552463602082 | C OpenMP | compound | collect | 100000000 | 16 | 2 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10559286677868 | Polars | four | collect | 10000000 | 16 | 2 | 24 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10579774929531 | Polars | limits | collect | 100000000 | 16 | 2 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10581341491378 | Polars | limits | collect | 100000000 | 16 | 2 | 1 | 4, 5 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10706877850294 | NumExpr | dot | collect | 100000000 | 16 | 2 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10713947389578 | rnx today | compound | collect | 10000000 | 1 | 2 | 6 | 4 | 4 |
| 10714135373363 | rnx today | compound | collect | 10000000 | 1 | 2 | 24 | 4 | 4 |
| 10734635440490 | Polars | compound | collect | 100000000 | 16 | 2 | 2 | 0, 1 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10822546684595 | DuckDB | cumsum | kernel | 100000000 | 16 | 2 | 4 | 0, 1, 4, 5, 6, 7, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10836139048940 | DuckDB | cumsum | kernel | 100000000 | 16 | 2 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10842875391426 | DuckDB | four | collect | 100000000 | 16 | 3 | 8 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10845835289801 | DuckDB | cumsum | kernel | 10000000 | 1 | 3 | 4 | 4 | 4 |
| 10856870578793 | Polars | four | sum | 100000000 | 1 | 3 | 4 | 4 | 4 |
| 10868210898675 | DuckDB | axpy | kernel | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10888947781993 | DuckDB | dot | collect | 100000000 | 16 | 3 | 3 | 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10891141986499 | DuckDB | dot | collect | 100000000 | 16 | 3 | 12 | 0, 1, 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10917161993951 | rnx today | compound | collect | 10000000 | 1 | 3 | 24 | 4 | 4 |
| 10920126660917 | Polars | four | collect | 10000000 | 16 | 3 | 96 | 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 10921067587020 | Polars | four | collect | 10000000 | 16 | 3 | 24 | 4, 5 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11122547121868 | rnx today | four | collect | 100000000 | 1 | 3 | 1 | 4 | 4 |
| 11175900618496 | rnx today | four | sum | 100000000 | 1 | 3 | 4 | 4 | 4 |
| 11196193422029 | Polars | limits | sum | 10000000 | 16 | 3 | 36 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11209846628850 | C OpenMP | four | collect | 100000000 | 16 | 3 | 12 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11229870867833 | NumPy | dot | sum | 10000000 | 16 | 3 | 40 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11234041909860 | NumPy | limits | collect | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11296877560926 | Polars | compound | sum | 100000000 | 16 | 3 | 2 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11298342490114 | Polars | compound | sum | 100000000 | 16 | 3 | 8 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11337044898746 | DuckDB | cumsum | kernel | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11341504171264 | DuckDB | cumsum | kernel | 100000000 | 16 | 3 | 4 | 0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11356635836957 | DuckDB | horner | collect | 100000000 | 16 | 3 | 8 | 0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11358990218011 | rnx today | horner | collect | 10000000 | 16 | 3 | 52 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11360627660319 | Polars | horner | collect | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11362441718270 | Polars | horner | collect | 100000000 | 16 | 3 | 1 | 0, 1, 6, 7, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11363579360934 | Polars | compound | sum | 10000000 | 1 | 3 | 10 | 4 | 4 |
| 11363985040655 | Polars | compound | sum | 10000000 | 1 | 3 | 40 | 4 | 4 |
| 11364960929132 | DuckDB | fused | kernel | 100000000 | 16 | 3 | 12 | 0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11370501543197 | NumPy | dot | collect | 100000000 | 1 | 3 | 8 | 4 | 4 |
| 11374683200207 | DuckDB | cumsum | kernel | 10000000 | 16 | 3 | 4 | 6, 7, 8, 9 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11399475178758 | NumPy | horner | collect | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11447004583603 | C OpenMP | horner | collect | 100000000 | 16 | 3 | 16 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11451404479825 | NumExpr | four | collect | 100000000 | 16 | 3 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11508921964697 | rnx today | compound | collect | 100000000 | 1 | 3 | 1 | 4 | 4 |
| 11509434585936 | rnx today | compound | collect | 100000000 | 1 | 3 | 4 | 4 | 4 |
| 11510797880954 | rnx today | compound | sum | 100000000 | 1 | 3 | 4 | 4 | 4 |
| 11512205859199 | rnx today | compound | sum | 100000000 | 1 | 3 | 1 | 4 | 4 |
| 11526118048332 | C OpenMP | limits | collect | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11528756345289 | Polars | limits | collect | 100000000 | 16 | 3 | 4 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11532267544758 | NumExpr | limits | collect | 10000000 | 16 | 3 | 40 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11540916198535 | Polars | compound | sum | 10000000 | 16 | 3 | 84 | 14, 15 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11541993570313 | Polars | four | sum | 100000000 | 16 | 3 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11594268435757 | rnx today | four | collect | 10000000 | 1 | 3 | 20 | 4 | 4 |
| 11594912842781 | rnx today | four | collect | 10000000 | 1 | 3 | 5 | 4 | 4 |
| 11617076940276 | Polars | horner | sum | 100000000 | 16 | 3 | 1 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |
| 11619660834656 | rnx today | four | sum | 10000000 | 1 | 3 | 20 | 4 | 4 |
| 11620369600255 | rnx today | four | sum | 10000000 | 1 | 3 | 5 | 4 | 4 |
| 11663479301127 | NumExpr | compound | collect | 100000000 | 16 | 3 | 3 | 6, 7 | 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 |

## Host-speed gate

A fixed check of 50,000,000 dependent integer steps runs on CPU 4 before and after every timed pair, in sizing and in measurement. A pair starts after the first check within 1.25 times the fastest check so far or after 24 checks 5 s apart, whichever comes first. Measurement starts from the fastest sizing check. A pair is retaken once unless the checks before and after it were both fast, and the retake is kept. Both attempts remain in the receipts. Startup samples run without the gate.

| Phase | Checks | Slow checks | Fastest ms | Pairs | Retaken | Kept without a fast check on both sides |
|---|---|---|---|---|---|---|
| Sizing | 665 | 0 | 41.58 | 328 | 0 | 0 |
| Measurement | 1977 | 0 | 41.56 | 984 | 0 | 0 |

## Method

Host optiplex, 12th Gen Intel(R) Core(TM) i7-12700K, 7.0.0-48-generic. CPU 4 or logical CPUs 0–15. Package power limits 100 W long term and 100 W short term. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0. Python, NumPy, NumExpr and Polars versions in that order: 3.12.13 2.5.5 2.14.2 2.2.0. Julia was unavailable. 

The five rungs have 1, 4, 8, 16 and 32 arithmetic operations in source, before any optimization. They are a×b, a×b + 0.5×a − b, four maps (a×b+a, v×0.5+1, v×0.75−0.25, v×0.5+2), Horner with coefficients 1 through 9 in descending degree, and four maps adding, subtracting, adding and subtracting eight captures in sequence (0.75, 1.5, 2 through 7). The last returns its input exactly. Inputs a and b are (37i mod 8)×0.5−2 and (11i mod 32)×0.5−8. The six kernels use (37i mod 64)×0.25−8 for a and the same b.

rnx iterator runs a generated F64X2 terminal. The current form uses dot directly for the first sum, otherwise a single while writer into a newly filled array and, for sums, a subsequent array reduction. The six kernels use the sum and dot methods, positive-only filtered sum through x.iter().sum_if(|a| a > 0.0), a cumulative sum loop, independent AXPY into z = b + 0.5×a (no carried mutation), and fused z = a×b+a. Kernel destination buffers are reused by rnx. DuckDB filters with WHERE and uses a Window over ORDER BY i for the cumulative sum. Ordering is included in the query time.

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

Runner 71a663ae75ad2d90d4d2b2b31a96bbc09aaa05aa, SHA-256 fe1e1d6a307260aabaa9b7ab79eee5090f06bcb6b4e023fc303a4db8e7c3e13d. DuckDB v2.0.1 (Cyanoptera) 8d78114e90, SHA-256 47d96c334a04beb3b6b9d6571eb49b97af9f6ab2d4f96d4d8eb9a3f406962117. Freeze 4aa58152f3690a30332894e93e1fcbf35c88f773c4e4ec9589c97b544dc86df9.

## All slopes and witness routes

Each rnx stage shows the number of active participants in the untimed witness. A missing tiled writer means writer admission was not observed. Rounds are in ns per row.

| Lane | Expression | Terminal | Rows | CPUs | k | Round 1 | Round 2 | Round 3 | Route |
|---|---|---|---|---|---|---|---|---|---|
| rnx iterator | dot | sum | 10000000 | 1 | 11 | 0.506004 | 0.501509 | 0.501123 | F64X2 (1) |
| rnx today | dot | sum | 10000000 | 1 | 30 | 0.502404 | 0.508761 | 0.502014 | reduce (1) |
| DuckDB | dot | sum | 10000000 | 1 | 12 | 1.30556 | 1.3 | 1.30556 |  |
| NumPy | dot | sum | 10000000 | 1 | 10 | 1.53492 | 1.53633 | 1.56973 |  |
| NumExpr | dot | sum | 10000000 | 1 | 16 | 1.01857 | 1.02023 | 1.03294 |  |
| Polars | dot | sum | 10000000 | 1 | 21 | 0.810632 | 0.703261 | 0.70401 |  |
| C OpenMP | dot | sum | 10000000 | 1 | 30 | 0.535398 | 0.50397 | 0.521451 |  |
| rnx iterator | dot | collect | 10000000 | 1 | 13 | 1.21001 | 1.21299 | 1.20853 | F64X2 (1) |
| rnx today | dot | collect | 10000000 | 1 | 7 | 2.34308 | 2.34093 | 2.34375 | live writer (1) |
| DuckDB | dot | collect | 10000000 | 1 | 3 | 6.4 | 6.4 | 6.55556 |  |
| NumPy | dot | collect | 10000000 | 1 | 13 | 1.22923 | 1.23644 | 1.19153 |  |
| NumExpr | dot | collect | 10000000 | 1 | 12 | 1.33433 | 1.30281 | 1.30433 |  |
| Polars | dot | collect | 10000000 | 1 | 16 | 0.826589 | 0.84782 | 0.863108 |  |
| C OpenMP | dot | collect | 10000000 | 1 | 8 | 2.04401 | 2.05922 | 2.09255 |  |
| rnx iterator | compound | sum | 10000000 | 1 | 26 | 0.553475 | 0.551851 | 0.552463 | F64X2 (1) |
| rnx today | compound | sum | 10000000 | 1 | 6 | 2.84883 | 2.83343 | 2.82031 | live writer (1) → reduce (1) |
| DuckDB | compound | sum | 10000000 | 1 | 9 | 1.8 | 1.8 | 1.8 |  |
| NumPy | compound | sum | 10000000 | 1 | 4 | 3.89579 | 3.85828 | 3.86728 |  |
| NumExpr | compound | sum | 10000000 | 1 | 9 | 1.82869 | 1.80637 | 1.81982 |  |
| Polars | compound | sum | 10000000 | 1 | 10 | 1.62887 | 1.62232 | 1.61511 |  |
| C OpenMP | compound | sum | 10000000 | 1 | 28 | 0.538138 | 0.526615 | 0.537068 |  |
| rnx iterator | compound | collect | 10000000 | 1 | 12 | 1.26605 | 1.26419 | 1.26186 | F64X2 (1) |
| rnx today | compound | collect | 10000000 | 1 | 6 | 2.51125 | 2.5255 | 2.52799 | live writer (1) |
| DuckDB | compound | collect | 10000000 | 1 | 3 | 6.82222 | 6.83333 | 6.93333 |  |
| NumPy | compound | collect | 10000000 | 1 | 5 | 3.44838 | 3.50712 | 3.52262 |  |
| NumExpr | compound | collect | 10000000 | 1 | 8 | 2.08051 | 2.06796 | 2.02302 |  |
| Polars | compound | collect | 10000000 | 1 | 9 | 1.71278 | 1.88956 | 1.8624 |  |
| C OpenMP | compound | collect | 10000000 | 1 | 8 | 2.14184 | 2.15527 | 2.13735 |  |
| rnx iterator | four | sum | 10000000 | 1 | 25 | 0.591393 | 0.6005 | 0.590981 | F64X2 (1) |
| rnx today | four | sum | 10000000 | 1 | 5 | 3.33126 | 3.37755 | 3.36922 | live writer (1) → reduce (1) |
| DuckDB | four | sum | 10000000 | 1 | 7 | 2.4 | 2.39524 | 2.4 |  |
| NumPy | four | sum | 10000000 | 1 | 4 | 4.59642 | 4.50452 | 4.54067 |  |
| NumExpr | four | sum | 10000000 | 1 | 6 | 2.93548 | 2.93951 | 2.92572 |  |
| Polars | four | sum | 10000000 | 1 | 8 | 2.16765 | 2.16851 | 2.17996 |  |
| C OpenMP | four | sum | 10000000 | 1 | 25 | 0.571418 | 0.586579 | 0.577282 |  |
| rnx iterator | four | collect | 10000000 | 1 | 12 | 1.30035 | 1.29787 | 1.29578 | F64X2 (1) |
| rnx today | four | collect | 10000000 | 1 | 5 | 3.02911 | 3.0132 | 3.03879 | live writer (1) |
| DuckDB | four | collect | 10000000 | 1 | 2 | 7.51667 | 7.38333 | 7.48333 |  |
| NumPy | four | collect | 10000000 | 1 | 4 | 4.13346 | 4.15772 | 4.189 |  |
| NumExpr | four | collect | 10000000 | 1 | 5 | 3.1848 | 3.19443 | 3.17709 |  |
| Polars | four | collect | 10000000 | 1 | 6 | 2.58826 | 2.57459 | 2.95654 |  |
| C OpenMP | four | collect | 10000000 | 1 | 8 | 2.22857 | 2.18255 | 2.18728 |  |
| rnx iterator | horner | sum | 10000000 | 1 | 20 | 0.758143 | 0.754135 | 0.758864 | F64X2 (1) |
| rnx today | horner | sum | 10000000 | 1 | 4 | 3.81764 | 3.80314 | 3.8144 | live writer (1) → reduce (1) |
| DuckDB | horner | sum | 10000000 | 1 | 5 | 3.39333 | 3.4 | 3.39333 |  |
| NumPy | horner | sum | 10000000 | 1 | 2 | 8.54213 | 8.46191 | 8.43754 |  |
| NumExpr | horner | sum | 10000000 | 1 | 4 | 4.78758 | 4.77706 | 4.83117 |  |
| Polars | horner | sum | 10000000 | 1 | 4 | 4.74592 | 4.851 | 4.87283 |  |
| C OpenMP | horner | sum | 10000000 | 1 | 28 | 0.533923 | 0.550876 | 0.534492 |  |
| rnx iterator | horner | collect | 10000000 | 1 | 12 | 1.31563 | 1.31434 | 1.31377 | F64X2 (1) |
| rnx today | horner | collect | 10000000 | 1 | 5 | 3.47789 | 3.49649 | 3.49246 | live writer (1) |
| DuckDB | horner | collect | 10000000 | 1 | 2 | 8.33333 | 8.66667 | 8.55 |  |
| NumPy | horner | collect | 10000000 | 1 | 2 | 8.1489 | 8.11423 | 8.24496 |  |
| NumExpr | horner | collect | 10000000 | 1 | 3 | 5.06992 | 5.09088 | 5.10741 |  |
| Polars | horner | collect | 10000000 | 1 | 3 | 5.16259 | 5.17229 | 5.17552 |  |
| C OpenMP | horner | collect | 10000000 | 1 | 8 | 2.27983 | 2.21656 | 2.19538 |  |
| rnx iterator | limits | sum | 10000000 | 1 | 9 | 1.73311 | 1.72524 | 1.7313 | F64X2 (1) |
| rnx today | limits | sum | 10000000 | 1 | 3 | 5.68697 | 5.65685 | 5.67786 | live writer (1) → reduce (1) |
| DuckDB | limits | sum | 10000000 | 1 | 3 | 6.05556 | 6.06667 | 6.3 |  |
| NumPy | limits | sum | 10000000 | 1 | 2 | 13.6784 | 13.5997 | 13.5066 |  |
| NumExpr | limits | sum | 10000000 | 1 | 2 | 8.91965 | 8.88445 | 8.89747 |  |
| Polars | limits | sum | 10000000 | 1 | 3 | 7.61097 | 6.84331 | 6.98793 |  |
| C OpenMP | limits | sum | 10000000 | 1 | 17 | 0.960269 | 0.9426 | 0.96299 |  |
| rnx iterator | limits | collect | 10000000 | 1 | 7 | 2.248 | 2.24502 | 2.24344 | F64X2 (1) |
| rnx today | limits | collect | 10000000 | 1 | 3 | 5.35084 | 5.35616 | 5.36816 | live writer (1) |
| DuckDB | limits | collect | 10000000 | 1 | 2 | 11.15 | 10.8833 | 11.45 |  |
| NumPy | limits | collect | 10000000 | 1 | 2 | 13.2441 | 13.3969 | 13.2146 |  |
| NumExpr | limits | collect | 10000000 | 1 | 2 | 9.1812 | 9.15559 | 9.17005 |  |
| Polars | limits | collect | 10000000 | 1 | 2 | 12.8139 | 7.75416 | 7.89319 |  |
| C OpenMP | limits | collect | 10000000 | 1 | 6 | 2.54931 | 2.57095 | 2.58767 |  |
| rnx today | sum | kernel | 10000000 | 1 | 50 | 0.300649 | 0.302233 | 0.306206 | reduce (1) |
| DuckDB | sum | kernel | 10000000 | 1 | 22 | 0.701515 | 0.701515 | 0.7 |  |
| rnx today | dot | kernel | 10000000 | 1 | 30 | 0.50093 | 0.498722 | 0.50191 | reduce (1) |
| DuckDB | dot | kernel | 10000000 | 1 | 12 | 1.31111 | 1.31111 | 1.3 |  |
| rnx today | filtered | kernel | 10000000 | 1 | 45 | 0.341704 | 0.34259 | 0.345174 | serial sum_if (1) |
| DuckDB | filtered | kernel | 10000000 | 1 | 11 | 1.32121 | 1.29394 | 1.30909 |  |
| rnx today | axpy | kernel | 10000000 | 1 | 10 | 1.66049 | 1.66083 | 1.679 | live writer (1) |
| DuckDB | axpy | kernel | 10000000 | 1 | 3 | 6.64444 | 6.71111 | 6.71111 |  |
| rnx today | fused | kernel | 10000000 | 1 | 19 | 0.824519 | 0.826554 | 0.823915 | live writer (1) |
| DuckDB | fused | kernel | 10000000 | 1 | 3 | 6.66667 | 6.51111 | 6.47778 |  |
| rnx today | cumsum | kernel | 10000000 | 1 | 23 | 0.67335 | 0.672699 | 0.660036 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 1 | 1 | 155.967 | 155.6 | 155.8 |  |
| rnx iterator | dot | sum | 10000000 | 16 | 67 | 0.213724 | 0.214162 | 0.214162 | F64X2 (8) |
| rnx today | dot | sum | 10000000 | 16 | 69 | 0.213255 | 0.21432 | 0.214095 | reduce (8) |
| DuckDB | dot | sum | 10000000 | 16 | 50 | 0.300667 | 0.3 | 0.299333 |  |
| NumPy | dot | sum | 10000000 | 16 | 10 | 1.5667 | 1.69506 | 1.58019 |  |
| NumExpr | dot | sum | 10000000 | 16 | 14 | 1.00721 | 1.01338 | 1.00366 |  |
| Polars | dot | sum | 10000000 | 16 | 36 | 0.340345 | 0.333545 | 0.3423 |  |
| C OpenMP | dot | sum | 10000000 | 16 | 66 | 0.223792 | 0.204588 | 0.204612 |  |
| rnx iterator | dot | collect | 10000000 | 16 | 15 | 0.953947 | 0.953466 | 0.957712 | F64X2 (8) |
| rnx today | dot | collect | 10000000 | 16 | 13 | 1.21871 | 1.20466 | 1.20828 | parallel writer (8) |
| DuckDB | dot | collect | 10000000 | 16 | 20 | 0.706667 | 0.775 | 0.718333 |  |
| NumPy | dot | collect | 10000000 | 16 | 13 | 1.21239 | 1.2318 | 1.21165 |  |
| NumExpr | dot | collect | 10000000 | 16 | 13 | 1.18398 | 1.17772 | 1.17399 |  |
| Polars | dot | collect | 10000000 | 16 | 40 | 0.390611 | 0.386674 | 0.393912 |  |
| C OpenMP | dot | collect | 10000000 | 16 | 20 | 0.598711 | 0.661438 | 0.647387 |  |
| rnx iterator | compound | sum | 10000000 | 16 | 70 | 0.2121 | 0.212963 | 0.21221 | F64X2 (8) |
| rnx today | compound | sum | 10000000 | 16 | 11 | 1.33988 | 1.33236 | 1.34528 | parallel writer (8) → reduce (8) |
| DuckDB | compound | sum | 10000000 | 16 | 38 | 0.401754 | 0.400877 | 0.400877 |  |
| NumPy | compound | sum | 10000000 | 16 | 4 | 3.89153 | 3.84485 | 3.90124 |  |
| NumExpr | compound | sum | 10000000 | 16 | 8 | 1.81138 | 1.80411 | 1.79639 |  |
| Polars | compound | sum | 10000000 | 16 | 21 | 0.823135 | 0.805679 | 0.858337 |  |
| C OpenMP | compound | sum | 10000000 | 16 | 48 | 0.220628 | 0.201956 | 0.209584 |  |
| rnx iterator | compound | collect | 10000000 | 16 | 16 | 0.943554 | 0.93635 | 0.942342 | F64X2 (8) |
| rnx today | compound | collect | 10000000 | 16 | 12 | 1.21389 | 1.20741 | 1.21546 | parallel writer (8) |
| DuckDB | compound | collect | 10000000 | 16 | 20 | 0.801667 | 0.803333 | 0.801667 |  |
| NumPy | compound | collect | 10000000 | 16 | 5 | 3.54556 | 3.50268 | 3.47659 |  |
| NumExpr | compound | collect | 10000000 | 16 | 13 | 1.15649 | 1.16472 | 1.16054 |  |
| Polars | compound | collect | 10000000 | 16 | 17 | 0.962096 | 0.882463 | 0.86123 |  |
| C OpenMP | compound | collect | 10000000 | 16 | 25 | 0.617782 | 0.677378 | 0.694062 |  |
| rnx iterator | four | sum | 10000000 | 16 | 68 | 0.21058 | 0.211771 | 0.212147 | F64X2 (8) |
| rnx today | four | sum | 10000000 | 16 | 11 | 1.35772 | 1.33136 | 1.34593 | parallel writer (8) → reduce (8) |
| DuckDB | four | sum | 10000000 | 16 | 38 | 0.495614 | 0.450877 | 0.481579 |  |
| NumPy | four | sum | 10000000 | 16 | 4 | 4.4928 | 4.61001 | 4.50453 |  |
| NumExpr | four | sum | 10000000 | 16 | 5 | 2.95816 | 2.95403 | 2.93802 |  |
| Polars | four | sum | 10000000 | 16 | 23 | 0.652087 | 0.619601 | 0.933706 |  |
| C OpenMP | four | sum | 10000000 | 16 | 82 | 0.209545 | 0.206623 | 0.207536 |  |
| rnx iterator | four | collect | 10000000 | 16 | 15 | 0.937994 | 0.95735 | 0.9453 | F64X2 (8) |
| rnx today | four | collect | 10000000 | 16 | 12 | 1.21281 | 1.23162 | 1.22207 | parallel writer (8) |
| DuckDB | four | collect | 10000000 | 16 | 18 | 0.883333 | 0.909259 | 0.864815 |  |
| NumPy | four | collect | 10000000 | 16 | 4 | 4.17649 | 4.19996 | 4.18473 |  |
| NumExpr | four | collect | 10000000 | 16 | 13 | 1.11346 | 1.24161 | 1.11566 |  |
| Polars | four | collect | 10000000 | 16 | 24 | 0.705431 | 0.859782 | 0.700912 |  |
| C OpenMP | four | collect | 10000000 | 16 | 27 | 0.639619 | 0.641557 | 0.639354 |  |
| rnx iterator | horner | sum | 10000000 | 16 | 120 | 0.123836 | 0.124376 | 0.123771 | F64X2 (8) |
| rnx today | horner | sum | 10000000 | 16 | 12 | 1.29455 | 1.29772 | 1.3161 | parallel writer (8) → reduce (8) |
| DuckDB | horner | sum | 10000000 | 16 | 27 | 0.602469 | 0.601235 | 0.7 |  |
| NumPy | horner | sum | 10000000 | 16 | 2 | 8.52248 | 8.45671 | 8.54157 |  |
| NumExpr | horner | sum | 10000000 | 16 | 4 | 4.75783 | 4.78802 | 4.78646 |  |
| Polars | horner | sum | 10000000 | 16 | 7 | 2.23542 | 2.41422 | 2.35025 |  |
| C OpenMP | horner | sum | 10000000 | 16 | 67 | 0.099839 | 0.0936749 | 0.0929006 |  |
| rnx iterator | horner | collect | 10000000 | 16 | 24 | 0.69298 | 0.642062 | 0.659499 | F64X2 (8) |
| rnx today | horner | collect | 10000000 | 16 | 13 | 1.185 | 1.18909 | 1.16805 | parallel writer (8) |
| DuckDB | horner | collect | 10000000 | 16 | 15 | 0.991111 | 1.00222 | 1.00222 |  |
| NumPy | horner | collect | 10000000 | 16 | 2 | 8.19665 | 8.27355 | 8.23823 |  |
| NumExpr | horner | collect | 10000000 | 16 | 16 | 1.02885 | 1.01731 | 1.05872 |  |
| Polars | horner | collect | 10000000 | 16 | 7 | 2.30923 | 2.18885 | 2.34936 |  |
| C OpenMP | horner | collect | 10000000 | 16 | 29 | 0.526475 | 0.528928 | 0.521977 |  |
| rnx iterator | limits | sum | 10000000 | 16 | 56 | 0.246237 | 0.24641 | 0.246565 | F64X2 (8) |
| rnx today | limits | sum | 10000000 | 16 | 10 | 1.55771 | 1.53553 | 1.54606 | parallel writer (8) → reduce (8) |
| DuckDB | limits | sum | 10000000 | 16 | 13 | 1.37949 | 1.23077 | 1.31795 |  |
| NumPy | limits | sum | 10000000 | 16 | 2 | 13.6145 | 13.4591 | 13.7018 |  |
| NumExpr | limits | sum | 10000000 | 16 | 2 | 8.83911 | 8.86896 | 9.45271 |  |
| Polars | limits | sum | 10000000 | 16 | 9 | 1.51862 | 1.40884 | 1.69028 |  |
| C OpenMP | limits | sum | 10000000 | 16 | 104 | 0.130803 | 0.13613 | 0.133629 |  |
| rnx iterator | limits | collect | 10000000 | 16 | 24 | 0.625766 | 0.647955 | 0.62774 | F64X2 (8) |
| rnx today | limits | collect | 10000000 | 16 | 11 | 1.44256 | 1.45372 | 1.44834 | parallel writer (8) |
| DuckDB | limits | collect | 10000000 | 16 | 9 | 1.74444 | 1.67407 | 1.63333 |  |
| NumPy | limits | collect | 10000000 | 16 | 2 | 13.3414 | 13.2236 | 13.3235 |  |
| NumExpr | limits | collect | 10000000 | 16 | 10 | 1.46197 | 1.48554 | 1.46856 |  |
| Polars | limits | collect | 10000000 | 16 | 10 | 1.80428 | 1.95792 | 1.79661 |  |
| C OpenMP | limits | collect | 10000000 | 16 | 23 | 0.539714 | 0.505373 | 0.645352 |  |
| rnx today | sum | kernel | 10000000 | 16 | 148 | 0.0981362 | 0.0989359 | 0.0985679 | reduce (8) |
| DuckDB | sum | kernel | 10000000 | 16 | 90 | 0.104074 | 0.104444 | 0.101481 |  |
| rnx today | dot | kernel | 10000000 | 16 | 68 | 0.212385 | 0.212897 | 0.212824 | reduce (8) |
| DuckDB | dot | kernel | 10000000 | 16 | 50 | 0.300667 | 0.299333 | 0.302 |  |
| rnx today | filtered | kernel | 10000000 | 16 | 135 | 0.0983856 | 0.0972153 | 0.096889 | reduce (8) |
| DuckDB | filtered | kernel | 10000000 | 16 | 75 | 0.200889 | 0.200444 | 0.202222 |  |
| rnx today | axpy | kernel | 10000000 | 16 | 35 | 0.43229 | 0.43574 | 0.43619 | parallel writer (8) |
| DuckDB | axpy | kernel | 10000000 | 16 | 21 | 0.726984 | 0.712698 | 0.731746 |  |
| rnx today | fused | kernel | 10000000 | 16 | 41 | 0.338845 | 0.336279 | 0.337844 | parallel writer (8) |
| DuckDB | fused | kernel | 10000000 | 16 | 21 | 0.726984 | 0.739683 | 0.771429 |  |
| rnx today | cumsum | kernel | 10000000 | 16 | 22 | 0.675495 | 0.689672 | 0.690574 | live writer (1) |
| DuckDB | cumsum | kernel | 10000000 | 16 | 1 | 24.5667 | 25.2 | 25.1333 |  |
| rnx iterator | dot | sum | 100000000 | 1 | 3 | 0.520107 | 0.523559 | 0.521687 | F64X2 (1) |
| rnx today | dot | sum | 100000000 | 1 | 3 | 0.520141 | 0.519976 | 0.514294 | reduce (1) |
| DuckDB | dot | sum | 100000000 | 1 | 2 | 1.30167 | 1.30333 | 1.30167 |  |
| NumPy | dot | sum | 100000000 | 1 | 1 | 1.60055 | 1.60126 | 1.58472 |  |
| NumExpr | dot | sum | 100000000 | 1 | 2 | 1.02916 | 1.01901 | 1.02821 |  |
| Polars | dot | sum | 100000000 | 1 | 3 | 0.693826 | 0.701686 | 0.704329 |  |
| C OpenMP | dot | sum | 100000000 | 1 | 3 | 0.536853 | 0.532958 | 0.515207 |  |
| rnx iterator | dot | collect | 100000000 | 1 | 2 | 1.2043 | 1.20272 | 1.20757 | F64X2 (1) |
| rnx today | dot | collect | 100000000 | 1 | 1 | 2.34676 | 2.35286 | 2.3553 | live writer (1) |
| DuckDB | dot | collect | 100000000 | 1 | 1 | 6.66333 | 6.73 | 6.7 |  |
| NumPy | dot | collect | 100000000 | 1 | 2 | 1.23313 | 1.23249 | 1.23445 |  |
| NumExpr | dot | collect | 100000000 | 1 | 2 | 1.3394 | 1.34304 | 1.34238 |  |
| Polars | dot | collect | 100000000 | 1 | 1 | 1.50709 | 1.41762 | 1.56061 |  |
| C OpenMP | dot | collect | 100000000 | 1 | 1 | 2.11884 | 2.12782 | 2.12281 |  |
| rnx iterator | compound | sum | 100000000 | 1 | 3 | 0.57159 | 0.57588 | 0.574797 | F64X2 (1) |
| rnx today | compound | sum | 100000000 | 1 | 1 | 2.86888 | 2.89375 | 2.87145 | live writer (1) → reduce (1) |
| DuckDB | compound | sum | 100000000 | 1 | 1 | 1.76 | 1.76333 | 1.75667 |  |
| NumPy | compound | sum | 100000000 | 1 | 1 | 3.85654 | 3.80371 | 3.8233 |  |
| NumExpr | compound | sum | 100000000 | 1 | 1 | 1.83594 | 1.83006 | 1.8259 |  |
| Polars | compound | sum | 100000000 | 1 | 1 | 1.59734 | 1.5743 | 1.59149 |  |
| C OpenMP | compound | sum | 100000000 | 1 | 3 | 0.534793 | 0.528539 | 0.550368 |  |
| rnx iterator | compound | collect | 100000000 | 1 | 2 | 1.25947 | 1.26024 | 1.26243 | F64X2 (1) |
| rnx today | compound | collect | 100000000 | 1 | 1 | 2.54496 | 2.52928 | 2.55451 | live writer (1) |
| DuckDB | compound | collect | 100000000 | 1 | 1 | 7.04333 | 7.02667 | 7.04333 |  |
| NumPy | compound | collect | 100000000 | 1 | 1 | 3.43573 | 3.45761 | 3.45439 |  |
| NumExpr | compound | collect | 100000000 | 1 | 1 | 2.01527 | 2.03429 | 2.05755 |  |
| Polars | compound | collect | 100000000 | 1 | 1 | 2.29661 | 2.36795 | 2.31185 |  |
| C OpenMP | compound | collect | 100000000 | 1 | 1 | 2.17149 | 2.16215 | 2.12125 |  |
| rnx iterator | four | sum | 100000000 | 1 | 3 | 0.601049 | 0.609082 | 0.600863 | F64X2 (1) |
| rnx today | four | sum | 100000000 | 1 | 1 | 3.36718 | 3.3737 | 3.36262 | live writer (1) → reduce (1) |
| DuckDB | four | sum | 100000000 | 1 | 1 | 2.33333 | 2.33333 | 2.33333 |  |
| NumPy | four | sum | 100000000 | 1 | 1 | 4.78835 | 4.82451 | 4.7924 |  |
| NumExpr | four | sum | 100000000 | 1 | 1 | 2.95482 | 2.93073 | 2.95102 |  |
| Polars | four | sum | 100000000 | 1 | 1 | 2.41604 | 2.0954 | 2.18769 |  |
| C OpenMP | four | sum | 100000000 | 1 | 3 | 0.606737 | 0.597978 | 0.579882 |  |
| rnx iterator | four | collect | 100000000 | 1 | 2 | 1.30239 | 1.29827 | 1.29435 | F64X2 (1) |
| rnx today | four | collect | 100000000 | 1 | 1 | 3.03897 | 3.06808 | 3.02543 | live writer (1) |
| DuckDB | four | collect | 100000000 | 1 | 1 | 7.65333 | 7.64 | 7.61667 |  |
| NumPy | four | collect | 100000000 | 1 | 1 | 4.46134 | 4.44011 | 4.48335 |  |
| NumExpr | four | collect | 100000000 | 1 | 1 | 3.17724 | 3.1682 | 3.17841 |  |
| Polars | four | collect | 100000000 | 1 | 1 | 3.10843 | 3.12624 | 3.16505 |  |
| C OpenMP | four | collect | 100000000 | 1 | 1 | 2.17255 | 2.21151 | 2.24993 |  |
| rnx iterator | horner | sum | 100000000 | 1 | 2 | 0.757765 | 0.752335 | 0.754863 | F64X2 (1) |
| rnx today | horner | sum | 100000000 | 1 | 1 | 3.82854 | 3.82438 | 3.83315 | live writer (1) → reduce (1) |
| DuckDB | horner | sum | 100000000 | 1 | 1 | 3.35667 | 3.28 | 3.33333 |  |
| NumPy | horner | sum | 100000000 | 1 | 1 | 9.03069 | 9.0277 | 9.03171 |  |
| NumExpr | horner | sum | 100000000 | 1 | 1 | 4.80165 | 4.79948 | 4.80354 |  |
| Polars | horner | sum | 100000000 | 1 | 1 | 4.73624 | 4.48169 | 4.79516 |  |
| C OpenMP | horner | sum | 100000000 | 1 | 3 | 0.545745 | 0.547735 | 0.534645 |  |
| rnx iterator | horner | collect | 100000000 | 1 | 2 | 1.33076 | 1.33753 | 1.32884 | F64X2 (1) |
| rnx today | horner | collect | 100000000 | 1 | 1 | 3.49828 | 3.50335 | 3.50479 | live writer (1) |
| DuckDB | horner | collect | 100000000 | 1 | 1 | 8.70333 | 8.69667 | 8.67333 |  |
| NumPy | horner | collect | 100000000 | 1 | 1 | 8.70157 | 8.69045 | 8.66174 |  |
| NumExpr | horner | collect | 100000000 | 1 | 1 | 5.11 | 5.09339 | 5.11879 |  |
| Polars | horner | collect | 100000000 | 1 | 1 | 5.47648 | 5.41886 | 5.43305 |  |
| C OpenMP | horner | collect | 100000000 | 1 | 1 | 2.15969 | 2.16106 | 2.14732 |  |
| rnx iterator | limits | sum | 100000000 | 1 | 1 | 1.72926 | 1.7287 | 1.73035 | F64X2 (1) |
| rnx today | limits | sum | 100000000 | 1 | 1 | 5.69956 | 5.70387 | 5.70682 | live writer (1) → reduce (1) |
| DuckDB | limits | sum | 100000000 | 1 | 1 | 6.08333 | 6.16667 | 6.19667 |  |
| NumPy | limits | sum | 100000000 | 1 | 1 | 14.8899 | 14.9148 | 14.9476 |  |
| NumExpr | limits | sum | 100000000 | 1 | 1 | 8.89937 | 8.91675 | 8.89862 |  |
| Polars | limits | sum | 100000000 | 1 | 1 | 7.59845 | 8.5431 | 8.15514 |  |
| C OpenMP | limits | sum | 100000000 | 1 | 2 | 0.975663 | 0.972373 | 0.96427 |  |
| rnx iterator | limits | collect | 100000000 | 1 | 1 | 2.24933 | 2.24567 | 2.25222 | F64X2 (1) |
| rnx today | limits | collect | 100000000 | 1 | 1 | 5.37553 | 5.37842 | 5.3773 | live writer (1) |
| DuckDB | limits | collect | 100000000 | 1 | 1 | 11.48 | 11.4233 | 11.5433 |  |
| NumPy | limits | collect | 100000000 | 1 | 1 | 14.5598 | 14.5561 | 14.6248 |  |
| NumExpr | limits | collect | 100000000 | 1 | 1 | 9.16315 | 9.25989 | 9.16704 |  |
| Polars | limits | collect | 100000000 | 1 | 1 | 8.3778 | 8.06332 | 8.48973 |  |
| C OpenMP | limits | collect | 100000000 | 1 | 1 | 2.5697 | 2.59126 | 2.57028 |  |
| rnx today | sum | kernel | 100000000 | 1 | 5 | 0.328512 | 0.329276 | 0.328106 | reduce (1) |
| DuckDB | sum | kernel | 100000000 | 1 | 3 | 0.705556 | 0.701111 | 0.703333 |  |
| rnx today | dot | kernel | 100000000 | 1 | 3 | 0.519073 | 0.515566 | 0.51733 | reduce (1) |
| DuckDB | dot | kernel | 100000000 | 1 | 2 | 1.31333 | 1.31333 | 1.30667 |  |
| rnx today | filtered | kernel | 100000000 | 1 | 5 | 0.360312 | 0.362032 | 0.361244 | serial sum_if (1) |
| DuckDB | filtered | kernel | 100000000 | 1 | 2 | 1.32833 | 1.32167 | 1.32667 |  |
| rnx today | axpy | kernel | 100000000 | 1 | 1 | 1.65585 | 1.65505 | 1.654 | live writer (1) |
| DuckDB | axpy | kernel | 100000000 | 1 | 1 | 6.85 | 6.85333 | 6.92 |  |
| rnx today | fused | kernel | 100000000 | 1 | 2 | 0.83974 | 0.835472 | 0.836519 | live writer (1) |
| DuckDB | fused | kernel | 100000000 | 1 | 1 | 6.66667 | 6.61667 | 6.66333 |  |
| rnx today | cumsum | kernel | 100000000 | 1 | 3 | 0.685335 | 0.678542 | 0.679774 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 1 | 1 | 173.31 | 174.203 | 173.703 |  |
| rnx iterator | dot | sum | 100000000 | 16 | 7 | 0.235623 | 0.235773 | 0.236049 | F64X2 (8) |
| rnx today | dot | sum | 100000000 | 16 | 7 | 0.235222 | 0.235936 | 0.23598 | reduce (8) |
| DuckDB | dot | sum | 100000000 | 16 | 6 | 0.28 | 0.274444 | 0.272778 |  |
| NumPy | dot | sum | 100000000 | 16 | 1 | 1.58968 | 1.59412 | 1.59785 |  |
| NumExpr | dot | sum | 100000000 | 16 | 2 | 1.03418 | 1.03201 | 0.987798 |  |
| Polars | dot | sum | 100000000 | 16 | 5 | 0.333439 | 0.340251 | 0.334572 |  |
| C OpenMP | dot | sum | 100000000 | 16 | 8 | 0.238062 | 0.239656 | 0.237966 |  |
| rnx iterator | dot | collect | 100000000 | 16 | 2 | 0.956945 | 0.96393 | 0.952489 | F64X2 (8) |
| rnx today | dot | collect | 100000000 | 16 | 2 | 1.25504 | 1.2556 | 1.25837 | parallel writer (8) |
| DuckDB | dot | collect | 100000000 | 16 | 3 | 0.715556 | 0.721111 | 0.731111 |  |
| NumPy | dot | collect | 100000000 | 16 | 2 | 1.23277 | 1.23037 | 1.22861 |  |
| NumExpr | dot | collect | 100000000 | 16 | 3 | 0.50289 | 0.49838 | 0.502487 |  |
| Polars | dot | collect | 100000000 | 16 | 4 | 0.367698 | 0.368974 | 0.372623 |  |
| C OpenMP | dot | collect | 100000000 | 16 | 3 | 0.627127 | 0.581701 | 0.583042 |  |
| rnx iterator | compound | sum | 100000000 | 16 | 7 | 0.234942 | 0.233423 | 0.234512 | F64X2 (8) |
| rnx today | compound | sum | 100000000 | 16 | 2 | 1.37153 | 1.37663 | 1.38269 | parallel writer (8) → reduce (8) |
| DuckDB | compound | sum | 100000000 | 16 | 5 | 0.31 | 0.31 | 0.31 |  |
| NumPy | compound | sum | 100000000 | 16 | 1 | 3.83347 | 3.81896 | 3.83017 |  |
| NumExpr | compound | sum | 100000000 | 16 | 1 | 1.83048 | 1.82647 | 1.84685 |  |
| Polars | compound | sum | 100000000 | 16 | 2 | 0.830853 | 0.80125 | 0.844249 |  |
| C OpenMP | compound | sum | 100000000 | 16 | 6 | 0.240506 | 0.241347 | 0.236472 |  |
| rnx iterator | compound | collect | 100000000 | 16 | 2 | 0.954984 | 0.940521 | 0.935179 | F64X2 (8) |
| rnx today | compound | collect | 100000000 | 16 | 2 | 1.26014 | 1.26527 | 1.26208 | parallel writer (8) |
| DuckDB | compound | collect | 100000000 | 16 | 2 | 0.746667 | 0.758333 | 0.75 |  |
| NumPy | compound | collect | 100000000 | 16 | 1 | 3.45364 | 3.46022 | 3.46573 |  |
| NumExpr | compound | collect | 100000000 | 16 | 3 | 0.539568 | 0.517767 | 0.519878 |  |
| Polars | compound | collect | 100000000 | 16 | 2 | 0.885573 | 0.898981 | 0.864605 |  |
| C OpenMP | compound | collect | 100000000 | 16 | 3 | 0.682912 | 0.606799 | 0.640937 |  |
| rnx iterator | four | sum | 100000000 | 16 | 7 | 0.233205 | 0.23229 | 0.231121 | F64X2 (8) |
| rnx today | four | sum | 100000000 | 16 | 2 | 1.3792 | 1.37589 | 1.37711 | parallel writer (8) → reduce (8) |
| DuckDB | four | sum | 100000000 | 16 | 5 | 0.375333 | 0.377333 | 0.378 |  |
| NumPy | four | sum | 100000000 | 16 | 1 | 4.79067 | 4.78502 | 4.81206 |  |
| NumExpr | four | sum | 100000000 | 16 | 1 | 2.93874 | 2.9463 | 2.93228 |  |
| Polars | four | sum | 100000000 | 16 | 3 | 0.611167 | 0.6553 | 0.611427 |  |
| C OpenMP | four | sum | 100000000 | 16 | 7 | 0.241427 | 0.238667 | 0.239574 |  |
| rnx iterator | four | collect | 100000000 | 16 | 2 | 0.952176 | 0.949683 | 0.953602 | F64X2 (8) |
| rnx today | four | collect | 100000000 | 16 | 2 | 1.25992 | 1.25784 | 1.2602 | parallel writer (8) |
| DuckDB | four | collect | 100000000 | 16 | 2 | 0.845 | 0.823333 | 0.833333 |  |
| NumPy | four | collect | 100000000 | 16 | 1 | 4.43616 | 4.4456 | 4.45348 |  |
| NumExpr | four | collect | 100000000 | 16 | 3 | 0.556194 | 0.542674 | 0.558679 |  |
| Polars | four | collect | 100000000 | 16 | 2 | 0.668236 | 0.762139 | 0.662413 |  |
| C OpenMP | four | collect | 100000000 | 16 | 3 | 0.595837 | 0.62334 | 0.56665 |  |
| rnx iterator | horner | sum | 100000000 | 16 | 13 | 0.118926 | 0.119218 | 0.118603 | F64X2 (8) |
| rnx today | horner | sum | 100000000 | 16 | 2 | 1.30139 | 1.30151 | 1.30608 | parallel writer (8) → reduce (8) |
| DuckDB | horner | sum | 100000000 | 16 | 3 | 0.494444 | 0.52 | 0.492222 |  |
| NumPy | horner | sum | 100000000 | 16 | 1 | 9.04424 | 8.99675 | 8.96478 |  |
| NumExpr | horner | sum | 100000000 | 16 | 1 | 4.80561 | 4.79705 | 4.50042 |  |
| Polars | horner | sum | 100000000 | 16 | 1 | 2.67351 | 2.57816 | 2.56965 |  |
| C OpenMP | horner | sum | 100000000 | 16 | 12 | 0.117921 | 0.118971 | 0.118799 |  |
| rnx iterator | horner | collect | 100000000 | 16 | 3 | 0.642861 | 0.63035 | 0.642301 | F64X2 (8) |
| rnx today | horner | collect | 100000000 | 16 | 2 | 1.18806 | 1.18768 | 1.19141 | parallel writer (8) |
| DuckDB | horner | collect | 100000000 | 16 | 2 | 0.938333 | 0.93 | 0.926667 |  |
| NumPy | horner | collect | 100000000 | 16 | 1 | 8.68127 | 8.66823 | 8.68549 |  |
| NumExpr | horner | collect | 100000000 | 16 | 3 | 0.740716 | 0.750572 | 0.754733 |  |
| Polars | horner | collect | 100000000 | 16 | 1 | 2.47085 | 2.54053 | 2.54205 |  |
| C OpenMP | horner | collect | 100000000 | 16 | 4 | 0.444111 | 0.466779 | 0.438922 |  |
| rnx iterator | limits | sum | 100000000 | 16 | 7 | 0.233179 | 0.235926 | 0.237389 | F64X2 (8) |
| rnx today | limits | sum | 100000000 | 16 | 1 | 1.51798 | 1.54098 | 1.54677 | parallel writer (8) → reduce (8) |
| DuckDB | limits | sum | 100000000 | 16 | 2 | 1.115 | 1.12333 | 1.07333 |  |
| NumPy | limits | sum | 100000000 | 16 | 1 | 14.9669 | 14.9057 | 15.0343 |  |
| NumExpr | limits | sum | 100000000 | 16 | 1 | 8.93001 | 9.03401 | 8.91183 |  |
| Polars | limits | sum | 100000000 | 16 | 1 | 2.08695 | 1.74239 | 1.80528 |  |
| C OpenMP | limits | sum | 100000000 | 16 | 12 | 0.138135 | 0.13611 | 0.133328 |  |
| rnx iterator | limits | collect | 100000000 | 16 | 3 | 0.616678 | 0.60234 | 0.600582 | F64X2 (8) |
| rnx today | limits | collect | 100000000 | 16 | 2 | 1.42712 | 1.42172 | 1.42988 | parallel writer (8) |
| DuckDB | limits | collect | 100000000 | 16 | 1 | 1.60667 | 1.60667 | 1.57667 |  |
| NumPy | limits | collect | 100000000 | 16 | 1 | 14.676 | 14.7055 | 14.5948 |  |
| NumExpr | limits | collect | 100000000 | 16 | 2 | 1.36623 | 1.31723 | 1.26414 |  |
| Polars | limits | collect | 100000000 | 16 | 1 | 1.94744 | 1.96471 | 2.12099 |  |
| C OpenMP | limits | collect | 100000000 | 16 | 4 | 0.494176 | 0.504601 | 0.49518 |  |
| rnx today | sum | kernel | 100000000 | 16 | 13 | 0.117712 | 0.117275 | 0.116963 | reduce (8) |
| DuckDB | sum | kernel | 100000000 | 16 | 12 | 0.13 | 0.13 | 0.130278 |  |
| rnx today | dot | kernel | 100000000 | 16 | 7 | 0.238073 | 0.235387 | 0.235331 | reduce (8) |
| DuckDB | dot | kernel | 100000000 | 16 | 6 | 0.272778 | 0.27 | 0.280556 |  |
| rnx today | filtered | kernel | 100000000 | 16 | 14 | 0.113662 | 0.113431 | 0.112756 | reduce (8) |
| DuckDB | filtered | kernel | 100000000 | 16 | 9 | 0.18037 | 0.18037 | 0.18 |  |
| rnx today | axpy | kernel | 100000000 | 16 | 4 | 0.465063 | 0.465353 | 0.465806 | parallel writer (8) |
| DuckDB | axpy | kernel | 100000000 | 16 | 3 | 0.73 | 0.717778 | 0.725556 |  |
| rnx today | fused | kernel | 100000000 | 16 | 5 | 0.354506 | 0.353051 | 0.352066 | parallel writer (8) |
| DuckDB | fused | kernel | 100000000 | 16 | 3 | 0.727778 | 0.724444 | 0.747778 |  |
| rnx today | cumsum | kernel | 100000000 | 16 | 3 | 0.68973 | 0.686038 | 0.68627 | live writer (1) |
| DuckDB | cumsum | kernel | 100000000 | 16 | 1 | 29.6067 | 29.6667 | 30.2 |  |

