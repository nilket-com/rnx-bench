"""Freeze and measure the ADR 0412 packed Boolean count."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = "4a5bbfea1d237f9d11ebf1957f557fb28383db9b"
BUILD = "ecafebdac1dc3dabd2a5e33830b13b2cf5318459"
BASE_SHA = "8044f96c363562207f694b3470521042c9642e9b4f98c425907101481c282e0b"
PLAN = "8ae460760effc07bf7b58f806527777ae8025ece"
CPU = 4
POWER = {
	"scaling_driver": "intel_pstate",
	"scaling_governor": "powersave",
	"energy_performance_preference": "performance",
	"no_turbo": "0",
}
WINDOWS = {65_536: (32_768, 131_072), 1_000_000: (2_048, 8_192)}
ROUNDS = range(1, 6)
RUNNERS = ("base", "candidate", "scalar_c", "bitmap_bit", "bitmap_byte")
LIMIT = 0.55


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
	return time.perf_counter_ns() - start, result.stdout.decode()


def build_c(out, env=None):
	scalar = out / "scalar-c"
	bitmap = out / "bitmap-c"
	flags = ["gcc", "-O2", "-fno-tree-vectorize", "-ffp-contract=off"]
	run([*flags, HERE.parent / "vector.c", "-o", scalar], env)
	run([*flags, "-march=x86-64", HERE / "bitmap.c", "-o", bitmap], env)
	return scalar, bitmap


def source(size, passes):
	return HERE / f"count-{size}-{passes}.rn"


def freeze():
	generate = runpy.run_path(str(HERE.parent / "run.py"))["rune_source"]
	expected = {}
	with tempfile.TemporaryDirectory(prefix="rnx-0412-freeze-") as tmp:
		scalar, _ = build_c(Path(tmp))
		for size, windows in WINDOWS.items():
			for passes in (1, *windows):
				path = source(size, passes)
				path.write_text(generate("count", size, passes))
				_, answer = run([scalar, "count", size, passes])
				expected[path.name] = int(answer)
	write(HERE / "EXPECTED.json", expected)
	write(HERE / "SCHEDULE.json", list(order()))
	paths = [HERE / "paired.py", HERE / "METHOD.md", HERE / "bitmap.c",
		HERE / "EXPECTED.json", HERE / "SCHEDULE.json", HERE.parent / "run.py",
		HERE.parent / "vector.c", *sorted(HERE.glob("count-*.rn"))]
	with (HERE / "SHA256SUMS").open("x") as stream:
		for path in paths:
			stream.write(f"{sha(path)}  {path.relative_to(HERE.parent)}\n")


def measure(args, out, env):
	subprocess.run(["sha256sum", "-c", "--status", "boolean_prefix/SHA256SUMS"],
		cwd=HERE.parent, check=True)
	assert os.uname().nodename == "nano" and power() == POWER
	paths = {"base": args.base.resolve(strict=True)}
	if args.candidate:
		paths["candidate"] = args.candidate.resolve(strict=True)
	handles = {}
	for name, path in paths.items():
		version = run([path, "version"], env)[1].strip()
		revision = BUILD if name == "base" else args.revision
		assert f"monorepo {revision};" in version and "dirty=false" in version, version
		handles[name] = dict(path=str(path), revision=revision, version=version, sha256=sha(path))
	assert handles["base"]["sha256"] == BASE_SHA
	header = dict(status="PASS", base=BASE, base_build=BUILD, plan=PLAN, candidate=args.revision,
		cpu=CPU, host="nano", profile=POWER, freeze_sha256=sha(HERE / "SHA256SUMS"),
		handles=handles, limit=LIMIT)
	if args.candidate is None:
		return header

	expected = json.loads((HERE / "EXPECTED.json").read_text())
	schedule = json.loads((HERE / "SCHEDULE.json").read_text())
	assert schedule == list(order())
	scalar, bitmap = build_c(out, env)

	def observe(size, passes, role, native="on"):
		path = source(size, passes)
		if role == "scalar_c":
			command = [scalar, "count", size, passes]
		elif role in ("bitmap_bit", "bitmap_byte"):
			command = [bitmap, "bit" if role == "bitmap_bit" else "swar", size, passes]
		else:
			command = [paths[role], "--color=never", "run", f"--native={native}",
				"--budget", 2**40-1, path]
		elapsed, answer = run(command, env)
		assert int(answer) == expected[path.name], (role, native, size, passes, answer)
		return elapsed, int(answer)

	times = {}
	with (out / "SAMPLES.jsonl").open("x", buffering=1) as stream:
		for rnd, size, passes, role in schedule:
			ns, count = observe(size, passes, role)
			times[rnd, size, passes, role] = ns
			stream.write(json.dumps(dict(round=rnd, size=size, passes=passes, runner=role,
				elapsed_ns=ns, count=count)) + "\n")
	summary = {}
	passed = True
	for size, (lo, hi) in WINDOWS.items():
		by_runner = {}
		for role in RUNNERS:
			values = [(times[rnd, size, hi, role] - times[rnd, size, lo, role])/((hi-lo)*size)
				for rnd in ROUNDS]
			by_runner[role] = dict(slopes=values, median=statistics.median(values))
		base, candidate = (by_runner[name]["slopes"] for name in ("base", "candidate"))
		entry = dict(runners=by_runner,
			native_off_one_pass_ns={k: observe(size, 1, k, native="off")[0] for k in paths})
		if min(*base, *candidate) <= 0:
			entry["invalid"] = "nonpositive scored slope"
			passed = False
		else:
			ratios = [a/b for a,b in zip(candidate,base,strict=True)]
			median = statistics.median(ratios)
			entry.update(paired_ratios=ratios, median_ratio=median)
			passed &= median <= LIMIT
		summary[size] = entry
	header.update(status="PASS" if passed and power() == POWER else "FAIL",
		summary=summary, final_profile=power())
	return header


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--freeze", action="store_true")
	parser.add_argument("--base", type=Path)
	parser.add_argument("--candidate", type=Path)
	parser.add_argument("--revision")
	parser.add_argument("--out", type=Path)
	args = parser.parse_args()
	if args.freeze:
		freeze()
		return 0
	if not args.base or not args.out or bool(args.candidate) != bool(args.revision):
		parser.error("use --base and --out, with --candidate and --revision together")
	out = args.out.resolve()
	out.mkdir()
	tmp = out / "tmp"
	tmp.mkdir()
	os.sched_setaffinity(0, {CPU})
	env = dict(os.environ, TMPDIR=str(tmp), XDG_CACHE_HOME=str(out/"cache"), RNX_CONFIG="",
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
