# ADR 0448 · 27a8445d

Build the installed release on nano with build.sh from a clean checkout and copy it to Optiplex. Verify the base using base.sha256. Run from a fresh directory with base and iter_0448. Use Python 3 without optimization. Run guard.py and plants.py before qualification. Use the exclusive benchmark lock and timeout -k 5s 2700s bash iter_0448/launch.sh aa MANIFEST, with the SHA-256 of SHA256SUMS. For prototype or candidate replace aa with the session name and append the runner path, full revision and digest. Both roles are identical copies of that session's runner. Only the source changes between roles in a comparison. Each session runs once, in insertion order from fixtures.py. Failures of scored processes, witnesses, preflight, scores or the session budget stop the record. Retain failures. No filtering or retuning.

Use the 0446 wrapper inherited via 0447 (30 seconds, 300M + n(200 + 100p) instructions, on the P-only host). Source operands x=2, y=3 give exact dyadic totals in every order. The independent rational compound result is 4 per row versus 6 for dot. Collect observes pass modulo n before leaving the local scope. CPU 4 alone or all logical CPUs 0–15 as named. A/B are today's k/4k, C/D the iterator's k/4k. A/A uses today's programs for both, with the same dot reference qualifying compound at identical inputs and k. Each round repeats its four launches three times. Divide the difference of long and short median wall durations by 3kn. Score 24 positive round ratios and 12 reversed-pair products with exact rational comparisons. Decision 8 caps drift at 2% with strict worst-cross-ratio exception only outside A/A. A/A requires the inclusive 0.98–1.02 interval and ten strict votes in each direction against 1.02. Other limits are in fixtures.py. Report split, role drift and order diagnostics. Descriptive blocks use one reversed pair with one process per cell and no votes or drift. Report unavailable on diagnostic failure.

Before each comparison provide SESSION-witness.json bound to the manifest, revision and clean runner hash. Use the one-pass sources in each scored shape with the specified mask and a separate observation build. Require one entry, full coverage, the route and active participants checked in witness.py, and a matching native-off checked run. Keep observer patch, hashes and raw outputs separately. Charge all witness launches to the comparison's 2700-second wall budget by subtracting elapsed witness time from its outer timeout. No observation build enters timing.

## Session sizing

One session per phase. Sizing on clean 41245327 with size.py and the same wrapper includes startup, input setup and perf. No candidate pilots. Keep starting k for each block. Budget 2700 seconds per phase including all launches and preflights. A/A estimates 1559 s for eight distinct references. Prototype and candidate each estimate 1847 s for nine blocks plus about 15 s of descriptive launches. Reserve the remaining time for witnesses, checks and variation. Estimates use 144 times short plus long, plus two preflights and two warmups per block. The first two columns of durations are the first and repeated short launches.

Sizing receipt SHA-256 70ed079da26c36de0a2b9aa368e9d060a73559e2cc9ff7c36015b9d00bdf173f

| Block | k | First (s) | Short (s) | Long (s) |
|---|---:|---:|---:|---:|
| one-sum-1000000 | 1024 | 0.1519 | 0.1072 | 0.3708 |
| one-sum-100000000 | 10 | 0.4227 | 0.4229 | 1.4165 |
| all-sum-100000000 | 28 | 0.4209 | 0.4200 | 1.4019 |
| one-dot-1000000 | 640 | 0.1420 | 0.1419 | 0.5073 |
| one-dot-100000000 | 6 | 0.4827 | 0.4850 | 1.4151 |
| all-dot-100000000 | 14 | 0.5005 | 0.5015 | 1.4851 |
| one-collect-100000000 | 1 | 0.3362 | 0.3359 | 0.8210 |
| all-collect-100000000 | 1 | 0.2881 | 0.2879 | 0.6306 |
| one-collect-1000000 | 32 | 0.0478 | 0.0467 | 0.1252 |
| one-sum-65536 | 4096 | 0.0333 | 0.0326 | 0.0892 |
| one-dot-65536 | 4096 | 0.0503 | 0.0549 | 0.1701 |
| one-compound-65536 | 4096 | 0.0496 | 0.0503 | 0.1603 |
| all-ordered-100000000 | 2 | 0.4994 | 0.5007 | 1.4967 |
