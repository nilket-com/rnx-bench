"""Run on optiplex. Keep the observer and the intentional fallback out of scoring."""
import os,subprocess,tempfile,json,time
from pathlib import Path
import wrapper,paired,thermal
from fixtures import generate

if not __debug__:raise RuntimeError("guard assertions disabled")
assert __debug__ and paired.snapshot()['host']=='optiplex'
generate()
os.sched_setaffinity(0,{4})
timeline=thermal.Timeline()
base=paired.HERE.parent/'base'
observer=paired.HERE.parent/'observer'
assert paired.sha(base)==(paired.HERE/'base.sha256').read_text().split()[0]
from witness import BASE_OBSERVER,observed
assert paired.sha(observer)==BASE_OBSERVER

with tempfile.TemporaryDirectory() as d:
	root=Path(d)
	stat=root/'perf'
	env=dict(PATH='/usr/bin:/bin',HOME=d,LC_ALL='C',PERF_BUILDID_DIR=d)
	def launch(cmd,negative=False,seconds=30):
		before=thermal.snapshot([4])
		t=time.monotonic_ns()
		try:
			return wrapper.run(cmd,stat,paired.GROUP,env,root,negative=negative,seconds=seconds)
		finally:
			end=time.monotonic_ns()
			after=thermal.snapshot([4])
			row=dict(cmd=cmd,negative=negative,start_ns=t,elapsed=end-t,cpus=[4],
				thermal_before=before,thermal_after=after,thermal_delta=thermal.difference([4],before,after))
			timeline.record(row)
			print(json.dumps(row),flush=True)
	p=launch(['/usr/bin/env'])
	assert p.returncode==0 and 'PERF_BUILDID_DIR=' not in p.stdout
	events=paired.read_counter(stat.read_text(),'one')['events']
	wrapper.check(events,1000000,1,"ordered","base","aa")
	for v in (0,700000001):
		try:wrapper.check({'cpu_core/instructions/u':v,'cpu_atom/instructions/u':0},1000000,1,"ordered","base","aa")
		except ValueError:pass
		else:raise AssertionError('bad counter admitted')
	path=paired.HERE/'ordered-1000000-1.rn'
	for binary,negative in [(base,False),(observer,False),(observer,True)]:
		cmd=[str(binary),'--color=never','run','--native=on','--budget',paired.BUDGET,'--debug-engine',str(path)]
		p=launch(cmd,negative)
		assert p.returncode==0 and float(p.stdout)==paired.EXPECTED[path.name][0]
		assert 'engine=execution native-requested=on' in p.stderr
		if binary==observer:
			if negative:assert "PAIR " not in p.stderr and "ACCEPT " not in p.stderr
			else:assert observed("one-ordered-1000000","base",p.stderr)==("0417",1)
		events=paired.read_counter(stat.read_text(),'one')['events']
		print(binary.name,negative,p.stdout,p.stderr[:220],events)
		if negative:
			try:wrapper.check(events,1000000,1,"ordered","base","aa")
			except ValueError:pass
			else:raise AssertionError('interpreter admitted')
		else:wrapper.check(events,1000000,1,"ordered","base","aa")
	try:launch(["/bin/sleep","2"],seconds=.1)
	except subprocess.TimeoutExpired:pass
	else:raise AssertionError('timeout missed')
print('PASS wrapper plants',len(timeline.flags),'flagged launches')
