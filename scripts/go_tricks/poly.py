#!/usr/bin/env python3
"""Time a degree-8 polynomial summed over 100,000,000 f64 values, in rnx and Go.

Usage, from an empty run directory: poly.py RNX GO_ROOT
Writes results.json. Each program prints its total and its best of 10 sums in
ns. A control first checks that rnx, Go and Python compute bit-identical
polynomial values for all 1,000 distinct inputs, so the exact total is defined.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
BUDGET = str(2**40 - 1)
RUN = RNX = GO = ENV = None


def setup(rnx, go_root):
	global RUN, RNX, GO, ENV
	RUN = Path.cwd()
	RNX = str(Path(rnx).resolve())
	GO = str(Path(go_root).resolve() / "bin" / "go")
	ENV = dict(os.environ, NO_COLOR="1", RNX_CONFIG="", XDG_CACHE_HOME=str(RUN / "cache"),
		GOCACHE=str(RUN / "gocache"), GOPATH=str(RUN / "gopath"), GOTOOLCHAIN="local", GOENV="off",
		GOFLAGS="", PATH=f"{Path(GO).parent}:/usr/bin:/bin")
	for k in [k for k in ENV if k.startswith("RNX_") and k != "RNX_CONFIG"]:
		ENV.pop(k)


def p(v):
	return (((((((v + 2.0) * v + 3.0) * v + 4.0) * v + 5.0) * v + 6.0) * v + 7.0) * v + 8.0) * v + 9.0


def power_limits():
	"""Package power limits in watts, when the host exposes them."""
	d = Path("/sys/class/powercap/intel-rapl:0")
	try:
		return {f.read_text().strip(): int((d / f.name.replace("_name", "_power_limit_uw")).read_text()) / 1e6
			for f in sorted(d.glob("constraint_*_name"))}
	except OSError:
		return None


def run(cmd, timeout=300):
	t0 = time.perf_counter()
	z = subprocess.run(cmd, cwd=RUN, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True,
		timeout=timeout)
	return dict(cmd=cmd, exit=z.returncode, stdout=z.stdout, stderr=z.stderr[-2000:],
		ms=round((time.perf_counter() - t0) * 1000, 1))


def main():
	setup(sys.argv[1], sys.argv[2])
	assert not any(RUN.iterdir()), "run from an empty directory"
	exe = RUN / "gobin" / "poly"
	z = subprocess.run([GO, "build", "-o", str(exe), "."], cwd=SRC / "go" / "poly", env=ENV,
		capture_output=True, text=True, timeout=300)
	assert z.returncode == 0, z.stderr
	cpus = os.cpu_count()
	r = dict(host=dict(node=os.uname().nodename, cpus=cpus,
		cpu=next(line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")),
		kernel=os.uname().release, power=power_limits(),
		rnx=subprocess.run([RNX, "--version"], capture_output=True, text=True, env=ENV).stdout.strip(),
		go=subprocess.run([GO, "version"], capture_output=True, text=True, env=ENV).stdout.strip(),
		date=time.strftime("%Y-%m-%d %H:%M %Z")))
	want = [repr(p((i + 0.5) / 1000.0)) for i in range(1000)]
	for name, cmd in [("rnx", [RNX, "run", str(SRC / "rn" / "poly_values.rn")]), ("go", [str(exe), "values"])]:
		got = run(cmd)
		assert got["exit"] == 0, got
		r[f"values-{name}"] = dict(exit=got["exit"], mismatches=sum(a != b for a, b in
			zip(got["stdout"].split(), want, strict=True)))
		assert r[f"values-{name}"]["mismatches"] == 0, (name, r[f"values-{name}"])
	try:
		for mask in ["4", "0-3", f"0-{cpus - 1}"]:
			r[f"poly-rnx-{mask}"] = run(["taskset", "-c", mask, RNX, "run", "--budget", BUDGET,
				str(SRC / "rn" / "poly.rn")])
			for w in ["0", "4", str(cpus)]:
				r[f"poly-go-{w}-{mask}"] = run(["taskset", "-c", mask, str(exe), w])
	finally:
		(RUN / "results.json").write_text(json.dumps(r, indent=1) + "\n")
	print("done", len(r))


if __name__ == "__main__":
	main()
