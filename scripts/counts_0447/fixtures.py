"""ADR 0447 full-scan programs and integer oracles."""
from pathlib import Path
import json

LIMITS={}
for m in ('scalar','pair'):
	for t in ('i','f'):
		LIMITS[f'one-{t}{m}-1000000']=0.35
	LIMITS[f'one-i{m}-100000000']=0.50
	LIMITS[f'all-i{m}-100000000']=0.90 if m=='scalar' else 1.02
EXTRA=[f'{mask}-i{m}{suffix}-{n}' for m in ('scalar','pair') for mask,suffix,n in
	[('one','mix',1000000),('all','mix',10000000),('all','nest',100000000),('one','',65536)]]

def short_passes(mask,method,n):
	if n==100000000:
		if mask=='one':return 2
		return 16 if 'scalar' in method else 12
	return {65536:1024,1000000:128,10000000:24}[n]

def program(method,n,k):
	pair='pair' in method
	mixed=method.endswith('mix')
	suffix='.0' if method.startswith('f') else ''
	rhs=f'let y = std::num::Array::filled(n, 32{suffix});' if pair else f'let t = 32{suffix};'
	operand='y[j]' if pair else 't'
	setup='' if not mixed else """let i = 0;
	while i < n {
		x[i] = i * 37 % 64;
		i += 1;
	}"""
	latch='' if method.endswith('nest') else 'pass += j % n;'
	return f"""pub fn main(args) {{
	let n = {n};
	let x = std::num::Array::filled(n, 1{suffix});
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
		{latch}
		pass += 1;
	}}
	println!("{{}}", total);
}}
""".replace('\t\t\n','\n').replace('\t\n','\n'),[n*k//(2 if mixed else 1)]

if __name__=='__main__':
	expected={}
	for b in list(LIMITS)+EXTRA:
		mask,m,n=b.split('-')
		for factor in (1,4):
			p=factor*short_passes(mask,m,int(n))
			name=f'{m}-{n}-{p}.rn'
			src,expected[name]=program(m,int(n),p)
			Path(name).write_text(src)
	Path('EXPECTED.json').write_text(json.dumps(expected,indent=2)+'\n')
