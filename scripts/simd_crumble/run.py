#!/usr/bin/env python3
"""SIMD crumble: vector kernels across rnx, the Python data stack and C.

Kept apart from the source-to-completion matrix. Each contender is a fresh
process taking a kernel, a length and a pass count. The time per element is the
slope between two pass counts in the same round, so startup, imports and input
construction cancel. A separate one-pass run at 1M elements gives the time to
the first result, imports included. Every output must equal scalar C's.
"""
import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KERNELS = ["sum", "dot", "count", "filtered", "axpy", "fused", "cumsum"]
SIZES = [1_000, 65_536, 1_000_000, 10_000_000]
PILOT = 2**20
TARGET_NS = 600e6
FIRST_N = 1_000_000

PRELUDE = """pub fn main(args) {
	let xs = [];
	let ys = [];
	let ms = [];
	let i = 0;
	while i < LENGTH {
		let v = ((i * 37 % 64) as f64) * 0.25 - 8.0;
		xs.push(v);
		ys.push(((i * 11 % 32) as f64) * 0.5 - 8.0);
		ms.push(v > 0.0);
		i += 1;
	}
	let n = LENGTH;
"""

BODIES = {
	"sum": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet total = 0.0;", "let s = 0.0;\n\t\tlet j = 0;\n\t\twhile j < n {\n\t\t\ts += x[j];\n\t\t\tj += 1;\n\t\t}\n\t\ttotal += s;", ""),
	"dot": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet y = std::num::Array::from_f64_vec(ys);\n\tlet total = 0.0;", "let s = 0.0;\n\t\tlet j = 0;\n\t\twhile j < n {\n\t\t\ts += x[j] * y[j];\n\t\t\tj += 1;\n\t\t}\n\t\ttotal += s;", ""),
	"count": ("let m = std::num::Array::from_bool_vec(ms);\n\tlet total = 0;", "let j = 0;\n\t\twhile j < n {\n\t\t\tif m[j] {\n\t\t\t\ttotal += 1;\n\t\t\t}\n\t\t\tj += 1;\n\t\t}", ""),
	"filtered": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet total = 0.0;", "let s = 0.0;\n\t\tlet j = 0;\n\t\twhile j < n {\n\t\t\tlet v = x[j];\n\t\t\tif v > 0.0 {\n\t\t\t\ts += v;\n\t\t\t}\n\t\t\tj += 1;\n\t\t}\n\t\ttotal += s;", ""),
	"axpy": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet y = std::num::Array::from_f64_vec(ys);\n\tlet total = 0.0;", "let j = 0;\n\t\twhile j < n {\n\t\t\ty[j] = y[j] + 0.5 * x[j];\n\t\t\tj += 1;\n\t\t}", "let j = 0;\n\twhile j < n {\n\t\ttotal += y[j];\n\t\tj += 1;\n\t}"),
	"fused": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet y = std::num::Array::from_f64_vec(ys);\n\tlet zs = [];\n\tlet k = 0;\n\twhile k < n {\n\t\tzs.push(0.0);\n\t\tk += 1;\n\t}\n\tlet z = std::num::Array::from_f64_vec(zs);\n\tlet total = 0.0;", "let j = 0;\n\t\twhile j < n {\n\t\t\tz[j] = x[j] * y[j] + x[j];\n\t\t\tj += 1;\n\t\t}\n\t\ttotal += z[pass % n];", ""),
	"cumsum": ("let x = std::num::Array::from_f64_vec(xs);\n\tlet cs = [];\n\tlet k = 0;\n\twhile k < n {\n\t\tcs.push(0.0);\n\t\tk += 1;\n\t}\n\tlet c = std::num::Array::from_f64_vec(cs);\n\tlet total = 0.0;", "let acc = 0.0;\n\t\tlet j = 0;\n\t\twhile j < n {\n\t\t\tacc += x[j];\n\t\t\tc[j] = acc;\n\t\t\tj += 1;\n\t\t}\n\t\ttotal += c[n - 1];", ""),
}


FULL_OUTPUT = {"axpy": "y", "fused": "z", "cumsum": "c"}
PARITY_SIZES = [1_000, 4_099]
PARITY_PASSES = 3


def rune_source(kernel: str, n: int, passes: int, full: bool = False) -> str:
	setup, body, after = BODIES[kernel]
	loop = f"\t{setup}\n\tlet pass = 0;\n\twhile pass < {passes} {{\n\t\t{body}\n\t\tpass += 1;\n\t}}\n"
	if full:
		out = FULL_OUTPUT[kernel]
		tail = f'\tlet j = 0;\n\twhile j < n {{\n\t\tprintln!("{{}}", {out}[j]);\n\t\tj += 1;\n\t}}\n}}\n'
		return PRELUDE.replace("LENGTH", str(n)) + loop + tail
	return (
		PRELUDE.replace("LENGTH", str(n))
		+ loop
		+ (f"\t{after}\n" if after else "")
		+ '\tprintln!("{}", total);\n}\n'
	)


def pilot_counts(n: int) -> tuple[int, int]:
	k = max(1, PILOT // n)
	return k, 4 * k


def parse(kernel: str, text: str):
	text = text.strip()
	return int(text) if kernel == "count" else float(text)


def main() -> None:
	ap = argparse.ArgumentParser()
	ap.add_argument("--rnx", type=Path, required=True)
	ap.add_argument("--rev", required=True)
	ap.add_argument("--python", type=Path, required=True, help="interpreter with numpy, pyarrow, pandas and polars")
	ap.add_argument("--out", type=Path, required=True)
	ap.add_argument("--cpu", type=int, default=4)
	ap.add_argument("--rounds", type=int, default=5)
	ap.add_argument("--seed", type=int, default=20261204)
	ap.add_argument("--kernels", default=",".join(KERNELS))
	ap.add_argument("--sizes", default=",".join(map(str, SIZES)))
	ap.add_argument("--only", default="", help="comma-separated contender names")
	args = ap.parse_args()
	kernels = args.kernels.split(",")
	sizes = [int(s) for s in args.sizes.split(",")]
	out = args.out.resolve()
	out.mkdir(parents=True, exist_ok=False)
	(out / "rune").mkdir()
	cache = out / "rnx-cache"
	cache.mkdir()

	env = dict(
		os.environ,
		RNX_CONFIG="",
		NO_COLOR="1",
		PYTHONDONTWRITEBYTECODE="1",
		OMP_NUM_THREADS="1",
		OPENBLAS_NUM_THREADS="1",
		MKL_NUM_THREADS="1",
		POLARS_MAX_THREADS="1",
		XDG_CACHE_HOME=str(cache),
	)
	c_src = HERE / "vector.c"
	bins = {}
	for name, flags in [
		("C scalar", ["-O2", "-fno-tree-vectorize", "-ffp-contract=off"]),
		("C SIMD", ["-O3", "-march=native", "-ffast-math"]),
	]:
		exe = out / name.replace(" ", "-").lower()
		subprocess.run(["gcc", *flags, "-o", str(exe), str(c_src)], check=True)
		bins[name] = exe

	rnx = str(args.rnx.resolve())
	py = str(args.python)
	contender_py = str(HERE / "contender.py")

	def command(contender: str, kernel: str, n: int, passes: int, full: bool = False) -> list[str]:
		extra = ["full"] if full else []
		if contender in bins:
			return [str(bins[contender]), kernel, str(n), str(passes), *extra]
		if contender.startswith("rnx"):
			src = out / "rune" / f"{kernel}-{n}-{passes}{'-full' if full else ''}.rn"
			if not src.exists():
				src.write_text(rune_source(kernel, n, passes, full))
			flags = ["--native=off"] if contender == "rnx native off" else []
			return [rnx, "--color=never", "run", *flags, "--budget", str(2**40 - 1), str(src)]
		return [py, "-I", contender_py, contender.split()[0].lower(), kernel, str(n), str(passes), *extra]

	contenders = ["rnx", "rnx native off", "numpy", "pyarrow", "pandas", "polars", "Python", "C scalar", "C SIMD"]
	if args.only:
		keep = set(args.only.split(","))
		contenders = [c for c in contenders if c in keep]

	os.sched_setaffinity(0, {args.cpu})
	versions = {
		"rnx": subprocess.run([rnx, "version"], capture_output=True, text=True).stdout.strip(),
		"python": subprocess.run([py, "-c", "import sys,numpy,pyarrow,pandas,polars;print(sys.version.split()[0],'numpy',numpy.__version__,'pyarrow',pyarrow.__version__,'pandas',pandas.__version__,'polars',polars.__version__)"], capture_output=True, text=True, env=env).stdout.strip(),
		"gcc": subprocess.run(["gcc", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
		"host": platform.node(),
		"cpu": args.cpu,
	}
	expected: dict = {}

	def run(c: str, kernel: str, n: int, passes: int) -> int:
		with tempfile.TemporaryDirectory(dir=out) as scratch:
			cmd = command(c, kernel, n, passes)
			start = time.perf_counter_ns()
			res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=dict(env, TMPDIR=scratch), timeout=900)
			ns = time.perf_counter_ns() - start
		if res.returncode != 0:
			raise RuntimeError((c, kernel, n, passes, res.returncode, res.stderr[-2000:]))
		key = (kernel, n, passes)
		if key not in expected:
			ref = subprocess.run(command("C scalar", kernel, n, passes), capture_output=True, text=True, check=True)
			expected[key] = parse(kernel, ref.stdout)
		val = parse(kernel, res.stdout)
		if val != expected[key]:
			raise ValueError(f"{c} {key}: {val!r} != C scalar {expected[key]!r}")
		return ns

	# Untimed full-output parity for the array-writing kernels against scalar C.
	parity: dict = {}
	for kernel in [k for k in kernels if k in FULL_OUTPUT]:
		for n in PARITY_SIZES:
			ref = subprocess.run(command("C scalar", kernel, n, PARITY_PASSES, True), capture_output=True, text=True, check=True)
			want = [float(v) for v in ref.stdout.split()]
			if len(want) != n:
				raise ValueError(f"C scalar {kernel} {n}: {len(want)} lanes")
			for c in contenders:
				res = subprocess.run(command(c, kernel, n, PARITY_PASSES, True), stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=900)
				if res.returncode != 0:
					raise RuntimeError((c, kernel, n, "full", res.returncode, res.stderr[-2000:]))
				got = [float(v) for v in res.stdout.split()]
				if got != want:
					bad = next((j for j, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
					raise ValueError(f"{c} {kernel} {n} full output differs from C scalar at lane {bad}")
				parity[f"{c}|{kernel}|{n}"] = "equal"
				print(f"parity {c} {kernel} {n}: {n} lanes equal", flush=True)

	# Pilot: size each cell's pass counts so the timed difference is about TARGET_NS.
	counts: dict = {}
	for kernel in kernels:
		for n in sizes:
			for c in contenders:
				lo, hi = pilot_counts(n)
				est = (run(c, kernel, n, hi) - run(c, kernel, n, lo)) / ((hi - lo) * n)
				k = max(1, round(TARGET_NS / (3 * n * est))) if est > 0 else 4 * lo
				counts[f"{c}|{kernel}|{n}"] = (k, 4 * k)
				print(f"pilot {c} {kernel} {n}: {est:.3g} ns/element -> passes {k},{4 * k}", flush=True)

	cells = []
	for kernel in kernels:
		for n in sizes:
			for c in contenders:
				lo, hi = counts[f"{c}|{kernel}|{n}"]
				cells += [(c, kernel, n, lo, "k"), (c, kernel, n, hi, "4k")]
				if n == FIRST_N:
					cells.append((c, kernel, n, 1, "first"))

	samples: dict = {}
	rng = random.Random(args.seed)
	for rnd in range(args.rounds):
		order = cells[:]
		rng.shuffle(order)
		for i, (c, kernel, n, passes, purpose) in enumerate(order):
			ns = run(c, kernel, n, passes)
			samples.setdefault(f"{c}|{kernel}|{n}|{purpose}", []).append(dict(round=rnd, passes=passes, ns=ns))
			print(f"round {rnd + 1}/{args.rounds} {i + 1}/{len(order)} {c} {kernel} {n} {passes} {ns / 1e6:.1f} ms", flush=True)

	per_element: dict = {}
	first: dict = {}
	for c in contenders:
		for kernel in kernels:
			for n in sizes:
				lo, hi = counts[f"{c}|{kernel}|{n}"]
				a = {s["round"]: s["ns"] for s in samples[f"{c}|{kernel}|{n}|k"]}
				b = {s["round"]: s["ns"] for s in samples[f"{c}|{kernel}|{n}|4k"]}
				slopes = [(b[r] - a[r]) / ((hi - lo) * n) for r in sorted(a)]
				per_element[f"{c}|{kernel}|{n}"] = dict(median=statistics.median(slopes), slopes=slopes)
				if n == FIRST_N:
					first[f"{c}|{kernel}"] = statistics.median(s["ns"] for s in samples[f"{c}|{kernel}|{n}|first"]) / 1e6
	result = dict(rev=args.rev, versions=versions, rounds=args.rounds, target_ns=TARGET_NS, pass_counts={k: list(v) for k, v in counts.items()}, kernels=kernels, sizes=sizes, contenders=contenders, per_element_ns=per_element, first_result_ms=first, full_output_parity=parity, samples_ns=samples)
	(out / "RESULT.json").write_text(json.dumps(result, indent=1))
	(out / "REPORT.md").write_text(render(result))
	print(out / "REPORT.md")


def render(r: dict) -> str:
	ks, cs = r["kernels"], r["contenders"]
	lines = [
		f"# SIMD crumble · rnx `{r['rev'][:8]}`",
		"",
		f"Host {r['versions']['host']}, CPU {r['versions']['cpu']}, every process pinned to that one CPU with library threads at 1. {r['versions']['rnx'].splitlines()[-1] if r['versions']['rnx'] else ''}. Python {r['versions']['python']}. {r['versions']['gcc']}.",
		"",
		"Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot so the difference is about 0.6 s (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.",
		"",
	]
	for n in r["sizes"]:
		lines += [f"## {n:,} elements", "", "| Contender | " + " | ".join(ks) + " |", "|---|" + "---:|" * len(ks)]
		for c in cs:
			cells = []
			for k in ks:
				v = r["per_element_ns"][f"{c}|{k}|{n}"]["median"]
				cells.append(f"{v:.3g}" if v > 0 else "≤0")
			lines.append(f"| {c} | " + " | ".join(cells) + " |")
		lines.append("")
	lines += [
		"## Notes",
		"",
		"- The timed array-writing kernels are observed through their checksums: `axpy` by the final sum of `y`, `fused` by one changing lane per pass, `cumsum` by its last lane per pass. Timed C also adds a full-array memory barrier per pass. Only a separate untimed control compares the complete final output arrays with scalar C"
		+ (f" ({len(r['full_output_parity'])} contender, kernel and length cells, all equal)." if r.get("full_output_parity") else "."),
		"- rnx holds every array as a packed `std::num::Array`, the destinations of `axpy`, `fused` and `cumsum` included. Reports before rnx `14de248f` used ordinary vectors for those destinations, because a packed array could not be assigned into before ADR 0402.",
		"- `C SIMD` is the SIMD-enabled build (`-O3 -march=native -ffast-math`); its per-kernel instruction choice is not verified.",
		"- `fused` is a multiply followed by an add. The SIMD-enabled C build may contract it to a fused multiply-add; the exact inputs make the two indistinguishable here.",
		"- Polars has the sub-picosecond Boolean `count` cells. Polars and pyarrow both reuse one input Series or Array across passes, so their counts may come from a cached or bitmap count rather than a fresh scan of each value.",
		"",
	]
	if r["first_result_ms"]:
		lines += [f"## Time to first result, {FIRST_N:,} elements, one pass", "", "Milliseconds from process start to exit, imports and input construction included.", "", "| Contender | " + " | ".join(ks) + " |", "|---|" + "---:|" * len(ks)]
		for c in cs:
			lines.append(f"| {c} | " + " | ".join(f"{r['first_result_ms'][f'{c}|{k}']:.1f}" for k in ks) + " |")
		lines.append("")
	return "\n".join(lines)


if __name__ == "__main__":
	main()
