# ADR 0410 paired packed F64 AXPY

The sources use the exact Crumble generator from rnx-bench 1e0942d0.
Regenerate with `python3 -B freeze.py PINNED_RUN_PY DIR`. The check
`sha256sum -c SHA256SUMS` binds the sources, the C reference, this
method, the driver and the literal sample order. Both C builds use
the same source. The scalar build disables vectorization and
contraction. The SIMD build targets this host and disables contraction
with normal floating-point semantics.

The baseline is the 0409 installed runner from final source 3b5bac32.
Its published docs successor is 0c645519. The driver verifies the
runner version and its published SHA-256.

Time on quiet nano CPU 4 with turbo on, powersave governor and
performance EPP. Use 2,048 and 8,192 passes for 65,536 elements and
128 and 512 for 1,000,000. This gives roughly 400 million elements
between timed windows at both sizes. Each of five rounds interleaves
base, candidate and C. A baseline-only run skips the candidate slot.
The elapsed difference divided by the additional element count gives
the slope including staging and commit. All five paired ratios count.
A nonpositive scored slope, incomplete round or bad checksum
invalidates the comparison. The limit is 0.70 at each size separately.
Native-off one-pass times and the C slopes are context.

Each timed checksum matches scalar C at the same pass count. The
untimed full-output controls also compare value bits to scalar C at
1, 2, 3, 65,535, 65,536, 1,048,576 and 1,048,577 elements after three
passes. Engine route and instruction witnesses are collected separately
from timing.
