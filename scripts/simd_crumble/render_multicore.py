#!/usr/bin/env python3
"""Render the multi-core sum and dot graphic from a dated multicore.py report.

	python3 render_multicore.py REPORT.md OUT.png

The image draws only figures read from the report; nothing is typed in by hand.
"""
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_graphic import ACCENT, BEST, GRID, INK, MONO, MUTED, NEUTRAL, PANEL, SANS, SURFACE, table_after, number
from matplotlib.patches import FancyBboxPatch, Rectangle

SIZES = [("10,000,000", "10M"), ("100,000,000", "100M")]


def fmt(v: float) -> str:
	"""Three decimals below 1, so near ties stay distinguishable."""
	return f"{v:.3f}" if v < 1 else f"{v:.2f}"
KERNELS = [("sum", "x.sum()"), ("dot", "x.dot(y)")]


def main(report: Path, out: Path) -> None:
	md = report.read_text()
	title = md.splitlines()[0]
	date = re.search(r"(\d{4}-\d{2}-\d{2})", title).group(1)
	commit = re.search(r"`([0-9a-f]{8})`", title).group(1)
	host = re.search(r"^Host (\w+),", md, re.M).group(1)
	logical = re.search(r"\((\d+) logical CPUs\)", md).group(1)
	rounds = re.search(r"median over (\d+) rounds", md).group(1)
	tables = {}
	for size, _ in SIZES:
		rows = table_after(md, f"## {size} elements")
		head = rows[0]
		tables[size] = {r[0]: {k: number(r[head.index(k)]) for k, _ in KERNELS} for r in rows[1:]}

	W = 1040
	fig = Figure(figsize=(W / 100, 10), dpi=200, facecolor=SURFACE)
	ax = fig.add_axes([0, 0, 1, 1])
	ax.set_xlim(0, W)
	ax.axis("off")

	def text(x, y, s, size=11, color=INK, weight="normal", family=SANS, ha="left"):
		ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, family=family, ha=ha, va="baseline")

	def rect(x, y, w, h, color, radius=0.0, z=1):
		if radius:
			ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", fc=color, ec="none", zorder=z))
		else:
			ax.add_patch(Rectangle((x, y), w, h, fc=color, ec="none", zorder=z))

	def outline(x, y, w, h, color):
		ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=5", fc="none", ec=color, lw=1.1, zorder=1.5))

	L, R = 40, W - 40
	rect(L, 22, R - L, 1.5, GRID)
	rect(L, 21, 90, 3.5, ACCENT)
	text(L, 82, "Multi-core sum and dot", 30, weight="bold")
	text(L, 112, f"rnx x.sum() and x.dot(y) against threaded libraries  ·  {host}, {logical} logical CPUs  ·  {date}", 12, MUTED)
	text(R, 66, "rnx", 11, MUTED, family=MONO, ha="right")
	text(R, 96, commit, 19, ACCENT, weight="bold", family=MONO, ha="right")

	big, small = tables["10,000,000"], tables["100,000,000"]
	tiles = [
		(f"{big['rnx, one CPU']['sum'] / big['rnx']['sum']:.1f}×", "rnx x.sum() speedup", f"{fmt(big['rnx, one CPU']['sum'])} → {fmt(big['rnx']['sum'])} ns  ·  10M, {logical} CPUs"),
		(f"{big['rnx, one CPU']['dot'] / big['rnx']['dot']:.1f}×", "rnx x.dot(y) speedup", f"{fmt(big['rnx, one CPU']['dot'])} → {fmt(big['rnx']['dot'])} ns  ·  10M, {logical} CPUs"),
		(f"{8 / small['rnx']['sum']:.0f} GB/s", "rnx x.sum() read rate", f"C OpenMP {8 / small['C OpenMP']['sum']:.0f} GB/s  ·  100M elements"),
	]
	tw = (R - L - 2 * 16) / 3
	for i, (b, label, sub) in enumerate(tiles):
		x = L + i * (tw + 16)
		rect(x, 140, tw, 112, PANEL, radius=6)
		rect(x, 140, 4, 112, ACCENT)
		text(x + 22, 196, b, 30, ACCENT, weight="bold")
		text(x + 22, 222, label, 12.5, INK, weight="bold")
		text(x + 22, 241, sub, 10.5, MUTED)

	# Four bar panels: rows are sizes, columns are kernels.
	pw = (R - L - 40) / 2
	label_w, bh = 150, 28
	y = 300
	for size, short in SIZES:
		rows = tables[size]
		panel_h = 0
		for j, (k, call) in enumerate(KERNELS):
			x0 = L + j * (pw + 40)
			text(x0, y, f"{call}  ·  {short} elements", 16, weight="bold")
			text(x0, y + 20, "ns per element   ↓ lower is faster   ★ fastest", 10, ACCENT, family=MONO)
			bars = sorted(((c, v[k]) for c, v in rows.items()), key=lambda t: t[1])
			hi = max(v for _, v in bars) * 1.05
			bx, bw = x0 + label_w, pw - label_w - 62
			yy = y + 34
			for c, v in bars:
				win = v == bars[0][1]
				is_rnx = c.startswith("rnx")
				if win:
					outline(x0 - 6, yy + 2, pw + 12, bh - 4, BEST)
				text(x0 + 2, yy + 19, c, 11.5, INK, weight="bold" if (is_rnx or win) else "normal")
				w = max(2.0, bw * v / hi)
				rect(bx, yy + 7, bw, 14, "#0b111b", radius=3)
				rect(bx, yy + 7, w, 14, ACCENT if is_rnx else NEUTRAL, radius=3, z=2)
				text(bx + w + 8, yy + 19, fmt(v), 11, INK, family=MONO, weight="bold" if (is_rnx or win) else "normal")
				if win:
					text(x0 + pw - 2, yy + 19, "★", 11, BEST, ha="right")
				yy += bh
			panel_h = max(panel_h, yy - y)
		y += panel_h + 46

	fy = y
	rect(L, fy - 22, R - L, 1, GRID)
	text(L, fy, f"Median of {rounds} within-round slopes. Multi-core rows share one CPU mask, library default threads. Results equal scalar C's.", 10.5, MUTED)
	text(L, fy + 20, f"Full tables, method and receipts: {report.as_posix()}", 10.5, MUTED)
	H = fy + 40
	fig.set_size_inches(W / 100, H / 100)
	ax.set_ylim(H, 0)
	fig.savefig(out, facecolor=SURFACE)


if __name__ == "__main__":
	main(Path(sys.argv[1]), Path(sys.argv[2]))
