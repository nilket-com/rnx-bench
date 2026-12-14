# ADR 0446 db8658ae

Run bash counts_0446/launch.sh aa MANIFEST from the Optiplex work directory with the pinned base. MANIFEST is the SHA256SUMS digest. For prototype or candidate substitute the session name and append comparison path, full clean revision and binary digest. Supply SESSION-witness.json bound to the same manifest, revision and runner digest from separate observation-only instrumentation. Record active participants that processed rows per logical scan, including the caller if it ran a range. Check both pass counts in every scored shape, exact outputs and the cap on CPU 6. A single parallel call that covers multiple passes reports participation per scan. Use the same wrapper, CPU mask and short preflight for observation. Never include observation in timed processes.

Use fixed input x[i] = i * 37 modulo 64 against 32 (scalar or constant y), so exactly half match on complete periods at 1M and 10M. At 65,536 and 100M use x filled with 1 and all match. The descriptive mix variant repeats the 50% source at 100M. Count starts at zero and spans all passes.

A/B are base k/4k and C/D comparison k/4k. Each scored round repeats its four-letter order three times with fresh processes. Use median elapsed time per letter and (long minus short)/(3kn) for each slope. Use the median of 24 round ratios, 12 adjacent reversed pairs and the geometric half drift in decision.py. The requirement for at least 10 strict votes, exact products, A/A reciprocal votes for 1.02 blocks and the strict worst-case exception follow Decision 9. The P set is every even CPU 0 to 14. One means 6. All means 0 to 15. Each descriptive sample uses one reversed pair with one observation per cell after short preflight and warmup. No votes, drift or retries. Record unavailable on a failed descriptive measurement.

Keep raw perf output. Only cpu_core contributes on this P-only host. Verify the E-core CPU list is empty and discard offline PMU rows before the unchanged 0445 wrapper checks its ceiling. Any failed scored preflight, missing scored observation, invalid scored slope or failed witness stops. Run python3 -B plants.py offline before A/A. The planted scorer inputs use synthetic cells to isolate each decision, with no live measurements reused for scoring.

## Whole-session budget

Optiplex setup sample fd73f058 (sizing.jsonl, CPU 6, pinned runner, fresh process and full perf group per input). These durations include input generation. Use both roles at baseline speed. The shorter pass counts are 1024 at 65536, 100 at 1M, 24 at 10M and 1 at 100M except 2 on CPU 6. At 10M, k=10 would exceed the inherited instruction ceiling from input setup. The longer 100M serial window improves the precision of the 1.02 decision.

| Program | Short and long seconds, scalar | Short and long seconds, pair |
|---|---|---|
| 65536 | 0.1040 / 0.3463 | 0.1185 / 0.4060 |
| 1M | 0.1942 / 0.5504 | 0.2048 / 0.6051 |
| 10M | 0.7879 / 1.7323 | 0.8127 / 1.8116 |
| 100M CPU 6 | 0.3484 / 1.0825 | 0.4699 / 1.3317 |
| 100M other masks | 0.2254 / 0.6125 | 0.3348 / 0.7591 |
| 100M mixed diagnostic | 4.6565 / 5.0643 | 4.7943 / 5.1608 |

For each scored block charge 144 times the sum plus four short processes for preflight and warmup. Six A/A blocks total 1357 s. Ten comparison blocks total 1863 s. Eight diagnostics at four times the sum plus four short processes each add 181 s, including both mixed 100M samples in full even though their setup exceeds the ceiling and should yield unavailable. Allow 21 s at base speed for witnesses with a short preflight and warmup plus both windows per block. Total 34.4 min. Budget 44 min including 9.6 min for version checks, caches, observation overhead, scheduling, verification and variation. This forecast does not change acceptance or filter any process.
