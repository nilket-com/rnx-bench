# Packed AXPY comparison

Run from this directory with Python 3, GCC and an installed rnx
runner. The checksum manifest identifies the frozen ADR 0402 probe.
The source generator and scalar-C reference come from the published
ADR 0401 benchmark commit.

```sh
(
  set -eu
  probe_dir=$(mktemp -d)
  trap 'rm -rf -- "$probe_dir"' EXIT
  cp -- measure.py SHA256SUMS "$probe_dir/"
  bench_revision=e9d0320feb24c65e13f3032368c0e8555f50dd20
  git show "$bench_revision:scripts/simd_crumble/run.py" > "$probe_dir/crumble_run.py"
  git show "$bench_revision:scripts/simd_crumble/vector.c" > "$probe_dir/vector.c"
  (cd "$probe_dir" && sha256sum --check SHA256SUMS)
  python3 -B "$probe_dir/measure.py" --rnx /path/to/installed/rnx --rev MEASURED_REVISION \
    --cpu CPU_NUMBER --out /path/to/new-output-directory
)
```

Use a CPU available to the process and a fresh output directory.
Add `--base` for the published pre-0402 runner. That run checks
the packed-store refusal in both native settings and in forced
legacy, and times the mixed destination only. Supply the
revision represented by the runner and keep its SHA-256 with the
receipt. The driver records both.

The two candidate sources differ only in the destination binding.
Both read a packed F64 input and evaluate `y[j] = y[j] + 0.5 * x[j]`
over 1,000,000 elements, followed by a final checksum. Five
rounds shuffle the timed cells. A pilot chooses the pass count
for each cell. The reported value is the median slope between
the `k` and `4k` runs in each round. The one-pass process time
has separate samples. Timed checksums match scalar C. An untimed
check compares every output element at lengths 1,000 and 4,099
after three passes. The instructions to build scalar C, raw
samples, source hashes and CLI route labels are in `RESULT.json`.

The base and candidate runs on Nano were separate sessions. The
mixed and packed destinations within the candidate session are
the matched comparison. ADR 0401's Strix figures are historical
context.
