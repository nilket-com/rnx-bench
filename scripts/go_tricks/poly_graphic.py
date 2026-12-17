#!/usr/bin/env python3
"""Draw the rnx-and-Go polynomial graphic for one poly.py run, as SVG.

Usage: poly_graphic.py RUN_DIR OUT.svg, then for a PNG:
inkscape OUT.svg -w 1600 --export-filename=figure.png
Needs fontTools and the Lato and Ubuntu Mono fonts. Text is drawn as outlines.
"""
import html, json, math, re, sys, time
from pathlib import Path
from fractions import Fraction
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.varLib.instancer import instantiateVariableFont

from poly import p
from poly_report import exact_total, need

raw = json.loads((Path(sys.argv[1]) / "results.json").read_text())
OUT = Path(sys.argv[2])
need(raw["values-rnx"]["mismatches"] == 0 and raw["values-go"]["mismatches"] == 0, "values control")
host = raw["host"]
exact = exact_total()
ref = f"{float(exact):,.6f}"
N = host["cpus"]
cpus = [1, 4, N]
masks = dict(zip(cpus, ("4", "0-3", f"0-{N - 1}")))
keys = ["rnx", "go-0", "go-4", f"go-{N}"]
data = {}
for n in cpus:
	for i, k in enumerate(keys):
		row = raw[f"poly-{k}-{masks[n]}"]
		need(row["exit"] == 0, f"poly-{k}-{masks[n]} failed")
		a, ns = row["stdout"].split()
		data[n, i] = (int(ns) / 1e6, a, float(Fraction(float(a)) - exact))
for i in range(4):
	need(len({data[n, i][1] for n in cpus}) == 1, "a total changed with the CPU count")

F = {}
for typ in ["Black", "Heavy", "Bold", "Semibold", "Regular"]:
	F[typ] = TTFont("/usr/share/fonts/truetype/lato/Lato-" + typ + ".ttf")
for typ, w in [("M", 500), ("MB", 700)]:
	F[typ] = instantiateVariableFont(TTFont("/usr/share/fonts/truetype/ubuntu/UbuntuMono[wght].ttf"), {"wght": w})
cache = {}
D = 118
W, H = 1600, 1120 + D
bg = "#0A1020"; line = "#2A354C"; ink = "#F5F8FF"; sub = "#ACBCD5"; muted = "#99ACC9"; gold = "#FFD34D"; ice = "#69D9FC"
colors = [gold, "#79D9FF", "#79D9FF", "#79D9FF"]
out = []
add = out.append


def rect(x, y, w, h, c, r=0, opacity=1):
	add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}" opacity="{opacity}"/>')


def path(d, c, width=1, alpha=1):
	add(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{width}" opacity="{alpha}" stroke-linecap="round"/>')


def ln(x, y, a, b, c=line, width=1, alpha=1):
	path(f"M{x} {y}L{a} {b}", c, width, alpha)


def dot(x, y, r, c, alpha=1):
	add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}" opacity="{alpha}"/>')


def text(x, y, s, size, face="Bold", color=ink, align="left", track=0, maxw=None):
	s = str(s); f = F[face]; em = f["head"].unitsPerEm; scale = size / em; family = f.getBestCmap(); glyphs = f.getGlyphSet()
	widths = [f["hmtx"][family[ord(c)]][0] * scale for c in s]
	total = sum(widths) + track * (len(s) - 1)
	if maxw is not None:
		assert total <= maxw, (s, total, maxw)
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


def runs(x, y, parts, size, face="Bold"):
	"""Left-aligned text in several colors; returns the end x."""
	for s, c in parts:
		x += text(x, y, s, size, face, c)
	return x


def logo(x, y):
	for i, c in enumerate([gold, ink, ice]):
		a = x + i * 13; add(f'<path d="M{a} {y}h9l10 -23h-9Z" fill="{c}"/>')


def marker(x, y, i):
	c = colors[i]
	if i == 0: dot(x, y, 7.7, c)
	if i == 1: rect(x - 7, y - 7, 14, 14, c, 2)
	if i == 2: add(f'<path d="M{x} {y-9}l9 16h-18Z" fill="{c}"/>')
	if i == 3: add(f'<path d="M{x} {y-9}l9 9 -9 9 -9 -9Z" fill="{c}"/>')


NAMES = ["rnx  map(p).sum()", "Go loop", "Go · 4 goroutines", f"Go · {N} goroutines"]


def label(x, y, i):
	marker(x + 8, y - 8, i)
	text(x + 32, y, NAMES[i], 25, "Heavy" if i == 0 else "Bold", gold if i == 0 else ink)


def section_title(x, y, n, name):
	text(x, y - 1, n, 23, "MB", muted, track=0.4)
	ln(x + 42, y - 23, x + 42, y + 2, "#455777", 2)
	text(x + 61, y, name, 33, "Heavy", ink, track=-.6)


rect(0, 0, W, H, bg)
rect(0, 0, W, 255, "url(#header)")
logo(76, 55)
text(138, 54, "rnx-bench", 26, "Heavy", ink, track=-.6)
text(285, 53, "/   " + host["node"].upper(), 18, "MB", sub, track=1.9)
text(1524, 52, time.strftime("%-d %b %Y", time.strptime(host["date"][:10], "%Y-%m-%d")).upper(), 20, "MB", sub, "right", 1.6)
# The curve of p over [0, 1], the inputs' range, drawn with the inputs as dots.
x0, x1, y0, y1 = 870, 1500, 222, 104
pts = [(x0 + (x1 - x0) * t / 200, y0 - (y0 - y1) * (p(t / 200) - 9) / 36) for t in range(201)]
for i in range(18):
	for j in range(7):
		dot(864 + i * 38, 84 + j * 24, 1.35, "#819BC7", .25)
path("M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in pts), ice, 3.2, .85)
for k in range(0, 201, 25):
	a, b = pts[k]
	ln(a, y0 + 14, a, b + 9, "#455777", 1.2, .7)
	dot(a, y0 + 14, 3.2, ice, .8)
	dot(a, b, 7.2, bg); dot(a, b, 5.4, gold)
text(x1 - 22, y1 + 6, "p(x)", 22, "Bold", gold, "right")
dx = 76
dx += text(dx, 161, "rnx", 110, "Black", gold, track=-4)
dx += text(dx + 26, 156, "vs", 66, "Bold", sub, track=-2) + 26
text(dx + 27, 161, "Go", 110, "Black", ice, track=-4)
text(78, 222, "A polynomial over 100 million f64 values", 40, "Bold", ink, track=-.65)
ln(76, 255, 1524, 255, line, 2)
# The expression, and the line each program runs.
text(76, 306, "p(x) = x⁸ + 2x⁷ + 3x⁶ + 4x⁵ + 5x⁴ + 6x³ + 7x² + 8x + 9", 30, "Bold", ink)
text(1524, 305, "Horner’s rule, written out in both programs  ·  15 operations per value", 22, "Semibold", sub, "right")
runs(76, 349, [("rnx  ", gold), ("s = x.iter().map(|a| p(a)).sum();", ink)], 21, "M")
runs(820, 349, [("Go  ", ice), ("for _, v := range x { s += p(v) }", ink)], 21, "M")
ln(76, 373, 1524, 373, line, 2)
section_title(76, 309 + D, "01", "Run time")
text(1524, 307 + D, "Best of 10 sums  ·  ms, lower is better  ·  × against Go’s fastest row", 23, "Semibold", sub, "right")
xs = [390, 784, 1178]
S = 257.5 / 150
for j, (cpu, x) in enumerate(zip(cpus, xs)):
	text(x, 367 + D, str(cpu) + (" CPU" if cpu == 1 else " CPUs"), 26, "Heavy")
	best_go = min(data[cpu, i][0] for i in (1, 2, 3))
	text(x + 342, 367 + D, f"rnx {best_go / data[cpu, 0][0]:.1f}× faster", 22, "Heavy", gold, "right")
	if j:
		ln(x - 28, 341 + D, x - 28, 590 + D, line, 1.5)
	for tick in [0, 50, 100, 150]:
		k = x + tick * S
		ln(k, 386 + D, k, 587 + D, "#35415B" if tick == 0 else "#222E45", 1.6 if tick == 0 else 1.2)
	for i in range(4):
		t = data[cpu, i][0]; y = 407 + D + i * 53
		if j == 0:
			label(76, y + 8, i)
		rect(x, y - 10, S * t, 20, colors[i], 3)
		text(x + 342, y + 9, f"{t:.1f}", 30, "MB", gold if i == 0 else ink, "right")
	for tick in [0, 50, 100, 150]:
		text(x + tick * S, 609 + D, tick, 18, "M", muted, "mid")
ln(76, 639 + D, 1524, 639 + D, line, 2)
section_title(76, 693 + D, "02", "Sum accuracy")
ref_width = text(1524, 691 + D, ref, 27, "MB", ink, "right")
text(1524 - ref_width - 22, 690 + D, "Exact sum", 22, "Semibold", sub, "right")
rect(57, 773 + D, 1486, 52, "#FFD34D", 7, .062)
text(76, 751 + D, "PROGRAM", 17, "Heavy", muted, track=1.65)
text(692, 751 + D, "COMPUTED SUM", 17, "Heavy", muted, "right", 1.65)
text(956, 751 + D, "SIGNED ERROR", 17, "Heavy", muted, "right", 1.65)
text(1020, 751 + D, "ABSOLUTE ERROR", 17, "Heavy", muted, track=1.65)
text(1524, 751 + D, "LOG SCALE", 17, "Heavy", muted, "right", 1.65)
a, b = 1031, 1506
lo, hi = -7, -1
SUP = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
for e in range(lo, hi + 1):
	x = a + (b - a) * (e - lo) / (hi - lo)
	ln(x, 773 + D, x, 981 + D, "#324157", 1)
	if e % 2 == 1 or e == hi:
		text(x, 1006 + D, "10" + str(e).translate(SUP), 18, "Bold", muted, "mid")
for i in range(4):
	y = 799 + D + i * 52
	_, s, err = data[1, i]
	label(76, y + 8, i)
	text(692, y + 9, f"{float(s):,.6f}", 28, "MB" if not i else "M", gold if not i else ink, "right")
	text(956, y + 9, f"{err:+.3g}".replace("-", "−"), 27, "MB" if not i else "M", gold if not i else ink, "right")
	ln(a, y, b, y, "#30415D", 1.5)
	x = a + (b - a) * (math.log10(abs(err)) - lo) / (hi - lo)
	assert a <= x <= b
	ln(a, y, x, y, colors[i], 2.8, .65)
	dot(x, y, 12, bg)
	marker(x, y, i)
ln(76, 1033 + D, 1524, 1033 + D, line, 2)
gbs = 800 / data[N, 0][0]
text(76, 1070 + D, f"On {N} CPUs rnx reads {gbs:.0f} GB/s, the memory limit; Go is still computing. Each sum was the same on every CPU count.", 21, "Semibold", ink)
cpu = re.sub(r"^\d+\w* Gen |\(R\)|\(TM\)", "", host["cpu"]).strip()
power = (host.get("power") or {}).get("long_term")
facts = [cpu, "Linux"] + ([f"{power:g} W power limit"] if power else []) + ["CPU affinity pinned"]
text(76, 1102 + D, "    /    ".join(facts), 18.5, "M", sub)
rev = host["rnx"].split("monorepo ")[1][:8]
text(1524, 1102 + D, f"rnx {rev}    /    Go {host['go'].split()[2][2:]}", 18.5, "M", sub, "right")
description = (f"Best of 10 sums of p(x) = x^8 + 2x^7 + ... + 8x + 9 over 100 million f64 values. Exact sum {ref}. "
	+ " ".join(f"{NAMES[i]} on {n} CPU{'s' if n > 1 else ''} took {data[n, i][0]:.1f} ms, sum {data[n, i][1]}."
		for n in cpus for i in range(4)))
start = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title description">
<title id="title">rnx vs Go — a degree-8 polynomial over 100 million f64 values</title>
<desc id="description">{html.escape(description)}</desc>
<defs><linearGradient id="header" x2="1" y2=".3"><stop stop-color="#0A1020"/><stop offset="1" stop-color="#121F37"/></linearGradient>'''
OUT.write_text(start + "\n".join(f'<path id="{k}" d="{v}"/>' for k, v in cache.values()) + "</defs>\n" + "\n".join(out) + "</svg>\n")
