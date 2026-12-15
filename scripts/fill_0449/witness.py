"""One observed pass of each scored shape, independently of timing."""
from paired import EXPECTED,LIMITS,MASKS
import thermal

def check(rows):
	assert set(rows)==set(LIMITS)
	timeline=thermal.Timeline()
	for block in LIMITS:
		mask,m,size=block.split('-')
		n=int(size)
		d=1 if m=='x' else 2
		for role in ('base','comparison','portable','off'):
			r=rows[block][role]
			assert r['cpus']==sorted(MASKS[mask]) and r['exit']==0
			timeline.record(r,timed=False)
			assert r['output']==EXPECTED[f'fill-{d}-{n}-1.rn']
			route={'base':'serial-fill','comparison':'avx2','portable':'portable','off':'native-off'}[role]
			assert r['route']==route and r['entries']==int(role!='off')
			if role=='off':
				assert not r['jobs']
				continue
			jobs=r['jobs']
			active=set()
			first=0
			for lo,hi,worker,outputs,variant in sorted(jobs):
				assert all(type(x) is int for x in (lo,hi,worker,outputs))
				assert lo==first and lo<hi<=n and outputs==d and variant==route
				assert 0<=worker<8
				active.add(worker)
				first=hi
			assert first==n and 0 in active
			assert len(active)==1 if mask=='one' or role in ('base','portable') else 2<=len(active)<=8
	return [r['start_ns'] for r in timeline.flags]
