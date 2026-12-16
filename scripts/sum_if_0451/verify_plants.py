"""Fail closed on ambiguous work, wrong flags and invalid slopes."""
import paired as p
import witness as w
import thermal
from fixtures import generate, TESTS, timed_source, case, formula
from showdown import rune

def reject(fn,*args):
	try:fn(*args)
	except (AssertionError,ValueError,IndexError):return
	raise AssertionError('invalid evidence accepted')

def verify():
	generate()
	for role,b in w.cases():
		assert w.program(role,b).is_file()
	for b in [*p.LIMITS,*p.EXTRA]:
		mask,form,n=b.split('-')
		n=int(n)
		k=p.short_passes(mask,form,n)
		for t in [1,k,4*k]:
			for phase in ['aa','candidate','prototype']:
				for role in p.ROLES:
					src=p.HERE/timed_source(form,n,t,role,phase)
					term=role=='comparison' and phase!='aa' and form in TESTS
					text=src.read_text()
					assert ('sum_if' in text)==term
					assert src.name in p.EXPECTED
					if form=='filtered' and not term:
						assert text==rune('today','filtered','kernel',n,t)
	b='all-filtered-10000000'
	def log(events):
		return '\n'.join(['rnx: engine=execution native-requested=on','LOADED header=9 filtered=false',
			'ACCEPT header=9 status=Continue',*events,'rnx: result=Unit'])
	events=['BEGIN 10000000 avx2','WORK 0 32768 ThreadId(1) 1','WORK 32768 10000000 ThreadId(2) 1','END 10000000 1']
	ok=log(events)
	assert w.observed(b,'comparison',ok)==('avx2',2)
	for bad in [log(events[:-1]),log(events[:2]+events[1:]),log(events[1:]),log([]),
			ok.replace('WORK 0','WORK 4096'),ok.replace('WORK 32768','WORK 4096'),
			ok.replace('avx2','checked'),ok.replace('END 10000000 1','END 10000000 0'),
			ok.replace('(1) 1','(1) 0'),ok.replace('(2)','(1)'),log(events*2)]:
		reject(w.observed,b,'comparison',bad)
	reject(w.observed,b,'base',ok)
	reject(w.observed,'one-filtered-10000000','comparison',ok)
	base='\n'.join(['rnx: engine=execution native-requested=on','LOADED header=9 filtered=false',
		'LOADED header=28 filtered=true','LOADED header=33 filtered=false','ACCEPT header=9 status=Continue',
		'PAIR header=28 status=1 used=10000003 thread=ThreadId(1)','ACCEPT header=28 status=Continue','rnx: result=Unit'])
	assert w.observed(b,'base',base)==('0417',1)
	for bad in [base.replace('true','false'),base.replace('10000003','10000002'),base.replace('PAIR header=28','PAIR header=9')]:
		reject(w.observed,b,'base',bad)
	reject(w.observed,b,'comparison',base)
	assert formula('eq',10**8)==(0,1562500)
	cpus=sorted(p.MASKS['all'])
	counters={str(c):dict.fromkeys(thermal.COUNTERS,0) for c in cpus}
	r=dict(thermal_before=counters,thermal_after=counters,thermal_delta=counters,cpus=cpus,
		exit=0,stdout='19375000.0',role='comparison',block=b,passes=1,
		source=p.sha(p.HERE/'if_filtered-10000000-1.rn'),binary='test',start_ns=1,elapsed=None,stderr=ok)
	def validate(row):
		w.validate(row,'comparison',b,thermal.Timeline(),{'comparison':'test'})
	validate(r)
	for key,v in dict(cpus=[4],stdout='-11.0',passes=2,exit=1,thermal_delta={},binary='other',source='other').items():
		reject(validate,dict(r,**{key:v}))
	for long in (9,10):
		samples=[dict(block=b,role=r,passes=k,wall_ns=10 if k==1 else long)
			for r in p.ROLES for k in (1,4) for _ in range(3)]
		reject(p.round_metric,samples,10**7,1,'wall_ns')
	print('PASS route, coverage, participant, provenance and slope plants')
