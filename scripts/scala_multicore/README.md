# rnx and Scala 3 on 16 CPUs

The six kernels from the single-CPU comparison in
[`rnx_vs_scala.py`](../rnx_vs_scala.py), with all 16 CPUs of Optiplex
available to both programs.

- rnx: sum, dot and filtered sum use `x.sum()`, `x.dot(y)` and
  `x.iter().sum_if(|a| a > 0.0)`. The single-CPU programs reduce with ordered
  loops, which rnx keeps on one core. AXPY, fused and cumsum keep the
  single-CPU loops.
- Scala 3: [`ParKernel.scala`](ParKernel.scala) runs each pass on JDK parallel
  streams with the common ForkJoin pool. It needs no library beyond the JDK.

Both programs print the closed-form checksum from `rnx_vs_scala.py`. The
input values are exact in f64, so the parallel summation order cannot change
it.

## Prepare the runners on nano

Build `rnx` and `witness` at the published revision with
[`duckdb_showdown/build.sh`](../duckdb_showdown/README.md#prepare-the-runners-on-nano).
Copy `rnx`, `witness`, `witness.patch`, `version` and `runner.sha256` to a new
Optiplex working directory.

## Optiplex run

Scala CLI and Temurin 25.0.5.1 come from the single-CPU setup. The suite
checks `runner.sha256`, builds `par.jar` from a copy of `ParKernel.scala`,
stops the Scala CLI build server, and refuses to start while any `java`
process runs.

```sh
h=$HOME/work/rnx-bench/scripts/scala_multicore
python3 -B -m unittest discover -s "$h"
python3 -B "$h/suite.py" --rev "$rev" --java "$JAVA_HOME/bin/java" --scala "$HOME/.local/bin/scala"
/usr/bin/python3 -B "$h/report.py" . --date YYYY-MM-DD --md report.md --png figure.png
```

The suite runs these phases in order:

1. Checksums for every kernel at 67 and 1,000 elements.
2. One run per kernel and size under `--debug-engine`, then one under the
   witness, which must report the parallel input fill and one hook per pass:
   - a reduction on at least two workers for sum, dot and filtered sum;
   - a parallel writer for AXPY and fused;
   - a live writer for cumsum.
3. Sizing of `k` for each cell so that `t_4k - t_k >= max(0.6 s, setup)`.
4. Five shuffled rounds of every `k` and `4k` run.

Every launch goes to `runs.jsonl` with its wall time and child CPU time.
`meta.json` holds the versions, file digests, routes, pass counts, power limits
and thermal throttle counters. `report.py` reads only those two files.
