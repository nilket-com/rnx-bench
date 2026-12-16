"""Optiplex only. rnx and Julia over the six crumble kernels, on CPU 4 alone and on CPUs 0-15.

Run from a fresh directory that holds `rnx`, `witness`, `witness.patch`, `version`
and `runner.sha256` from scripts/duckdb_showdown/build.sh at --rev.
One invocation checks checksums and rnx routes, sizes each cell, then runs
shuffled rounds. Every launch is appended to runs.jsonl; report.py reads only
runs.jsonl and meta.json.
"""
import argparse
import json
import os
from pathlib import Path
import random
import re
import resource
import shutil
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from rnx_vs_scala import MAX_RUN_NS, expected_crumble_checksum, setup_ns, size_window, thermal, window_goal_ns  # noqa: E402
from scala_multicore.suite import KERNELS, SIZES, TERMINALS, power_limits, require, rune_source, sha  # noqa: E402
from scala_multicore.suite import route as route16  # noqa: E402

CONTENDERS = ("rnx", "julia-base", "julia-tuned")
# CPUs per setting. CPU 4 is a P-core thread; its sibling stays idle.
SETTINGS = {1: [4], 16: list(range(16))}
ROUNDS = 5
SEED = 1135
BUDGET = str(2**40 - 1)
JULIA = "1.13.5"


def route(kernel, n, passes, stderr, cpus):
	"""The witness hook and active workers per pass."""
	if cpus == 16:
		return route16(kernel, n, passes, stderr)
	# One CPU: a serial fill, one-job sum and dot, and one-participant writers.
	# sum_if runs a native serial loop that reaches no hook (as in the DuckDB showdown).
	if kernel == "filtered":
		require(stderr == "", f"route {kernel} {n}: {stderr[-2000:]!r}")
		return ["SERIAL", [1]]
	want = f"RED {n} false [1]" if kernel in TERMINALS else f"TILE {n} true {n}"
	require(stderr.splitlines() == [want] * passes, f"route {kernel} {n}: {stderr[-2000:]!r}")
	return [want.split()[0], [1]]


def environment(run):
	env = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", XDG_CACHE_HOME=str(run / "cache"),
		# The trailing colon keeps the bundled stdlib depot and drops ~/.julia.
		JULIA_DEPOT_PATH=f"{run / 'depot'}:")
	for key in [k for k in env if k.startswith("JULIA_") and k != "JULIA_DEPOT_PATH"]:
		env.pop(key)
	for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "GOTO_NUM_THREADS"):
		env.pop(key, None)
	require(not [k for k in env if k.startswith("RNX_") and k != "RNX_CONFIG"], "RNX_ variables set")
	return env


def julia_running():
	found = []
	for comm in Path("/proc").glob("[0-9]*/comm"):
		try:
			if comm.read_text().strip() == "julia":
				found.append(comm.parent.name)
		except OSError:
			pass
	return found


def key(contender, kernel, n, cpus):
	return f"{contender}-{kernel}-{n}-{cpus}"


class Runner:
	def __init__(self, julia, log):
		self.julia, self.log, self.env = julia, log, environment(Path.cwd())

	def command(self, contender, kernel, n, passes, cpus, observe):
		if contender != "rnx":
			return [self.julia, "--startup-file=no", "--history-file=no", f"--threads={cpus},0", "kernel.jl",
				contender.removeprefix("julia-"), kernel, str(n), str(passes), str(cpus)]
		src = Path(f"src/{kernel}-{n}-{passes}.rn")
		text = rune_source(kernel, n, passes)
		if not src.exists():
			src.write_text(text)
		require(src.read_text() == text, src)
		return ["./witness" if observe else "./rnx", "--color=never", "run", "--native=on", "--budget", BUDGET, str(src)]

	def launch(self, cmd, cpus):
		mask = SETTINGS[cpus]
		return subprocess.run(cmd, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
			preexec_fn=lambda: os.sched_setaffinity(0, mask))

	def run(self, phase, contender, kernel, n, passes, cpus, rnd=0, observe=False):
		cmd = self.command(contender, kernel, n, passes, cpus, observe)
		load = os.getloadavg()[0]
		before = resource.getrusage(resource.RUSAGE_CHILDREN)
		start = time.perf_counter_ns()
		z = self.launch(cmd, cpus)
		wall = time.perf_counter_ns() - start
		after = resource.getrusage(resource.RUSAGE_CHILDREN)
		cpu = round((after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e9)
		row = dict(phase=phase, contender=contender, kernel=kernel, n=n, passes=passes, cpus=cpus, round=rnd,
			wall_ns=wall, cpu_ns=cpu, load=load, exit=z.returncode, stdout=z.stdout, stderr=z.stderr)
		print(json.dumps(row), file=self.log, flush=True)
		require(z.returncode == 0 and z.stdout.count("\n") == 1, row)
		require(float(z.stdout) == expected_crumble_checksum(kernel, n, passes), row)
		require(observe or not z.stderr, row)
		return row

	def engine(self, kernel, n, cpus):
		cmd = self.command("rnx", kernel, n, 2, cpus, False)
		z = self.launch([*cmd[:-1], "--debug-engine", cmd[-1]], cpus)
		lines = [l for l in z.stderr.splitlines() if l.startswith("rnx: engine=")]
		require(z.returncode == 0 and lines == ["rnx: engine=execution native-requested=on"], z.stderr[-2000:])
		return lines[0]

	def size(self, contender, kernel, n, cpus):
		"""The single-CPU report's rule: t_4k - t_k >= max(0.6 s, setup), runs capped near 10 s."""
		t4 = self.run("size", contender, kernel, n, 4, cpus)["wall_ns"]
		t16 = self.run("size", contender, kernel, n, 16, cpus)["wall_ns"]
		est = (t16 - t4) / (12 * n)
		goal = window_goal_ns(setup_ns(4, 16, t4, t16))
		first = max(1, round(1.15 * goal / (3 * n * est))) if est > 0 else 16
		first = min(first, max(1, int(MAX_RUN_NS * 16 / (4 * max(t16, 1)))))

		def window(k):
			a = self.run("size", contender, kernel, n, k, cpus)["wall_ns"]
			b = self.run("size", contender, kernel, n, 4 * k, cpus)["wall_ns"]
			return b - a, b, setup_ns(k, 4 * k, a, b)
		return size_window(first, window)


def probe(julia, env, cpus):
	cmd = [julia, "--startup-file=no", "--history-file=no", f"--threads={cpus},0", "kernel.jl", "probe"]
	out = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
		preexec_fn=lambda: os.sched_setaffinity(0, SETTINGS[cpus]))
	got = json.loads(out.stdout)
	require(got["threads"] == cpus and got["interactive"] == 0 and got["version"] == JULIA, got)
	return got


def prepare(args):
	require(not julia_running(), f"julia already running: {julia_running()}")
	subprocess.run(["sha256sum", "--check", "--strict", "runner.sha256"], check=True, capture_output=True)
	text = subprocess.check_output(["./rnx", "version"], text=True)
	require(args.rev in text and "dirty=false" in text, text)
	# The witness is the same commit plus witness.patch, so it reports a dirty tree.
	require(args.rev in subprocess.check_output(["./witness", "version"], text=True), "wrong witness revision")
	shutil.copy(HERE / "kernel.jl", "kernel.jl")
	env = environment(Path.cwd())
	version = subprocess.check_output([args.julia, "--startup-file=no", "--version"], text=True, env=env)
	require(version.strip() == f"julia version {JULIA}", version)
	model = [l for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")][0]
	return dict(rev=args.rev, host=socket.gethostname(), cpu=model.split(":", 1)[1].strip(), kernel=os.uname().release,
		power=power_limits(), rnx=text, julia=version.strip(), julia_settings={str(c): probe(args.julia, env, c) for c in SETTINGS},
		files={**{p: sha(p) for p in ("rnx", "witness", "runner.sha256", "kernel.jl")}, "julia": sha(args.julia),
			**{f"scripts/julia_showdown/{p.name}": sha(p) for p in sorted(HERE.iterdir()) if p.suffix in (".py", ".jl")},
			"scripts/scala_multicore/suite.py": sha(HERE.parent / "scala_multicore/suite.py"),
			"scripts/rnx_vs_scala.py": sha(HERE.parent / "rnx_vs_scala.py")})


def main():
	p = argparse.ArgumentParser()
	p.add_argument("--rev", required=True)
	p.add_argument("--julia", required=True)
	args = p.parse_args()
	require(re.fullmatch("[0-9a-f]{40}", args.rev), args.rev)
	os.sched_setaffinity(0, SETTINGS[16])
	require(sorted(os.sched_getaffinity(0)) == SETTINGS[16] and os.cpu_count() == 16, "needs exactly CPUs 0-15")
	for d in ("src", "cache", "depot"):
		Path(d).mkdir()
	begin = time.monotonic()
	meta = prepare(args)
	with open("runs.jsonl", "x") as log:
		r = Runner(args.julia, log)
		for cpus in SETTINGS:
			for kernel in KERNELS:
				for c in CONTENDERS:
					for n in (67, 1000):
						r.run("control", c, kernel, n, 3, cpus)
		routes = {}
		for cpus in SETTINGS:
			for kernel in KERNELS:
				for n in SIZES:
					routes[f"{kernel}-{n}-{cpus}"] = [r.engine(kernel, n, cpus),
						*route(kernel, n, 2, r.run("route", "rnx", kernel, n, 2, cpus, observe=True)["stderr"], cpus)]
					for c in CONTENDERS[1:]:
						r.run("route", c, kernel, n, 2, cpus)
		print("PASS controls and routes", routes, flush=True)
		counts = {}
		for cpus in SETTINGS:
			for n in SIZES:
				for kernel in KERNELS:
					for c in CONTENDERS:
						counts[key(c, kernel, n, cpus)] = r.size(c, kernel, n, cpus)
						print("sized", key(c, kernel, n, cpus), counts[key(c, kernel, n, cpus)], flush=True)
		cells = [(c, kernel, n, cpus, mult * counts[key(c, kernel, n, cpus)])
			for c in CONTENDERS for kernel in KERNELS for n in SIZES for cpus in SETTINGS for mult in (1, 4)]
		rng = random.Random(SEED)
		mask = sorted({cpu for cpus in SETTINGS.values() for cpu in cpus})
		before = thermal(mask)
		for rnd in range(ROUNDS):
			order = cells.copy()
			rng.shuffle(order)
			for c, kernel, n, cpus, passes in order:
				r.run("round", c, kernel, n, passes, cpus, rnd)
			print(f"round {rnd + 1}/{ROUNDS}", flush=True)
		after = thermal(mask)
	require(not julia_running(), f"julia left running: {julia_running()}")
	meta.update(seed=SEED, rounds=ROUNDS, settings={str(c): m for c, m in SETTINGS.items()}, routes=routes, counts=counts,
		thermal=dict(before=before, after=after), depot=sorted(str(p) for p in Path("depot").rglob("*")),
		seconds=round(time.monotonic() - begin), runs=sha("runs.jsonl"))
	with open("meta.json", "x") as f:
		json.dump(meta, f, indent=1)
		print(file=f)
	print("PASS", meta["seconds"], "s", flush=True)


if __name__ == "__main__":
	main()
