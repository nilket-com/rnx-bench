"""Markdown table and PNG from one scala_multicore run directory (runs.jsonl and meta.json).

Needs matplotlib for the PNG; run it with the system python3.
"""
import argparse
import json
from pathlib import Path
from statistics import median

from suite import CONTENDERS, KERNELS, ROUNDS, SIZES, require, sha

LABEL = dict(sum="sum", dot="dot", filtered="filtered sum", axpy="axpy", fused="fused", cumsum="cumsum")
TITLE = dict(sum="Sum", dot="Dot", filtered="Filtered sum", axpy="AXPY in place", fused="Fused write", cumsum="Cumulative sum")
ROUTE = dict(RED="reduce", WRITE="parallel writer", TILE="live writer")


def load(run):
	meta = json.loads((run / "meta.json").read_text())
	require(sha(run / "runs.jsonl") == meta["runs"], "runs.jsonl does not match meta.json")
	rows = [json.loads(line) for line in (run / "runs.jsonl").read_text().splitlines()]
	require(all(r["exit"] == 0 for r in rows), "failed launch in runs.jsonl")
	return meta, rows


def cells(meta, rows):
	"""Per cell and round: ns per element and CPUs busy over the 3k extra passes."""
	timed = [r for r in rows if r["phase"] == "round"]
	require(len(timed) == 2 * ROUNDS * len(CONTENDERS) * len(KERNELS) * len(SIZES), len(timed))
	out = {}
	for c in CONTENDERS:
		for kernel in KERNELS:
			for n in SIZES:
				k = meta["counts"][f"{c}-{kernel}-{n}"]
				got = {}
				for r in timed:
					if (r["contender"], r["kernel"], r["n"]) == (c, kernel, n):
						require(r["passes"] in (k, 4 * k) and (r["round"], r["passes"]) not in got, r)
						got[r["round"], r["passes"]] = r
				require(len(got) == 2 * ROUNDS, (c, kernel, n))
				d = [(got[i, 4 * k]["wall_ns"] - got[i, k]["wall_ns"]) for i in range(ROUNDS)]
				busy = [(got[i, 4 * k]["cpu_ns"] - got[i, k]["cpu_ns"]) / w for i, w in enumerate(d)]
				out[c, kernel, n] = dict(k=k, ns=[w / (3 * k * n) for w in d], busy=busy)
	return out


def headline(cell):
	return median(cell["ns"])


def spread_ratio(cell):
	return max(cell["ns"]) / min(cell["ns"]) - 1


def spread(cell):
	return f"{100 * spread_ratio(cell):.0f}%"


def versions(meta):
	"""Scala, Scala CLI and JDK versions from the recorded version output."""
	scala = dict(line.split(": ", 1) for line in meta["scala"].splitlines() if ": " in line)
	jdk = meta["jdk"].splitlines()[0].split('"')[1]
	return f"Scala {scala['Scala version (default)']} (Scala CLI {scala['Scala code runner version']}) on Temurin OpenJDK {jdk}"


def throttling(meta, data):
	"""Counter changes over the timed rounds. Every CPU repeats the package counter; HT siblings share a core counter."""
	before, after = meta["thermal"]["before"], meta["thermal"]["after"]
	delta = {cpu: {k: after[cpu][k] - before[cpu][k] for k in after[cpu]} for cpu in after}
	package = max(d["package_throttle_count"] for d in delta.values())
	core = max(d["core_throttle_count"] for d in delta.values())
	cpus = sorted(int(c[3:]) for c, d in delta.items() if d["core_throttle_count"] == core)
	worst = max(data, key=lambda c: spread_ratio(data[c]))
	rnx = max(spread_ratio(v) for (c, _, _), v in data.items() if c == "rnx")
	return (f"- Thermal throttle counters over the timed rounds: the package counter rose by {package:,} events. "
		f"Per-core counters rose by at most {core:,} (CPUs {', '.join(map(str, cpus))}). Both programs ran interleaved in every round. "
		f"The widest spread between a cell's fastest and slowest round was {100 * spread_ratio(data[worst]):.0f}% ({dict(rnx='rnx', scala='Scala')[worst[0]]} {LABEL[worst[1]]} at {worst[2] // 10**6}M), "
		f"and for rnx {100 * rnx:.0f}%.")


def verdict(r, s):
	return f"rnx {s / r:.2f}× faster" if r < s else f"Scala {r / s:.2f}× faster"


def route_text(meta, kernel, n):
	engine, hook, active = meta["routes"][f"{kernel}-{n}"]
	require(engine == "rnx: engine=execution native-requested=on", engine)
	who = "participant" if hook == "TILE" else "workers"
	return f"{ROUTE[hook]}, {'/'.join(map(str, active))} {who}"


def markdown(meta, data, date, png):
	rev = meta["rev"][:8]
	power = meta["power"]
	lines = [
		f"# rnx vs Scala 3 on 16 CPUs · {meta['host']} · {date}",
		"",
		f"Measured on {meta['host']} ({meta['cpu']}, CPUs 0–15, package power limited to {power['long_term']:.0f} W long term and {power['short_term']:.0f} W short term) "
		f"with published rnx `{rev}` and {versions(meta)}. Both programs had all 16 CPUs. "
		"Scala runs each kernel on JDK parallel streams with the common ForkJoin pool (15 workers plus the calling thread), the multi-core route a Scala 3 program has without extra libraries. "
		"rnx ran its native multi-core paths; a witness build of the same commit reported every kernel's route at each size, and each route row below comes from that report.",
		"",
		f"![rnx and Scala 3 on 16 CPUs]({png})",
		"",
		"In one process, build arrays once and run `k` and `4k` passes. Each row reports the median over "
		f"{ROUNDS} shuffled rounds of `(t_4k - t_k) / (3k × n)`, so startup, input building and JVM JIT compilation cancel. "
		"Each cell was sized so `t_4k - t_k >= max(0.6 s, setup)`, with runs capped near 10 s. The Scala program also runs 8 untimed passes before the timed ones. "
		"*CPUs busy* is child CPU time over wall time across the `3k` extra passes. *Spread* is the slowest round over the fastest.",
		"",
	]
	for n in SIZES:
		lines += [
			f"## {n:,} f64 elements (median ns/element, lower is faster)",
			"",
			"| Kernel | rnx route | rnx | Scala | Result | CPUs busy (rnx / Scala) | Spread (rnx / Scala) | Passes rnx (k, 4k) | Passes Scala (k, 4k) |",
			"|---|---|---:|---:|---|---:|---:|---|---|",
		]
		for kernel in KERNELS:
			r, s = data["rnx", kernel, n], data["scala", kernel, n]
			lines.append(f"| {LABEL[kernel]} | {route_text(meta, kernel, n)} | {headline(r):.3f} | {headline(s):.3f} | {verdict(headline(r), headline(s))} "
				f"| {median(r['busy']):.1f} / {median(s['busy']):.1f} | {spread(r)} / {spread(s)} | {r['k']}, {4 * r['k']} | {s['k']}, {4 * s['k']} |")
		lines.append("")
	lines += [
		"## Programs",
		"",
		"Both programs build `x[i] = (i·37 mod 64)·0.25 − 8` and, where needed, `y[i] = (i·11 mod 32)·0.5 − 8`, and print the same checksum as the single-CPU comparison's programs. Every launch was checked against the closed-form checksum. The values are exact in f64, so the summation order cannot change them.",
		"",
		"| Kernel | rnx pass | Scala pass |",
		"|---|---|---|",
		"| sum | `x.sum()` | `Arrays.stream(x).parallel().sum()` |",
		"| dot | `x.dot(y)` | `IntStream.range(0, n).parallel().mapToDouble(j => x(j) * y(j)).sum()` |",
		"| filtered sum | `x.iter().sum_if(\\|a\\| a > 0.0)` | `Arrays.stream(x).parallel().filter(v => v > 0.0).sum()` |",
		"| axpy | loop `y[j] = y[j] + 0.5 * x[j]` | `IntStream.range(0, n).parallel().forEach(j => y(j) = y(j) + 0.5 * x(j))` |",
		"| fused | loop `z[j] = x[j] * y[j] + x[j]` | `IntStream.range(0, n).parallel().forEach(j => z(j) = x(j) * y(j) + x(j))` |",
		"| cumsum | loop `acc += x[j]; c[j] = acc` | `System.arraycopy` then `Arrays.parallelPrefix(z, _ + _)` |",
		"",
		"Sources: [`scripts/scala_multicore/suite.py`](../scripts/scala_multicore/suite.py) writes the rnx programs, and [`ParKernel.scala`](../scripts/scala_multicore/ParKernel.scala) is the Scala program.",
		"",
		"## Notes",
		"",
		"- The single-CPU comparison's sum, dot and filtered loops reduce in source order, which rnx keeps on one core by design. These runs use the array terminals that rnx runs on several cores.",
		"- rnx runs at most 8 workers. The JDK pool uses up to 16 threads.",
		"- cumsum is a scan. Scala uses the JDK's parallel prefix. rnx at this commit runs the loop as a live writer with one participant.",
		throttling(meta, data),
		f"- The run took {meta['seconds']} s, including the build, checks and sizing. The run directory keeps `runs.jsonl` (sha256 `{meta['runs'][:16]}…`) and `meta.json` with file digests and versions.",
		"",
	]
	return "\n".join(lines)


def render(data, path, date, rev):
	import matplotlib
	matplotlib.use("Agg")
	from matplotlib.figure import Figure
	from matplotlib.patches import Patch
	bg, panel, grid, ink, muted = "#070b12", "#0d1420", "#1c2636", "#e8eef6", "#93a3b8"
	color = dict(rnx="#3b9eff", scala="#e06c75")
	name = dict(rnx=f"rnx {rev}", scala="Scala 3 · JDK parallel streams")
	matplotlib.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink,
		"axes.labelcolor": muted, "xtick.color": muted, "ytick.color": muted})
	f = Figure(figsize=(16, 10), dpi=125, facecolor=bg)
	f.text(.052, .952, "rnx and Scala 3   /   16 CPUs   /   six kernels", fontsize=26, weight="bold", va="center")
	f.text(.052, .902, f"Median ns per element   ·   lower is faster   ·   independent linear scales   ·   {ROUNDS} shuffled rounds", fontsize=13, color=muted)
	f.text(.953, .95, f"OPTIPLEX   /   {date}   /   {rev}", ha="right", fontsize=11, color=muted)
	f.legend(handles=[Patch(color=color[c], label=name[c]) for c in CONTENDERS], loc="center left",
		bbox_to_anchor=(.045, .856), ncol=2, frameon=False, fontsize=12)
	for kernel, ax in zip(KERNELS, f.subplots(2, 3).flat):
		ax.set_facecolor(panel)
		ax.set_title(TITLE[kernel], loc="left", fontsize=13, weight="bold", pad=10, color=ink)
		for spine in ax.spines.values():
			spine.set_visible(False)
		ax.tick_params(length=0, pad=7)
		ax.grid(axis="y", color=grid, linewidth=.7)
		ax.set_axisbelow(True)
		ax.set_xticks(range(len(SIZES)), [f"{n // 10**6}M elements" for n in SIZES], fontsize=10)
		ax.set_yticks([])
		for c, offset in (("rnx", -.19), ("scala", .19)):
			for i, n in enumerate(SIZES):
				y = headline(data[c, kernel, n])
				ax.bar(i + offset, y, width=.34, color=color[c])
				ax.annotate(f"{y:.3g}", (i + offset, y), xytext=(0, 5), textcoords="offset points", ha="center", color=ink, fontsize=10)
		ax.margins(y=.25)
	f.subplots_adjust(left=.052, right=.95, top=.79, bottom=.12, hspace=.42, wspace=.09)
	f.text(.052, .055, "Process slopes (t_4k - t_k) / (3k·n) with all 16 CPUs available. rnx sum, dot and filtered sum use x.sum(), x.dot(y) and sum_if.", color=muted)
	f.text(.052, .03, "Scala cumsum uses the JDK parallel prefix. rnx runs cumsum as a one-participant live writer at this commit.", color=muted)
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
	render(data, args.png, args.date, meta["rev"][:8])


if __name__ == "__main__":
	main()
