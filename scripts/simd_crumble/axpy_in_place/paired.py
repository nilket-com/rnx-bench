"""Freeze and measure the ADR 0419 in-place stores for packed F64 AXPY."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import math
import statistics
import struct
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = "43740fcc00bb9c6d766f2fed78f1e451073e0b24"
BUILD = "b5267fa7385d4f8638e71b48f262b4349d6e28e1"
BASE_SHA = "74013d121a6e580286c82a9bcf04a054dc329e0512c800c4834bca68694fd7d4"
PLAN = "edfba37a55aab1a5d35132e7e566d5834db8b598"
CPU = 4
POWER = {
	"scaling_driver": "intel_pstate",
	"scaling_governor": "powersave",
	"energy_performance_preference": "performance",
	"no_turbo": "0",
}
WINDOWS = {65_536: (2_048, 8_192), 1_000_000: (128, 512)}
ROUNDS = range(1, 6)
RUNNERS = ("base", "candidate", "scalar_c", "simd_c")
PARITY = (1, 2, 3, 65_535, 65_536, 1_048_576, 1_048_577)
C_FLAGS = {
	"scalar_c": ("-O2", "-fno-tree-vectorize", "-ffp-contract=off"),
	"simd_c": ("-O3", "-march=native", "-ffp-contract=off"),
}
LIMITS = {65_536: 0.88, 1_000_000: 0.83}
AA_SHA = "14ad6b961044a70ed3e106d98e39513648b148c35720ed94fcc8f7c7c366d5d5"
AA_RESOLUTION_SHA = "dc14c14dc01785f3b06c210264da328be75539b5c9f2c67c147c690d8daee423"


DIAGNOSTIC_SHA = "bd839b1af67f2e1dd3cc49b1ddd1b4cd67f8cef8c0fa0595aec0b2252af4399a"
ORIGINAL_FREEZE_SHA = "494a338c1f88544b8d10f366389b66ad70a21bc35618e60ca5af177f0cb987bc"
ADMISSION_AA_SHA = "68468aad61084b7915e93df4f2e3c61a7d3675bbb64b7f54f9c1ef3475c796a0"


def sha(path):
	with path.open("rb") as stream:
		return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
	path.write_text(json.dumps(data, indent="\t") + "\n")


def power():
	sys = Path("/sys/devices/system/cpu")
	cpu = sys / f"cpu{CPU}/cpufreq"
	result = {k: (cpu / k).read_text().strip() for k in POWER if k != "no_turbo"}
	result["no_turbo"] = (sys / "intel_pstate/no_turbo").read_text().strip()
	return result


def order():
	for rnd in ROUNDS:
		for size in WINDOWS if rnd % 2 else reversed(WINDOWS):
			counts = WINDOWS[size]
			for passes in counts if rnd % 2 else reversed(counts):
				for role in RUNNERS if rnd % 2 else reversed(RUNNERS):
					yield [rnd, size, passes, role]


def run(command, env=None):
	start = time.perf_counter_ns()
	result = subprocess.run(list(map(str, command)), input=b"", capture_output=True,
		env=env, check=True, timeout=120)
	return time.perf_counter_ns() - start, result.stdout, result.stderr


def build_c(name, out, env=None):
	exe = out / name
	command = ["gcc", *C_FLAGS[name], HERE / "reference.c", "-o", exe]
	run(command, env)
	return exe, list(map(str, command))


def source(size, passes, full=False):
	suffix = "-full" if full else ""
	return HERE / f"axpy-{size}-{passes}{suffix}.rn"


def reference(exe, size, passes, full):
	return [exe, "axpy", size, passes, *(["full"] if full else [])]


def bits(stdout, count, full):
	values = [float(line) for line in stdout.splitlines()]
	if len(values) != count:
		raise ValueError(f"expected {count} float values, got {len(values)}")
	packed = struct.pack(f">{count}d", *values)
	return hashlib.sha256(packed).hexdigest() if full else packed.hex()


def freeze():
	expected = {}
	with tempfile.TemporaryDirectory(prefix="rnx-0419-freeze-") as tmp:
		scalar, _ = build_c("scalar_c", Path(tmp))
		cases = [(size, count, False) for size, windows in WINDOWS.items() for count in (1, *windows)]
		cases.extend((size, 3, True) for size in PARITY)
		for size, count, full in cases:
			path = source(size, count, full)
			assert path.is_file(), path
			_, stdout, _ = run(reference(scalar, size, count, full))
			expected[path.name] = bits(stdout, size if full else 1, full)
	write(HERE / "EXPECTED.json", expected)
	write(HERE / "SCHEDULE.json", list(order()))
	paths = [HERE / name for name in ("paired.py", "METHOD.md", "reference.c", "EXPECTED.json", "SCHEDULE.json")]
	paths += sorted(HERE.glob("axpy-*.rn"))
	with (HERE / "SHA256SUMS").open("x") as stream:
		for path in paths:
			stream.write(f"{sha(path)}  {path.name}\n")


def resolution(ratios):
	"""Model the median of five draws from the symmetrized A/A log ratios."""
	count = len(ROUNDS)
	support = Counter(round(sign * math.log(ratio), 14) for ratio in ratios for sign in (-1, 1))
	total = sum(support.values())
	cumulative = 0
	quantiles = {}
	for value, occurrences in sorted(support.items()):
		cumulative += occurrences
		p = cumulative / total
		probability = sum(math.comb(count, k) * p**k * (1-p)**(count-k)
			for k in range(count // 2 + 1, count + 1))
		for label, target in (("q05", 0.05), ("q80", 0.80)):
			if label not in quantiles and probability >= target:
				quantiles[label] = math.exp(value)
	quantiles["resolvable_ratio"] = quantiles["q05"] / quantiles["q80"]
	return quantiles


def nonpositive(size, rnd, times):
	low, high = WINDOWS[size]
	return [role for role in ("base", "candidate")
		if times[rnd, size, high, role] <= times[rnd, size, low, role]]


def timed_rounds(schedule, roles, observe, stream, retry):
	def sample(rows, attempt):
		times = {}
		for rnd, size, passes, role in rows:
			if role not in roles:
				continue
			elapsed, answer = observe(size, passes, role)
			times[rnd, size, passes, role] = elapsed
			stream.write(json.dumps(dict(round=rnd, size=size, passes=passes, runner=role,
				attempt=attempt, elapsed_ns=elapsed, checksum_bits=answer)) + "\n")
		return times

	times = sample(schedule, 1)
	if not retry:
		return times, [], None
	invalid = []
	for rnd, size in dict.fromkeys((rnd, size) for rnd, size, _, _ in schedule):
		if arms := nonpositive(size, rnd, times):
			invalid.append(dict(round=rnd, size=size, nonpositive_runners=arms))
	if len({item["size"] for item in invalid}) != len(invalid):
		return times, invalid, "multiple original pairs with nonpositive slopes at a size"

	for item in invalid:
		rnd, size = item["round"], item["size"]
		replay = sample((row for row in schedule if row[:2] == [rnd, size]), 2)
		arms = nonpositive(size, rnd, replay)
		item["replacement"] = dict(nonpositive_runners=arms, used=not arms)
		if arms:
			return times, invalid, "replacement pair has a nonpositive slope"
		times.update(replay)
	return times, invalid, None


def measure(args, out, env):
	subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=HERE, check=True)
	assert os.uname().nodename == "nano" and power() == POWER
	paths = {"base": args.base.resolve(strict=True)}
	if args.aa:
		paths["candidate"] = paths["base"]
	elif args.candidate:
		paths["candidate"] = args.candidate.resolve(strict=True)
	handles = {}
	for name, path in paths.items():
		version = run([path, "version"], env)[1].decode().strip()
		revision = BUILD if name == "base" or args.aa else args.revision
		assert f"monorepo {revision};" in version and "dirty=false" in version, version
		handles[name] = dict(path=str(path), revision=revision, version=version, sha256=sha(path))
	assert handles["base"]["sha256"] == BASE_SHA
	result = dict(status="PASS", base=BASE, base_build=BUILD, plan=PLAN, candidate=args.revision,
		cpu=CPU, host="nano", profile=POWER, freeze_sha256=sha(HERE / "SHA256SUMS"),
		handles=handles, limits=LIMITS, windows=WINDOWS, mode="aa" if args.aa else "comparison",
		original_freeze_sha256=ORIGINAL_FREEZE_SHA, admission_aa_sha256=ADMISSION_AA_SHA, aa_sha256=AA_SHA,
		aa_resolution_sha256=AA_RESOLUTION_SHA, in_place_diagnostic_sha256=DIAGNOSTIC_SHA)
	roles = RUNNERS if "candidate" in paths else tuple(role for role in RUNNERS if role != "candidate")

	for name in C_FLAGS:
		path, command = build_c(name, out, env)
		paths[name] = path
		handles[name] = dict(path=str(path), sha256=sha(path), command=command)
	expected = json.loads((HERE / "EXPECTED.json").read_text())
	schedule = json.loads((HERE / "SCHEDULE.json").read_text())
	assert schedule == list(order())

	def observe(size, passes, role, native="on", full=False):
		path = source(size, passes, full)
		if role in C_FLAGS:
			command = reference(paths[role], size, passes, full)
		else:
			command = [paths[role], "--color=never", "run", f"--native={native}",
				"--debug-engine", "--budget", 2**40-1, path]
		elapsed, stdout, stderr = run(command, env)
		if role not in C_FLAGS:
			assert f"engine=execution native-requested={native}" in stderr.decode(), stderr
		answer = bits(stdout, size if full else 1, full)
		if answer != expected[path.name]:
			raise ValueError(f"output mismatch: {role}/{native}, {path.name}, {answer}")
		return elapsed, answer

	parity = []
	for size in PARITY:
		for role in roles:
			if args.aa and role == "candidate":
				continue
			modes = ("on",) if role in C_FLAGS else ("on", "off")
			for mode in modes:
				_, answer = observe(size, 3, role, mode, full=True)
				parity.append(dict(size=size, runner=role, mode=mode, bits_sha256=answer))
	with (out / "SAMPLES.jsonl").open("x", buffering=1) as stream:
		times, invalid_pairs, timing_error = timed_rounds(schedule, roles, observe, stream,
			retry=args.candidate is not None)
	summary = {}
	passed = timing_error is None
	for size, (low, high) in WINDOWS.items():
		by_runner = {}
		for role in roles:
			values = [(times[rnd, size, high, role] - times[rnd, size, low, role])
				/ ((high - low) * size) for rnd in ROUNDS]
			by_runner[role] = dict(slopes=values, median=statistics.median(values))
		scored = [by_runner[role]["slopes"] for role in roles if role not in C_FLAGS]
		context = {role: observe(size, 1, role, native="off")[0] for role in roles if role not in C_FLAGS}
		cell = dict(runners=by_runner, native_off_one_pass_ns=context)
		if any(min(slopes) <= 0 for slopes in scored):
			cell["invalid"] = "nonpositive scored slope"
			passed = False
		elif "candidate" in paths:
			base, candidate = scored
			ratios = [a / b for a, b in zip(candidate, base, strict=True)]
			median = statistics.median(ratios)
			cell.update(paired_ratios=ratios, median_ratio=median)
			if args.aa:
				model = resolution(ratios)
				cell.update(aa_model=model)
				passed &= model["resolvable_ratio"] > LIMITS[size]
			else:
				passed &= median <= LIMITS[size]
		summary[size] = cell
	final_profile = power()
	result.update(status="PASS" if passed and final_profile == POWER else "FAIL",
		parity=parity, summary=summary, final_profile=final_profile,
		invalid_pairs=invalid_pairs, timing_error=timing_error)
	return result


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--freeze", action="store_true")
	parser.add_argument("--base", type=Path)
	mode = parser.add_mutually_exclusive_group()
	mode.add_argument("--candidate", type=Path)
	mode.add_argument("--aa", action="store_true")
	parser.add_argument("--revision")
	parser.add_argument("--out", type=Path)
	args = parser.parse_args()
	if args.freeze:
		freeze()
		return 0
	if not args.base or not args.out or bool(args.candidate) != bool(args.revision):
		parser.error("use --base and --out, with --aa or with --candidate and --revision together")
	out = args.out.resolve()
	out.mkdir()
	tmp = out / "tmp"
	tmp.mkdir()
	os.sched_setaffinity(0, {CPU})
	env = dict(os.environ, TMPDIR=str(tmp), XDG_CACHE_HOME=str(out / "cache"), RNX_CONFIG="",
		NO_COLOR="1", LC_ALL="C", OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1")
	env.pop("PERF_BUILDID_DIR", None)
	try:
		result = measure(args, out, env)
	except (AssertionError, OSError, ValueError, subprocess.SubprocessError) as error:
		result = dict(status="FAIL", error=repr(error))
		if isinstance(error, subprocess.CalledProcessError) and error.stderr:
			result["stderr_tail"] = error.stderr[-3000:].decode(errors="replace")
	receipt = out / "RESULT.json"
	write(receipt, result)
	print(result["status"], receipt)
	return result["status"] != "PASS"


if __name__ == "__main__":
	raise SystemExit(main())
