# Source-position filtered sum · ADR 0451

Signed plan `55205b8386894deaa8f6f8fe76fa5eeebf7dfbdd` on `a173bbe4af0a9142908c7b6c391bed1214800d1c`. Follower parent `3967dc1096d47cd5f3fcc45335026e3c052aefd8`. Cite the signed follower revision and SHA-256 of SHA256SUMS in the handoff for each scored phase.

## Procedure

On nano use `bash build.sh CLEAN_CHECKOUT FULL_REV DEST` with a fresh target for the base. Transfer that release and verify base.sha256 on optiplex before sizing. Build comparison runners in the same way. In separate scratch directories run `bash observe-build.sh CLEAN_CHECKOUT FULL_REV` for the base and save the patch and binary hashes. The observer uses an external source overlay, so its version can still say clean. Never time it for scores.

Work from a fresh optiplex directory with base, observer (base overlay) and this directory as sum_if_0451. Verify the manifest digest externally and each entry before use. Use only idle optiplex. Capture stderr, stdout, exit status, control logs and the entire result directories. Before A/A verify guard.py on the base and its plants, then plants.py with python3 -B. Replay those same controls at the start of every session. Run from the signed tree.

```
bash sum_if_0451/lease.sh aa MANIFEST
bash sum_if_0451/lease.sh prototype MANIFEST RUNNER REV SHA OBSERVER OBSERVER_SHA
bash sum_if_0451/lease.sh candidate MANIFEST RUNNER REV SHA OBSERVER OBSERVER_SHA
```

MANIFEST is the digest. Use separate directories per phase. lease.sh admits once at a one-minute load at most 0.50 with the exclusive lock and no competing bench or build process. Keep the lock through consecutive parts. A/A uses the identical clean base on both sides. Each scored part uses separate per-role caches and verifies both copied runners. Each comparison starts with the untimed witness, then filtered and samples. A/A uses filtered alone. Stop on the first failed required check, invalid measurement, failed witness, budget or score. No retries or filtering. Preserve all evidence and return the stop for review. An unavailable descriptive sample is reported and never disqualifies a score.

## Fixtures

showdown.py is the parent showdown generator. The base uses its exact filtered kernel. Both A/A roles run that program on the pinned base. Prototype and candidate compare it to the same source with only the inner reduction replaced by `total += x.iter().sum_if(|a| a > 0.0);`. The term uses source positions. The dyadic data make all sums exact. The independent oracle in fixtures.py uses the arithmetic series over quarter units −32 through 31. Multiplication by 37 permutes all residues mod 64. Thus 31 positive elements per period sum to 124, or 19,375,000 per 10M rows. The equality test keeps one zero per period.

Each descriptive block runs one reversed pair at 100M on each mask. For negzero, ge, eq and capture compare the ordered loop to the corresponding sum_if for a > −0.0, a >= 1.0, a == −0.0 and a > t with t = 1.0. For iter, sum and ordered both roles use identical programs calling x.iter().sum(), x.sum() and the original loop respectively. The same slope, process medians and interleaving apply. No descriptive result is scored.

DuckDB runs last in the descriptive session. Place the showdown CLI at ./duckdb (SHA-256 in cli.py). context.py uses the refreshed filtered query, the CLI timer real field, an uncompressed segment and row count check, a strict checksum and 60 s per child. The two orders are short then long and long then short. k on CPU 4 is 11 and 2 at 10M and 100M, and 75 and 10 on CPUs 0–15 as in f21e32fa. Only positive (sum of long timers − sum of short timers)/(3kn) is reported, separately. Missing or invalid context is reported as unavailable. DuckDB has no rnx ceilings or vote.

## Decisions

CPU one means 4 and all means 0–15. For each block run two preflights and two warmups (one per role each), then orders.json in order. The seed is the plan hash, phase and block. Each of the 12 adjacent pairs comprises an order and its reverse. Each round interleaves three repetitions of its four launches. A and B are base at k and 4k passes, C and D comparison at k and 4k. Each cell is the median perf duration_time in ns. Require positive slopes (long − short)/(3kn) and compute the comparison/base ratio for each round. The median of 24 ratios must be at most L. At least 10 of 12 pair geometric means must be strictly below L. In table order the limits are 0.70, 0.22, 0.70 and 0.20. For A/A require the inclusive interval 0.98–1.02 and the strict vote against 1.02 in both directions.

Compare the two half-session geometric means of round ratios per block. Allow at most 2% drift (larger divided by smaller minus one). Only a scored comparison whose largest comparison slope is strictly below L times its smallest base slope may exceed this. Exact products decide the boundaries. Report both role drifts, half medians, order strata and separate splits per role and pass count. Setup on CPUs 0–15 may itself be parallel. Descriptive samples run one reversed pair per block with the same medians, slopes and launch rules.

Use the ADR 0446 wrapper, budget 1099511627775, native on. Remove PERF_BUILDID_DIR both before and inside perf. Plain perf must lose the native marker and trip the ceiling in the negative control. Each process records allowed-CPU core and package throttle counters before and after. Report increases without exclusions or aggregating shared counts. For all timed rnx processes allow 30 s and 300 million + n(200 + 200p) retired user instructions at p passes. Check the ceiling with a gross interpreted load and boundary plants. Keep each launch timestamp and per-role absolute slopes. Apply no speed selection, retake or exclusion.

## Untimed witness

A separate 300 s timeout applies per child. Use one pass per witness. The base observer runs the original scored programs at both lengths and masks. The comparison observer repeats them and runs the four scored and eight descriptive sum_if cases. The clean comparison runner runs each program and size once with native off on CPU 4. The two labels for the original 100M loop reference identical bytes. Check output, binary, source, masks, event sequence, thermal evidence and exits. Preserve raw JSONL and checked witness JSON.

The base observer records the filtered-prefix proof before the compiler discards the nodes. After the header 9 input fill it requires one call of the certified header 28 on a single thread, successful return with n+3 fuel used and the committed exit. Require the same sequence on the comparison loop. No fill worker contributes to terminal participation.

Pin the comparison observer implementation, patch and binary digest with the reviewed native choice before any timing. Use the same overlay approach and keep the original-loop events. After setup, emit BEGIN n path at the actual terminal kernel dispatch (f64x2, portable or avx2, one path across this phase). Emit WORK lo hi ThreadId(id) kept for each successfully completed chunk or contiguous group on its executing thread, with the actual kept bit. Emit END n kept after a successful reduction with the combined kept bit. Require exact chunk-aligned coverage of [0,n) once, one thread on CPU 4 and two to eight on CPUs 0–15. Each interval includes a whole period and must report a match even for zero sums. Extra calls, gaps, overlaps, wrong flags and fallback fail. The implementation review checks the no-intermediate-array and no-per-row-call evidence in Decision 4.

## Sizing and budgets

Base-only sizing receipt `45aca2d2370fde4fc5b3a7ec0a07da4d28a2b0e615bb27df8a92cd2706337f69`. No throttle increases. The piloted pass counts give at least 177 ms of additional work at every scored limit. Freeze these counts without retuning. First, short and long are outer seconds at k, k and 4k. The last column gives the difference in perf duration times L.

Each part has a hard timeout of 2,690 s plus 5 s to kill including controls. The scored session projects to 947 s for A/A or 715 s at the limits, counting four first launches plus 144 short and 144 long per block and scaling only the comparison pass component. The separate sample session projects to 212 s for rnx at base rates (four first, 12 short and 12 long per block), plus 16 SQL launches with a maximum of 960 s in total. The witness has its own session for 4 base, 16 comparison and 15 native-off launches. Controls and admission fit within the same 45-minute cap on each session. Run the phases once, stopping on any required failure.

| Block | k | First s | Short s | Long s | At limit ms |
|---|---:|---:|---:|---:|---:|
| one-filtered-10000000 | 40 | 0.3666 | 0.3238 | 1.2198 | 627.2 |
| all-filtered-10000000 | 40 | 0.3210 | 0.3241 | 1.1989 | 192.5 |
| one-filtered-100000000 | 4 | 0.4389 | 0.4398 | 1.3247 | 619.7 |
| all-filtered-100000000 | 4 | 0.4092 | 0.4091 | 1.2942 | 177.0 |
| one-negzero-100000000 | 2 | 0.3933 | 0.3937 | 1.1559 | — |
| all-negzero-100000000 | 2 | 0.3599 | 0.3650 | 1.1252 | — |
| one-ge-100000000 | 2 | 0.3989 | 0.4021 | 1.1744 | — |
| all-ge-100000000 | 2 | 0.3702 | 0.3720 | 1.1419 | — |
| one-eq-100000000 | 2 | 0.4039 | 0.4051 | 1.1903 | — |
| all-eq-100000000 | 2 | 0.3772 | 0.3752 | 1.1556 | — |
| one-capture-100000000 | 2 | 0.3995 | 0.3984 | 1.1675 | — |
| all-capture-100000000 | 2 | 0.3721 | 0.3668 | 1.1312 | — |
| one-iter-100000000 | 2 | 0.2127 | 0.2115 | 0.4136 | — |
| all-iter-100000000 | 2 | 0.1368 | 0.1362 | 0.2082 | — |
| one-sum-100000000 | 2 | 0.2089 | 0.2083 | 0.4064 | — |
| all-sum-100000000 | 2 | 0.1348 | 0.1358 | 0.2060 | — |
| one-ordered-100000000 | 2 | 0.2921 | 0.2926 | 0.7370 | — |
| all-ordered-100000000 | 2 | 0.2634 | 0.2611 | 0.7047 | — |
