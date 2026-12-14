# ADR 0447 e8313374

Build on strix using build.sh with the clean tree, full revision and a fresh output path. Verify the installed binary digest after copying to idle optiplex. From a dedicated directory containing base, run python3 -B counts_0447/plants.py then bash counts_0447/launch.sh aa MANIFEST with the SHA-256 of SHA256SUMS. For prototype and candidate use the session name in place of aa and append the comparison binary, full revision and binary digest.

Use the unchanged 0446 perf wrapper including environment cleanup, 30 second timeout and upper instruction bound. Preserve raw perf data. Validate the P-only host before ignoring offline atom events. Each scored process must produce the exact integer, valid counters and positive elapsed time. Failure of any scored preflight, observation, slope or witness stops the record. Keep the first outcome.

Each scored scan compares x filled with 1 against 32 or y filled with 32. The outer latch adds j modulo n to force one entry per scan. One means CPU 4 and all means 0–15. Descriptive blocks below the first eight use half hits for mix, omit the latch adjustment for nest and otherwise use the scored pattern. Descriptive blocks use the first reversed pair with one process per cell, without votes or drift. Report unavailable for a failed descriptive sample.

A/B denote base k/4k, C/D comparison k/4k, both roles base for A/A. Repeat each frozen order three times per round. For each role subtract median short wall ns from median long and divide by 3kn. Compare 24 round ratios by median and 12 adjacent reversed pairs by geometric mean, using integer products. Apply Decision 8 limits in fixtures.py, strict 10 votes and geometric half drift in decision.py. Only the all-CPU scalar A/A uses the relaxed 5% point and 8% drift. Other A/A blocks require reciprocal votes, 2% point and 2% drift. No A/A exception. Report splits and per-role drift separately.

Before each comparison supply SESSION-witness.json with manifest, revision, runner and blocks. Observe the same sources, masks, both pass counts, environment and wrapper separately from timing. Record per-scan active participants and counts of rows by route for both instrumented kernel and forced portable builds. Retain observer hashes, patches and raw receipts. Require complete row coverage each scan, at most one final 32,768-row range assigned to generated code on the accelerated path, and only generated work in portable mode. Check the actual design bound against the observation separately if tighter.

## Session sizing

Optiplex base sizing.jsonl 5939b80e. Fresh process seconds include wrapper and setup. Keep the signed starting pass counts.

| Block | k | Short | Long |
|---|---:|---:|---:|
| one-iscalar-1000000 | 128 | 0.2440 | 0.5739 |
| one-fscalar-1000000 | 128 | 0.1673 | 0.6009 |
| one-iscalar-100000000 | 2 | 0.3144 | 0.9735 |
| all-iscalar-100000000 | 16 | 0.3471 | 1.0985 |
| one-ipair-1000000 | 128 | 0.1971 | 0.7150 |
| one-fpair-1000000 | 128 | 0.2025 | 0.7498 |
| one-ipair-100000000 | 2 | 0.4617 | 1.3044 |
| all-ipair-100000000 | 12 | 0.4643 | 1.3322 |
| one-iscalarmix-1000000 | 128 | 0.1798 | 0.5446 |
| all-iscalarmix-10000000 | 24 | 0.4389 | 0.5478 |
| all-iscalarnest-100000000 | 16 | 0.3542 | 1.1353 |
| one-iscalar-65536 | 1024 | 0.0911 | 0.3123 |
| one-ipairmix-1000000 | 128 | 0.2216 | 0.7327 |
| all-ipairmix-10000000 | 24 | 0.4696 | 0.6372 |
| all-ipairnest-100000000 | 12 | 0.4010 | 1.0864 |
| one-ipair-65536 | 1024 | 0.1131 | 0.3948 |

At base speed, charge 144 times short plus long and four extra short processes per scored block for preflight and warmup, 1,413.1 seconds for A/A. Comparisons add 39.7 seconds for descriptive blocks at four times short plus long and four extra short launches each, plus 29.1 seconds for witnesses at three short and one long per route per scored block. Allow 40 minutes per session including roughly 15 minutes for instrumentation, verification, startup, version checks and variation. Builds are separate.
