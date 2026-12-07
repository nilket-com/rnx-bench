# ADR 0418 in-place cumsum

The Rune and C inputs are the ADR 0414 cumsum comparison in rnx-bench
321d31d5, scripts/simd_crumble/carried_write. This directory replays
from its own committed files.

The base is published e8652cbf, with signed implementation runner
a1deaa41 from FINAL-v1. The driver checks the base SHA-256, revision,
host and power profile and binds the candidate executable to the receipt.

The nano CPU 4 same-runner pilot (seq 42829) is bound by AA.json
SHA-256 14ad6b961044a70ed3e106d98e39513648b148c35720ed94fcc8f7c7c366d5d5
and RESOLUTION.json SHA-256
dc14c14dc01785f3b06c210264da328be75539b5c9f2c67c147c690d8daee423.
The in-place diagnostic (seq 42880) is bound by its RESULT.json
SHA-256 bd839b1af67f2e1dd3cc49b1ddd1b4cd67f8cef8c0fa0595aec0b2252af4399a.
Both receipts supply the planning basis. Replay needs only this directory.

The median of five candidate-over-base slope ratios must be at most
0.88 at each size. Scalar C and SIMD-enabled C are context, with
contraction disabled. Every timed checksum matches scalar C in
binary64 bits. Full-output parity covers tiny, odd, even, tile seam,
tile threshold and 1M sizes with native code on and off.

Replay with `python3 -B paired.py --base BASE --candidate CANDIDATE
--revision COMMIT --out NEW_DIR`. Omit the candidate and revision to
replay only the base and C controls.
