"""Optiplex multi-core comparison. Run from a new directory with rnx and witness."""
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import multicore as old

REV = 'a173bbe4af0a9142908c7b6c391bed1214800d1c'
PYTHON = Path.home()/'work/rnx-bench/.venv/bin/python'
JAVA = Path.home()/'.cache/coursier/arc/https/github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%252B2/OpenJDK25U-jdk_x64_linux_hotspot_25.0.5.1_2.tar.gz/jdk-25.0.5.1+2/bin/java'
JVM = ['-Xms3g','-Xmx4g','-Djava.util.concurrent.ForkJoinPool.common.parallelism=15']
GROUPS = {'first':['axpy','sum'], 'second':['fused','dot']}
GROUPS['counts'] = ['scalar','pair']
RED = ('sum','dot')
WRITE = ('axpy','fused')
COUNT = ('scalar','pair')
LANES = ['rnx','one','numpy','pyarrow','polars','omp','simd']
SCAN_LANES = ['entry','cpu4',*LANES]
MASK = list(range(16))
# rnx runs its modular fill on the shared scheduler from this length.
PARALLEL_ROWS = 1_000_000
ROUNDS = 7
SEED = 445

def require(ok, detail):
	if not ok:
		raise ValueError(detail)

def sha(p):
	return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def save(path, row):
	with Path(path).open('x') as f:
		json.dump(row, f, indent=1)

def cells(group):
	if group=='counts':
		return [(lane,op,n) for op in COUNT for n in old.SIZES for lane in SCAN_LANES]
	return [(lane,op,n) for op in GROUPS[group] for n in old.SIZES
		for lane in LANES + (['java'] if op in RED else [])]

def pattern(n):
	return 'mix' if n == 10_000_000 else 'all'

def expected(op,n,p,pat,full=False):
	def x(i): return (i*37%64)*0.25-8
	def y(i): return (i*11%32)*0.5-8
	if op in COUNT:
		hits = {'zero':0, 'all':n, 'mix':(n//64)*32+sum(i*37%64 < 32 for i in range(n%64))}
		return [hits[pat]*p]
	if op in RED:
		def row(i): return x(i) if op == 'sum' else x(i)*y(i)
		return [p*((n//64)*sum(map(row,range(64)))+sum(map(row,range(n%64))))]
	def value(i,q): return y(i)+0.5*q*x(i) if op == 'axpy' else x(i)*y(i)+x(i)
	if full:
		return [value(i,p) for i in range(n)]
	return [sum(value(i%n,i+1) for i in range(p))]

def source(op,n,p,pat,full):
	if op in RED:
		return old.rune_source(op,n,p)
	base = HERE.parents[1]
	if op in WRITE:
		s = (base/f'writers_0445/{op}-10000000-16.rn').read_text()
		if full:
			out = 'y' if op == 'axpy' else 'z'
			s = s.replace('println!("{}", total);', 'let h = 0; while h < n { println!("{}", '+out+'[h]); h += 1; }')
		return s.replace('n = 10000000;',f'n = {n};').replace('pass < 16',f'pass < {p}')
	size,k = (10000000,24) if pat == 'mix' else (100000000,1)
	s = (base/f'counts_0446/{op}-{size}-{k}.rn').read_text()
	if pat == 'zero':
		s = s.replace('filled(n, 1)','filled(n, 32)')
	return s.replace(f'n = {size};',f'n = {n};').replace(f'pass < {k}',f'pass < {p}')

def build():
	require(REV in subprocess.check_output(['./rnx','version'],text=True),REV)
	Path('src').mkdir()
	old.build(Path.cwd())
	for kind, flags in [('scalar',['-O2','-fno-tree-vectorize','-ffp-contract=off']),
		('simd',['-O3','-march=native','-ffast-math']),('omp',['-O3','-march=native','-ffast-math','-fopenmp'])]:
		subprocess.run(['gcc',*flags,HERE/'kernels.c','-o','new-'+kind],check=True)
	subprocess.run([JAVA.with_name('javac'),'-d','.',HERE/'Parallel.java'],check=True)
	v = old.versions(type('Args',(),dict(rnx='./rnx',python=str(PYTHON))))
	v['jdk'] = subprocess.check_output([JAVA,'--version'],text=True)
	require('25.0.5.1' in v['jdk'] and 'dirty=false' in v['rnx'] and v['host']=='optiplex',v)
	save('versions.json',v)

def command(lane,op,n,p,pat,full,observer):
	if lane in ('entry','cpu4'):
		path = Path(f'src/entry-{op}-{n}-{p}-{pat}.rn')
		text = source(op,n,p,pat,full).replace('pass += 1;', 'pass += j % n;\n\t\tpass += 1;')
		require(text.count('pass += j % n;')==1,op)
		if not path.exists():
			path.write_text(text)
		require(path.read_text()==text,path)
		return ['./witness' if observer else './rnx','--color=never','run','--native=on','--budget',str(2**40-1),str(path)]
	if lane in ('one','rnx'):
		src = Path(f'src/{op}-{n}-{p}-{pat}-{full}.rn')
		s = source(op,n,p,pat,full)
		if not src.exists():
			src.write_text(s)
		require(src.read_text()==s,src)
		return ['./witness' if observer else './rnx','--color=never','run','--native=on','--budget',str(2**40-1),str(src)]
	args = [op,str(n),str(p)]
	if lane=='java':
		return [str(JAVA),*JVM,'-cp','.','Parallel',*args]
	if op not in RED:
		args += [pat,'full' if full else 'sample']
	if lane in ('scalar','omp','simd'):
		return [('./c-' if op in RED else './new-')+lane,*args]
	return [str(PYTHON),'-I',str(HERE.parent/'contender.py' if op in RED else HERE/'libraries.py'),lane,*args]

def participation(stderr,lane,op,n,p):
	lines = stderr.splitlines()
	one = lane in ('one','cpu4')
	if op in COUNT:
		passes = 1 if lane in ('entry','cpu4') else p
		units = math.ceil(n/32768)
		require(len(lines)==2*(p//passes),lines[:4])
		active = []
		for work,scan in zip(lines[::2],lines[1::2],strict=True):
			require(work.startswith(f'WORK {n} '),work)
			jobs = json.loads(work.split(' ',2)[2])
			require(len(jobs)==8 and all(type(v)==int and v>=0 for v in jobs),work)
			a = sum(v>0 for v in jobs)
			require(sum(jobs)==units and jobs[0]>0 and (a==1 if one else 2<=a<=8),work)
			require(scan==f'AVX2 {passes} {n*passes} {units}',scan)
			active.extend([a]*passes)
		return active
	if not one and n >= PARALLEL_ROWS:
		# Each program fills its inputs in one loop first. On more than one CPU that
		# loop runs as ADR 0449's parallel modular fill and reports through the writer hook.
		fill = lines[0] if lines else ''
		require(fill.startswith(f'WRITE {n} '),lines[:2])
		jobs = json.loads(fill[fill.index('['):])
		require(sum(jobs)==math.ceil(n/16384) and jobs[0]>0 and 2<=sum(j>0 for j in jobs)<=8,fill)
		lines = lines[1:]
	require(len(lines)==p,(op,len(lines),p,lines[:2]))
	active = []
	for line in lines:
		units = math.ceil(n/32768)
		if op in RED:
			if one:
				units = 1
			require(line.startswith(f'RED {n} {str(op=="dot").lower()} {units} '),line)
		if op in WRITE:
			units = math.ceil(n/16384)
			require(line.startswith(f'WRITE {n} '),line)
		jobs = json.loads(line[line.index('['):])
		a = sum(j>0 for j in jobs)
		require(sum(jobs)==units and jobs[0]>0 and (a==1 if one else 2<=a<=8),line)
		active.append(a)
	return active

def run(log,cell,p,rnd,pat=None,full=False,observer=False):
	lane,op,n = cell
	pat = pat or pattern(n)
	cpu = [4] if lane in ('one','simd','cpu4') else MASK
	cmd = command(lane,op,n,p,pat,full,observer)
	env = old.env(Path.cwd()/'cache')
	for key in ('JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS','_JAVA_OPTIONS','OMP_PROC_BIND','OMP_PLACES','GOMP_CPU_AFFINITY'):
		env.pop(key,None)
	os.sched_setaffinity(0,cpu)
	require(sorted(os.sched_getaffinity(0))==cpu,cpu)
	start = time.monotonic_ns()
	z = subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=45)
	ns = time.monotonic_ns()-start
	data = dict(cell=cell,p=p,rnd=rnd,pattern=pat,full=full,cmd=cmd,cpu=cpu,start=start,ns=ns,
		exit=z.returncode,stdout=z.stdout,stderr=z.stderr)
	with Path(log).open('a') as f:
		print(json.dumps(data),file=f)
	require(z.returncode==0 and list(map(float,z.stdout.split()))==expected(op,n,p,pat,full),data)
	if observer:
		participation(z.stderr,*cell,p)
	else:
		require(not z.stderr,z.stderr)
	return ns/1e9

def controls():
	for op in RED+WRITE+COUNT:
		for lane in (SCAN_LANES if op in COUNT else LANES)+['scalar']+(['java'] if op in RED else []):
			for pat in (['mix','zero','all'] if op in COUNT else ['all']):
				run('controls.jsonl',(lane,op,67),5,0,pat,op in WRITE)
			if op in WRITE:
				run('controls.jsonl',(lane,op,67),71,0)
	print('PASS controls.jsonl')

def fingerprints():
	files = [Path(p) for p in ('rnx','witness','witness.patch','versions.json','Parallel.class')]
	files += [Path(prefix+kind) for prefix in ('c-','new-') for kind in ('scalar','simd','omp')]
	files += [HERE.parents[1]/f'writers_0445/{op}-10000000-16.rn' for op in WRITE]
	files += [HERE.parents[1]/f'counts_0446/{op}-{n}-{k}.rn' for op in COUNT
		for n,k in [(10000000,24),(100000000,1)]]
	files += [HERE.parent/'multicore.c',HERE.parent/'vector.c']
	files += [JAVA,PYTHON, HERE.parent/'multicore.py', HERE.parent/'contender.py']
	files += [HERE/name for name in ('suite.py','kernels.c','libraries.py','Parallel.java','instrument.py')]
	return {str(path):sha(path) for path in files}

def schedule(group):
	rng = random.Random(SEED)
	for rnd in range(1,ROUNDS+1):
		jobs = [(cell,m) for cell in cells(group) for m in (1,4)]
		rng.shuffle(jobs)
		for c,m in jobs:
			yield rnd,c,m

def key(c):
	return '-'.join(map(str,c))

def size(group):
	folder = Path(group)
	folder.mkdir()
	counts, seconds = {}, {}
	for cell in cells(group):
		lane,op,n = cell
		# Choose a pilot from the previous reduction run and the 0445/0446 fixtures.
		ns = {'sum':0.12,'dot':0.24,'scalar':0.16,'pair':0.18,'axpy':0.5,'fused':0.6}[op]
		if lane not in ('rnx','omp','entry'):
			ns = 1.3 if lane in ('one','cpu4') else (3 if op in WRITE else 0.8)
		k = max(1,round(0.8e9/(3*n*ns)))
		for attempt in range(4):
			a,b = [run(folder/'size.jsonl',cell,q,0) for q in (k,4*k)]
			d = b-a
			if d > 2.6 and k > 1 and attempt < 3:
				k = max(1,round(k*1.65/d))
				continue
			if d >= 1.1 or (attempt==3 and d>=0.65):
				break
			k *= min(8,max(2,math.ceil(1.4/max(0.01,d))))
		else:
			raise ValueError((cell,a,b))
		counts[key(cell)] = k
		seconds[key(cell)] = a+b
	save(folder/'freeze.json',dict(group=group,hashes=fingerprints(),counts=counts,seconds=seconds,
		order=list(schedule(group)),estimate=math.ceil(ROUNDS*sum(seconds.values()))))
	print('PASS',folder/'freeze.json')

def load(group):
	folder = Path(group)
	d = json.loads((folder/'freeze.json').read_text())
	require(d['hashes']==fingerprints() and d['group']==group and
		d['order']==json.loads(json.dumps(list(schedule(group)))),group)
	return folder,d

def observe(group):
	folder,d = load(group)
	for c in cells(group):
		if c[0] in ('rnx','one','entry','cpu4'):
			for m in (1,4):
				run(folder/'observe.jsonl',c,d['counts'][key(c)]*m,-1,observer=True)
	save(folder/'witness.json',dict(observer=sha(folder/'observe.jsonl'),freeze=sha(folder/'freeze.json')))
	print('PASS',folder/'witness.json')

def measure(group):
	folder,d = load(group)
	require(d['estimate']*1.15<=2700,d['estimate'])
	require(json.loads((folder/'witness.json').read_text())==
		dict(observer=sha(folder/'observe.jsonl'),freeze=sha(folder/'freeze.json')),group)
	log = folder/'samples.jsonl'
	require(not log.exists(),log)
	start = time.time()
	for rnd,c,m in d['order']:
		run(log,c,d['counts'][key(c)]*m,rnd)
	finish = time.time()
	require(finish-start<=2700,finish-start)
	save(folder/'RUN.json',dict(start=start,finish=finish,samples=sha(log),witness=sha(folder/'witness.json')))
	print('PASS',folder/'RUN.json')

if __name__=='__main__':
	{'build':build,'controls':controls,'size':size,'observe':observe,'measure':measure}[sys.argv[1]](*sys.argv[2:])
