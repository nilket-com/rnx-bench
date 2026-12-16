"""Markdown tables and a PNG from one julia_showdown run directory (runs.jsonl and meta.json).

Needs matplotlib for the PNG; run it with the system python3.
"""
import argparse
import json
from pathlib import Path
from statistics import median

from suite import CONTENDERS, KERNELS, ROUNDS, SETTINGS, SIZES, key, require, sha

LABEL = dict(sum="sum", dot="dot", filtered="filtered sum", axpy="axpy", fused="fused", cumsum="cumsum")
TITLE = dict(sum="Sum", dot="Dot", filtered="Filtered sum", axpy="AXPY in place", fused="Fused write", cumsum="Cumulative sum")
ROUTE = dict(RED="reduce", WRITE="parallel writer", TILE="live writer", SERIAL="serial sum_if")
NAME = {"rnx": "rnx", "julia-base": "Julia Base", "julia-tuned": "Julia tuned"}
PNG_SIZE = SIZES[-1]


def load(run):
	meta = json.loads((run / "meta.json").read_text())
	require(sha(run / "runs.jsonl") == meta["runs"], "runs.jsonl does not match meta.json")
	rows = [json.loads(line) for line in (run / "runs.jsonl").read_text().splitlines()]
	require(all(r["exit"] == 0 for r in rows), "failed launch in runs.jsonl")
	return meta, rows


def cells(meta, rows):
	"""Per cell and round: ns per element and CPUs busy over the 3k extra passes."""
	timed = [r for r in rows if r["phase"] == "round"]
	require(len(timed) == 2 * ROUNDS * len(CONTENDERS) * len(KERNELS) * len(SIZES) * len(SETTINGS), len(timed))
	out = {}
	for c in CONTENDERS:
		for kernel in KERNELS:
			for n in SIZES:
				for cpus in SETTINGS:
					k = meta["counts"][key(c, kernel, n, cpus)]
					got = {}
					for r in timed:
						if (r["contender"], r["kernel"], r["n"], r["cpus"]) == (c, kernel, n, cpus):
							require(r["passes"] in (k, 4 * k) and (r["round"], r["passes"]) not in got, r)
							got[r["round"], r["passes"]] = r
					require(len(got) == 2 * ROUNDS, (c, kernel, n, cpus))
					d = [(got[i, 4 * k]["wall_ns"] - got[i, k]["wall_ns"]) for i in range(ROUNDS)]
					busy = [(got[i, 4 * k]["cpu_ns"] - got[i, k]["cpu_ns"]) / w for i, w in enumerate(d)]
					out[c, kernel, n, cpus] = dict(k=k, ns=[w / (3 * k * n) for w in d], busy=busy)
	return out


def headline(cell):
	return median(cell["ns"])


def spread_ratio(cell):
	return max(cell["ns"]) / min(cell["ns"]) - 1


def versus(rc, jc):
	"""Even inside the noise band 1 + max(2 × spread, 2%); otherwise the faster side and its ratio."""
	r, j = headline(rc), headline(jc)
	if max(r, j) / min(r, j) < 1 + max(2 * spread_ratio(rc), 2 * spread_ratio(jc), 0.02):
		return "even"
	return f"rnx {j / r:.2f}× faster" if r < j else f"Julia {r / j:.2f}× faster"


def route_text(meta, kernel, n, cpus):
	engine, hook, active = meta["routes"][f"{kernel}-{n}-{cpus}"]
	require(engine == "rnx: engine=execution native-requested=on", engine)
	who = "participant" if hook == "TILE" else "job" if active == [1] else "workers"
	return f"{ROUTE[hook]}, {'/'.join(map(str, active))} {who}"


def cpu_label(cpus):
	return "1 CPU" if cpus == 1 else f"{cpus} CPUs"


def throttling(meta, data):
	"""Counter changes over the timed rounds. Every CPU repeats the package counter; HT siblings share a core counter."""
	before, after = meta["thermal"]["before"], meta["thermal"]["after"]
	delta = {cpu: {k: after[cpu][k] - before[cpu][k] for k in after[cpu]} for cpu in after}
	package = max(d["package_throttle_count"] for d in delta.values())
	core = max(d["core_throttle_count"] for d in delta.values())
	worst = max(data, key=lambda c: spread_ratio(data[c]))
	rnx = max(spread_ratio(v) for (c, *_), v in data.items() if c == "rnx")
	c, kernel, n, cpus = worst
	return (f"- Thermal throttle counters over the timed rounds: the package counter rose by {package:,} events and per-core counters by at most {core:,}. "
		f"All contenders and both CPU settings ran interleaved in every round. The widest spread between a cell's fastest and slowest round was "
		f"{100 * spread_ratio(data[worst]):.0f}% ({NAME[c]} {LABEL[kernel]} at {n // 10**6}M on {cpu_label(cpus)}), and for rnx {100 * rnx:.0f}%.")


def markdown(meta, data, date, png):
	rev = meta["rev"][:8]
	power = meta["power"]
	blas = {c: meta["julia_settings"][str(c)]["blas_threads"] for c in SETTINGS}
	lines = [
		f"# rnx vs Julia · {meta['host']} · {date}",
		"",
		f"Measured on {meta['host']} ({meta['cpu']}, package power limited to {power['long_term']:.0f} W long term and {power['short_term']:.0f} W short term) "
		f"with published rnx `{rev}` and Julia {meta['julia'].split()[-1]}. Every program ran twice: pinned to CPU 4 alone, and with CPUs 0–15. "
		"Julia ran in two styles. *Julia Base* is the one-line Base or LinearAlgebra call a Julia user writes first. "
		"*Julia tuned* is what a performance-minded user writes: `@inbounds @simd` loops, with one contiguous chunk per thread under `Threads.@threads :static` when there are 16 threads. "
		"rnx ran the same source in both settings. A witness build of the same commit reported every kernel's route at each size and CPU setting, and each route below comes from that report.",
		"",
		f"![rnx and Julia on 1 and 16 CPUs]({png})",
		"",
		"In one process, build arrays once and run `k` and `4k` passes. Each row reports the median over "
		f"{ROUNDS} shuffled rounds of `(t_4k - t_k) / (3k × n)`, so startup, input building and Julia's JIT compilation cancel. "
		"Each cell was sized so `t_4k - t_k >= max(0.6 s, setup)`, with runs capped near 10 s. The Julia program also runs 2 untimed passes before the timed ones. "
		"*CPUs busy* is child CPU time over wall time across the `3k` extra passes. *Spread* is the slowest round over the fastest. "
		"A result is *even* when the ratio is below 1 + max(2 × either spread, 2%).",
		"",
	]
	for cpus in SETTINGS:
		for n in SIZES:
			lines += [
				f"## {cpu_label(cpus)}, {n:,} f64 elements (median ns/element, lower is faster)",
				"",
				"| Kernel | rnx route | rnx | Julia Base | Julia tuned | rnx vs Julia Base | rnx vs Julia tuned | CPUs busy (rnx / Base / tuned) | Spread (rnx / Base / tuned) | Passes k (rnx / Base / tuned) |",
				"|---|---|---:|---:|---:|---|---|---:|---:|---:|",
			]
			for kernel in KERNELS:
				r, b, t = (data[c, kernel, n, cpus] for c in CONTENDERS)
				lines.append(f"| {LABEL[kernel]} | {route_text(meta, kernel, n, cpus)} | {headline(r):.3f} | {headline(b):.3f} | {headline(t):.3f} "
					f"| {versus(r, b)} | {versus(r, t)} "
					f"| {' / '.join(f'{median(v['busy']):.1f}' for v in (r, b, t))} "
					f"| {' / '.join(f'{100 * spread_ratio(v):.0f}%' for v in (r, b, t))} "
					f"| {' / '.join(str(v['k']) for v in (r, b, t))} |")
			lines.append("")
	lines += [
		"## Programs",
		"",
		"Both programs build `x[i] = (i·37 mod 64)·0.25 − 8` and, where needed, `y[i] = (i·11 mod 32)·0.5 − 8`, and print the same checksum as the Scala comparisons' programs. Every launch was checked against the closed-form checksum. The values are exact in f64, so the summation order cannot change them.",
		"",
		"| Kernel | rnx pass | Julia Base pass | Julia tuned pass (per chunk) |",
		"|---|---|---|---|",
		"| sum | `x.sum()` | `sum(x)` | `@inbounds @simd` loop `s += x[i]` |",
		"| dot | `x.dot(y)` | `dot(x, y)` (OpenBLAS) | `@inbounds @simd` loop `s += x[i] * y[i]` |",
		"| filtered sum | `x.iter().sum_if(\\|a\\| a > 0.0)` | `sum(v for v in x if v > 0.0)` | `@inbounds @simd` loop `s += ifelse(v > 0.0, v, 0.0)` |",
		"| axpy | loop `y[j] = y[j] + 0.5 * x[j]` | `y .+= 0.5 .* x` | `@inbounds @simd` loop `y[i] = y[i] + 0.5 * x[i]` |",
		"| fused | loop `z[j] = x[j] * y[j] + x[j]` | `z .= x .* y .+ x` | `@inbounds @simd` loop `z[i] = x[i] * y[i] + x[i]` |",
		"| cumsum | loop `acc += x[j]; c[j] = acc` | `cumsum!(z, x)` | chunk totals, their prefix, then each chunk scanned from its offset |",
		"",
		"Sources: [`scripts/julia_showdown/suite.py`](../scripts/julia_showdown/suite.py) writes the rnx programs with the 16-CPU Scala comparison's generator, and [`kernel.jl`](../scripts/julia_showdown/kernel.jl) is the Julia program. "
		f"Julia ran with `--startup-file=no --threads=T,0` (1 or 16 threads, no interactive thread) at its default optimization level, with a private empty depot. "
		f"OpenBLAS used {blas[1]} thread on CPU 4 alone and {blas[16]} threads with 16 CPUs.",
		"",
		"## Notes",
		"",
		"- rnx needs no threading code: the same program runs on 1 or 16 CPUs. Julia Base runs `sum`, broadcasts and `cumsum!` on one thread whatever the thread count; only `dot` reaches several threads, through OpenBLAS.",
		"- rnx's `x.sum()`, `x.dot(y)` and `sum_if` reduce in a fixed order that does not depend on the CPU count, so the result is bit-identical on 1 or 16 CPUs. Julia tuned's partial sums follow the thread count. These inputs are exact, so all checksums agree here.",
		"- rnx runs at most 8 workers. Julia tuned uses all 16 threads.",
		"- cumsum is a scan. Julia tuned runs a two-pass parallel scan. rnx at this commit runs the loop as a live writer with one participant.",
		throttling(meta, data),
		f"- The run took {meta['seconds']} s, including the checks and sizing. The run directory keeps `runs.jsonl` (sha256 `{meta['runs'][:16]}…`) and `meta.json` with file digests and versions.",
		"",
	]
	return "\n".join(lines)


def render(data, path, date, rev, julia):
	import matplotlib
	matplotlib.use("Agg")
	from matplotlib.figure import Figure
	from matplotlib.patches import Patch
	bg, panel, grid, ink, muted = "#070b12", "#0d1420", "#1c2636", "#e8eef6", "#93a3b8"
	# Validated for color-vision deficiency on the panel color, all pairs.
	color = {"rnx": "#3b9eff", "julia-base": "#e76624", "julia-tuned": "#00a888"}
	name = {"rnx": f"rnx {rev}", "julia-base": f"Julia {julia} · Base one-liners",
		"julia-tuned": f"Julia {julia} · @simd loops + Threads.@threads"}
	matplotlib.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
		"axes.labelcolor": muted, "xtick.color": muted, "ytick.color": muted})
	f = Figure(figsize=(16, 10), dpi=125, facecolor=bg)
	f.text(.052, .952, f"rnx and Julia   /   1 and 16 CPUs   /   {PNG_SIZE // 10**6}M elements", fontsize=26, weight="bold", va="center")
	f.text(.052, .902, f"Median ns per element   ·   lower is faster   ·   independent linear scales   ·   {ROUNDS} shuffled round{"s" * (ROUNDS != 1)}", fontsize=13, color=muted)
	f.text(.953, .95, f"OPTIPLEX   /   {date}   /   {rev}", ha="right", fontsize=11, color=muted)
	f.legend(handles=[Patch(color=color[c], label=name[c]) for c in CONTENDERS], loc="center left",
		bbox_to_anchor=(.045, .856), ncol=3, frameon=False, fontsize=12)
	width = .26
	for kernel, ax in zip(KERNELS, f.subplots(2, 3).flat):
		ax.set_facecolor(panel)
		ax.set_title(TITLE[kernel], loc="left", fontsize=13, weight="bold", pad=10, color=ink)
		for spine in ax.spines.values():
			spine.set_visible(False)
		ax.tick_params(length=0, pad=7)
		ax.grid(axis="y", color=grid, linewidth=.7)
		ax.set_axisbelow(True)
		ax.set_xticks(range(len(SETTINGS)), [cpu_label(c) for c in SETTINGS], fontsize=10)
		ax.set_yticks([])
		for i, cpus in enumerate(SETTINGS):
			for j, c in enumerate(CONTENDERS):
				x = i + (j - 1) * (width + .03)
				y = headline(data[c, kernel, PNG_SIZE, cpus])
				ax.bar(x, y, width=width, color=color[c])
				ax.annotate(f"{y:.3g}", (x, y), xytext=(0, 5), textcoords="offset points", ha="center", color=ink, fontsize=9.5)
		ax.margins(y=.25)
	f.subplots_adjust(left=.052, right=.95, top=.79, bottom=.12, hspace=.42, wspace=.09)
	f.text(.052, .055, "Process slopes (t_4k - t_k) / (3k·n). rnx runs the same program on 1 and 16 CPUs; Julia Base stays on one thread except OpenBLAS dot.", color=muted)
	f.text(.052, .03, "rnx runs at most 8 workers and cumsum as a one-participant live writer at this commit. Julia tuned cumsum is a two-pass parallel scan.", color=muted)
	f.savefig(path, facecolor=bg)


def main():
	p = argparse.ArgumentParser()
	p.add_argument("run", type=Path)
	p.add_argument("--date", required=True)
	p.add_argument("--md", type=Path, required=True)
	p.add_argument("--png", type=Path, required=True)
	args = p.parse_args()
	meta, rows = load(args.run)
	data = cells(meta, rows)
	args.md.write_text(markdown(meta, data, args.date, args.png.name))
	render(data, args.png, args.date, meta["rev"][:8], meta["julia"].split()[-1])


if __name__ == "__main__":
	main()
