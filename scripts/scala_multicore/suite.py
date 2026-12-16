"""Optiplex only. rnx and Scala 3 on JDK parallel streams, six kernels, all 16 CPUs.

Run from a fresh directory that holds `rnx`, `witness`, `witness.patch`, `version`
and `runner.sha256` from scripts/duckdb_showdown/build.sh at --rev.
One invocation builds the Scala jar, checks checksums and rnx routes, sizes each
cell, then runs shuffled rounds. Every launch is appended to runs.jsonl;
report.py reads only runs.jsonl and meta.json.
"""
import argparse
import hashlib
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
from rnx_vs_scala import (CRUMBLE_KERNELS, MAX_RUN_NS, expected_crumble_checksum,  # noqa: E402
	rune_crumble_source, setup_ns, size_window, thermal, window_goal_ns)

KERNELS = [k for k, _ in CRUMBLE_KERNELS]
SIZES = (10_000_000, 100_000_000)
CONTENDERS = ("rnx", "scala")
MASK = list(range(16))
ROUNDS = 5
SEED = 453
BUDGET = str(2**40 - 1)
JDK = "25.0.5.1"
# rnx fills inputs and runs certified writers on the shared scheduler from this length.
PARALLEL_ROWS = 1_000_000
# The single-CPU sources reduce with ordered loops, which rnx keeps on one core.
# These array terminals are the multi-core reductions.
TERMINALS = {"sum": "x.sum()", "dot": "x.dot(y)", "filtered": "x.iter().sum_if(|a| a > 0.0)"}
HOOK = {"sum": "RED", "dot": "RED", "filtered": "RED", "axpy": "WRITE", "fused": "WRITE", "cumsum": "TILE"}


def require(ok, detail):
	if not ok:
		raise SystemExit(f"FAIL: {detail}")


def sha(path):
	return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rune_source(kernel, n, passes):
	s = rune_crumble_source(kernel, n, passes)
	if kernel in TERMINALS:
		head, rest = s.split(f"\twhile pass < {passes} {{\n", 1)
		_, tail = rest.split("\t\tpass += 1;\n", 1)
		s = f"{head}\twhile pass < {passes} {{\n\t\ttotal += {TERMINALS[kernel]};\n\t\tpass += 1;\n{tail}"
	return s


def route(kernel, n, passes, stderr):
	"""Active workers per pass from the witness hooks. The parallel input fill comes first."""
	events = []
	for line in stderr.splitlines():
		if line.startswith(("RED ", "WRITE ")):
			info, jobs = line.split("[")
			fields = info.split()
			require(int(fields[1]) == n, line)
			counts = json.loads("[" + jobs)
			require(1 <= len(counts) <= 8 and counts[0] > 0 and all(type(c) is int and c >= 0 for c in counts), line)
			if fields[0] == "RED":
				require(fields[2] == str(kernel == "filtered").lower(), line)
			events.append((fields[0], sum(c > 0 for c in counts)))
		else:
			require(line == f"TILE {n} true {n}", line)
			events.append(("TILE", 1))
	require(n >= PARALLEL_ROWS and events and events[0][0] == "WRITE" and events[0][1] >= 2, events)
	events = events[1:]
	require(len(events) == passes and all(k == HOOK[kernel] for k, _ in events), events)
	require(kernel == "cumsum" or all(a >= 2 for _, a in events), events)
	return [HOOK[kernel], sorted({a for _, a in events})]


def environment():
	env = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", XDG_CACHE_HOME=str(Path("cache").resolve()))
	for key in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS"):
		env.pop(key, None)
	require(not [k for k in env if k.startswith("RNX_") and k != "RNX_CONFIG"], "RNX_ variables set")
	return env


def java_running():
	found = []
	for comm in Path("/proc").glob("[0-9]*/comm"):
		try:
			if comm.read_text().strip() == "java":
				found.append(comm.parent.name)
		except OSError:
			pass
	return found


def power_limits():
	d = Path("/sys/class/powercap/intel-rapl:0")
	require((d / "name").read_text().strip() == "package-0", "no package RAPL domain")
	return {f.read_text().strip(): int((d / f.name.replace("_name", "_power_limit_uw")).read_text()) / 1e6
		for f in sorted(d.glob("constraint_*_name"))}


class Runner:
	def __init__(self, java, log):
		self.java, self.log, self.env = java, log, environment()

	def command(self, contender, kernel, n, passes, observe):
		if contender == "scala":
			return [self.java, "-jar", "par.jar", kernel, str(n), str(passes)]
		src = Path(f"src/{kernel}-{n}-{passes}.rn")
		text = rune_source(kernel, n, passes)
		if not src.exists():
			src.write_text(text)
		require(src.read_text() == text, src)
		return ["./witness" if observe else "./rnx", "--color=never", "run", "--native=on", "--budget", BUDGET, str(src)]

	def run(self, phase, contender, kernel, n, passes, rnd=0, observe=False):
		cmd = self.command(contender, kernel, n, passes, observe)
		load = os.getloadavg()[0]
		before = resource.getrusage(resource.RUSAGE_CHILDREN)
		start = time.perf_counter_ns()
		z = subprocess.run(cmd, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
		wall = time.perf_counter_ns() - start
		after = resource.getrusage(resource.RUSAGE_CHILDREN)
		cpu = round((after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e9)
		row = dict(phase=phase, contender=contender, kernel=kernel, n=n, passes=passes, round=rnd,
			wall_ns=wall, cpu_ns=cpu, load=load, exit=z.returncode, stdout=z.stdout, stderr=z.stderr)
		print(json.dumps(row), file=self.log, flush=True)
		require(z.returncode == 0 and z.stdout.count("\n") == 1, row)
		require(float(z.stdout) == expected_crumble_checksum(kernel, n, passes), row)
		require(observe or not z.stderr, row)
		return row

	def engine(self, kernel, n):
		cmd = self.command("rnx", kernel, n, 2, False)
		z = subprocess.run([*cmd[:-1], "--debug-engine", cmd[-1]], env=self.env, stdin=subprocess.DEVNULL,
			capture_output=True, text=True, timeout=120)
		lines = [l for l in z.stderr.splitlines() if l.startswith("rnx: engine=")]
		require(z.returncode == 0 and lines == ["rnx: engine=execution native-requested=on"], z.stderr[-2000:])
		return lines[0]

	def size(self, contender, kernel, n):
		"""The single-CPU report's rule: t_4k - t_k >= max(0.6 s, setup), runs capped near 10 s."""
		t4 = self.run("size", contender, kernel, n, 4)["wall_ns"]
		t16 = self.run("size", contender, kernel, n, 16)["wall_ns"]
		est = (t16 - t4) / (12 * n)
		goal = window_goal_ns(setup_ns(4, 16, t4, t16))
		first = max(1, round(1.15 * goal / (3 * n * est))) if est > 0 else 16
		first = min(first, max(1, int(MAX_RUN_NS * 16 / (4 * max(t16, 1)))))

		def window(k):
			a = self.run("size", contender, kernel, n, k)["wall_ns"]
			b = self.run("size", contender, kernel, n, 4 * k)["wall_ns"]
			return b - a, b, setup_ns(k, 4 * k, a, b)
		return size_window(first, window)


def build(args):
	require(not java_running(), f"java already running: {java_running()}")
	subprocess.run(["sha256sum", "--check", "--strict", "runner.sha256"], check=True, capture_output=True)
	text = subprocess.check_output(["./rnx", "version"], text=True)
	require(args.rev in text and "dirty=false" in text, text)
	# The witness is the same commit plus witness.patch, so it reports a dirty tree.
	require(args.rev in subprocess.check_output(["./witness", "version"], text=True), "wrong witness revision")
	# Scala CLI keeps its .scala-build cache beside the source, so compile a copy here.
	Path("scala").mkdir()
	shutil.copy(HERE / "ParKernel.scala", "scala/ParKernel.scala")
	subprocess.run([args.scala, "--power", "package", "--assembly", "-f", "-o", "par.jar", "scala/ParKernel.scala"],
		check=True, stdin=subprocess.DEVNULL)
	subprocess.run([args.scala, "--power", "bloop", "exit"], check=True, stdin=subprocess.DEVNULL, capture_output=True)
	# The build server exits shortly after the exit command returns.
	deadline = time.monotonic() + 30
	while java_running() and time.monotonic() < deadline:
		time.sleep(0.5)
	require(not java_running(), f"java still running after bloop exit: {java_running()}")
	jdk = subprocess.run([args.java, "-version"], capture_output=True, text=True, check=True).stderr
	require(JDK in jdk, jdk)
	model = [l for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")][0]
	return dict(rev=args.rev, host=socket.gethostname(), cpu=model.split(":", 1)[1].strip(), kernel=os.uname().release,
		power=power_limits(), rnx=subprocess.check_output(["./rnx", "version"], text=True),
		scala=subprocess.check_output([args.scala, "version"], text=True, stdin=subprocess.DEVNULL), jdk=jdk,
		files={**{p: sha(p) for p in ("rnx", "witness", "runner.sha256", "par.jar")},
			**{f"scripts/scala_multicore/{p.name}": sha(p) for p in sorted(HERE.iterdir()) if p.suffix in (".py", ".scala")},
			"scripts/rnx_vs_scala.py": sha(HERE.parent / "rnx_vs_scala.py")})


def main():
	p = argparse.ArgumentParser()
	p.add_argument("--rev", required=True)
	p.add_argument("--java", required=True)
	p.add_argument("--scala", required=True)
	args = p.parse_args()
	require(re.fullmatch("[0-9a-f]{40}", args.rev), args.rev)
	os.sched_setaffinity(0, MASK)
	require(sorted(os.sched_getaffinity(0)) == MASK and os.cpu_count() == len(MASK), "needs exactly CPUs 0-15")
	Path("src").mkdir()
	Path("cache").mkdir()
	begin = time.monotonic()
	meta = build(args)
	with open("runs.jsonl", "x") as log:
		r = Runner(args.java, log)
		for kernel in KERNELS:
			for c in CONTENDERS:
				for n in (67, 1000):
					r.run("control", c, kernel, n, 3)
		routes = {}
		for kernel in KERNELS:
			for n in SIZES:
				routes[f"{kernel}-{n}"] = [r.engine(kernel, n),
					*route(kernel, n, 2, r.run("route", "rnx", kernel, n, 2, observe=True)["stderr"])]
				r.run("route", "scala", kernel, n, 2)
		print("PASS controls and routes", routes, flush=True)
		counts = {}
		for n in SIZES:
			for kernel in KERNELS:
				for c in CONTENDERS:
					counts[f"{c}-{kernel}-{n}"] = r.size(c, kernel, n)
					print("sized", c, kernel, n, counts[f"{c}-{kernel}-{n}"], flush=True)
		cells = [(c, kernel, n, mult * counts[f"{c}-{kernel}-{n}"])
			for c in CONTENDERS for kernel in KERNELS for n in SIZES for mult in (1, 4)]
		rng = random.Random(SEED)
		before = thermal(MASK)
		for rnd in range(ROUNDS):
			order = cells.copy()
			rng.shuffle(order)
			for c, kernel, n, passes in order:
				r.run("round", c, kernel, n, passes, rnd)
			print(f"round {rnd + 1}/{ROUNDS}", flush=True)
		after = thermal(MASK)
	require(not java_running(), f"java left running: {java_running()}")
	meta.update(seed=SEED, rounds=ROUNDS, mask=MASK, routes=routes, counts=counts, thermal=dict(before=before, after=after),
		seconds=round(time.monotonic() - begin), runs=sha("runs.jsonl"))
	with open("meta.json", "x") as f:
		json.dump(meta, f, indent=1)
		print(file=f)
	print("PASS", meta["seconds"], "s", flush=True)


if __name__ == "__main__":
	main()
