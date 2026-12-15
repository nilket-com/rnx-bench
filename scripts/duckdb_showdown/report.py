"""Reconstruct every displayed measurement from the frozen schedule and raw results."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

from fixtures import KERNELS, LANES, RUNGS, cells, require
from run import HERE, RNX, check, sha
from cli import CLI_SHA
from suite import (BUDGET, ROUNDS, SEED, SIZES, START, key, lights, load,
	plan_cells, plan_check, readrows, schedule, sizing, small, witness_route)

LABEL = dict(iter="rnx iterator", today="rnx today", duckdb="DuckDB", numpy="NumPy",
	numexpr="NumExpr", polars="Polars", omp="C OpenMP")


def verify(row, c, p, phase, rnd=0):
	require((row["cell"],row["passes"],row["phase"],row["round"]) == (list(c),p,phase,rnd), (c,p,phase,rnd))
	ns = check(row)
	require(row["ns"] == ns, (c, p, ns))
	return ns


def replay():
	v, d, result = map(load, ["versions.json", "freeze.json", "RUN.json"])
	require(result["status"] == "PASS" and sha("freeze.json") == result["freeze"], "run binding")
	plans = {"plan-"+key(c)+".json" for c in plan_cells()}
	controls = load("controls.json")
	require(set(controls) == plans | {"controls.jsonl","observed.jsonl"}, "control manifest")
	require(set(result["files"]) == {"samples.jsonl","startup.jsonl"}, "sample manifest")
	require(set(d["files"]) == {"versions.json","controls.json","size.json","size.jsonl"}, "freeze manifest")
	require(v["files"]["duckdb"] == CLI_SHA and set(d["skip"]) <= {"numpy","numexpr","polars","omp"}, "identity")
	require(d["size_seconds"] == load("size.json")["seconds"] and
		0 < result["seconds"] <= BUDGET-d["size_seconds"], "duration")
	for group in (result["files"], d["files"], controls):
		for filename, digest in group.items():
			require(sha(filename) == digest, filename)
	for name, digest in v["files"].items():
		if name.startswith("scripts/"):
			require(sha(HERE/Path(name).name) == digest, name)
	require("dirty=false" in v["rnx"] and v["rev"] in v["rnx"], v["rnx"])
	for row, args in zip(readrows("controls.jsonl"), small(), strict=True):
		verify(row, *args)
	routes = {}
	for row, c in zip(readrows("observed.jsonl"), (c for c in cells() if c[0] in RNX), strict=True):
		verify(row,c,1,"observe")
		routes[c] = witness_route(row)
		require(routes[c] == row["route"], c)
	v["limits"] = []
	for c in plan_cells():
		plan = load("plan-"+key(c)+".json")
		ops = plan_check(c, plan)
		require(ops == plan["ops"], c)
		if ops is not None:
			v["limits"].append([LABEL[c[0]], c[2], c[4], *ops])
	pilots = {}
	it = iter(readrows("size.jsonl"))
	for c in cells():
		pair = [next(it), next(it)]
		for row,p in zip(pair,(1,4)):
			verify(row,c,p,"size")
		pilots[key(c)] = sizing(*pair)
	require(next(it,None) is None and pilots == d["pilots"] == load("size.json")["pilots"], "sizing")
	require(d["seed"] == SEED and d["order"] == schedule(pilots,d["skip"]) and d["lights"] == list(lights()), "order")
	projected = ROUNDS*sum(pilots[key(c)]["seconds"] for c in cells() if c[0] not in d["skip"])
	require(projected == d["projected"] and d["size_seconds"] + 1.15*projected + 5 <= BUDGET, "budget")
	rows = {}
	for row, (cell,p,rnd) in zip(readrows("samples.jsonl"), d["order"], strict=True):
		rows[tuple(cell),p,rnd] = verify(row,cell,p,"measure",rnd)
	slopes = {}
	for c in cells():
		if c[0] not in d["skip"]:
			k = pilots[key(c)]["k"]
			slopes[c] = [(rows[c,4*k,r]-rows[c,k,r])/(3*k*c[3]) for r in range(1,ROUNDS+1)]
	start = defaultdict(list)
	for row,(lane,idx) in zip(readrows("startup.jsonl"), lights(), strict=True):
		require((row["lane"],row["pair"],row["cmd"]) == (lane,idx,START[lane]), row)
		require(row["exit"] == 0 and not row["stderr"] and row["stdout"].strip()=="42"
			and row["cpus"] == [4] and row["elapsed"] > 0, row)
		start[lane].append(row["elapsed"]/1e6)
	return v,d,result,slopes,routes,start


def headline(rounds):
	return median(rounds) if min(rounds)>0 else None


def value(rounds):
	h = headline(rounds)
	return f"{h:.4g}" if h is not None else "—"


def table(names, rows):
	print("| " + " | ".join(names) + " |")
	print("|" + "---|"*len(names))
	for row in rows:
		print("| " + " | ".join(map(str,row)) + " |")
	print()


def report(date, v,d,result,slopes,routes,start):
	rev = v["rev"][:8]
	lanes = [l for l in LANES if l not in d["skip"]]
	print(f"# rnx and DuckDB on Optiplex · {date}\n")
	print(f"Published rnx `{rev}` and DuckDB 2.0.1. Median ns per row over three paired rounds. Lower is faster. A dash flags a nonpositive slope in at least one round. These are descriptive measurements.\n")
	print("## Fusion ladder\n")
	for t in (1,16):
		print(f"![Fusion ladder, {t} CPU{'s' if t>1 else ''}](optiplex-fusion-{t}-{date}-{rev}.png)\n")
	for n in SIZES:
		for t in (1,16):
			print(f"### {n//10**6}M rows · {'CPU 4' if t==1 else 'CPUs 0–15'}\n")
			table(["Expression","End",*[LABEL[l] for l in lanes]],
				([f"{op} ({ops})",term,*[value(slopes[l,op,term,n,t]) for l in lanes]]
				for term in ("sum","collect") for op,ops in RUNGS.items()))
	print("## Six kernels and startup\n")
	print(f"![Kernel and startup results](optiplex-duckdb-{date}-{rev}.png)\n")
	table(["Kernel","Rows","CPUs","rnx","DuckDB"],
		([op,n,t,*[value(slopes[l,op,"kernel",n,t]) for l in ("today","duckdb")]]
		for n in SIZES for t in (1,16) for op in KERNELS))
	print("Cold process with warm filesystem cache, CPU 4. Both print 42, rnx from source and DuckDB from SQL. Milliseconds from launch through exit.\n")
	table(["Process","Median ms","All 21 samples in pair order"],
		([LABEL[l],f"{median(vals):.3f}",", ".join(f"{x:.3f}" for x in vals)] for l,vals in start.items()))
	print("## Method\n")
	print(f"Host {v['host']}, {next(s.split(':',1)[1].strip() for s in v['cpu'].splitlines() if s.startswith('Model name:'))}, {v['kernel']}. "
		f"CPU 4 or logical CPUs 0–15. {v['gcc']}. Python, NumPy, NumExpr and Polars versions in that order: {v['python']}. "
		"Julia was unavailable. " + ("Omitted after sizing: "+", ".join(d["skip"])+". " if d["skip"] else "") + "\n")
	print("""The five rungs have 1, 4, 8, 16 and 32 arithmetic operations in source, before any optimization. They are a×b, a×b + 0.5×a − b, four maps (a×b+a, v×0.5+1, v×0.75−0.25, v×0.5+2), Horner with coefficients 1 through 9 in descending degree, and four maps adding, subtracting, adding and subtracting eight captures in sequence (0.75, 1.5, 2 through 7). The last returns its input exactly. Inputs a and b are (37i mod 8)×0.5−2 and (11i mod 32)×0.5−8. The six kernels use (37i mod 64)×0.25−8 for a and the same b.

rnx iterator runs a generated F64X2 terminal. The current form uses dot directly for the first sum, otherwise a single while writer into a newly filled array and, for sums, a subsequent array reduction. The six kernels use the sum and dot methods, positive-only filtered sum and cumulative sum loops, independent AXPY into z = b + 0.5×a (no carried mutation), and fused z = a×b+a. Kernel destination buffers are reused by rnx. DuckDB filters with WHERE and uses a Window over ORDER BY i for the cumulative sum. Ordering is included in the query time.

The CLI builds an in-memory table from range before timing. Compression is forced off and every physical input and output segment checked. Real compressible inputs could benefit from DuckDB compression. Every write uses CREATE OR REPLACE TABLE AS SELECT, materializing DuckDB storage. rnx collect allocates an Array. DuckDB time is the sum of CLI .timer real seconds (millisecond resolution), excluding setup, storage checks and checksum queries. Other lanes use process wall time including input construction. Each round pairs fresh k and 4k processes, with pass counts sized once and frozen before measurement. Dividing the difference by 3kn removes constant overhead, though variation in load and startup remains. Timings use three shuffled rounds with seed 448. See all slopes below.

The unmodified rnx runner requests native code. A separate witness checks the generated route and counts workers doing jobs on one pass at each size and mask. The rnx limit is eight. DuckDB settings, Polars pool and NumExpr pool were checked at 1 or 16, which need not mean every worker did work. NumExpr reductions may be serial. NumPy evaluates the dot reduction as `(a*b).sum()` using single-threaded operations. No BLAS `np.dot` call is made. C OpenMP uses static scheduling, 1 or 16 team members, eight explicit reduction lanes and a compiler memory barrier per pass. C collect allocates and frees the destination each pass with plain malloc and free, so the slope includes any first-touch costs. GCC uses -O3 -march=native -ffp-contract=off without fast-math. Disassembly shows 256-bit packed FP instructions on this AVX2 machine.

A rational oracle checks reductions and writer samples exactly for rnx and the other non-SQL lanes. Each pass contributes a rotating output element or the last prefix to the writer checksum. DuckDB checks each reduction or the output row count and sum, with absolute tolerance 1e-9 plus 1e-12 times the absolute reference for totals. Separate 67-row checks compare every output element exactly. The dyadic inputs keep the reductions exact regardless of order. DuckDB does not promise a fixed sum order. The rnx chunk tree preserves its order across both masks. These inputs do not measure rounding sensitivity.
""")
	print("### Limits expression checks\n")
	print("The 67-row controls use DuckDB EXPLAIN, the Polars optimized plan and NumExpr disassembly. Counts describe the displayed expression before execution. Fewer operations can reflect a lane's own optimizations.\n")
	table(["Lane","Terminal","CPUs","Adds","Subtracts"], v["limits"])
	print("## Reproduction\n")
	print("[Harness and replay instructions](../scripts/duckdb_showdown/README.md)\n")
	print(f"Runner {v['rev']}, SHA-256 {v['files']['rnx']}. DuckDB {v['duckdb']}, SHA-256 {v['files']['duckdb']}. Freeze {result['freeze']}.\n")
	print("## All slopes and witness routes\n")
	print("Each rnx stage shows the number of active participants in the untimed witness. A missing tiled writer means writer admission was not observed. Rounds are in ns per row.\n")
	table(["Lane","Expression","Terminal","Rows","CPUs","k","Round 1","Round 2","Round 3","Route"],
		([LABEL[c[0]],*c[1:],d["pilots"][key(c)]["k"],*[f"{x:.6g}" for x in vals],
		" → ".join(f"{kind} ({count})" for kind,count in routes.get(c,[]))] for c,vals in slopes.items()))


if __name__ == "__main__":
	p = argparse.ArgumentParser()
	p.add_argument("date")
	report(p.parse_args().date, *replay())
