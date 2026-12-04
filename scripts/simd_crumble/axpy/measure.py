#!/usr/bin/env python3
"""Frozen two-destination AXPY comparison for ADR 0402."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import tempfile
import time

from crumble_run import PARITY_PASSES, PARITY_SIZES, TARGET_NS, pilot_counts, rune_source

N = 1_000_000
ROUNDS = 5
MODES = ("on", "off")
HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def program(destination, n, passes, full=False):
    mixed = rune_source("axpy", n, passes, full)
    if destination == "mixed":
        return mixed
    old = "let y = ys;"
    if mixed.count(old) != 1:
        raise ValueError("expected one destination binding")
    return mixed.replace(old, "let y = std::num::Array::from_f64_vec(ys);")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rnx", type=Path, required=True)
    parser.add_argument("--rev", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--base", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir()
    runner = args.rnx.resolve(strict=True)
    os.sched_setaffinity(0, {args.cpu})
    cpu_dir = Path(f"/sys/devices/system/cpu/cpu{args.cpu}/cpufreq")
    cpu_settings = {p.name: p.read_text().strip() for p in cpu_dir.glob("*") if p.name in (
        "scaling_driver", "scaling_governor", "energy_performance_preference", "scaling_max_freq",
    )}
    env = dict(
        os.environ, RNX_CONFIG="", NO_COLOR="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1", POLARS_MAX_THREADS="1", XDG_CACHE_HOME=str(out / "cache"),
    )
    c = out / "scalar"
    c_cmd = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off", "-o", str(c), str(HERE / "vector.c")]
    subprocess.run(c_cmd, check=True, env=env)
    refs = {}

    def invoke(destination, mode, n, passes, full=False, debug=False):
        file = out / f"{destination}-{n}-{passes}{'-full' if full else ''}.rn"
        if not file.exists():
            file.write_text(program(destination, n, passes, full))
        route = "--engine=legacy" if mode == "legacy" else f"--native={mode}"
        command = [str(runner), "--color=never", "run", route, "--budget", str(2**40 - 1)]
        if debug:
            command.append("--debug-engine")
        command.append(str(file))
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            begin = time.perf_counter_ns()
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    env=dict(env, TMPDIR=tmp), timeout=120)
            elapsed = time.perf_counter_ns() - begin
        return elapsed, command, result

    def checked(destination, mode, n, passes, full=False, debug=False):
        elapsed, command, result = invoke(destination, mode, n, passes, full, debug)
        if result.returncode:
            raise RuntimeError((command, result.returncode, result.stderr))
        key = n, passes, full
        if key not in refs:
            refs[key] = subprocess.check_output(
                [str(c), "axpy", str(n), str(passes), *(["full"] if full else [])], env=env, text=True
            ).split()
        actual, expected = [float(v) for v in result.stdout.split()], [float(v) for v in refs[key]]
        if actual != expected or len(actual) != (n if full else 1):
            raise ValueError((command, "differs from scalar C"))
        return elapsed, result.stderr

    witnesses = {}
    for mode in (*MODES, "legacy"):
        elapsed, command, result = invoke("packed", mode, 4, 1, debug=True)
        witnesses[mode] = dict(command=command, exit=result.returncode, stderr=result.stderr, stdout=result.stdout)
        if args.base:
            if (
                result.returncode != 1
                or result.stdout
                or "The index set operation" not in result.stderr
                or ("engine=legacy refusal=Variable" if mode != "legacy" else "engine=legacy") not in result.stderr
                or "std::num::Array[std::i64] = std::f64" not in result.stderr
            ):
                raise RuntimeError(("expected base refusal", mode, witnesses[mode]))
        else:
            if result.returncode or ("engine=execution" if mode != "legacy" else "engine=legacy") not in result.stderr:
                raise RuntimeError(("expected admitted store", mode, witnesses[mode]))
    destinations = ("mixed",) if args.base else ("mixed", "packed")
    parity, counts, samples, pilots, routes = {}, {}, {}, {}, {}
    jobs = []
    for destination in destinations:
        for mode in MODES:
            name = f"{destination}/{mode}"
            parity[name] = [
                n for n in PARITY_SIZES if checked(destination, mode, n, PARITY_PASSES, full=True)
            ]
            _, routes[name] = checked(destination, mode, 4, 1, debug=True)
            if "engine=execution" not in routes[name]:
                raise RuntimeError(("timed source is not on execution core", name, routes[name]))
            lo, hi = pilot_counts(N)
            start = checked(destination, mode, N, lo)[0]
            end = checked(destination, mode, N, hi)[0]
            estimate = (end - start) / ((hi - lo) * N)
            k = max(1, round(TARGET_NS / (3 * N * estimate))) if estimate > 0 else 4 * lo
            pilots[name] = dict(passes=[lo, hi], ns=[start, end], ns_per_element=estimate)
            counts[name] = [k, 4 * k]
            samples[name] = []
            jobs.extend((destination, mode, passes, purpose) for passes, purpose in (
                (k, "k"), (4 * k, "4k"), (1, "first"),
            ))
    rng = random.Random(20261204)
    for rnd in range(ROUNDS):
        order = jobs[:]
        rng.shuffle(order)
        for destination, mode, passes, purpose in order:
            ns, _ = checked(destination, mode, N, passes)
            samples[f"{destination}/{mode}"].append(dict(round=rnd, passes=passes, purpose=purpose, ns=ns))

    summary = {}
    for name, records in samples.items():
        k, hi = counts[name]
        by_key = {(r["round"], r["purpose"]): r["ns"] for r in records}
        slopes = [(by_key[i, "4k"] - by_key[i, "k"]) / ((hi - k) * N) for i in range(ROUNDS)]
        first = [by_key[i, "first"] / 1e6 for i in range(ROUNDS)]
        summary[name] = dict(ns_per_element=statistics.median(slopes), slopes=slopes,
                             first_result_ms=statistics.median(first), first_samples_ms=first)
    receipt = dict(
        status="PASS", rev=args.rev, runner=str(runner), runner_sha256=digest(runner),
        version=subprocess.check_output([str(runner), "version"], text=True, env=env).strip(),
        host=platform.node(), cpu=args.cpu, cpu_settings=cpu_settings, n=N, rounds=ROUNDS,
        c_command=c_cmd, c_version=subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
        freeze={file.name: digest(file) for file in sorted(HERE.glob("*")) if file.is_file() and file.name != "SHA256SUMS"},
        sources={file.name: digest(file) for file in sorted(out.glob("*.rn"))},
        witnesses=witnesses, routes=routes, parity=parity, pilots=pilots, counts=counts,
        samples_ns=samples, summary=summary,
    )
    (out / "RESULT.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"PASS {out / 'RESULT.json'}")


if __name__ == "__main__":
    main()
