"""Fresh Python contender. Thread limits must be set by the parent before import."""
import sys
import numpy as np
from fixtures import CAP, expression, paired, require

lane, op, term, rows, reps, mode = sys.argv[1:]
n, passes = int(rows), int(reps)
i = np.arange(n, dtype=np.int64)
x = (i*37 % 8)*0.5 - 2.0
y = (i*11 % 32)*0.5 - 8.0 if paired(op) else None
del i
expr = expression(op)
bindings = dict(a=x, **(dict(b=y) if paired(op) else {}), **(CAP if op == "limits" else {}))
reduce = term == "sum"
if lane == "numpy":
	# Only expressions constructed from the closed rung list in fixtures.py.
	code = compile(expr, "<numpy rung>", "eval")
	def run():
		v = eval(code, {"__builtins__": {}}, bindings)
		return v.sum() if reduce else v
	threads = 1
elif lane == "numexpr":
	import os
	import numexpr as ne
	ne.set_num_threads(int(os.environ["NUMEXPR_NUM_THREADS"]))
	threads = ne.get_num_threads()
	code = "sum(" + expr + ")" if reduce else expr
	if mode == "explain":
		# Same double inputs, scalar captures and optimization as evaluate.
		for inst in ne.disassemble(ne.NumExpr(code, optimization="moderate")):
			print(*(arg.decode() for arg in inst if arg is not None))
		sys.exit()
	def run():
		return ne.evaluate(code, local_dict=bindings, optimization="moderate")
else:
	require(lane == "polars", lane)
	import polars as pl
	threads = pl.thread_pool_size()
	data = pl.DataFrame({k: v for k, v in bindings.items() if isinstance(v, np.ndarray)})
	value = eval(expr, {"__builtins__": {}}, {**CAP, "a": pl.col("a"), "b": pl.col("b")})
	query = data.lazy().select((value.sum() if reduce else value).alias("value"))
	if mode == "explain":
		print(query.explain())
		sys.exit()
	def run():
		v = query.collect()["value"]
		return v[0] if reduce else v
print("pool", threads, file=sys.stderr)
total = 0.
for p in range(passes):
	output = run()
	if mode == "full":
		print(*map(float, output), sep="\n")
	else:
		total += float(output if reduce else output[p % n])
	del output
if mode != "full":
	print(total)
