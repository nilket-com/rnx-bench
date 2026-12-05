"""Measure the three frozen ADR 0408 writer rows on nano."""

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

from freeze import CASES, PARITY, ROUNDS, SIZE, WINDOWS, WRITERS, order, source_name

HERE = Path(__file__).resolve().parent
CPU = 4
LIMIT = 0.125
PLAN = "20b19212fd08c0cc92bc6986d81741e059a4ed45"
BASE = "34a57162599060fab7f1b303c406f814918a6f14"
BASE_BUILD = "299cef12220d834431acc50ce1958da78978618d"
BASE_SHA = "9f455e11ded1cf8ff329bdfefb5e84d4bcd2d3570c47178770ec69d4abc62c7e"
PROFILE = {
    "scaling_driver": "intel_pstate",
    "scaling_governor": "powersave",
    "energy_performance_preference": "performance",
    "no_turbo": "0",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def profile():
    root = Path("/sys/devices/system/cpu")
    cpu = root / f"cpu{CPU}/cpufreq"
    return {
        "scaling_driver": (cpu / "scaling_driver").read_text().strip(),
        "scaling_governor": (cpu / "scaling_governor").read_text().strip(),
        "energy_performance_preference": (
            cpu / "energy_performance_preference"
        ).read_text().strip(),
        "no_turbo": (root / "intel_pstate/no_turbo").read_text().strip(),
    }


def schedule():
    subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=HERE, check=True)
    with (HERE / "schedule.tsv").open() as stream:
        rows = [
            (int(r["round"]), r["writer"], r["runner"], r["mode"], int(r["passes"]))
            for r in csv.DictReader(stream, delimiter="\t")
        ]
    if rows != list(order()):
        raise ValueError("Frozen schedule differs from the declared order")
    return rows


def run(argv, env):
    start = time.perf_counter_ns()
    result = subprocess.run(
        list(map(str, argv)), check=True, stdin=subprocess.DEVNULL,
        capture_output=True, env=env, timeout=120,
    )
    return time.perf_counter_ns() - start, result


def values(data, count):
    result = array("d", map(float, data.split()))
    if len(result) != count:
        raise ValueError(f"Expected {count} values, got {len(result)}")
    return result.tobytes()


def compare(args, out):
    rows = schedule()
    host = os.uname().nodename
    start_profile = profile()
    if host != "nano" or start_profile != PROFILE:
        raise ValueError((host, start_profile))
    os.sched_setaffinity(0, {CPU})
    env = dict(
        os.environ, RNX_CONFIG="", NO_COLOR="1", LC_ALL="C",
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
        POLARS_MAX_THREADS="1", RAYON_NUM_THREADS="1", XDG_CACHE_HOME=str(out / "cache"),
    )
    env.pop("PERF_BUILDID_DIR", None)
    paths = {"base": args.base.resolve(strict=True)}
    if args.candidate:
        paths["candidate"] = args.candidate.resolve(strict=True)
    handles = {}
    for name, path in paths.items():
        _, result = run([path, "version"], env)
        version = result.stdout.decode().strip()
        build = BASE_BUILD if name == "base" else args.revision
        if f"monorepo {build};" not in version or "dirty=false" not in version:
            raise ValueError(("wrong runner", name, version))
        handles[name] = dict(path=str(path), sha256=sha(path), version=version)
    if handles["base"]["sha256"] != BASE_SHA:
        raise ValueError("The installed base does not match its published final")

    scalar = out / "scalar"
    c_source = HERE.parent / "vector.c"
    cc = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off", c_source, "-o", scalar]
    run(cc, env)
    _, gcc = run(["gcc", "--version"], env)

    def c_run(writer, size, passes, full=False):
        return run([scalar, writer, size, passes, *(["full"] if full else [])], env)

    def rune_run(writer, name, mode, size, passes, full=False):
        source = HERE / source_name(writer, size, passes, full)
        with tempfile.TemporaryDirectory(prefix="rnx0408-") as tmp:
            ns, result = run([
                paths[name], "--color=never", "run", f"--native={mode}",
                "--budget", 2**40 - 1, *(["--debug-engine"] if full else []), source,
            ], dict(env, TMPDIR=tmp))
        if full and f"engine=execution native-requested={mode}" not in result.stderr.decode():
            raise ValueError(("unexpected CLI route", writer, name, mode, result.stderr))
        return ns, result, sha(source)

    expected = {}
    parity = []
    for writer in WRITERS:
        for passes in WINDOWS:
            expected[writer, passes] = values(c_run(writer, SIZE, passes)[1].stdout, 1)
        for size in PARITY:
            wanted = values(c_run(writer, size, 3, full=True)[1].stdout, size)
            for name in paths:
                for mode in ("on", "off"):
                    _, result, digest = rune_run(writer, name, mode, size, 3, full=True)
                    actual = values(result.stdout, size)
                    if actual != wanted:
                        raise ValueError(("full-output mismatch", writer, name, mode, size))
                    parity.append(dict(
                        writer=writer, runner=name, mode=mode, n=size, source_sha256=digest,
                        route=result.stderr.decode().strip(),
                        value_bits_sha256=hashlib.sha256(actual).hexdigest(),
                    ))

    stamps = {}
    with (out / "SAMPLES.jsonl").open("x", buffering=1) as raw:
        for rnd, writer, name, mode, passes in rows:
            if name == "scalar":
                ns, result = c_run(writer, SIZE, passes)
                digest = sha(c_source)
            elif name in paths:
                ns, result, digest = rune_run(writer, name, mode, SIZE, passes)
            else:
                continue
            if values(result.stdout, 1) != expected[writer, passes]:
                raise ValueError(("scalar C checksum mismatch", rnd, writer, name, mode, passes))
            stamps[rnd, writer, name, mode, passes] = ns
            raw.write(json.dumps(dict(
                round=rnd, writer=writer, runner=name, mode=mode, passes=passes,
                ns=ns, checksum=float(result.stdout), source_sha256=digest,
            )) + "\n")

    low, high, first = WINDOWS
    summary = {}
    valid = True
    for writer in WRITERS:
        observations = {}
        for name, mode in CASES:
            if name != "scalar" and name not in paths:
                continue
            slopes = [
                (stamps[rnd, writer, name, mode, high] - stamps[rnd, writer, name, mode, low])
                / ((high - low) * SIZE) for rnd in ROUNDS
            ]
            observations[f"{name}/{mode}"] = dict(
                slopes=slopes, median=statistics.median(slopes),
                first_ms=[stamps[rnd, writer, name, mode, first] / 1e6 for rnd in ROUNDS],
            )
        base = observations["base/on"]["slopes"]
        writer_report = dict(observations=observations)
        positive = all(slope > 0 for slope in base)
        if args.candidate:
            candidate = observations["candidate/on"]["slopes"]
            positive &= all(slope > 0 for slope in candidate)
            if positive:
                ratios = [c / b for c, b in zip(candidate, base, strict=True)]
                median = statistics.median(ratios)
                writer_report.update(ratios=ratios, median_candidate_over_base=median)
                valid &= median <= LIMIT
        valid &= positive
        summary[writer] = writer_report

    end_profile = profile()
    return dict(
        status="PASS" if valid and end_profile == start_profile else "FAIL",
        kind="paired" if args.candidate else "baseline", plan=PLAN, base=BASE,
        revision=args.revision, host=host, cpu=CPU, profile=start_profile,
        final_profile=end_profile, handles=handles, n=SIZE, windows=WINDOWS, rounds=list(ROUNDS),
        limit=LIMIT, gcc=gcc.stdout.decode().splitlines()[0], c_command=list(map(str, cc)),
        c_binary_sha256=sha(scalar), manifest_sha256=sha(HERE / "SHA256SUMS"),
        parity=parity, summary=summary,
    )


def main():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--base", type=Path, required=True)
    command.add_argument("--candidate", type=Path)
    command.add_argument("--revision")
    command.add_argument("--out", type=Path, required=True)
    args = command.parse_args()
    if bool(args.candidate) != bool(args.revision) or (args.revision and len(args.revision) != 40):
        command.error("Paired mode needs --candidate and its full --revision")
    out = args.out.resolve()
    out.mkdir()
    report = out / "RESULT.json"
    try:
        result = compare(args, out)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result = dict(status="FAIL", error=str(error))
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            result["stderr_tail"] = error.stderr[-3000:].decode(errors="replace")
    report.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['status']} {report}")
    raise SystemExit(result["status"] != "PASS")


if __name__ == "__main__":
    main()
