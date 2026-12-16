"""Isolated child launch and replayable checks, shared by controls and measurements."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

import cli
import thermal
from fixtures import CAP, RUNGS, expected, expression, require, rune, writes

HERE = Path(__file__).resolve().parent
PY = Path.home() / "work/rnx-bench/.venv/bin/python"
FLAGS = ["-O3", "-march=native", "-ffp-contract=off", "-fopenmp"]
ARRAYS = ("numpy", "numexpr", "polars")
RNX = ("iter", "today")
BUDGET = str(2**40 - 1)


def sha(path):
	with open(path, "rb") as fp:
		return hashlib.file_digest(fp, "sha256").hexdigest()


def env(threads, lane):
	root = str(Path.cwd())
	blas = str(threads)
	return dict(PATH="/usr/bin:/bin", HOME=root, TMPDIR=root, XDG_CACHE_HOME=root+"/cache",
		LC_ALL="C", OMP_DYNAMIC="FALSE", OMP_NUM_THREADS=blas,
		OPENBLAS_NUM_THREADS=blas, MKL_NUM_THREADS=blas, POLARS_MAX_THREADS=blas,
		NUMEXPR_MAX_THREADS=blas, NUMEXPR_NUM_THREADS=blas, PYTHONDONTWRITEBYTECODE="1")


def check_output(cmd):
	return subprocess.check_output(cmd, env=env(1, "build"), text=True).strip()


def header():
	lines = []
	for op in RUNGS:
		v = expression(op)
		if op == "limits":
			for name, number in CAP.items():
				v = v.replace(name, str(number))
		lines.append(f"#define OP_{op}(a,b) ({v})")
	return "\n".join(lines) + "\n"


def build():
	require(sha("duckdb") == cli.CLI_SHA, "CLI checksum")
	Path("ops.h").write_text(header())
	subprocess.run(["gcc", *FLAGS, "-I.", HERE/"ceiling.c", "-o", "ceiling"],
		check=True, env=env(1,"omp"))
	subprocess.run(["gcc", "-O2", HERE/"pace.c", "-o", "pace"], check=True, env=env(1,"pace"))
	asm = check_output(["objdump", "-d", "ceiling"])
	Path("ceiling.asm").write_text(asm)
	widths = {}
	for op in RUNGS:
		section = next(s for s in asm.split("\n\n") if f"<{op}._omp_fn.0>:" in s)
		require("vfm" not in section and "vfnm" not in section, op)
		widths[op] = "AVX2-width" if re.search(r"v(?:add|mul|sub)pd.*%ymm", section) else "inspect assembly"
	return dict(duckdb=check_output(["./duckdb", "--version"]), gcc=check_output(["gcc", "--version"]).splitlines()[0],
		python=check_output([PY, "-B", "-c", "import sys,numpy,numexpr,polars; print(sys.version.split()[0],numpy.__version__,numexpr.__version__,polars.__version__)"]),
		widths=widths, flags=FLAGS, rnx=check_output(["./rnx","version"]))


def mask(threads):
	return [4] if threads == 1 else list(range(16))


def launch(cmd, threads, lane, sql=None, timed=False, timeout=600):
	affinity = os.sched_getaffinity(0)
	environment = env(threads, lane)
	cpus = mask(threads)
	try:
		os.sched_setaffinity(0, cpus)
		require(sorted(os.sched_getaffinity(0)) == cpus, threads)
		before = thermal.snapshot(cpus)
		start = time.monotonic_ns()
		r = subprocess.run(cmd, text=True, capture_output=True, input=sql, timeout=timeout, env=environment)
		elapsed = time.monotonic_ns()-start if timed else None
		after = thermal.snapshot(cpus)
	finally:
		os.sched_setaffinity(0, affinity)
	require(r.returncode == 0, (cmd, r.returncode, r.stderr[-1200:], r.stdout[-250:]))
	return dict(cmd=list(map(str, cmd)), cpus=cpus, exit=r.returncode, start_ns=start,
		elapsed=elapsed, stdout=r.stdout, stderr=r.stderr, thermal_before=before,
		thermal_after=after, thermal_delta=thermal.difference(cpus, before, after))


def command(cell, p, phase):
	lane, op, term, n, threads = cell
	full = phase == "full"
	if lane in RNX:
		text = rune(lane, op, term, n, p, full)
		src = f"src/{lane}-{op}-{term}-{n}-{p}{'-full' if full else ''}.rn"
		cmd = ["./witness" if phase == "observe" else "./rnx", "--color=never", "run",
			"--native=on", "--budget", BUDGET, "--debug-engine", src]
		return cmd, text
	if lane == "duckdb":
		return cli.ARGS, cli.query(op, term, n, threads, p, phase)
	args = [op, term, str(n), str(p), phase if phase in ("full", "explain") else "check"]
	if lane in ARRAYS:
		return [str(PY), "-B", str(HERE/"arrays.py"), lane, *args], ""
	return ["./ceiling", *args], ""


def check(row):
	lane, op, term, n, threads = row["cell"]
	p, phase = row["passes"], row["phase"]
	cmd, src = command(row["cell"], p, phase)
	if lane in ARRAYS:
		require(Path(row["cmd"][2]).parts[-2:] == ("duckdb_showdown","arrays.py"), row["cmd"])
		cmd[2] = row["cmd"][2]
	require(row["cmd"] == cmd and row["cpus"] == mask(threads) and row["exit"] == 0, row["cmd"])
	require(row["source"] == hashlib.sha256(src.encode()).hexdigest(), (op, "source hash"))
	err = row["stderr"]
	if lane == "duckdb":
		require(not err, err)
		got, times = cli.parse(row["stdout"], op, term, n, threads, p, phase)
	else:
		got = list(map(float, row["stdout"].split()))
		if lane in RNX:
			require("rnx: engine=execution native-requested=on" in err.splitlines(), err[:500])
		else:
			require(err.strip() == f"pool {1 if lane == 'numpy' else threads}", err)
	want = expected(op, term, n, p, phase == "full", lane == "duckdb")
	require(len(got) == len(want), (row["cell"], len(got), len(want)))
	for i, (a, b) in enumerate(zip(got, want)):
		if lane == "duckdb" and phase != "full" and not (writes(op, term) and i%2 == 0):
			ok = math.isfinite(a) and abs(a-b) <= 1e-9 + 1e-12*abs(b)
		else:
			ok = a == b
		require(ok, (row["cell"], p, i, a, b))
	if phase in ("size", "measure"):
		require(type(row["elapsed"]) is int and row["elapsed"] > 0, row["cell"])
		if lane == "duckdb" and phase == "measure":
			require(sum(times) > 0, ("timer below resolution", row["cell"]))
		return sum(times) if lane == "duckdb" else row["elapsed"]


def run(cell, p, phase, rnd=0):
	lane, op, term, n, threads = cell
	cmd, src = command(cell, p, phase)
	if lane in RNX:
		path = Path(cmd[-1])
		if not path.exists():
			path.write_text(src)
		require(path.read_text() == src, path)
	row = launch(cmd, threads, lane, src if lane == "duckdb" else None, phase in ("size", "measure"))
	row.update(cell=cell, phase=phase, passes=p, round=rnd, source=hashlib.sha256(src.encode()).hexdigest())
	row["ns"] = check(row)
	return row


def save(f, row):
	print(json.dumps(row, allow_nan=False), file=f, flush=True)
