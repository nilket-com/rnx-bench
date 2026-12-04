# ADR 0404 packed filter-reduction comparison

The signed [rnx ADR 0404 plan](https://github.com/nilket-com/rnx/commit/0a2572c16207da139e1f72646720772e492784c1)
freezes a same-host comparison on Nano CPU 4 with performance
EPP. Each source builds the same 10,000,000 input rows with the
SIMD crumble generator at threshold 50. The original fused
source and the separate scalar-helper element source come from
the published pipeline. The hoisted source binds the two
selected operands once in the predicate's true branch.

The literal schedule interleaves the published base and
candidate across five rounds, with adjacent runner pairs and
pass windows of 4 and 16. A run's slope is the time difference
between those windows divided by 120,000,000 input rows. The
longer windows give the native candidate a larger measured
interval after subtracting process and array initialization.
The only score is the median of the five within-round
candidate/base ratios for the hoisted source, native on. Each
of those ten slopes must be positive and the median ratio
must be at most 0.125. The original fused source in both modes,
the element row in native-on mode, and scalar C provide
context.

Every measured result must match the C reference for the row
count and total. The installed CLI engine and native on/off
parity checks run separately from timing. Native completion
of the full fused loops is checked by the ADR's separate
untimed witness.

## Replay

From this directory, with Python 3.11 or newer on Nano:

```sh
sha256sum -c SHA256SUMS
python3 -B paired.py --base /path/to/base/installed \
  --candidate /path/to/candidate/installed --revision FULL_CANDIDATE_COMMIT \
  --out /path/to/new/results-directory
```

The driver checks the published base image's SHA-256 and
embedded build commit. The image is built from 45a0b427. The
rnx 14de248f successor changes the 0403 Results document alone.
The candidate image must identify its clean source commit.
The receipt records the runner hashes, frozen manifest hash,
all samples, parity checks and paired ratios.

The source generator and scalar C reference are the
`pipeline_run.py` and `pipeline.c` files in the parent directory
as of rnx-bench d7d9376. To verify source reproduction, run
`python3 -B freeze.py /path/to/empty-directory` and compare the
six emitted Rune files against SHA256SUMS.
