"""ADR 0451. Frozen sources, independent quarter-unit sums and kept flags."""
from pathlib import Path
import json
import hashlib
from showdown import rune, require
from cli import query

MASKS = ('one','all')
SIZES = (10**7,10**8)
LIMITS = {f'{mask}-filtered-{n}': bound for n,right in zip(SIZES,(.22,.20))
	for mask,bound in zip(MASKS,(.70,right))}
TESTS = dict(filtered='a > 0.0', negzero='a > -0.0', ge='a >= 1.0', eq='a == -0.0', capture='a > t')
EXTRA = [f'{mask}-{form}-{10**8}' for form in [*list(TESTS)[1:],'iter','sum','ordered'] for mask in MASKS]
DUCK = {(n,mask):k for n,ks in zip(SIZES,[(11,75),(2,10)]) for mask,k in zip(MASKS,ks)}

def short_passes(mask,form,n):
	if form=='filtered':
		return {10**7:40,10**8:4}[n]
	return 2

def source(form,n,p,terminal):
	require(not terminal or form in TESTS,form)
	return f'{"if_" if terminal else ""}{form}-{n}-{p}.rn'

def timed_source(form,n,p,role,phase):
	return source(form,n,p,role=='comparison' and phase!='aa' and form in TESTS)

def formula(form,n):
	# 37 permutes the 64 residues. Count each quarter-unit value once per period.
	require(n%64==0,n)
	lo,hi={'filtered':(1,31),'negzero':(1,31),'ordered':(1,31),'ge':(4,31),
		'eq':(0,0),'capture':(5,31),'sum':(-32,31),'iter':(-32,31)}[form]
	kept=(hi-lo+1)*(n//64)
	return (lo+hi)*kept/8,kept

def case(form,n,p,terminal):
	code=rune('today','filtered','kernel',n,p)
	loop='let s = 0.0; let j = 0;\nwhile j < n { let a = x[j]; if a > 0.0 { s += a; } j += 1; }\ntotal += s;'
	require(code.count(loop)==1,form)
	if form in ('iter','sum'):
		body='total += x.iter().sum();' if form=='iter' else 'total += x.sum();'
	else:
		pred=TESTS['filtered' if form=='ordered' else form]
		body=f'total += x.iter().sum_if(|a| {pred});' if terminal else loop.replace('a > 0.0',pred)
		if form=='capture':
			code=code.replace('let total','let t = 1.0;\nlet total')
	return code.replace(loop,body)

def generate(write=False):
	root=Path(__file__).resolve().parent
	def save(name,data):
		path=root/name
		if write:path.write_text(data)
		require(path.read_bytes()==data.encode(),name)
	answers={}
	for b in [*LIMITS,*EXTRA,'one-ordered-1000000']:
		mask,form,length=b.split('-')
		n=int(length)
		k=short_passes(mask,form,n)
		for p in sorted({1,k,4*k} if n!=10**6 else {1}):
			for terminal in ([False,True] if form in TESTS else [False]):
				name=source(form,n,p,terminal)
				save(name,case(form,n,p,terminal))
				answers[name]=[formula(form,n)[0]*p]
	for (n,mask),k in DUCK.items():
		for p in (k,4*k):
			name=f'duck-{mask}-{n}-{p}.sql'
			sql=query('filtered','kernel',n,1 if mask=='one' else 16,p,'measure')
			save(name+".sha256",hashlib.sha256(sql.encode()).hexdigest()+"\n")
			answers[name]=[formula('filtered',n)[0]]*p
	save('EXPECTED.json',json.dumps(answers,sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
	generate(True)
