"""Single expression specification, independent dyadic reference, and Rune source."""
from functools import lru_cache
from fractions import Fraction as F

RUNGS = dict(dot=1, compound=4, four=8, horner=16, limits=32)
KERNELS = ("sum", "dot", "filtered", "axpy", "fused", "cumsum")
LANES = ("iter", "today", "duckdb", "numpy", "numexpr", "polars", "omp")
CAP = dict(zip("cdefghij", (0.75, 1.5, 2., 3., 4., 5., 6., 7.)))


def require(ok, detail):
	if not ok:
		raise ValueError(detail)


def cells():
	for n in (10_000_000, 100_000_000):
		for threads in (1, 16):
			for op in RUNGS:
				for term in ("sum", "collect"):
					for lane in LANES:
						yield lane, op, term, n, threads
			for op in KERNELS:
				for lane in ("today", "duckdb"):
					yield lane, op, "kernel", n, threads


def writes(op, term):
	return term == "collect" or term == "kernel" and op in ("axpy", "fused", "cumsum")


def paired(op):
	return op in ("dot", "compound", "four", "axpy", "fused")


def stages(op):
	if op == "limits":
		return ["v" + "".join(sign + c for c in CAP) for sign in "+-+-"]
	if op == "horner":
		value = "1.0"
		for i in range(2, 10):
			value = f"({value}*a+{i}.0)"
		return [value]
	return {
		"sum": ["a"], "filtered": ["a"], "cumsum": ["a"],
		"dot": ["a*b"], "compound": ["a*b+0.5*a-b"],
		"four": ["a*b+a", "v*0.5+1.0", "v*0.75-0.25", "v*0.5+2.0"],
		"axpy": ["b+0.5*a"], "fused": ["a*b+a"],
	}[op]


def expression(op):
	value = "a"
	for stage in stages(op):
		value = stage.replace("v", f"({value})")
	return value


def inputs(kernel):
	return (64, 0.25, 8.0) if kernel else (8, 0.5, 2.0)


@lru_cache(None)
def period(op, term):
	# No evaluation of the generated expressions. Exact integer powers and rationals.
	values = []
	for i in range(64):
		x = F(i*37 % 64, 4) - 8 if term == "kernel" else F(i*37 % 8, 2) - 2
		y = F(i*11 % 32, 2) - 8
		z = {
			"sum": x, "dot": x*y, "compound": x*y + x/2 - y,
			"four": ((x*(y+1)/2 + 1)*F(3, 4) - F(1, 4))/2 + 2,
			"horner": sum((9-j)*x**j for j in range(9)),
			"limits": x, "filtered": max(x, 0), "axpy": y+x/2,
			"fused": x*(y+1), "cumsum": x,
		}[op]
		values.append(z)
	return values


def expected(op, term, n, passes, full=False, duck=False):
	values = period(op, term)
	q, r = divmod(n, 64)
	total = sum(values)*q + sum(values[:r])
	if not writes(op, term):
		return [float(total)] * passes if duck else [float(total*passes)]
	if full:
		rows = [values[i % 64] for i in range(n)]
		if op == "cumsum":
			from itertools import accumulate
			rows = list(accumulate(rows))
		return list(map(float, rows))
	if duck:
		if op == "cumsum":
			# Each x[i] contributes n-i times to the sum of prefixes.
			total = sum(v*(q*(n-i)-32*q*(q-1)+max(0, r-i)) for i, v in enumerate(values))
		return [n, float(total)] * passes
	if op == "cumsum":
		return [float(total*passes)]
	return [float(sum(values[(p % n) % 64] for p in range(passes)))]


def rune(lane, op, term, n, passes, full=False):
	mod, scale, sub = inputs(term == "kernel")
	lines = ["pub fn main(args) {", f"let n = {n};", "let x = std::num::Array::filled(n, 0.0);"]
	if paired(op):
		lines.append("let y = std::num::Array::filled(n, 0.0);")
	lines += ["let i = 0;", "while i < n {", f"x[i] = ((i * 37 % {mod}) as f64) * {scale} - {sub};"]
	if paired(op):
		lines.append("y[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0;")
	lines += ["i += 1;", "}"]
	if op == "limits":
		lines += [f"let {c} = {v};" for c, v in CAP.items()]
	lines += ["let total = 0.0;", "let pass = 0;"]
	buf = "let z = std::num::Array::filled(n, 0.0);"
	if term == "kernel" and writes(op, term):
		lines.append(buf)
	lines.append(f"while pass < {passes} {{")
	if lane == "iter":
		chain = "x.iter()" + (".zip(y.iter())" if paired(op) else "")
		for k, stage in enumerate(stages(op)):
			param = "v" if k or op == "limits" else "(a,b)" if paired(op) else "a"
			chain += f".map(|{param}|{stage})"
		lines.append(("let z = " if term == "collect" else "total += ") + chain + f".{term}();")
	elif op == "dot" and term != "collect":
		lines.append("total += x.dot(y);")
	elif op == "sum":
		lines.append("total += x.sum();")
	elif op == "filtered":
		# ADR 0451, published at 71a663ae, runs this terminal on several cores.
		lines.append("total += x.iter().sum_if(|a| a > 0.0);")
	else:
		if term != "kernel":
			lines.append(buf)
		if op == "cumsum":
			lines.append("let s = 0.0;")
		lines += ["let idx = 0;", "while idx < n {"]
		if op == "cumsum":
			lines.append("s += x[idx]; z[idx] = s;")
		elif op in ("axpy", "fused"):
			lines.append("z[idx] = " + expression(op).replace("a", "x[idx]").replace("b", "y[idx]") + ";")
		else:
			lines.append("let a = x[idx];")
			if paired(op):
				lines.append("let b = y[idx];")
			for j, stage in enumerate(stages(op)):
				value = stage.replace("v", f"stage{j}" if j else "a")
				lines.append(f"let stage{j+1} = {value};")
			lines.append(f"z[idx] = stage{len(stages(op))};")
		lines += ["idx += 1;", "}"]
		if term == "sum":
			lines.append("total += z.sum();")
	if writes(op, term):
		if full:
			lines.append('let h = 0; while h < n { println!("{}", z[h]); h += 1; }')
		else:
			lines.append("total += z[n - 1];" if op == "cumsum" else "total += z[pass % n];")
	lines += ["pass += 1;", "}"]
	if not full:
		lines.append('println!("{}", total);')
	return "\n".join(lines + ["}", ""])
