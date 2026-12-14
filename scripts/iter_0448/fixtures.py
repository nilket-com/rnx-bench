"""0448. Exact dyadic inputs. Role names designate programs on one binary."""
from pathlib import Path
import json
LIMITS={}
for op in ('sum','dot'):
	LIMITS['one-'+op+'-1000000']=1.15
	for cpu in ('one','all'):
		LIMITS[cpu+'-'+op+'-100000000']=1.05
for cpu in ('one','all'):
	LIMITS[cpu+'-collect-100000000']=1.0
LIMITS['all-compound-100000000']=1.10
EXTRA=['one-collect-1000000','one-sum-65536','one-dot-65536','one-compound-65536','all-ordered-100000000']
def short_passes(mask,m,n):
	if n==65536:return 4096
	if n==1000000:return dict(sum=1024,dot=640,collect=32)[m]
	if m=='collect':return 1
	if m=='ordered':return 2
	return (10 if m=='sum' else 6) if mask=='one' else (28 if m=='sum' else 14)

def program(method,n,k,it):
	xy='x.iter().zip(y.iter()).map(|(a, b)| '
	expr={'sum':'x.iter().sum()', 'dot':xy+'a * b).sum()', 'compound':xy+'a * b + 0.5 * a - b).sum()'}
	expr['ordered']=expr['compound']
	lines=['pub fn main(args) {',f'	let n = {n};','	let x = std::num::Array::filled(n, 2.0);']
	if method!='sum': lines+=['	let y = std::num::Array::filled(n, 3.0);']
	lines+=['	let total = 0.0;','	let pass = 0;',f'	while pass < {k} {{']
	if method=='collect':
		if it: lines+=['		let z = '+xy+'a * b + a).collect();']
		else: lines+=['		let z = std::num::Array::filled(n, 0.0);','		let j = 0;','		while j < n {','			z[j] = x[j] * y[j] + x[j];','			j += 1;','		}']
		lines+=['		total += z[pass % n];']
		value=8*k
	else:
		if method=='ordered' and not it:
			lines+=['		let j = 0;','		let s = 0.0;','		while j < n {','			s += x[j] * y[j] + 0.5 * x[j] - y[j];','			j += 1;','		}','		total += s;']
		else:
			rhs=expr[method] if it else ('x.sum()' if method=='sum' else 'x.dot(y)')
			lines+=['		total += '+rhs+';']
		# Exact rational reference, all intermediates and totals fit binary64.
		from fractions import Fraction
		a,b=Fraction(2),Fraction(3)
		v=a if method=='sum' else (a*b+a/2-b if method=='ordered' or (it and method=='compound') else a*b)
		value=int(v*n*k)
	lines+=['		pass += 1;','	}','	println!("{}", total);','}']
	return '\n'.join(lines)+'\n',[value]

if __name__=='__main__':
	expected={}
	for block in list(LIMITS)+EXTRA:
		mask,m,n=block.split('-')
		for factor in (1,4,0):
			p=factor*short_passes(mask,m,int(n)) or 1
			for role in ('today','iter'):
				name=f'{role}-{m}-{n}-{p}.rn'
				src,expected[name]=program(m,int(n),p,role=='iter')
				Path(name).write_text(src)
	Path('EXPECTED.json').write_text(json.dumps(expected,indent=2)+'\n')
