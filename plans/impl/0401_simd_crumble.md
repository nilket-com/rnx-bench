# ADR 0401 follower: SIMD crumble

Status: Proposed

Follow rnx ADR 0401 at its signed plan
`9fc21111de26614d783a7cdcb2808fe94b2743de`. Add the SIMD crumble
harness in `scripts/simd_crumble/`, apart from the
source-to-completion matrix: the primitive group (`run.py`,
`contender.py`, `vector.c`) and the pipeline group
(`pipeline_run.py`, `pipeline.py`, `pipeline.c`), with the
Python stack pinned in `requirements.txt`. Publish one dated
report in `results/` with both groups measured on strix against
the release runner built from published rnx `a02a15e6`, the
definitions of crumb, crumbler and morsel, the native routes of
every rnx row from the instrumented witnesses, the unavailable
rnx Column row with its reason, and the source and receipt
hashes of every run. Add a short README section linking the
report; leave the matrix unchanged. Raw samples and receipts
stay outside git.
