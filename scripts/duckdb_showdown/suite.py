"""Optiplex only. Separate preparation, sizing, freeze and measurement invocations."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import random
import re
import socket
import subprocess
import time

import cli
import gate
from fixtures import cells, require, writes
from run import HERE, PY, RNX, build, check_output, command, launch, run, save, sha

SEED = 448
ROUNDS = 3
BUDGET = 9900
SIZES = (10_000_000, 100_000_000)
# rnx runs certified writers and its modular fill on the shared scheduler from this length.
PARALLEL_ROWS = 1_000_000
START = {"today": ["./rnx", "--color=never", "run", "--native=on", "src/light.rn"],
	"duckdb": [*cli.ARGS, "SELECT 42;"]}


def key(c):
	return "-".join(map(str, c))


def load(path):
	return json.loads(Path(path).read_text())


def write(path, obj):
	with open(path, "x") as f:
		json.dump(obj, f, indent=1, allow_nan=False)
		print(file=f)


def readrows(path):
	with open(path) as f:
		for line in f:
			yield json.loads(line)


def fingerprints():
	names = ["rnx", "witness", "witness.patch", "runner.sha256", "version", "ceiling",
		"ceiling.asm", "ops.h", "duckdb", "src/light.rn", "pace"]
	return {**{s: sha(s) for s in names}, "python": sha(PY),
		**{"scripts/"+s.name: sha(s) for s in sorted(HERE.iterdir()) if s.suffix in (".py",".sh",".c")}}


def power_limits():
	"""The package RAPL limits in watts. Optiplex holds 100 W because its board pulls PROCHOT# above about 100-120 W."""
	d = Path("/sys/class/powercap/intel-rapl:0")
	require((d / "name").read_text().strip() == "package-0", "no package RAPL domain")
	out = {}
	for f in sorted(d.glob("constraint_*_name")):
		limit = int((d / f.name.replace("_name", "_power_limit_uw")).read_text())
		out[f.read_text().strip()] = limit / 1e6
	require({"long_term", "short_term"} <= set(out), out)
	return out


def startup(lane, timed):
	row = launch(START[lane], 1, lane, timed=timed)
	require(row["stdout"].strip() == "42" and not row["stderr"], row)
	return row


def build_all(rev):
	require(re.fullmatch("[0-9a-f]{40}", rev), rev)
	subprocess.run(["sha256sum", "--check", "--strict", "runner.sha256"], check=True)
	Path("src").mkdir(exist_ok=True)
	Path("src/light.rn").write_text("pub fn main(_args) { 42 }\n")
	versions = build()
	require(rev in versions["rnx"] and "dirty=false" in versions["rnx"], versions)
	require(versions["rnx"] == Path("version").read_text().strip(), versions)
	require(rev in check_output(["./witness","version"]), "wrong witness revision")
	require(all(v == "AVX2-width" for v in versions["widths"].values()), versions)
	versions.update(rev=rev, host=socket.gethostname(), cpu=check_output(["lscpu"]),
		kernel=os.uname().release, power=power_limits(), files=fingerprints())
	write("versions.json", versions)


def small():
	for lane, op, term, n, threads in cells():
		if n == SIZES[0]:
			cell = (lane, op, term, 67, threads)
			if writes(op, term):
				yield cell, 1, "full"
			yield cell, 3, "control"


def witness_route(row):
	# One pass, with the same sources, masks and data as the sized workloads.
	lane, op, term, n, threads = row["cell"]
	log = row["stderr"].splitlines()
	events = []
	for line in log:
		if line.startswith(("WRITE ", "RED ")):
			info, jobs = line.split("[")
			fields = info.split()
			require(int(fields[1]) == n, line)
			counts = json.loads("[" + jobs)
			require(1 <= len(counts) <= 8 and all(type(c) is int and c >= 0 for c in counts), line)
			active = sum(c > 0 for c in counts)
			require(1 <= active <= min(8, threads) and counts[0] > 0, line)
			if fields[0] == "RED":
				require(fields[2] == str(lane == "iter" or op == "filtered").lower(), line)
			events.append(("reduce" if fields[0] == "RED" else "parallel writer", active))
		elif line.startswith("TILE "):
			_, length, live, end = line.split()
			require(int(length) == int(end) == n and live in ("true", "false"), line)
			events.append(("live writer" if live == "true" else "staged writer", 1))
	if threads > 1 and n >= PARALLEL_ROWS:
		# The input fill comes first. With more than one CPU it runs as
		# ADR 0449's parallel modular fill, which reports through the same hook.
		require(events and events[0][0] == "parallel writer", events)
		events = events[1:]
	it = [line for line in log if line.startswith("ITER ")]
	if lane == "iter":
		require(it == [f"ITER {n} {str(term == 'collect').lower()}"], (row["cell"], log[:10]))
		if term == "sum":
			require(len(events) == 1 and events[0][0] == "reduce", events)
		else:
			require(not events or len(events) == 1 and events[0][0] == "parallel writer", events)
		return [["F64X2", events[0][1] if events else 1]]
	require(not it, it)
	# A one-CPU sum_if runs serially on a path without a witness hook.
	reduces = term == "sum" or term == "kernel" and (op in ("sum", "dot") or op == "filtered" and threads > 1)
	require(sum(k == "reduce" for k, _ in events) == int(reduces), events)
	writer = writes(op, term) or term == "sum" and op != "dot"
	if writer and not any("writer" in k for k, _ in events):
		events.insert(0, ("no tiled writer", 1))
	require(sum("writer" in k for k, _ in events) == int(writer), events)
	return [list(e) for e in events] or [["serial sum_if", 1]]


def plan_cells():
	for c in cells():
		lane, op, term, n, t = c
		if (lane, op) == ("duckdb", "cumsum"):
			yield c
		elif n == SIZES[0] and op == "limits" and lane in ("duckdb", "polars", "numexpr"):
			# Check the actual aggregate and collect expressions, without timing.
			yield lane, op, term, 67, t


def plan_command(c):
	cmd, sql = command(c, 1, "explain")
	return cmd, sql or None


def plan_check(c, row):
	lane, op, term, n, t = c
	cmd, sql = plan_command(c)
	if lane != "duckdb":
		require(Path(row["cmd"][2]).parts[-2:] == ("duckdb_showdown", "arrays.py"), c)
		cmd[2] = row["cmd"][2]
	require(row["cmd"] == cmd and row["cpus"] == ([4] if t == 1 else list(range(16)))
		and row["exit"] == 0 and not row["stderr"] and row["stdout"].strip(), c)
	text = row["stdout"]
	if op == "cumsum":
		require("window" in text.lower() and "ORDER BY i" in text, c)
		return None
	if lane == "numexpr":
		require("r1[a]" in text, c)
		return [len(re.findall("^"+name+"_ddd ", text, re.M)) for name in ("add", "sub")]
	if lane == "duckdb":
		require("Projection" in text and "inputs" in text, c)
	else:
		require("SELECT" in text and 'col("a")' in text, c)
	return [text.count(" + "), text.count(" - ")]


def plans():
	for c in plan_cells():
		cmd, sql = plan_command(c)
		row = launch(cmd, c[4], c[0], sql)
		row["ops"] = plan_check(c, row)
		write("plan-"+key(c)+".json", row)


def controls():
	write("startup-controls.json", {lane: startup(lane, False) for lane in START})
	with open("controls.jsonl", "x") as f:
		for args in small():
			save(f, run(*args))
	with open("observed.jsonl", "x") as f:
		for c in cells():
			lane, op, term, n, t = c
			if lane in RNX:
				row = run(c, 1, "observe")
				row["route"] = witness_route(row)
				save(f, row)
	plans()
	write("controls.json", {p:sha(p) for p in ["startup-controls.json","controls.jsonl","observed.jsonl"] + sorted(map(str,Path(".").glob("plan-*.json")))})


def sizing(short, long):
	# k=1 and 4 include process setup. DuckDB's 'ns' excludes table build.
	s, l = short["ns"], long["ns"]
	step = max((l-s)/3, 0)
	if not step:
		step = max(l/4, 1_000_000)
	target = 150_000_000
	# A noisy launch delta must not select hundreds of 100M-row passes.
	row_cap = max(1, 2_000_000_000 // short["cell"][3])
	k = max(1, min(row_cap, math.ceil(target / step)))
	# Charge all launch time including validation for the budget, even for SQL.
	wall = max(step, (long["elapsed"]-short["elapsed"])/3)
	seconds = (short["elapsed"]+long["elapsed"] + 5*(k-1)*wall)/1e9
	return dict(k=k, seconds=seconds, pilot_step=step, delta=l-s)


def pace(f):
	row = launch(gate.PACE, 1, "pace", timed=True)
	row["phase"] = "pace"
	save(f, row)
	return row


def paced(f, pairs, phase, best=None):
	"""Run each pair through the host-speed gate. Returns the last attempt of every sample."""
	kept = {}
	def take(item, attempt):
		cell, p, rnd = item
		row = run(cell, p, phase, rnd)
		row["attempt"] = attempt
		save(f, row)
		kept[tuple(cell), p, rnd] = row
	gate.drive(gate.Gate(best), lambda: pace(f), pairs, take, time.sleep)
	return kept


def size_pairs():
	return [((c, 1, 0), (c, 4, 0)) for c in cells()]


def order_pairs(order):
	pairs = list(zip(order[0::2], order[1::2]))
	require(all(a[0] == b[0] and a[2] == b[2] and a[1] != b[1] for a, b in pairs), "pair order")
	return pairs


def size():
	for name, digest in load("controls.json").items():
		require(sha(name) == digest, name)
	begin = time.monotonic()
	with open("size.jsonl", "x") as f:
		kept = paced(f, size_pairs(), "size")
	pilots = {key(c): sizing(kept[c, 1, 0], kept[c, 4, 0]) for c in cells()}
	write("size.json", dict(pilots=pilots, seconds=time.monotonic()-begin,
		prediction=sum(v["seconds"] for v in pilots.values())*ROUNDS, sha=sha("size.jsonl")))


def schedule(pilots, skip):
	rng = random.Random(SEED)
	order = []
	for rnd in range(1, ROUNDS+1):
		jobs = [c for c in cells() if c[0] not in skip]
		rng.shuffle(jobs)
		for c in jobs:
			k = pilots[key(c)]["k"]
			pair = [k, 4*k]
			rng.shuffle(pair)
			order.extend([list(c), p, rnd] for p in pair)
	return order


def lights():
	rng = random.Random(SEED)
	for i in range(21):
		pair = list(START)
		rng.shuffle(pair)
		for lane in pair:
			yield [lane, i]


def freeze(skip):
	require(set(skip) <= {"numpy","numexpr","polars","omp"}, skip)
	d = load("size.json")
	require(d["sha"] == sha("size.jsonl"), "pilots changed")
	order = schedule(d["pilots"], skip)
	projected = ROUNDS*sum(d["pilots"][key(c)]["seconds"] for c in cells() if c[0] not in skip)
	require(d["seconds"] + 1.15*projected + 5 <= BUDGET, (d["seconds"], projected, "review before trimming"))
	write("freeze.json", dict(order=order, lights=list(lights()), skip=skip, seed=SEED,
		projected=projected, size_seconds=d["seconds"], pilots=d["pilots"],
		files={p:sha(p) for p in ["versions.json","controls.json","size.json","size.jsonl"]}))


def measure(digest):
	require(sha("freeze.json") == digest, "wrong freeze")
	d = load("freeze.json")
	for p, h in {**d["files"], **load("controls.json")}.items():
		require(sha(p) == h, p)
	begin = time.monotonic()
	# Start from the fastest sizing check, so a slow period at the start cannot raise the baseline.
	best = min(row["elapsed"] for row in readrows("size.jsonl") if row.get("phase") == "pace")
	with open("samples.jsonl", "x") as f:
		paced(f, order_pairs(d["order"]), "measure", best)
	with open("startup.jsonl", "x") as f:
		for lane, i in d["lights"]:
			save(f, dict(lane=lane, pair=i, **startup(lane, True)))
	seconds = time.monotonic()-begin
	require(seconds + d["size_seconds"] <= BUDGET, "time budget exceeded")
	write("RUN.json", dict(status="PASS", freeze=digest, seconds=seconds,
		files={p:sha(p) for p in ["samples.jsonl","startup.jsonl"]}))


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("phase", choices=["build","controls","size","freeze","measure"])
	parser.add_argument("argument", nargs="?", default="")
	args = parser.parse_args()
	require(set(range(16)) <= os.sched_getaffinity(0), "CPUs 0 through 15 required")
	with open("showdown.lock", "a") as lock:
		fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
		if args.phase != "build":
			require(fingerprints() == load("versions.json")["files"], "changed build")
		if args.phase == "build":
			build_all(args.argument)
		elif args.phase == "controls":
			controls()
		elif args.phase == "size":
			size()
		elif args.phase == "freeze":
			freeze(args.argument.split())
		else:
			measure(args.argument)


if __name__ == "__main__":
	main()
