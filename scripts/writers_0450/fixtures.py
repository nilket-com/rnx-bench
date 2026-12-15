"""Generate the original showdown writers and the allocation-once comparisons."""
from pathlib import Path
import json
from showdown import rune, expected, require

SCORED = [('axpy',10**7,1.02,.25),('axpy',10**8,1.02,.25),
	('compound',10**8,1.02,.28),('horner',4_000_000,.05,.01)]
MASKS = ('one','all')
LIMITS = {f'{mask}-{form}-{n}': bound for form,n,left,right in SCORED
	for mask,bound in zip(MASKS,(left,right))}
ORIGINAL = ['dot_collect']+[op+'_'+end for op in ('compound','four','horner','limits')
	for end in ('sum','collect')]+['axpy_kernel','fused_kernel','cumsum_kernel']
EXTRA = [f'{mask}-{form}-{n}' for form,n in [
	*((m,10**7 if m.startswith(('horner','limits')) else 10**8) for m in ORIGINAL),
	('axpy_kernel',65536),('axpy_kernel',10**6)] for mask in MASKS]
WITNESS = list(LIMITS)+[f'{mask}-{m}-{n}' for m in ORIGINAL for n in (10**7,10**8) for mask in MASKS]
OFF = [f'one-{m}-{10**7}' for m in ['axpy','compound','horner',*ORIGINAL]]+[
	'one-horner-4000000','one-horner_sum-4000000','one-horner_collect-4000000']

def short_passes(mask,form,n):
	return {65536:512,10**6:32,4_000_000:1,10**7:1 if form.startswith(('horner','limits')) else 10,10**8:1}[n]

def case(form,n,p):
	op,term = form.split('_') if '_' in form else (form,'kernel' if form=='axpy' else 'collect')
	code = rune('today',op,term,n,p)
	if form in ('compound','horner'):
		buf = 'let z = std::num::Array::filled(n, 0.0);\n'
		require(code.count(buf)==1 and code.count('while pass')==1,form)
		code = code.replace(buf,'').replace('while pass',buf+'while pass')
	return code,expected(op,term,n,p)

def generate(write=False):
	root = Path(__file__).resolve().parent
	answers = {}
	for block in sorted(set(WITNESS+OFF+EXTRA)):
		mask,form,length = block.split('-')
		n = int(length)
		k = short_passes(mask,form,n)
		for p in sorted({1,k,4*k} if block in LIMITS or block in EXTRA else {1}):
			path = root / f'{form}-{n}-{p}.rn'
			code,answer = case(form,n,p)
			answers[path.name] = answer
			if write:
				path.write_text(code)
			require(path.read_text()==code,path.name)
	path = root/'EXPECTED.json'
	if write:
		path.write_text(json.dumps(answers,indent=2,sort_keys=True)+'\n')
	require(json.loads(path.read_text())==answers,'oracle')

if __name__=='__main__':
	generate(True)
