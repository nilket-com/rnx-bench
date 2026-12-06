# ADR 0414 carried packed cumsum feasibility

The Rune fixtures come from the `rune_source` generator in rnx-bench
`f9628e89`, blob `746cbce4a00b21f9605dccec964d8054a725f935`.
The C reference copies that revision's `vector.c` (blob
`3f0dfc837d85431b60c38f420b56510dae42b13d`). The frozen driver
consumes only this directory's files. The generator is provenance.

On quiet nano CPU 4, use the powersave governor, performance EPP and
turbo enabled. The installed 0413 base is 84721232. The published
Results successor is 5bafe064. Compare 4,096 and 16,384 passes at
65,536 rows and 256 and 1,024 passes at 1M rows. At the predicted
candidate slopes of 0.90 and 1.04 ns per row, the added rows take
approximately 0.72 and 0.80 seconds. Run five interleaved rounds in
frozen order. Divide the elapsed difference by the additional rows.
Each scored slope must be positive and each median paired
candidate/base ratio at most 0.80.

Both C builds disable floating-point contraction and preserve the
order of the accumulator adds. The scalar build disables
vectorization. The SIMD-enabled context build uses `-O3
-march=native -ffp-contract=off` and can still emit a scalar
recurrence. The timed checksum and full outputs are compared as
binary64 bits. Full-output lengths cover the singleton, odd and even
lengths, 1,024-element tile-width fixtures, 65,535–65,537 and 1M.
Native-off one-pass timings and both C builds are context.
