# Modular index fills · ADR 0449 · 6b39b170

Use a clean release built on nano with build.sh and the full revision, copied byte for byte to idle optiplex. Set the working directory to a fresh directory containing base, observer and fill_0449. The guard uses the inventory's separately instrumented base observer (patch SHA-256 98c6121f4695c1a07ab951fefd07f8679f720dddef1a489acf2df0acb7d2d6be). Only the control runs plain perf. It must lose the native fill marker and exceed the ceiling. The scrubbed observer must complete the fill. No instrumented binary enters scoring.

Before each session verify SHA256SUMS against its frozen digest and all entries against SHA256SUMS. Run guard.py and plants.py using python3 -B and retain both logs. Reserve the exclusive rnx-vs-scala-bench lock and use timeout -k 5s with the remaining budget. Run bash fill_0449/launch.sh aa MANIFEST with the digest. For prototype and candidate replace aa with the phase name and append the separate clean runner path, full revision and SHA-256. Keep distinct role cache directories. Each session runs once. Stop on the first scored failure, failed control, witness, preflight, warmup or budget and retain the receipts. No filtering or retries.

## Inputs and rules

Both roles run the identical .rn file, using CPU 4 for one or CPUs 0–15 for all. Each process allocates zero-filled packed arrays once. Each pass writes n rows and samples row pass modulo n of every output. The zero-pass pair samples the last initialized row. fixtures.py computes EXPECTED.json separately by summing integer quarters with divmod, then dividing once. Every intermediate is exact. The x form uses (37i mod 64) / 4 − 8. The pair uses (37i mod 8) / 2 − 2 and (11i mod 32) / 2 − 8.

A/B run the base at k/4k passes and C/D the comparison at k/4k. A/A uses two identical copies of the base. Run blocks in fixtures.py insertion order and launches in orders.json order seeded by the full signed plan revision, session and block. Repeat each round's order three times, interleaving the four cells. Each cell is the median of its three perf duration_time readings. Divide the positive long minus short difference by 3kn. Score the median of 24 comparison/base ratios against L inclusively and require ten of twelve adjacent reversed pairs strictly below L by geometric mean. L is 0.40 on CPU 4 and 0.15 on all CPUs. A/A needs the inclusive 0.98–1.02 median and ten strict votes in each direction against 1.02.

Compare products of ratios over the two halves exactly, allowing at most 2% geometric drift. Only a scored comparison with the slowest comparison slope strictly below L times the fastest base slope may exceed the cap. Report role drifts, older half medians, order strata and each role's split classifications per pass count. Keep all samples. Descriptive blocks in comparison sessions use one reversed pair with three launches per cell per round. Report both slopes and ratios for the smaller sizes. For fresh use zero/one passes instead of k/4k and direct medians of six process durations per role and pass count. A descriptive failure is reported as unavailable.

Native execution is requested with budget 1099511627775. Clear PERF_BUILDID_DIR before perf and again inside it. Use the ADR 0446 process timeout of 30 seconds and ceiling of 300 million + n(200 + 100p) retired user instructions for p passes. Retain raw counters. Record per-CPU core and package counters around each launch as in 8715c67, report increases per launch and never sum shared counts or exclude samples.

## Witness

Before each comparison supply SESSION-witness.json binding manifest, revision and runner to the clean runner and a blocks map for witness.py. Run in block order then base, comparison, portable and off order, once apiece on the named mask with the one-pass source. Keep the separate observer builds, hashes, patch and raw logs. Record output, exit, route, entry count, the thermal launch record with elapsed null and actual completed jobs as [first, end-exclusive, participant, destinations, variant]. Label the caller 0. Require exact coverage, the base serial Fill route and the AVX2 kernel with only the caller on CPU 4 and multiple active participants on the full mask. Force portable on the caller. Check the output again with native off.

## Context from the inventory

Median C ns per row, excluding allocation. The eight-thread case includes spawning and joining. These reference rates are context for the descriptive and scored measurements. There was no small-size C run. Source reference.c dcfec923, score.log baf59ff1.

| Form | Rows | Scalar | AVX2 | Eight threads |
|---|---:|---:|---:|---:|
| x | 10M | 0.467 | 0.437 | 0.142 |
| x | 100M | 0.487 | 0.489 | 0.161 |
| pair | 10M | 0.867 | 0.694 | 0.333 |
| pair | 100M | 0.882 | 0.710 | 0.359 |

## Base sizing and partition

One session per phase, each capped at 2,700 seconds including controls, preflights, warmups and any witnesses. Estimates from the outer durations below give 1798 s for A/A and 1216 s at the limits plus about 51 s of descriptive work per comparison. The remainder covers controls, copies, witness time and variation. Per block count 144 short and 144 long launches plus two preflights and two warmups. For comparison estimates scale only the per-pass component on the comparison side. Keep k as piloted. Added time is L times the measured perf duration difference. No retuning.

Base sizing receipt SHA-256 e52a6ee89da867bf880912b448b24652eff3c8226d76bab16bbbe5d7de890c24 with no flagged launches.

| Block | k | First (s) | Short (s) | Long (s) | Added at L (ms) |
|---|---:|---:|---:|---:|---:|
| one-x-10000000 | 12 | 0.2810 | 0.2374 | 0.8751 | 255.1 |
| all-x-10000000 | 12 | 0.2377 | 0.2381 | 0.8764 | 95.7 |
| one-x-100000000 | 2 | 0.4499 | 0.4492 | 1.5127 | 425.5 |
| all-x-100000000 | 2 | 0.4489 | 0.4481 | 1.5149 | 160.0 |
| one-pair-10000000 | 8 | 0.2758 | 0.2753 | 0.9974 | 288.9 |
| all-pair-10000000 | 8 | 0.2753 | 0.2740 | 1.0007 | 109.0 |
| one-pair-100000000 | 1 | 0.4744 | 0.4764 | 1.3783 | 360.7 |
| all-pair-100000000 | 1 | 0.4764 | 0.4763 | 1.3788 | 135.4 |
| one-x-65536 | 512 | 0.0761 | 0.0738 | 0.2516 | — |
| all-x-65536 | 512 | 0.0741 | 0.0737 | 0.2528 | — |
| one-x-1000000 | 32 | 0.0755 | 0.0741 | 0.2425 | — |
| all-x-1000000 | 32 | 0.0736 | 0.0737 | 0.2433 | — |
| one-pair-65536 | 256 | 0.0668 | 0.0655 | 0.2181 | — |
| all-pair-65536 | 256 | 0.0669 | 0.0663 | 0.2180 | — |
| one-pair-1000000 | 24 | 0.0914 | 0.0911 | 0.3087 | — |
| all-pair-1000000 | 24 | 0.0919 | 0.0913 | 0.3074 | — |
| one-fresh-100000000 | 0 | 0.1716 | 0.1717 | 0.4765 | — |
| all-fresh-100000000 | 0 | 0.1714 | 0.1712 | 0.4753 | — |
