"""Equal-thread-count benchmarks on optiplex: rnx vs numexpr vs polars at 1 and 16 threads.

Configures engine thread pools without CPU affinity pinning. Each workload
hashes the full last timed output array (SHA-256) across rnx (1 and 16 threads),
numexpr, and polars, requiring exact digest equality for any bit-exact claim.
Polars reads POLARS_MAX_THREADS once at import time, so Polars timings run in
clean subprocesses per thread count.
"""

import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

# Must be set BEFORE importing numexpr so numexpr initializes its pool up to 16 threads.
os.environ.setdefault("NUMEXPR_MAX_THREADS", "16")

import numexpr as ne
import numpy as np
import polars as pl
import pyarrow as pa

import rnx


RNX_REV = "914484a2fa3beb82394b32859472e560be20efba"

WORKLOADS = [
	{
		"name": "horner8_f64",
		"desc": "Degree-8 Horner polynomial (f64 -> f64)",
		"rnx_src": (
			"pub fn f(x) { "
			"(((((((x * 1.1 + 0.2) * x + 0.3) * x + 0.4) * x + 0.5) * x + 0.6) * x + 0.7) * x + 0.8) * x + 0.9"
			" }"
		),
		"rnx_inputs": ["f64"],
		"rnx_output": "f64",
		"ne_expr": "(((((((x * 1.1 + 0.2) * x + 0.3) * x + 0.4) * x + 0.5) * x + 0.6) * x + 0.7) * x + 0.8) * x + 0.9",
	},
	{
		"name": "pricing_f64",
		"desc": "price * (1.0 - discount) * (1.0 + tax) (3x f64 -> f64)",
		"rnx_src": "pub fn f(price, discount, tax) { price * (1.0 - discount) * (1.0 + tax) }",
		"rnx_inputs": ["f64", "f64", "f64"],
		"rnx_output": "f64",
		"ne_expr": "price * (1.0 - discount) * (1.0 + tax)",
	},
	{
		"name": "linear_i64",
		"desc": "a * 3 + b * 5 - c (3x i64 -> i64; rnx checks overflow)",
		"rnx_src": "pub fn f(a, b, c) { a * 3 + b * 5 - c }",
		"rnx_inputs": ["i64", "i64", "i64"],
		"rnx_output": "i64",
		"ne_expr": "a * 3 + b * 5 - c",
	},
	{
		"name": "narrow_i16",
		"desc": "a * 2 + b * 3 (2x i16 -> i64; rnx widens in place)",
		"rnx_src": "pub fn f(a, b) { a * 2 + b * 3 }",
		"rnx_inputs": ["i16", "i16"],
		"rnx_output": "i64",
		"ne_expr": None,
	},
]


def _make_inputs(name: str, n: int):
	rng = np.random.default_rng(42)
	if name == "horner8_f64":
		x = rng.uniform(-1.0, 1.0, size=n).astype(np.float64, copy=False)
		x.flags.writeable = False
		return {"x": x}, [x]
	if name == "pricing_f64":
		p = rng.uniform(1.0, 500.0, size=n).astype(np.float64, copy=False)
		d = rng.uniform(0.0, 0.5, size=n).astype(np.float64, copy=False)
		t = rng.uniform(0.0, 0.2, size=n).astype(np.float64, copy=False)
		for a in (p, d, t):
			a.flags.writeable = False
		return {"price": p, "discount": d, "tax": t}, [p, d, t]
	if name == "linear_i64":
		a = rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64)
		b = rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64)
		c = rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64)
		for arr in (a, b, c):
			arr.flags.writeable = False
		return {"a": a, "b": b, "c": c}, [a, b, c]
	if name == "narrow_i16":
		a = rng.integers(-10_000, 10_000, size=n, dtype=np.int16)
		b = rng.integers(-10_000, 10_000, size=n, dtype=np.int16)
		for arr in (a, b):
			arr.flags.writeable = False
		return {"a": a, "b": b}, [a, b]
	raise ValueError(name)


def _time_fn(fn, warmup: int, repeats: int):
	out = None
	for _ in range(warmup):
		out = None
		out = fn()
	times = []
	for _ in range(repeats):
		out = None
		t0 = time.perf_counter()
		out = fn()
		t1 = time.perf_counter()
		times.append((t1 - t0) * 1000.0)
	return statistics.median(times), min(times), max(times), out


def _bench_polars_subprocess(name: str, n: int, threads: int, warmup: int, repeats: int):
	code = f"""
import hashlib, json, statistics, time
import numpy as np
import polars as pl

assert pl.thread_pool_size() == {threads}, f"expected {threads} polars threads, got {{pl.thread_pool_size()}}"
rng = np.random.default_rng(42)
n = {n}
name = {name!r}
if name == "horner8_f64":
	x = rng.uniform(-1.0, 1.0, size=n).astype(np.float64, copy=False)
	df = pl.DataFrame({{"x": x}})
	c = pl.col("x")
	expr = (((((((c * 1.1 + 0.2) * c + 0.3) * c + 0.4) * c + 0.5) * c + 0.6) * c + 0.7) * c + 0.8) * c + 0.9
elif name == "pricing_f64":
	df = pl.DataFrame({{
		"price": rng.uniform(1.0, 500.0, size=n).astype(np.float64, copy=False),
		"discount": rng.uniform(0.0, 0.5, size=n).astype(np.float64, copy=False),
		"tax": rng.uniform(0.0, 0.2, size=n).astype(np.float64, copy=False),
	}})
	expr = pl.col("price") * (1.0 - pl.col("discount")) * (1.0 + pl.col("tax"))
elif name == "linear_i64":
	df = pl.DataFrame({{
		"a": rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64),
		"b": rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64),
		"c": rng.integers(-1_000_000, 1_000_000, size=n, dtype=np.int64),
	}})
	expr = pl.col("a") * 3 + pl.col("b") * 5 - pl.col("c")
elif name == "narrow_i16":
	df = pl.DataFrame({{
		"a": rng.integers(-10_000, 10_000, size=n, dtype=np.int16),
		"b": rng.integers(-10_000, 10_000, size=n, dtype=np.int16),
	}})
	expr = pl.col("a").cast(pl.Int64) * 2 + pl.col("b").cast(pl.Int64) * 3

res = None
for _ in range({warmup}):
	res = None
	res = df.select(expr)
times = []
for _ in range({repeats}):
	res = None
	t0 = time.perf_counter()
	res = df.select(expr)
	t1 = time.perf_counter()
	times.append((t1 - t0) * 1000.0)
arr = res.to_series().to_numpy()
digest = hashlib.sha256(memoryview(arr)).hexdigest()
print(json.dumps({{
	"median_ms": statistics.median(times),
	"min_ms": min(times),
	"max_ms": max(times),
	"sha256": digest,
	"threads": pl.thread_pool_size(),
}}))
"""
	env = os.environ.copy()
	env["POLARS_MAX_THREADS"] = str(threads)
	env["RAYON_NUM_THREADS"] = str(threads)
	proc = subprocess.run(
		[sys.executable, "-c", code],
		env=env,
		capture_output=True,
		text=True,
		check=True,
	)
	return json.loads(proc.stdout.strip())


def run_all(
	sizes=(10_000_000, 100_000_000),
	thread_counts=(1, 16),
	morsel_rows=16384,
	receipt_path: Path | None = None,
):
	max_t = max(thread_counts)
	assert ne.MAX_THREADS >= max_t, (
		f"NUMEXPR_MAX_THREADS ({ne.MAX_THREADS}) < requested max threads ({max_t})"
	)
	ne.set_num_threads(max_t)

	print(f"Host: {platform.node()} ({platform.machine()}, {os.cpu_count()} logical CPUs)")
	print("Affinity: unpinned (engine thread-pool sizes configured only)")
	print(
		f"Versions: Python {platform.python_version()}, rnx {RNX_REV[:8]}, "
		f"numpy {np.__version__}, pyarrow {pa.__version__}, "
		f"polars {pl.__version__}, numexpr {ne.__version__} (MAX_THREADS={ne.MAX_THREADS})"
	)
	print(f"morsel_rows={morsel_rows}")
	print()

	rows_out = []
	for n in sizes:
		warmup = 2
		repeats = 7 if n <= 10_000_000 else 5
		for w in WORKLOADS:
			name = w["name"]
			env_dict, args_np = _make_inputs(name, n)
			a64 = env_dict["a"].astype(np.int64) if name == "narrow_i16" else None
			b64 = env_dict["b"].astype(np.int64) if name == "narrow_i16" else None

			rnx_t1_digest = None
			for t in thread_counts:
				k = rnx.kernel(
					w["rnx_src"],
					"f",
					w["rnx_inputs"],
					w["rnx_output"],
					bytes=4 << 30,
					work=1 << 44,
					threads=t,
					morsel_rows=morsel_rows,
				)
				rnx_med, rnx_min, rnx_max, rnx_col = _time_fn(
					lambda: k(*args_np), warmup=warmup, repeats=repeats
				)
				rnx_np = pa.array(rnx_col).to_numpy(zero_copy_only=False)
				rnx_digest = hashlib.sha256(memoryview(rnx_np)).hexdigest()
				if rnx_t1_digest is None:
					rnx_t1_digest = rnx_digest
				bit_exact_rnx_t1 = rnx_digest == rnx_t1_digest
				assert bit_exact_rnx_t1, f"rnx threads={t} vs threads=1 digest mismatch on {name}"
				rnx_lp = k.last_path()

				# Polars subprocess with exact POLARS_MAX_THREADS=t (full-array SHA-256 of last output)
				pl_res = _bench_polars_subprocess(name, n, t, warmup=warmup, repeats=repeats)
				pl_digest = pl_res["sha256"]
				bit_exact_pl = pl_digest == rnx_digest

				# NumExpr with exact thread count t (full-array SHA-256 of last output)
				ne.set_num_threads(t)
				assert ne.get_num_threads() == t
				if w["ne_expr"] is not None:
					ne_med, ne_min, ne_max, ne_out = _time_fn(
						lambda: ne.evaluate(w["ne_expr"], local_dict=env_dict),
						warmup=warmup,
						repeats=repeats,
					)
				else:
					# narrow_i16: numexpr has no native i16->i64 widening; pre-widened i64 outside timer
					ne_med, ne_min, ne_max, ne_out = _time_fn(
						lambda: ne.evaluate("a * 2 + b * 3", local_dict={"a": a64, "b": b64}),
						warmup=warmup,
						repeats=repeats,
					)
				ne_digest = hashlib.sha256(memoryview(ne_out)).hexdigest()
				bit_exact_ne = ne_digest == rnx_digest
				if not bit_exact_ne:
					assert rnx_np.dtype == np.float64, f"numexpr i64 digest mismatch on {name}"
					max_diff_ne = float(np.max(np.abs(rnx_np - ne_out)))
				else:
					max_diff_ne = 0.0

				row = {
					"workload": name,
					"rows": n,
					"threads": t,
					"rnx_ms": round(rnx_med, 2),
					"numexpr_ms": round(ne_med, 2),
					"polars_ms": round(pl_res["median_ms"], 2),
					"rnx_vs_ne": round(ne_med / rnx_med, 2),
					"rnx_vs_pl": round(pl_res["median_ms"] / rnx_med, 2),
					"sha256_rnx": rnx_digest[:16],
					"bit_exact_rnx_t1": bit_exact_rnx_t1,
					"bit_exact_ne": bit_exact_ne,
					"bit_exact_pl": bit_exact_pl,
					"max_diff_ne": max_diff_ne,
					"last_path": rnx_lp,
				}
				rows_out.append(row)
				if bit_exact_pl and bit_exact_ne:
					exact_tag = "bit-exact"
				else:
					exact_tag = f"not-bit-exact(pl={bit_exact_pl},ne={bit_exact_ne},diff={max_diff_ne:.2e})"
				print(
					f"{name:12s} n={n:>11,d} threads={t:2d} | "
					f"rnx={rnx_med:7.2f} ms | numexpr={ne_med:7.2f} ms ({ne_med / rnx_med:5.2f}x) | "
					f"polars={pl_res['median_ms']:7.2f} ms ({pl_res['median_ms'] / rnx_med:5.2f}x) | "
					f"{exact_tag} | {rnx_lp}"
				)
				del rnx_col, rnx_np, ne_out
			del env_dict, args_np, a64, b64

	if receipt_path is not None:
		receipt = {
			"host": platform.node(),
			"machine": platform.machine(),
			"logical_cpus": os.cpu_count(),
			"affinity": "unpinned (engine thread-pool sizes configured only)",
			"digest_note": "Full-array SHA-256 of the last timed output array per case (16-hex prefix recorded).",
			"versions": {
				"python": platform.python_version(),
				"rnx_rev": RNX_REV,
				"numpy": np.__version__,
				"pyarrow": pa.__version__,
				"polars": pl.__version__,
				"numexpr": ne.__version__,
				"numexpr_max_threads": ne.MAX_THREADS,
			},
			"config": {
				"morsel_rows": morsel_rows,
				"thread_counts": list(thread_counts),
				"warmup": 2,
				"repeats_10m": 7,
				"repeats_100m": 5,
			},
			"results": rows_out,
		}
		receipt_path.write_text(json.dumps(receipt, indent="\t") + "\n")
		print(f"\nWrote receipt ({receipt_path.stat().st_size} bytes) to {receipt_path}")
	return rows_out


if __name__ == "__main__":
	sizes = (10_000_000, 100_000_000)
	receipt = Path(__file__).with_name("bench_p2_receipt.json")
	if len(sys.argv) > 1 and sys.argv[1] == "--quick":
		sizes = (10_000_000,)
		receipt = None
	morsel = int(os.environ.get("RNX_MORSEL_ROWS", "16384"))
	run_all(sizes=sizes, thread_counts=(1, 16), morsel_rows=morsel, receipt_path=receipt)
