"""Count programs and exact output oracles for ADR 0446."""
from pathlib import Path
import json

def short_passes(mask,method,n):
	if n==100000000 and mask=="one":return 2
	return {65536:1024,1000000:100,10000000:24,100000000:1}[n]

def program(method,n,k):
	pair=method.startswith('pair')
	mixed=n in (1000000,10000000) or method.endswith('mix')
	rhs='let y = std::num::Array::filled(n, 32);' if pair else 'let t = 32;'
	operand='y[j]' if pair else 't'
	setup='' if not mixed else """let i = 0;
	while i < n {
		x[i] = i * 37 % 64;
		i += 1;
	}"""
	return f"""pub fn main(args) {{
	let n = {n};
	let x = std::num::Array::filled(n, 1);
	{rhs}
	{setup}
	let total = 0;
	let pass = 0;
	while pass < {k} {{
		let j = 0;
		while j < n {{
			if x[j] < {operand} {{
				total += 1;
			}}
			j += 1;
		}}
		pass += 1;
	}}
	println!("{{}}", total);
}}
""".replace('\t\n','\n'),[n*k//(2 if mixed else 1)]

if __name__=='__main__':
	expected={}
	for n in (65536,1000000,10000000,100000000):
		for m in ['scalar','pair']+(['scalarmix','pairmix'] if n==100000000 else []):
			for factor in ((1,2,4,8) if n==100000000 and not m.endswith('mix') else (1,4)):
				p=factor*short_passes('P',m,n)
				name=f'{m}-{n}-{p}.rn'
				src,expected[name]=program(m,n,p)
				Path(name).write_text(src)
	Path('EXPECTED.json').write_text(json.dumps(expected,indent=2)+'\n')
