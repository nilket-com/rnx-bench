"""Run the frozen ADR 0411 comparison and write its receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

from freeze import (
	CASES, CONTEXT, FROZEN, LIMITS, PARITY, PARENT, PRIOR, ROUNDS, WINDOWS,
	WRITERS, C_FLAGS, binary_values, input_path, order, sha,
)
from paired_base import CPU, POWER, power, run

BASE = "dc5b3b7d67dd2e78c621cbea42beeb8015307e57"
BASE_BUILD = "c1b7646ee233b4118efa3a3b3e98f79d08c8e28d"
BASE_SHA = "a6dea4187a7537fc80536d8a9d07371b74554c8ba5eea2f471125e8608592426"
PLAN = "377567931a15b88806ac1f01d5d2b62df3fe07d6"


def environment(out):
	if os.uname().nodename != "nano" or power() != POWER:
		raise ValueError(f"expected nano CPU {CPU} profile {POWER}, got {power()}")
	os.sched_setaffinity(0, {CPU})
	out.mkdir()
	(out / "tmp").mkdir()
	env = dict(os.environ, TMPDIR=str(out / "tmp"), XDG_CACHE_HOME=str(out / "cache"),
	           RNX_CONFIG="", NO_COLOR="1", LC_ALL="C", OMP_NUM_THREADS="1",
	           OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", POLARS_MAX_THREADS="1",
	           RAYON_NUM_THREADS="1")
	env.pop("PERF_BUILDID_DIR", None)
	return env


def identity(path, revision, env, out):
	version = run([path, "version"], env, out)[1].stdout.decode().strip()
	if f"monorepo {revision};" not in version or "dirty=false" not in version:
		raise ValueError(f"wrong runner revision for {path}: {version}")
	return dict(path=str(path), version=version, revision=revision, sha256=sha(path))


def compare(args, out, env):
	subprocess.run(["sha256sum", "-c", "--status", "early_tiles/freeze/SHA256SUMS"],
	               cwd=PARENT, check=True)
	subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=PRIOR, check=True)
	base = args.base.resolve(strict=True)
	handles = {"base": identity(base, BASE_BUILD, env, out)}
	if handles["base"]["sha256"] != BASE_SHA:
		raise ValueError("base does not match the installed 0410 final runner")
	result = dict(status="PASS", plan=PLAN, base=BASE, base_build=BASE_BUILD,
	              freeze_sha256=sha(FROZEN / "SHA256SUMS"), axpy_freeze_sha256=sha(PRIOR / "SHA256SUMS"),
	              handles=handles, host="nano", cpu=CPU, profile=power(), rounds=list(ROUNDS), windows=WINDOWS)
	if args.candidate is None:
		return result
	candidate = args.candidate.resolve(strict=True)
	handles["candidate"] = identity(candidate, args.revision, env, out)
	paths = {"base": base, "candidate": candidate}
	for name, flags in C_FLAGS.items():
		paths[name] = out / name
		command = ["gcc", *flags, PRIOR / "reference.c", "-o", paths[name]]
		run(command, env, out)
		handles[name] = dict(path=str(paths[name]), sha256=sha(paths[name]), command=list(map(str, command)))

	def sample(name, writer, size, passes, full=False, native="on", debug=False):
		path = paths[name]
		source = input_path(writer, size, passes, full)
		if name in C_FLAGS:
			command = [path, writer, size, passes, *(["full"] if full else [])]
		else:
			command = [path, "--color=never", "run", f"--native={native}", "--budget", 2**40-1,
			           *(["--debug-engine"] if debug else []), source]
		elapsed, observed = run(command, env, out)
		bits = binary_values(observed.stdout, size if full else 1)
		return elapsed, hashlib.sha256(bits).hexdigest() if full else bits.hex(), observed.stderr.decode()

	expected = json.loads((FROZEN / "EXPECTED.json").read_text())
	parity = []
	for writer in WRITERS:
		for size in PARITY:
			want = expected["full"][input_path(writer, size, 3, True).name]
			checks = [("base", "on"), ("base", "off"), ("candidate", "on"), ("candidate", "off"),
			          ("scalar_c", "on"), ("simd_c", "on")]
			for name, mode in checks:
				_, observed, route = sample(name, writer, size, 3, True, mode, debug=True)
				if observed != want or (name not in C_FLAGS and f"engine=execution native-requested={mode}" not in route):
					raise ValueError(f"parity or execution route mismatch: {name}/{mode}, {writer}, {size}: {route}")
				parity.append(dict(runner=name, native=mode, writer=writer, size=size, bits_sha256=observed,
				                   route=route.strip()))
	scheduled = [tuple(row) for row in json.loads((FROZEN / "SCHEDULE.json").read_text())]
	assert scheduled == list(order())
	times = {}
	with (out / "SAMPLES.jsonl").open("x", buffering=1) as raw:
		for rnd, writer, size, passes, name in scheduled:
			elapsed, observed, _ = sample(name, writer, size, passes)
			if observed != expected["timed"][input_path(writer, size, passes).name]:
				raise ValueError(f"checksum mismatch: {rnd}, {name}, {writer}, {size}, {passes}")
			times[rnd, writer, size, passes, name] = elapsed
			raw.write(json.dumps(dict(round=rnd, writer=writer, elements=size, passes=passes,
			                          runner=name, elapsed_ns=elapsed, checksum_bits=observed)) + "\n")
	summary = {}
	passed = True
	for writer, size in (*CASES, *CONTEXT):
		low, high = WINDOWS[size]
		cell = {}
		for name in paths:
			values = [(times[rnd, writer, size, high, name] - times[rnd, writer, size, low, name])
			          / ((high - low) * size) for rnd in ROUNDS]
			cell[name] = dict(slopes=values, median=statistics.median(values))
		limit = LIMITS.get((writer, size))
		base_slopes, candidate_slopes = (cell[name]["slopes"] for name in ("base", "candidate"))
		if min(*base_slopes, *candidate_slopes) > 0:
			ratios = [a / b for a, b in zip(candidate_slopes, base_slopes, strict=True)]
			median = statistics.median(ratios)
			cell.update(paired_ratios=ratios, median_ratio=median, limit=limit)
			passed &= limit is None or median <= limit
		else:
			cell["invalid"] = "nonpositive slope"
			passed &= limit is None
		summary[f"{writer}:{size}"] = cell
	result.update(status="PASS" if passed and power() == POWER else "FAIL", candidate=args.revision,
	              parity=parity, summary=summary, final_profile=power())
	return result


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
	try:
		env = environment(out)
		result = compare(args, out, env)
	except (OSError, ValueError, subprocess.SubprocessError, AssertionError) as err:
		result = dict(status="FAIL", error=repr(err))
		if isinstance(err, subprocess.CalledProcessError) and err.stderr:
			result["stderr_tail"] = err.stderr[-3000:].decode(errors="replace")
	receipt = out / "RESULT.json"
	receipt.write_text(json.dumps(result, indent=2) + "\n")
	print(result["status"], receipt)
	return result["status"] != "PASS"


if __name__ == "__main__":
	raise SystemExit(main())
