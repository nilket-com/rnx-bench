"""Render figures from the same verified receipt stream as the report."""
import argparse
from pathlib import Path
from statistics import median
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, LogLocator
from matplotlib.lines import Line2D
from report import LABEL, LANES, KERNELS, RUNGS, SIZES, headline, replay

BG, PANEL, GRID, TEXT, MUTED = "#080e18", "#101c2c", "#2c4054", "#f0f6ff", "#acbdd2"
COLORS = dict(iter="#45c5ff", today="#aa98ff", duckdb="#ffcc49", omp="#60dfb4",
	numpy="#ed8ab3", numexpr="#e79260", polars="#b1c5ce")
MARKERS = dict(zip(LANES, "osD^vPX"))
matplotlib.rcParams.update({"font.family":"DejaVu Sans", "font.size":11,
	"text.color":TEXT,"axes.labelcolor":MUTED,"xtick.color":MUTED,"ytick.color":MUTED})


def frame(title, subtitle, date, rev, lanes):
	f = Figure(figsize=(16, 10), dpi=125, facecolor=BG)
	f.text(.052,.952,title,fontsize=26,weight="bold",va="center")
	f.text(.052,.902,subtitle,fontsize=13,color=MUTED)
	f.text(.953,.95,f"OPTIPLEX   /   {date}   /   {rev}",ha="right",fontsize=11,color=MUTED)
	f.legend(handles=[Line2D([],[],color=COLORS[l],label=LABEL[l],marker=MARKERS[l],lw=2)
		for l in lanes],loc="center left",bbox_to_anchor=(.045,.856),ncol=len(lanes),
		frameon=False,fontsize=12)
	return f


def style(ax,title):
	ax.set_facecolor(PANEL)
	ax.set_title(title,loc="left",fontsize=13,weight="bold",pad=10,color=TEXT)
	for spine in ax.spines.values():
		spine.set_visible(False)
	ax.tick_params(length=0,pad=7)
	ax.grid(axis="y",color=GRID,linewidth=.7)
	ax.set_axisbelow(True)


def charts(folder, date, rev, data, start, preview=False):
	tag = f"{date}-{rev}.png"
	lanes = [l for l in LANES if any(c[0]==l for c in data)]
	for t, cpus in [(1,"CPU 4"), (16,"CPUs 0–15")]:
		f = frame("Fusion ladder   /   "+cpus,"Median ns per row   ·   lower is faster   ·   log scale   ·   three rounds",date,rev,lanes)
		axes = f.subplots(2,2,sharey=True)
		for r, term in enumerate(("sum","collect")):
			for col,n in enumerate(SIZES):
				ax = axes[r,col]
				style(ax,f"{term.title()}    /    {n//10**6}M rows")
				ax.set_yscale("log")
				ax.yaxis.set_major_locator(LogLocator(base=10,subs=(1,2,5)))
				ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_: f"{x:g}"))
				ax.tick_params(axis="y",which="minor",length=0)
				ax.set_xticks(range(5),["Dot · 1","Compound · 4","4 maps · 8","Horner · 16","Limits · 32"])
				ax.set_xlim(-.25,4.25)
				for lane in reversed(lanes):
					h = [headline(data[lane,op,term,n,t]) or float("nan") for op in RUNGS]
					main = lane in ("iter","duckdb")
					ax.plot(range(5),h,color=COLORS[lane],marker=MARKERS[lane],
						markersize=7 if main else 5,lw=2.5 if main else 1.4,alpha=1 if main else .83)
		f.subplots_adjust(left=.065,right=.95,top=.79,bottom=.125,hspace=.36,wspace=.09)
		f.text(.052,.053,"Labels count arithmetic operations in source. Gaps indicate unresolved slopes. CPU masks set the available CPUs, not active workers.",color=MUTED)
		f.text(.052,.028,"DuckDB CLI query time with native tables. Other lanes use process slopes. Collect materializes a table in SQL and an array in rnx.",color=MUTED)
		if preview:
			f.text(.5,.5,"LAYOUT ONLY",fontsize=58,alpha=.35,ha="center")
		f.savefig(folder/f"optiplex-fusion-{t}-{tag}",facecolor=BG)
	f = frame("rnx and DuckDB   /   six kernels","Median ns per row   ·   lower is faster   ·   independent linear scales   ·   three rounds",date,rev,["today","duckdb"])
	axes = f.subplots(2,3)
	for op,ax in zip(KERNELS,axes.flat):
		style(ax,dict(sum="Sum",dot="Dot",filtered="Filtered sum",axpy="AXPY to new output",fused="Fused write",cumsum="Cumulative sum")[op])
		bins = [(n,t) for n in SIZES for t in (1,16)]
		ax.set_xticks(range(4),[f"{n//10**6}M\n{t} CPU"+("s" if t>1 else "") for n,t in bins],fontsize=10)
		ax.set_yticks([])
		for lane,offset in [("today",-.19),("duckdb",.19)]:
			for i,(n,t) in enumerate(bins):
				y = headline(data[lane,op,"kernel",n,t])
				ax.bar(i+offset,y or 0,width=.34,color=COLORS[lane])
				ax.annotate(f"{y:.3g}" if y else "—",(i+offset,y or 0),xytext=(0,5),
					textcoords="offset points",ha="center",color=TEXT,fontsize=9)
		ax.margins(y=.25)
	f.subplots_adjust(left=.052,right=.95,top=.79,bottom=.20,hspace=.52,wspace=.09)
	f.text(.052,.096,"Print 42   /   CPU 4   ·   source to exit   ·   21 pairs",fontsize=13,weight="bold")
	for lane,pos in [("today",.52),("duckdb",.74)]:
		f.text(pos,.096,f"{LABEL[lane]}   {median(start[lane]):.3g} ms",fontsize=15,color=COLORS[lane],weight="bold")
	f.text(.052,.04,"Kernel timings use DuckDB CLI query slopes and rnx process slopes. SQL writes materialize a table. AXPY computes z = y + 0.5x.",color=MUTED)
	if preview:
		f.text(.5,.5,"LAYOUT ONLY",fontsize=58,alpha=.35,ha="center")
	f.savefig(folder/f"optiplex-duckdb-{tag}",facecolor=BG)


if __name__ == "__main__":
	p = argparse.ArgumentParser()
	p.add_argument("date")
	p.add_argument("folder",type=Path)
	args = p.parse_args()
	v,_,_,data,_,start = replay()
	charts(args.folder,args.date,v["rev"][:8],data,start)
