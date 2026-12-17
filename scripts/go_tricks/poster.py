#!/usr/bin/env python3
"""Render the rnx-and-Go poster for one tricks.py run.

Usage: poster.py RUN_DIR OUT.png [--chrome PATH] [--html OUT.html]
Every number on the poster comes from RUN_DIR/results.json. chrome-headless-shell
renders the page at 1600 px wide; the image is then cropped to the content.
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path
from string import Template

from PIL import Image

from report import exact_sum, need

BG = (0x11, 0x14, 0x2A)
PAD = 64


def ms(x):
	return f"{x:.1f} ms"


def off(x):
	return f"{abs(x):.5f}" if abs(x) < 0.01 else f"{abs(x):.2f}"


def width(part, whole):
	return f"{100 * part / whole:.1f}%"


def values(r):
	h = r["host"]
	cpus = h["cpus"]
	allm = f"0-{cpus - 1}"
	masks = ["4", "0-3", allm]
	exact = exact_sum()
	total = {}
	for k in [k for k in r if k.startswith("sum-")]:
		need(r[k]["exit"] == 0, k)
		t, ns = r[k]["stdout"].split()
		total[k] = (float(t), int(ns) / 1e6)
	need(len({total[f"sum-rnx-{m}"][0] for m in masks}) == 1, "rnx totals differ")
	need(r["bigint-go"]["stdout"] == '{"id":9007199254740992}\n' and r["bigint-rnx"]["stdout"] == '{"id":9007199254740993}\n', "bigint")
	need(r["ovf-go"]["stdout"] == "-9223372036854775808\n" and "Numerical overflow" in r["ovf-rnx"]["stderr"], "overflow")
	need("destination already exists" in r["rename-rnx"]["stdout"] and r["rename-go"]["stdout"] == 'err=<nil> final="new"\n', "rename")
	need(r["child-rnx"]["background_job_alive_after"] == 0 and "timed_out=true" in r["child-rnx"]["stdout"], "child")
	need(r["hang-go"]["killed_at_s"] == 90 and "deadline of 30000 ms" in r["hang-rnx"]["stdout"], "hang")
	sr, sg = r["serve-rnx"], r["serve-go"]
	need(all(v.get("status") == 500 for v in sr["visits"]) and all("error" in v for v in sg["visits"]), "serve")
	rnx_spin = [v["ms"] for v in sr["visits"]]
	loop_go = total[f"sum-go-0-{allm}"][1]
	go_n = total[f"sum-go-{cpus}-{allm}"][1]
	rnx_1, rnx_n = total["sum-rnx-4"][1], total[f"sum-rnx-{allm}"][1]
	e, c = r["edit"], (r["child-go"]["ms"], r["child-rnx"]["ms"])
	fib_go = min(x["ms"] for x in r["fib-go"]) / 1000
	fib_rnx = min(x["ms"] for x in r["fib-rnx"]) / 1000
	power = (h.get("power") or {}).get("long_term")
	cpu = re.sub(r"^\d+\w* Gen |\(R\)|\(TM\)", "", h["cpu"]).strip()
	t_rnx = total[f"sum-rnx-{allm}"][0]
	names = [("0", 0), ("4", 4), ("N", cpus)]

	def go_total(w):
		return total[f"sum-go-{w}-{allm}"][0]
	return dict(
		spin_lo=f"{min(rnx_spin):.0f}", spin_hi=f"{max(rnx_spin):.0f}",
		go_cores=f"{sg['cores_busy_after']:.0f}", rnx_cores=f"{sr['cores_busy_after']:.0f}",
		loop_go=ms(loop_go), rnx_1=ms(rnx_1), go_n=ms(go_n), rnx_n=ms(rnx_n), cpus=cpus,
		w_rnx_1=width(rnx_1, loop_go), w_go_n=width(go_n, loop_go), w_rnx_n=width(rnx_n, loop_go),
		exact=f"{float(exact):,.6f}", t_rnx=f"{t_rnx:,.6f}", e_rnx=off(float(Fraction(t_rnx) - exact)),
		**{f"t_go{name}": f"{go_total(w):,.6f}" for name, w in names},
		**{f"e_go{name}": off(float(Fraction(go_total(w)) - exact)) for name, w in names},
		edits=len(e["go_ms"]), edit_go=ms(e["go_median"]), edit_rnx=ms(e["rnx_median"]),
		w_edit=width(e["rnx_median"], e["go_median"]),
		child_go=f"{c[0] / 1000:.1f} s", child_rnx=f"{c[1] / 1000:.1f} s", w_child=width(c[1], c[0]),
		hang_rnx=f"{r['hang-rnx']['ms'] / 1000:.0f}", hang_go=r["hang-go"]["killed_at_s"],
		go_size=f"{r['sizes']['go_hello'] / 1e6:.1f}", rnx_size=f"{r['sizes']['rnx'] / 1e6:.0f}",
		fib_go=f"{fib_go:.2f}", fib_rnx=f"{fib_rnx:.2f}",
		date=time.strftime("%-d %B %Y", time.strptime(h["date"][:10], "%Y-%m-%d")), cpu=cpu,
		power=f", package power held to {power:g} W" if power else "",
		go=h["go"].split()[2].replace("go", "Go ", 1),
		rev=re.search(r"monorepo ([0-9a-f]{8})", h["rnx"]).group(1))


def render(html, png, chrome):
	with tempfile.TemporaryDirectory() as d:
		page = Path(d) / "poster.html"
		page.write_text(html)
		shot = Path(d) / "shot.png"
		# Chrome's helpers can outlive it, so no pipes: a pipe would wait for them.
		subprocess.run([chrome, "--disable-gpu", "--hide-scrollbars", "--no-sandbox", "--virtual-time-budget=10000",
			"--window-size=1600,4200", f"--screenshot={shot}", page.as_uri()], check=True, stdin=subprocess.DEVNULL,
			stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
		im = Image.open(shot).convert("RGB")
		w, h = im.size
		px = im.load()
		bottom = max(y for y in range(h) if any(px[x, y] != BG for x in range(0, w, 4)))
		need(bottom + PAD < h, "poster taller than the render window")
		im.crop((0, 0, w, bottom + PAD)).save(png, optimize=True)


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("run")
	ap.add_argument("png")
	ap.add_argument("--chrome", default=os.environ.get("CHROME", "chrome-headless-shell"))
	ap.add_argument("--html")
	a = ap.parse_args()
	r = json.loads((Path(a.run) / "results.json").read_text())
	html = Template((Path(__file__).with_name("poster.html")).read_text()).substitute(values(r))
	if a.html:
		Path(a.html).write_text(html)
	render(html, a.png, a.chrome)


if __name__ == "__main__":
	main()
