"""Eager comparisons and writers for the multi-core panels."""
import sys
import numpy as np

lib, op, rows, reps, pattern, output = sys.argv[1:]
n, passes = int(rows), int(reps)
count = op in ('scalar', 'pair')
if count:
	x = np.arange(n, dtype=np.int64)*37%64 if pattern == 'mix' else np.full(n, 32 if pattern == 'zero' else 1, dtype=np.int64)
	y = np.full(n, 32, dtype=np.int64) if op == 'pair' else 32
else:
	i = np.arange(n, dtype=np.int64)
	x = (i*37%64)*0.25 - 8.0
	y = (i*11%32)*0.5 - 8.0
	del i
total = 0
if lib == 'pyarrow':
	import pyarrow as pa
	import pyarrow.compute as pc
	x = pa.array(x)
	y = pa.array(y) if op != 'scalar' else pa.scalar(y)
	for p in range(passes):
		if count:
			total += pc.sum(pc.less(x, y)).as_py()
		else:
			if op == 'axpy':
				z = y = pc.add(y, pc.multiply(0.5, x))
			else:
				z = pc.add(pc.multiply(x, y), x)
			total += z[p%n].as_py()
elif lib == 'polars':
	import polars as pl
	x = pl.Series(x)
	if op != 'scalar':
		y = pl.Series(y)
	for p in range(passes):
		if count:
			total += (x < y).sum()
		else:
			if op == 'axpy':
				z = y = y + 0.5*x
			else:
				z = x*y + x
			total += z[p%n]
elif lib == 'numpy':
	for p in range(passes):
		if count:
			total += int(np.count_nonzero(x < y))
		else:
			if op == 'axpy':
				y += 0.5*x
				z = y
			else:
				z = x*y + x
			total += float(z[p%n])
else:
	raise ValueError(lib)
if output == 'full':
	print(*map(float, z.to_pylist() if lib == 'pyarrow' else z), sep='\n')
else:
	print(total)
