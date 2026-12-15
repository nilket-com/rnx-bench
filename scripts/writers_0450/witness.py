"""One-pass route evidence, independent of the timing processes."""
import json,os,re,subprocess,sys,time
from pathlib import Path
from decimal import Decimal
from paired import BASE,BUDGET,EXPECTED,HERE,LIMITS,MASKS,sha,snapshot
from fixtures import WITNESS,OFF
from wrapper import UNTIMED
import thermal

BASE_OBSERVER='a29d6b0bc1d7c193921d2f438eeb55561e3736fc1c14dd02c541fb1bae59e25c'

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
	two=form.split('_')[0] in ('axpy','compound','four','dot','fused')
	carried=form=='cumsum_kernel'
	init=[]
	for line in body:
		if not line.startswith('INIT '):break
		_,d,lo,hi=line.split()
		assert int(d)==1+two
		init.append((int(lo),int(hi)))
	def tiles(width):
		return [(i,min(i+width,n)) for i in range(0,n,width)]
	assert sorted(init)==tiles(16384)
	work=body[len(init):]
	if role=='base' and form=='horner':
		assert work==[f'INTERP {j}' for j in range(0,n,1024)]
		return 'interpreter',1
	live=role=='comparison'
	cert='CERT '+' '.join(str(v).lower() for v in (two,live,live and not carried))
	assert work[0]==cert
	if mask=='one' or not live or carried:
		want=[f'SERIAL {str(live).lower()} {lo} {hi}' for lo,hi in tiles(16384 if live else 1024)]
		assert work[1:]==want
		return ('carried' if carried else 'live' if live else 'staged'),1
	jobs=[]
	workers=set()
	for line in work[1:]:
		tag,who,lo,hi=line.split()
		assert tag=='PAR' and re.fullmatch(r'ThreadId\([1-9][0-9]*\)',who)
		jobs.append((int(lo),int(hi)))
		workers.add(who)
	assert sorted(jobs)==tiles(16384)
	assert 2<=len(workers)<=8
	if form=='fused_kernel':assert len(workers)==8
	return 'parallel',len(workers)

def cases():
	return [('base',b) for b in LIMITS]+[('comparison',b) for b in WITNESS]+[('off',b) for b in OFF]

def validate(row,role,b,clock,digests):
	mask,form,n=b.split('-')
	src=HERE/f'{form}-{n}-1.rn'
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
			source=HERE/f'{form}-{n}-1.rn'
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
