# Independent writers · ADR 0450

Signed plan `9437f56f29c09566a494ee5976b8f94315a6ea06` on `95b1db748c3cf5854b13b7d136e6bc0d746d8bdc`. Follower parent `e091e6b50b60fdf6e61b8d1c566ec599e895590d`. Cite the signed follower revision and SHA-256 of SHA256SUMS in the handoff for each scored phase.

## Procedure

On nano use `bash build.sh CLEAN_CHECKOUT FULL_REV DEST` with a fresh target for the base. Transfer that release and verify base.sha256 on optiplex before sizing. Build comparison runners in the same way. In separate scratch directories run `bash observe-build.sh CLEAN_CHECKOUT FULL_REV` for each revision and save the patch and binary hashes. The observer uses an external source overlay, so its version can still say clean. Never time it for scores.

Work from a fresh optiplex directory with base, observer (base overlay) and this directory as writers_0450. Verify the manifest digest externally and each entry before use. Use only idle optiplex. Capture stderr, stdout, exit status, control logs and the entire result directories. Before A/A verify guard.py on the base and its plants, then plants.py with python3 -B. Replay those same controls at the start of every session. Run from the signed tree.

```
bash writers_0450/lease.sh aa MANIFEST
bash writers_0450/lease.sh prototype MANIFEST RUNNER REV SHA OBSERVER OBSERVER_SHA
bash writers_0450/lease.sh candidate MANIFEST RUNNER REV SHA OBSERVER OBSERVER_SHA
```

MANIFEST is the digest. Use separate directories per phase. lease.sh admits once at a one-minute load at most 0.50 with the exclusive lock and no competing bench or build process. Keep the lock through consecutive parts. A/A uses the identical clean base on both sides. Each scored part uses separate per-role caches and verifies both copied runners. Each comparison starts with the untimed witness, then writers, horner and samples. A/A uses writers then horner. Stop on the first failed required check, invalid measurement, failed witness, budget or score. No retries or filtering. Preserve all evidence and return the stop for review. An unavailable descriptive sample is reported and never disqualifies a score.

## Fixtures

showdown.py is the exact DuckDB showdown generator and its separate rational oracle from the follower parent. fixtures.py writes the .rn files and EXPECTED.json. AXPY uses the original kernel, x = (37i mod 64)/4 − 8 and y = (11i mod 32)/2 − 8. Compound and Horner use the original collect loops with the allocation of z moved before the pass loop, x = (37i mod 8)/2 − 2 and the same y where needed. Each pass sums z[pass mod n] into a checksum. The oracle uses fractions and integer powers on the 64-row period, independent of the emitted expressions. The suffixes _sum, _collect and _kernel denote unmodified showdown programs, including the original allocation and terminal behavior. One pass of every witness uses its own frozen checksum.

## Decisions

CPU one means 4 and all means 0–15. For each block run two preflights and two warmups (one per role each), then orders.json in order. The seed is the plan hash, phase and block. Each of the 12 adjacent pairs comprises an order and its reverse. Each round interleaves three repetitions of its four launches. A and B are base at k and 4k passes, C and D comparison at k and 4k. Each cell is the median perf duration_time in ns. Require positive slopes (long − short)/(3kn) and compute the comparison/base ratio for each round. The median of 24 ratios must be at most L. At least 10 of 12 pair geometric means must be strictly below L. In table order the limits are 1.02, 0.25, 1.02, 0.25, 1.02, 0.28, 0.05 and 0.01. For A/A require the inclusive interval 0.98–1.02 and the strict vote against 1.02 in both directions.

Compare the two half-session geometric means of round ratios per block. Allow at most 2% drift (larger divided by smaller minus one). Only a scored comparison whose largest comparison slope is strictly below L times its smallest base slope may exceed this. Exact products decide the boundaries. Report both role drifts, half medians, order strata and separate splits per role and pass count. Setup on CPUs 0–15 may itself be parallel. Descriptive samples run one reversed pair per block with the same medians, slopes and launch rules.

Use the ADR 0446 wrapper, budget 1099511627775, native on. Remove PERF_BUILDID_DIR both before and inside perf. Plain perf must lose the native marker and trip the ceiling in the negative control. Each process records allowed-CPU core and package throttle counters before and after. Report increases without exclusions or aggregating shared counts. For base Horner and limits, including both sides of A/A and the original sample endings, allow 60 s and 300 million + n(200 + 12000p) retired user instructions at p passes. For all other timed processes, including every actual comparison-side form, allow 30 s and 300 million + n(200 + 200p). Plants check both sides of these limits and gross interpreted loads. Only the witness establishes the actual routes.

## Untimed witness

Use a 300 s timeout per process. witness.py checks every one-pass source, checksum, binary, CPU mask, exit and thermal record. The base observer runs all scored cases. The comparison observer runs those and every original writer at 10M and 100M on both masks. The clean comparison runner runs native off on CPU 4 at 10M and also 4M for Horner, including both original endings. Keep raw JSONL and the checked witness JSON for replay.

INIT records completed modular input jobs separately. CERT reports two-source, live and independent bits. SERIAL records actual committed ranges. PAR records each validated range and the executing thread ID, after the native call. Require exact tiling and a single matching certificate. Base AXPY and compound stage on one thread. Base Horner must show interpreted stores at each 1,024-row checkpoint after setup. Every independent comparison writer runs live with one participant on CPU 4 and two through eight on CPUs 0–15. Fused keeps one and eight respectively. Cumulative sum requires the carried live certificate and one participant on either mask. Extra, mixed or missing work fails.

## C context

Inventory REPORT.md d434665f and slopes.tsv give the following out-of-place AXPY medians in ns/row. GCC 15.2.0 used `-O3 -march=native -ffp-contract=off -fopenmp` on axpy.c with dynamic teams off. No small-size or other C measurement is implied.

| Rows | One thread on CPU 4 | Eight threads on CPUs 0–15 |
|---|---:|---:|
| 10M | 0.773 | 0.335 |
| 100M | 0.793 | 0.357 |

## Sizing and budgets

Base-only sizing receipt `bb9b30f47dc3ddc2893f61b17c834b67f16ee0860a2dc7cbfe4cb1d07fd13814`. No throttle increases. Keep the piloted k values. First, short and long are outer seconds at k, k and 4k. The last column gives the measured long minus short perf duration times L. No comparison data enters sizing.

Each part has a hard 2,690 s timeout plus 5 s to kill, within 45 minutes including its controls and warmups. Count four first launches plus 144 short and 144 long per scored block. Scale just the comparison pass component for estimates at the limits. The first six blocks (writers) project to 1,377 s A/A and 1,202 s comparison. The final two (horner) project to 1,173 s and 612 s. The separate descriptive part projects to 1,728 s at base rates with four first, 12 short and 12 long per block. The separate witness part allows 2,690 s for 8 base, 56 comparison and 18 native-off launches plus controls. No other observations count toward a score.

| Block | k | First (s) | Short (s) | Long (s) | Added at L (ms) |
|---|---:|---:|---:|---:|---:|
| one-axpy-10000000 | 10 | 0.3535 | 0.2678 | 0.9311 | 676.5 |
| all-axpy-10000000 | 10 | 0.2650 | 0.2629 | 0.9180 | 163.8 |
| one-axpy-100000000 | 1 | 0.5658 | 0.5669 | 1.2304 | 676.8 |
| all-axpy-100000000 | 1 | 0.5071 | 0.5099 | 1.1692 | 164.9 |
| one-compound-100000000 | 1 | 0.5812 | 0.5802 | 1.2882 | 722.4 |
| all-compound-100000000 | 1 | 0.5204 | 0.5238 | 1.2378 | 196.7 |
| one-horner-4000000 | 1 | 0.8258 | 0.8242 | 3.2248 | 120.0 |
| all-horner-4000000 | 1 | 0.8260 | 0.8299 | 3.2226 | 23.9 |
| one-dot_collect-100000000 | 1 | 0.5571 | 0.5563 | 1.4288 | — |
| all-dot_collect-100000000 | 1 | 0.5006 | 0.4989 | 1.3794 | — |
| one-compound_sum-100000000 | 1 | 0.6080 | 0.6070 | 1.6377 | — |
| all-compound_sum-100000000 | 1 | 0.5299 | 0.5349 | 1.4878 | — |
| one-compound_collect-100000000 | 1 | 0.5789 | 0.5786 | 1.5109 | — |
| all-compound_collect-100000000 | 1 | 0.5200 | 0.5200 | 1.4592 | — |
| one-four_sum-100000000 | 1 | 0.6611 | 0.6618 | 1.8471 | — |
| all-four_sum-100000000 | 1 | 0.5778 | 0.5794 | 1.7022 | — |
| one-four_collect-100000000 | 1 | 0.6232 | 0.6223 | 1.6951 | — |
| all-four_collect-100000000 | 1 | 0.5668 | 0.5651 | 1.6355 | — |
| one-horner_sum-10000000 | 1 | 2.0387 | 2.0370 | 8.0610 | — |
| all-horner_sum-10000000 | 1 | 2.0360 | 2.0359 | 8.0696 | — |
| one-horner_collect-10000000 | 1 | 2.0349 | 2.0358 | 8.0637 | — |
| all-horner_collect-10000000 | 1 | 2.0380 | 2.0385 | 8.0568 | — |
| one-limits_sum-10000000 | 1 | 3.2176 | 3.2205 | 12.7829 | — |
| all-limits_sum-10000000 | 1 | 3.2125 | 3.2297 | 12.7989 | — |
| one-limits_collect-10000000 | 1 | 3.2290 | 3.2223 | 12.7661 | — |
| all-limits_collect-10000000 | 1 | 3.2141 | 3.2166 | 12.7711 | — |
| one-axpy_kernel-100000000 | 1 | 0.5649 | 0.5666 | 1.2313 | — |
| all-axpy_kernel-100000000 | 1 | 0.5102 | 0.5071 | 1.1764 | — |
| one-fused_kernel-100000000 | 1 | 0.4288 | 0.4282 | 0.6808 | — |
| all-fused_kernel-100000000 | 1 | 0.3229 | 0.3228 | 0.4288 | — |
| one-cumsum_kernel-100000000 | 1 | 0.2894 | 0.2891 | 0.4934 | — |
| all-cumsum_kernel-100000000 | 1 | 0.2593 | 0.2598 | 0.4666 | — |
| one-axpy_kernel-65536 | 512 | 0.0808 | 0.0799 | 0.2702 | — |
| all-axpy_kernel-65536 | 512 | 0.0798 | 0.0818 | 0.2700 | — |
| one-axpy_kernel-1000000 | 32 | 0.0844 | 0.0843 | 0.2740 | — |
| all-axpy_kernel-1000000 | 32 | 0.0847 | 0.0854 | 0.2764 | — |
