#!/usr/bin/env python3
"""SIMD crumble: vector kernels across rnx, the Python data stack and C.

Kept apart from the source-to-completion matrix. Each contender is a fresh
process taking a kernel, a length and a pass count. The time per element is the
slope between two pass counts in the same round, so startup, imports and input
construction cancel. A separate one-pass run at 1M elements gives the time to
the first result, imports included. Every output must equal scalar C's.

--counts PREV/RESULT.json seeds pass counts from an earlier run on the same host for every
contender whose program is unchanged (same rnx revision, Python stack or gcc) and whose earlier
window was neither short nor long. One window under this run's settings confirms or resizes each
seed; the other cells are sized from scratch. Each settled cell is saved in COUNTS.json and each
timed process in SAMPLES.jsonl as it ends, so --resume continues an interrupted run in the same
directory without sizing or timing anything twice. RUN.json binds a resume to the same inputs,
byte for byte.
"""
import argparse
import hashlib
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
REFINE_STEPS = 6
MAX_STEP = 16
MAX_RUN_NS = 10e9
COOLDOWN_S = 2.0
COOLDOWN_MIN_N = 10_000_000
TIMEOUT_S = 900
FIRST_N = 1_000_000
PYTHON_STACK = {"numpy", "pyarrow", "pandas", "polars", "Python"}
C_CONTENDERS = {"C scalar", "C SIMD"}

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


def setup_ns(lo: int, hi: int, t_lo: int, t_hi: int) -> float:
	"""Linear-intercept startup and input-construction time from a lo/hi pair."""
	if hi <= lo:
		return 0.0
	return max(0.0, (hi * t_lo - lo * t_hi) / (hi - lo))


def window_goal_ns(setup: float) -> float:
	"""Minimum k-to-4k window difference: at least TARGET_NS and at least setup."""
	return max(TARGET_NS, setup)


def size_window(k: int, window, k_max: int | None = None) -> int:
	"""Grow k until one measured k-to-4k window differs by at least max(TARGET_NS, setup).

	A single pilot sample can be inflated by one slow process, which leaves a window of a few
	milliseconds that timer and startup noise then dominate; a large setup time (such as input
	construction at 10M elements) also amplifies startup jitter unless the measured difference is
	at least as large as setup. window(k) runs k and 4k passes once and returns
	(4k time - k time, 4k time, estimated setup). Cells whose cost stays near zero (a cached
	count) stop after REFINE_STEPS. A noisy or nonpositive difference can never grow the next 4k
	run past MAX_RUN_NS: when d < TARGET_NS / 4, the 4k run's whole time bounds its per-pass cost
	from above; once d is above that floor, the work term (4/3)*d scales with k while setup stays
	fixed, capped at 0.9 * MAX_RUN_NS. k never exceeds k_max, the most passes the scalar C
	reference can run at the same count within MAX_RUN_NS.
	"""
	if k_max is not None:
		k = min(k, k_max)
	for _ in range(REFINE_STEPS):
		d, total, setup = window(k)
		goal = window_goal_ns(setup)
		if d >= goal or total >= MAX_RUN_NS or (k_max is not None and k >= k_max):
			break
		if d > 0:
			step = max(1.15 if d >= goal / 2 else 2.0, 1.15 * goal / d)
		else:
			step = MAX_STEP
		if d >= TARGET_NS / 4:
			work_4k = max(4.0 * d / 3.0, 1.0)
			cap_step = (0.9 * MAX_RUN_NS - setup) / work_4k
		else:
			cap_step = MAX_RUN_NS / max(total, 1)
		step = min(MAX_STEP, step, cap_step)
		if step <= 1:
			break
		k = max(k + 1, round(k * step))
		if k_max is not None:
			k = min(k, k_max)
	return k


def window(timed, k: int) -> tuple[int, int, float]:
	"""Time k and 4k passes once each; return (4k - k, 4k time, estimated setup)."""
	lo, hi = timed(k), timed(4 * k)
	return hi - lo, hi, setup_ns(k, 4 * k, lo, hi)


def first_estimate(n: int, lo: int, hi: int, t_lo: int, t_hi: int) -> int:
	"""The first k from the pilot launches, capped so its 4k run stays within MAX_RUN_NS.

	Targets max(TARGET_NS, setup) with a small margin so one measured window usually settles the
	cell. A noisy pilot difference near zero would otherwise ask for an enormous k; the whole
	hi-pass time includes startup, so t_hi / hi bounds per-pass cost from above and the cap is
	safe.
	"""
	est = (t_hi - t_lo) / ((hi - lo) * n)
	goal = window_goal_ns(setup_ns(lo, hi, t_lo, t_hi))
	k = max(1, round(1.15 * goal / (3 * n * est))) if est > 0 else 4 * lo
	cap = max(1, int(MAX_RUN_NS * hi / (4 * max(t_hi, 1))))
	return min(k, cap)


def confirm_window(k: int, window, k_max: int | None = None) -> int:
	"""Check a seeded k with one window under this run's settings; resize it when it no longer fits.

	A window grown past MAX_RUN_NS (counts from a faster clock) shrinks in proportion first; a
	short one grows through size_window, never past k_max.
	"""
	if k_max is not None:
		k = min(k, k_max)
	for _ in range(REFINE_STEPS):
		d, total, setup = window(k)
		if total <= MAX_RUN_NS:
			break
		k = max(1, int(k * MAX_RUN_NS / (1.25 * total)))
	if total <= MAX_RUN_NS and (d >= window_goal_ns(setup) or (k_max is not None and k >= k_max)):
		return k
	return size_window(k, window, k_max)


def read_journal(path: Path) -> list:
	"""Rows of a JSON-lines journal, after cutting a torn last line left by an interruption.

	Only the unterminated tail can be torn: a line that ends in a newline was written whole, so a
	malformed one is corruption and stops the run. Cutting the tail before the next append keeps a
	retried sample from being glued onto it.
	"""
	if not path.exists():
		return []
	data = path.read_bytes()
	if data and not data.endswith(b"\n"):
		cut = data.rfind(b"\n") + 1
		with path.open("r+b") as f:
			f.truncate(cut)
		data = data[:cut]
	rows = []
	for number, line in enumerate(data.decode().splitlines(), 1):
		try:
			rows.append(json.loads(line))
		except json.JSONDecodeError as error:
			raise SystemExit(f"{path}:{number}: corrupt journal line: {error}") from None
	return rows


def reusable_counts(prev: dict, rev: str, versions: dict) -> dict:
	"""Pass counts from an earlier RESULT.json that still fit this run.

	Only the same host qualifies. A contender keeps its counts while its program is unchanged:
	rnx and rnx native off at the same revision, the Python stack at the same versions, C at the
	same gcc. Cells at COOLDOWN_MIN_N or above require matching cooldown settings. A cell whose
	earlier window was short (median 4k - k below max(TARGET_NS, median setup)) or long (any 4k
	run beyond MAX_RUN_NS) is sized again.
	"""
	old = prev.get("versions", {})
	if old.get("host") != versions["host"]:
		return {}
	same = {
		"rnx": prev.get("rev") == rev and old.get("rnx") == versions["rnx"],
		"python": old.get("python") == versions["python"],
		"gcc": old.get("gcc") == versions["gcc"],
	}
	same_cooldown = prev.get("cooldown_s") == COOLDOWN_S and prev.get("cooldown_min_n") == COOLDOWN_MIN_N
	samples = prev.get("samples_ns", {})
	kept = {}
	for cell, (lo, hi) in prev.get("pass_counts", {}).items():
		parts = cell.split("|")
		c, n = parts[0], int(parts[2])
		group = "rnx" if c.startswith("rnx") else "python" if c in PYTHON_STACK else "gcc" if c in C_CONTENDERS else None
		if group is None or not same[group]:
			continue
		if n >= COOLDOWN_MIN_N and not same_cooldown:
			continue
		a = {s["round"]: s["ns"] for s in samples.get(f"{cell}|k", [])}
		b = {s["round"]: s["ns"] for s in samples.get(f"{cell}|4k", [])}
		diffs = [b[r] - a[r] for r in a if r in b]
		setups = [setup_ns(lo, hi, a[r], b[r]) for r in a if r in b]
		if not diffs or statistics.median(diffs) < window_goal_ns(statistics.median(setups)) or max(b.values()) > MAX_RUN_NS:
			continue
		kept[cell] = (lo, hi)
	return kept


def parse(kernel: str, text: str):
	text = text.strip()
	return int(text) if kernel == "count" else float(text)


def digest(path: Path) -> str:
	return hashlib.sha256(path.read_bytes()).hexdigest()


def sysfs(path: str) -> str | None:
	"""One sysfs value, or None where the host has no such file."""
	try:
		return Path(path).read_text().strip()
	except OSError:
		return None


def bench_env(cache: Path) -> dict:
	return dict(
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


def build_c(out: Path) -> dict:
	bins = {}
	for name, flags in [
		("C scalar", ["-O2", "-fno-tree-vectorize", "-ffp-contract=off"]),
		("C SIMD", ["-O3", "-march=native", "-ffast-math"]),
	]:
		exe = out / name.replace(" ", "-").lower()
		subprocess.run(["gcc", *flags, "-o", str(exe), str(HERE / "vector.c")], check=True)
		bins[name] = exe
	return bins


def commander(out: Path, bins: dict, rnx: str, py: str):
	"""The command line of one contender process; Rune sources are written under out/rune."""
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

	return command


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
	ap.add_argument("--counts", type=Path, help="an earlier RESULT.json on this host; see the module note")
	ap.add_argument("--resume", action="store_true", help="continue an interrupted run in --out")
	args = ap.parse_args()
	kernels = args.kernels.split(",")
	sizes = [int(s) for s in args.sizes.split(",")]
	out = args.out.resolve()
	out.mkdir(parents=True, exist_ok=args.resume)
	(out / "rune").mkdir(exist_ok=args.resume)
	cache = out / "rnx-cache"
	cache.mkdir(exist_ok=args.resume)

	env = bench_env(cache)
	rnx = str(args.rnx.resolve())
	py = str(args.python)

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
		"no_turbo": sysfs("/sys/devices/system/cpu/intel_pstate/no_turbo"),
		"governor": sysfs(f"/sys/devices/system/cpu/cpu{args.cpu}/cpufreq/scaling_governor"),
	}
	# A resumed run must be the same run: the same programs byte for byte, matrix, seed and host
	# settings. The check comes before the C build, so a changed vector.c cannot slip in.
	inputs = {name: digest(path) for name, path in [
		("run.py", HERE / "run.py"),
		("contender.py", HERE / "contender.py"),
		("vector.c", HERE / "vector.c"),
		("rnx", Path(rnx)),
		("python", Path(py).resolve()),
	]}
	meta = dict(
		rev=args.rev,
		rnx=rnx,
		inputs=inputs,
		versions=versions,
		kernels=kernels,
		sizes=sizes,
		contenders=contenders,
		rounds=args.rounds,
		seed=args.seed,
		cooldown_s=COOLDOWN_S,
		cooldown_min_n=COOLDOWN_MIN_N,
	)
	meta_path = out / "RUN.json"
	if args.resume and meta_path.exists():
		if json.loads(meta_path.read_text()) != meta:
			raise SystemExit(f"{meta_path} describes a different run; refusing to resume")
	else:
		meta_path.write_text(json.dumps(meta, indent="\t"))
	bins = build_c(out)
	command = commander(out, bins, rnx, py)
	expected: dict = {}

	def run(c: str, kernel: str, n: int, passes: int) -> int:
		with tempfile.TemporaryDirectory(dir=out) as scratch:
			cmd = command(c, kernel, n, passes)
			if n >= COOLDOWN_MIN_N and COOLDOWN_S > 0:
				time.sleep(COOLDOWN_S)
			start = time.perf_counter_ns()
			res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=dict(env, TMPDIR=scratch), timeout=TIMEOUT_S)
			ns = time.perf_counter_ns() - start
		if res.returncode != 0:
			raise RuntimeError((c, kernel, n, passes, res.returncode, res.stderr[-2000:]))
		key = (kernel, n, passes)
		if key not in expected:
			ref = subprocess.run(command("C scalar", kernel, n, passes), capture_output=True, text=True, check=True, timeout=TIMEOUT_S)
			expected[key] = parse(kernel, ref.stdout)
		val = parse(kernel, res.stdout)
		if val != expected[key]:
			raise ValueError(f"{c} {key}: {val!r} != C scalar {expected[key]!r}")
		return ns

	# Untimed full-output parity for the array-writing kernels against scalar C.
	parity: dict = {}
	for kernel in [k for k in kernels if k in FULL_OUTPUT]:
		for n in PARITY_SIZES:
			ref = subprocess.run(command("C scalar", kernel, n, PARITY_PASSES, True), capture_output=True, text=True, check=True, timeout=TIMEOUT_S)
			want = [float(v) for v in ref.stdout.split()]
			if len(want) != n:
				raise ValueError(f"C scalar {kernel} {n}: {len(want)} lanes")
			for c in contenders:
				res = subprocess.run(command(c, kernel, n, PARITY_PASSES, True), stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=TIMEOUT_S)
				if res.returncode != 0:
					raise RuntimeError((c, kernel, n, "full", res.returncode, res.stderr[-2000:]))
				got = [float(v) for v in res.stdout.split()]
				if got != want:
					bad = next((j for j, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
					raise ValueError(f"{c} {kernel} {n} full output differs from C scalar at lane {bad}")
				parity[f"{c}|{kernel}|{n}"] = "equal"
				print(f"parity {c} {kernel} {n}: {n} lanes equal", flush=True)

	# Pass counts: cells this run already settled, then seeds from an earlier run, then sizing.
	# A seed is only a head start: one window under this run's settings confirms or resizes it.
	counts_path = out / "COUNTS.json"
	counts: dict = {}
	seeds: dict = {}
	if args.resume and counts_path.exists():
		saved = json.loads(counts_path.read_text())
		counts = {k: tuple(v) for k, v in saved["counts"].items()}
		seeds = {k: tuple(v) for k, v in saved["seeds"].items()}
	elif args.counts:
		matrix = {f"{c}|{kernel}|{n}" for kernel in kernels for n in sizes for c in contenders}
		seeds = {cell: v for cell, v in reusable_counts(json.loads(args.counts.read_text()), args.rev, versions).items() if cell in matrix}

	def save_counts() -> None:
		tmp = counts_path.with_suffix(".tmp")
		tmp.write_text(json.dumps(dict(counts={k: list(v) for k, v in counts.items()}, seeds={k: list(v) for k, v in seeds.items()}), indent="\t"))
		tmp.replace(counts_path)

	save_counts()
	print(f"pass counts: {len(counts)} settled, {len(seeds)} seeds", flush=True)
	# Every output is checked against scalar C at the same pass count, so a contender whose
	# passes cost almost nothing (a cached count) must not grow k past what that reference can
	# run within MAX_RUN_NS. Scalar C is settled first; its 4k run bounds its per-pass cost.
	ref_caps: dict = {}

	def reference_cap(kernel: str, n: int) -> int:
		if (kernel, n) not in ref_caps:
			own = counts.get(f"C scalar|{kernel}|{n}")
			hi = own[1] if own else 4 * max(1, PILOT // n)
			t = run("C scalar", kernel, n, hi)
			ref_caps[(kernel, n)] = max(1, int(MAX_RUN_NS * hi / (4 * max(t, 1))))
		return ref_caps[(kernel, n)]

	for kernel in kernels:
		for n in sizes:
			for c in sorted(contenders, key=lambda c: c != "C scalar"):
				cell = f"{c}|{kernel}|{n}"
				if cell in counts:
					continue
				timed = lambda k: window(lambda p: run(c, kernel, n, p), k)  # noqa: E731
				k_max = None if c == "C scalar" else reference_cap(kernel, n)
				if cell in seeds:
					k = confirm_window(seeds[cell][0], timed, k_max)
					how = f"seed {seeds[cell][0]}"
				else:
					lo, hi = pilot_counts(n)
					t_lo, t_hi = run(c, kernel, n, lo), run(c, kernel, n, hi)
					first = first_estimate(n, lo, hi, t_lo, t_hi)
					k = size_window(first, timed, k_max)
					how = f"first k {first}"
				if k_max is not None and k >= k_max:
					how += f", held at the scalar C reference cap {k_max}"
				counts[cell] = (k, 4 * k)
				save_counts()
				print(f"pilot {c} {kernel} {n}: {how} -> passes {k},{4 * k}", flush=True)

	cells = []
	for kernel in kernels:
		for n in sizes:
			for c in contenders:
				lo, hi = counts[f"{c}|{kernel}|{n}"]
				cells += [(c, kernel, n, lo, "k"), (c, kernel, n, hi, "4k")]
				if n == FIRST_N:
					cells.append((c, kernel, n, 1, "first"))

	# Every timed process is appended as it ends. The round orders come from the seed alone,
	# so a resumed run replays the same orders and skips what is already recorded.
	samples_path = out / "SAMPLES.jsonl"
	samples: dict = {}
	done: set = set()
	planned = {f"{c}|{kernel}|{n}|{purpose}": passes for c, kernel, n, passes, purpose in cells}
	for row in read_journal(samples_path) if args.resume else []:
		key = (row["cell"], row["round"])
		if key in done:
			raise SystemExit(f"{samples_path}: {key} recorded twice")
		if planned.get(row["cell"]) != row["passes"] or not 0 <= row["round"] < args.rounds:
			raise SystemExit(f"{samples_path}: {key} does not match this run's pass counts or rounds")
		samples.setdefault(row["cell"], []).append(dict(round=row["round"], passes=row["passes"], ns=row["ns"]))
		done.add(key)
	rng = random.Random(args.seed)
	with samples_path.open("a") as log:
		for rnd in range(args.rounds):
			order = cells[:]
			rng.shuffle(order)
			for i, (c, kernel, n, passes, purpose) in enumerate(order):
				cell = f"{c}|{kernel}|{n}|{purpose}"
				if (cell, rnd) in done:
					continue
				ns = run(c, kernel, n, passes)
				samples.setdefault(cell, []).append(dict(round=rnd, passes=passes, ns=ns))
				log.write(json.dumps(dict(cell=cell, round=rnd, passes=passes, ns=ns)) + "\n")
				log.flush()
				print(f"round {rnd + 1}/{args.rounds} {i + 1}/{len(order)} {c} {kernel} {n} {passes} {ns / 1e6:.1f} ms", flush=True)

	per_element: dict = {}
	windows: dict = {}
	first: dict = {}
	for c in contenders:
		for kernel in kernels:
			for n in sizes:
				cell = f"{c}|{kernel}|{n}"
				lo, hi = counts[cell]
				a = {s["round"]: s["ns"] for s in samples[f"{cell}|k"]}
				b = {s["round"]: s["ns"] for s in samples[f"{cell}|4k"]}
				rounds = sorted(a)
				diffs = [b[r] - a[r] for r in rounds]
				setups = [setup_ns(lo, hi, a[r], b[r]) for r in rounds]
				slopes = [d / ((hi - lo) * n) for d in diffs]
				per_element[cell] = dict(median=statistics.median(slopes), slopes=slopes)
				windows[cell] = {
					"k": lo,
					"4k": hi,
					"setup_ns": statistics.median(setups),
					"delta_ns": statistics.median(diffs),
				}
				if n == FIRST_N:
					first[f"{c}|{kernel}"] = statistics.median(s["ns"] for s in samples[f"{cell}|first"]) / 1e6
	result = dict(
		rev=args.rev,
		versions=versions,
		rounds=args.rounds,
		target_ns=TARGET_NS,
		cooldown_s=COOLDOWN_S,
		cooldown_min_n=COOLDOWN_MIN_N,
		pass_counts={k: list(v) for k, v in counts.items()},
		windows=windows,
		count_seeds={k: list(v) for k, v in seeds.items()},
		inputs=inputs,
		kernels=kernels,
		sizes=sizes,
		contenders=contenders,
		per_element_ns=per_element,
		first_result_ms=first,
		full_output_parity=parity,
		samples_ns=samples,
	)
	(out / "RESULT.json").write_text(json.dumps(result, indent="\t"))
	(out / "REPORT.md").write_text(render(result))
	print(out / "REPORT.md")


def render(r: dict) -> str:
	ks, cs = r["kernels"], r["contenders"]
	cooldown_s = r.get("cooldown_s", COOLDOWN_S)
	cooldown_min_n = r.get("cooldown_min_n", COOLDOWN_MIN_N)
	lines = [
		f"# SIMD crumble · rnx `{r['rev'][:8]}`",
		"",
		f"Host {r['versions']['host']}, CPU {r['versions']['cpu']}, every process pinned to that one CPU with library threads at 1. {r['versions']['rnx'].splitlines()[-1] if r['versions']['rnx'] else ''}. Python {r['versions']['python']}. {r['versions']['gcc']}.",
		"",
		f"Values are **ns per element**, the median over rounds of the slope between two pass counts k and 4k in the same round, with k sized per cell by a pilot and refined until one measured window differs by at least max({r['target_ns'] / 1e9:g} s, setup) under the {MAX_RUN_NS / 1e9:g} s per-process cap (startup, imports and input construction cancel; at small sizes the per-call cost of a library stays in). Lower is faster. Every timed count, total or checksum equals scalar C's at the same pass count.",
		"",
		f"Every process at {cooldown_min_n:,} elements or more pauses {cooldown_s:g} s before launch, for every contender alike. On strix's i9-14900K, back-to-back processes that stream beyond L3 otherwise fall into a slower hardware-prefetcher state in some runs and not others (`results/simd-crumble-10m-variance-2026-12-06.md`). The pause is meant to give every contender the fast state; within this harness it narrowed some 10M spreads and widened others, so compare 10M cells with care, and not with the 10M cells of earlier crumbles.",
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
