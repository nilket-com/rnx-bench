"""Reject missing, duplicate, shifted, misclassified or unverified work."""
import paired as p
import witness as w
import thermal
from fixtures import generate

def reject(fn,*args):
	try:fn(*args)
	except (AssertionError,ValueError,IndexError):return
	raise AssertionError('invalid evidence accepted')

def verify():
	generate()
	b='all-axpy-10000000'
	jobs=[(i,min(10**7,i+16384)) for i in range(0,10**7,16384)]
	init=[f'INIT 2 {lo} {hi}' for lo,hi in jobs]
	work=[f'PAR ThreadId({1+i%8}) {lo} {hi}' for i,(lo,hi) in enumerate(jobs)]
	def log(events,cert='CERT true true true',setup=init):
		return '\n'.join(['rnx: engine=execution native-requested=on',*setup,cert,*events,'rnx: result=Unit'])
	ok=log(work)
	assert w.observed(b,'comparison',ok)==('parallel',8)
	for bad in [log(work[:-1]),log(work+work[:1]),log(work[1:]+init[:1]),log([]),
			log(work,setup=[]),log(work,'CERT true true false'),log(work,'CERT true false false'),
			log(work[1:]+['PAR ThreadId(1) 1 16384']),
			log([f'PAR ThreadId(1) {lo} {hi}' for lo,hi in jobs]),
			log(work+['INTERP 0']),log(['SERIAL true 0 10000000'])]:
		reject(w.observed,b,'comparison',bad)
	reject(w.observed,b,'base',ok)
	reject(w.observed,'one-axpy-10000000','comparison',ok)
	reject(w.observed,'all-fused_kernel-10000000','comparison',ok.replace('ThreadId(8)','ThreadId(1)'))
	cpus=sorted(p.MASKS['all'])
	counters={str(c):dict.fromkeys(thermal.COUNTERS,0) for c in cpus}
	r=dict(thermal_before=counters,thermal_after=counters,thermal_delta=counters,cpus=cpus,
		exit=0,stdout='-12.0',role='comparison',block=b,passes=1,
		source=p.sha(p.HERE/'axpy-10000000-1.rn'),binary='test',start_ns=1,elapsed=None,stderr=ok)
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
