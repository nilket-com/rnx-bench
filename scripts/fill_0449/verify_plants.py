"""Fail on wrong routes, incomplete coverage or host evidence."""
import copy
import paired,thermal,witness
from fixtures import generate

def verify():
	generate()
	rows={}
	t=0
	for b in paired.LIMITS:
		mask,m,n=b.split('-')
		cpus=sorted(paired.MASKS[mask])
		d=1 if m=='x' else 2
		counters={str(c):dict.fromkeys(thermal.COUNTERS,0) for c in cpus}
		rows[b]={}
		for role,route in zip(('base','comparison','portable','off'),('serial-fill','avx2','portable','native-off')):
			t+=1
			r=dict(thermal_before=counters,thermal_after=counters,thermal_delta=counters,cpus=cpus,
				exit=0,output=paired.EXPECTED[f'fill-{d}-{n}-1.rn'],entries=int(role!='off'),
				start_ns=t,elapsed=None,route=route,jobs=[])
			if role!='off':
				r['jobs']=[[0,1,0,d,route],[1,int(n),int(mask=='all' and role=='comparison'),d,route]]
			rows[b][role]=r
	assert not witness.check(rows)
	for field,value in [('entries',2),('cpus',[4]),('route','portable'),('output',[0]),
			('thermal_delta',{}),('jobs',[]),('start_ns',0),('exit',1)]:
		bad=copy.deepcopy(rows)
		bad['all-x-10000000']['comparison'][field]=value
		try:witness.check(bad)
		except (AssertionError,ValueError):pass
		else:raise AssertionError(field)
	for i in range(5):
		bad=copy.deepcopy(rows)
		bad['all-x-10000000']['comparison']['jobs'][1][i]=[0,9999999,0,2,'portable'][i]
		try:witness.check(bad)
		except AssertionError:pass
		else:raise AssertionError(i)
	for long in (9,10):
		samples=[dict(block='one-x-10000000',role=r,passes=k,wall_ns=10 if k==1 else long)
			for r in paired.ROLES for k in (1,4) for _ in range(3)]
		try:paired.round_metric(samples,10**7,1,'wall_ns')
		except ValueError:pass
		else:raise AssertionError('nonpositive slope')
	print('PASS witness and slope plants')
