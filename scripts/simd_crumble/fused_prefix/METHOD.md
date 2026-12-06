# ADR 0413 fused packed writer feasibility

The Rune fixtures come from the `rune_source` generator in rnx-bench
`fc59ca7d`, blob `bca2fd1eba17fa917f9beedb7103743c72b4f0e0`.
The C reference copies `vector.c` from that revision (blob
`3f0dfc837d85431b60c38f420b56510dae42b13d`). The frozen driver
consumes only this directory's files. The generator is provenance.

On quiet nano CPU 4, use the powersave governor, performance EPP and
turbo enabled. The installed 0412 base is 7eb3f428. The published
Results successor is b95c2d6b. Compare 4,096 and 16,384 passes at
65,536 rows and 256 and 1,024 passes at 1M rows. At 0.65 times the
scoped base slope the added rows take approximately 0.95 and 0.98 s.
Run five interleaved rounds in frozen order. Divide the elapsed
difference by the additional rows. Each scored slope must be
positive and each median paired candidate/base ratio at most 0.80.

Both C builds disable floating-point contraction and keep the
original operation order. The scalar build disables vectorization.
The SIMD build enables the local target's vector instructions. The
timed checksum is compared as binary64 bits, as are the full outputs
for singleton, odd, even and tile-boundary lengths in both modes.
Native-off one-pass timings and both C builds are context.
