# Optiplex multi-core tables

Use this revision of rnx-bench. Start in an empty nano build directory with a clean checkout of rnx 41245327 named candidate-source. Run these commands with M set to the absolute path of this directory.

```sh
bash "$M/build.sh" candidate-source "$(git -C candidate-source rev-parse HEAD)" rnx
python3 "$M/instrument.py"
git -C candidate-source diff --no-color >witness.patch
systemd-run --user --wait --pipe --collect --working-directory="$PWD/candidate-source" /usr/bin/env PATH=/home/me/.cargo/bin:/usr/bin:/bin CARGO_TARGET_DIR="$PWD/target" /home/me/.cargo/bin/cargo +1.100.1 build --locked --offline --release --bin rnx
install -m755 target/release/rnx witness
sha256sum rnx witness witness.patch >runner.sha256
```

Copy both binaries, the patch and runner.sha256 to a fresh Optiplex directory. Use the same version of scripts on both machines. The Optiplex Python environment is ~/work/rnx-bench/.venv with the SIMD crumble requirements. The absolute cached Temurin 25.0.5.1+2 path is in suite.py. Run from the Optiplex directory with M set for that machine.

```sh
sha256sum -c runner.sha256
python3 -B "$M/suite.py" build
python3 -B "$M/suite.py" controls
```

For each group (counts, first, second), run size and observe before measure. Use an idle machine. The counts session interleaves nine lanes for each comparison at both lengths. The first and second writer sessions pair AXPY with sum and fused with dot respectively, each at both lengths with seven lanes plus Java for the reduction. CPU 4 is the single logical CPU. All other lanes may use CPUs 0–15. Native rnx caps participation at eight. The JVM uses a 3–4 GiB heap and 15 common-pool workers plus caller. Each JVM invocation runs eight warmup passes on the same arrays before the requested passes. Wall time includes setup and warmup on both sides of the subtraction.

```sh
for group in counts first second; do
  for phase in size observe measure; do
	flock -n /tmp/rnx-vs-scala-bench.lock timeout -k 5s 2700s python3 -B "$M/suite.py" "$phase" "$group" || exit 1
  done
done
```

Size uses up to four pilot pairs per cell. The target wall difference is 1.1–2.6 seconds, with a 0.65 second floor on the last pilot. The final pilot freezes k, the seven seeded round orders and hashes. The time estimate is seven times the sum of the selected short and long pilot times. A session needs 15% headroom under 45 minutes. Observation uses the same Rune programs at both k and 4k, outside timing. Each reduction and writer program fills its inputs in one loop first. From 1,000,000 rows on CPUs 0–15 that loop runs as ADR 0449's parallel modular fill. The observer requires it as the first event, with the writer's job total and two to eight participants, and leaves it out of the counts. A worker counts only if it completed a job. A nested count reports the participants of the whole nest. Require one on CPU 4 and two to eight on the full mask. The measured runner has no observer edits.

Each timed round shuffles all short and long launches with seed 445 and uses fresh processes. Divide the wall difference by 3kn, take the median of seven slopes and report the range as max/min minus one. Preserve all samples. Reject a missing or nonpositive slope, wrong checksum, failed process or changed freeze. For the paired count, y is a second array filled with 32. A comparison and count run together on every pass. At 10M the repeating input (37i mod 64) gives half hits. At 100M x is filled with 1 and all rows match. The rnx nest runs every pass over one 32,768-row slice before advancing, allowing cache reuse. These are steady-state costs per logical row.

The writer oracle computes the value at p mod n after pass p starting at zero. AXPY carries y forward. Each contender must also match every output element at n=67 after five passes. The scalar C lane participates in correctness checks only. All timed programs use exact dyadic or integer expectations. See suite.expected and the archived controls.jsonl.

## Replay

In a copy of the receipt directory with all three group directories, controls.jsonl, versions.json, rnx, witness, witness.patch and a writable src directory, run the following. The report verifies all timed samples, pilot pairs and participation records, and compares the local source hashes with the freeze. The graphic reads the Markdown tables.

```sh
python3 -B "$M/test_many.py"
python3 -B "$M/report.py" >optiplex-multicore-2026-12-14-41245327.md
python3 -B "$M/render.py" optiplex-multicore-2026-12-14-41245327.md optiplex-multicore-2026-12-14-41245327.png
```

## Once-per-scan count comparison

The two headline rnx lanes add zero (`j % n`) to the pass counter after each scan to force separate entries. The observer checks one pass per entry on both masks. Each nested lane instead runs all passes in one entry. Both nests allow cache reuse within a 32,768-row job. The observer requires one participant on CPU 4 and two to eight on CPUs 0–15, with the caller doing work. For each entry it checks the completed job total, all rows of every pass counted by the AVX2 kernel and one generated state probe per job. Nested results are excluded from headline speedups and highlights.

For the earlier aac5501e measurements, use the harness and replay instructions at rnx-bench 09b90cd.
