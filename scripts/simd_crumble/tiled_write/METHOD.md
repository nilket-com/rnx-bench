# ADR 0408 paired packed writes

The freeze uses the Crumble generator and scalar C at rnx-bench
55c4d6b7 and the published rnx base 34a57162. It measures the unchanged
10M-element primitive AXPY, fused and cumsum sources. The kernel-specific
checksum is checked against scalar C at each pass count. Full-output
controls use 1,000, 4,099, 1,048,576 and 1,048,577 elements and three
passes. Compile scalar C with GCC `-O2 -fno-tree-vectorize -ffp-contract=off`.

Use nano CPU 4, powersave governor, performance EPP, turbo enabled and
one thread per library. Measure on a quiet host. The five frozen rounds
pair base and candidate within each writer, mode and window. Runner,
writer, window and mode order reverse in even rounds. The slope is the
difference between 8 and 32 passes divided by 240 million elements.
It includes staging. Every native-on slope must be positive. The median
of all five candidate-on/base-on slope ratios must be at most 0.125 for
each writer. One-pass time, paired native-off and scalar C are context.

For the pre-score width pilot, run three rounds at 128, 1,024 and 8,192
elements with the same 8- and 32-pass windows. Use ascending width order
in rounds 1 and 3 and descending order in round 2. Reverse low/high
window order in round 2. Reject nonpositive slopes, wrong checksums and
any run whose production route witness fails. Take the median slope for
each width and writer. Divide each writer's median at each width by
that writer's minimum median across widths. A width's score is its
largest ratio across the three writers. Select the smallest width with
a score at most 1.03 times the minimum score. The 3% tolerance is fixed
before collecting times. Freeze this single width before scored runs.

Regenerate the sources and schedule with `python3 -B freeze.py DIR`.
Use `sha256sum -c SHA256SUMS` from the freeze directory. The paired
driver checks both runner builds, the frozen inputs, the profile,
all timed checksums and the untimed full-output controls.
