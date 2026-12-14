# Streaming memory bandwidth on optiplex, 2026-12-13

Host optiplex: 12th Gen Intel Core i7-12700K (8 physical P-cores, 16 logical CPUs `0-15`, no E-cores online, 25 MiB L3), 61 GiB RAM, Linux 7.0.0-48-generic, gcc 15.2.0 at `-O2`. Transparent huge pages are `madvise`-only and the probe does not advise, so it runs on 4 KiB pages.

`scripts/bw_probe/bw.c` times three streaming F64 kernels with plain SSE2: `axpy` (`y[i] += 0.5 * x[i]`, in place), `fused` (`z[i] = x[i] * y[i] + x[i]`) and `fill` (`z[i] = 0.5`). The `_nt` variants store with `movntpd`, which skips the read of the destination line before writing it. Arrays are 64-byte aligned and split evenly across threads, each thread pinned and first-touching its own part. Each row is the slowest thread's best of five passes after one warm-up pass. One thread is CPU 4; two threads are CPUs `4,6`; four are `0,2,4,6`; eight are one per physical P-core (`0,2,4,6,8,10,12,14`); sixteen are all logical CPUs (`0-15`).

GB/s counts the bytes a pass moves through memory, including the read before each ordinary store: 24 per element for `axpy`, 32 for `fused`, 24 for `fused_nt`, 16 for `fill` and 8 for `fill_nt`. Where a row exceeds the DRAM ceiling at 10,000,000 elements, part of the data stayed in L3; ns per element is the comparable column.

| Kernel | Elements | Threads | ns/element | GB/s |
|---|---|---:|---:|---:|
| axpy | 10,000,000 | 1 | 0.628 | 38.2 |
| axpy | 10,000,000 | 2 | 0.423 | 56.7 |
| axpy | 10,000,000 | 4 | 0.345 | 69.7 |
| axpy | 10,000,000 | 8 | 0.306 | 78.5 |
| axpy | 10,000,000 | 16 | 0.312 | 76.9 |
| fused | 10,000,000 | 1 | 0.831 | 38.5 |
| fused | 10,000,000 | 2 | 0.587 | 54.5 |
| fused | 10,000,000 | 4 | 0.375 | 85.3 |
| fused | 10,000,000 | 8 | 0.326 | 98.1 |
| fused | 10,000,000 | 16 | 0.330 | 96.8 |
| fused_nt | 10,000,000 | 1 | 0.696 | 34.5 |
| fused_nt | 10,000,000 | 2 | 0.446 | 53.8 |
| fused_nt | 10,000,000 | 4 | 0.357 | 67.3 |
| fused_nt | 10,000,000 | 8 | 0.321 | 74.7 |
| fused_nt | 10,000,000 | 16 | 0.323 | 74.4 |
| fill | 10,000,000 | 1 | 0.458 | 35.0 |
| fill | 10,000,000 | 2 | 0.274 | 58.3 |
| fill | 10,000,000 | 4 | 0.167 | 95.9 |
| fill | 10,000,000 | 8 | 0.136 | 117.5 |
| fill | 10,000,000 | 16 | 0.132 | 121.1 |
| fill_nt | 10,000,000 | 1 | 0.138 | 58.2 |
| fill_nt | 10,000,000 | 2 | 0.107 | 74.7 |
| fill_nt | 10,000,000 | 4 | 0.108 | 73.9 |
| fill_nt | 10,000,000 | 8 | 0.112 | 71.4 |
| fill_nt | 10,000,000 | 16 | 0.106 | 75.6 |
| axpy | 100,000,000 | 1 | 0.634 | 37.9 |
| axpy | 100,000,000 | 2 | 0.441 | 54.5 |
| axpy | 100,000,000 | 4 | 0.379 | 63.3 |
| axpy | 100,000,000 | 8 | 0.348 | 69.0 |
| axpy | 100,000,000 | 16 | 0.351 | 68.4 |
| fused | 100,000,000 | 1 | 0.817 | 39.2 |
| fused | 100,000,000 | 2 | 0.601 | 53.2 |
| fused | 100,000,000 | 4 | 0.397 | 80.7 |
| fused | 100,000,000 | 8 | 0.354 | 90.4 |
| fused | 100,000,000 | 16 | 0.356 | 90.0 |
| fused_nt | 100,000,000 | 1 | 0.692 | 34.7 |
| fused_nt | 100,000,000 | 2 | 0.456 | 52.6 |
| fused_nt | 100,000,000 | 4 | 0.377 | 63.7 |
| fused_nt | 100,000,000 | 8 | 0.349 | 68.8 |
| fused_nt | 100,000,000 | 16 | 0.352 | 68.1 |
| fill | 100,000,000 | 1 | 0.476 | 33.6 |
| fill | 100,000,000 | 2 | 0.297 | 53.9 |
| fill | 100,000,000 | 4 | 0.178 | 90.0 |
| fill | 100,000,000 | 8 | 0.162 | 98.9 |
| fill | 100,000,000 | 16 | 0.161 | 99.1 |
| fill_nt | 100,000,000 | 1 | 0.138 | 58.0 |
| fill_nt | 100,000,000 | 2 | 0.114 | 70.1 |
| fill_nt | 100,000,000 | 4 | 0.115 | 69.4 |
| fill_nt | 100,000,000 | 8 | 0.115 | 69.7 |
| fill_nt | 100,000,000 | 16 | 0.115 | 69.3 |

At 100,000,000 elements, one P-core reaches 38–39 GB/s on `axpy` and `fused`, and eight physical P-cores reach 69 GB/s (`axpy`, 1.82×) and 90 GB/s (`fused`, 2.31×), with `fill_nt` saturating near 70 GB/s at two cores. Adding SMT siblings (16 logical CPUs) matches 8 physical cores within 1% because no E-cores are online.
