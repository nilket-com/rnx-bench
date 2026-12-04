"""Execute the frozen ADR 0403 schedule against two immutable installed runners."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

N = 1_000_000
K = 64
WINDOWS = (K, 4 * K, 1)
ROUNDS = range(1, 6)
FROZEN = Path(__file__).resolve().parent / "probe"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def timed(command, env):
    start = time.perf_counter_ns()
    result = subprocess.run(command, check=True, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=120, env=env)
    return time.perf_counter_ns() - start, result.stdout, result.stderr


def floats(text):
    return list(map(float, text.split()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir()
    subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=FROZEN, check=True)
    os.sched_setaffinity(0, {4})
    cpu = Path("/sys/devices/system/cpu/cpu4/cpufreq")
    profile = {name: (cpu / name).read_text().strip() for name in
               ("scaling_driver", "scaling_governor", "energy_performance_preference")}
    if profile["energy_performance_preference"] != "performance":
        raise ValueError(profile)
    runners = {name: getattr(args, name).resolve(strict=True) for name in ("base", "candidate")}
    handles = {name: dict(path=str(path), sha256=sha(path),
                          version=subprocess.check_output([str(path), "version"], text=True).strip())
               for name, path in runners.items()}
    if f"monorepo {args.revision};" not in handles["candidate"]["version"]:
        raise ValueError(handles["candidate"])
    env = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", POLARS_MAX_THREADS="1", XDG_CACHE_HOME=str(out / "cache"))
    scalar = out / "scalar"
    cc = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off", "-o", str(scalar),
          str(FROZEN / "vector.c")]
    subprocess.run(cc, check=True, env=env)
    c_command = lambda n, passes, full=False: [
        str(scalar), "axpy", str(n), str(passes), *(["full"] if full else [])]
    expect = {p: floats(subprocess.check_output(c_command(N, p), text=True, env=env))
              for p in WINDOWS}
    lanes = {n: floats(subprocess.check_output(c_command(n, 3, True), text=True, env=env))
             for n in (1000, 4099)}

    def run(name, dst, mode, n, passes, full=False, debug=False):
        suffix = "-full" if full else ""
        source = FROZEN / f"{dst}-{n}-{passes}{suffix}.rn"
        if not source.is_file():
            raise ValueError(f"unfrozen source {source}")
        command = [str(runners[name]), "--color=never", "run", f"--native={mode}",
                   "--budget", str(2**40 - 1), *(["--debug-engine"] if debug else []),
                   str(source)]
        with tempfile.TemporaryDirectory(dir=out) as scratch:
            ns, output, route = timed(command, dict(env, TMPDIR=scratch))
        expected = lanes[n] if full else expect[passes]
        if floats(output) != expected or len(expected) != (n if full else 1):
            raise ValueError((command, "output differs from scalar C"))
        if debug and "engine=execution" not in route:
            raise ValueError((command, route))
        return ns, route.strip()

    # Independent complete-output control at the timed size, derived from the
    # frozen generator. Its output never contributes to the timed samples.
    sys.path.insert(0, str(FROZEN))
    from measure import program
    million = out / "packed-1000000-1-full.rn"
    million.write_text(program("packed", N, 1, full=True))
    full_expected = floats(subprocess.check_output(c_command(N, 1, True), text=True, env=env))
    if len(full_expected) != N:
        raise ValueError("incomplete C output")
    full_control = []
    for name in runners:
        for mode in ("on", "off"):
            command = [str(runners[name]), "--color=never", "run", f"--native={mode}",
                       "--budget", str(2**40 - 1), "--debug-engine", str(million)]
            with tempfile.TemporaryDirectory(dir=out) as scratch:
                _, output, route = timed(command, dict(env, TMPDIR=scratch))
            if "engine=execution" not in route or floats(output) != full_expected:
                raise ValueError((command, "full-output or engine mismatch"))
            full_control.append(dict(runner=name, mode=mode, count=N,
                                     source_sha256=sha(million),
                                     output_sha256=hashlib.sha256(output.encode()).hexdigest()))
    parity = []
    for name in runners:
        for mode in ("on", "off"):
            run(name, "packed", mode, N, 1)
            for dst in ("packed", "mixed"):
                for n in (1000, 4099):
                    _, route = run(name, dst, mode, n, 3, full=True, debug=True)
                    parity.append(dict(runner=name, destination=dst, mode=mode, n=n, route=route))
    timed(c_command(N, 1), env)

    order = list(csv.DictReader((FROZEN / "schedule.tsv").open(), delimiter="\t"))
    stamps = {}
    samples = []
    for cell in order:
        rnd, name, dst, mode, passes = (
            int(cell["round"]), cell["runner"], cell["destination"], cell["mode"], int(cell["passes"]))
        if name == "C":
            ns, output, _ = timed(c_command(N, passes), env)
            if floats(output) != expect[passes]:
                raise ValueError("scalar C checksum changed")
        else:
            ns, _ = run(name, dst, mode, N, passes)
        key = rnd, name, dst, mode, passes
        if key in stamps:
            raise ValueError(("duplicate schedule entry", key))
        stamps[key] = ns
        samples.append(dict(**cell, ns=ns))

    rows = []
    for name, dst, mode in [(name, dst, mode) for name in runners
                            for dst in ("packed", "mixed") for mode in ("on", "off")] + [("C", "scalar", "-")]:
        slopes = [(stamps[rnd, name, dst, mode, 4 * K] - stamps[rnd, name, dst, mode, K]) /
                  (3 * K * N) for rnd in ROUNDS]
        first = [stamps[rnd, name, dst, mode, 1] / 1e6 for rnd in ROUNDS]
        rows.append(dict(runner=name, destination=dst, mode=mode, slopes=slopes,
                         median_ns_per_element=statistics.median(slopes),
                         first_ms=first, median_first_ms=statistics.median(first)))
    primary = {row["runner"]: row["slopes"] for row in rows
               if row["destination"] == "packed" and row["mode"] == "on"}
    valid = all(slope > 0 for row in rows if row["runner"] != "C" for slope in row["slopes"])
    ratios = [c / b for c, b in zip(primary["candidate"], primary["base"])] if valid else None
    median = statistics.median(ratios) if valid else None
    status = "PASS" if median is not None and median <= 0.125 else "FAIL"
    receipt = dict(status=status, revision=args.revision, host=platform.node(), cpu=4,
                   cpu_settings=profile, handles=handles, manifest_sha256=sha(FROZEN / "SHA256SUMS"),
                   driver_sha256=sha(Path(__file__).resolve()), gcc=cc, n=N, k=K,
                   matched_full_output=parity, full_timed_size=full_control, samples=samples, summary=rows,
                   packed_on_ratios=ratios, packed_on_median=median, all_slopes_positive=valid)
    report = out / "RESULT.json"
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"{status} {report}")
    raise SystemExit(0 if status == "PASS" else 1)


if __name__ == "__main__":
    main()
