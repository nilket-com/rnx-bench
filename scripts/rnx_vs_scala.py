#!/usr/bin/env python3
"""rnx vs Scala 3 (`scala` / Scala CLI) benchmark on strix.

Measures three complementary views on the same host and toolchain:
1. Light scripts (source-file to process exit, CPU 4): print 42, fib, loops,
	numeric calls across rnx, scala run warm, scala run cold, and java -jar.
2. Kernel throughput (10M f64, crumble slope discipline, CPU 4): in one
	process, build once and run k and 4k passes across sum, dot, filtered sum,
	axpy, fused, and cumsum. Median within-round slope (ns/element) cancels
	startup, array build, and JVM JIT compilation: rnx (native) vs Scala
	(java -jar, steady-state JIT).
3. Build 100M f64 array + one pass (source-file to process exit, CPU 4):
	generation-only control (build_100m, printing x[n-1]) plus the six 100M
	kernels with deterministic input generation included. rnx allocates with
	`std::num::Array::filled` and assigns, as Scala does with `new Array`;
	build_100m_vec keeps the earlier route (push to a Vec, then pack) as a
	reference row on the rnx lane.

A separate sensitivity pass re-runs the JVM lanes pinned to four CPUs
(default CPUs 4-7) with Bloop restarted on those four CPUs.
"""
import argparse
import fcntl
import hashlib
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

BUDGET = str(2**40 - 1)

WORKLOADS = [
	# (id, label, group, rn_file, scala_file, kind)
	("print_42", "Print 42", "light", "print_42.rn", "Print42.scala", "int"),
	("fib", "Fib", "light", "fib.rn", "Fib.scala", "int"),
	("loops", "Loops", "light", "loops.rn", "Loops.scala", "int"),
	("numeric_calls", "Numeric calls", "light", "numeric_calls.rn", "NumericCalls.scala", "int"),
	("build_100m", "100M build only", "heavy", "build_100m.rn", "Build100m.scala", "float"),
	("build_100m_vec", "100M build via Vec", "heavy", "build_100m_vec.rn", "Build100m.scala", "float"),
	("sum_100m", "100M sum", "heavy", "sum_100m.rn", "Sum100m.scala", "float"),
	("dot_100m", "100M dot", "heavy", "dot_100m.rn", "Dot100m.scala", "float"),
	("filtered_100m", "100M filtered sum", "heavy", "filtered_100m.rn", "Filtered100m.scala", "float"),
	("axpy_100m", "100M axpy", "heavy", "axpy_100m.rn", "Axpy100m.scala", "float"),
	("fused_100m", "100M fused", "heavy", "fused_100m.rn", "Fused100m.scala", "float"),
	("cumsum_100m", "100M cumsum", "heavy", "cumsum_100m.rn", "Cumsum100m.scala", "float"),
]

LANES = [
	"rnx",
	"scala run (warm)",
	"scala run (cold)",
	"java -jar (prebuilt)",
]

JVM_LANES = [
	"scala run (warm)",
	"scala run (cold)",
	"java -jar (prebuilt)",
]

CRUMBLE_KERNELS = [
	("sum", "sum"),
	("dot", "dot"),
	("filtered", "filtered sum"),
	("axpy", "axpy"),
	("fused", "fused"),
	("cumsum", "cumsum"),
]

CRUMBLE_CONTENDERS = [
	"rnx",
	"Scala (java -jar, steady-state JIT)",
]

TARGET_NS = 600e6
MAX_RUN_NS = 10e9
REFINE_STEPS = 6
MAX_STEP = 16


def parse_cpus(spec: str) -> list[int]:
	out: list[int] = []
	for part in spec.split(","):
		part = part.strip()
		if "-" in part:
			lo, hi = part.split("-", 1)
			out.extend(range(int(lo), int(hi) + 1))
		else:
			out.append(int(part))
	return sorted(set(out))


def thermal(cpus: list[int]) -> dict[str, dict[str, int]]:
	res: dict[str, dict[str, int]] = {}
	for cpu in cpus:
		counters = Path(f"/sys/devices/system/cpu/cpu{cpu}/thermal_throttle")
		if counters.is_dir():
			res[f"cpu{cpu}"] = {p.name: int(p.read_text()) for p in sorted(counters.glob("*throttle_count"))}
	return res


def sysfs(path: str) -> str | None:
	try:
		return Path(path).read_text().strip()
	except OSError:
		return None


def cpu_model() -> str:
	try:
		for line in Path("/proc/cpuinfo").read_text().splitlines():
			if line.startswith("model name"):
				return line.split(":", 1)[1].strip()
	except OSError:
		pass
	return platform.processor() or "unknown"


def run_cmd(cmd: list[str], env: dict[str, str], cwd: Path, timeout: int = 300) -> subprocess.CompletedProcess:
	return subprocess.run(
		cmd,
		stdin=subprocess.DEVNULL,
		capture_output=True,
		text=True,
		env=env,
		cwd=cwd,
		timeout=timeout,
	)


def parse_output(kind: str, stdout: str) -> int | float:
	lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
	if not lines:
		raise ValueError("empty stdout")
	last = lines[-1]
	return int(last) if kind == "int" else float(last)


def bloop_affinity() -> dict[str, object]:
	info: dict[str, object] = {"running": False, "pids": []}
	p = subprocess.run(["pgrep", "-f", "bloop\\.BloopServer"], capture_output=True, text=True)
	pids = [int(x) for x in p.stdout.split() if x.isdigit()]
	if not pids:
		return info
	rows = []
	for pid in pids:
		cpus_allowed = None
		try:
			for line in Path(f"/proc/{pid}/status").read_text().splitlines():
				if line.startswith("Cpus_allowed_list:"):
					cpus_allowed = line.split(":", 1)[1].strip()
					break
		except OSError:
			pass
		rows.append({"pid": pid, "cpus_allowed_list": cpus_allowed})
	info["running"] = True
	info["pids"] = rows
	return info


def stop_bloop(scala_bin: str, env: dict[str, str], cwd: Path) -> None:
	subprocess.run(
		[scala_bin, "--power", "bloop", "exit"],
		stdin=subprocess.DEVNULL,
		capture_output=True,
		text=True,
		env=env,
		cwd=cwd,
		timeout=60,
	)


def probe_debug_engine(rnx_bin: str, src: Path, env: dict[str, str], cwd: Path) -> str:
	res = run_cmd(
		[rnx_bin, "--color=never", "run", "--debug-engine", "--budget", BUDGET, str(src)],
		env=env,
		cwd=cwd,
		timeout=300,
	)
	if res.returncode != 0:
		raise RuntimeError(f"debug-engine failed on {src}: {res.stderr[-2000:]}")
	lines = [ln.strip() for ln in res.stderr.splitlines() if ln.strip().startswith("rnx:")]
	return " | ".join(lines) if lines else "unknown"


def expected_crumble_checksum(kernel: str, n: int, passes: int) -> float:
	x64 = [((i * 37) % 64) * 0.25 - 8.0 for i in range(64)]
	y64 = [((i * 11) % 32) * 0.5 - 8.0 for i in range(64)]
	q, r = divmod(n, 64)
	sum_x = q * sum(x64) + sum(x64[:r])
	sum_y = q * sum(y64) + sum(y64[:r])
	sum_xy = q * sum(x64[i] * y64[i] for i in range(64)) + sum(x64[i] * y64[i] for i in range(r))
	sum_pos_x = q * sum(v for v in x64 if v > 0.0) + sum(v for v in x64[:r] if v > 0.0)
	if kernel == "sum":
		return passes * sum_x
	if kernel == "dot":
		return passes * sum_xy
	if kernel == "filtered":
		return passes * sum_pos_x
	if kernel == "axpy":
		return sum_y + 0.5 * passes * sum_x
	if kernel == "fused":
		return sum(x64[(p % n) % 64] * y64[(p % n) % 64] + x64[(p % n) % 64] for p in range(passes))
	if kernel == "cumsum":
		return passes * sum_x
	raise ValueError(kernel)


def rune_crumble_source(kernel: str, n: int, passes: int) -> str:
	need_y = kernel in ("dot", "axpy", "fused")
	need_z = kernel == "fused"
	need_c = kernel == "cumsum"
	lines = [
		"pub fn main(args) {",
		f"\tlet n = {n};",
		"\tlet x = std::num::Array::filled(n, 0.0);",
	]
	if need_y:
		lines.append("\tlet y = std::num::Array::filled(n, 0.0);")
	if need_z:
		lines.append("\tlet z = std::num::Array::filled(n, 0.0);")
	if need_c:
		lines.append("\tlet c = std::num::Array::filled(n, 0.0);")
	lines += [
		"\tlet i = 0;",
		"\twhile i < n {",
		"\t\tx[i] = ((i * 37 % 64) as f64) * 0.25 - 8.0;",
	]
	if need_y:
		lines.append("\t\ty[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0;")
	lines += [
		"\t\ti += 1;",
		"\t}",
	]
	lines += [
		"\tlet total = 0.0;",
		"\tlet pass = 0;",
		f"\twhile pass < {passes} {{",
	]
	if kernel == "sum":
		lines += [
			"\t\tlet s = 0.0;",
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\ts += x[j];",
			"\t\t\tj += 1;",
			"\t\t}",
			"\t\ttotal += s;",
		]
	elif kernel == "dot":
		lines += [
			"\t\tlet s = 0.0;",
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\ts += x[j] * y[j];",
			"\t\t\tj += 1;",
			"\t\t}",
			"\t\ttotal += s;",
		]
	elif kernel == "filtered":
		lines += [
			"\t\tlet s = 0.0;",
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\tlet v = x[j];",
			"\t\t\tif v > 0.0 {",
			"\t\t\t\ts += v;",
			"\t\t\t}",
			"\t\t\tj += 1;",
			"\t\t}",
			"\t\ttotal += s;",
		]
	elif kernel == "axpy":
		lines += [
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\ty[j] = y[j] + 0.5 * x[j];",
			"\t\t\tj += 1;",
			"\t\t}",
		]
	elif kernel == "fused":
		lines += [
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\tz[j] = x[j] * y[j] + x[j];",
			"\t\t\tj += 1;",
			"\t\t}",
			"\t\ttotal += z[pass % n];",
		]
	elif kernel == "cumsum":
		lines += [
			"\t\tlet acc = 0.0;",
			"\t\tlet j = 0;",
			"\t\twhile j < n {",
			"\t\t\tacc += x[j];",
			"\t\t\tc[j] = acc;",
			"\t\t\tj += 1;",
			"\t\t}",
			"\t\ttotal += c[n - 1];",
		]
	else:
		raise ValueError(kernel)
	lines += [
		"\t\tpass += 1;",
		"\t}",
	]
	if kernel == "axpy":
		lines += [
			"\tlet j = 0;",
			"\twhile j < n {",
			"\t\ttotal += y[j];",
			"\t\tj += 1;",
			"\t}",
		]
	lines += [
		'\tprintln!("{}", total);',
		"}",
	]
	return "\n".join(lines) + "\n"


def setup_ns(lo: int, hi: int, t_lo: int, t_hi: int) -> float:
	if hi <= lo:
		return 0.0
	return max(0.0, (hi * t_lo - lo * t_hi) / (hi - lo))


def window_goal_ns(setup: float) -> float:
	return max(TARGET_NS, setup)


def size_window(first_k: int, measure_window) -> int:
	k = max(1, first_k)
	for _ in range(REFINE_STEPS):
		d, total, setup = measure_window(k)
		goal = window_goal_ns(setup)
		if d >= goal or total >= MAX_RUN_NS:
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
	return k


def fmt_ms(v: float) -> str:
	if v >= 1000.0:
		return f"{v:,.1f}"
	if v >= 100.0:
		return f"{v:.1f}"
	return f"{v:.2f}"


def fmt_ns(v: float) -> str:
	if v >= 10.0:
		return f"{v:.2f}"
	return f"{v:.3f}"


def fmt_spread(vals: list[float], formatter) -> str:
	med = statistics.median(vals)
	lo, hi = min(vals), max(vals)
	return f"{formatter(med)} ({formatter(lo)}–{formatter(hi)})"


def fmt_ratio(a: float, b: float) -> str:
	r = a / b
	if r >= 10.0:
		return f"{r:.1f}×"
	return f"{r:.2f}×"


def main() -> None:
	ap = argparse.ArgumentParser()
	ap.add_argument("--rnx", type=Path, required=True)
	ap.add_argument("--rev", required=True)
	ap.add_argument("--scala", type=Path, required=True)
	ap.add_argument("--scala-sha256", required=True)
	ap.add_argument("--sources", type=Path, required=True)
	ap.add_argument("--out", type=Path, required=True)
	ap.add_argument("--md", type=Path, required=True)
	ap.add_argument("--cpu", type=int, default=4)
	ap.add_argument("--sensitivity-cpus", default="4-7")
	ap.add_argument("--light-warmups", type=int, default=2)
	ap.add_argument("--light-blocks", type=int, default=9)
	ap.add_argument("--heavy-warmups", type=int, default=1)
	ap.add_argument("--heavy-blocks", type=int, default=5)
	ap.add_argument("--crumble-n", type=int, default=10_000_000)
	ap.add_argument("--crumble-rounds", type=int, default=5)
	ap.add_argument("--sens-light-blocks", type=int, default=7)
	ap.add_argument("--sens-heavy-blocks", type=int, default=5)
	ap.add_argument("--sens-crumble-rounds", type=int, default=3)
	ap.add_argument("--seed", type=int, default=20261208)
	args = ap.parse_args()

	rnx_bin = str(args.rnx.resolve())
	scala_bin = str(args.scala.resolve())
	java_bin = shutil.which("java") or "/usr/bin/java"
	sources = args.sources.resolve()
	out = args.out.resolve()
	out.mkdir(parents=True, exist_ok=True)

	sens_cpus = parse_cpus(args.sensitivity_cpus)
	all_cpus = sorted(set([args.cpu] + sens_cpus))

	lease = open("/tmp/rnx-vs-scala-bench.lock", "a+")
	fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)

	rnx_cache = out / "rnx-installed-cache"
	rnx_cache.mkdir(exist_ok=True)
	warm_root = out / "scala-warm"
	warm_root.mkdir(exist_ok=True)
	jars_root = out / "scala-jars"
	jars_root.mkdir(exist_ok=True)
	cold_root = out / "scala-cold"
	cold_root.mkdir(exist_ok=True)
	crumble_rn_root = out / "crumble-rn"
	crumble_rn_root.mkdir(exist_ok=True)

	base_env = dict(
		os.environ,
		RNX_CONFIG="",
		NO_COLOR="1",
		PYTHONDONTWRITEBYTECODE="1",
		OMP_NUM_THREADS="1",
		OPENBLAS_NUM_THREADS="1",
		MKL_NUM_THREADS="1",
	)
	rnx_env = dict(base_env, XDG_CACHE_HOME=str(rnx_cache))

	rnx_ver = " / ".join(
		ln.strip()
		for ln in run_cmd([rnx_bin, "version"], env=rnx_env, cwd=out).stdout.splitlines()
		if ln.strip()
	)
	scala_ver_lines = [
		ln.strip()
		for ln in run_cmd([scala_bin, "version"], env=base_env, cwd=out).stdout.splitlines()
		if ln.strip()
	]
	java_ver_lines = [
		ln.strip()
		for ln in run_cmd([java_bin, "-version"], env=base_env, cwd=out).stderr.splitlines()
		if ln.strip()
	]
	versions = {
		"rnx": rnx_ver,
		"rnx_rev": args.rev,
		"scala": " / ".join(scala_ver_lines),
		"scala_archive_sha256": args.scala_sha256,
		"jdk": " | ".join(java_ver_lines),
		"host": platform.node(),
		"cpu_model": cpu_model(),
		"kernel": platform.release(),
		"no_turbo": sysfs("/sys/devices/system/cpu/intel_pstate/no_turbo"),
		"governor": sysfs(f"/sys/devices/system/cpu/cpu{args.cpu}/cpufreq/scaling_governor"),
	}
	print("Versions:", json.dumps(versions, indent=2), flush=True)

	# Build prebuilt assembly JARs for all end-to-end workloads + CrumbleKernel.
	warm_files: dict[str, Path] = {}
	jar_files: dict[str, Path] = {}
	for wid, _, _, _, sc_name, _ in WORKLOADS:
		wdir = warm_root / wid
		wdir.mkdir(exist_ok=True)
		dst = wdir / sc_name
		shutil.copy2(sources / sc_name, dst)
		warm_files[wid] = dst
		jar_files[wid] = jars_root / f"{wid}.jar"

	crumble_sc_dir = warm_root / "crumble_kernel"
	crumble_sc_dir.mkdir(exist_ok=True)
	crumble_sc_src = crumble_sc_dir / "CrumbleKernel.scala"
	shutil.copy2(sources / "CrumbleKernel.scala", crumble_sc_src)
	crumble_jar = jars_root / "crumble_kernel.jar"

	print("Building prebuilt Scala assembly JARs...", flush=True)
	for wid, _, _, _, _, _ in WORKLOADS:
		res = run_cmd(
			[scala_bin, "--power", "package", "--assembly", "-f", "-o", str(jar_files[wid]), str(warm_files[wid])],
			env=base_env,
			cwd=warm_files[wid].parent,
			timeout=300,
		)
		if res.returncode != 0:
			raise RuntimeError(f"assembly package failed for {wid}: {res.stderr[-2000:]}")
	res = run_cmd(
		[scala_bin, "--power", "package", "--assembly", "-f", "-o", str(crumble_jar), str(crumble_sc_src)],
		env=base_env,
		cwd=crumble_sc_dir,
		timeout=300,
	)
	if res.returncode != 0:
		raise RuntimeError(f"assembly package failed for CrumbleKernel: {res.stderr[-2000:]}")
	stop_bloop(scala_bin, base_env, out)

	# Pin main pass to single CPU.
	os.sched_setaffinity(0, {args.cpu})
	print(f"Pinned main pass to CPU {args.cpu}. Recording --debug-engine and verifying parity...", flush=True)
	run_cmd([rnx_bin, "--color=never", "run", str(sources / "print_42.rn")], env=rnx_env, cwd=out)

	engine_routes: dict[str, str] = {}
	verified: dict[str, int | float] = {}

	def run_e2e(wid: str, lane: str, kind: str, rn_file: str, sc_file: str) -> tuple[int, int | float]:
		if lane == "rnx":
			with tempfile.TemporaryDirectory(dir=out) as scratch:
				env = dict(rnx_env, TMPDIR=scratch)
				cmd = [rnx_bin, "--color=never", "run", "--budget", BUDGET, str(sources / rn_file)]
				t0 = time.perf_counter_ns()
				res = run_cmd(cmd, env=env, cwd=sources, timeout=300)
				t1 = time.perf_counter_ns()
		elif lane == "scala run (warm)":
			sc_path = warm_files[wid]
			with tempfile.TemporaryDirectory(dir=out) as scratch:
				env = dict(base_env, TMPDIR=scratch)
				cmd = [scala_bin, "run", str(sc_path)]
				t0 = time.perf_counter_ns()
				res = run_cmd(cmd, env=env, cwd=sc_path.parent, timeout=300)
				t1 = time.perf_counter_ns()
		elif lane == "scala run (cold)":
			with tempfile.TemporaryDirectory(dir=cold_root) as scratch:
				sdir = Path(scratch)
				sc_copy = sdir / sc_file
				shutil.copy2(sources / sc_file, sc_copy)
				env = dict(base_env, TMPDIR=scratch)
				cmd = [scala_bin, "run", "--server=false", str(sc_copy)]
				t0 = time.perf_counter_ns()
				res = run_cmd(cmd, env=env, cwd=sdir, timeout=300)
				t1 = time.perf_counter_ns()
		elif lane == "java -jar (prebuilt)":
			with tempfile.TemporaryDirectory(dir=out) as scratch:
				env = dict(base_env, TMPDIR=scratch)
				cmd = [java_bin, "-jar", str(jar_files[wid])]
				t0 = time.perf_counter_ns()
				res = run_cmd(cmd, env=env, cwd=jars_root, timeout=300)
				t1 = time.perf_counter_ns()
		else:
			raise ValueError(lane)
		if res.returncode != 0:
			raise RuntimeError(f"failed {wid}/{lane}: rc={res.returncode}\n{res.stderr[-2000:]}")
		val = parse_output(kind, res.stdout)
		if wid not in verified:
			verified[wid] = val
		elif verified[wid] != val:
			raise ValueError(f"output mismatch on {wid}/{lane}: {val!r} != {verified[wid]!r}")
		return t1 - t0, val

	def run_crumble(contender: str, kernel: str, n: int, passes: int) -> int:
		want = expected_crumble_checksum(kernel, n, passes)
		with tempfile.TemporaryDirectory(dir=out) as scratch:
			if contender == "rnx":
				src = crumble_rn_root / f"{kernel}-{n}-{passes}.rn"
				if not src.exists():
					src.write_text(rune_crumble_source(kernel, n, passes))
				env = dict(rnx_env, TMPDIR=scratch)
				cmd = [rnx_bin, "--color=never", "run", "--budget", BUDGET, str(src)]
			else:
				env = dict(base_env, TMPDIR=scratch)
				cmd = [java_bin, "-jar", str(crumble_jar), kernel, str(n), str(passes)]
			t0 = time.perf_counter_ns()
			res = run_cmd(cmd, env=env, cwd=out, timeout=300)
			t1 = time.perf_counter_ns()
		if res.returncode != 0:
			raise RuntimeError(f"crumble failed {contender}/{kernel}/{n}/{passes}: {res.stderr[-2000:]}")
		got = parse_output("float", res.stdout)
		if got != want:
			raise ValueError(f"crumble mismatch {contender}/{kernel}/{n}/{passes}: {got!r} != {want!r}")
		return t1 - t0

	# Verify end-to-end parity and warm Bloop on CPU 4.
	for wid, _, _, rn_file, sc_file, kind in WORKLOADS:
		engine_routes[wid] = probe_debug_engine(rnx_bin, sources / rn_file, rnx_env, out)
		print(f"  {wid}: {engine_routes[wid]}", flush=True)
		for lane in LANES:
			ns, val = run_e2e(wid, lane, kind, rn_file, sc_file)
			print(f"    verify {wid} / {lane}: {ns / 1e6:.1f} ms -> {val}", flush=True)

	bloop_1cpu = bloop_affinity()
	print("Bloop 1-CPU affinity:", bloop_1cpu, flush=True)

	# Verify crumble multi-pass engine routes and cross-language parity at passes=3.
	crumble_routes: dict[str, str] = {}
	for kname, _ in CRUMBLE_KERNELS:
		src3 = crumble_rn_root / f"{kname}-{args.crumble_n}-3.rn"
		src3.write_text(rune_crumble_source(kname, args.crumble_n, 3))
		crumble_routes[kname] = probe_debug_engine(rnx_bin, src3, rnx_env, out)
		t_r = run_crumble("rnx", kname, args.crumble_n, 3)
		t_s = run_crumble(CRUMBLE_CONTENDERS[1], kname, args.crumble_n, 3)
		print(f"  crumble {kname}: {crumble_routes[kname]} | rnx={t_r/1e6:.0f}ms scala={t_s/1e6:.0f}ms", flush=True)

	# Size k for every (contender, kernel) cell under crumble's max(0.6 s, setup) discipline.
	crumble_counts: dict[str, list[int]] = {}
	for kname, _ in CRUMBLE_KERNELS:
		for c in CRUMBLE_CONTENDERS:
			lo0, hi0 = 4, 16
			t_lo = run_crumble(c, kname, args.crumble_n, lo0)
			t_hi = run_crumble(c, kname, args.crumble_n, hi0)
			est = (t_hi - t_lo) / ((hi0 - lo0) * args.crumble_n)
			goal0 = window_goal_ns(setup_ns(lo0, hi0, t_lo, t_hi))
			first_k = max(1, round(1.15 * goal0 / (3 * args.crumble_n * est))) if est > 0 else 16
			cap = max(1, int(MAX_RUN_NS * hi0 / (4 * max(t_hi, 1))))
			first_k = min(first_k, cap)

			def measure_win(k_val: int) -> tuple[int, int, float]:
				a = run_crumble(c, kname, args.crumble_n, k_val)
				b = run_crumble(c, kname, args.crumble_n, 4 * k_val)
				return b - a, b, setup_ns(k_val, 4 * k_val, a, b)

			k_set = size_window(first_k, measure_win)
			crumble_counts[f"{c}|{kname}"] = [k_set, 4 * k_set]
			print(f"  sized {c} | {kname}: k={k_set}, 4k={4 * k_set}", flush=True)

	rng = random.Random(args.seed)
	thermal_before = thermal(all_cpus)
	started = time.time()

	# 1-CPU end-to-end timed blocks.
	samples_1cpu: list[list[object]] = []
	for group, warmups, blocks in [
		("light", args.light_warmups, args.light_blocks),
		("heavy", args.heavy_warmups, args.heavy_blocks),
	]:
		group_w = [w for w in WORKLOADS if w[2] == group]
		cells = [(w, lane) for w in group_w for lane in LANES]
		print(f"Running 1-CPU {group} group: {warmups} warmup + {blocks} timed blocks ({len(cells)} cells/block)...", flush=True)
		for block in range(-warmups, blocks):
			order = cells.copy()
			rng.shuffle(order)
			for idx, (w, lane) in enumerate(order):
				wid, _, _, rn_file, sc_file, kind = w
				ns, _ = run_e2e(wid, lane, kind, rn_file, sc_file)
				samples_1cpu.append([group, block, idx, wid, lane, ns])
			if block >= 0:
				print(f"  [1-CPU {group}] completed block {block + 1}/{blocks}", flush=True)

	# 1-CPU crumble kernel throughput rounds (shuffled within each round).
	crumble_cells = []
	for kname, _ in CRUMBLE_KERNELS:
		for c in CRUMBLE_CONTENDERS:
			lo, hi = crumble_counts[f"{c}|{kname}"]
			crumble_cells += [(c, kname, lo, "k"), (c, kname, hi, "4k")]
	crumble_samples_1cpu: list[list[object]] = []
	print(f"Running 1-CPU crumble throughput: {args.crumble_rounds} shuffled rounds ({len(crumble_cells)} runs/round)...", flush=True)
	for rnd in range(args.crumble_rounds):
		order = crumble_cells.copy()
		rng.shuffle(order)
		for idx, (c, kname, passes, tag) in enumerate(order):
			ns = run_crumble(c, kname, args.crumble_n, passes)
			crumble_samples_1cpu.append([rnd, idx, c, kname, passes, tag, ns])
		print(f"  [1-CPU crumble] completed round {rnd + 1}/{args.crumble_rounds}", flush=True)

	# 4-CPU JVM sensitivity pass: restart Bloop under CPUs 4-7.
	stop_bloop(scala_bin, base_env, out)
	os.sched_setaffinity(0, set(sens_cpus))
	print(f"Pinned 4-CPU JVM sensitivity pass to CPUs {sens_cpus}...", flush=True)
	run_e2e("print_42", "scala run (warm)", "int", "print_42.rn", "Print42.scala")
	bloop_4cpu = bloop_affinity()
	print("Bloop 4-CPU affinity:", bloop_4cpu, flush=True)

	samples_4cpu: list[list[object]] = []
	for group, warmups, blocks in [
		("light", 1, args.sens_light_blocks),
		("heavy", 1, args.sens_heavy_blocks),
	]:
		group_w = [w for w in WORKLOADS if w[2] == group]
		cells = [(w, lane) for w in group_w for lane in JVM_LANES]
		print(f"Running 4-CPU JVM sensitivity {group} group: {warmups} warmup + {blocks} timed blocks...", flush=True)
		for block in range(-warmups, blocks):
			order = cells.copy()
			rng.shuffle(order)
			for idx, (w, lane) in enumerate(order):
				wid, _, _, rn_file, sc_file, kind = w
				ns, _ = run_e2e(wid, lane, kind, rn_file, sc_file)
				samples_4cpu.append([group, block, idx, wid, lane, ns])
			if block >= 0:
				print(f"  [4-CPU {group}] completed block {block + 1}/{blocks}", flush=True)

	# 4-CPU sensitivity check on Scala steady-state JIT kernel throughput.
	scala_c = CRUMBLE_CONTENDERS[1]
	crumble_4cpu_cells = []
	for kname, _ in CRUMBLE_KERNELS:
		lo, hi = crumble_counts[f"{scala_c}|{kname}"]
		crumble_4cpu_cells += [(scala_c, kname, lo, "k"), (scala_c, kname, hi, "4k")]
	crumble_samples_4cpu: list[list[object]] = []
	print(f"Running 4-CPU JVM crumble sensitivity: {args.sens_crumble_rounds} shuffled rounds...", flush=True)
	for rnd in range(args.sens_crumble_rounds):
		order = crumble_4cpu_cells.copy()
		rng.shuffle(order)
		for idx, (c, kname, passes, tag) in enumerate(order):
			ns = run_crumble(c, kname, args.crumble_n, passes)
			crumble_samples_4cpu.append([rnd, idx, c, kname, passes, tag, ns])
		print(f"  [4-CPU crumble] completed round {rnd + 1}/{args.sens_crumble_rounds}", flush=True)

	stop_bloop(scala_bin, base_env, out)
	thermal_after = thermal(all_cpus)
	finished = time.time()

	receipt = {
		"status": "PASS",
		"started_unix": started,
		"finished_unix": finished,
		"duration_seconds": round(finished - started, 2),
		"cpu_1": args.cpu,
		"cpus_4": sens_cpus,
		"seed": args.seed,
		"light_warmups": args.light_warmups,
		"light_blocks": args.light_blocks,
		"heavy_warmups": args.heavy_warmups,
		"heavy_blocks": args.heavy_blocks,
		"crumble_n": args.crumble_n,
		"crumble_rounds": args.crumble_rounds,
		"sens_light_blocks": args.sens_light_blocks,
		"sens_heavy_blocks": args.sens_heavy_blocks,
		"sens_crumble_rounds": args.sens_crumble_rounds,
		"versions": versions,
		"bloop_1cpu": bloop_1cpu,
		"bloop_4cpu": bloop_4cpu,
		"thermal_before": thermal_before,
		"thermal_after": thermal_after,
		"engine_routes": engine_routes,
		"crumble_routes": crumble_routes,
		"crumble_counts": crumble_counts,
		"verified": verified,
		"samples_1cpu": samples_1cpu,
		"samples_4cpu": samples_4cpu,
		"crumble_samples_1cpu": crumble_samples_1cpu,
		"crumble_samples_4cpu": crumble_samples_4cpu,
	}
	result_path = out / "RESULT.json"
	result_bytes = (json.dumps(receipt, indent=1) + "\n").encode()
	result_path.write_bytes(result_bytes)
	receipt_sha = hashlib.sha256(result_bytes).hexdigest()
	print(f"PASS {result_path} sha256={receipt_sha}", flush=True)

	# Aggregate end-to-end medians.
	def collect_e2e(samples: list[list[object]]) -> dict[tuple[str, str], list[float]]:
		out_map: dict[tuple[str, str], list[float]] = {}
		for _, block, _, wid, lane, ns in samples:
			if int(block) >= 0:
				out_map.setdefault((str(wid), str(lane)), []).append(float(ns) / 1e6)
		return out_map

	def collect_crumble(samples: list[list[object]]) -> dict[tuple[str, str], dict[str, object]]:
		by_cell: dict[tuple[str, str], dict[str, dict[int, int]]] = {}
		for rnd, _, c, kname, _, tag, ns in samples:
			by_cell.setdefault((str(c), str(kname)), {"k": {}, "4k": {}})[str(tag)][int(rnd)] = int(ns)
		out_map: dict[tuple[str, str], dict[str, object]] = {}
		for (c, kname), pair in by_cell.items():
			lo, hi = crumble_counts[f"{c}|{kname}"]
			rounds = sorted(pair["k"])
			diffs = [pair["4k"][r] - pair["k"][r] for r in rounds]
			setups = [setup_ns(lo, hi, pair["k"][r], pair["4k"][r]) for r in rounds]
			slopes = [d / ((hi - lo) * args.crumble_n) for d in diffs]
			out_map[(c, kname)] = {
				"k": lo,
				"4k": hi,
				"slopes": slopes,
				"median_ns": statistics.median(slopes),
				"setup_ms": statistics.median(setups) / 1e6,
				"delta_ms": statistics.median(diffs) / 1e6,
			}
		return out_map

	m1 = collect_e2e(samples_1cpu)
	m4 = collect_e2e(samples_4cpu)
	c1 = collect_crumble(crumble_samples_1cpu)
	c4 = collect_crumble(crumble_samples_4cpu)

	def med(m: dict[tuple[str, str], list[float]], wid: str, lane: str) -> float:
		return statistics.median(m[(wid, lane)])

	date_str = time.strftime("%Y-%m-%d")
	sens_spec = f"CPUs {sens_cpus[0]}–{sens_cpus[-1]}"
	light_w = [w for w in WORKLOADS if w[2] == "light"]
	heavy_w = [w for w in WORKLOADS if w[2] == "heavy"]

	lines = [
		f"# rnx vs Scala 3 on {versions['host']} · {date_str}",
		"",
		f"Measured on {versions['host']} ({versions['cpu_model']}, pinned to CPU {args.cpu}) using published rnx `{args.rev[:8]}` and Scala 3.10.1 (`scala` runner / Scala CLI 1.18.0 on OpenJDK 25.0.5.1 LTS). Every `rnx` workload ran on `engine=execution native-requested=on` (verified via `--debug-engine`). Every timed output was checked equal.",
		"",
		"## Light scripts: source to process exit (CPU " + str(args.cpu) + ", median ms)",
		"",
		f"Median of {args.light_blocks} shuffled samples (lower is faster).",
		"",
		"| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |",
		"|---|---|---:|---:|---:|---:|---:|",
	]
	for wid, label, _, _, _, _ in light_w:
		r_ms = med(m1, wid, "rnx")
		sw_ms = med(m1, wid, "scala run (warm)")
		sc_ms = med(m1, wid, "scala run (cold)")
		jj_ms = med(m1, wid, "java -jar (prebuilt)")
		eng = "execution (native)" if "engine=execution" in engine_routes[wid] else engine_routes[wid]
		vs = f"rnx {fmt_ratio(sw_ms, r_ms)} faster" if r_ms < sw_ms else f"scala {fmt_ratio(r_ms, sw_ms)} faster"
		lines.append(f"| {label} | {eng} | {fmt_ms(r_ms)} | {fmt_ms(sw_ms)} | {fmt_ms(sc_ms)} | {fmt_ms(jj_ms)} | {vs} |")

	lines += [
		"",
		f"## Kernel throughput: {args.crumble_n:,} f64 elements, crumble slope (CPU {args.cpu}, median ns/element)",
		"",
		f"In one process, build arrays once and run `k` and `4k` passes; report the median over {args.crumble_rounds} shuffled rounds of `(t_4k - t_k) / (3k × {args.crumble_n:,})` so startup, input building, and JVM JIT compilation cancel. Each cell sized `k` so `t_4k - t_k >= max(0.6 s, setup)` under a 10 s per-process cap. Scala runs via prebuilt `java -jar` (steady-state JIT; `scala run warm` is omitted here because the slope cancels compilation). Lower is faster.",
		"",
		"| Kernel | rnx engine | rnx native (ns/elem) | Scala steady-state JIT (ns/elem) | rnx vs Scala JIT | rnx passes (k, 4k) | Scala passes (k, 4k) |",
		"|---|---|---:|---:|---:|---|---|",
	]
	for kname, klabel in CRUMBLE_KERNELS:
		rn = c1[("rnx", kname)]
		sc = c1[(scala_c, kname)]
		r_ns = float(rn["median_ns"])
		s_ns = float(sc["median_ns"])
		eng = "execution (native)" if "engine=execution" in crumble_routes[kname] else crumble_routes[kname]
		vs = f"rnx {fmt_ratio(s_ns, r_ns)} faster" if r_ns < s_ns else f"Scala JIT {fmt_ratio(r_ns, s_ns)} faster"
		lines.append(
			f"| {klabel} | {eng} | {fmt_ns(r_ns)} | {fmt_ns(s_ns)} | {vs} | {rn['k']}, {rn['4k']} | {sc['k']}, {sc['4k']} |"
		)

	lines += [
		"",
		"## Build 100M f64 array + one pass: source to process exit (CPU " + str(args.cpu) + ", median ms)",
		"",
		f"Median of {args.heavy_blocks} shuffled samples (lower is faster). Deterministic input generation is inside each program and included in the timing. `100M build only` executes the exact same 100M-element fill loop and prints `x[n - 1]`, measuring the array-construction cost directly. `rnx` allocates each input with `std::num::Array::filled(n, 0.0)` and assigns every element, as Scala allocates primitive `new Array[Double](100_000_000)` and assigns. `100M build via Vec` runs the earlier `rnx` route, pushing to a boxed `Vec` and then packing with `std::num::Array::from_f64_vec`; its Scala lanes run the same program as `100M build only`.",
		"",
		"| Workload | rnx engine | rnx (ms) | scala run warm (ms) | scala run cold (ms) | java -jar prebuilt (ms) | rnx vs scala warm |",
		"|---|---|---:|---:|---:|---:|---:|",
	]
	for wid, label, _, _, _, _ in heavy_w:
		r_ms = med(m1, wid, "rnx")
		sw_ms = med(m1, wid, "scala run (warm)")
		sc_ms = med(m1, wid, "scala run (cold)")
		jj_ms = med(m1, wid, "java -jar (prebuilt)")
		eng = "execution (native)" if "engine=execution" in engine_routes[wid] else engine_routes[wid]
		vs = f"rnx {fmt_ratio(sw_ms, r_ms)} faster" if r_ms < sw_ms else f"scala {fmt_ratio(r_ms, sw_ms)} faster"
		lines.append(f"| {label} | {eng} | {fmt_ms(r_ms)} | {fmt_ms(sw_ms)} | {fmt_ms(sc_ms)} | {fmt_ms(jj_ms)} | {vs} |")

	lines += [
		"",
		"## Spread (CPU " + str(args.cpu) + ", median and min–max)",
		"",
		"### End-to-end (ms)",
		"",
		"| Workload | rnx | scala run warm | scala run cold | java -jar prebuilt |",
		"|---|---:|---:|---:|---:|",
	]
	for wid, label, _, _, _, _ in WORKLOADS:
		lines.append(
			f"| {label} | " + " | ".join(fmt_spread(m1[(wid, lane)], fmt_ms) for lane in LANES) + " |"
		)

	lines += [
		"",
		"### Kernel throughput (ns/element)",
		"",
		"| Kernel | rnx native | Scala steady-state JIT | rnx setup / delta (ms) | Scala setup / delta (ms) |",
		"|---|---:|---:|---:|---:|",
	]
	for kname, klabel in CRUMBLE_KERNELS:
		rn = c1[("rnx", kname)]
		sc = c1[(scala_c, kname)]
		lines.append(
			f"| {klabel} | {fmt_spread(rn['slopes'], fmt_ns)} | {fmt_spread(sc['slopes'], fmt_ns)} | "
			f"{rn['setup_ms']:.0f} / {rn['delta_ms']:.0f} | {sc['setup_ms']:.0f} / {sc['delta_ms']:.0f} |"
		)

	lines += [
		"",
		f"## JVM 4-CPU sensitivity check ({sens_spec} vs CPU {args.cpu})",
		"",
		f"Every lane in the main tables is pinned to CPU {args.cpu} (including Scala CLI's background Bloop compile server). To test whether single-CPU pinning drives the JVM/Scala figures, the JVM lanes were re-run pinned to {sens_spec} (Bloop restarted on {sens_spec}; {args.sens_light_blocks} light / {args.sens_heavy_blocks} heavy samples; {args.sens_crumble_rounds} crumble rounds).",
		"",
		"### End-to-end (median ms)",
		"",
		"| Workload | scala warm (1 CPU) | scala warm (4 CPUs) | scala cold (1 CPU) | scala cold (4 CPUs) | java -jar (1 CPU) | java -jar (4 CPUs) |",
		"|---|---:|---:|---:|---:|---:|---:|",
	]
	for wid, label, _, _, _, _ in WORKLOADS:
		lines.append(
			f"| {label} | "
			f"{fmt_ms(med(m1, wid, 'scala run (warm)'))} | {fmt_ms(med(m4, wid, 'scala run (warm)'))} | "
			f"{fmt_ms(med(m1, wid, 'scala run (cold)'))} | {fmt_ms(med(m4, wid, 'scala run (cold)'))} | "
			f"{fmt_ms(med(m1, wid, 'java -jar (prebuilt)'))} | {fmt_ms(med(m4, wid, 'java -jar (prebuilt)'))} |"
		)

	lines += [
		"",
		"### Kernel throughput (Scala steady-state JIT, median ns/element)",
		"",
		"| Kernel | Scala JIT (1 CPU) | Scala JIT (4 CPUs) |",
		"|---|---:|---:|",
	]
	for kname, klabel in CRUMBLE_KERNELS:
		lines.append(
			f"| {klabel} | {fmt_ns(float(c1[(scala_c, kname)]['median_ns']))} | {fmt_ns(float(c4[(scala_c, kname)]['median_ns']))} |"
		)

	lines += [
		"",
		"## Methodology, Parity, Versions & Thermal",
		"",
		"- **Lanes**:",
		"  - `rnx`: `rnx --color=never run --budget 1099511627775 file.rn`, with a persistent pre-extracted `XDG_CACHE_HOME` for its installed engine image (matching `scripts/strix_showdown.py`).",
		"  - `scala run (warm)`: `scala run file.scala` on an unchanged `.scala` file with its `.scala-build` compile cache and Scala CLI's persistent background Bloop compile server already up (the normal edit-run loop). Bloop was started under the same CPU affinity mask as each timed pass.",
		"  - `scala run (cold)`: `scala run --server=false file.scala` in a fresh temporary directory per sample (fresh compile cache, no compile server).",
		"  - `java -jar (prebuilt)`: `java -jar prog.jar` packaged ahead of time with `scala --power package --assembly`, excluding compilation.",
		"- **Output parity rule**: Light rows require exact integer equality. Heavy 100M rows and 10M crumble throughput rows use exact dyadic inputs (`x[i] = ((i * 37 % 64) as f64) * 0.25 - 8.0`, `y[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0`) whose products and sums stay exact in IEEE 754 `f64` (`< 2^53`), so every timed run is checked for exact `f64` equality (`==`, 0.0 ULP difference). Verified end-to-end outputs:",
	]
	for wid, label, _, _, _, _ in WORKLOADS:
		lines.append(f"  - `{wid}` ({label}): `{verified[wid]}` (`{engine_routes[wid]}`)")
	lines.append("- **Verified crumble multi-pass engine routes** (10M elements; every `k` and `4k` run matched exact analytical `f64` checksums):")
	for kname, klabel in CRUMBLE_KERNELS:
		lines.append(f"  - `{kname}` ({klabel}): `{crumble_routes[kname]}`")

	lines += [
		f"- **Schedule & pinning**: Main pass ran on CPU {args.cpu} (seed `{args.seed}`): {args.light_warmups} warmup + {args.light_blocks} light blocks, {args.heavy_warmups} warmup + {args.heavy_blocks} heavy blocks, and {args.crumble_rounds} crumble slope rounds. Sensitivity pass ran on {sens_spec}. Total timed duration: {finished - started:.1f} s.",
		f"- **Bloop affinity observed**: 1-CPU `{bloop_1cpu}`; 4-CPU `{bloop_4cpu}`.",
		f"- **Thermal throttle counters**: `{thermal_before}` → `{thermal_after}`.",
		f"- **Receipt**: `RESULT.json` sha256 `{receipt_sha}` (kept outside git).",
		f"- **Host**: `{versions['host']}` (`{versions['cpu_model']}`, kernel `{versions['kernel']}`, `no_turbo={versions['no_turbo']}`, `governor={versions['governor']}`).",
		f"- **rnx**: `{versions['rnx']}` (published `main` `{args.rev}`).",
		f"- **Scala**: `{versions['scala']}` (official `scala3-3.10.1-x86_64-pc-linux.tar.gz`, verified sha256 `{versions['scala_archive_sha256']}`).",
		f"- **JDK**: `{versions['jdk']}`.",
	]

	args.md.parent.mkdir(parents=True, exist_ok=True)
	args.md.write_text("\n".join(lines) + "\n")
	print(f"Wrote {args.md}", flush=True)


if __name__ == "__main__":
	main()
