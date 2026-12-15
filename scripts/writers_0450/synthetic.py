from decision import decision
from wrapper import check
from statistics import median

def synthetic():
	for count in [12,24]:
		def test(mode):
			rounds=[]
			for i in range(2*count):
				b=[4330]*3
				c=[4330]*3
				if i<(count if mode=='persistent' else 8) and mode in ('cluster','persistent','exception'):
					b[:2]=[4450]*2
				if mode=='single':b[0]+=120
				if mode in ('cluster','persistent') and i==2*count-2:c[:2]=[4420]*2
				scale=1031 if mode=='slow' else 1000
				rounds.append({'wall_ns':{'deltas':dict(base=(median(b)-1430)*1000,comparison=(median(c)-1430)*scale)}})
			return decision(rounds,1.02,False)
		assert test('cluster')['errors']==(['drift'] if count==12 else [])
		assert test('persistent')['errors']==['drift']
		assert test('exception')['exception']==(count==12)
		assert test('slow')['errors']==['point','vote']
		assert test('single')['pairs']==[1]*count
		for aa,limit,cap,low in [(False,1.05,2,99),(False,1.02,2,99),(True,1.02,2,99),(True,1.15,2,99)]:
			for extra in (0,1):
				rounds=[]
				for i in range(2*count):
					scale=2 if i==0 else 1
					u=100_000_000*scale
					v=low*(100 if i<count else 100+cap)*10000*scale+int(i==count)*extra
					rounds.append({'wall_ns':{'deltas':dict(base=u,comparison=v)}})
				for seq in (rounds,rounds[::-1]):
					r=decision(seq,limit,aa)
					assert r['worst']>=limit and r['errors']==(['drift'] if extra else []),r
	events={'cpu_core/instructions/u':1,'cpu_atom/instructions/u':0}
	events['cpu_core/instructions/u']=check(events,65536,8192,'axpy_kernel','comparison','candidate')+1
	try:check(events,65536,8192,'axpy_kernel','comparison','candidate')
	except ValueError:pass
	else:raise AssertionError('fallback accepted')
	print('PASS synthetic drift and ceiling')

def role_plants():
	from fixtures import LIMITS,EXTRA,short_passes
	from wrapper import timeout,UNTIMED
	for b in [*LIMITS,*EXTRA]:
		mask,form,length=b.split('-')
		n=int(length)
		k=short_passes(mask,form,n)
		for phase in ['aa','prototype','candidate']:
			for role in ['base','comparison']:
				baseline=(phase=='aa' or role=='base') and form.startswith(('horner','limits'))
				assert timeout(form,role,phase)==(60 if baseline else 30)<UNTIMED
				for t in (k,4*k):
					def check_count(x):
						return check({'cpu_core/instructions/u':x,'cpu_atom/instructions/u':0},n,t,form,role,phase)
					cap=300_000_000+n*(200+t*(12000 if baseline else 200))
					assert check_count(cap)==cap
					for invalid in [0,cap+1]:
						try:check_count(invalid)
						except ValueError:pass
						else:raise AssertionError((b,role,phase,t))
					# Gross interpreted body, including the 4,294 to 6,653 instructions per row pilots.
					for rate in (4300,6700):
						try:check_count(n*t*rate)
						except ValueError:assert not baseline
						else:assert baseline
	print('PASS ceilings and timeouts by phase, role, form and length')
