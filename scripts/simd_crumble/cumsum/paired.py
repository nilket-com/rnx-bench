"""Run the frozen ADR 0405 baseline or paired cumsum comparison on Nano."""

import argparse
from array import array
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
N = 1_000_000
K = 64
WINDOWS = (K, 4 * K, 1)
ROUNDS = range(1, 6)
CPU = 4
LIMIT = 0.125
PLAN = "c239d511c93f5be2df6f7d19f6cbf4b68abc36e6"
BASE = "8e5a840cac68baa106299323305f1af9d280ed05"
BASE_BUILD = "471b7fc25c45d024f60fdc24e844331aa2dfa200"
BASE_SHA = "b6c9ca2034eca1641e45b53b824882b949878a9ffb5c8afcb1ce36706cdaa744"
CASES = (("base", "on"), ("candidate", "on"), ("base", "off"),
         ("candidate", "off"), ("scalar", "-"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def profile():
    path = Path(f"/sys/devices/system/cpu/cpu{CPU}/cpufreq")
    return {name: (path / name).read_text().strip() for name in
            ("scaling_driver", "scaling_governor", "energy_performance_preference")}


def schedule():
    subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=HERE, check=True)
    with (HERE / "schedule.tsv").open() as stream:
        order = [(int(row["round"]), row["runner"], row["mode"], int(row["passes"]))
                 for row in csv.DictReader(stream, delimiter="\t")]
    expected = {(rnd, *case, k) for rnd in ROUNDS for case in CASES for k in WINDOWS}
    if len(order) != len(expected) or set(order) != expected:
        raise ValueError("Missing, extra or duplicate observation in the frozen schedule")
    return order


def run(argv, env):
    argv = list(map(str, argv))
    start = time.perf_counter_ns()
    result = subprocess.run(argv, check=True, stdin=subprocess.DEVNULL,
                            capture_output=True, env=env, timeout=300)
    return time.perf_counter_ns() - start, result


def numeric(stdout, n):
    values = array("d", map(float, stdout.split()))
    if len(values) != n:
        raise ValueError(f"Expected {n} values, got {len(values)}")
    return values.tobytes()


def compare(args, out):
    order = schedule()
    host = os.uname().nodename
    initial_profile = profile()
    if host != "nano" or initial_profile["energy_performance_preference"] != "performance":
        raise ValueError((host, initial_profile))
    os.sched_setaffinity(0, {CPU})
    env = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", LC_ALL="C",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               POLARS_MAX_THREADS="1", RAYON_NUM_THREADS="1",
               XDG_CACHE_HOME=str(out / "cache"))

    paths = {"base": args.base.resolve(strict=True)}
    if args.candidate:
        paths["candidate"] = args.candidate.resolve(strict=True)
    handles = {}
    for name, path in paths.items():
        _, version = run([path, "version"], env)
        handles[name] = dict(path=str(path), sha256=sha(path), version=version.stdout.decode().strip())
        build = BASE_BUILD if name == "base" else args.revision
        if f"monorepo {build};" not in handles[name]["version"] or "dirty=false" not in handles[name]["version"]:
            raise ValueError(("wrong runner build", name, handles[name]))
    if handles["base"]["sha256"] != BASE_SHA:
        raise ValueError(("wrong base binary", handles["base"]))

    scalar = out / "scalar"
    c_source = HERE.parent / "vector.c"
    cc = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off", c_source, "-o", scalar]
    run(cc, env)
    _, gcc = run(["gcc", "--version"], env)

    def c_run(n, passes, full=False):
        return run([scalar, "cumsum", n, passes, *(["full"] if full else [])], env)

    def rune_run(name, mode, n, passes, full=False, debug=False):
        suffix = "-full" if full else ""
        source = HERE / f"cumsum-{n}-{passes}{suffix}.rn"
        argv = [paths[name], "--color=never", "run", f"--native={mode}",
                "--budget", 2**40 - 1, *(["--debug-engine"] if debug else []), source]
        with tempfile.TemporaryDirectory(prefix="rnx0405-") as tmp:
            ns, result = run(argv, dict(env, TMPDIR=tmp))
        if debug and f"engine=execution native-requested={mode}" not in result.stderr.decode():
            raise ValueError(("unexpected CLI route", name, mode, result.stderr))
        return ns, result, sha(source)

    expected = {k: numeric(c_run(N, k)[1].stdout, 1) for k in WINDOWS}
    parity = []
    for n, full in ((1_000, True), (4_099, True), (N, True), (10_000_000, False)):
        wanted = numeric(c_run(n, 3, full)[1].stdout, n if full else 1)
        for name in paths:
            for mode in ("on", "off"):
                _, result, source_sha = rune_run(name, mode, n, 3, full=full, debug=True)
                data = numeric(result.stdout, n if full else 1)
                if data != wanted:
                    raise ValueError(("C output mismatch", name, mode, n))
                parity.append(dict(runner=name, mode=mode, n=n, passes=3, full=full,
                                   route=result.stderr.decode().strip(), source_sha256=source_sha,
                                   value_bits_sha256=digest(data)))

    stamps = {}
    samples = []
    with (out / "samples.jsonl").open("w", buffering=1) as raw:
        for rnd, name, mode, k in order:
            if name == "scalar":
                ns, result = c_run(N, k)
                source_sha = sha(c_source)
            elif name in paths:
                ns, result, source_sha = rune_run(name, mode, N, k)
            else:
                continue
            if numeric(result.stdout, 1) != expected[k]:
                raise ValueError(("C checksum mismatch", rnd, name, mode, k))
            stamps[rnd, name, mode, k] = ns
            row = dict(round=rnd, runner=name, mode=mode, passes=k, ns=ns,
                       checksum=float(result.stdout), source_sha256=source_sha)
            samples.append(row)
            raw.write(json.dumps(row) + "\n")

    summary = []
    scored = {}
    for name, mode in CASES:
        if name != "scalar" and name not in paths:
            continue
        slopes = [(stamps[rnd, name, mode, 4 * K] - stamps[rnd, name, mode, K]) /
                  (3 * K * N) for rnd in ROUNDS]
        first = [stamps[rnd, name, mode, 1] / 1e6 for rnd in ROUNDS]
        summary.append(dict(runner=name, mode=mode, slopes_ns_per_element=slopes,
                            median_ns_per_element=statistics.median(slopes),
                            one_pass_ms=first, median_one_pass_ms=statistics.median(first)))
        if mode == "on":
            scored[name] = slopes
    final_profile = profile()
    valid = final_profile == initial_profile and all(
        slope > 0 for slopes in scored.values() for slope in slopes)
    ratios = ([c / b for c, b in zip(scored["candidate"], scored["base"], strict=True)]
              if valid and "candidate" in paths else None)
    median = statistics.median(ratios) if ratios else None
    passed = valid and (median is not None and median <= LIMIT if args.candidate else True)
    return dict(status="PASS" if passed else "FAIL", kind="paired" if args.candidate else "baseline",
                plan=PLAN, published_base=BASE, revision=args.revision, handles=handles,
                host=host, cpu=CPU, profile=initial_profile, final_profile=final_profile,
                n=N, k=K, rounds=list(ROUNDS), gcc=gcc.stdout.decode().splitlines()[0],
                c_command=list(map(str, cc)), c_binary_sha256=sha(scalar),
                manifest_sha256=sha(HERE / "SHA256SUMS"), parity=parity, samples=samples,
                summary=summary, valid=valid, ratios=ratios, median_candidate_over_base=median,
                limit=LIMIT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.candidate) != bool(args.revision) or (args.revision and len(args.revision) != 40):
        parser.error("Paired mode needs both --candidate and its full --revision")
    out = args.out.resolve()
    out.mkdir()
    report = out / "RESULT.json"
    try:
        receipt = compare(args, out)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        receipt = dict(status="FAIL", error=str(error))
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            receipt["stderr_tail"] = error.stderr[-3000:].decode(errors="replace")
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"{receipt['status']} {report}")
    raise SystemExit(receipt["status"] != "PASS")


if __name__ == "__main__":
    main()
