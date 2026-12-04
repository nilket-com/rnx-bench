# ADR 0403 follower: paired AXPY protocol

Status: Proposed

Follow rnx ADR 0403 at its signed plan
`4f31b32c164dbbfef3aa433790e2ebf46b827252`. Publish the frozen
paired timing protocol of its Decision 10 under
`scripts/simd_crumble/axpy/paired/`: the unchanged METHOD,
literal round schedule, manifests and twelve generated sources,
the timing driver `paired.py`, and a replay appendix that stages
the ADR 0402 driver and the ADR 0401 generator and scalar C
reference by commit, verifies every hash and the two runner
binaries, and reruns the measurement. New Python cannot enter
rnx, so the protocol lives here. The published SIMD crumble
report is unchanged.
