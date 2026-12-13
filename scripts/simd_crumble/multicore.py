#!/usr/bin/env python3
"""Multi-core sum and dot: rnx's x.sum() and x.dot(y) against libraries that thread.

Every multi-core contender runs under the same CPU mask with its library's default thread
count; the one-CPU rows run under a single CPU. Each process takes a kernel, a length and a
pass count. The time per element is the slope between k and 4k passes in the same round, so
startup, imports and input construction cancel. Each round runs every process once in a seeded
shuffled order. Inputs are exact in binary64, so every summation order gives the same total, and
every output must equal passes times the scalar C total.

	python3 multicore.py --rnx RNX --python PY --mask 0-7,10-15 --one 6 --out DIR [--rounds 7]
	python3 multicore.py --report DIR > REPORT.md
"""
import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KERNELS = ["sum", "dot"]
SIZES = [10_000_000, 100_000_000]
WINDOW_NS = 1.5e9
MAX_RUN_NS = 20e9
SEED = 445
# (label, mask, kind): kind picks the command; mask "multi" or "one".
CONTENDERS = [
	("rnx", "multi", "rnx"),
	("rnx, one CPU", "one", "rnx"),
	("numpy", "multi", "numpy"),
	("pyarrow", "multi", "pyarrow"),
	("polars", "multi", "polars"),
	("C OpenMP", "multi", "omp"),
	("C SIMD, one CPU", "one", "simd"),
]
THREAD_VARS = ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS", "RAYON_NUM_THREADS"]


def cpus(text: str) -> list[int]:
	out = []
	for part in text.split(","):
		lo, _, hi = part.partition("-")
		out += range(int(lo), int(hi or lo) + 1)
	return sorted(set(out))


def rune_source(kernel: str, n: int, passes: int) -> str:
	fill_y = "\n\t\ty[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0;" if kernel == "dot" else ""
	make_y = "\n\tlet y = std::num::Array::filled(n, 0.0);" if kernel == "dot" else ""
	call = "x.dot(y)" if kernel == "dot" else "x.sum()"
	return (
		f"pub fn main(args) {{\n\tlet n = {n};\n\tlet x = std::num::Array::filled(n, 0.0);{make_y}\n"
		f"\tlet i = 0;\n\twhile i < n {{\n\t\tx[i] = ((i * 37 % 64) as f64) * 0.25 - 8.0;{fill_y}\n\t\ti += 1;\n\t}}\n"
		f"\tlet total = 0.0;\n\tlet pass = 0;\n\twhile pass < {passes} {{\n\t\ttotal += {call};\n\t\tpass += 1;\n\t}}\n"
		'\tprintln!("{}", total);\n}\n'
	)


def env(cache: Path) -> dict:
	e = dict(os.environ, RNX_CONFIG="", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1", XDG_CACHE_HOME=str(cache))
	for v in THREAD_VARS:
		e.pop(v, None)
	return e


def build(out: Path) -> dict:
	bins = {}
	for name, src, flags in [
		("scalar", "vector.c", ["-O2", "-fno-tree-vectorize", "-ffp-contract=off"]),
		("simd", "vector.c", ["-O3", "-march=native", "-ffast-math"]),
		("omp", "multicore.c", ["-O3", "-march=native", "-ffast-math", "-fopenmp"]),
	]:
		exe = out / f"c-{name}"
		subprocess.run(["gcc", *flags, "-o", str(exe), str(HERE / src)], check=True)
		bins[name] = str(exe)
	return bins


class Runner:
	def __init__(self, out: Path, args, bins: dict):
		self.out, self.bins, self.rnx, self.py = out, bins, str(Path(args.rnx).resolve()), args.python
		self.masks = {"multi": cpus(args.mask), "one": cpus(args.one)}
		self.env = env(out / "cache")
		(out / "rune").mkdir(exist_ok=True)

	def command(self, kind: str, kernel: str, n: int, passes: int) -> list[str]:
		if kind == "rnx":
			src = self.out / "rune" / f"{kernel}-{n}-{passes}.rn"
			if not src.exists():
				src.write_text(rune_source(kernel, n, passes))
			return [self.rnx, "--color=never", "run", "--budget", str(2**40 - 1), str(src)]
		if kind in self.bins:
			return [self.bins[kind], kernel, str(n), str(passes)]
		return [self.py, "-I", str(HERE / "contender.py"), kind, kernel, str(n), str(passes)]

	def run(self, contender: tuple, kernel: str, n: int, passes: int) -> tuple[int, float]:
		label, mask, kind = contender
		cpu = self.masks[mask]
		t0 = time.perf_counter_ns()
		p = subprocess.run(
			self.command(kind, kernel, n, passes),
			env=self.env, capture_output=True, text=True, timeout=600,
			preexec_fn=lambda: os.sched_setaffinity(0, cpu),
		)
		ns = time.perf_counter_ns() - t0
		if p.returncode:
			raise SystemExit(f"{label} {kernel} {n} {passes}: exit {p.returncode}\n{p.stderr}")
		return ns, float(p.stdout.strip().splitlines()[-1])


def versions(args) -> dict:
	rnx = subprocess.run([args.rnx, "version"], capture_output=True, text=True).stdout.strip()
	libs = subprocess.run(
		[args.python, "-I", "-c", "import sys,numpy,pyarrow,polars;print(sys.version.split()[0],numpy.__version__,pyarrow.__version__,polars.__version__)"],
		capture_output=True, text=True, check=True,
	).stdout.split()
	gcc = subprocess.run(["gcc", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
	model = next((l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")), "")
	return dict(host=platform.node(), cpu=model, rnx=rnx, python=libs[0], numpy=libs[1], pyarrow=libs[2], polars=libs[3], gcc=gcc)


def size(timed) -> int:
	"""Grow k until one k-to-4k window differs by at least max(WINDOW_NS, estimated setup).

	A near-zero difference grows k at most sixteenfold per step, and the 4k run never grows past
	MAX_RUN_NS judged by the whole 4k time, an upper bound on the cost per pass.
	"""
	k = 1
	for _ in range(12):
		t1, t4 = timed(k), timed(4 * k)
		d = t4 - t1
		goal = max(WINDOW_NS, t1 - d / 3)
		if d >= goal or t4 >= MAX_RUN_NS:
			return k
		grow = min(16.0, max(2.0, 1.2 * goal / d)) if d > goal / 16 else 16.0
		k = max(k + 1, min(int(k * grow + 0.999), int(k * MAX_RUN_NS / t4)))
	return k


def measure(args) -> None:
	out = Path(args.out)
	out.mkdir(parents=True)
	bins = build(out)
	r = Runner(out, args, bins)
	meta = dict(versions=versions(args), masks=r.masks, rounds=args.rounds, seed=SEED, window_ns=WINDOW_NS, started=time.time())
	samples = (out / "SAMPLES.jsonl").open("w")
	expected, counts = {}, {}
	sizes = [int(s) for s in args.sizes.split(",")]
	meta["sizes"] = sizes
	for kernel in KERNELS:
		for n in sizes:
			ref = subprocess.run([bins["scalar"], kernel, str(n), "1"], capture_output=True, text=True, check=True)
			expected[(kernel, n)] = float(ref.stdout.strip())

	def timed(c, kernel, n, passes, rnd):
		ns, val = r.run(c, kernel, n, passes)
		want = passes * expected[(kernel, n)]
		if val != want:
			raise SystemExit(f"{c[0]} {kernel} {n} {passes}: {val!r} != {want!r}")
		samples.write(json.dumps(dict(contender=c[0], kernel=kernel, n=n, passes=passes, round=rnd, ns=ns)) + "\n")
		samples.flush()
		return ns

	for c in CONTENDERS:
		for kernel in KERNELS:
			for n in sizes:
				k = size(lambda q: timed(c, kernel, n, q, 0))
				counts[f"{c[0]}|{kernel}|{n}"] = k
				print(f"sized {c[0]} {kernel} {n}: k={k}", flush=True)
	rng = random.Random(SEED)
	for rnd in range(1, args.rounds + 1):
		jobs = [(c, kernel, n, m) for c in CONTENDERS for kernel in KERNELS for n in sizes for m in (1, 4)]
		rng.shuffle(jobs)
		for c, kernel, n, m in jobs:
			timed(c, kernel, n, m * counts[f"{c[0]}|{kernel}|{n}"], rnd)
		print(f"round {rnd} done", flush=True)
	meta.update(counts=counts, finished=time.time())
	(out / "RUN.json").write_text(json.dumps(meta, indent=1) + "\n")


def slopes(out: Path) -> tuple[dict, dict]:
	meta = json.loads((out / "RUN.json").read_text())
	rows = [json.loads(l) for l in (out / "SAMPLES.jsonl").read_text().splitlines()]
	cells = {}
	for key, k in meta["counts"].items():
		c, kernel, n = key.split("|")
		n = int(n)
		at = {(s["round"], s["passes"]): s["ns"] for s in rows if s["contender"] == c and s["kernel"] == kernel and s["n"] == n and s["round"] > 0}
		cells[(c, kernel, n)] = [(at[(q, 4 * k)] - at[(q, k)]) / (3 * k * n) for q in range(1, meta["rounds"] + 1)]
	return meta, cells


def fmt(v: float) -> str:
	return f"{v:.3f}" if v < 1 else f"{v:.2f}" if v < 10 else f"{v:.1f}"


def report(out: Path) -> None:
	meta, cells = slopes(out)
	v, m = meta["versions"], meta["masks"]
	rev = v["rnx"].split("monorepo ")[-1][:8] if "monorepo " in v["rnx"] else "?"
	day = time.strftime("%Y-%m-%d", time.localtime(meta["started"]))
	print(f"# Multi-core sum and dot · {day} · rnx `{rev}`\n")
	print(f"Host {v['host']}, {v['cpu']}. {v['rnx'].splitlines()[-1]}. Python {v['python']} numpy {v['numpy']} pyarrow {v['pyarrow']} polars {v['polars']}. {v['gcc']}.\n")
	multi = ",".join(map(str, m["multi"]))
	print(
		f"Multi-core rows run under CPUs {multi} ({len(m['multi'])} logical CPUs) with each library's default thread count; "
		f"rows marked one CPU run under CPU {','.join(map(str, m['one']))}. rnx calls `x.sum()` and `x.dot(y)` on packed `std::num::Array` inputs; "
		"numpy, pyarrow and polars use their own sum and dot; C OpenMP is an OpenMP SIMD reduction and C SIMD the crumble's `-O3 -march=native -ffast-math` loop. "
		f"Values are **ns per element**, the median over {meta['rounds']} rounds of the slope between k and 4k passes in the same round, "
		"every process in a seeded shuffled order each round. Lower is faster. Every output equals passes times the scalar C total.\n"
	)
	for n in meta["sizes"]:
		print(f"## {n:,} elements\n")
		print("| Contender | sum | dot | sum spread | dot spread |\n|---|---:|---:|---:|---:|")
		for c, _, _ in CONTENDERS:
			med = [statistics.median(cells[(c, k, n)]) for k in KERNELS]
			spread = [max(cells[(c, k, n)]) / min(cells[(c, k, n)]) - 1 for k in KERNELS]
			print(f"| {c} | {fmt(med[0])} | {fmt(med[1])} | {spread[0]:.1%} | {spread[1]:.1%} |")
		one = [statistics.median(cells[("rnx, one CPU", k, n)]) for k in KERNELS]
		many = [statistics.median(cells[("rnx", k, n)]) for k in KERNELS]
		print(f"\nrnx on the mask against rnx on one CPU: sum {one[0] / many[0]:.2f}×, dot {one[1] / many[1]:.2f}×.\n")
	print("Spread is the largest round slope over the smallest, minus one.")


if __name__ == "__main__":
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--rnx")
	ap.add_argument("--python")
	ap.add_argument("--mask", help="CPU list for the multi-core rows, e.g. 0-7,10-15")
	ap.add_argument("--one", help="the CPU for the one-CPU rows")
	ap.add_argument("--out")
	ap.add_argument("--rounds", type=int, default=7)
	ap.add_argument("--sizes", default=",".join(map(str, SIZES)))
	ap.add_argument("--report")
	a = ap.parse_args()
	if a.report:
		report(Path(a.report))
	elif not all([a.rnx, a.python, a.mask, a.one, a.out]):
		ap.error("--rnx, --python, --mask, --one and --out are required to measure")
	else:
		measure(a)
