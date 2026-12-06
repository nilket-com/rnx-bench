#!/usr/bin/env python3
"""SIMD crumble pipeline group: one filter -> expression -> sum workload.

Over the rows with s < THRESHOLD, count them and sum e = x*y + 0.5*x - y, on
hashed, non-periodic inputs that are exact in binary64. C runs six execution
strategies of the same workload with two compiler settings; Rune runs the same
strategies where it can express them; the libraries run it in their own idioms.
Values are ns per input row, measured as in run.py, and every result must equal
scalar C's fused loop at the same pass count.
"""
import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from run import (
	COOLDOWN_MIN_N,
	COOLDOWN_S,
	MAX_RUN_NS,
	TARGET_NS,
	TIMEOUT_S,
	first_estimate,
	setup_ns,
	size_window,
	window,
)

HERE = Path(__file__).resolve().parent
SIZES = [1_000_000, 10_000_000]
THRESHOLDS = [5, 50]
STRATEGIES = ["element", "crumb128", "crumb1024", "crumb8192", "column", "fused"]
C_BUILDS = {
	"scalar": ["-O2", "-fno-tree-vectorize", "-ffp-contract=off"],
	"SIMD": ["-O3", "-march=native", "-ffast-math"],
}
LIBRARIES = ["python", "numpy", "numexpr", "pyarrow", "pandas", "polars-eager", "polars-lazy", "polars-streaming", "duckdb"]
PILOT = 2**20

RUNE_FUNCTIONS = """fn mix(i) {
	let h1 = (i * 1597334677) % 2147483648;
	let h2 = ((h1 ^ (h1 >> 13)) * 1103515245) % 2147483648;
	h2 ^ (h2 >> 16)
}

fn sel1(s, t) {
	s < t
}

fn mul1(a, b) {
	a * b
}

fn addhalf1(a, x) {
	a + 0.5 * x
}

fn sub1(b, y) {
	b - y
}

fn sel_lt(s, t, base, len, idx) {
	let k = 0;
	let j = 0;
	while j < len {
		idx[k] = j;
		if s[base + j] < t {
			k += 1;
		}
		j += 1;
	}
	k
}

fn mul_sel(x, y, base, idx, k, a) {
	let m = 0;
	while m < k {
		let r = base + idx[m];
		a[m] = x[r] * y[r];
		m += 1;
	}
}

fn addhalf_sel(a, x, base, idx, k, b) {
	let m = 0;
	while m < k {
		b[m] = a[m] + 0.5 * x[base + idx[m]];
		m += 1;
	}
}

fn sub_sel(b, y, base, idx, k, e) {
	let m = 0;
	while m < k {
		e[m] = b[m] - y[base + idx[m]];
		m += 1;
	}
}

fn sum(e, k) {
	let s = 0.0;
	let m = 0;
	while m < k {
		s += e[m];
		m += 1;
	}
	s
}
"""

RUNE_BODIES = {
	"fused": """let j = 0;
		while j < n {
			if s[j] < t {
				total += x[j] * y[j] + 0.5 * x[j] - y[j];
				count += 1;
			}
			j += 1;
		}""",
	"element": """let j = 0;
		while j < n {
			if sel1(s[j], t) {
				total += sub1(addhalf1(mul1(x[j], y[j]), x[j]), y[j]);
				count += 1;
			}
			j += 1;
		}""",
	"crumb": """let base = 0;
		while base < n {
			let len = if n - base < CRUMB { n - base } else { CRUMB };
			let k = sel_lt(s, t, base, len, idx);
			mul_sel(x, y, base, idx, k, a);
			addhalf_sel(a, x, base, idx, k, b);
			sub_sel(b, y, base, idx, k, e);
			total += sum(e, k);
			count += k;
			base += CRUMB;
		}""",
}


def rune_source(strategy: str, t: int, n: int, passes: int) -> str:
	crumb = n if strategy == "column" else int(strategy[5:]) if strategy.startswith("crumb") else 0
	scratch = ""
	if crumb:
		scratch = f"""	let idx = [];
	let a = [];
	let b = [];
	let e = [];
	let z = 0;
	while z < {crumb} {{
		idx.push(0);
		a.push(0.0);
		b.push(0.0);
		e.push(0.0);
		z += 1;
	}}
"""
	body = RUNE_BODIES["crumb" if crumb else strategy].replace("CRUMB", str(crumb))
	return (
		RUNE_FUNCTIONS
		+ f"""
pub fn main(args) {{
	let xs = [];
	let ys = [];
	let ss = [];
	let i = 0;
	while i < {n} {{
		let h = mix(i);
		xs.push(((h % 64) as f64) * 0.25 - 8.0);
		ys.push((((h >> 6) % 32) as f64) * 0.5 - 8.0);
		ss.push((h >> 11) % 100);
		i += 1;
	}}
	let x = std::num::Array::from_f64_vec(xs);
	let y = std::num::Array::from_f64_vec(ys);
	let s = std::num::Array::from_i64_vec(ss);
	let n = {n};
	let t = {t};
	let count = 0;
	let total = 0.0;
{scratch}	let pass = 0;
	while pass < {passes} {{
		{body}
		pass += 1;
	}}
	println!("{{}} {{}}", count, total);
}}
"""
	)


def main() -> None:
	ap = argparse.ArgumentParser()
	ap.add_argument("--rnx", type=Path, required=True)
	ap.add_argument("--rev", required=True)
	ap.add_argument("--python", type=Path, required=True)
	ap.add_argument("--out", type=Path, required=True)
	ap.add_argument("--cpu", type=int, default=4)
	ap.add_argument("--rounds", type=int, default=5)
	ap.add_argument("--seed", type=int, default=20261204)
	ap.add_argument("--sizes", default=",".join(map(str, SIZES)))
	ap.add_argument("--only", default="", help="comma-separated contender names")
	args = ap.parse_args()
	sizes = [int(v) for v in args.sizes.split(",")]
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
		NUMEXPR_NUM_THREADS="1",
		NUMEXPR_MAX_THREADS="1",
		POLARS_MAX_THREADS="1",
		XDG_CACHE_HOME=str(cache),
	)
	bins = {}
	for build, flags in C_BUILDS.items():
		exe = out / f"pipeline-{build.lower()}"
		subprocess.run(["gcc", *flags, "-o", str(exe), str(HERE / "pipeline.c")], check=True)
		bins[build] = exe
	rnx = str(args.rnx.resolve())
	py = str(args.python)

	contenders = [f"C {b} {s}" for b in C_BUILDS for s in STRATEGIES]
	contenders += ["rnx fused", "rnx native off fused"] + [f"rnx {s}" for s in STRATEGIES if s != "fused"]
	contenders += LIBRARIES
	if args.only:
		keep = set(args.only.split(","))
		contenders = [c for c in contenders if c in keep]

	def command(c: str, t: int, n: int, passes: int) -> list[str]:
		if c.startswith("C "):
			_, build, strategy = c.split()
			return [str(bins[build]), strategy, str(t), str(n), str(passes)]
		if c.startswith("rnx"):
			strategy = c.split()[-1]
			src = out / "rune" / f"{strategy}-{t}-{n}-{passes}.rn"
			if not src.exists():
				src.write_text(rune_source(strategy, t, n, passes))
			flags = ["--native=off"] if "native off" in c else []
			return [rnx, "--color=never", "run", *flags, "--budget", str(2**40 - 1), str(src)]
		return [py, "-I", str(HERE / "pipeline.py"), c, str(t), str(n), str(passes)]

	os.sched_setaffinity(0, {args.cpu})
	versions = {
		"rnx": subprocess.run([rnx, "version"], capture_output=True, text=True).stdout.strip(),
		"python": subprocess.run([py, "-c", "import sys,numpy,numexpr,pyarrow,pandas,polars,duckdb;print(sys.version.split()[0],'numpy',numpy.__version__,'numexpr',numexpr.__version__,'pyarrow',pyarrow.__version__,'pandas',pandas.__version__,'polars',polars.__version__,'duckdb',duckdb.__version__)"], capture_output=True, text=True, env=env).stdout.strip(),
		"gcc": subprocess.run(["gcc", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
		"host": platform.node(),
		"cpu": args.cpu,
	}
	expected: dict = {}

	def run(c: str, t: int, n: int, passes: int) -> int:
		with tempfile.TemporaryDirectory(dir=out) as scratch:
			cmd = command(c, t, n, passes)
			if n >= COOLDOWN_MIN_N and COOLDOWN_S > 0:
				time.sleep(COOLDOWN_S)
			start = time.perf_counter_ns()
			res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=dict(env, TMPDIR=scratch), timeout=TIMEOUT_S)
			ns = time.perf_counter_ns() - start
		if res.returncode != 0:
			raise RuntimeError((c, t, n, passes, res.returncode, res.stderr[-2000:]))
		key = (t, n, passes)
		if key not in expected:
			ref = subprocess.run(command("C scalar fused", t, n, passes), capture_output=True, text=True, check=True, timeout=TIMEOUT_S).stdout.split()
			expected[key] = (int(ref[0]), float(ref[1]))
		got = res.stdout.split()
		val = (int(got[0]), float(got[1]))
		if val != expected[key]:
			raise ValueError(f"{c} {key}: {val!r} != C scalar fused {expected[key]!r}")
		return ns

	scratch_bytes = {}
	for build in C_BUILDS:
		for strategy in STRATEGIES:
			for n in sizes:
				line = subprocess.run([str(bins[build]), strategy, "50", str(n), "1"], capture_output=True, text=True, check=True).stdout.split()
				scratch_bytes[f"{strategy}|{n}"] = int(line[2])

	# Every output is checked against scalar C fused at the same pass count, so no contender's k
	# may grow past what that reference can run within MAX_RUN_NS (see run.py).
	ref_caps: dict = {}

	def reference_cap(t: int, n: int) -> int:
		if (t, n) not in ref_caps:
			hi = 4 * max(1, PILOT // n)
			ref_caps[(t, n)] = max(1, int(MAX_RUN_NS * hi / (4 * max(run("C scalar fused", t, n, hi), 1))))
		return ref_caps[(t, n)]

	counts: dict = {}
	for t in THRESHOLDS:
		for n in sizes:
			for c in contenders:
				lo, hi = max(1, PILOT // n), 4 * max(1, PILOT // n)
				t_lo, t_hi = run(c, t, n, lo), run(c, t, n, hi)
				k_max = reference_cap(t, n)
				k = size_window(first_estimate(n, lo, hi, t_lo, t_hi), lambda k: window(lambda p: run(c, t, n, p), k), k_max)
				counts[f"{c}|{t}|{n}"] = (k, 4 * k)
				print(f"pilot {c} t={t} {n}: passes {k},{4 * k} (reference cap {k_max})", flush=True)

	cells = []
	for t in THRESHOLDS:
		for n in sizes:
			for c in contenders:
				lo, hi = counts[f"{c}|{t}|{n}"]
				cells += [(c, t, n, lo, "k"), (c, t, n, hi, "4k")]
	samples: dict = {}
	rng = random.Random(args.seed)
	for rnd in range(args.rounds):
		order = cells[:]
		rng.shuffle(order)
		for i, (c, t, n, passes, purpose) in enumerate(order):
			ns = run(c, t, n, passes)
			samples.setdefault(f"{c}|{t}|{n}|{purpose}", []).append(dict(round=rnd, passes=passes, ns=ns))
			print(f"round {rnd + 1}/{args.rounds} {i + 1}/{len(order)} {c} t={t} {n} {passes} {ns / 1e6:.1f} ms", flush=True)

	per_row: dict = {}
	windows: dict = {}
	for t in THRESHOLDS:
		for n in sizes:
			for c in contenders:
				cell = f"{c}|{t}|{n}"
				lo, hi = counts[cell]
				a = {s["round"]: s["ns"] for s in samples[f"{cell}|k"]}
				b = {s["round"]: s["ns"] for s in samples[f"{cell}|4k"]}
				rounds = sorted(a)
				diffs = [b[r] - a[r] for r in rounds]
				setups = [setup_ns(lo, hi, a[r], b[r]) for r in rounds]
				slopes = [d / ((hi - lo) * n) for d in diffs]
				per_row[cell] = dict(median=statistics.median(slopes), slopes=slopes)
				windows[cell] = {
					"k": lo,
					"4k": hi,
					"setup_ns": statistics.median(setups),
					"delta_ns": statistics.median(diffs),
				}
	result = dict(
		rev=args.rev,
		versions=versions,
		rounds=args.rounds,
		target_ns=TARGET_NS,
		cooldown_s=COOLDOWN_S,
		cooldown_min_n=COOLDOWN_MIN_N,
		thresholds=THRESHOLDS,
		sizes=sizes,
		contenders=contenders,
		pass_counts={k: list(v) for k, v in counts.items()},
		windows=windows,
		c_scratch_bytes=scratch_bytes,
		per_row_ns=per_row,
		samples_ns=samples,
	)
	(out / "RESULT.json").write_text(json.dumps(result, indent="\t"))
	(out / "REPORT.md").write_text(render(result))
	print(out / "REPORT.md")


def render(r: dict) -> str:
	sel = {5: "about 5% selected", 50: "about 50% selected"}
	cooldown_s = r.get("cooldown_s", COOLDOWN_S)
	cooldown_min_n = r.get("cooldown_min_n", COOLDOWN_MIN_N)
	lines = [
		f"# SIMD crumble pipeline · rnx `{r['rev'][:8]}`",
		"",
		f"Host {r['versions']['host']}, CPU {r['versions']['cpu']}, every process pinned to that one CPU with library threads at 1. {r['versions']['rnx'].splitlines()[-1] if r['versions']['rnx'] else ''}. Python {r['versions']['python']}. {r['versions']['gcc']}.",
		"",
		f"Workload: over the rows with `s < T`, count them and sum `x*y + 0.5*x - y`, on hashed, non-periodic inputs. Values are **ns per input row**, the median over rounds of the slope between pass counts k and 4k in the same round, with k sized per cell until one measured window differs by at least max({r['target_ns'] / 1e9:g} s, setup) under the {MAX_RUN_NS / 1e9:g} s per-process cap. Every count and total equals scalar C's fused loop.",
		"",
		f"Every process at {cooldown_min_n:,} rows or more pauses {cooldown_s:g} s before launch, for every contender alike. On strix's i9-14900K, back-to-back processes that stream beyond L3 otherwise fall into a slower hardware-prefetcher state in some runs and not others (`results/simd-crumble-10m-variance-2026-12-06.md`). The pause is meant to give every contender the fast state; within this harness it narrowed some 10M spreads and widened others, so compare 10M cells with care, and not with the 10M cells of earlier crumbles.",
		"",
		"Strategies: `element` calls separate primitives one row at a time; `crumbN` runs a selection vector and three intermediates through the primitives N rows at a time; `column` runs them over the whole column; `fused` is one loop with no intermediates. The six C strategies of one build share its compiler settings; compare strategies within a build. These are complete-strategy timings and do not isolate branch or gather costs. numpy, pyarrow, pandas, polars and DuckDB filter before the arithmetic; numexpr is the masked-expression comparator, `sum(where(s < t, x*y + 0.5*x - y, 0.0))`, so its result parity does not show that rejected rows skip the arithmetic.",
		"",
		"| Contender | " + " | ".join(f"{n:,} rows, {sel[t]}" for t in r["thresholds"] for n in r["sizes"]) + " |",
		"|---|" + "---:|" * (len(r["thresholds"]) * len(r["sizes"])),
	]
	for c in r["contenders"]:
		cells = [r["per_row_ns"][f"{c}|{t}|{n}"]["median"] for t in r["thresholds"] for n in r["sizes"]]
		lines.append(f"| {c} | " + " | ".join(f"{v:.3g}" if v > 0 else "≤0" for v in cells) + " |")
	lines.append("| rnx Column (Polars adapter) | " + " | ".join("unavailable" for _ in r["thresholds"] for _ in r["sizes"]) + " |")
	lines += [
		"",
		"rnx Column (Polars adapter) is unavailable for this workload. The prepared column interface maps equal-length inputs to one row-preserving output. It cannot carry a selection into downstream arithmetic and reduction within the same crumb pipeline. An adapter that delegated the filter and the sum to Polars would be a separately labeled mixed execution path, not the crumbler running the workload.",
		"",
		"Routes of the rnx rows at this commit, from an instrumented native-entry witness outside the timed runs: `rnx fused` runs natively, every pass inside one enclosing native region that reads the three packed arrays (ADR 0404); `rnx native off fused` is the same source with native code disabled; `rnx element` compiles to the execution core, but its loops run interpreted because the native region refuses the scalar call to a user function in the loop body; the three crumb sources and the whole-column source (`rnx crumb128`, `rnx crumb1024`, `rnx crumb8192`, `rnx column`) fall back to the legacy engine, because the execution core's frontend refuses a packed array passed to a user function.",
		"",
		"C live scratch per strategy (selection vector of 4-byte row indices and three 8-byte intermediates per crumb): "
		+ ", ".join(f"{k.split('|')[0]} at {int(k.split('|')[1]):,} rows {v:,} bytes" for k, v in r["c_scratch_bytes"].items() if v),
		"",
	]
	return "\n".join(lines)


if __name__ == "__main__":
	main()
