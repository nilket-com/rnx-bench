"""One-pass route evidence from the untimed observer overlay."""
import json,os,re,subprocess,sys,time
from pathlib import Path
from decimal import Decimal
from paired import BASE,BUDGET,EXPECTED,HERE,LIMITS,MASKS,sha,snapshot
from fixtures import EXTRA,TESTS,formula,source
from wrapper import UNTIMED
import thermal

BASE_OBSERVER='f62e4057149c50138951081445539e6b05e014d6df5e6741587606e31fc3b8ea'

def observed(block,role,stderr):
	mask,form,size=block.split('-')
	n=int(size)
	lines=stderr.splitlines()
	assert lines[0]=='rnx: engine=execution native-requested='+('off' if role=='off' else 'on')
	assert lines[-1]=='rnx: result=Unit'
	body=lines[1:-1]
	if role=='off':
		assert not body
		return 'off',0
	if role=='base' or form=='ordered':
		assert form in ('filtered','ordered')
		assert body[:4]==['LOADED header=9 filtered=false','LOADED header=28 filtered=true',
			'LOADED header=33 filtered=false','ACCEPT header=9 status=Continue']
		assert len(body)==6 and body[-1]=='ACCEPT header=28 status=Continue'
		assert re.fullmatch(rf'PAIR header=28 status=1 used={n+3} thread=ThreadId\([1-9]\d*\)',body[4])
		return '0417',1
	# One setup loop, one native entry, committed work and a successful exit.
	assert role=='comparison' and form in TESTS
	assert body[:2]==['LOADED header=9 filtered=false','ACCEPT header=9 status=Continue']
	route=body[2].split()
	assert len(route)==3 and route[:2]==['BEGIN',size] and route[2] in ('f64x2','portable','avx2')
	workers=set()
	ranges=[]
	for line in body[3:-1]:
		m=re.fullmatch(r'WORK (\d+) (\d+) ThreadId\(([1-9]\d*)\) ([01])',line)
		assert m
		lo,hi,tid,kept=map(int,m.groups())
		assert 0<=lo<hi<=n and lo%4096==0 and (hi==n or hi%4096==0)
		# Each measured interval contains complete periods, including an equality match.
		assert hi-lo>=64 and kept==1
		workers.add(tid)
		ranges.append((lo,hi))
	next_row=0
	for lo,hi in sorted(ranges):
		assert lo==next_row
		next_row=hi
	assert next_row==n and body[-1]==f'END {n} 1'
	assert len(workers)==1 if mask=='one' else 2<=len(workers)<=8
	return route[2],len(workers)

def cases():
	terms=[b for b in [*LIMITS,*EXTRA] if b.split('-')[1] in TESTS]
	loops=[b.replace('-filtered-','-ordered-') for b in LIMITS]
	# All distinct rnx programs and sizes once with native off, on CPU 4.
	off=list(dict.fromkeys(b for b in [*LIMITS,*EXTRA] if b.startswith('one-')))
	return ([('base',b) for b in LIMITS]+[('comparison',b) for b in loops+terms]
		+[('off',b) for b in off]+[('off',b.replace('-','-if_',1)) for b in terms if b.startswith('one-')])

def program(role,b):
	_,form,n=b.split('-')
	terminal=form.startswith('if_') if role=='off' else role=='comparison' and form in TESTS
	if form=="ordered" and n=="10000000":
		return HERE/source("filtered",int(n),1,False)
	return HERE/source(form.removeprefix('if_'),int(n),1,terminal)

def validate(row,role,b,clock,digests):
	mask,form,n=b.split('-')
	src=program(role,b)
	assert row['source']==sha(src) and row['binary']==digests[role]
	assert (row['role'],row['block'],row['passes'])==(role,b,1)
	assert row['cpus']==sorted(MASKS[mask]) and row['exit']==0
	clock.record(row,timed=False)
	assert [Decimal(x) for x in row['stdout'].split()]==EXPECTED[src.name]
	return observed(b,role,row['stderr'])

def verify(data):
	assert data['base']==(HERE/'base.sha256').read_text().split()[0]
	assert data['manifest']==sha(HERE/'SHA256SUMS')
	assert data['binaries']['base']==BASE_OBSERVER
	assert data['binaries']['off']==data['runner']
	assert len(set(data['binaries'].values())|{data['base']})==4
	clock=thermal.Timeline()
	for r,(role,b) in zip(data['rows'],cases(),strict=True):
		route,count=validate(r,role,b,clock,data['binaries'])
		assert (r['route'],r['participants'])==(route,count)
	assert data['flagged']==[r['start_ns'] for r in clock.flags]
	routes={r["route"] for r in data["rows"] if r["role"]=="comparison" and r["route"]!="0417"}
	assert len(routes)==1
	assert data['status']=='PASS'

def main(phase,manifest,runner,rev,runner_hash,observer,observer_hash):
	assert phase in ('prototype','candidate') and snapshot()['host']=='optiplex'
	assert rev!=BASE and re.fullmatch('[0-9a-f]{40}',rev)
	assert manifest==sha(HERE/'SHA256SUMS')
	subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=HERE,check=True)
	dst=Path(phase+'-witness.json')
	assert not dst.exists()
	raw=Path(phase+'-witness.jsonl')
	binaries=dict(base=BASE_OBSERVER,comparison=observer_hash,off=runner_hash)
	paths=dict(base=Path('observer').resolve(),comparison=Path(observer).resolve(),off=Path(runner).resolve())
	data=dict(phase=phase,runner=runner_hash,base=sha(Path('base')),manifest=manifest,
		revision=rev,binaries=binaries,rows=[])
	for role,path in paths.items():
		assert sha(path)==binaries[role]
		version=subprocess.check_output([path,'version'],text=True)
		assert 'monorepo '+(BASE if role=='base' else rev)+';' in version and 'dirty=false' in version
	clock=thermal.Timeline()
	with raw.open('x') as log:
		for role,b in cases():
			mask,form,n=b.split('-')
			source=program(role,b)
			cpus=sorted(MASKS[mask])
			os.sched_setaffinity(0,cpus)
			assert sorted(os.sched_getaffinity(0))==cpus
			cmd=[str(paths[role]),'--color=never','run','--native='+('off' if role=='off' else 'on'),
				'--budget',BUDGET,'--debug-engine',str(source)]
			env=dict(PATH='/usr/bin:/bin',HOME=str(Path.cwd()),LC_ALL='C',
				XDG_CACHE_HOME=str(Path.cwd()/('witness-cache-'+phase+'-'+role)))
			before=thermal.snapshot(cpus)
			t=time.monotonic_ns()
			p=subprocess.run(cmd,env=env,timeout=UNTIMED,capture_output=True,text=True)
			after=thermal.snapshot(cpus)
			row=dict(role=role,block=b,cmd=cmd,passes=1,source=sha(source),binary=binaries[role],
				exit=p.returncode,stderr=p.stderr,stdout=p.stdout,cpus=cpus,start_ns=t,elapsed=None,
				thermal_before=before,thermal_after=after,thermal_delta=thermal.difference(cpus,before,after))
			print(json.dumps(row),file=log,flush=True)
			row['route'],row['participants']=validate(row,role,b,clock,binaries)
			data['rows'].append(row)
	data.update(status='PASS',flagged=[r['start_ns'] for r in clock.flags])
	verify(data)
	dst.write_text(json.dumps(data)+'\n')
	print('PASS',dst,sha(dst))

if __name__=='__main__':
	main(*sys.argv[1:])
