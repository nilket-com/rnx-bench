# SIMD crumble

Vector work across rnx, the Python data stack, DuckDB and C, kept apart from
the source-to-completion matrix (rnx ADR 0401). A crumb is the small,
cache-resident batch of rows that moves through an arithmetic pipeline; the
crumbler is the part of an engine that drives each primitive over one crumb at
a time; a morsel is the larger unit of work given to one thread. It is a progress table: the same kernels and
contenders every run, at each published rnx commit, losing cells included.

Kernels over f64 inputs that are exact in binary64, so every summation order
gives the same total: `sum`, `dot`, `count` (Booleans), `filtered` (sum of the
positive elements), `axpy` (`y = y + 0.5 x`, in place where the idiom allows),
`fused` (`z = x y + x`) and `cumsum`. Sizes 1,000, 65,536, 1M and 10M.

Contenders: rnx with native code on and off (packed `std::num::Array` inputs,
ordinary vectors for outputs), numpy, pyarrow.compute, pandas, polars, plain
Python, C compiled scalar (`-O2 -fno-tree-vectorize -ffp-contract=off`) and
C SIMD (`-O3 -march=native -ffast-math`). Every process is pinned to one CPU
with library threads at 1.

Each cell is a fresh process taking a kernel, a length and a pass count. A pilot
sizes the pass counts k and 4k so their difference is at least max(0.6 s, setup)
under the 10 s per-process cap; the time per element is the median over rounds
of the slope between them, so startup, imports and input construction cancel,
while a library's per-call cost stays in at small sizes. Processes at 10,000,000
elements or rows pause 2 s before launch so every contender runs in the same
fast hardware-prefetcher state on strix's i9-14900K (see
`results/simd-crumble-10m-variance-2026-12-06.md`). A one-pass run at 1M
elements gives the time to first result, imports included. Every timed count,
total or checksum must equal scalar C's at the same pass count, and a separate
untimed control compares the complete output arrays of the array-writing kernels
with scalar C.

    python3 run.py --rnx PATH/TO/release/rnx --rev FULL_SHA \
        --python VENV/bin/python --out NEW_DIR [--rounds 5]

The pipeline group (`pipeline_run.py`, `pipeline.c`, `pipeline.py`) runs one
workload, counting the rows with `s < T` and summing `x*y + 0.5*x - y` over
them, on hashed inputs at about 5% and 50% selectivity and 1M and 10M rows. C
runs it six ways with two compiler settings: one row at a time through separate
primitive calls, crumbs of 128, 1,024 and 8,192 rows through a selection vector,
whole-column intermediates, and one fused loop. Rune runs the same strategies;
numpy, numexpr, pyarrow, pandas, polars (eager, lazy, streaming) and DuckDB run
it in their own idioms; numexpr evaluates a masked expression over every row.
Every timed count and total must equal scalar C's.

    python3 pipeline_run.py --rnx PATH/TO/release/rnx --rev FULL_SHA \
        --python VENV/bin/python --out NEW_DIR [--rounds 5]

`requirements.txt` pins the Python stack used for the published reports.

`render_graphic.py REPORT.md OUT.png` draws the README graphic from a dated
report's own tables (Matplotlib). Regenerate the image from the report; never
edit it by hand.
