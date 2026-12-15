"""Run on optiplex. Keep the observer and the intentional fallback out of scoring."""
import os,subprocess,tempfile,json,time
from pathlib import Path
import wrapper,paired,thermal
from fixtures import generate

assert __debug__ and paired.snapshot()['host']=='optiplex'
generate()
os.sched_setaffinity(0,{4})
timeline=thermal.Timeline()
base=paired.HERE.parent/'base'
observer=paired.HERE.parent/'observer'
assert paired.sha(base)==(paired.HERE/'base.sha256').read_text().split()[0]
assert paired.sha(observer)=='d6de2b6f2d71d5721396dd98cafc41b0bba551ee85dafe3e39d5c62cf36338b3'

with tempfile.TemporaryDirectory() as d:
	root=Path(d)
	stat=root/'perf'
	env=dict(PATH='/usr/bin:/bin',HOME=d,LC_ALL='C',PERF_BUILDID_DIR=d)
	def launch(cmd,negative=False):
		before=thermal.snapshot([4])
		t=time.monotonic_ns()
		try:
			return wrapper.run(cmd,stat,paired.GROUP,env,root,negative=negative)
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
	wrapper.check(events,1000000,1)
	for v in (0,600000001):
		try:wrapper.check({'cpu_core/instructions/u':v,'cpu_atom/instructions/u':0},1000000,1)
		except ValueError:pass
		else:raise AssertionError('bad counter admitted')
	path=paired.HERE/'fill-1-1000000-1.rn'
	for binary,negative in [(base,False),(observer,False),(observer,True)]:
		cmd=[str(binary),'--color=never','run','--native=on','--budget',paired.BUDGET,'--debug-engine',str(path)]
		p=launch(cmd,negative)
		assert p.returncode==0 and float(p.stdout)==paired.EXPECTED[path.name][0]
		assert 'engine=execution native-requested=on' in p.stderr
		if binary==observer:
			assert p.stderr.count('end=1000000 status=Continue')==int(not negative),p.stderr
		events=paired.read_counter(stat.read_text(),'one')['events']
		print(binary.name,negative,p.stdout,p.stderr,events)
		if negative:
			try:wrapper.check(events,1000000,1)
			except ValueError:pass
			else:raise AssertionError('interpreter admitted')
		else:wrapper.check(events,1000000,1)
	assert wrapper.TIMEOUT==30
	wrapper.TIMEOUT=.1
	try:launch(['/bin/sleep','2'])
	except subprocess.TimeoutExpired:pass
	else:raise AssertionError('timeout missed')
print('PASS wrapper plants',len(timeline.flags),'flagged launches')
