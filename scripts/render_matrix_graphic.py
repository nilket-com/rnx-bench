#!/usr/bin/env python3
"""Render the cross-runtime matrix README graphic from a source-to-completion report.

	python3 render_matrix_graphic.py REPORT.md OUT.png [PREVIOUS_REPORT.md]

With a previous report, the middle tile shows rnx's largest speedup since that commit;
a largest speedup below MOVE_FLOOR is run-to-run spread, and the tile says nothing moved.

The image draws only figures read from the report; nothing is typed in by hand.
The look follows scripts/simd_crumble/render_graphic.py.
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

# Report column heading -> graphic column heading.
WORKLOADS = {
	"Print 42": "print 42",
	"10k JSON": "10k JSON",
	"Fib": "fib",
	"Loops": "loops",
	"Numeric calls": "calls",
	"AWFY Sieve": "sieve",
	"AWFY Permute": "permute",
	"List i64": "list i64",
	"List bool": "list bool",
	"1M i64": "1M i64",
	"1M bool": "1M bool",
}
# Report row -> graphic row. The two rnx variants are the same binary with a flag; they are
# drawn for context but do not count as runtimes in the rank row.
RUNTIMES = {
	"rnx": "rnx",
	"rnx native off": "rnx, native off",
	"rnx legacy": "rnx, old engine",
	"LuaJIT": "LuaJIT",
	"Lua 5.4": "Lua 5.4",
	"Bun": "Bun",
	"Node": "Node",
	"Python": "Python",
	"Perl": "Perl",
	"Julia": "Julia",
	"Haskell (runghc)": "Haskell runghc",
	"Haskell (GHC -O2)": "GHC -O2, build + run",
	"Kotlin": "Kotlin, build + run",
	"Scala": "Scala, build + run",
}
VARIANTS = {"rnx native off", "rnx legacy"}
# Below this speedup a move is within run-to-run spread.
MOVE_FLOOR = 1.10


def matrix(md: str) -> dict[str, dict[str, float | None]]:
	"""Every `| Runtime | ...` table in the report, merged by runtime and workload."""
	out: dict[str, dict[str, float | None]] = {}
	header = None
	for line in md.splitlines():
		if not line.startswith("|"):
			header = None
			continue
		cells = [c.strip() for c in line.strip().strip("|").split("|")]
		if cells[0] == "Runtime":
			header = cells[1:]
		elif header and not set(cells[0]) <= set("-: "):
			row = out.setdefault(cells[0], {})
			for h, v in zip(header, cells[1:]):
				row[h] = None if v in ("—", "-", "") else float(v.replace(",", ""))
	missing = [(r, w) for r in RUNTIMES if r != 'rnx legacy' or r in out for w in WORKLOADS if w not in out.get(r, {})]
	assert not missing, f"report lacks {missing[:4]}"
	return out


def commit_of(md: str) -> str:
	return re.search(r"rnx `([0-9a-f]{8})`", md).group(1)


def fmt(v: float) -> str:
	if v >= 1000:
		return f"{v:,.0f}"
	if v >= 100:
		return f"{v:.0f}"
	if v >= 10:
		return f"{v:.1f}"
	return f"{v:.2f}"


def ordinal(n: int) -> str:
	return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def main(report: Path, out: Path, previous: Path | None = None) -> None:
	md = report.read_text()
	title = md.splitlines()[0]
	commit = commit_of(md)
	date = re.search(r"(\d{4}-\d{2}-\d{2})", title).group(1)
	host = re.search(r"on (\w+) \(CPU (\d+)\)", md)
	samples = re.search(r"median of (\d+) samples", md).group(1)
	data = matrix(md)
	cols = list(WORKLOADS)
	rows = [r for r in RUNTIMES if r in data]
	field = [r for r in rows if r not in VARIANTS]
	others = [r for r in field if r != "rnx"]

	def rank(w: str) -> tuple[int, int]:
		vals = sorted(data[r][w] for r in field if data[r][w] is not None)
		return vals.index(data["rnx"][w]) + 1, len(vals)

	ranks = {w: rank(w) for w in cols}

	W = 1240
	fig = Figure(figsize=(W / 100, 20), dpi=200, facecolor=SURFACE)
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

	def outline(x, y, w, h, color, radius=5, z=1.5):
		ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", fc="none", ec=color, lw=1.1, zorder=z))

	L, R = 40, W - 40
	rect(L, 20, R - L, 1, GRID)
	rect(L, 19, 90, 3.5, ACCENT)
	text(L, 82, "Source to exit", 30, weight="bold")
	text(L, 112, f"rnx against {len(others)} other language runtimes  ·  {host.group(1)}, one CPU  ·  {date}", 12, MUTED)
	text(R, 66, "rnx", 11, MUTED, family=MONO, ha="right")
	text(R, 96, commit, 19, ACCENT, weight="bold", family=MONO, ha="right")

	# Hero tiles: the Python comparison, the move since the previous report, rnx's best placing.
	py_wins = [w for w in cols if data["rnx"][w] < data["Python"][w]]
	py_loss = [WORKLOADS[w] for w in cols if w not in py_wins]
	first = (
		f"{len(py_wins)} of {len(cols)}",
		"workloads faster than Python",
		"slower on " + ", ".join(py_loss) if py_loss else "every workload in the matrix",
	)
	if previous:
		pmd = previous.read_text()
		pdata = matrix(pmd)
		moves = [(pdata["rnx"][w] / data["rnx"][w], w) for w in cols]
		gain, w = max(moves)
		before, after = pdata["rnx"][w], data["rnx"][w]
		if gain < MOVE_FLOOR:
			middle = ("no change", f"rnx since {commit_of(pmd)}", f"largest: {WORKLOADS[w]}, {fmt(before)} → {fmt(after)} ms")
		else:
			middle = (f"{gain:.1f}× faster", f"{WORKLOADS[w]} since {commit_of(pmd)}", f"{fmt(before)} → {fmt(after)} ms  ·  Python {fmt(data['Python'][w])}")
	else:
		w = min(cols, key=lambda c: data["rnx"][c] / data["Python"][c])
		middle = (f"{data['Python'][w] / data['rnx'][w]:.1f}× faster", f"than Python on {WORKLOADS[w]}", f"rnx {fmt(data['rnx'][w])} ms vs Python {fmt(data['Python'][w])} ms")
	best_place = min(ranks[w][0] for w in cols)
	at = [WORKLOADS[w] for w in cols if ranks[w][0] == best_place]
	third = (
		f"{ordinal(best_place)} of {len(field)}",
		"rnx's best placing",
		", ".join(at),
	)
	tiles = [first, middle, third]
	tw = (R - L - 2 * 16) / 3
	for i, (big, label, sub) in enumerate(tiles):
		x = L + i * (tw + 16)
		rect(x, 140, tw, 112, PANEL, radius=6)
		rect(x, 140, 4, 112, ACCENT if i < 2 else NEUTRAL)
		text(x + 22, 196, big, 30, ACCENT if i < 2 else INK, weight="bold")
		text(x + 22, 222, label, 12.5, INK, weight="bold")
		text(x + 22, 241, sub, 10.5, MUTED)

	# The matrix.
	top = 300
	text(L, top, "Milliseconds from source file to process exit", 17, weight="bold")
	text(L, top + 22, f"median of {samples}   ↓ lower is faster   bars: log scale   ★ fastest", 10.5, ACCENT, family=MONO)
	name_w = 200
	cw = (R - L - name_w) / len(cols)
	y0 = top + 38
	rect(L, y0, R - L, 1.5, ACCENT)
	rect(L, y0 + 1.5, R - L, 34, PANEL)
	text(L + 14, y0 + 23, "Runtime", 11, MUTED, weight="bold")
	for j, w in enumerate(cols):
		text(L + name_w + j * cw + 8, y0 + 23, WORKLOADS[w], 10.5, MUTED, weight="bold")
	lo, hi = math.log10(1), math.log10(5000)
	rh = 44
	best = {w: min(data[r][w] for r in rows if data[r][w] is not None) for w in cols}
	for i, r in enumerate(rows):
		y = y0 + 36 + i * rh
		is_rnx = r.startswith("rnx")
		if r == "rnx":
			rect(L, y, R - L, rh, "#0c1a2c")
			rect(L, y, 4, rh, ACCENT)
		rect(L, y + rh - 1, R - L, 1, GRID)
		text(L + 14, y + 27, RUNTIMES[r], 12, INK if (is_rnx and r not in VARIANTS) else (MUTED if r in VARIANTS else INK), weight="bold" if r == "rnx" else "normal")
		for j, w in enumerate(cols):
			x = L + name_w + j * cw + 8
			v = data[r][w]
			if v is None:
				text(x, y + 23, "—", 11, FAINT, family=MONO)
				continue
			win = v == best[w]
			if win:
				outline(x - 5, y + 4, cw - 6, rh - 8, BEST)
				text(x + cw - 16, y + 22, "★", 10, BEST, ha="right")
			strong = r == "rnx" or win
			text(x, y + 22, fmt(v), 11, INK if strong else MUTED, family=MONO, weight="bold" if strong else "normal")
			full = cw - 18
			rect(x, y + 30, full, 4, GRID, radius=2)
			frac = max(0.02, min(1.0, (math.log10(v) - lo) / (hi - lo)))
			rect(x, y + 30, full * frac, 4, ACCENT if r == "rnx" else NEUTRAL, radius=2, z=2)
	tb = y0 + 36 + len(rows) * rh
	rect(L, tb, R - L, 40, PANEL)
	text(L + 14, tb + 17, "rnx's place", 10.5, MUTED, weight="bold")
	short = [f"{n} on {WORKLOADS[w]}" for w, (_, n) in ranks.items() if n != len(field)]
	text(L + 14, tb + 33, f"of {len(field)}" + (f" ({', '.join(short)})" if short else ""), 10.5, MUTED)
	for j, w in enumerate(cols):
		text(L + name_w + j * cw + 8, tb + 26, ordinal(ranks[w][0]), 12, INK, family=MONO, weight="bold")
	tb += 40

	# Footer.
	fy = tb + 44
	rect(L, fy - 22, R - L, 1, GRID)
	text(L, fy, f"Each sample is one fresh process from source file to exit, every process pinned to one CPU, every output checked. Compiled rows include the compile.", 10.5, MUTED)
	text(L, fy + 20, "The ranking excludes alternate rnx modes. A dash marks an unmeasured cell.", 10.5, MUTED)
	text(L, fy + 40, f"Full tables, method and versions: {report.as_posix()}", 10.5, MUTED)

	H = fy + 60
	fig.set_size_inches(W / 100, H / 100)
	ax.set_ylim(H, 0)
	fig.savefig(out, facecolor=SURFACE)


if __name__ == "__main__":
	main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
