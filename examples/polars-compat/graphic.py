#!/usr/bin/env python3
"""Draw the Polars compatibility graphic, as SVG.

Usage: graphic.py IMPL_0466.md IMPL_0468.md DEMO.log OUT.svg, then for a PNG:
inkscape OUT.svg -w 1600 --export-filename=figure.png
The two Markdown files are rnx's published plans/impl records for ADR 0466
and ADR 0468; DEMO.log is the output of a passing demo.rn run.
Needs fontTools and the Lato and Ubuntu Mono fonts. Text is drawn as outlines.
"""
import html, math, re, sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.varLib.instancer import instantiateVariableFont


def need(ok, what):
	if not ok:
		sys.exit(f"graphic.py: {what}")


def table(path):
	"""The narrow timing rows of a published record: (pair, chunks, rows) -> ratio."""
	rows = {}
	for line in Path(path).read_text().splitlines():
		if re.match(r"^\| (i16|i32|f64|u8),", line):
			cells = [c.strip() for c in line.strip("|").split("|")]
			rows[tuple(cells[:3])] = cells
	need(len(rows) == 24, f"{path}: expected 24 timing rows, found {len(rows)}")
	return rows


old, new = table(sys.argv[1]), table(sys.argv[2])
need(old.keys() == new.keys(), "the two records time different points")
log = Path(sys.argv[3]).read_text()
need(log.rstrip().endswith("ALL CHECKS PASSED"), "the demo run did not pass")
version = re.search(r"^Polars version: (\S+)$", log, re.M)
need(version, "the demo log names no Polars version")
OUT = Path(sys.argv[4])
# 0466: Narrow | Chunks | Rows | I64 | Narrow | ratio | band. 0468: ... | ratio position | 0466 ratio.
before = {k: float(v[5]) for k, v in old.items()}
after = {k: float(v[5].split()[0]) for k, v in new.items()}
need(all(float(new[k][6]) == before[k] for k in new), "0468's 0466 column differs from 0466's table")
PAIRS = [("i16,i16", "i16 + i16", "checked  x * 2 + y"), ("i32,i32", "i32 + i32", "checked  x * 2 + y"),
	("u8,u8", "u8 + u8", "checked  x * 2 + y"), ("f64,i32", "f64 + i32", "Q6 predicate")]

# The demo's frame: offset and chunk count per column, and what each column's kernels are compared with.
TYPES = [("i8", 0, 1, True, False), ("i16", 0, 1, True, False), ("i32", 0, 3, True, True),
	("u8", 0, 1, True, False), ("u16", 2, 1, True, False), ("u32", 0, 1, True, True),
	("i64", 0, 2, None, True), ("f64", 1, 1, None, True), ("bool", 3, 1, None, True)]

F = {}
for typ in ["Black", "Heavy", "Bold", "Semibold", "Regular"]:
	F[typ] = TTFont("/usr/share/fonts/truetype/lato/Lato-" + typ + ".ttf")
for typ, w in [("M", 500), ("MB", 700)]:
	F[typ] = instantiateVariableFont(TTFont("/usr/share/fonts/truetype/ubuntu/UbuntuMono[wght].ttf"), {"wght": w})
cache = {}
W, H = 1600, 1060
bg = "#0A1020"; line = "#2A354C"; ink = "#F5F8FF"; sub = "#ACBCD5"; muted = "#99ACC9"; gold = "#FFD34D"; ice = "#69D9FC"
out = []
add = out.append


def rect(x, y, w, h, c, r=0, opacity=1):
	add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}" opacity="{opacity}"/>')


def path(d, c, width=1, alpha=1):
	add(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{width}" opacity="{alpha}" stroke-linecap="round" stroke-linejoin="round"/>')


def ln(x, y, a, b, c=line, width=1, alpha=1):
	path(f"M{x} {y}L{a} {b}", c, width, alpha)


def dot(x, y, r, c, alpha=1):
	add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}" opacity="{alpha}"/>')


def ring(x, y, r, c, width=2.4):
	add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{bg}" stroke="{c}" stroke-width="{width}"/>')


def text(x, y, s, size, face="Bold", color=ink, align="left", track=0):
	s = str(s); f = F[face]; em = f["head"].unitsPerEm; scale = size / em; family = f.getBestCmap(); glyphs = f.getGlyphSet()
	widths = [f["hmtx"][family[ord(c)]][0] * scale for c in s]
	total = sum(widths) + track * (len(s) - 1)
	if align == "right":
		x -= total
	if align == "mid":
		x -= total / 2
	assert x >= 0 and x + total <= W, (s, x, total)
	add(f'<g aria-label="{html.escape(s, quote=True)}" fill="{color}">')
	for ch, w in zip(s, widths):
		if ch != " ":
			key = (face, ch)
			if key not in cache:
				g = glyphs[family[ord(ch)]]
				pen = SVGPathPen(glyphs); g.draw(pen)
				cache[key] = (f"g{len(cache)}", pen.getCommands())
			add(f'<use xlink:href="#{cache[key][0]}" transform="translate({x:.3f} {y}) scale({scale:.8f} {-scale:.8f})"/>')
		x += w + track
	add("</g>")
	return total


def logo(x, y):
	for i, c in enumerate([gold, ink, ice]):
		a = x + i * 13; add(f'<path d="M{a} {y}h9l10 -23h-9Z" fill="{c}"/>')


def check(x, y, c=gold):
	path(f"M{x - 9} {y}l6 7 13 -15", c, 3.4)


def section_title(x, y, n, name):
	text(x, y - 1, n, 23, "MB", muted, track=0.4)
	ln(x + 42, y - 23, x + 42, y + 2, "#455777", 2)
	text(x + 61, y, name, 33, "Heavy", ink, track=-.6)


rect(0, 0, W, H, bg)
rect(0, 0, W, 255, "url(#header)")
logo(76, 55)
text(138, 54, "rnx-bench", 26, "Heavy", ink, track=-.6)
text(285, 53, "/   POLARS DEMO", 18, "MB", sub, track=1.9)
text(1524, 52, "18 DEC 2026", 20, "MB", sub, "right", 1.6)
dx = 76
dx += text(dx, 161, "rnx", 110, "Black", gold, track=-4)
dx += text(dx + 26, 156, "kernels on", 66, "Bold", sub, track=-2) + 26
text(dx + 27, 161, "Polars", 110, "Black", ice, track=-4)
text(78, 222, "Nine Arrow column types, and narrow integers at I64 speed", 40, "Bold", ink, track=-.65)
ln(76, 255, 1524, 255, line, 2)

# 01: what the demo checks for each column type.
top = 330
section_title(76, top, "01", "Compatibility")
cols = [(330, "NULLS"), (432, "OFFSET"), (534, "CHUNKS"), (636, "= I64 TWIN"), (738, "= POLARS")]
for x, name in cols:
	text(x, top + 54, name, 15, "Heavy", muted, "mid", 1.4)
for i, (ty, offset, chunks, twin, polars) in enumerate(TYPES):
	y = top + 104 + i * 52
	if i % 2 == 0:
		rect(64, y - 34, 728, 48, "#FFD34D", 7, .045)
	text(88, y, ty, 28, "MB", gold if twin else ink)
	text(176, y - 1, "narrow" if twin else "", 17, "Semibold", sub)
	check(cols[0][0], y - 9)
	text(cols[1][0], y, offset if offset else "·", 26, "MB", ink if offset else muted, "mid")
	text(cols[2][0], y, chunks, 26, "MB", ink if chunks > 1 else muted, "mid")
	if twin:
		check(cols[3][0], y - 9)
	else:
		text(cols[3][0], y - 1, "—", 22, "Bold", muted, "mid")
	if polars:
		check(cols[4][0], y - 9, ice)
	else:
		text(cols[4][0], y - 1, "—", 22, "Bold", muted, "mid")

# 02: narrow time over I64 time, before and after ADR 0468.
L, R = 936, 1356
lo, hi = math.log2(0.5), math.log2(32)
X = lambda v: L + (R - L) * (math.log2(v) - lo) / (hi - lo)
section_title(850, top, "02", "Narrow ÷ I64 time")
text(1524, top - 1, "LOG SCALE", 15, "Heavy", muted, "right", 1.4)
g0 = top + 84
for v in [0.5, 1, 2, 4, 8, 16, 32]:
	x = X(v)
	for j in range(4):
		ln(x, g0 + j * 118 + 20, x, g0 + j * 118 + 82, "#5B6E91" if v == 1 else "#222E45", 2 if v == 1 else 1.2)
	text(x, g0 + 4 * 118 - 2, f"{v:g}×", 18, "M", muted, "mid")
text(X(1), top + 54, "I64 SPEED", 15, "Heavy", muted, "mid", 1.4)
for j, (key, name, kind) in enumerate(PAIRS):
	y = g0 + j * 118
	w = text(850, y, name, 24, "MB", ink)
	text(850 + w + 16, y - 1, kind, 17, "Semibold", sub)
	for k, (series, label, c) in enumerate([(before, "before", muted), (after, "after", gold)]):
		yy = y + 34 + k * 32
		vals = [v for (p, _, _), v in series.items() if p == key]
		text(850, yy + 7, label, 18, "Bold", c)
		ln(X(min(vals)), yy, X(max(vals)), yy, c, 2, .45)
		for v in sorted(vals):
			if k:
				dot(X(v), yy, 9, bg); dot(X(v), yy, 7, gold)
			else:
				ring(X(v), yy, 6.5, muted)
		text(1524, yy + 8, f"{min(vals):.2f}–{max(vals):.2f}×", 20, "MB" if k else "M", gold if k else sub, "right")

ln(76, H - 152, 1524, H - 152, line, 2)
text(76, H - 112, "= I64 twin: the kernel's answer equals the same kernel over I64 columns.   = Polars: it equals the Polars expression.", 20, "Semibold", ink)
text(76, H - 82, "Each dot is one scan (single or split chunks; a whole column, 16,384 or 65,536 rows per call): the median of 12 paired runs over 1,048,593 rows.", 20, "Semibold", ink)
text(76, H - 30, "timing on optiplex: i7-12700K  /  100 W limit  /  CPU 4", 18.5, "M", sub)
text(1524, H - 30, f"before ADR 0466 ee932846   after ADR 0468 1f0b911f   /   Polars {version[1]}", 18.5, "M", sub, "right")
description = ("Polars column types read by rnx column kernels, and the time of narrow integer scans over the same scans "
	+ "stored as I64, before and after ADR 0468. "
	+ " ".join(f"{name}: {min(v for (p, _, _), v in before.items() if p == key):.2f} to "
		f"{max(v for (p, _, _), v in before.items() if p == key):.2f} times before, "
		f"{min(v for (p, _, _), v in after.items() if p == key):.2f} to "
		f"{max(v for (p, _, _), v in after.items() if p == key):.2f} times after." for key, name, _ in PAIRS))
start = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title description">
<title id="title">rnx kernels on Polars — nine column types, and narrow integers at I64 speed</title>
<desc id="description">{html.escape(description)}</desc>
<defs><linearGradient id="header" x2="1" y2=".3"><stop stop-color="#0A1020"/><stop offset="1" stop-color="#121F37"/></linearGradient>'''
OUT.write_text(start + "\n".join(f'<path id="{k}" d="{v}"/>' for k, v in cache.values()) + "</defs>\n" + "\n".join(out) + "</svg>\n")
