# rnx and Julia on 1 and 16 CPUs

The six kernels from the single-CPU Scala comparison in
[`rnx_vs_scala.py`](../rnx_vs_scala.py), pinned to CPU 4 alone and with CPUs
0–15 of Optiplex.

- rnx runs the 16-CPU Scala comparison's programs in both settings: `x.sum()`,
  `x.dot(y)` and `x.iter().sum_if(|a| a > 0.0)` for the reductions and plain
  loops for AXPY, fused and cumsum.
- Julia runs [`kernel.jl`](kernel.jl) in two styles, with Base and the standard
  libraries only:
  - `base` is the one-line Base or LinearAlgebra call a Julia user writes
    first.
  - `tuned` uses `@inbounds @simd` loops. With 16 threads it splits each pass
    into one chunk per thread under `Threads.@threads :static`. Its cumsum is a
    two-pass parallel scan.

All programs print the closed-form checksum from `rnx_vs_scala.py`. The input
values are exact in f64, so the summation order cannot change it.

## Prepare the runners on nano

Build `rnx` and `witness` at the published revision with
[`duckdb_showdown/build.sh`](../duckdb_showdown/README.md#prepare-the-runners-on-nano).
Copy `rnx`, `witness`, `witness.patch`, `version` and `runner.sha256` to a new
Optiplex working directory.

## Optiplex run

Unpack the official Julia release tarball and check it against the sha256 in
the release's `versions.json`. The suite requires the version in `suite.py`
(`JULIA`). It runs Julia with `--startup-file=no --threads=T,0` and a private
depot in the run directory, so it reads and writes nothing in `~/.julia`.

```sh
h=$HOME/work/rnx-bench/scripts/julia_showdown
python3 -B -m unittest discover -s "$h"
python3 -B "$h/suite.py" --rev "$rev" --julia "$julia_dir/bin/julia"
/usr/bin/python3 -B "$h/report.py" . --date YYYY-MM-DD --md report.md --png figure.png
```

The suite runs these phases in order, for CPU 4 and then for CPUs 0–15:

1. Checksums for every contender and kernel at 67 and 1,000 elements.
2. One rnx run per kernel and size under `--debug-engine`, then one under the
   witness, plus one run of each Julia style:
   - On CPU 4 the witness must report one-job sum and dot reductions, no hook
     for the native serial `sum_if`, and one-participant live writers.
   - On 16 CPUs it must report the 16-CPU Scala comparison's routes.
3. Sizing of `k` for each cell so that `t_4k - t_k >= max(0.6 s, setup)`.
4. Five shuffled rounds of every `k` and `4k` run, both CPU settings
   interleaved.

Every launch goes to `runs.jsonl` with its wall time and child CPU time.
`meta.json` holds the versions, Julia's thread and BLAS settings, file digests,
routes, pass counts, power limits and thermal throttle counters. `report.py`
reads only those two files.
