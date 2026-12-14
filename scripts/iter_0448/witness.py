"""One observed entry per role on the scored mask, independently of timing."""
from paired import EXPECTED, LIMITS

def check(rows):
	assert set(rows)==set(LIMITS)
	for block in LIMITS:
		mask,m,size=block.split('-')
		for role in ('today','iter'):
			r=rows[block][role]
			assert r['output']==r['checked_off']==EXPECTED[f'{role}-{m}-{size}-1.rn']
			route=('writer' if m=='collect' else 'reduction') if role=='today' else 'generated-f64x2'
			assert r['route']==route and r['rows']==int(size) and r['entries']==1
			assert type(r['active']) is int
			assert r['active']==1 if mask=='one' else 2<=r['active']<=8
