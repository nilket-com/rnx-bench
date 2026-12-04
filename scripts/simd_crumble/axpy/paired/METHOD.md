# ADR 0403 paired AXPY protocol

Plan 4f31b32c on rnx f438b7ef. Upstream generator and C oracle are
bound by UPSTREAM.SHA256SUMS from rnx-bench f0f6a3bb and e9d0320f.

Use Nano CPU 4, one pinned CPU and performance EPP. Use the installed
0402 publication and the installed immutable candidate from the scored
gate. Record both commits, builds and SHA-256 values. Launch from the
same working directory with identical options and run-owned scratch.
Use the ADR 0402 measure.py CLI and environment recipe, the same GCC
flags for scalar C, and its exact output oracle. Keep setup and the
final checksum inside process timing. Check kernel output after timing.

At 1,000,000 elements the common windows are k=64 and 4k=256, with
one-pass samples for process latency. The 192-pass difference gives
192 ms at 1 ns/element, approximately 15 s at the published 0402
packed/on rate. Five rounds use the literal order in schedule.tsv.
Packed/on is the decision row. Also record both packed/off cells,
mixed/on and mixed/off on both runners, scalar C and one-pass times.
Before the five scored rounds, warm the two runners and C once with
the 1M one-pass packed fixture on each requested mode. Check full
output lane by lane at 1,000 and 4,099 rows after three passes. Check
the 1M timed checksums against C for each pass count. Capture route
and copy/commit witnesses separately from the timed processes.

For each round and cell compute (t256 - t64) / (192 * 1000000)
using elapsed nanoseconds. Each round requires a positive slope on
both runners for each paired cell. Any missing or nonpositive slope
invalidates the comparison. Median all five paired packed/on
candidate/base slope ratios and compare with 0.125. Report every
sample, slope, ratio and median, with scalar C descriptive.
