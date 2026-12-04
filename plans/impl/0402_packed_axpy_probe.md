# ADR 0402 follower: packed AXPY probe

Status: Proposed

Follow rnx ADR 0402 at its signed plan
`92c28278acf61e64c85461a20c60f92b52576de9`. Add the frozen AXPY
probe of its Decision 7 under `scripts/simd_crumble/axpy/`: the
unchanged `measure.py` and `SHA256SUMS`, with a METHOD that
stages the source generator and scalar C reference from the
published ADR 0401 benchmark commit `e9d0320f` instead of
copying them. New Python cannot enter rnx, so the probe lives
here. The published SIMD crumble report and its tables are
unchanged.
