# ADR 0415 packed dot inner prefix

The fixtures come from rnx-bench 321d31d5's rune_source generator
(blob 746cbce4a00b21f9605dccec964d8054a725f935). The C reference
copies its vector.c (blob 3f0dfc837d85431b60c38f420b56510dae42b13d).
Replay uses only the files in this directory.

Run on nano CPU 4 with powersave, performance EPP and turbo on.
The installed base is the ADR 0414 final's 2a8d960a runner, whose
published Results successor is 701376e0. At 65,536 elements use
4,096 and 24,576 passes. At 1,000,000 use 256 and 1,024 passes.
At the fast end of the estimated prefix slopes, 0.61 and 0.67
ns per element, the added rows take 0.819 and 0.515 seconds.
Divide each round's elapsed difference by its added rows. Five
frozen paired rounds, positive scored slopes, and a median paired
candidate-to-base ratio at most 0.80 are required at each size.

Both C contexts preserve the ordered additions and disable
contraction. The SIMD-enabled build uses -O3 -march=native and
the scalar build uses -O2 -fno-tree-vectorize. The timed scalar
outputs and three-pass parity fixtures across both native modes
and C builds are compared in binary64 bits. Native-off one-pass
timings are context.
