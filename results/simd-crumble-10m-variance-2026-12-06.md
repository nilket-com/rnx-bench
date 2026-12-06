# SIMD crumble 10M variance probe · 2026-12-06

Across three `strix` crumbles (`e7b03791`, `dc5b3b7d`, `4a5bbfea`) with no code change to reductions, `rnx` 10,000,000-element cells moved beyond round spread (`sum` `0.879 → 0.730 → 0.907`, `dot` `1.24 → 1.16 → 1.35`, `axpy` `1.10 → 1.30`), alongside smaller moves in `C scalar sum` (`0.538 → 0.500 → 0.539`) and `C SIMD cumsum` (`0.722 → 0.658 → 0.722`). Read-only probes on `strix` (Intel Core i9-14900K, 1 socket, 1 NUMA node, CPU 4 pinned, turbo on, Linux 7.0.0-31-generic) isolated the root cause and sized the harness fix.

## Ruled-out hypotheses

| Hypothesis | Evidence on `strix` | Verdict |
|---|---|---|
| Inconsistent Transparent Huge Pages | Host THP is `always [madvise] never` (all mTHP sizes `[never]`, idle `AnonHugePages: 0 kB`). Across 12 paired `rnx` 10M `sum` runs (`ecafebda`, `18` vs `72`, slope `0.618–1.031 ns/el`), every process had `AnonHugePages = 0 kB`, 4 KiB pages, and no `hg` VmFlag. Forcing 2 MiB THP with `GLIBC_TUNABLES=glibc.malloc.hugetlb=1` (`77,824 kB` `AnonHugePages`, `hg` set) removed 4K page walks (`2.00M → 0.01M`) and saved ~170 ms of setup faults, yet the same `+15M` `l3_miss` (`+150 ms`, `2.39 s` vs `2.52 s`) bimodal jump remained. `numpy` (`151–184 MiB`), `polars` (`88–94 MiB`) and `pyarrow` (`194–200 MiB`) already receive 2 MiB THP and still flip. | Ruled out |
| Allocation alignment / page placement | 11/12 `rnx` runs had identical `off2M = 0x1b4000` for `x`; `C scalar` had identical `off2M = 0x192000` across fast and slow runs. An in-process C loop flipped between `0.462` and `0.539 ns/el` on the same 80 MiB allocation (identical virtual and physical pages), and `C scalar` run `r05` transitioned mid-process (`22%` slow, `78%` fast). | Ruled out |
| NUMA, clock, thermals, contention | Single NUMA node (`N0` 100%); clock flat at `5.64–5.74 GHz`; core temperature `35–37 °C` during flips; SMT sibling CPU 5 at 0 ticks; `sys` time (`0.26–0.29 s`), `minflt` (`334,695`), and `l2_lines_in.all` (`175.5M` on `C scalar p=140`) constant. Entire delta is user-space CPU cycles. | Ruled out |

## Root cause

### 1. Bimodal hardware-prefetcher state on `strix`'s i9-14900K

Attaching `perf stat -p <pid>` ~12 ms after process start (keeping `rnx` on its native path; `perf stat -- rnx` drops `rnx` to the interpreter) shows every back-to-back out-of-L3 streaming contender flipping between an active hardware-prefetcher state and a throttled state, on both CPU 4 and CPU 6:

| Workload (CPU 4, back-to-back) | Mode | Wall (s) | Cycles (M) | `walk_completed_4k` (M) | `l1_miss` (M) | `l3_miss` (M) | `AnonHugePages` |
|---|---|---:|---:|---:|---:|---:|---:|
| `C scalar sum 10M` (`p=140`) | Fast | 0.696 | 3,710 | 0.002 | 3.5 | 1.0 | 0 kB |
| `C scalar sum 10M` (`p=140`) | Slow | 0.802 | 4,322 | 2.725 | 174.4 | 49.1 | 0 kB |
| `rnx sum 10M` (`p=72`) | Fast | 2.55 | 12,850 | 0.008 | 1.3 | 0.30 | 0 kB |
| `rnx sum 10M` (`p=72`) | Slow | 2.71 | 13,750 | 2.00 | 126+ | 16.2 | 0 kB |
| `rnx dot 10M` (`p=48`) | Fast / Slow | — | — | 0.034 / 2.51 | — | 0.39 / 15.5 | 0 kB |
| `rnx axpy 10M` (`p=64`) | Fast / Slow | — | — | 0.69 / 3.15 | — | 1.37 / 18.2 | 0 kB |
| `C SIMD sum 10M` (`p=140`) | Fast / Slow | 0.476 / 0.478 | 2,438 / 2,480 | 0.008 / 2.73 | 82.5 / 87.7 | 50.8 / 54.0 | 0 kB |
| `numpy sum 10M` (`p=140`) | Fast / Slow | 0.565 / 0.645 | 2,794 / 3,310 | 0.036 / 0.052 | 19.4 / 31.5 | 6.1 / 13.2 | 152–184 MiB |
| `polars sum 10M` (`p=140`) | Fast / Slow | 0.535 / 0.620 | 2,615 / 3,100 | 0.32 / 0.37 | 82.3 / 101.6 | 25.3 / 59.0 | 88–94 MiB |
| `pyarrow sum 10M` (`p=140`) | Fast / Slow | 0.750 / 0.852 | 3,782 / 4,355 | 0.71 / 0.81 | 27.0 / 196.7 | 8.6 / 78.8 | 194–200 MiB |
| `pipeline-scalar fused t=5 10M` (`p=40`) | Fast / Slow | 0.497 / 0.540 | 2,479 / 2,763 | 1.40 / 2.34 | 30.8 / 62.2 | 16.5 / 19.9 | 0 kB |

- **Why 1,000,000 elements is unaffected:** At 1M (`8–24 MiB`), `walk_completed_4k` and `l1_miss` still flip (`C scalar`: `0.10M → 183M`; `rnx`: `0.10M → 135M`), but the working set fits inside the 36 MiB L3 cache (`l3_miss = 0.00–0.52M`), leaving wall time flat (`C scalar`: `0.5362–0.5396 s`; `rnx`: `0.9427–0.9538 s`; `pipeline-scalar t=50`: `0.4268–0.4293 s`).
- **Why `C SIMD sum` stayed flat at 10M:** AVX2 already saturates single-core DRAM bandwidth in both states (`l3_miss = 51–54M`, wall delta `0.5%`).
- **Why `numpy`, `polars` and `pyarrow` medians held across the three crumbles:** Per-round `SAMPLES.jsonl` shows all three did flip fast in 1–2 of 5 rounds in every crumble (for example `pyarrow` `4k`: `974–979 ms` slow vs `857–865 ms` fast), keeping their 5-round medians anchored on the slow mode. In `run-c1b7646e`, more rounds landed fast across the run, pulling `rnx` 10M (`sum`, `dot`, `axpy`), `C scalar sum` (3/5 fast/mixed), and `C SIMD cumsum` (3/5 fast/mixed) down together.

### 2. High setup-to-window ratio on `rnx` 10M

From `run-ecafebda` (`sum`, 10,000,000 elements):

| Contender | `k, 4k` | Setup (s) | `Δt = t(4k) - t(k)` (s) | `setup / Δt` |
|---|---:|---:|---:|---:|
| `rnx` | `18, 72` | 1.955 | 0.573 (0.40 fast) | 3.41× |
| `C scalar` | `35, 140` | 0.046 | 0.566 | 0.08× |
| `C SIMD` | `66, 264` | 0.050 | 0.600 | 0.08× |
| `numpy` | `55, 220` | 0.174 | 0.530 | 0.33× |
| `polars` | `58, 232` | 0.240 | 0.464 | 0.52× |
| `pyarrow` | `43, 172` | 0.301 | 0.504 | 0.60× |
| `pandas` | `28, 112` | 0.309 | 0.635 | 0.49× |

Subtracting two ~2.1–2.7 s `rnx` processes over a ~0.43 s difference turns a single ~150 ms prefetcher-state mismatch between `k` and `4k` into a `±0.28 ns/el` (`±35%`) slope swing (`0.618–1.031 ns/el`), and turns the remaining ~40 ms (`2%`) setup jitter into `±5%` even with zero prefetcher flips.

## Cooldown bisect and combined verification

| Workload (10M, CPU 4) | Cooldown (s) | Fast / total runs | Wall range (s) | `w4k` (M) | `l3_miss` (M) |
|---|---:|---:|---:|---:|---:|
| `C scalar sum` (`p=140`) | 0.00 | 4 / 10 | 0.695–0.803 | 0.001–2.73 | 1.0–49.2 |
| `C scalar sum` (`p=140`) | 0.25 | 2 / 10 | 0.697–0.803 | 0.056–2.73 | 2.1–49.3 |
| `C scalar sum` (`p=140`) | 0.50 | 0 / 10 | 0.723–0.808 | 0.671–2.73 | 13.1–50.9 |
| `C scalar sum` (`p=140`) | 1.00 | 10 / 10 | 0.695–0.712 | 0.001–0.003 | 1.02–1.07 |
| `C scalar sum` (`p=140`) | 1.50 | 6 / 6 | 0.695–0.698 | 0.002 | 1.02–1.05 |
| `rnx sum` (`p=72`) | 0.50 | 6 / 8 | 2.541–2.822 | 0.008–1.56 | 0.32–7.64 |
| `rnx sum` (`p=72`) | 1.00 | 3 / 8 | 2.547–2.685 | 0.007–1.38 | 0.28–6.85 |
| `rnx sum` (`p=72`) | 1.50 | 6 / 6 | 2.551–2.566 | 0.007–0.010 | 0.28–0.30 |
| `rnx sum` (`p=72`) | 2.00 | 16 / 16 | 2.549–2.572 | 0.007–0.009 | 0.29–0.31 |
| `rnx sum` (`p=288`, ~4.2 s) | 2.00 | 6 / 6 | 4.215–4.332 | 0.009–0.013 | 0.33–0.35 |
| `pipeline-scalar fused t=5` (`p=40`) | 2.00 | 6 / 6 | 0.498–0.502 | 1.402–1.404 | 16.6–16.9 |

With a 2.0 s cooldown before each process, 6 paired `rnx 18/72` rounds kept 12/12 processes in the fast state and collapsed the slope range from `0.618–1.031 ns/el` (median `0.865`, span `0.413`) to `0.708–0.798 ns/el` (median `0.746`, span `0.090`, stdev `0.034`). Widening the window to `Δt >= max(0.6 s, setup)` (`p=288` stays 6/6 fast under the 2.0 s cooldown) cuts the remaining setup-jitter contribution proportionally.

## Harness change

Applied uniformly to every contender in `scripts/simd_crumble/run.py` and `scripts/simd_crumble/pipeline_run.py`:

1. Pause `2.0 s` before launching any process at `n >= 10,000,000` (not applied at `1,000,000` or below, where working sets fit in L3 and wall time is unaffected).
2. Size `k` until one measured `4k - k` window satisfies `Δt >= max(TARGET_NS, setup)` under the `10 s` per-process cap, and record `k`, `4k`, `setup_ns`, and `delta_ns` per cell in `RESULT.json`.
3. State the cooldown and counter reason in generated reports; 10,000,000-element cells measured under this rule are not directly comparable to earlier crumbles.

`MADV_HUGEPAGE` for `rnx`'s packed `Array` allocator is parked separately: it trims setup page faults but does not affect the prefetcher flip.


## Correction · 2026-12-06 (observer effect in the cooldown bisect)

The first full crumble under `5dafc58e` (`run-7eb3f428` and `pipe-7eb3f428` on `strix`, rnx `b95c2d6b`) showed that the 2.0 s pause did **not** lock 10M processes into the fast prefetcher state inside the harness, even though the pause reached every pilot, `k`, and `4k` launch.

Follow-up controls on `strix` (CPU 4) isolated an observer effect in the cooldown bisect above: every run in that table attached `perf stat -p <pid>` ~12 ms after launch, and attaching `perf stat -p` after a pause of 1.5 s or more actively flipped CPU 4 into the fast state. Without `perf stat -p`, neither a 2.0 s nor a 5.0 s pause locks the fast state, regardless of whether the parent process is pinned to CPU 4:

| Workload (10M, CPU 4, `sleep = 2.0 s` unless noted) | `perf stat -p` | Fast / total | Wall range (s) | Notes |
|---|---|---:|---:|---|
| `C scalar sum` (`p=188`, unpinned parent) | No | 0 / 6 | 0.987–1.063 | Slow/mixed |
| `C scalar sum` (`p=188`, pinned parent) | No | 0 / 6 | 0.962–1.075 | Slow/mixed |
| `C scalar sum` (`p=188`, `sleep = 5.0 s`) | No | 0 / 4 | 0.953–1.068 | Still flips |
| `C scalar sum` (`p=188`, interleaved) | No / Yes (`12 ms`) | 0 / 4 vs 4 / 4 | 1.039–1.062 vs 0.917–0.923 | `w4k = 0.00M, l1m = 4.5M, l3m = 1.35M` on all 4 `perf` runs |
| `C scalar sum` (`p=188`, delayed attach) | Yes (`100 ms` / `500 ms`) | 4 / 4 / mid-flip | 0.925–0.929 / 0.997 | Starts slow, flips fast (`w4k = 0.00M`) upon attach |
| `rnx sum` (`p=404`, `sleep = 0.0 s`) | No | — | 5.113–5.291 | Span 177.5 ms |
| `rnx sum` (`p=404`, `sleep = 2.0 s`) | No | — | 5.132–5.427 | Span 295.1 ms |
| `rnx sum` (`p=404`, `sleep = 2.0 s`) | Yes (`15 ms`) | 4 / 4 | 5.111–5.124 | Span 13.4 ms (`w4k = 0.03–0.06M, l3m = 0.42–0.51M`) |

What still stands vs what changed:

- **Stands:** the THP, alignment, and NUMA exclusions and the hardware-counter proof of `strix`'s bimodal prefetcher state (`perf stat -p` at `sleep = 0–0.5 s` still observed full slow runs: `C scalar p=188` `1.065 s`, `w4k = 3.66M`, `l1m = 234M`, `l3m = 66M`).
- **What narrowed `rnx` in `7eb3f428`:** the setup-sized window (`Δt >= max(0.6 s, setup)`), not the pause. Five-round 10M spans (`(max - min) / median`, `ecafebda` → `7eb3f428`):
  - Narrowed with wider `Δt`: `rnx sum` `29% → 13%`, `rnx axpy` `18% → 7%`, `rnx fused` pipeline 5% `29.3% → 3.0%` and 50% `11.6% → 4.9%` (`rnx dot` `16% → 17%`).
  - Widened or stayed bimodal: `C scalar sum` `1% → 6%`, `C scalar dot` `5% → 19%`, `C scalar axpy` `3% → 14%`, `C scalar fused` pipeline 5% `8.8% → 11.4%`, `numpy sum` `22% → 26%`, `polars sum` `49% → 33%`, `pyarrow sum` `23% → 25%`, `pyarrow dot` `5% → 20%`, `polars-lazy` pipeline 50% `20.4% → 22.9%`.
- **Updated harness rule:** the 2.0 s pause (`COOLDOWN_S` / `COOLDOWN_MIN_N`) is removed from `scripts/simd_crumble/run.py` and `scripts/simd_crumble/pipeline_run.py`, nothing is wrapped in `perf`, setup-sized windows (`Δt >= max(TARGET_NS, setup)`) and per-cell `windows` recording are kept, and generated reports note the 10M bimodal prefetcher spread directly.
