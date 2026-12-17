#!/usr/bin/env python3
"""Run each rnx-and-Go trick on this host and write results.json.

Usage, from an empty run directory: tricks.py RNX GO_ROOT
The programs are read from rn/ and go/ beside this script. Builds, scratch
files, caches and results.json go to the run directory. Every child has a
deadline, and servers, listeners and leftover jobs are stopped before exit.
"""
import json
import os
import pty
import re
import select
import signal
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent
RUN = Path.cwd()
RNX = str(Path(sys.argv[1]).resolve())
GO = str(Path(sys.argv[2]).resolve() / "bin" / "go")
BUDGET = str(2**40 - 1)
WORK = RUN / "work"
GOBIN = RUN / "gobin"
ENV = dict(os.environ, NO_COLOR="1", RNX_CONFIG="", XDG_CACHE_HOME=str(RUN / "cache"),
	GOCACHE=str(RUN / "gocache"), GOPATH=str(RUN / "gopath"), GOTOOLCHAIN="local", GOENV="off",
	GOFLAGS="", PATH=f"{Path(GO).parent}:/usr/bin:/bin")
for k in [k for k in ENV if k.startswith("RNX_") and k != "RNX_CONFIG"]:
	ENV.pop(k)
TICK = os.sysconf("SC_CLK_TCK")
PORTS = {"go": 3911, "rnx": 3912, "silent": 3920}
results = {}


def run(cmd, timeout, cwd=None):
	t0 = time.perf_counter()
	try:
		z = subprocess.run(cmd, cwd=cwd or WORK, env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
			text=True, timeout=timeout)
		return dict(cmd=cmd, exit=z.returncode, stdout=z.stdout, stderr=z.stderr[-2000:],
			ms=round((time.perf_counter() - t0) * 1000, 1), killed_at_s=None)
	except subprocess.TimeoutExpired as e:
		out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
		return dict(cmd=cmd, exit=None, stdout=out, stderr="", ms=round((time.perf_counter() - t0) * 1000, 1),
			killed_at_s=timeout)


def build(name, src=None):
	exe = GOBIN / name
	z = subprocess.run([GO, "build", "-o", str(exe), "."], cwd=src or SRC / "go" / name, env=ENV,
		capture_output=True, text=True, timeout=300)
	assert z.returncode == 0, z.stderr
	return str(exe)


def rn(name):
	return str(SRC / "rn" / f"{name}.rn")


def cpu_ticks(pid):
	fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
	return int(fields[11]) + int(fields[12])


def procs(argv):
	found = []
	for p in Path("/proc").glob("[0-9]*"):
		try:
			if (p / "cmdline").read_bytes().split(b"\0")[:-1] == argv:
				found.append(int(p.name))
		except OSError:
			pass
	return found


def get(url, timeout):
	t0 = time.perf_counter()
	try:
		with urllib.request.urlopen(url, timeout=timeout) as r:
			out = dict(status=r.status)
	except urllib.error.HTTPError as e:
		out = dict(status=e.code)
	except Exception as e:  # noqa: BLE001 - the error kind is the result
		out = dict(error=type(e).__name__)
	out["ms"] = round((time.perf_counter() - t0) * 1000, 1)
	return out


def serve(label, cmd, port):
	"""Three visitors open /spin, each waiting 3 s, then measure the server's CPU use."""
	p = subprocess.Popen(cmd, cwd=WORK, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
		stderr=subprocess.STDOUT, text=True, start_new_session=True)
	row = results[f"serve-{label}"] = {}
	try:
		deadline = time.time() + 20
		while time.time() < deadline and "status" not in get(f"http://127.0.0.1:{port}/ok", 1):
			time.sleep(0.1)
		visits = [None] * 3

		def visit(i):
			visits[i] = get(f"http://127.0.0.1:{port}/spin", 3)
		threads = [threading.Thread(target=visit, args=(i,)) for i in range(3)]
		for t in threads:
			t.start()
		for t in threads:
			t.join()
		time.sleep(1)
		a = cpu_ticks(p.pid)
		time.sleep(2)
		row.update(visits=visits, cores_busy_after=round((cpu_ticks(p.pid) - a) / TICK / 2, 2),
			ok_after=get(f"http://127.0.0.1:{port}/ok", 3))
	finally:
		os.killpg(p.pid, signal.SIGKILL)
		row["log"] = p.communicate(timeout=10)[0][-3000:]


def repl():
	"""A live session: define data and a function, interrupt a loop, use both again."""
	pid, fd = pty.fork()
	if pid == 0:
		os.chdir(WORK)
		os.execve(RNX, [RNX, "--no-splash", "repl"], dict(ENV, TERM="xterm", RNX_HISTORY="/dev/null"))

	def read(t):
		out, end = b"", time.time() + t
		while time.time() < end:
			r, _, _ = select.select([fd], [], [], 0.05)
			if r:
				try:
					out += os.read(fd, 65536)
				except OSError:
					break
		return re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07", b"", out).decode(errors="replace")
	log, stop_ms = [read(2)], None
	try:
		for line in ["let rows = [3, 1, 2];", "fn total(v) { let t = 0; for x in v { t += x; } t }", "total(rows)"]:
			os.write(fd, line.encode() + b"\r")
			log.append(read(0.8))
		os.write(fd, b"loop { }\r")
		time.sleep(1.5)
		t0 = time.perf_counter()
		os.write(fd, b"\x03")
		out = b""
		while time.perf_counter() - t0 < 5 and b"interrupted" not in out:
			r, _, _ = select.select([fd], [], [], 0.01)
			if r:
				out += os.read(fd, 65536)
		stop_ms = round((time.perf_counter() - t0) * 1000, 1)
		log.append(out.decode(errors="replace") + read(0.5))
		os.write(fd, b"total(rows) + 36\r")
		log.append(read(0.8))
		os.write(fd, b":q\r")
		log.append(read(0.5))
	finally:
		try:
			os.kill(pid, signal.SIGKILL)
		except ProcessLookupError:
			pass
		os.waitpid(pid, 0)
	results["repl-rnx"] = dict(interrupt_ms=stop_ms, transcript="".join(log))


def edits():
	"""Edit one line and run again: wall time to exit, 20 edits after one warm-up each."""
	src = WORK / "edit.rn"
	godir = WORK / "edit-go"
	godir.mkdir(exist_ok=True)
	(godir / "go.mod").write_text("module m\n\ngo 1.27\n")
	rnx_ms, go_ms = [], []
	for k in range(21):
		src.write_text(f"pub fn main(args) {{\n\tprintln!(\"{{}}\", 6 * 7 + {k});\n}}\n")
		z = run([RNX, "run", str(src)], 30)
		assert z["exit"] == 0 and z["stdout"] == f"{42 + k}\n", z
		(godir / "main.go").write_text(f"package main\n\nimport \"fmt\"\n\nfunc main() {{\n\tfmt.Println(6*7 + {k})\n}}\n")
		g = run([GO, "run", "."], 120, cwd=godir)
		assert g["exit"] == 0 and g["stdout"] == f"{42 + k}\n", g
		if k:
			rnx_ms.append(z["ms"])
			go_ms.append(g["ms"])
	results["edit"] = dict(rnx_ms=rnx_ms, go_ms=go_ms, rnx_median=statistics.median(rnx_ms),
		go_median=statistics.median(go_ms))
	results["sizes"] = dict(rnx=os.path.getsize(RNX), go_hello=os.path.getsize(build("hello", godir)))


def child():
	argv = [b"sleep", b"12.25"]
	for label, cmd in [("go", [build("child")]), ("rnx", [RNX, "run", rn("child")])]:
		z = run(cmd, 60)
		left = procs(argv)
		z["background_job_alive_after"] = len(left)
		for pid in left:
			os.kill(pid, signal.SIGKILL)
		results[f"child-{label}"] = z


def silent():
	"""A server that accepts the connection and never says a word."""
	s = socket.socket()
	s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
	s.bind(("127.0.0.1", PORTS["silent"]))
	s.listen(16)
	held, stop = [], threading.Event()

	def accept():
		s.settimeout(0.2)
		while not stop.is_set():
			try:
				held.append(s.accept()[0])
			except OSError:
				pass
	t = threading.Thread(target=accept, daemon=True)
	t.start()
	try:
		results["hang-rnx"] = run([RNX, "run", rn("hang")], 120)
		results["hang-go"] = run([build("hang")], 90)
	finally:
		stop.set()
		t.join()
		for c in held:
			c.close()
		s.close()


def simple():
	for name in ["bigint", "rename", "ovf"]:
		results[f"{name}-go"] = run([build(name)], 30)
		results[f"{name}-rnx"] = run([RNX, "run", rn(name)], 30)


def speed():
	fib = build("fib")
	results["fib-rnx-default"] = run([RNX, "run", rn("fib")], 60)
	results["fib-go"] = [run([fib], 60) for _ in range(5)]
	results["fib-rnx"] = [run([RNX, "run", "--budget", BUDGET, rn("fib")], 60) for _ in range(5)]
	gosum = build("sum")
	cpus = os.cpu_count()
	for mask in ["4", "0-3", f"0-{cpus - 1}"]:
		results[f"sum-rnx-{mask}"] = run(["taskset", "-c", mask, RNX, "run", "--budget", BUDGET, rn("sum")], 120)
		for w in ["0", "4", str(cpus)]:
			results[f"sum-go-{w}-{mask}"] = run(["taskset", "-c", mask, gosum, w], 120)


def power_limits():
	"""Package power limits in watts, when the host exposes them."""
	d = Path("/sys/class/powercap/intel-rapl:0")
	try:
		return {f.read_text().strip(): int((d / f.name.replace("_name", "_power_limit_uw")).read_text()) / 1e6
			for f in sorted(d.glob("constraint_*_name"))}
	except OSError:
		return None


def main():
	assert not any(RUN.iterdir()), "run from an empty directory"
	WORK.mkdir()
	results["host"] = dict(node=os.uname().nodename, cpus=os.cpu_count(),
		cpu=next(line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")),
		kernel=os.uname().release, power=power_limits(),
		rnx=subprocess.run([RNX, "--version"], capture_output=True, text=True, env=ENV).stdout.strip(),
		go=subprocess.run([GO, "version"], capture_output=True, text=True, env=ENV).stdout.strip(),
		date=time.strftime("%Y-%m-%d %H:%M %Z"))
	try:
		simple()
		child()
		serve("go", [build("serve"), f"127.0.0.1:{PORTS['go']}"], PORTS["go"])
		serve("rnx", [RNX, "serve", "--bind", f"127.0.0.1:{PORTS['rnx']}", rn("serve")], PORTS["rnx"])
		repl()
		edits()
		speed()
		silent()
	finally:
		(RUN / "results.json").write_text(json.dumps(results, indent=1) + "\n")
	print("done", len(results))


if __name__ == "__main__":
	main()
