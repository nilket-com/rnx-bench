"""Exact dyadic formulae shared with the 0445 calibration, with a per-pass sample."""
from pathlib import Path
import json
WINDOWS={65536:(8192,8192),1000000:(1024,1024),10000000:(16,16),100000000:(4,4)}
SERIAL_100M=(15,12)

def short_passes(mask,method,n):
	counts=SERIAL_100M if mask=='one' and n==100000000 else WINDOWS[n]
	return counts[method=='fused']

def program(method,n,k):
	axpy=method=='axpy'
	dst='' if axpy else 'let z = std::num::Array::filled(n, 0.0);'
	body='y[j] = y[j] + 0.5 * x[j];' if axpy else 'z[j] = x[j] * y[j] + x[j];'
	return f"""pub fn main(args) {{
	let n = {n};
	let x = std::num::Array::filled(n, 0.0);
	let y = std::num::Array::filled(n, 0.0);
	let i = 0;
	while i < n {{
		x[i] = ((i * 37 % 64) as f64) * 0.25 - 8.0;
		y[i] = ((i * 11 % 32) as f64) * 0.5 - 8.0;
		i += 1;
	}}
	{dst}
	let total = 0.0;
	let pass = 0;
	while pass < {k} {{
		let j = 0;
		while j < n {{
			{body}
			j += 1;
		}}
		total += {'y' if axpy else 'z'}[pass % n];
		pass += 1;
	}}
	println!("{{}}", total);
}}
""".replace('\n\t\n','\n')

if __name__=='__main__':
	expected={}
	for i,method in enumerate(['axpy','fused']):
		for n,counts in [*WINDOWS.items(),(100000000,SERIAL_100M)]:
			for k in (counts[i],4*counts[i]):
				name=f'{method}-{n}-{k}.rn'
				total=0
				for j in range(k):
					x=(j%n)*37%64-32
					y=(j%n)*11%32-16
					total+=4*y+(j+1)*x if i==0 else x*(y+2)
				expected[name]=[total/8]
				Path(name).write_text(program(method,n,k))
	Path('EXPECTED.json').write_text(json.dumps(expected,indent=2)+'\n')
