# rnx and Go: a polynomial over 100,000,000 f64 values · optiplex · 2026-12-17

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, 16 CPUs, Linux 7.0.0-48-generic, package power limited to 100 W) with rnx built from `71a663ae` and go1.27.5 linux/amd64. [`poly.rn`](../scripts/go_tricks/rn/poly.rn) fills an array with `((i * 37 % 1000) + 0.5) / 1000` and times `x.iter().map(|a| p(a)).sum()`, with p written out by Horner's rule; [`go/poly`](../scripts/go_tricks/go/poly/main.go) fills a slice the same way and times a plain loop or one goroutine per equal chunk. p(x) = x⁸ + 2x⁷ + 3x⁶ + 4x⁵ + 5x⁴ + 6x³ + 7x² + 8x + 9, 15 operations per value. Each program reports the best of 10 sums, pinned with `taskset`. rnx used `--budget` because filling the array takes more than two million work units. Go is built with its defaults, which neither vectorize this loop nor fuse multiply-adds. [`poly.py`](../scripts/go_tricks/poly.py) ran both; this page is from a run whose `results.json` has SHA-256 d829abbe.

Before timing, rnx, Go and Python computed p for all 1,000 distinct inputs, and the values were bit-identical, so the exact total below is the exact sum of what every program adds: 1,928,967,787.301767.

| CPUs | Program | Best of 10 (ms) | Total | Off by |
|---:|---|---:|---:|---:|
| 1 | rnx `x.iter().map(p).sum()` | 69.3 | 1,928,967,787.301766 | -7.69037e-07 |
| 1 | Go loop | 142.6 | 1,928,967,787.285287 | -0.0164795 |
| 1 | Go, 4 goroutines | 142.5 | 1,928,967,787.285541 | -0.0162256 |
| 1 | Go, 16 goroutines | 142.5 | 1,928,967,787.301247 | -0.000519806 |
| 4 | rnx `x.iter().map(p).sum()` | 33.7 | 1,928,967,787.301766 | -7.69037e-07 |
| 4 | Go loop | 144.8 | 1,928,967,787.285287 | -0.0164795 |
| 4 | Go, 4 goroutines | 72.5 | 1,928,967,787.285541 | -0.0162256 |
| 4 | Go, 16 goroutines | 72.4 | 1,928,967,787.301247 | -0.000519806 |
| 16 | rnx `x.iter().map(p).sum()` | 11.5 | 1,928,967,787.301766 | -7.69037e-07 |
| 16 | Go loop | 142.7 | 1,928,967,787.285287 | -0.0164795 |
| 16 | Go, 4 goroutines | 37.8 | 1,928,967,787.285541 | -0.0162256 |
| 16 | Go, 16 goroutines | 19.5 | 1,928,967,787.301247 | -0.000519806 |

Against Go's fastest row on each CPU count, rnx was 2.06× faster on 1 CPU, 2.15× faster on 4 CPUs, 1.70× faster on 16 CPUs. On 16 CPUs rnx read the 800 MB array at 70 GB/s, the memory limit that also bounds the plain sum; Go's goroutines were still limited by arithmetic. rnx adds in one fixed order whatever the number of threads, so its total is the same in every row. Go's total changes with the number of goroutines.
