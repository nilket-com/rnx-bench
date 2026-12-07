# ADR 0416 packed sum inner prefix

The frozen Rune fixtures come from rnx-bench 18eec07e's
rune_source generator (blob 746cbce4a00b21f9605dccec964d8054a725f935).
The C reference copies its vector.c (blob 3f0dfc837d85431b60c38f420b56510dae42b13d).
Replay uses only the committed files in this directory.

Run on nano CPU 4 with powersave, performance EPP and turbo on.
The installed base is the ADR 0415 final's 268753b8 runner,
whose published Results successor is e9be733d. The 65,536-element
window uses 4,096 and 24,576 passes. The 1,000,000-element window
uses 256 and 1,536 passes. At 0.44 ns per element, the lower
end of the prefix estimate, the added rows span 0.591 and 0.563
seconds. Divide each round's elapsed difference by its added rows.
All five pairs require positive slopes, with a median paired
candidate-to-base ratio at most 0.80 at each size. Baseline-only
mode visits the same schedule with the candidate entries skipped.

Both C builds preserve ordered additions and disable contraction.
The SIMD-enabled build uses -O3 -march=native and the scalar
build uses -O2 -fno-tree-vectorize. Timed outputs and three-pass
parity fixtures across both native modes and C builds are compared
in binary64 bits. Native-off one-pass timings are context.
