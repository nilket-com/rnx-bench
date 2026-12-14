"""Exercise the actual perf launch, environment scrub, timeout and ceiling."""
import os,subprocess,tempfile
from pathlib import Path
import wrapper,paired
assert __debug__ and paired.snapshot()['host']=='optiplex'
os.sched_setaffinity(0,{4})
with tempfile.TemporaryDirectory() as d:
	root=Path(d)
	stat=root/'perf'
	env=dict(PATH='/usr/bin:/bin',HOME=d,LC_ALL='C',PERF_BUILDID_DIR=d)
	p=wrapper.run(['/usr/bin/env'],stat,paired.GROUP,env,root)
	assert p.returncode==0 and 'PERF_BUILDID_DIR=' not in p.stdout
	events=paired.read_counter(stat.read_text(),'one')['events']
	wrapper.check(events,1000000,1)
	for v in (0,600000001):
		try:wrapper.check({'cpu_core/instructions/u':v,'cpu_atom/instructions/u':0},1000000,1)
		except ValueError:pass
		else:raise AssertionError('bad counter admitted')
	assert wrapper.TIMEOUT==30
	wrapper.TIMEOUT=.1
	try:wrapper.run(['/bin/sleep','2'],stat,paired.GROUP,env,root)
	except subprocess.TimeoutExpired:pass
	else:raise AssertionError('timeout missed')
print('PASS wrapper plants')
