#!/usr/bin/env python3
"""Render the SIMD crumble README graphic from a dated report's markdown tables.

	python3 render_graphic.py REPORT.md OUT.png [PREVIOUS_REPORT.md]

With a previous report, the middle tile shows rnx's largest speedup since that commit,
over the primitive kernels at PRIMITIVE_SIZE and CACHE_SIZE elements and the fused pipeline at 10M rows.
A largest speedup below MOVE_FLOOR is run-to-run spread, and the tile says that nothing moved.

The image draws only figures read from the report; nothing is typed in by hand.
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
GRID = "#1c2636"
INK = "#e8eef6"
MUTED = "#93a3b8"
FAINT = "#5c6b80"
ACCENT = "#3b9eff"
NEUTRAL = "#5f6f84"
BEST = "#f2b84b"
SANS = "DejaVu Sans"
MONO = "DejaVu Sans Mono"

KERNELS = ["sum", "dot", "count", "filtered", "axpy", "fused", "cumsum"]
PRIMITIVE_ROWS = ["rnx", "numpy", "pyarrow", "pandas", "polars", "Python", "C scalar", "C SIMD"]
# Routes at the report's commit, from its native-entry witness (see the report's Provenance).
# The primitive table drawn: 10M elements, arrays larger than cache, like the pipeline rows.
PRIMITIVE_SIZE = "10,000,000"
PRIMITIVE_SHORT = "10M"
ROUTES = "All rnx kernels and the fused pipeline run natively; every primitive kernel runs a proven prefix (ADRs 0410, 0412 to 0417)."
# The in-cache gap line: every array fits in cache at this size.
CACHE_SIZE = "1,000,000"
CACHE_SHORT = "1M"
# Below this speedup a move is within strix's run-to-run spread, which reaches about 8% at 10M.
MOVE_FLOOR = 1.10
PIPELINE_ROWS = {
	"C SIMD crumb1024": "C, 1,024-row crumbs",
	"polars-streaming": "polars streaming",
	"polars-lazy": "polars lazy",
	"duckdb": "DuckDB",
	"C SIMD fused": "C, fused loop",
	"C SIMD column": "C, whole columns",
	"pyarrow": "pyarrow",
	"numexpr": "numexpr",
	"pandas": "pandas",
	"numpy": "numpy",
	"python": "Python",
	"rnx fused": "rnx fused",
}


def table_after(markdown: str, heading: str) -> list[list[str]]:
	lines = markdown.splitlines()
	start = next(i for i, line in enumerate(lines) if line.strip() == heading)
	rows = []
	for line in lines[start + 1 :]:
		if line.startswith("|"):
			cells = [c.strip() for c in line.strip().strip("|").split("|")]
			if not set(cells[0]) <= set("-: "):
				rows.append(cells)
		elif rows:
			break
	return rows


def number(text: str) -> float:
	"""A table cell; "≤0" marks a nonpositive slope (a cached result), drawn as zero."""
	if text == "≤0":
		return 0.0
	return float(text.replace(",", ""))


def fmt(v: float) -> str:
	if v <= 0:
		return "≤0"
	if v < 1e-4:
		return "<0.0001"
	if v >= 100:
		return f"{v:,.0f}"
	if v >= 10:
		return f"{v:.1f}"
	if v >= 1:
		return f"{v:.2f}"
	if v >= 0.01:
		return f"{v:.3f}".rstrip("0").rstrip(".") if v < 0.1 else f"{v:.2f}"
	return f"{v:.4f}"


def primitive(md: str, size: str = PRIMITIVE_SIZE) -> dict[str, list[float]]:
	prim = table_after(md, f"### {size} elements")
	header, body = prim[0], {r[0]: r[1:] for r in prim[1:]}
	idx = [header.index(k) - 1 for k in KERNELS]
	return {c: [number(body[c][i]) for i in idx] for c in PRIMITIVE_ROWS}


def pipeline_at(md: str) -> dict[str, float]:
	"""The 10M-row, 50%-kept pipeline column, by row name."""
	pipe = table_after(md, next(line for line in md.splitlines() if line.startswith("## Pipeline group · rnx ")))
	col = next(i for i, h in enumerate(pipe[0]) if h.startswith("10,000,000 rows, about 50%")) - 1
	return {r[0]: number(r[1:][col]) for r in pipe[1:] if r[1:][col][:1].isdigit()}


def commit_of(md: str) -> str:
	return re.search(r"`([0-9a-f]{8})`", md.splitlines()[0]).group(1)


def main(report: Path, out: Path, previous: Path | None = None) -> None:
	md = report.read_text()
	title = md.splitlines()[0]
	commit = commit_of(md)
	date = re.search(r"(\d{4}-\d{2}-\d{2})", title).group(1)
	host = re.search(r"Host (\w+), CPU (\d+)", md)
	values = primitive(md)

	prior = re.search(r"^## Pipeline group .*unchanged from ([0-9-]+)", md, re.M)
	carried = re.search(r"^## Primitive group · rnx `([0-9a-f]{8})` · unchanged from ([0-9-]+)", md, re.M)
	archive = f"Unchanged from {prior[1]}" if prior else ""
	prow = pipeline_at(md)
	# Draw every crumb size the star could fall on, so the fastest drawn row is the fastest reported row.
	rows = {**PIPELINE_ROWS, "C SIMD crumb128": "C, 128-row crumbs", "polars-eager": "polars eager"}
	# A report names native routes only from a native-entry witness; without one the graphic claims none.
	witnessed = "from an instrumented native-entry witness" in md
	if witnessed:
		rows["rnx fused"] = "rnx fused (native)"
	pipeline = sorted(((rows[k], prow[k], k.startswith("rnx")) for k in rows), key=lambda t: t[1])

	W, H = 1040, 1640
	fig = Figure(figsize=(W / 100, H / 100), dpi=200, facecolor=SURFACE)
	ax = fig.add_axes([0, 0, 1, 1])
	ax.set_xlim(0, W)
	ax.set_ylim(H, 0)
	ax.axis("off")

	def text(x, y, s, size=11, color=INK, weight="normal", family=SANS, ha="left", va="baseline"):
		ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, family=family, ha=ha, va=va)

	def rect(x, y, w, h, color, radius=0.0, z=1):
		if radius:
			ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", fc=color, ec="none", zorder=z))
		else:
			ax.add_patch(Rectangle((x, y), w, h, fc=color, ec="none", zorder=z))

	def outline(x, y, w, h, color, radius=5, z=1.5):
		ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", fc="none", ec=color, lw=1.1, zorder=z))

	L, R = 40, W - 40

	# Header.
	rect(L, 22, R - L, 1.5, GRID)
	rect(L, 21, 90, 3.5, ACCENT)
	text(L, 82, "SIMD crumble", 30, weight="bold")
	text(L, 112, f"rnx against the Python data stack and C  ·  {host.group(1)}, one CPU  ·  {date}", 12, MUTED)
	text(R, 66, "rnx pipeline" if carried else "rnx", 11, MUTED, family=MONO, ha="right")
	text(R, 96, commit, 19, ACCENT, weight="bold", family=MONO, ha="right")

	# Hero tiles: the best native cell, the worst gap, and the crumb result.
	dot = values["rnx"][KERNELS.index("dot")]
	cdot = values["C scalar"][KERNELS.index("dot")]
	axpy = values["rnx"][KERNELS.index("axpy")]
	npaxpy = values["numpy"][KERNELS.index("axpy")]
	crumb = dict((k, v) for k, v, _ in pipeline)
	if carried and not previous:
		middle = (f"{fmt(prow['rnx fused'])} ns", "rnx fused pipeline", "10M rows, 50% kept")
	elif carried and previous:
		pmd = previous.read_text()
		before = pipeline_at(pmd)["rnx fused"]
		after = prow["rnx fused"]
		middle = (f"{before / after:.1f}× faster", f"rnx pipeline since {commit_of(pmd)}", f"{fmt(before)} → {fmt(after)} ns/row  ·  10M, 50% kept")
	elif previous:
		# The largest rnx speedup since the previous report: a primitive kernel or the fused pipeline.
		pmd = previous.read_text()
		moves = []
		for size, short in ((PRIMITIVE_SIZE, PRIMITIVE_SHORT), (CACHE_SIZE, CACHE_SHORT)):
			old, new = primitive(pmd, size)["rnx"], primitive(md, size)
			moves += [(old[i] / new["rnx"][i], f"{k.upper() if k == 'axpy' else k} at {short}", old[i], new["rnx"][i], new["numpy"][i], "ns") for i, k in enumerate(KERNELS)]
		if not prior:
			moves.append((pipeline_at(pmd)["rnx fused"] / prow["rnx fused"], "rnx pipeline", pipeline_at(pmd)["rnx fused"], prow["rnx fused"], prow["numpy"], "ns/row"))
		gain, what, before, after, numpy_v, unit = max(moves)
		if gain < MOVE_FLOOR:
			middle = ("no change", f"rnx kernels since {commit_of(pmd)}", f"largest: {what}, {fmt(before)} → {fmt(after)}")
		else:
			middle = (f"{gain:.1f}× faster" if gain < 10 else f"{gain:.0f}× faster", f"{what} since {commit_of(pmd)}", f"{fmt(before)} → {fmt(after)} {unit}  ·  numpy {fmt(numpy_v)}")
	elif axpy <= npaxpy:
		middle = (f"{npaxpy / axpy:.1f}×", "rnx AXPY over numpy", f"{fmt(axpy)} vs {fmt(npaxpy)} ns  ·  {PRIMITIVE_SHORT} elements")
	else:
		middle = (f"{axpy / npaxpy:.1f}×", "AXPY gap to numpy", f"{fmt(axpy)} vs {fmt(npaxpy)} ns  ·  {PRIMITIVE_SHORT} elements")
	tiles = [
		(f"{dot:.2f} ns", "rnx dot product, native" if witnessed else "rnx dot product", f"{dot / cdot:.1f}× scalar C  ·  {PRIMITIVE_SHORT} elements"),
		middle,
		(f"{crumb['C, 1,024-row crumbs']:.2f} ns", "1,024-row crumbs, C", archive or f"vs {crumb['C, fused loop']:.2f} fused  ·  10M rows, 50% kept"),
	]
	tw = (R - L - 2 * 16) / 3
	for i, (big, label, sub) in enumerate(tiles):
		x = L + i * (tw + 16)
		rect(x, 140, tw, 112, PANEL, radius=6)
		rect(x, 140, 4, 112, ACCENT if i < 2 else NEUTRAL)
		text(x + 22, 196, big, 25 if carried and i == 1 else 30, ACCENT if i < 2 else INK, weight="bold")
		text(x + 22, 222, label, 12.5, INK, weight="bold")
		text(x + 22, 241, sub, 10.5, MUTED)

	# Primitive table.
	top = 300
	text(L, top, f"Primitive kernels  ·  {PRIMITIVE_SIZE} elements" + (f"  ·  {carried[1]} (unchanged)" if carried else ""), 17, weight="bold")
	text(L, top + 22, "ns per element   ↓ lower is faster   bars: log scale   ★ fastest", 10.5, ACCENT, family=MONO)
	name_w = 168
	cw = (R - L - name_w) / len(KERNELS)
	y0 = top + 38
	rect(L, y0, R - L, 1.5, ACCENT)
	rect(L, y0 + 1.5, R - L, 34, PANEL)
	text(L + 14, y0 + 23, "Contender", 11, MUTED, weight="bold")
	for j, k in enumerate(KERNELS):
		text(L + name_w + j * cw + 12, y0 + 23, k, 11, MUTED, weight="bold")
	lo, hi = math.log10(1e-4), math.log10(1e3)
	rh = 50
	# A nonpositive slope (a cached result) is drawn but cannot be the fastest.
	best = [min((values[c][j] for c in PRIMITIVE_ROWS if values[c][j] > 0), default=None) for j in range(len(KERNELS))]
	for i, c in enumerate(PRIMITIVE_ROWS):
		y = y0 + 36 + i * rh
		is_rnx = c.startswith("rnx")
		if c == "rnx":
			rect(L, y, R - L, rh, "#0c1a2c")
			rect(L, y, 4, rh, ACCENT)
		rect(L, y + rh - 1, R - L, 1, GRID)
		text(L + 14, y + 30, c, 12.5, INK, weight="bold" if is_rnx else "normal")
		for j, v in enumerate(values[c]):
			x = L + name_w + j * cw + 12
			win = v == best[j]
			if win:
				outline(x - 7, y + 5, cw - 12, rh - 10, BEST)
				text(x + cw - 26, y + 25, "★", 11, BEST, ha="right")
			text(x, y + 25, fmt(v), 12, INK if (c == "rnx" or win) else (MUTED if not is_rnx else INK), family=MONO, weight="bold" if (c == "rnx" or win) else "normal")
			full = cw - 26
			rect(x, y + 34, full, 4, GRID, radius=2)
			frac = max(0.02, min(1.0, (math.log10(v) - lo) / (hi - lo))) if v > 0 else 0.02
			rect(x, y + 34, full * frac, 4, ACCENT if c == "rnx" else NEUTRAL, radius=2, z=2)
	tb = y0 + 36 + len(PRIMITIVE_ROWS) * rh
	# In-cache gap: rnx over scalar C at CACHE_SIZE elements, under each kernel column.
	cache = primitive(md, CACHE_SIZE)
	rect(L, tb, R - L, 40, PANEL)
	text(L + 14, tb + 17, f"in cache, {CACHE_SHORT}", 10.5, MUTED, weight="bold")
	text(L + 14, tb + 33, "rnx ÷ scalar C", 10.5, MUTED)
	for j, (r, c) in enumerate(zip(cache["rnx"], cache["C scalar"])):
		text(L + name_w + j * cw + 12, tb + 26, f"{r / c:.1f}×", 12, INK, family=MONO, weight="bold")
	tb += 40
	# Draw ROUTES only for a report whose rnx rows carry a native-entry witness.
	unwitnessed = "No native-entry witness was collected at this commit."
	note = "This refresh covers primitive kernels only." if prior else ROUTES if witnessed else unwitnessed
	if carried:
		note = f"Primitive kernels unchanged from {carried[2]} at {carried[1]}. Only the pipeline was measured at {commit}."
	text(L, tb + 22, note, 10.5, MUTED)

	# Pipeline bars.
	top = tb + 74
	text(L, top, "Filter → expression → sum  ·  10M rows, about 50% kept", 17, weight="bold")
	text(L, top + 22, (archive + "   ·   " if prior else "") + "ns per row   ↓ lower is faster   log scale   ★ fastest", 10.5, ACCENT, family=MONO)
	top += 20
	label_w = 290
	bx, bw = L + label_w, R - L - label_w - 70
	blo, bhi = math.log10(0.5), math.log10(100)
	bh = 30
	y = top + 22
	fastest = min(v for _, v, _ in pipeline)
	if fastest != min(prow.values()):
		sys.exit(f"the fastest reported pipeline row is not drawn: {min(prow, key=prow.get)}")
	for name, v, is_rnx in pipeline:
		win = v == fastest
		if win:
			outline(L - 6, y + 2, R - L + 12, bh - 4, BEST)
		text(L + 2, y + 20, name, 12, INK, weight="bold" if (is_rnx or win) else "normal")
		w = bw * (math.log10(v) - blo) / (bhi - blo)
		rect(bx, y + 7, bw, 16, "#0b111b", radius=3)
		rect(bx, y + 7, w, 16, ACCENT if is_rnx else NEUTRAL, radius=3, z=2)
		text(bx + w + 8, y + 20, fmt(v), 11.5, INK, family=MONO, weight="bold" if (is_rnx or win) else "normal")
		if win:
			text(bx + w + 8 + 9.5 * len(fmt(v)) + 10, y + 20, "★", 11, BEST)
		y += bh
	for tick in (1, 10, 100):
		x = bx + bw * (math.log10(tick) - blo) / (bhi - blo)
		rect(x, top + 26, 1, y - top - 26, GRID, z=0.5)
		text(x, y + 16, f"{tick:,}", 9.5, FAINT, family=MONO, ha="center")

	# Footer.
	fy = y + 50
	rect(L, fy - 22, R - L, 1, GRID)
	text(L, fy, "Median of five within-round slopes, every process pinned to one CPU. Every timed result equals scalar C's.", 10.5, MUTED)
	text(L, fy + 20, f"Full tables, method and receipts: {report.as_posix()}", 10.5, MUTED)

	H = fy + 40
	fig.set_size_inches(W / 100, H / 100)
	ax.set_ylim(H, 0)
	fig.savefig(out, facecolor=SURFACE)


if __name__ == "__main__":
	main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
