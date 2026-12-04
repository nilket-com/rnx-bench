"""Python contenders for the vector shootoff: LIBRARY KERNEL LENGTH PASSES.

Each library uses its own idiom for the kernel. Inputs are exact in binary64,
so every summation order gives the same total.
"""
import sys

lib, kernel, n, passes = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
FULL = sys.argv[5:] == ["full"]
A = 0.5


def plain():
	import itertools

	x = [(i * 37 % 64) * 0.25 - 8.0 for i in range(n)]
	y = [(i * 11 % 32) * 0.5 - 8.0 for i in range(n)]
	m = [v > 0.0 for v in x]
	total = 0
	for p in range(passes):
		if kernel == "sum":
			total += sum(x)
		elif kernel == "dot":
			total += sum(a * b for a, b in zip(x, y))
		elif kernel == "count":
			total += sum(m)
		elif kernel == "filtered":
			total += sum(v for v in x if v > 0.0)
		elif kernel == "axpy":
			y = [b + A * a for a, b in zip(x, y)]
		elif kernel == "fused":
			z = [a * b + a for a, b in zip(x, y)]
			total += z[p % n]
		elif kernel == "cumsum":
			c = list(itertools.accumulate(x))
			total += c[-1]
	if FULL:
		return y if kernel == "axpy" else z if kernel == "fused" else c
	if kernel == "axpy":
		total = sum(y)
	return total


def numpy_inputs():
	import numpy as np

	i = np.arange(n, dtype=np.int64)
	x = (i * 37 % 64).astype(np.float64) * 0.25 - 8.0
	y = (i * 11 % 32).astype(np.float64) * 0.5 - 8.0
	return x, y, x > 0.0


def numpy():
	import numpy as np

	x, y, m = numpy_inputs()
	total = 0
	for p in range(passes):
		if kernel == "sum":
			total += float(x.sum())
		elif kernel == "dot":
			total += float(x @ y)
		elif kernel == "count":
			total += int(np.count_nonzero(m))
		elif kernel == "filtered":
			total += float(x[x > 0.0].sum())
		elif kernel == "axpy":
			y += A * x
		elif kernel == "fused":
			z = x * y + x
			total += float(z[p % n])
		elif kernel == "cumsum":
			c = np.cumsum(x)
			total += float(c[-1])
	if FULL:
		return y if kernel == "axpy" else z if kernel == "fused" else c
	if kernel == "axpy":
		total = float(y.sum())
	return total


def pyarrow():
	import pyarrow as pa
	import pyarrow.compute as pc

	nx, ny, nm = numpy_inputs()
	x, y, m = pa.array(nx), pa.array(ny), pa.array(nm)
	total = 0
	for p in range(passes):
		if kernel == "sum":
			total += pc.sum(x).as_py()
		elif kernel == "dot":
			total += pc.sum(pc.multiply(x, y)).as_py()
		elif kernel == "count":
			total += pc.sum(m).as_py()
		elif kernel == "filtered":
			total += pc.sum(pc.filter(x, pc.greater(x, 0.0))).as_py()
		elif kernel == "axpy":
			y = pc.add(y, pc.multiply(x, A))
		elif kernel == "fused":
			z = pc.add(pc.multiply(x, y), x)
			total += z[p % n].as_py()
		elif kernel == "cumsum":
			c = pc.cumulative_sum(x)
			total += c[n - 1].as_py()
	if FULL:
		return y if kernel == "axpy" else z if kernel == "fused" else c
	if kernel == "axpy":
		total = pc.sum(y).as_py()
	return total


def pandas():
	import pandas as pd

	nx, ny, nm = numpy_inputs()
	x, y, m = pd.Series(nx), pd.Series(ny), pd.Series(nm)
	total = 0
	for p in range(passes):
		if kernel == "sum":
			total += float(x.sum())
		elif kernel == "dot":
			total += float(x.dot(y))
		elif kernel == "count":
			total += int(m.sum())
		elif kernel == "filtered":
			total += float(x[x > 0.0].sum())
		elif kernel == "axpy":
			y += A * x
		elif kernel == "fused":
			z = x * y + x
			total += float(z.iat[p % n])
		elif kernel == "cumsum":
			c = x.cumsum()
			total += float(c.iat[-1])
	if FULL:
		return y if kernel == "axpy" else z if kernel == "fused" else c
	if kernel == "axpy":
		total = float(y.sum())
	return total


def polars():
	import polars as pl

	nx, ny, nm = numpy_inputs()
	x, y, m = pl.Series(nx), pl.Series(ny), pl.Series(nm)
	total = 0
	for p in range(passes):
		if kernel == "sum":
			total += x.sum()
		elif kernel == "dot":
			total += x.dot(y)
		elif kernel == "count":
			total += m.sum()
		elif kernel == "filtered":
			total += x.filter(x > 0.0).sum()
		elif kernel == "axpy":
			y = y + A * x
		elif kernel == "fused":
			z = x * y + x
			total += z[p % n]
		elif kernel == "cumsum":
			c = x.cum_sum()
			total += c[-1]
	if FULL:
		return y if kernel == "axpy" else z if kernel == "fused" else c
	if kernel == "axpy":
		total = y.sum()
	return total


total = {"python": plain, "numpy": numpy, "pyarrow": pyarrow, "pandas": pandas, "polars": polars}[lib]()
if FULL:
	for method in ("tolist", "to_pylist", "to_list"):
		if hasattr(total, method):
			total = getattr(total, method)()
			break
	print("\n".join(repr(float(v)) for v in total))
else:
	print(int(total) if kernel == "count" else repr(float(total)))
