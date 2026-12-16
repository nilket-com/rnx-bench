# rnx vs Julia · optiplex · 2026-12-16

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, package power limited to 100 W long term and 100 W short term) with published rnx `71a663ae` and Julia 1.13.5. Every program ran twice: pinned to CPU 4 alone, and with CPUs 0–15. Julia ran in two styles. *Julia Base* is the one-line Base or LinearAlgebra call a Julia user writes first. *Julia tuned* is what a performance-minded user writes: `@inbounds @simd` loops, with one contiguous chunk per thread under `Threads.@threads :static` when there are 16 threads. rnx ran the same source in both settings. A witness build of the same commit reported every kernel's route at each size and CPU setting, and each route below comes from that report.

![rnx and Julia on 1 and 16 CPUs](optiplex-rnx-vs-julia-2026-12-16-71a663ae.png)

In one process, build arrays once and run `k` and `4k` passes. Each row reports the median over 5 shuffled rounds of `(t_4k - t_k) / (3k × n)`, so startup, input building and Julia's JIT compilation cancel. Each cell was sized so `t_4k - t_k >= max(0.6 s, setup)`, with runs capped near 10 s. The Julia program also runs 2 untimed passes before the timed ones. *CPUs busy* is child CPU time over wall time across the `3k` extra passes. *Spread* is the slowest round over the fastest. A result is *even* when the ratio is below 1 + max(2 × either spread, 2%).

## 1 CPU, 10,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Julia Base | Julia tuned | rnx vs Julia Base | rnx vs Julia tuned | CPUs busy (rnx / Base / tuned) | Spread (rnx / Base / tuned) | Passes k (rnx / Base / tuned) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|
| sum | reduce, 1 job | 0.302 | 0.321 | 0.310 | even | even | 1.0 / 1.0 / 1.0 | 1% / 4% / 6% | 289 / 74 / 77 |
| dot | reduce, 1 job | 0.501 | 0.469 | 0.466 | even | Julia 1.08× faster | 1.0 / 1.0 / 1.0 | 1% / 6% / 1% | 46 / 48 / 44 |
| filtered sum | serial sum_if, 1 job | 0.346 | 0.779 | 0.312 | rnx 2.25× faster | even | 1.0 / 1.0 / 1.0 | 1% / 9% / 7% | 69 / 31 / 72 |
| axpy | live writer, 1 participant | 0.681 | 0.561 | 0.557 | Julia 1.21× faster | Julia 1.22× faster | 1.0 / 1.0 / 1.0 | 1% / 2% / 5% | 34 / 57 / 44 |
| fused | live writer, 1 participant | 0.822 | 0.788 | 0.797 | Julia 1.04× faster | even | 1.0 / 1.0 / 1.0 | 1% / 0% / 3% | 28 / 30 / 28 |
| cumsum | live writer, 1 participant | 0.670 | 0.696 | 0.663 | rnx 1.04× faster | even | 1.0 / 1.0 / 1.0 | 2% / 2% / 2% | 34 / 32 / 34 |

## 1 CPU, 100,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Julia Base | Julia tuned | rnx vs Julia Base | rnx vs Julia tuned | CPUs busy (rnx / Base / tuned) | Spread (rnx / Base / tuned) | Passes k (rnx / Base / tuned) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|
| sum | reduce, 1 job | 0.329 | 0.330 | 0.316 | even | Julia 1.04× faster | 1.0 / 1.0 / 1.0 | 1% / 1% / 1% | 7 / 17 / 17 |
| dot | reduce, 1 job | 0.518 | 0.475 | 0.482 | Julia 1.09× faster | Julia 1.07× faster | 1.0 / 1.0 / 1.0 | 1% / 3% / 2% | 4 / 12 / 12 |
| filtered sum | serial sum_if, 1 job | 0.361 | 0.770 | 0.321 | rnx 2.13× faster | Julia 1.12× faster | 1.0 / 1.0 / 1.0 | 1% / 9% / 2% | 6 / 8 / 17 |
| axpy | live writer, 1 participant | 0.700 | 0.583 | 0.589 | Julia 1.20× faster | Julia 1.19× faster | 1.0 / 1.0 / 1.0 | 0% / 2% / 1% | 3 / 10 / 10 |
| fused | live writer, 1 participant | 0.838 | 0.801 | 0.814 | Julia 1.05× faster | Julia 1.03× faster | 1.0 / 1.0 / 1.0 | 0% / 2% / 1% | 3 / 8 / 7 |
| cumsum | live writer, 1 participant | 0.681 | 0.699 | 0.673 | even | even | 1.0 / 1.0 / 1.0 | 2% / 1% / 1% | 3 / 8 / 9 |

## 16 CPUs, 10,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Julia Base | Julia tuned | rnx vs Julia Base | rnx vs Julia tuned | CPUs busy (rnx / Base / tuned) | Spread (rnx / Base / tuned) | Passes k (rnx / Base / tuned) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|
| sum | reduce, 8 workers | 0.098 | 0.313 | 0.099 | rnx 3.17× faster | even | 7.5 / 1.0 / 14.9 | 0% / 13% / 36% | 230 / 74 / 184 |
| dot | reduce, 8 workers | 0.213 | 0.216 | 0.216 | even | even | 7.7 / 8.0 / 14.5 | 1% / 7% / 11% | 107 / 103 / 108 |
| filtered sum | reduce, 8 workers | 0.098 | 0.797 | 0.093 | rnx 8.16× faster | even | 7.4 / 1.0 / 14.5 | 3% / 8% / 13% | 231 / 27 / 261 |
| axpy | parallel writer, 8 workers | 0.314 | 0.563 | 0.326 | rnx 1.79× faster | even | 7.8 / 1.0 / 14.8 | 1% / 3% / 7% | 73 / 44 / 78 |
| fused | parallel writer, 8 workers | 0.336 | 0.781 | 0.347 | rnx 2.33× faster | even | 7.8 / 1.0 / 14.9 | 1% / 3% / 7% | 68 / 28 / 59 |
| cumsum | live writer, 1 participant | 0.666 | 0.700 | 0.346 | even | Julia 1.93× faster | 1.0 / 1.0 / 15.1 | 1% / 6% / 11% | 33 / 34 / 78 |

## 16 CPUs, 100,000,000 f64 elements (median ns/element, lower is faster)

| Kernel | rnx route | rnx | Julia Base | Julia tuned | rnx vs Julia Base | rnx vs Julia tuned | CPUs busy (rnx / Base / tuned) | Spread (rnx / Base / tuned) | Passes k (rnx / Base / tuned) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|
| sum | reduce, 8 workers | 0.117 | 0.327 | 0.122 | rnx 2.79× faster | even | 7.9 / 1.0 / 15.5 | 0% / 1% / 2% | 20 / 18 / 46 |
| dot | reduce, 8 workers | 0.234 | 0.232 | 0.238 | even | even | 8.0 / 8.0 / 15.3 | 1% / 1% / 2% | 10 / 24 / 21 |
| filtered sum | reduce, 8 workers | 0.113 | 0.755 | 0.120 | rnx 6.65× faster | rnx 1.06× faster | 7.9 / 1.0 / 15.5 | 1% / 2% / 1% | 20 / 8 / 46 |
| axpy | parallel writer, 8 workers | 0.349 | 0.582 | 0.354 | rnx 1.67× faster | even | 8.0 / 1.0 / 15.5 | 2% / 2% / 2% | 7 / 10 / 16 |
| fused | parallel writer, 8 workers | 0.354 | 0.803 | 0.359 | rnx 2.27× faster | even | 8.0 / 1.0 / 15.3 | 0% / 2% / 3% | 6 / 7 / 16 |
| cumsum | live writer, 1 participant | 0.680 | 0.704 | 0.358 | even | Julia 1.90× faster | 1.0 / 1.0 / 15.6 | 3% / 1% / 2% | 3 / 8 / 16 |

## Programs

Both programs build `x[i] = (i·37 mod 64)·0.25 − 8` and, where needed, `y[i] = (i·11 mod 32)·0.5 − 8`, and print the same checksum as the Scala comparisons' programs. Every launch was checked against the closed-form checksum. The values are exact in f64, so the summation order cannot change them.

| Kernel | rnx pass | Julia Base pass | Julia tuned pass (per chunk) |
|---|---|---|---|
| sum | `x.sum()` | `sum(x)` | `@inbounds @simd` loop `s += x[i]` |
| dot | `x.dot(y)` | `dot(x, y)` (OpenBLAS) | `@inbounds @simd` loop `s += x[i] * y[i]` |
| filtered sum | `x.iter().sum_if(\|a\| a > 0.0)` | `sum(v for v in x if v > 0.0)` | `@inbounds @simd` loop `s += ifelse(v > 0.0, v, 0.0)` |
| axpy | loop `y[j] = y[j] + 0.5 * x[j]` | `y .+= 0.5 .* x` | `@inbounds @simd` loop `y[i] = y[i] + 0.5 * x[i]` |
| fused | loop `z[j] = x[j] * y[j] + x[j]` | `z .= x .* y .+ x` | `@inbounds @simd` loop `z[i] = x[i] * y[i] + x[i]` |
| cumsum | loop `acc += x[j]; c[j] = acc` | `cumsum!(z, x)` | chunk totals, their prefix, then each chunk scanned from its offset |

Sources: [`scripts/julia_showdown/suite.py`](../scripts/julia_showdown/suite.py) writes the rnx programs with the 16-CPU Scala comparison's generator, and [`kernel.jl`](../scripts/julia_showdown/kernel.jl) is the Julia program. Julia ran with `--startup-file=no --threads=T,0` (1 or 16 threads, no interactive thread) at its default optimization level, with a private empty depot. OpenBLAS used 1 thread on CPU 4 alone and 8 threads with 16 CPUs.

## Notes

- rnx needs no threading code: the same program runs on 1 or 16 CPUs. Julia Base runs `sum`, broadcasts and `cumsum!` on one thread whatever the thread count; only `dot` reaches several threads, through OpenBLAS.
- rnx's `x.sum()`, `x.dot(y)` and `sum_if` reduce in a fixed order that does not depend on the CPU count, so the result is bit-identical on 1 or 16 CPUs. Julia tuned's partial sums follow the thread count. These inputs are exact, so all checksums agree here.
- rnx runs at most 8 workers. Julia tuned uses all 16 threads.
- cumsum is a scan. Julia tuned runs a two-pass parallel scan. rnx at this commit runs the loop as a live writer with one participant.
- Thermal throttle counters over the timed rounds: the package counter rose by 4,442 events and per-core counters by at most 2,238. All contenders and both CPU settings ran interleaved in every round. The widest spread between a cell's fastest and slowest round was 36% (Julia tuned sum at 10M on 16 CPUs), and for rnx 3%.
- The run took 1677 s, including the checks and sizing. The run directory keeps `runs.jsonl` (sha256 `b9b3ba2be9eb0499…`) and `meta.json` with file digests and versions.
