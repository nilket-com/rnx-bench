# Source to completion on strix · 2026-12-12

Measured on strix (CPU 4) using published rnx `ae5e5175`. Values are **milliseconds from source to exit, median of 12 samples** (lower is faster). The native-off row uses the same binary as the default row. Deno is omitted, and the Haskell harness has no JSON case.

| Runtime | Print 42 | 10k JSON | Fib | Loops | Numeric calls | AWFY Sieve | AWFY Permute |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 5.73 | 19.75 | 14.40 | 6.75 | 6.87 | 8.53 | 22.73 |
| rnx native off | 5.32 | 19.53 | 21.85 | 9.68 | 12.24 | 14.99 | 38.86 |
| LuaJIT | 1.75 | 14.08 | 2.29 | 2.83 | 2.78 | 2.40 | 2.95 |
| Lua 5.4 | 1.67 | 29.59 | 6.31 | 2.64 | 4.30 | 4.01 | 11.33 |
| Bun | 3.35 | 4.54 | 6.04 | 6.02 | 7.10 | 5.06 | 6.05 |
| Node | 12.40 | 15.50 | 13.75 | 14.21 | 14.15 | 15.28 | 16.69 |
| Python | 7.45 | 22.67 | 14.76 | 11.35 | 12.88 | 11.56 | 15.10 |
| Julia | 100.67 | 276.04 | 119.22 | 118.61 | 120.74 | 124.76 | 128.78 |
| Perl | 2.08 | 49.15 | 29.36 | 6.15 | 13.92 | 9.87 | 19.12 |
| Haskell (runghc) | 68.58 | — | 196.04 | 150.37 | 184.29 | 198.10 | 282.40 |
| Haskell (GHC -O2) | 242.64 | — | 281.97 | 283.60 | 284.01 | 302.53 | 322.51 |
| Kotlin | 2,763.01 | 3,120.12 | 3,571.80 | 3,548.63 | 3,542.47 | 3,563.02 | 3,549.46 |
| Scala | 2,243.10 | 2,852.11 | 3,032.79 | 3,050.58 | 3,028.81 | 3,038.00 | 3,030.25 |

| Runtime | List i64 | List bool | 1M i64 | 1M bool |
|---|---:|---:|---:|---:|
| rnx | 9.28 | 9.44 | 33.00 | 32.57 |
| rnx native off | 32.00 | 40.64 | 170.04 | 224.63 |
| LuaJIT | 3.08 | 6.87 | 8.55 | 41.70 |
| Lua 5.4 | 17.56 | 17.96 | 98.19 | 101.20 |
| Bun | 10.14 | 10.02 | 31.17 | 36.20 |
| Node | 20.53 | 21.18 | 55.00 | 57.40 |
| Python | 22.92 | 22.40 | 104.34 | 100.07 |
| Julia | 146.60 | 143.84 | 146.79 | 143.65 |
| Perl | 20.84 | 20.93 | 124.70 | 119.81 |
| Haskell (runghc) | 558.69 | 583.09 | 2,974.57 | 3,108.83 |
| Haskell (GHC -O2) | 326.75 | 322.57 | 333.07 | 329.22 |
| Kotlin | 3,574.53 | 3,581.42 | 3,597.66 | 3,594.17 |
| Scala | 3,034.10 | 3,049.83 | 3,051.58 | 3,064.90 |

Compared with [December 7](source-to-completion-2026-12-07.md) (`5860be67`), every rnx workload stayed within the chart’s 10% allowance for run-to-run variation. Print 42 had the largest relative change, rising from 5.31 to 5.73 ms (7.9%). These scripts do not exercise the native writers changed by ADRs 0441 and 0442. The legacy row is gone because the file runner no longer accepts `--engine=legacy`. The harness built rnx with Rust 1.100.1 in place of the previous recipe’s 1.98.1.

rnx finished faster than Python on 10 of 11 workloads. AWFY Permute was the exception at 22.73 ms for rnx and 15.10 ms for Python. rnx led the 1M Boolean append at 32.57 ms, ahead of Bun at 36.20 ms. LuaJIT led Boolean list iteration at 6.87 ms.

Two warmup blocks preceded 12 measured blocks in shuffled order. CPU 4 recorded no additional core or package throttles. The SHA-256 of the retained raw receipt is `a248091dafa3098068c5175ffb4b81be83d6fea1ff6a11db8e355414a17eeffa`.

## Versions & Thermal

- Thermal throttle counters (CPU 4): `{'core_throttle_count': 6183, 'package_throttle_count': 319023}` → `{'core_throttle_count': 6183, 'package_throttle_count': 319023}`
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo ae5e517536f0612e515353304a6082134fb90300; engine 654c8b01a7bfc907dde89c8695dd87c7b9133679; dirty=false)`
- **rnx native off**: `rnx 0.0.0 / rune 0.15.0 (monorepo ae5e517536f0612e515353304a6082134fb90300; engine 654c8b01a7bfc907dde89c8695dd87c7b9133679; dirty=false)`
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
