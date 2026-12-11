# Streaming memory bandwidth on strix, 2026-12-10

Host strix: Intel Core i9-14900K (8 P-cores, 16 E-cores, 36 MiB L3), 128 GB RAM, Linux 7.0.0-31, gcc 15.2.0 at `-O2`. Transparent huge pages are madvise-only and the probe does not advise, so it runs on 4 KiB pages. The host was idle (load average 0.02) and no other benchmark ran.

`scripts/bw_probe/bw.c` times three streaming F64 kernels with plain SSE2: `axpy` (`y[i] += 0.5 * x[i]`, in place), `fused` (`z[i] = x[i] * y[i] + x[i]`) and `fill` (`z[i] = 0.5`). The `_nt` variants store with `movntpd`, which skips the read of the destination line before writing it. Arrays are 64-byte aligned and split evenly across threads, each thread pinned and first-touching its own part. Each row is the slowest thread's best of five passes after one warm-up pass. `bash scripts/bw_probe/run.sh` reproduces the table: one thread is P-core CPU 4, the core rnx scores on; two, four and eight threads are one per P-core; 24 adds all 16 E-cores.

GB/s counts the bytes a pass moves through memory, including the read before each ordinary store: 24 per element for `axpy`, 32 for `fused`, 24 for `fused_nt`, 16 for `fill` and 8 for `fill_nt`. Where a row exceeds the DRAM ceiling at 10,000,000 elements, part of the data was still in L3; ns per element is the comparable column.

| Kernel | Elements | Threads | ns/element | GB/s |
|---|---|---|---|---|
| axpy | 10,000,000 | 1 | 0.627 | 38.3 |
| axpy | 10,000,000 | 2 | 0.404 | 59.4 |
| axpy | 10,000,000 | 4 | 0.367 | 65.4 |
| axpy | 10,000,000 | 8 | 0.333 | 72.1 |
| axpy | 9,999,936 | 24 | 0.368 | 65.2 |
| fused | 10,000,000 | 1 | 0.877 | 36.5 |
| fused | 10,000,000 | 2 | 0.579 | 55.3 |
| fused | 10,000,000 | 4 | 0.411 | 77.8 |
| fused | 10,000,000 | 8 | 0.366 | 87.4 |
| fused | 9,999,936 | 24 | 0.502 | 63.7 |
| fused_nt | 10,000,000 | 1 | 0.699 | 34.3 |
| fused_nt | 10,000,000 | 2 | 0.427 | 56.2 |
| fused_nt | 10,000,000 | 4 | 0.390 | 61.6 |
| fused_nt | 10,000,000 | 8 | 0.359 | 66.9 |
| fused_nt | 9,999,936 | 24 | 0.407 | 58.9 |
| fill | 10,000,000 | 1 | 0.437 | 36.6 |
| fill | 10,000,000 | 2 | 0.212 | 75.3 |
| fill | 10,000,000 | 4 | 0.175 | 91.4 |
| fill | 10,000,000 | 8 | 0.129 | 124.3 |
| fill | 9,999,936 | 24 | 0.131 | 121.8 |
| fill_nt | 10,000,000 | 1 | 0.143 | 56.1 |
| fill_nt | 10,000,000 | 2 | 0.127 | 63.1 |
| fill_nt | 10,000,000 | 4 | 0.128 | 62.6 |
| fill_nt | 10,000,000 | 8 | 0.124 | 64.8 |
| fill_nt | 9,999,936 | 24 | 0.108 | 74.2 |
| axpy | 100,000,000 | 1 | 0.594 | 40.4 |
| axpy | 100,000,000 | 2 | 0.444 | 54.1 |
| axpy | 100,000,000 | 4 | 0.427 | 56.3 |
| axpy | 100,000,000 | 8 | 0.403 | 59.6 |
| axpy | 99,999,936 | 24 | 0.416 | 57.7 |
| fused | 100,000,000 | 1 | 0.795 | 40.2 |
| fused | 100,000,000 | 2 | 0.604 | 53.0 |
| fused | 100,000,000 | 4 | 0.445 | 71.9 |
| fused | 100,000,000 | 8 | 0.410 | 78.1 |
| fused | 99,999,936 | 24 | 0.509 | 62.9 |
| fused_nt | 100,000,000 | 1 | 0.699 | 34.3 |
| fused_nt | 100,000,000 | 2 | 0.448 | 53.6 |
| fused_nt | 100,000,000 | 4 | 0.434 | 55.3 |
| fused_nt | 100,000,000 | 8 | 0.408 | 58.9 |
| fused_nt | 99,999,936 | 24 | 0.419 | 57.3 |
| fill | 100,000,000 | 1 | 0.443 | 36.1 |
| fill | 100,000,000 | 2 | 0.297 | 53.9 |
| fill | 100,000,000 | 4 | 0.210 | 76.0 |
| fill | 100,000,000 | 8 | 0.201 | 79.5 |
| fill | 99,999,936 | 24 | 0.243 | 65.9 |
| fill_nt | 100,000,000 | 1 | 0.138 | 58.1 |
| fill_nt | 100,000,000 | 2 | 0.132 | 60.4 |
| fill_nt | 100,000,000 | 4 | 0.132 | 60.4 |
| fill_nt | 100,000,000 | 8 | 0.131 | 61.0 |
| fill_nt | 99,999,936 | 24 | 0.131 | 61.2 |

## Reading

1. One P-core streams about 34 to 40 GB/s. At 10,000,000 elements plain C runs `axpy` at 0.627 ns per element and `fused` at 0.877. rnx at a49bd309 (ADR 0435) runs `axpy` at 0.793 on the same core, so about a fifth of its time there is not the memory ceiling; the ADR 0436 prototype runs `fused` near 0.95. The rnx figures are crumble slopes, not this probe, so the comparison is approximate.
2. Skipping the read before the store saves the most on one core: `fused` drops from 0.877 to 0.699 ns per element at 10,000,000 and from 0.795 to 0.699 at 100,000,000, and `fill` drops from about 0.44 to 0.14. With eight P-cores `fused` gains nothing (0.410 against 0.408 at 100,000,000) because the bus is already saturated, while `fill` still drops from 0.201 to 0.131.
3. Eight P-cores make `axpy` 1.5 and `fused` 1.9 times faster than one at 100,000,000 elements; adding the E-cores is slower than eight P-cores alone.
