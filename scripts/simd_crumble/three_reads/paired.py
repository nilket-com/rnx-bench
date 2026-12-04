"""Run the frozen ADR 0404 schedule against the base and candidate."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

FROZEN = Path(__file__).resolve().parent
CPU = 4
N = 10_000_000
THRESHOLD = 50
WINDOWS = (4, 16)
ROUNDS = range(1, 6)
LIMIT = 0.125
BASE = "14de248f0f1d3600bd72d5aea708020e7a8b67b3"
BASE_BUILD = "45a0b427ff4bd5782a8089f011d5538b258a71d1"
BASE_SHA = "a645416589846d95a1acbdac54a11d9db8b216ad8f1efd5199a76d3bbce7b6b6"
CASES = [
    (runner, source, mode)
    for runner in ("base", "candidate")
    for source, mode in (("hoisted", "on"), ("original", "on"),
                         ("original", "off"), ("element", "on"))
] + [("c", "fused", "-")]


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(argv, env):
    argv = list(map(str, argv))
    start = time.perf_counter_ns()
    result = subprocess.run(argv, check=True, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, env=env, timeout=120)
    return time.perf_counter_ns() - start, result


def output(text, c=False):
    fields = text.split()
    if len(fields) != (3 if c else 2):
        raise ValueError(f"Unexpected output fields: {fields}")
    return int(fields[0]), float(fields[1])


def frozen_schedule():
    subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"],
                   cwd=FROZEN, check=True)
    with (FROZEN / "schedule.tsv").open() as stream:
        order = [(int(row["round"]), row["runner"], row["source"], row["mode"],
                  int(row["passes"])) for row in csv.DictReader(stream, delimiter="\t")]
    expected = {(rnd, *case, k) for rnd in ROUNDS for case in CASES for k in WINDOWS}
    if len(order) != len(expected) or set(order) != expected:
        raise ValueError("Schedule has a missing, extra or duplicate cell")
    return order


def cpu_settings():
    cpu = Path(f"/sys/devices/system/cpu/cpu{CPU}/cpufreq")
    return {name: (cpu / name).read_text().strip()
            for name in ("scaling_driver", "scaling_governor",
                         "energy_performance_preference")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--revision", required=True, help="Full candidate commit")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    order = frozen_schedule()
    host = os.uname().nodename
    profile = cpu_settings()
    if host != "nano" or profile["energy_performance_preference"] != "performance":
        raise ValueError((host, profile))
    os.sched_setaffinity(0, {CPU})
    out = args.out.resolve()
    out.mkdir()
    (out / "tmp").mkdir()
    env = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", LC_ALL="C",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               POLARS_MAX_THREADS="1", RAYON_NUM_THREADS="1",
               XDG_CACHE_HOME=str(out / "cache"), TMPDIR=str(out / "tmp"))

    runners = {name: getattr(args, name).resolve(strict=True)
               for name in ("base", "candidate")}
    handles = {}
    for name, path in runners.items():
        _, version = run([path, "version"], env)
        handles[name] = dict(path=str(path), sha256=sha(path), version=version.stdout.strip())
    if handles["base"]["sha256"] != BASE_SHA or f"monorepo {BASE_BUILD};" not in handles["base"]["version"]:
        raise ValueError(("wrong base runner", handles["base"]))
    if (len(args.revision) != 40 or
            f"monorepo {args.revision};" not in handles["candidate"]["version"] or
            "dirty=false" not in handles["candidate"]["version"]):
        raise ValueError(("wrong candidate runner", handles["candidate"]))

    scalar = out / "scalar"
    cc = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off",
          FROZEN.parent / "pipeline.c", "-o", scalar]
    run(cc, env)
    _, gcc = run(["gcc", "--version"], env)

    def c_command(k):
        return [scalar, "fused", THRESHOLD, N, k]

    def rune_command(name, source, mode, k, debug=False):
        return [runners[name], "--color=never", "run", f"--native={mode}",
                "--budget", 2**40 - 1, *(["--debug-engine"] if debug else []),
                FROZEN / f"{source}-{k}.rn"]

    expected = {k: output(run(c_command(k), env)[1].stdout, c=True) for k in WINDOWS}
    # CLI engine route and count/sum parity are distinct from the untimed
    # native completion witness required by the ADR.
    parity = []
    for name in runners:
        for source in ("original", "hoisted", "element"):
            for mode in ("on", "off"):
                argv = rune_command(name, source, mode, WINDOWS[0], debug=True)
                _, observed = run(argv, env)
                engine = f"engine=execution native-requested={mode}"
                if engine not in observed.stderr or output(observed.stdout) != expected[WINDOWS[0]]:
                    raise ValueError(("route or output mismatch", argv, observed))
                parity.append(dict(runner=name, source=source, mode=mode,
                                   route=observed.stderr.strip(), output=output(observed.stdout)))

    samples = []
    stamps = {}
    with (out / "samples.jsonl").open("w", buffering=1) as raw:
        for rnd, name, source, mode, k in order:
            argv = c_command(k) if name == "c" else rune_command(name, source, mode, k)
            ns, observed = run(argv, env)
            got = output(observed.stdout, c=name == "c")
            if got != expected[k]:
                raise ValueError(("output differs from scalar C", argv, got, expected[k]))
            stamps[rnd, name, source, mode, k] = ns
            row = dict(round=rnd, runner=name, source=source, mode=mode, passes=k, ns=ns, output=got)
            samples.append(row)
            raw.write(json.dumps(row) + "\n")

    def slopes(case):
        return [(stamps[rnd, *case, WINDOWS[1]] - stamps[rnd, *case, WINDOWS[0]]) /
                (N * (WINDOWS[1] - WINDOWS[0])) for rnd in ROUNDS]

    summary = []
    for case in CASES:
        values = slopes(case)
        summary.append(dict(runner=case[0], source=case[1], mode=case[2],
                            ns_per_row=values, median_ns_per_row=statistics.median(values)))
    base = slopes(("base", "hoisted", "on"))
    candidate = slopes(("candidate", "hoisted", "on"))
    valid = all(value > 0 for value in base + candidate) and cpu_settings() == profile
    ratios = [c / b for c, b in zip(candidate, base, strict=True)] if valid else None
    median = statistics.median(ratios) if ratios else None
    passed = median is not None and median <= LIMIT
    report = out / "RESULT.json"
    receipt = dict(status="PASS" if passed else "FAIL", published_base=BASE,
                   revision=args.revision, handles=handles, host=host, cpu=CPU,
                   profile=profile, final_profile=cpu_settings(), n=N, threshold=THRESHOLD,
                   windows=WINDOWS, rounds=list(ROUNDS), gcc=gcc.stdout.splitlines()[0],
                   c_command=list(map(str, cc)), c_binary_sha256=sha(scalar),
                   manifest_sha256=sha(FROZEN / "SHA256SUMS"), parity=parity, expected=expected,
                   samples=samples, summary=summary, valid=valid, ratios=ratios,
                   median_candidate_over_base=median, limit=LIMIT)
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"{receipt['status']} {report}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
