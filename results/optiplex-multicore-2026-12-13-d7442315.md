# Multi-core sum and dot · 2026-12-13 · rnx `d7442315`

Host optiplex, 12th Gen Intel(R) Core(TM) i7-12700K. rune 0.15.0 (monorepo d7442315419980a9e91a6f89cbe9ecf4a29877fd; engine 6f6d6d9bf29a3c231a0718da7dd42021f2aa3375; dirty=false). Python 3.12.13 numpy 2.5.5 pyarrow 26.0.1 polars 2.2.0. gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0.

Multi-core rows run under CPUs 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15 (16 logical CPUs) with each library's default thread count; rows marked one CPU run under CPU 4. rnx calls `x.sum()` and `x.dot(y)` on packed `std::num::Array` inputs; numpy, pyarrow and polars use their own sum and dot; C OpenMP is an OpenMP SIMD reduction and C SIMD the crumble's `-O3 -march=native -ffast-math` loop. Values are **ns per element**, the median over 7 rounds of the slope between k and 4k passes in the same round, every process in a seeded shuffled order each round. Lower is faster. Every output equals passes times the scalar C total.

## 10,000,000 elements

| Contender | sum | dot | sum spread | dot spread |
|---|---:|---:|---:|---:|
| rnx | 0.098 | 0.214 | 1.2% | 1.1% |
| rnx, one CPU | 0.303 | 0.503 | 1.0% | 2.0% |
| numpy | 0.339 | 0.208 | 0.8% | 2.7% |
| pyarrow | 0.367 | 1.11 | 3.1% | 1.4% |
| polars | 0.238 | 1.03 | 0.7% | 2.5% |
| C OpenMP | 0.088 | 0.211 | 1.4% | 3.7% |
| C SIMD, one CPU | 0.335 | 0.521 | 4.1% | 6.3% |

rnx on the mask against rnx on one CPU: sum 3.08×, dot 2.36×.

## 100,000,000 elements

| Contender | sum | dot | sum spread | dot spread |
|---|---:|---:|---:|---:|
| rnx | 0.117 | 0.236 | 0.5% | 0.9% |
| rnx, one CPU | 0.329 | 0.519 | 0.6% | 1.3% |
| numpy | 0.359 | 0.238 | 0.4% | 1.3% |
| pyarrow | 0.381 | 1.16 | 0.8% | 1.0% |
| polars | 0.275 | 1.09 | 1.3% | 2.0% |
| C OpenMP | 0.118 | 0.236 | 1.4% | 1.5% |
| C SIMD, one CPU | 0.343 | 0.525 | 1.3% | 1.0% |

rnx on the mask against rnx on one CPU: sum 2.81×, dot 2.20×.

Spread is the largest round slope over the smallest, minus one.
