"""Measure frozen AXPY slopes and check exact full outputs."""
import argparse
from array import array
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

from freeze import PARITY, PARITY_PASSES, ROUNDS, SIZES, WINDOWS, order, source_name

HERE = Path(__file__).resolve().parent
PLAN = "5159a850717a9d61300310b17941ab4daae1d524"
BASE = "0c64551943c7a731ca90ab9c5848ed3a840d4780"
BASE_BUILD = "3b5bac32319245c645ea499d10a552f095a2cbdc"
BASE_SHA = "8f047ded4f68b3ad657aac2f1ed4211116c52114ce51ce5bb590e7a48043ef32"
CPU = 4
LIMIT = 0.70
POWER = {
	"scaling_driver": "intel_pstate",
	"scaling_governor": "powersave",
	"energy_performance_preference": "performance",
	"no_turbo": "0",
}
C_FLAGS = {
	"scalar_c": ("-O2", "-fno-tree-vectorize", "-ffp-contract=off"),
	"simd_c": ("-O3", "-march=native", "-ffp-contract=off"),
}


def sha(path):
	with path.open("rb") as stream:
		return hashlib.file_digest(stream, "sha256").hexdigest()


def power():
	sysfs = Path("/sys/devices/system/cpu")
	cpufreq = sysfs / f"cpu{CPU}/cpufreq"
	values = {key: (cpufreq / key).read_text().strip() for key in POWER if key != "no_turbo"}
	values["no_turbo"] = (sysfs / "intel_pstate/no_turbo").read_text().strip()
	return values


def run(argv, env, cwd):
	start = time.perf_counter_ns()
	result = subprocess.run(
		list(map(str, argv)), stdin=subprocess.DEVNULL, capture_output=True,
		env=env, cwd=cwd, timeout=180, check=True,
	)
	return time.perf_counter_ns() - start, result


def binary_values(data, count):
	values = array("d", map(float, data.split()))
	if len(values) != count:
		raise ValueError(f"expected {count} values, got {len(values)}")
	return values.tobytes()


def compare(args, out):
	subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=HERE, check=True)
	with (HERE / "schedule.tsv").open() as stream:
		rows = [
			(int(r["round"]), int(r["rows"]), int(r["passes"]), r["runner"])
			for r in csv.DictReader(stream, delimiter="\t")
		]
	if rows != list(order()):
		raise ValueError("the schedule does not match the frozen order")
	profile = power()
	if os.uname().nodename != "nano" or profile != POWER:
		raise ValueError(f"expected nano CPU {CPU} power settings, got {os.uname().nodename} {profile}")
	os.sched_setaffinity(0, {CPU})
	tmp = out / "tmp"
	tmp.mkdir()
	env = dict(
		os.environ, TMPDIR=str(tmp), XDG_CACHE_HOME=str(out / "cache"),
		RNX_CONFIG="", NO_COLOR="1", LC_ALL="C", OMP_NUM_THREADS="1",
		OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", POLARS_MAX_THREADS="1",
		RAYON_NUM_THREADS="1",
	)
	env.pop("PERF_BUILDID_DIR", None)
	paths = {"base": args.base.resolve(strict=True)}
	if args.candidate:
		paths["candidate"] = args.candidate.resolve(strict=True)
	handles = {}
	for name, path in paths.items():
		_, result = run([path, "version"], env, out)
		version = result.stdout.decode().strip()
		revision = BASE_BUILD if name == "base" else args.revision
		if f"monorepo {revision};" not in version or "dirty=false" not in version:
			raise ValueError(f"wrong {name} runner {version}")
		handles[name] = {"path": str(path), "sha256": sha(path), "version": version}
	if handles["base"]["sha256"] != BASE_SHA:
		raise ValueError("base does not match the installed 0409 final runner")

	c_source = HERE / "reference.c"
	c_commands = {}
	for name, flags in C_FLAGS.items():
		exe = out / name
		cmd = ["gcc", *flags, c_source, "-o", exe]
		if name == "simd_c":
			cmd.insert(1, f"-fopt-info-vec-optimized={out / 'C-SIMD-VECTORIZATION.log'}")
		run(cmd, env, out)
		c_commands[name] = list(map(str, cmd))
		handles[name] = {"path": str(exe), "sha256": sha(exe)}
	_, gcc = run(["gcc", "--version"], env, out)

	def measure(name, size, passes, full=False, mode="on", witness=False):
		if name in C_FLAGS:
			return run([out / name, "axpy", size, passes, *(["full"] if full else [])], env, out)
		source = HERE / source_name(size, passes, full)
		return run([
			paths[name], "--color=never", "run", f"--native={mode}",
			"--budget", 2**40 - 1, *(["--debug-engine"] if witness else []), source,
		], env, out)

	expected = {}
	for size in SIZES:
		for passes in (1, *WINDOWS[size]):
			_, result = measure("scalar_c", size, passes)
			expected[size, passes] = binary_values(result.stdout, 1)
	parity = []
	for size in PARITY:
		_, result = measure("scalar_c", size, PARITY_PASSES, full=True)
		want = binary_values(result.stdout, size)
		_, result = measure("simd_c", size, PARITY_PASSES, full=True)
		if binary_values(result.stdout, size) != want:
			raise ValueError(f"strict SIMD C full output mismatch at {size}")
		for name in paths:
			for mode in ("on", "off"):
				_, result = measure(name, size, PARITY_PASSES, full=True, mode=mode, witness=True)
				if binary_values(result.stdout, size) != want:
					raise ValueError(f"{name}/{mode} full output mismatch at {size}")
				route = result.stderr.decode().strip()
				if f"engine=execution native-requested={mode}" not in route:
					raise ValueError(f"unexpected route at {size}: {route}")
				parity.append({
					"runner": name, "mode": mode, "rows": size,
					"value_bits_sha256": hashlib.sha256(want).hexdigest(),
					"route": route,
				})

	times = {}
	with (out / "SAMPLES.jsonl").open("x", buffering=1) as raw:
		for rnd, size, passes, name in rows:
			if name not in handles:
				continue
			ns, result = measure(name, size, passes)
			if binary_values(result.stdout, 1) != expected[size, passes]:
				raise ValueError(f"checksum mismatch at {(rnd, size, passes, name)}")
			times[rnd, size, passes, name] = ns
			raw.write(json.dumps({
				"round": rnd, "rows": size, "passes": passes, "runner": name,
				"ns": ns, "checksum": result.stdout.decode().strip(),
			}) + "\n")

	report = {}
	valid = True
	for size in SIZES:
		low, high = WINDOWS[size]
		cell = {}
		for name in handles:
			slopes = [
				(times[rnd, size, high, name] - times[rnd, size, low, name]) / ((high - low) * size)
				for rnd in ROUNDS
			]
			cell[name] = {"slopes_ns_per_element": slopes, "median": statistics.median(slopes)}
		scored = [*cell["base"]["slopes_ns_per_element"]]
		if args.candidate:
			scored.extend(cell["candidate"]["slopes_ns_per_element"])
		if min(scored) <= 0:
			valid = False
			cell["invalid"] = "nonpositive slope"
		elif args.candidate:
			ratios = [c / b for c, b in zip(
				cell["candidate"]["slopes_ns_per_element"], cell["base"]["slopes_ns_per_element"], strict=True,
			)]
			cell["paired_ratios"] = ratios
			cell["median_ratio"] = statistics.median(ratios)
			valid &= cell["median_ratio"] <= LIMIT
		cell["native_off_one_pass_ns"] = {}
		for name in paths:
			ns, sample = measure(name, size, 1, mode="off")
			if binary_values(sample.stdout, 1) != expected[size, 1]:
				raise ValueError(f"{name} native-off checksum mismatch at {size}")
			cell["native_off_one_pass_ns"][name] = ns
		report[size] = cell
	final_profile = power()
	return {
		"status": "PASS" if valid and final_profile == profile else "FAIL",
		"plan": PLAN, "base": BASE, "base_build": BASE_BUILD, "candidate": args.revision,
		"host": "nano", "cpu": CPU, "profile": profile, "final_profile": final_profile,
		"windows": WINDOWS, "rounds": list(ROUNDS), "limit": LIMIT,
		"freeze_sha256": sha(HERE / "SHA256SUMS"), "handles": handles,
		"gcc": gcc.stdout.decode().splitlines()[0], "c_commands": c_commands,
		"parity": parity, "summary": report,
	}


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--base", type=Path, required=True)
	parser.add_argument("--candidate", type=Path)
	parser.add_argument("--revision")
	parser.add_argument("--out", type=Path, required=True)
	args = parser.parse_args()
	if bool(args.candidate) != bool(args.revision):
		parser.error("paired mode needs --candidate and its full --revision")
	out = args.out.resolve()
	out.mkdir()
	receipt = out / "RESULT.json"
	try:
		result = compare(args, out)
	except (OSError, ValueError, subprocess.SubprocessError) as err:
		result = {"status": "FAIL", "error": str(err)}
		if isinstance(err, subprocess.CalledProcessError) and err.stderr:
			result["stderr_tail"] = err.stderr[-3000:].decode(errors="replace")
	receipt.write_text(json.dumps(result, indent=2) + "\n")
	print(f"{result['status']} {receipt}")
	raise SystemExit(result["status"] != "PASS")


if __name__ == "__main__":
	main()
