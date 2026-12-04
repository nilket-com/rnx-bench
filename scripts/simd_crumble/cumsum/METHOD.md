# ADR 0405 paired cumsum comparison

The [signed plan](https://github.com/nilket-com/rnx/commit/c239d511c93f5be2df6f7d19f6cbf4b68abc36e6)
scores the native-on cumsum source at 1,000,000 elements. The
published base is rnx 8e5a840c. Its installed image identifies
signed build 471b7fc2, whose only difference from the
published tree is the 0404 Results document. The driver
checks both image identity and the base image SHA-256.

Run on Nano CPU 4 with performance EPP. The literal schedule
uses five rounds and adjacent base and candidate observations
with 64 and 256 passes, reversing runner and window order on
even rounds. One-pass process times, native-off observations,
and scalar C are context. The primitive fused row is context
in the published Crumble table. The scored slope is the
difference in process time between the two windows divided
by 192,000,000 elements. Process and array initialization are
common to both windows. The staging work is timed. Both
native-on slopes must be positive in every round. The median
of all five within-round candidate/base slope ratios must be
at most 0.125.

Every observation checks the last-lane checksum against
scalar C at the same pass count. Separate untimed controls
compare the complete final output at 1,000, 4,099 and
1,000,000 elements in both native modes, and the checksum at
10,000,000. The native entry witness runs separately to
distinguish initializer and update entries, including zero
native update entries at 10,000,000.

The frozen sources use the original Crumble generator
`../run.py` and reference `../vector.c` at e14c1c2. To verify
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
