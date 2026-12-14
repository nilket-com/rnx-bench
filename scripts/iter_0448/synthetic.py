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
	events['cpu_core/instructions/u']=check(events,65536,8192)+1
	try:check(events,65536,8192)
	except ValueError:pass
	else:raise AssertionError('fallback accepted')
	print('PASS synthetic drift and ceiling')
