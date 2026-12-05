# ADR 0406 paired primitive fused comparison

The [signed plan](https://github.com/nilket-com/rnx/commit/924e249574f773f1b085b6532b46667f73ace3bb)
scores the native-on primitive `fused` source at 1,000,000 elements.
The published base is rnx 5608b335. Its installed runner identifies
signed build c1b2a3a4, whose tree differs from the published tree
only in the 0405 Results document. The driver verifies the build
identity and the exact base runner SHA-256.

Run on Nano CPU 4 with performance EPP. The literal schedule
uses five rounds and adjacent base and candidate observations
with 64 and 256 passes, reversing runner and window order on
even rounds. One-pass process times, native-off observations,
same-host scalar C and the published 0405 cumsum row provide
context. The scored slope is the difference in process time
between the two windows divided by 192,000,000 elements. Process
and array initialization are common to both windows. The staging
work is timed. Both native-on slopes must be positive in every
round. The median of all five within-round candidate/base slope
ratios must be at most 0.125.

Every observation checks the last-lane checksum against scalar C
at the same pass count. Scalar C uses separate multiplication and
addition with contraction disabled. Separate untimed controls
compare all final lanes at 1,000, 4,099 and 1,000,000 elements in
both native modes, plus the checksum at 10,000,000. The native
entry witness runs separately to distinguish initializer and
update entries. The 10,000,000-element case requires the checked
update route and zero native update entries. The primitive timed
here has its own source and output array. The Crumble pipeline
has a separate fused reduction.

The frozen sources use the Crumble generator `../run.py` and
reference `../vector.c` from rnx-bench 80243b8. To verify
reproduction, run `python3 -B freeze.py DIR` into an empty
directory and compare the Rune files and schedule.

```sh
sha256sum -c SHA256SUMS
python3 -B paired.py --base /path/to/base/installed --out /path/to/new/baseline
python3 -B paired.py --base /path/to/base/installed \
  --candidate /path/to/candidate/installed --revision FULL_CANDIDATE_COMMIT \
  --out /path/to/new/paired
```

Baseline mode uses the frozen order with the candidate's
observations omitted. It verifies the base slopes and parity.
The paired run collects fresh observations for both images.
