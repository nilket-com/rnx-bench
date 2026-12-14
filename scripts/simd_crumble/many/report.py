"""Replay the frozen Optiplex receipts. Run in the receipt directory."""
import json
import math
from pathlib import Path
from statistics import median

import suite as s
from suite import require, sha

LABELS = dict(entry='rnx, once per scan',cpu4='rnx, once per scan on CPU 4',rnx='rnx',one='rnx, one CPU',numpy='NumPy',pyarrow='PyArrow',polars='Polars',
	omp='C OpenMP',simd='C SIMD, one CPU',java='Java parallel streams')
PANELS = [('Reductions',s.RED),('Writers',s.WRITE),('Comparison counts',s.COUNT)]
TITLE = dict(sum='x.sum()',dot='x.dot(y)',axpy='AXPY',fused='Fused',scalar='x[j] < t',pair='x[j] < y[j]')

def rows(path):
	return list(map(json.loads,path.read_text().splitlines()))

def check(r,cell,p,rnd,observer=False):
	lane,op,n = cell
	require((tuple(r['cell']),r['p'],r['rnd'])==(tuple(cell),p,rnd),r)
	require(r['cpu']==([4] if lane in ('one','simd','cpu4') else s.MASK),r)
	require(r['pattern']==s.pattern(n) and not r['full'] and r['exit']==0 and r['ns']>0,r)
	require(list(map(float,r['stdout'].split()))==s.expected(op,n,p,r['pattern']),r)
	cmd = s.command(*cell,p,r['pattern'],False,observer)
	if lane in ('numpy','pyarrow','polars'):
		# The working directory on the replay machine can differ.
		require(Path(r['cmd'][2]).parts[-2:]==Path(cmd[2]).parts[-2:],r)
		cmd[2] = r['cmd'][2]
	require(r['cmd']==cmd,r)
	if observer:
		return s.participation(r['stderr'],*cell,p)
	require(not r['stderr'],r)

def pilots(folder, d):
	last = {}
	for row in rows(folder/'size.jsonl'):
		c = tuple(row['cell'])
		check(row,c,row['p'],0)
		last[c,row['p']] = row['ns']/1e9
	for c in s.cells(d['group']):
		k = d['counts'][s.key(c)]
		a,b = last[c,k],last[c,4*k]
		require(b-a>=0.65 and d['seconds'][s.key(c)]==a+b,c)
	require(d['estimate']==math.ceil(sum(d['seconds'].values())*s.ROUNDS),'estimate')

def correctness(scan=False):
	want = []
	for op in s.RED+s.WRITE+s.COUNT:
		for lane in (s.SCAN_LANES if scan and op in s.COUNT else s.LANES)+['scalar']+(['java'] if op in s.RED else []):
			for pat in (['mix','zero','all'] if op in s.COUNT else ['all']):
				want.append(([lane,op,67],5,pat,op in s.WRITE))
			if op in s.WRITE:
				want.append(([lane,op,67],71,'all',False))
	for row,(cell,p,pat,full) in zip(rows(Path('scan/controls.jsonl' if scan else 'controls.jsonl')),want,strict=True):
		require((row['cell'],row['p'],row['pattern'],row['full'])==(cell,p,pat,full),row)
		require(row['exit']==0 and list(map(float,row['stdout'].split()))==
			s.expected(cell[1],67,p,pat,full),row)

def replay(group):
	f = Path('scan/counts' if group=='counts' else group)
	d = json.loads((f/'freeze.json').read_text())
	w = json.loads((f/'witness.json').read_text())
	t = json.loads((f/'RUN.json').read_text())
	require(w==dict(observer=sha(f/'observe.jsonl'),freeze=sha(f/'freeze.json')),w)
	require(t['samples']==sha(f/'samples.jsonl') and t['witness']==sha(f/'witness.json'),t)
	require(0<t['finish']-t['start']<=2700 and d['estimate']*1.15<=2700,t)
	require(d['group']==group and d['order']==json.loads(json.dumps(list(s.schedule(group)))),group)
	cells = s.cells(group)
	require(set(d['counts'])==set(map(s.key,cells)),group)
	pilots(f,d)
	active = {}
	obs = [(c,m*d['counts'][s.key(c)]) for c in cells if c[0] in ('rnx','one','entry','cpu4') for m in (1,4)]
	for r,(cell,p) in zip(rows(f/'observe.jsonl'),obs,strict=True):
		active.setdefault(cell,[]).extend(check(r,cell,p,-1,True))
	values = {}
	for r,(rnd,cell,m) in zip(rows(f/'samples.jsonl'),s.schedule(group),strict=True):
		check(r,cell,m*d['counts'][s.key(cell)],rnd)
		values[cell,rnd,m] = r['ns']
	out = {}
	for c in cells:
		k = d['counts'][s.key(c)]
		slopes = [(values[c,i,4]-values[c,i,1])/(3*k*c[2]) for i in range(1,s.ROUNDS+1)]
		require(min(slopes)>0,(c,slopes))
		out[c] = median(slopes),max(slopes)/min(slopes)-1,k
	return out,active,d['hashes'],t

def table(data,ops,n,lanes):
	print('| Contender | '+' | '.join(TITLE[op] for op in ops)+' | '+TITLE[ops[0]]+' spread | '+TITLE[ops[1]]+' spread | k (1 / 2) |')
	print('|---|---:|---:|---:|---:|---:|')
	for lane in lanes:
		a,b = (data[lane,op,n] for op in ops)
		name = LABELS[lane]
		if ops==s.COUNT:
			name = {'rnx':'rnx, repeated scans, cache reuse','one':'rnx, nested on CPU 4'}.get(lane,name)
		print(f'| {name} | {a[0]:.3f} | {b[0]:.3f} | {a[1]:.1%} | {b[1]:.1%} | {a[2]} / {b[2]} |')
	print()

def report():
	correctness()
	a,wa,ha,ta = replay('first')
	b,wb,hb,tb = replay('second')
	require(ha==hb and ta['finish']<tb['start'],'sessions')
	correctness(True)
	c,wc,hc,tc = replay('counts')
	require(tb['finish']<tc['start'],'count session')
	for name,digest in ha.items():
		if name.endswith('/suite.py'):
			require(digest=='b234c1f6de16860882d6336cb32e008831a14a1e0f9ddf7ab5330512769080a3',name)
			continue
		if name.endswith('/instrument.py'):
			require(digest=='c317d297a0b903dc2a4a05ac3525756b091d9fc946040d681e8ed76467bb57ea',name)
			continue
		if '/scripts/' in name:
			local = s.HERE.parents[1]/name.split('/scripts/')[1]
			require(sha(local)==digest,name)
		elif name in ('versions.json','rnx','witness','witness.patch'):
			require(sha(name)==digest,name)
	for name,digest in hc.items():
		if '/scripts/' in name:
			local = s.HERE.parents[1]/name.split('/scripts/')[1]
			require(sha(local)==digest,name)
		elif name in ('witness','witness.patch'):
			require(sha('scan/'+name)==digest,name)
		else:
			require(ha[name]==digest,name)
	data = {cell:v for cell,v in (a|b).items() if cell[1] not in s.COUNT}|c
	active = {cell:v for cell,v in (wa|wb).items() if cell[1] not in s.COUNT}|wc
	print('# Multi-core array operations on Optiplex · rnx `aac5501e`\n')
	print('Median nanoseconds per element over seven rounds. Lower is faster. Spread is the largest round slope divided by the smallest, minus one. The two k values give the short pass counts in column order.\n')
	print('The i7-12700K had eight performance cores online with two logical CPUs each. Single-CPU rows use CPU 4. All others share CPUs 0–15. Native rnx uses at most eight participants including the caller. Python libraries and OpenMP use their default thread counts, which can be below 16.\n')
	for heading,ops in PANELS:
		print('## '+heading+'\n')
		if ops==s.RED:
			print('The f64 arrays use exact inputs x[j] = (37j mod 64) / 4 − 8 and y[j] = (11j mod 32) / 2 − 8. NumPy uses sum and @, PyArrow uses sum and multiply followed by sum, and Polars uses Series.sum and Series.dot. The inputs give exact totals in every order. The Java rows appear separately below.\n')
		if ops==s.WRITE:
			print('AXPY updates y in place in rnx with `y[j] = y[j] + 0.5 * x[j]`. Fused writes `z[j] = x[j] * y[j] + x[j]`. Each pass samples output row p modulo n.\n')
		if ops==s.COUNT:
			print('Each pass compares packed i64 values with 32 or a second array filled with 32. At 10M, (37j mod 64) gives half hits. At 100M every x value is 1 and every row matches. The first two rnx rows enter once per full scan. Each parallel scan creates and joins its own helpers. The outer loop adds `j % n` (zero at exit) to prevent combining passes. Both nested rows are context only. The parallel nest runs all passes per 32,768-row slice, reusing cache and amortizing thread setup. The nested CPU 4 run stays sequential.\n')
		for n in s.old.SIZES:
			print(f'### {n:,} elements\n')
			single,many = ('cpu4','entry') if ops==s.COUNT else ('one','rnx')
			table(data,ops,n,['entry','cpu4',*s.LANES[2:],'rnx','one'] if ops==s.COUNT else s.LANES)
			print('rnx speedup over CPU 4 is '+' and '.join(f"{data[single,op,n][0]/data[many,op,n][0]:.2f}× for `{TITLE[op]}`" for op in ops)+'.\n')
	print('## Java parallel streams\n')
	print('This block uses the rnx samples from the reductions panel. Each fresh JVM runs eight warmup passes before the measured passes, with a 3–4 GiB heap and 15 common-pool workers plus the caller.\n')
	for n in s.old.SIZES:
		print(f'### {n:,} elements\n')
		table(data,s.RED,n,['rnx','java'])
	print('## Method and provenance\n')
	print('Each round shuffles fresh k and 4k processes with a generator seeded at 445. The slope is the elapsed wall-time difference divided by 3kn. It estimates steady-state work by subtracting setup. Each process must match an exact integer or dyadic oracle. Separate small checks compare every writer element.\n')
	for lane in ('rnx','one'):
		values = [v for cell,arr in active.items() if cell[0] in (lane,'entry' if lane=='rnx' else 'cpu4') for v in arr]
		span = str(min(values)) if min(values)==max(values) else f"{min(values)}–{max(values)}"
		noun = "participant" if span=="1" else "participants"
		print(f'The untimed witness on {"CPU 4" if lane=="one" else "CPUs 0–15"} recorded {span} active {noun} per scan across both pass counts.\n')
	print('C SIMD and OpenMP use `-ffast-math`, which permits reassociation in sum and dot. Native rnx `x.sum()` and `x.dot(y)` use the fixed order of ADR 0444, giving bit-for-bit identical results across core counts for these inputs. NumPy, PyArrow and Polars writers allocate a temporary or a new array on each pass. Java uses a parallel double stream for sum and a parallel index stream with `IntStream.mapToDouble` for dot.\n')
	print('Harness [instructions](../scripts/simd_crumble/many/README.md). C SIMD uses GCC with `-O3 -march=native -ffast-math`. OpenMP adds `-fopenmp`.\n')
	v = json.loads(Path('versions.json').read_text())
	print(f"Python {v['python']}, NumPy {v['numpy']}, PyArrow {v['pyarrow']}, Polars {v['polars']}, {v['gcc']}, Temurin 25.0.5.1+2.\n")
	print(f"Runner SHA-256 `{ha['rnx']}`.\n")
	print('The first two sessions supply the writer and reduction panels. The third replaces every count measurement from those sessions, interleaving the new once-per-scan rows with the nested and library rows. The separate witness checked P = 1 on every entry in the new rows.\n')
	for group,t in [('first',ta),('second',tb),('counts',tc)]:
		print(f"- {group.capitalize()} session ({', '.join(s.GROUPS[group])}), {t['finish']-t['start']:.1f} seconds, samples SHA-256 `{t['samples']}`.")

if __name__=='__main__':
	report()
