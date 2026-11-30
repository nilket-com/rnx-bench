# Source to completion on strix · 2026-11-30

Measured on strix (CPU 4) using published rnx `c962006f`. Values are **milliseconds from source to exit, median of 12 samples** (lower is faster). Deno is deprecated and omitted.

| Runtime | Print 42 | 10k JSON | Fib | Loops | Numeric calls | AWFY Sieve | AWFY Permute |
|---|---:|---:|---:|---:|---:|---:|---:|
| rnx | 5.24 | 19.82 | 14.26 | 6.82 | 7.00 | 8.39 | 22.46 |
| rnx native off | 5.30 | 19.80 | 21.94 | 9.59 | 12.55 | 14.85 | 39.77 |
| rnx legacy | 4.54 | 13.83 | 31.94 | 19.75 | 25.09 | 33.59 | 71.14 |
| LuaJIT | 1.69 | 14.09 | 2.27 | 2.76 | 2.78 | 2.38 | 4.66 |
| Lua 5.4 | 1.66 | 29.47 | 6.22 | 2.67 | 4.27 | 3.91 | 11.52 |
| Bun | 3.20 | 4.78 | 6.46 | 4.77 | 6.84 | 5.15 | 5.97 |
| Node | 12.44 | 15.49 | 13.93 | 14.54 | 14.43 | 15.44 | 16.71 |
| Python | 7.66 | 22.80 | 14.71 | 11.43 | 12.71 | 11.48 | 15.09 |
| Julia | 103.93 | 280.41 | 121.87 | 122.02 | 123.88 | 127.38 | 131.83 |
| Perl | 2.04 | 48.78 | 29.29 | 6.22 | 14.15 | 9.92 | 19.52 |
| Haskell (runghc) | 68.66 | — | 196.17 | 151.14 | 185.27 | 198.23 | 283.23 |
| Haskell (GHC -O2) | 244.08 | — | 284.73 | 284.45 | 285.84 | 305.45 | 324.22 |
| Kotlin | 2,768.30 | 3,122.48 | 3,563.43 | 3,531.19 | 3,562.49 | 3,569.45 | 3,572.06 |
| Scala | 2,221.95 | 2,843.47 | 3,032.87 | 3,026.66 | 3,026.43 | 3,031.09 | 3,021.00 |

| Runtime | List i64 | List bool | 1M i64 | 1M bool |
|---|---:|---:|---:|---:|
| rnx | 9.56 | 9.29 | 32.57 | 32.78 |
| rnx native off | 32.13 | 40.76 | 171.10 | 225.81 |
| rnx legacy | 105.90 | 124.96 | 636.92 | 755.33 |
| LuaJIT | 3.04 | 9.57 | 8.59 | 41.82 |
| Lua 5.4 | 17.36 | 17.86 | 98.06 | 101.20 |
| Bun | 10.74 | 10.35 | 31.59 | 34.00 |
| Node | 20.90 | 20.77 | 55.55 | 58.04 |
| Python | 23.19 | 22.24 | 104.57 | 100.71 |
| Julia | 149.59 | 147.11 | 149.73 | 146.56 |
| Perl | 20.83 | 20.86 | 126.08 | 121.31 |
| Haskell (runghc) | 556.97 | 581.41 | 2,965.59 | 3,100.35 |
| Haskell (GHC -O2) | 328.87 | 323.62 | 334.99 | 330.69 |
| Kotlin | 3,610.67 | 3,588.43 | 3,608.68 | 3,589.94 |
| Scala | 3,060.95 | 3,048.53 | 3,075.23 | 3,047.15 |

## Methodology, Versions & Thermal

- **Schedule**: 2 warmup blocks + 12 shuffled timed blocks across all 152 cells (14 runtimes × 11 workloads, minus GHC/runghc `10k JSON`), pinned to CPU 4 via `taskset -c 4`, with every cell verified against its expected output.
- **Isolation**: Every invocation runs in a fresh process with a fresh `TMPDIR`. `rnx` uses a persistent pre-extracted `XDG_CACHE_HOME` for its installed engine image (matching how Julia's depot, GHC, Kotlin, Scala, Python, Lua, Bun, and Node live installed on disk).
- **Thermal throttle counters (CPU 4)**: `{'core_throttle_count': 112369, 'package_throttle_count': 3452311}` → `{'core_throttle_count': 112369, 'package_throttle_count': 3452311}` (0 throttles)
- **rnx**: `rnx 0.0.0 / rune 0.15.0 (monorepo c962006fd4bb40c5cb244ed7b470ad4d72e57f46; engine 38017340950f96e11243e6eba7de1a54745a257b; dirty=false)`
- **rnx native off**: `rnx 0.0.0 / rune 0.15.0 (monorepo c962006fd4bb40c5cb244ed7b470ad4d72e57f46; engine 38017340950f96e11243e6eba7de1a54745a257b; dirty=false)`
- **rnx legacy**: `rnx 0.0.0 / rune 0.15.0 (monorepo c962006fd4bb40c5cb244ed7b470ad4d72e57f46; engine 38017340950f96e11243e6eba7de1a54745a257b; dirty=false)`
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
