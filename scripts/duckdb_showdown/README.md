# rnx, DuckDB and the fusion ladder

The ladder compares the cost of evaluating one expression per row and either
summing or collecting it. The separate kernel panel compares six familiar tasks.
Only the startup panel measures a single command from launch through exit.
No published rnx source tree is patched. Raw receipts stay in the run directory.

## Workloads

The ladder uses 10M and 100M rows on CPU 4 and CPUs 0–15. Each size and mask
gets the same five expressions, both terminals and seven implementations.

| Rung | Source operations | Expression |
|---|---:|---|
| Dot | 1 | `a*b` |
| Compound | 4 | `a*b+0.5*a-b` |
| Four maps | 8 | `a*b+a`, then `v*0.5+1`, `v*0.75-0.25`, `v*0.5+2` |
| Horner | 16 | Degree eight, literal coefficients 1 through 9 starting at the highest degree |
| Limits | 32 | Add eight captures, subtract them, then repeat |

Source counts precede optimization. For example, a compiler can eliminate a
multiply by one. The limits rung stresses expression and capture limits. It
returns the input exactly on this fixture. Each lane can apply its own
optimizations. The harness does not simplify the expression for it.
For both limits terminals and masks, 67-row controls retain the DuckDB
and Polars plans and NumExpr disassembly. Replay counts the displayed adds
and subtracts. If a planner folds terms, keep the original workload and
report the counts. These checks describe plans, not CPU instruction counts.

* rnx iterator uses map chains, with zip for two inputs. Every iterator rung
  must reach the generated F64X2 terminal in the witness.
* rnx today uses one while writer into a freshly filled output, followed by
  array sum for reductions. Dot sum calls the existing dot method directly.
  The witness reports writer admission and participants on each route. A
  refused writer stays in the comparison. Each program fills its
  inputs first. From 1,000,000 rows on more than one CPU that fill
  runs as ADR 0449's parallel modular fill; the witness requires
  it as the first event and leaves it out of the route.
* DuckDB uses its in-memory CLI with native DOUBLE columns, aggregate queries
  and materialized tables for writers. Forcing uncompressed storage removes a
  shortcut on these low-cardinality data. Every segment is checked through
  `pragma_storage_info`. Compression could benefit real workloads.
* NumPy evaluates eager array operations and uses serial sum. Dot reduction is `(a*b).sum()`. NumExpr evaluates
  an expression and Polars collects a lazy expression. The mask and pool
  settings are upper bounds. A pool can leave workers idle.
* C uses an OpenMP static schedule, eight explicit reduction lanes and
  a fresh malloc/free per collect pass without huge-page advice. GCC gets `-O3 -march=native -ffp-contract=off -fopenmp`.
  The build checks for packed YMM arithmetic per rung and rejects fused
  multiply-add. No fast-math or reassociation flags are used.

The six kernels use rnx today and DuckDB. They cover sum, dot, positive-only
sum through `x.iter().sum_if(|a| a > 0.0)` (ADR 0451, so the runner must be
`71a663ae` or later), independent AXPY into a separate destination, fused write and cumulative
sum. rnx reuses kernel destinations. DuckDB creates or replaces a table per
write. Cumulative sum orders by index, with EXPLAIN kept for both sizes and
masks. The 21 startup pairs print 42 from source or SQL on CPU 4.

## Prepare the runners on nano

Use a fresh directory and a clean checkout at the full **published** rnx
revision. The script creates a separate observer checkout with route logging.
Keep the timed binary and its build identity together.

```sh
h=$HOME/work/rnx-bench/scripts/duckdb_showdown
python3 -B -m unittest discover -s "$h"
bash "$h/build.sh" /path/to/published/rnx "$rev" >build.log 2>&1
sha256sum --check runner.sha256
```

Copy `rnx`, `witness`, `version`, `witness.patch`, `runner.sha256` and
the complete `duckdb_showdown` script directory to a new Optiplex working
directory. Install [DuckDB CLI 2.0.1](https://github.com/duckdb/duckdb/releases/download/v2.0.1/duckdb-cli-linux-amd64.tar.gz)
there as `./duckdb`. Check the archive against `ARCHIVE_SHA` in `cli.py`
before extraction. The build checks the extracted CLI digest. Use GCC with
OpenMP, objdump, Python 3.12 and the bench virtual environment at
`~/work/rnx-bench/.venv/bin/python` with NumPy, NumExpr and Polars.

## Optiplex run

Run from the fresh working directory. Allow CPUs 0–15. Each process has a 600 s timeout.
Keep it exclusive and leave all
receipts in place. Each phase refuses to overwrite completed output.

```sh
set -eu
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1
s=duckdb_showdown/suite.py
python3 "$s" build "$rev"
python3 "$s" controls
timeout -k 10s 9900s python3 "$s" size
python3 "$s" freeze
sha256sum freeze.json
```

Controls compare every element of odd-length writes and verify repeated
checksums. A rational reference computes values independently over the
periodic inputs. The dyadic values allow exact reductions in any order.
The SQL comparison also allows 1e-9 absolute plus 1e-12 relative tolerance
on totals. Non-SQL writers rotate their sampled index or read the last
prefix. SQL verifies output counts and sums outside timing.

Sizing uses fresh one- and four-pass processes on the published runner and
all contenders. The target short process has 150 ms of work, with a minimum
of one pass and a cap of two billion input rows. A nonpositive pilot delta
uses a quarter of the longer run, floored at 1 ms. The wall budget includes
sizing, plus projected samples with 15% headroom and a startup allowance.
If it exceeds 9,900 seconds, review the projection before freezing. Only
approved optional lanes may be dropped across the entire ladder, by passing
their space-separated names as a single argument to `freeze`. Each pilot
pair runs through the host-speed gate below.

Share the pass counts, order, projected seconds and SHA-256 in `freeze.json`
before the timed session. Set `digest` to the reviewed SHA-256.

```sh
left=$(python3 -c 'import json; print(int(9900-json.load(open("freeze.json"))["size_seconds"]))')
test "$left" -gt 0
timeout -k 10s "${left}s" python3 "$s" measure "$digest"
```

Each of three seeded rounds shuffles the cells and the two fresh processes
within each pair. For k and 4k passes over n rows the slope in ns per row is
`(T4k - Tk)/(3*k*n)`. DuckDB uses summed CLI .timer real query times.
Other lanes use process wall time. Constant setup cancels in the difference,
but setup variation can still affect a slope. Keep all three values. A
nonpositive slope suppresses that cell's headline. Only the host-speed gate
retakes a pair, and both attempts stay in the receipts.

## Host-speed gate

Optiplex has host-wide slow periods lasting tens of seconds. In the
December 16 run at `a173bbe4`, before this gate, they covered about 29% of
measurement time and slowed every lane, DuckDB included, by up to six times
on compute-bound work, while the thermal throttle counters rarely moved.
The cause, found on December 16, is external PROCHOT#. This Dell OptiPlex SFF
7020 board asserts it when the i7-12700K draws more than about 100 to 120 W,
for example 16 threads at the stock 190 W limits. It holds every core at
800 MHz for about 45 seconds. The CPU's limit-reason and thermal-status MSRs
log PROCHOT with no thermal, power-limit or current-limit event. From that
day Optiplex holds both package limits at 100 W, and a 3-minute 16-thread
DuckDB load then ran without a slow period. Single-thread boost is
unchanged. versions.json records the limits and the report prints them.
Multi-core results from earlier runs used the 190 W limits.

`pace.c` runs 50,000,000 dependent integer steps on CPU 4, about 40 ms at
full clock, and prints its final state, which replay compares with
`gate.lcg`. Nine checks one second apart open sizing and measurement, and
measurement also starts from the fastest sizing check. Before every timed
pair the harness runs checks 5 seconds apart until one finishes within 1.25
times the fastest check so far or 24 checks have run, whichever comes first.
After the pair it
runs one more check. Unless the checks before and after the pair were both
fast, the pair is retaken once through the same gate and the retake is
kept, whatever its checks show.

Checks and both attempts are saved in `size.jsonl` or `samples.jsonl`, and
replay re-derives every decision from them. The report counts checks, slow
checks, retakes and kept pairs without a fast check on both sides, and
lists those pairs. Startup pairs and controls run without the gate.

## Thermal throttle counters

The Optiplex harness reads Linux `core_throttle_count` and
`package_throttle_count` under each pinned CPU’s `thermal_throttle`
directory. It requires readable nonnegative counters for CPU 4 and CPUs
0–15. A missing or invalid reading stops the run. Counter resets invalidate
the comparison within a phase.

For every launch, the harness saves `thermal_before`, `thermal_after` and
`thermal_delta`, keyed by logical CPU number and counter name. It records
`start_ns` from the monotonic clock just before launching the child. Both
snapshots are outside the timed interval. Untimed controls retain a null
`elapsed` value. Both startup controls are in `startup-controls.json`.

Replay verifies the CPU keys, recomputes the deltas and checks launch order
within each phase for every launch, including gate checks and superseded
attempts. The report flags kept sizing and measurement launches and startup
processes with a positive delta. Shared cores and packages can report the
same event on several CPUs, so each launch counts once. The snapshots
bracket the full child process, including DuckDB setup outside the query
timer. They can include unrelated activity or activity during the reads.
An increase alone cannot establish the cause or duration of a slowdown.
Flags never filter samples or change the schedule, slopes or medians.

For receipts from the December 15 showdown, use harness revision
`7d8a9bae`. Those receipts predate the counter fields.
For receipts from the December 16 run at `a173bbe4`, use harness revision
`6b489a58`. Its filtered kernel is a hand-written loop, not `sum_if`.

## Replay and publish

Keep the raw directory and use the matching harness revision. From that
directory, with Matplotlib installed and an existing output folder, run

```sh
python3 -B duckdb_showdown/report.py "$date" >"$out/rnx-vs-duckdb-$date.md"
python3 -B duckdb_showdown/render.py "$date" "$out"
```

Both commands verify the manifest chain, ordered controls, sizing, schedule,
sample identities, outputs, routes and timing calculations. Review all
three figures and the full tables before linking them in the bench README.
