#!/usr/bin/env python3
"""Write the polynomial results page for one poly.py run.

Usage: poly_report.py RUN_DIR > report.md
Checks the values control, that each program's total is the same on every CPU
count, and computes the exact total of the stored polynomial values.
"""
import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

from poly import p


def need(ok, what):
	if not ok:
		sys.exit(f"poly_report.py: {what}")


def exact_total():
	"""Every input value occurs 100,000 times, because 37 and 1,000 are coprime."""
	return sum(Fraction(p((k + 0.5) / 1000.0)) for k in range(1000)) * 100000


def table(r):
	"""(cpus, label, ms, total, error) for each row, in display order."""
	cpus = r["host"]["cpus"]
	masks = [(1, "4"), (4, "0-3"), (cpus, f"0-{cpus - 1}")]
	programs = [("rnx", "rnx `x.iter().map(p).sum()`"), ("go-0", "Go loop"), ("go-4", "Go, 4 goroutines"),
		(f"go-{cpus}", f"Go, {cpus} goroutines")]
	exact = exact_total()
	rows, totals = [], {}
	for n, mask in masks:
		for key, name in programs:
			row = r[f"poly-{key}-{mask}"]
			need(row["exit"] == 0, f"poly-{key}-{mask} failed")
			total, ns = row["stdout"].split()
			totals.setdefault(key, set()).add(total)
			rows.append((n, name, int(ns) / 1e6, float(total), float(Fraction(float(total)) - exact)))
	need(all(len(t) == 1 for t in totals.values()), "a total changed with the CPU count")
	return rows


def main():
	run = Path(sys.argv[1])
	raw = (run / "results.json").read_bytes()
	r = json.loads(raw)
	need(r["values-rnx"]["mismatches"] == 0 and r["values-go"]["mismatches"] == 0, "values control")
	h = r["host"]
	rows = table(r)
	best = {}
	for n, name, ms, _, _ in rows:
		if name.startswith("Go"):
			best[n] = min(best.get(n, ms), ms)
	rnx = {n: ms for n, name, ms, _, _ in rows if name.startswith("rnx")}
	power = (h.get("power") or {}).get("long_term")
	rev = h["rnx"].split("monorepo ")[1][:8]
	print(f"# rnx and Go: a polynomial over 100,000,000 f64 values · {h['node']} · {h['date'][:10]}\n")
	print(f"Measured on {h['node']} ({h['cpu']}, {h['cpus']} CPUs, Linux {h['kernel']}"
		+ (f", package power limited to {power:g} W" if power else "")
		+ f") with rnx built from `{rev}` and {h['go'].split()[2]} {h['go'].split()[3]}. "
		"[`poly.rn`](../scripts/go_tricks/rn/poly.rn) fills an array with `((i * 37 % 1000) + 0.5) / 1000` and times "
		"`x.iter().map(|a| p(a)).sum()`, with p written out by Horner's rule; "
		"[`go/poly`](../scripts/go_tricks/go/poly/main.go) fills a slice the same way and times a plain loop or one "
		"goroutine per equal chunk. p(x) = x⁸ + 2x⁷ + 3x⁶ + 4x⁵ + 5x⁴ + 6x³ + 7x² + 8x + 9, 15 operations per value. "
		"Each program reports the best of 10 sums, pinned with `taskset`. rnx used `--budget` because filling the array "
		"takes more than two million work units. Go is built with its defaults, which neither vectorize this loop nor "
		f"fuse multiply-adds. [`poly.py`](../scripts/go_tricks/poly.py) ran both; this page is from a run whose "
		f"`results.json` has SHA-256 {hashlib.sha256(raw).hexdigest()[:8]}.\n")
	print("Before timing, rnx, Go and Python computed p for all 1,000 distinct inputs, and the values were "
		"bit-identical, so the exact total below is the exact sum of what every program adds: "
		f"{float(exact_total()):,.6f}.\n")
	print("| CPUs | Program | Best of 10 (ms) | Total | Off by |")
	print("|---:|---|---:|---:|---:|")
	for n, name, ms, total, err in rows:
		print(f"| {n} | {name} | {ms:.1f} | {total:,.6f} | {err:+.6g} |")
	print()
	print("Against Go's fastest row on each CPU count, rnx was "
		+ ", ".join(f"{best[n] / rnx[n]:.2f}× faster on {n} CPU{'s' if n > 1 else ''}" for n in sorted(rnx))
		+ f". On {max(rnx)} CPUs rnx read the 800 MB array at {800 / rnx[max(rnx)]:.0f} GB/s, the memory limit that "
		"also bounds the plain sum; Go's goroutines were still limited by arithmetic. rnx adds in one fixed order "
		"whatever the number of threads, so its total is the same in every row. Go's total changes with the number "
		"of goroutines.")


if __name__ == "__main__":
	main()
