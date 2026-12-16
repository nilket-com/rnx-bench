#!/usr/bin/env python3
"""Render the 16:9 Twitter graphic for the rnx vs Scala 3 comparison.

	python3 render_rnx_vs_scala.py REPORT.md OUT.png

Three sections on a 1600x900 dark canvas styled like scripts/render_matrix_graphic.py:
	1. Light scripts (source to exit, ms, log scale)
	2. Kernel throughput (10M f64 crumble k/4k slope, ns/element, log scale)
	3. Build 100M f64 array + one pass (source to exit, ms, log scale, with build-only control)

Every figure, version, engine status, and 4-CPU sensitivity delta is read
directly from the markdown report; nothing is typed by hand.
"""
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle

SURFACE = "#070b12"
PANEL = "#0d1420"
PANEL_ALT = "#0a111c"
GRID = "#1c2636"
INK = "#e8eef6"
MUTED = "#93a3b8"
FAINT = "#5c6b80"
ACCENT = "#3b9eff"
SCALA_WARM = "#e06c75"
SCALA_COLD = "#8e5563"
NEUTRAL = "#5f6f84"
BEST = "#f2b84b"
SANS = "DejaVu Sans"
MONO = "DejaVu Sans Mono"


def table_after(md: str, prefix: str) -> list[list[str]]:
	lines = md.splitlines()
	start = next(i for i, line in enumerate(lines) if line.strip().startswith(prefix))
	rows: list[list[str]] = []
	for line in lines[start + 1 :]:
		if line.startswith("|"):
			cells = [c.strip() for c in line.strip().strip("|").split("|")]
			if not set(cells[0]) <= set("-: "):
				rows.append(cells)
		elif rows:
			break
	assert rows, f"missing table after {prefix!r}"
	return rows


def num(text: str) -> float:
	return float(text.replace(",", ""))


def fmt_ms(v: float) -> str:
	if v >= 1000.0:
		return f"{v:,.0f}"
	if v >= 100.0:
		return f"{v:.0f}"
	if v >= 10.0:
		return f"{v:.1f}"
	return f"{v:.2f}"


def fmt_compact(v: float) -> str:
	if v >= 1000.0:
		return f"{v / 1000.0:.2f} s"
	if v >= 100.0:
		return f"{v:.0f} ms"
	if v >= 10.0:
		return f"{v:.1f} ms"
	return f"{v:.2f} ms"


def fmt_ns(v: float) -> str:
	if v >= 10.0:
		return f"{v:.2f}"
	return f"{v:.3f}"


def fmt_x(r: float) -> str:
	if r >= 10.0:
		return f"{r:.0f}×"
	return f"{r:.1f}×"


def parse_report(md: str) -> dict:
	title = md.splitlines()[0]
	date = re.search(r"(\d{4}-\d{2}-\d{2})", title).group(1)
	host_m = re.search(r"- \*\*Host\*\*: `([^`]+)` \(`([^`]+)`", md)
	host, cpu_model = host_m.group(1), host_m.group(2)
	cpu_pin = re.search(r"pinned to CPU (\d+)", md).group(1)
	rnx_rev = re.search(r"published rnx `([0-9a-f]{8})`", md).group(1)
	scala_m = re.search(r"Scala code runner version: ([0-9.]+) / Scala version \(default\): ([0-9.]+)", md)
	cli_ver, scala_ver = scala_m.group(1), scala_m.group(2)
	jdk_m = re.search(r'openjdk version "([^"]+)"', md)
	jdk_ver = f"OpenJDK {jdk_m.group(1)}"
	sens_m = re.search(r"## JVM 4-CPU sensitivity check \(([^)]+) vs CPU \d+\)", md)
	sens_cpus = sens_m.group(1)
	crumble_m = re.search(r"## Kernel throughput: ([0-9,]+) f64 elements", md)
	crumble_n = crumble_m.group(1)
	light_n = re.search(r"## Light scripts:.*?\n\nMedian of (\d+) shuffled samples", md, re.S).group(1)
	heavy_n = re.search(r"## Build 100M f64 array \+ one pass:.*?\n\nMedian of (\d+) shuffled samples", md, re.S).group(1)
	crumble_rounds = re.search(r"report the median over (\d+) shuffled rounds", md).group(1)

	def parse_e2e_table(heading: str) -> list[dict]:
		tbl = table_after(md, heading)
		out = []
		for r in tbl[1:]:
			out.append(
				{
					"label": r[0],
					"engine": r[1],
					"rnx": num(r[2]),
					"warm": num(r[3]),
					"cold": num(r[4]),
					"jar": num(r[5]),
				}
			)
		return out

	light = parse_e2e_table("## Light scripts:")
	heavy = parse_e2e_table("## Build 100M f64 array + one pass:")

	tp_tbl = table_after(md, "## Kernel throughput:")
	throughput = []
	for r in tp_tbl[1:]:
		throughput.append(
			{
				"label": r[0],
				"engine": r[1],
				"rnx": num(r[2]),
				"scala": num(r[3]),
				"factor": r[4].split()[-2],
			}
		)

	sens_e2e_tbl = table_after(md, "### End-to-end (median ms)")
	sens_e2e = {}
	for r in sens_e2e_tbl[1:]:
		sens_e2e[r[0]] = {
			"warm_1": num(r[1]),
			"warm_4": num(r[2]),
			"cold_1": num(r[3]),
			"cold_4": num(r[4]),
			"jar_1": num(r[5]),
			"jar_4": num(r[6]),
		}

	sens_tp_tbl = table_after(md, "### Kernel throughput (Scala steady-state JIT")
	sens_tp = {}
	for r in sens_tp_tbl[1:]:
		sens_tp[r[0]] = {"jit_1": num(r[1]), "jit_4": num(r[2])}

	all_engines = [r["engine"] for r in light + heavy + throughput]
	all_native = all("execution" in e for e in all_engines)

	return {
		"date": date,
		"host": host,
		"cpu_model": cpu_model,
		"cpu_pin": cpu_pin,
		"sens_cpus": sens_cpus,
		"rnx_rev": rnx_rev,
		"scala_ver": scala_ver,
		"cli_ver": cli_ver,
		"jdk_ver": jdk_ver,
		"light_n": light_n,
		"heavy_n": heavy_n,
		"crumble_n": crumble_n,
		"crumble_rounds": crumble_rounds,
		"light": light,
		"heavy": heavy,
		"throughput": throughput,
		"sens_e2e": sens_e2e,
		"sens_tp": sens_tp,
		"all_native": all_native,
	}


def main(report: Path, out: Path) -> None:
	d = parse_report(report.read_text())
	light = d["light"]
	heavy = d["heavy"]
	tp = d["throughput"]

	W, H = 1600, 900
	fig = Figure(figsize=(W / 100, H / 100), dpi=100, facecolor=SURFACE)
	ax = fig.add_axes([0, 0, 1, 1])
	ax.set_xlim(0, W)
	ax.set_ylim(H, 0)
	ax.axis("off")

	def text(x, y, s, size=10.5, color=INK, weight="normal", family=SANS, ha="left"):
		ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, family=family, ha=ha, va="baseline")

	def rect(x, y, w, h, color, radius=0.0, z=1):
		if radius:
			ax.add_patch(
				FancyBboxPatch(
					(x, y),
					w,
					h,
					boxstyle=f"round,pad=0,rounding_size={radius}",
					fc=color,
					ec="none",
					zorder=z,
				)
			)
		else:
			ax.add_patch(Rectangle((x, y), w, h, fc=color, ec="none", zorder=z))

	L, R = 42, W - 42

	# Header.
	rect(L, 16, R - L, 1.5, GRID)
	rect(L, 15, 110, 3.5, ACCENT)
	text(L, 54, "rnx vs Scala 3", 27, weight="bold")
	text(
		L,
		77,
		f"Light scripts, 10M f64 kernel throughput (crumble slope), and 100M array build + pass  ·  {d['host']}, CPU {d['cpu_pin']}  ·  {d['date']}",
		11,
		MUTED,
	)
	text(R, 46, f"rnx {d['rnx_rev']}  ·  Scala {d['scala_ver']}", 14.5, ACCENT, weight="bold", family=MONO, ha="right")
	text(R, 68, f"Scala CLI {d['cli_ver']}  ·  {d['jdk_ver']}", 10, MUTED, family=MONO, ha="right")

	# Three honest headline tiles derived solely from report figures.
	light_ratios = [r["warm"] / r["rnx"] for r in light]
	p42 = next(r for r in light if r["label"] == "Print 42")
	tile1 = (
		ACCENT,
		f"rnx {fmt_x(min(light_ratios))}–{fmt_x(max(light_ratios))} faster",
		"light scripts vs scala run warm",
		f"Print 42: {fmt_compact(p42['rnx'])} rnx vs {fmt_compact(p42['warm'])} warm ({fmt_compact(p42['cold'])} cold)",
	)

	rnx_tp_wins = [r for r in tp if r["rnx"] < r["scala"]]
	scala_tp_wins = [r for r in tp if r["scala"] < r["rnx"]]
	# The report computes each factor from unrounded medians; the rounded table cells can disagree in the last digit.
	best = []
	if rnx_tp_wins:
		r = max(rnx_tp_wins, key=lambda r: num(r["factor"].rstrip("×")))
		best.append(f"rnx best: {r['label']} {r['factor']}")
	if scala_tp_wins:
		r = max(scala_tp_wins, key=lambda r: num(r["factor"].rstrip("×")))
		best.append(f"Scala best: {r['label']} {r['factor']}")
	if len(rnx_tp_wins) == len(tp):
		tp_big = f"rnx wins {len(tp)}/{len(tp)} kernels"
		tp_col = ACCENT
	elif len(scala_tp_wins) == len(tp):
		tp_big = f"Scala JIT wins {len(tp)}/{len(tp)}"
		tp_col = SCALA_WARM
	else:
		tp_big = f"Split {len(rnx_tp_wins)}–{len(scala_tp_wins)} vs C2 JIT"
		tp_col = BEST
	tile2 = (
		tp_col,
		tp_big,
		"10M f64 steady-state kernel throughput",
		"  ·  ".join(best),
	)

	b100 = next(r for r in heavy if r["label"] == "100M build only")
	build_ratio = b100["rnx"] / b100["warm"]
	rnx_build_faster = build_ratio < 1.0
	tile3 = (
		ACCENT if rnx_build_faster else SCALA_WARM,
		f"rnx {fmt_x(1.0 / build_ratio)} faster build" if rnx_build_faster else f"Scala {fmt_x(build_ratio)} faster build",
		"100M f64 array construction" if rnx_build_faster else "100M f64 array construction gap",
		f"build only: {fmt_compact(b100['rnx'])} rnx ({'Array::filled' if any(r['label'] == '100M build via Vec' for r in heavy) else 'boxed Vec'}) vs {fmt_compact(b100['warm'])} scala warm",
	)

	tw = (R - L - 2 * 18) / 3
	for i, (bar_c, big, label, sub) in enumerate([tile1, tile2, tile3]):
		x = L + i * (tw + 18)
		rect(x, 92, tw, 88, PANEL, radius=6)
		rect(x, 92, 4.5, 88, bar_c)
		text(x + 20, 132, big, 21, bar_c, weight="bold")
		text(x + 20, 153, label, 11, INK, weight="bold")
		text(x + 20, 171, sub, 9.2, MUTED)

	# Shared 4-lane legend strip above the two-column body.
	ly = 202
	legend = [
		("rnx (native)", ACCENT, 126),
		("scala run (warm, Bloop)", SCALA_WARM, 200),
		("scala run (cold, no server)", SCALA_COLD, 214),
		("java -jar* (prebuilt)", NEUTRAL, 166),
	]
	lx = L
	for name, col, item_w in legend:
		rect(lx, ly - 10, 11, 11, col, radius=2)
		text(lx + 16, ly, name, 9.8, INK if col == ACCENT else MUTED, weight="bold" if col == ACCENT else "normal")
		lx += item_w
	text(
		R,
		ly,
		"★ fastest from source (sections 1 & 3, excludes *java -jar)  ·  ★ faster kernel (section 2)",
		9.4,
		BEST,
		family=MONO,
		ha="right",
	)

	# Two-column geometry.
	col_gap = 26
	col_w = (R - L - col_gap) / 2
	L1, R1 = L, L + col_w
	L2, R2 = L1 + col_w + col_gap, R

	def draw_e2e_section(
		x0: float,
		x1: float,
		y_top: float,
		title: str,
		subtitle: str,
		rows: list[dict],
		lo_ms: float,
		hi_ms: float,
		ticks: list[tuple[float, str]],
		rh: float,
		name_w: float = 136,
		highlight_first: bool = False,
	) -> float:
		text(x0, y_top, title, 13.5, INK, weight="bold")
		text(x0, y_top + 17, subtitle, 8.8, ACCENT, family=MONO)
		hy = y_top + 26
		rect(x0, hy, x1 - x0, 1.5, ACCENT)
		rect(x0, hy + 1.5, x1 - x0, 23, PANEL)

		nums_w = 272
		bx = x0 + name_w
		bw = (x1 - x0) - name_w - nums_w - 14
		c_jar = x1 - 8
		c_cold = c_jar - 68
		c_warm = c_cold - 68
		c_rnx = c_warm - 68

		text(x0 + 8, hy + 17, "Workload", 9.2, MUTED, weight="bold")
		text(bx, hy + 17, "Log-scale ms", 9.2, MUTED, weight="bold")
		text(c_rnx, hy + 17, "rnx", 9.2, ACCENT, weight="bold", family=MONO, ha="right")
		text(c_warm, hy + 17, "warm", 9.2, SCALA_WARM, weight="bold", family=MONO, ha="right")
		text(c_cold, hy + 17, "cold", 9.2, MUTED, weight="bold", family=MONO, ha="right")
		text(c_jar, hy + 17, "jar*", 9.2, MUTED, weight="bold", family=MONO, ha="right")

		lo, hi = math.log10(lo_ms), math.log10(hi_ms)

		def x_of(v: float) -> float:
			frac = max(0.02, min(1.0, (math.log10(max(v, lo_ms)) - lo) / (hi - lo)))
			return bw * frac

		y = hy + 25
		grid_top = y
		for idx, r in enumerate(rows):
			is_ctrl = highlight_first and idx == 0
			if is_ctrl:
				rect(x0, y, x1 - x0, rh, "#131b2b", z=0.2)
				rect(x0, y, 3.5, rh, BEST, z=0.5)
			elif idx % 2 == 0:
				rect(x0, y, x1 - x0, rh, PANEL_ALT, z=0.2)
			rect(x0, y + rh - 1, x1 - x0, 1, BEST if is_ctrl else GRID, z=0.6)

			lbl_y = y + rh * 0.58 if not is_ctrl else y + rh * 0.44
			text(x0 + 10, lbl_y, r["label"], 10.0, BEST if is_ctrl else INK, weight="bold")
			if is_ctrl:
				text(x0 + 10, y + rh * 0.78, "fill only (control)", 8.0, MUTED, family=MONO)

			bar_h = 5.8
			bar_step = (rh - 10) / 4.0
			by = y + 5 + (bar_step - bar_h) / 2.0
			for val, col in [
				(r["rnx"], ACCENT),
				(r["warm"], SCALA_WARM),
				(r["cold"], SCALA_COLD),
				(r["jar"], NEUTRAL),
			]:
				rect(bx, by, bw, bar_h, "#0b111b", radius=1.2, z=1)
				rect(bx, by, x_of(val), bar_h, col, radius=1.2, z=2)
				by += bar_step

			best_src = min(r["rnx"], r["warm"], r["cold"])
			num_y = y + rh * 0.60
			for cx, val, col, is_src in [
				(c_rnx, r["rnx"], ACCENT, True),
				(c_warm, r["warm"], SCALA_WARM, True),
				(c_cold, r["cold"], MUTED, True),
				(c_jar, r["jar"], MUTED, False),
			]:
				win = is_src and val == best_src
				lbl = (f"★{fmt_ms(val)}" if win else fmt_ms(val))
				txt_col = BEST if win else (INK if col == ACCENT else MUTED)
				text(cx, num_y, lbl, 9.4, txt_col, weight="bold" if win else "normal", family=MONO, ha="right")

			y += rh

		grid_bot = y
		for tv, tl in ticks:
			tx = bx + bw * (math.log10(tv) - lo) / (hi - lo)
			rect(tx, grid_top, 1, grid_bot - grid_top, GRID, z=0.8)
			text(tx, grid_bot + 13, tl, 8.5, FAINT, family=MONO, ha="center")
		return grid_bot + 18

	# Section 1 (top-left): Light scripts.
	y_after_light = draw_e2e_section(
		L1,
		R1,
		234,
		"1. Light scripts  ·  source to exit",
		f"median of {d['light_n']} samples (ms)   ↓ lower is faster   log scale",
		light,
		lo_ms=1.0,
		hi_ms=4000.0,
		ticks=[(1, "1"), (10, "10"), (100, "100"), (1000, "1s")],
		rh=41,
		highlight_first=False,
	)

	# Section 2 (bottom-left): Kernel throughput (10M f64, crumble k/4k slope).
	tp_top = y_after_light + 22
	text(L1, tp_top, f"2. Kernel throughput  ·  {d['crumble_n']} f64, crumble slope", 13.5, INK, weight="bold")
	text(
		L1,
		tp_top + 17,
		f"median of {d['crumble_rounds']} rounds (ns/elem, k vs 4k passes; build & JIT cancel)   ↓ lower is faster",
		8.6,
		ACCENT,
		family=MONO,
	)
	hy2 = tp_top + 26
	rect(L1, hy2, R1 - L1, 1.5, ACCENT)
	rect(L1, hy2 + 1.5, R1 - L1, 23, PANEL)

	name_w2 = 122
	nums_w2 = 224
	bx2 = L1 + name_w2
	bw2 = (R1 - L1) - name_w2 - nums_w2 - 14
	c_ratio = R1 - 8
	c_sc_tp = c_ratio - 82
	c_rn_tp = c_sc_tp - 72

	text(L1 + 8, hy2 + 17, "Kernel", 9.2, MUTED, weight="bold")
	text(bx2, hy2 + 17, "Log-scale ns/element (rnx vs C2 JIT)", 9.2, MUTED, weight="bold")
	text(c_rn_tp, hy2 + 17, "rnx", 9.2, ACCENT, weight="bold", family=MONO, ha="right")
	text(c_sc_tp, hy2 + 17, "Scala*", 9.2, SCALA_WARM, weight="bold", family=MONO, ha="right")
	text(c_ratio, hy2 + 17, "winner", 9.2, MUTED, weight="bold", family=MONO, ha="right")

	lo2, hi2 = math.log10(0.2), math.log10(3.0)

	def x_of2(v: float) -> float:
		frac = max(0.02, min(1.0, (math.log10(max(v, 0.2)) - lo2) / (hi2 - lo2)))
		return bw2 * frac

	rh2 = 40
	y2 = hy2 + 25
	g2_top = y2
	for idx, r in enumerate(tp):
		if idx % 2 == 0:
			rect(L1, y2, R1 - L1, rh2, PANEL_ALT, z=0.2)
		rect(L1, y2 + rh2 - 1, R1 - L1, 1, GRID, z=0.6)
		text(L1 + 10, y2 + rh2 * 0.60, r["label"], 10.2, INK, weight="bold")

		# Two crisp bars: rnx native (ACCENT) and Scala steady-state JIT (SCALA_WARM).
		rect(bx2, y2 + 8, bw2, 9.5, "#0b111b", radius=1.8, z=1)
		rect(bx2, y2 + 8, x_of2(r["rnx"]), 9.5, ACCENT, radius=1.8, z=2)
		rect(bx2, y2 + 21, bw2, 9.5, "#0b111b", radius=1.8, z=1)
		rect(bx2, y2 + 21, x_of2(r["scala"]), 9.5, SCALA_WARM, radius=1.8, z=2)

		rnx_win = r["rnx"] < r["scala"]
		rn_lbl = f"★{fmt_ns(r['rnx'])}" if rnx_win else fmt_ns(r["rnx"])
		sc_lbl = f"★{fmt_ns(r['scala'])}" if not rnx_win else fmt_ns(r["scala"])
		text(c_rn_tp, y2 + rh2 * 0.60, rn_lbl, 9.5, BEST if rnx_win else INK, weight="bold" if rnx_win else "normal", family=MONO, ha="right")
		text(c_sc_tp, y2 + rh2 * 0.60, sc_lbl, 9.5, BEST if not rnx_win else MUTED, weight="bold" if not rnx_win else "normal", family=MONO, ha="right")
		if rnx_win:
			text(c_ratio, y2 + rh2 * 0.60, f"rnx {r['factor']}", 9.0, ACCENT, weight="bold", family=MONO, ha="right")
		else:
			text(c_ratio, y2 + rh2 * 0.60, f"JIT {r['factor']}", 9.0, SCALA_WARM, weight="bold", family=MONO, ha="right")
		y2 += rh2

	g2_bot = y2
	for tv, tl in [(0.2, "0.2"), (0.5, "0.5"), (1.0, "1.0"), (2.0, "2.0"), (3.0, "3.0 ns")]:
		tx = bx2 + bw2 * (math.log10(tv) - lo2) / (hi2 - lo2)
		rect(tx, g2_top, 1, g2_bot - g2_top, GRID, z=0.8)
		text(tx, g2_bot + 13, tl, 8.5, FAINT, family=MONO, ha="center")

	# Section 3 (right column): Build 100M f64 array + one pass.
	y_after_heavy = draw_e2e_section(
		L2,
		R2,
		234,
		"3. Build 100M f64 array + one pass  ·  source to exit",
		f"median of {d['heavy_n']} samples (ms)   generation included   ↓ lower is faster",
		heavy,
		lo_ms=100.0,
		hi_ms=30000.0,
		ticks=[(100, "100"), (300, "300"), (1000, "1s"), (3000, "3s"), (10000, "10s"), (30000, "30s")],
		rh=343 // len(heavy),
		name_w=160,
		highlight_first=True,
	)

	# Bottom-right diagnostic card: why build dominates + 4-CPU JVM sensitivity summary.
	card_y = y_after_heavy + 16
	card_h = (g2_bot + 16) - card_y
	rect(L2, card_y, R2 - L2, card_h, PANEL, radius=6)
	rect(L2, card_y, 3.5, card_h, NEUTRAL)

	sens_e2e = d["sens_e2e"]
	sens_tp = d["sens_tp"]
	wl = [sens_e2e[r["label"]]["warm_1"] / sens_e2e[r["label"]]["warm_4"] for r in light]
	wh = [sens_e2e[r["label"]]["warm_1"] / sens_e2e[r["label"]]["warm_4"] for r in heavy]
	cl = [sens_e2e[r["label"]]["cold_1"] / sens_e2e[r["label"]]["cold_4"] for r in light]
	tp_s = [sens_tp[r["label"]]["jit_1"] / sens_tp[r["label"]]["jit_4"] for r in tp]
	tp_flips = [r["label"] for r in tp if (r["rnx"] < r["scala"]) != (r["rnx"] < sens_tp[r["label"]]["jit_4"])]
	e2e_flips = [
		r["label"]
		for r in light + heavy
		for lane in ("warm", "cold")
		if (r["rnx"] < r[lane]) != (r["rnx"] < sens_e2e[r["label"]][f"{lane}_4"])
	]
	if e2e_flips:
		sys.exit(f"an end-to-end winner flips on 4 CPUs; the card has no line for it: {e2e_flips}")
	flip_note = f"4-CPU JIT beats rnx on {', '.join(tp_flips)}" if tp_flips else "1-CPU pinning does not flip the outcome"
	slope_line = f"  steady-state JIT 10M slopes: {min(tp_s):.2f}–{max(tp_s):.2f}×  ({flip_note})"
	# The card fits 96 monospace characters at this size.
	if len(slope_line) > 96:
		sys.exit(f"the sensitivity line overflows the card: {slope_line!r}")
	sum100 = next(r for r in heavy if r["label"] == "100M sum")
	build_pct = 100.0 * b100["rnx"] / sum100["rnx"]

	text(L2 + 16, card_y + 23, "Why section 3 differs from section 2  &  4-CPU JVM sensitivity check", 10.2, INK, weight="bold")
	text(
		L2 + 16,
		card_y + 44,
		f"• Build dominates rnx end-to-end: 100M build only ({fmt_compact(b100['rnx'])}) is {build_pct:.0f}% of 100M sum ({fmt_compact(sum100['rnx'])}).",
		9.1,
		MUTED,
	)
	text(
		L2 + 16,
		card_y + 62,
		(
			# Timing alone does not show which route a loop took, so the card names none.
			f"  At rnx {d['rnx_rev']}, each input is Array::filled(n, 0.0), then x[i] = …, as Scala fills new Array[Double]."
			if any(r["label"] == "100M build via Vec" for r in heavy)
			else f"  At rnx {d['rnx_rev']}, std::num::Array has no packed constructor; inputs fill a boxed Vec first."
		),
		8.9,
		FAINT,
	)
	text(
		L2 + 16,
		card_y + 84,
		f"• 4-CPU JVM check ({d['sens_cpus']} vs CPU {d['cpu_pin']}, Bloop restarted on {d['sens_cpus']}):",
		9.1,
		MUTED,
	)
	text(
		L2 + 16,
		card_y + 103,
		f"  scala warm: {min(wl):.2f}–{max(wl):.2f}× (light), {min(wh):.2f}–{max(wh):.2f}× (100M)  ·  cold: {min(cl):.2f}–{max(cl):.2f}× (light)",
		8.8,
		INK,
		family=MONO,
	)
	text(
		L2 + 16,
		card_y + 122,
		slope_line,
		8.8,
		INK,
		family=MONO,
	)

	# Footer.
	fy = 824
	rect(L, fy, R - L, 1, GRID)
	eng_line = (
		"Every rnx row ran on the execution engine, native on."
		if d["all_native"]
		else "Some rnx rows fell back off execution; see report."
	)
	text(
		L,
		fy + 19,
		f"Host: {d['host']} ({d['cpu_model']})  ·  Pinned: CPU {d['cpu_pin']} (all lanes + Bloop)  ·  {eng_line} Every output checked equal.",
		9.4,
		MUTED,
	)
	text(
		L,
		fy + 37,
		f"Versions: rnx {d['rnx_rev']} (published main)  ·  Scala {d['scala_ver']} / Scala CLI {d['cli_ver']}  ·  {d['jdk_ver']}  ·  Report: {report.as_posix()}",
		9.4,
		MUTED,
	)
	text(
		L,
		fy + 55,
		"Lanes: rnx run; scala run warm (persistent Bloop compile server); scala run cold (--server=false, fresh cache); *java -jar prebuilt assembly (excludes compile; steady-state JIT in §2).",
		8.9,
		FAINT,
	)

	fig.savefig(out, facecolor=SURFACE)


if __name__ == "__main__":
	main(Path(sys.argv[1]), Path(sys.argv[2]))
