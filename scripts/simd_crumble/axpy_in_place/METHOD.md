# ADR 0419 in-place AXPY

The Rune and C source bytes come from the ADR 0410 comparison at
rnx-bench d7feb73fbe9451f36d3ee44506ff545071440eb9 in
`scripts/simd_crumble/scalar_prefix/freeze`. That comparison records
the source generator at 1e0942d0. This directory replays from its own
committed copies, with no generator or parent-harness input.

The base is published rnx 43740fcc. The driver checks the hash and
embedded revision of its b5267fa7 implementation runner from FINAL-v1.
The host is quiet nano on CPU 4 with turbo on, powersave governor and
performance EPP. The receipt records the source revision and hash of
each executable. Scalar C disables vectorization and FMA contraction.
The SIMD-enabled C build targets the host and also disables contraction.

Run the five A/A pairs first with the same executable for both arms.
Use the alternating literal order in SCHEDULE.json and the wall slope
between 2,048 and 8,192 passes at 65,536 rows and between 128 and 512
passes at 1,000,000. The secant subtracts startup and setup common to
the two windows. Each timed checksum must match scalar C's binary64
bits and every scored A/A slope must be positive. Full-output parity
covers the seven original ADR 0410 sources, with native code both on
and off. The C timings and the native-off one-pass timings are context.

For A/A, symmetrize the five log ratios by swapping arm order with
equal probability. Compute the exact order-statistic distribution of
a median of five independent draws from that empirical null. The
estimated resolvable ratio is the null fifth percentile divided by
the 80th percentile. Use a strict comparison against each limit.
When either estimate is at or below its limit, the plan stops before
the engine edit. The extra engine-driver cost is allowed by setting
candidate limits above the measured in-place diagnostic at each size.

The candidate median uses five completed pairs of candidate/base slopes.
The maximum is 0.88 at 65,536 rows and 0.83 at 1,000,000. Under re-signed
plan edfba37a, one pair per size with a nonpositive slope on either
scored runner may be replaced. Measure all five original rounds first.
Replay an eligible pair once in its original pass and runner order.
If both sizes need a replacement, use their order in the original
schedule. Another invalid pair at that size, including its replacement,
voids the comparison. Missing samples and checksum failures also void
the comparison. Valid pairs all count. The raw journal retains every
original sample with attempt 1 and any replacement with attempt 2.
The result identifies the replaced pair and whether its replacement
was used.

This predecessor freeze, commit 369a38694b2ac3fb386f5d402e0fa2150972f98a
with manifest SHA-256
494a338c1f88544b8d10f366389b66ad70a21bc35618e60ca5af177f0cb987bc,
retains the first comparison's driver and rule. It supplied the same
five-pair A/A, RESULT.json SHA-256
68468aad61084b7915e93df4f2e3c61a7d3675bbb64b7f54f9c1ef3475c796a0.
The renewed candidate measurement uses the original schedule, sources
and expected bits with the rule above. It uses no prior candidate pairs.

The earlier pilot (seq 42829) is bound by AA.json SHA-256
14ad6b961044a70ed3e106d98e39513648b148c35720ed94fcc8f7c7c366d5d5
and RESOLUTION.json SHA-256
dc14c14dc01785f3b06c210264da328be75539b5c9f2c67c147c690d8daee423.
The in-place diagnostic (seq 42880) is bound by RESULT.json SHA-256
bd839b1af67f2e1dd3cc49b1ddd1b4cd67f8cef8c0fa0595aec0b2252af4399a.

Replay with `python3 -B paired.py --base BASE --aa --out NEW_DIR`.
For the candidate timing, replace `--aa` with
`--candidate CANDIDATE --revision FULL_COMMIT`.
