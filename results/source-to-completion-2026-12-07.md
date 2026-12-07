# Source to completion on strix · 2026-12-07

Measured on strix (CPU 4) using published rnx `5860be67`. Values are **milliseconds from source to exit, median of 12 samples** (lower is faster). Deno is deprecated and omitted.

| Runtime | Print 42 | 10k JSON | Fib | Loops | Numeric calls | AWFY Sieve | AWFY Permute |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 5.31 | 19.66 | 14.41 | 6.80 | 7.01 | 8.48 | 22.30 |
| rnx native off | 5.32 | 19.56 | 22.19 | 9.72 | 12.73 | 14.81 | 39.66 |
| rnx legacy | 4.63 | 13.85 | 31.98 | 19.93 | 25.53 | 33.49 | 70.47 |
| LuaJIT | 1.73 | 13.89 | 2.34 | 2.91 | 2.80 | 2.45 | 3.41 |
| Lua 5.4 | 1.68 | 29.56 | 6.28 | 2.67 | 4.33 | 3.95 | 11.46 |
| Bun | 3.25 | 4.78 | 6.43 | 4.93 | 7.42 | 4.92 | 6.03 |
| Node | 12.32 | 15.54 | 13.85 | 14.53 | 14.36 | 15.50 | 16.57 |
| Python | 7.64 | 22.91 | 14.71 | 11.53 | 12.75 | 11.54 | 15.15 |
| Julia | 101.97 | 276.51 | 119.52 | 118.76 | 120.73 | 124.77 | 128.64 |
| Perl | 2.09 | 48.87 | 29.18 | 6.20 | 14.06 | 9.89 | 19.28 |
| Haskell (runghc) | 67.88 | — | 194.69 | 150.34 | 183.93 | 197.14 | 281.31 |
| Haskell (GHC -O2) | 241.95 | — | 283.14 | 283.03 | 284.56 | 303.06 | 322.74 |
| Kotlin | 2,758.31 | 3,103.76 | 3,539.36 | 3,554.47 | 3,551.66 | 3,543.73 | 3,573.75 |
| Scala | 2,211.34 | 2,848.09 | 3,002.72 | 3,029.01 | 3,012.38 | 3,040.79 | 3,015.67 |

| Runtime | List i64 | List bool | 1M i64 | 1M bool |
|---|---:|---:|---:|---:|
| rnx | 9.58 | 9.38 | 32.70 | 33.11 |
| rnx native off | 32.22 | 40.87 | 171.80 | 226.70 |
| rnx legacy | 105.85 | 125.87 | 636.45 | 758.16 |
| LuaJIT | 3.07 | 9.57 | 8.54 | 41.64 |
| Lua 5.4 | 17.57 | 17.90 | 97.99 | 101.24 |
| Bun | 10.70 | 11.81 | 32.04 | 34.84 |
| Node | 20.73 | 21.13 | 55.51 | 58.19 |
| Python | 23.28 | 22.34 | 104.49 | 100.75 |
| Julia | 146.71 | 144.28 | 147.29 | 143.45 |
| Perl | 20.68 | 20.86 | 126.46 | 120.63 |
| Haskell (runghc) | 555.74 | 579.81 | 2,969.36 | 3,100.02 |
| Haskell (GHC -O2) | 326.56 | 321.84 | 332.88 | 329.02 |
| Kotlin | 3,584.35 | 3,592.20 | 3,579.67 | 3,582.43 |
| Scala | 3,066.96 | 3,039.37 | 3,065.97 | 3,065.28 |

## Since `c962006f`

No rnx cell moved by more than 2% since the November 30 matrix. The records between `c962006f` and `5860be67` sped up float and packed-array loops (ADRs 0384 to 0419) and changed project-file routing (ADRs 0420 and 0421); none of these workloads runs a float or packed-array loop, and each is a stock file, so the matrix shows no change. Outside rnx, LuaJIT's AWFY Permute fell from 4.66 to 3.41 ms with the same LuaJIT build, and Bun's List bool rose from 10.35 to 11.81 ms.

## Methodology, Versions & Thermal

- **Schedule**: 2 warmup blocks + 12 shuffled timed blocks across all 152 cells (14 runtimes × 11 workloads, minus GHC/runghc `10k JSON`), pinned to CPU 4 via `taskset -c 4`, with every cell verified against its expected output. The run took 1,224 s.
- **Isolation**: Every invocation runs in a fresh process with a fresh `TMPDIR`. `rnx` uses a persistent pre-extracted `XDG_CACHE_HOME` for its installed engine image (matching how Julia's depot, GHC, Kotlin, Scala, Python, Lua, Bun, and Node live installed on disk).
- **Harness**: `scripts/strix_showdown.py` and the workload sources under `scripts/` of rnx-bench `4e672813`, with the rnx release binary built by the harness from published `5860be673adaa4d6600e0146cbbd07377ac8b211` with Rust 1.98.1. Receipt RESULT.json sha256 `b3c70fd51461e306c92bdb3ddf4ed939dda18eb4612c3b305277fa41d7fa3789`; raw samples stay outside git.
- **Thermal throttle counters (CPU 4)**: `{'core_throttle_count': 121947, 'package_throttle_count': 3625067}` → `{'core_throttle_count': 121947, 'package_throttle_count': 3625067}` (0 throttles)
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo 5860be673adaa4d6600e0146cbbd07377ac8b211; engine 1c877994b7a701b92c59c2000fd256c5edf32c29; dirty=false)`
- **rnx native off**: `rnx 0.0.0 / rune 0.15.0 (monorepo 5860be673adaa4d6600e0146cbbd07377ac8b211; engine 1c877994b7a701b92c59c2000fd256c5edf32c29; dirty=false)`
- **rnx legacy**: `rnx 0.0.0 / rune 0.15.0 (monorepo 5860be673adaa4d6600e0146cbbd07377ac8b211; engine 1c877994b7a701b92c59c2000fd256c5edf32c29; dirty=false)`
- **LuaJIT**: `LuaJIT 2.1.1788856981 -- Copyright (C) 2005-2026 Mike Pall. https://luajit.org/`
- **Lua 5.4**: `Lua 5.4.7  Copyright (C) 1994-2024 Lua.org, PUC-Rio`
- **Bun**: `1.4.2`
- **Node**: `v22.22.1`
- **Python**: `Python 3.14.4`
- **Julia**: `julia version 1.13.4`
- **Perl**: `v5.40.1`
- **Haskell (runghc)**: `The Glorious Glasgow Haskell Compilation System, version 9.10.3`
- **Haskell (GHC -O2)**: `The Glorious Glasgow Haskell Compilation System, version 9.10.3`
- **Kotlin**: `2.4.20`
- **Scala**: `Scala compiler version 3.9.0 -- Copyright 2002-2026, LAMP/EPFL`
