"""Pipeline contenders for SIMD crumble: LIBRARY THRESHOLD LENGTH PASSES.

Over the rows with s < THRESHOLD, count them and sum e = x*y + 0.5*x - y, in
each library's own idiom. Inputs match pipeline.c exactly. Prints "COUNT TOTAL".
"""
import sys

lib, t, n, passes = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])


def arrays():
	import numpy as np

	i = np.arange(n, dtype=np.uint64)
	h1 = (i * np.uint64(1597334677)) % np.uint64(2147483648)
	h2 = ((h1 ^ (h1 >> np.uint64(13))) * np.uint64(1103515245)) % np.uint64(2147483648)
	h = h2 ^ (h2 >> np.uint64(16))
	x = (h % np.uint64(64)).astype(np.float64) * 0.25 - 8.0
	y = ((h >> np.uint64(6)) % np.uint64(32)).astype(np.float64) * 0.5 - 8.0
	s = ((h >> np.uint64(11)) % np.uint64(100)).astype(np.int64)
	return x, y, s


def run():
	count, total = 0, 0.0
	if lib == "python":
		x, y, s = (a.tolist() for a in arrays())
		for _ in range(passes):
			c, acc = 0, 0.0
			for a, b, k in zip(x, y, s):
				if k < t:
					acc += a * b + 0.5 * a - b
					c += 1
			count, total = count + c, total + acc
	elif lib == "numpy":
		x, y, s = arrays()
		for _ in range(passes):
			m = s < t
			xs, ys = x[m], y[m]
			count += int(m.sum())
			total += float((xs * ys + 0.5 * xs - ys).sum())
	elif lib == "numexpr":
		import numexpr as ne

		x, y, s = arrays()
		for _ in range(passes):
			count += int(ne.evaluate("sum(where(s < t, 1, 0))"))
			total += float(ne.evaluate("sum(where(s < t, x * y + 0.5 * x - y, 0.0))"))
	elif lib == "pyarrow":
		import pyarrow as pa
		import pyarrow.compute as pc

		x, y, s = (pa.array(a) for a in arrays())
		for _ in range(passes):
			m = pc.less(s, t)
			xs, ys = pc.filter(x, m), pc.filter(y, m)
			count += len(xs)
			total += pc.sum(pc.subtract(pc.add(pc.multiply(xs, ys), pc.multiply(xs, 0.5)), ys)).as_py()
	elif lib == "pandas":
		import pandas as pd

		x, y, s = arrays()
		df = pd.DataFrame({"x": x, "y": y, "s": s})
		for _ in range(passes):
			sel = df[df.s < t]
			count += len(sel)
			total += float((sel.x * sel.y + 0.5 * sel.x - sel.y).sum())
	elif lib.startswith("polars"):
		import polars as pl

		x, y, s = arrays()
		df = pl.DataFrame({"x": x, "y": y, "s": s})
		e = pl.col("x") * pl.col("y") + 0.5 * pl.col("x") - pl.col("y")
		for _ in range(passes):
			if lib == "polars-eager":
				out = df.filter(pl.col("s") < t).select(pl.len(), e.sum())
			else:
				q = df.lazy().filter(pl.col("s") < t).select(pl.len(), e.sum())
				out = q.collect(engine="streaming") if lib == "polars-streaming" else q.collect()
			c, acc = out.row(0)
			count += c
			total += acc
	elif lib == "duckdb":
		import duckdb
		import pyarrow as pa

		x, y, s = arrays()
		con = duckdb.connect()
		con.execute("SET threads = 1")
		table = pa.table({"x": x, "y": y, "s": s})
		con.register("t", table)
		query = f"SELECT count(*), coalesce(sum(x * y + 0.5 * x - y), 0) FROM t WHERE s < {t}"
		for _ in range(passes):
			c, acc = con.execute(query).fetchone()
			count += c
			total += float(acc)
	else:
		raise SystemExit(f"unknown library {lib}")
	return count, total


count, total = run()
print(count, repr(float(total)))
