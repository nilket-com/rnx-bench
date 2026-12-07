# ADR 0417 packed filtered sum branched prefix

The frozen period-64 Rune fixtures come from rnx-bench 46972004's
rune_source generator (blob 746cbce4a00b21f9605dccec964d8054a725f935).
The timed C reference copies its vector.c (blob 3f0dfc837d85431b60c38f420b56510dae42b13d).
Replay uses only the committed files in this directory.

Run on nano CPU 4 with powersave, performance EPP and turbo on.
The installed base is the ADR 0416 final's 84cffb06 runner,
whose published Results successor is f65e57c3. The 65,536-element
window uses 4,096 and 24,576 passes. The 1,000,000-element window
uses 256 and 1,536 passes. At 0.57 and 0.59 ns per element,
the low ends of the prefix estimates, the added rows span 0.765
and 0.755 seconds. Divide each round's elapsed difference by its
added rows. All five pairs require positive slopes, with a median
paired candidate-to-base ratio at most 0.80 at each size.
Baseline-only mode skips the candidate entries.

Both timed C builds disable contraction. The SIMD-enabled build
uses -O3 -march=native and the scalar build uses -O2
-fno-tree-vectorize. Timed outputs and three-pass parity fixtures
across both native modes and C builds are compared in binary64
bits. Native-off one-pass timings are context.

The separate reference-edge.c branches around the add on skipped
rows. Build with -O2 -fno-fast-math -ffp-contract=off and run its
assertions for the edge controls, including signed zero.
