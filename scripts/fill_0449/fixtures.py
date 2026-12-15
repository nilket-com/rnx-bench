"""Fixed modular fills. Evaluate the oracle in integer quarters."""
from pathlib import Path
import json

LIMITS = {f'{mask}-{form}-{n}': bound
	for form in ('x','pair') for n in (10**7,10**8)
	for mask,bound in [('one',0.40),('all',0.15)]}
EXTRA = [f'{mask}-{form}-{n}' for form in ('x','pair') for n in (65536,10**6)
	for mask in ('one','all')] + ['one-fresh-100000000','all-fresh-100000000']

def require(condition,reason):
	if not condition:
		raise ValueError(reason)

def short_passes(mask,form,n):
	if form=='fresh':
		return 0
	return {65536:(512,256),10**6:(32,24),10**7:(12,8),10**8:(2,1)}[n][form=='pair']

def source(n,p,d):
	names="xy"[:d]
	x="((i * 37 % 8) as f64) * 0.5 - 2.0" if d==2 else "((i * 37 % 64) as f64) * 0.25 - 8.0"
	y="((i * 11 % 32) as f64) * 0.5 - 8.0"
	lines=["pub fn main(args) {",f"\tlet n = {n};"]
	lines.extend(f"\tlet {v} = std::num::Array::filled(n, 0.0);" for v in names)
	if p:
		lines.extend(["\tlet pass = 0;","\tlet total = 0.0;",f"\twhile pass < {p} {{",
			"\t\tlet i = 0;","\t\twhile i < n {"])
		lines.extend(f"\t\t\t{v}[i] = {expr};" for v,expr in zip(names,[x,y]))
		sample=" + ".join(f"{v}[pass % n]" for v in names)
		lines.extend(["\t\t\ti += 1;","\t\t}",f"\t\ttotal += {sample};","\t\tpass += 1;","\t}"])
	else:
		lines.append("\tlet total = "+' + '.join(f"{v}[n-1]" for v in names)+";")
	return "\n".join(lines+['\tprintln!("{}", total);','}', ''])

def expected(d,n,p):
	quarters = 0
	for t in range(p):
		j = t % n
		if d == 1:
			quarters += divmod(37*j,64)[1] - 32
		else:
			quarters += 2*(divmod(37*j,8)[1]+divmod(11*j,32)[1])-40
	return [quarters / 4]

def generate(write=False):
	root = Path(__file__).resolve().parent
	answers = {}
	for block in list(LIMITS)+EXTRA:
		mask,form,length = block.split('-')
		n = int(length)
		k = short_passes(mask,form,n)
		d = 1 if form=='x' else 2
		for p in sorted({1,k,4*k}):
			path = root / f'fill-{d}-{n}-{p}.rn'
			answers[path.name] = expected(d,n,p)
			if write:
				path.write_text(source(n,p,d))
			require(path.read_text()==source(n,p,d),path.name)
	path = root/'EXPECTED.json'
	if write:
		path.write_text(json.dumps(answers,indent=2,sort_keys=True)+'\n')
	require(json.loads(path.read_text())==answers,'oracle')

if __name__=='__main__':
	generate(True)
