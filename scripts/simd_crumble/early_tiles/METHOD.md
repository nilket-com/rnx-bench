# ADR 0411 packed writer timing

Use the ADR 0410 installed runner from c1b7646e. The published dc5b3b7d
amend contains only Results. Use quiet nano CPU 4, turbo enabled,
powersave governor, performance EPP, with library thread counts set to
one. The tool checks the host and power profile before and after timing.

Regenerate from this directory with `python3 -B freeze.py` in a checkout
with an absent freeze directory. The existing 0410 freeze is verified
before reusing the AXPY sources and strict C flags. The frozen manifest
binds the generator, driver, sources, scalar answers and order. Scalar C
uses no vectorization or contraction. SIMD C targets the host and
disables contraction.

Run five interleaved paired rounds in the frozen order. The 65,536
windows use 2,048 and 8,192 passes. The 1M windows use 128 and 512.
Divide the time difference by the additional number of elements. The
median of all five native-on paired ratios is scored per writer and
size. AXPY must reach 0.75 at both sizes. At 1M, cumsum must reach 0.85
and fused must reach 0.90. At 65,536, cumsum and fused must reach 1.05.
Context includes 1,000 and 8,192 AXPY and both C comparators.

Every timed sample checks its checksum against the frozen scalar C
answer. Untimed full-output comparisons check the bits against scalar
C in both native modes at 65,535, 65,536, 65,537 and 1M. The route
witness uses the one-pass inputs at the three cutoff lengths.
