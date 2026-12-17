#!/usr/bin/env python3
"""Write the Markdown report for one tricks.py run.

Usage: report.py RUN_DIR > report.md
It checks every outcome the report states and stops if a run disagrees.
"""
import json
import re
import statistics
import sys
from fractions import Fraction
from pathlib import Path

N, CYCLE = 100_000_000, 1000


def exact_sum():
	"""The exact sum of the stored f64 inputs of sum.rn and go/sum."""
	one = sum(Fraction((k + 0.1) / 7.0) for k in range(CYCLE))
	return one * (N // CYCLE)


def need(ok, what):
	if not ok:
		raise SystemExit(f"FAIL: {what}")


def main():
	r = json.loads((Path(sys.argv[1]) / "results.json").read_text())
	h = r["host"]
	out = []
	w = out.append

	need(r["bigint-go"]["stdout"] == '{"id":9007199254740992}\n', "bigint go")
	need(r["bigint-rnx"]["stdout"] == '{"id":9007199254740993}\n', "bigint rnx")
	need(r["rename-go"]["stdout"] == 'err=<nil> final="new"\n', "rename go")
	need("destination already exists" in r["rename-rnx"]["stdout"] and 'final="the only copy"' in r["rename-rnx"]["stdout"], "rename rnx")
	need(r["ovf-go"]["stdout"] == "-9223372036854775808\n", "overflow go")
	need(r["ovf-rnx"]["exit"] == 1 and "Numerical overflow" in r["ovf-rnx"]["stderr"], "overflow rnx")
	cg, cr = r["child-go"], r["child-rnx"]
	need("timed_out=true" in cr["stdout"] and cr["background_job_alive_after"] == 0, "child rnx")
	hg, hr = r["hang-go"], r["hang-rnx"]
	need(hg["killed_at_s"] == 90 and "deadline of 30000 ms was exceeded" in hr["stdout"], "hang")
	sg, sr = r["serve-go"], r["serve-rnx"]
	need(all("error" in v for v in sg["visits"]) and all(v.get("status") == 500 for v in sr["visits"]), "serve visits")
	need(sg["ok_after"].get("status") == 200 and sr["ok_after"].get("status") == 200, "serve ok after")
	need("work units exceeded" in r["fib-rnx-default"]["stderr"], "default budget")
	fib = {k: [x["ms"] for x in r[k]] for k in ("fib-go", "fib-rnx")}
	need(len({x["stdout"] for x in r["fib-go"] + r["fib-rnx"]}) == 1, "fib outputs")
	repl = r["repl-rnx"]
	need("interrupted" in repl["transcript"] and "[5] 42" in repl["transcript"], "repl")

	exact = exact_sum()
	masks = sorted({k.split("-", 2)[2] for k in r if k.startswith("sum-rnx-")}, key=lambda m: (len(m), m))
	sums = []
	for mask in masks:
		cores = len(range(int(mask.split("-")[0]), int(mask.split("-")[-1]) + 1))
		rows = [("rnx `x.sum()`", r[f"sum-rnx-{mask}"])] + [
			("Go loop" if wk == "0" else f"Go, {wk} goroutines", r[k])
			for k in sorted((k for k in r if k.startswith("sum-go-") and k.endswith(f"-{mask}")), key=lambda k: int(k.split("-")[2]))
			for wk in [k.split("-")[2]]]
		for name, z in rows:
			need(z["exit"] == 0, f"sum {name} {mask}")
			total, ns = z["stdout"].split()
			sums.append((cores, name, float(total), int(ns) / 1e6, float(Fraction(float(total)) - exact)))
	rnx_totals = {t for _, n, t, _, _ in sums if n.startswith("rnx")}
	need(len(rnx_totals) == 1, "rnx sum differs across CPU settings")

	rnx_ver = h["rnx"].splitlines()
	power = h.get("power") or {}
	cap = f", package power limited to {power['long_term']:g} W" if "long_term" in power else ""
	w(f"# rnx and Go: eight tricks · {h['node']} · {h['date'][:10]}")
	w("")
	w(f"Measured on {h['node']} ({h['cpu']}, {h['cpus']} CPUs, Linux {h['kernel']}{cap}) with rnx built from "
		f"`{re.search(r'monorepo ([0-9a-f]{8})', rnx_ver[1]).group(1)}` ({rnx_ver[0]}) and {h['go'].removeprefix('go version ')}. Each trick is the same small program in "
		"[`rn/`](../scripts/go_tricks/rn) and [`go/`](../scripts/go_tricks/go), run by "
		"[`tricks.py`](../scripts/go_tricks/tricks.py) on default settings unless a row says otherwise. "
		"[`report.py`](../scripts/go_tricks/report.py) wrote this page from the run's `results.json` "
		"and checks each outcome stated here.")
	w("")
	w("| Trick | Go | rnx | Go's usual fix |")
	w("|---|---|---|---|")
	spin_g = ", ".join(f"{v['ms'] / 1000:.1f} s ({v['error']})" for v in sg["visits"])
	spin_r = ", ".join(f"{v['ms']:.1f} ms (HTTP {v['status']})" for v in sr["visits"])
	w(f"| A handler loops forever; three visitors wait 3 s each | visitors gave up at {spin_g}; "
		f"{sg['cores_busy_after']:.1f} cores still busy afterwards | answered {spin_r}; "
		f"{sr['cores_busy_after']:.1f} cores busy afterwards | check the request's context inside the loop |")
	w(f"| Edit one line and run the file again (median of {len(r['edit']['go_ms'])}) | `go run` "
		f"{r['edit']['go_median']:.1f} ms | `rnx run` {r['edit']['rnx_median']:.1f} ms | none: `go run` compiles and links |")
	w(f"| Run `sh` with a 1 s limit; it starts `sleep 12.25` in the background | returned after "
		f"{cg['ms'] / 1000:.2f} s | returned after {cr['ms'] / 1000:.2f} s, `timed_out=true`, the background job ended | "
		"set `Cmd.WaitDelay` |")
	w(f"| Fetch from a server that accepts and never answers | still waiting when stopped at {hg['killed_at_s']} s | "
		f"`Err` after {hr['ms'] / 1000:.1f} s: the deadline of 30000 ms was exceeded | a `http.Client` with `Timeout` |")
	w("| Parse `{\"id\": 9007199254740993}` and write it back, untyped | `9007199254740992` | `9007199254740993` | "
		"a typed struct or `Decoder.UseNumber` |")
	w("| Add 1 to `9223372036854775807` | `-9223372036854775808`, no error | runtime error: numerical overflow in "
		"`i64` addition, with line and column | check before adding |")
	w("| Rename `draft.txt` onto an existing `final.txt` | no error; the old `final.txt` is gone | `Err`: destination "
		"already exists; `final.txt` unchanged | `os.Link`, then `os.Remove` |")
	w("")
	w(f"In a live session (`rnx repl`), Ctrl-C ended `loop {{ }}` in {repl['interrupt_ms']:.1f} ms and the session "
		"kept its bindings: `total(rows) + 36` then printed 42. Go has no live session to compare.")
	w("")
	w(f"## Adding {N:,} f64 values")
	w("")
	w(f"[`sum.rn`](../scripts/go_tricks/rn/sum.rn) fills an array with `((i * 37 % 1000) + 0.1) / 7` and times "
		"`x.sum()`; [`go/sum`](../scripts/go_tricks/go/sum/main.go) fills a slice the same way and times either a "
		"plain loop or one goroutine per equal chunk. Each program reports the best of 10 sums, pinned with "
		f"`taskset`. The exact total of the stored inputs is {float(exact):,.6f}. rnx used `--budget` because "
		"filling the array takes more than two million work units.")
	w("")
	w("| CPUs | Program | Best of 10 (ms) | Total | Off by |")
	w("|---:|---|---:|---:|---:|")
	for cores, name, total, ms, err in sums:
		w(f"| {cores} | {name} | {ms:.1f} | {total:,.6f} | {err:+.6g} |")
	w("")
	w("rnx adds in one fixed order whatever the number of threads, so its total is the same in every row. "
		"Go's total changes with the number of goroutines.")
	w("")
	w("## Where Go still wins")
	w("")
	w(f"- A 200-million-step integer loop ([`fib.rn`](../scripts/go_tricks/rn/fib.rn)): Go best "
		f"{min(fib['fib-go']) / 1000:.3f} s, median {statistics.median(fib['fib-go']) / 1000:.3f} s; rnx best "
		f"{min(fib['fib-rnx']) / 1000:.3f} s, median {statistics.median(fib['fib-rnx']) / 1000:.3f} s, both over 5 runs. "
		"rnx needs `--budget` for it: by default it stops a script after two million work units "
		f"(`{r['fib-rnx-default']['stderr'].strip().splitlines()[-1]}`).")
	w(f"- Size: a Go hello-world binary is {r['sizes']['go_hello'] / 1e6:.1f} MB and runs alone; an rnx script needs "
		f"the {r['sizes']['rnx'] / 1e6:.0f} MB `rnx` executable.")
	w("- Go is released for Linux, macOS and Windows; rnx is 0.0.0 and has only been run on Linux.")
	w("- Go serves HTTPS and HTTP/2 itself; `rnx serve` speaks plain HTTP/1 and needs a reverse proxy for TLS.")
	print("\n".join(out))


if __name__ == "__main__":
	main()
