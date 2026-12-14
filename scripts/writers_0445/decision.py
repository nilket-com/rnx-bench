"""ADR 0445 fa1ad139. Exact votes and point decisions on integer wall durations."""
import hashlib, random, math
from statistics import median
from fractions import Fraction as F
from decimal import Decimal as D, localcontext
from split import detect

SEED='a94de005252fdd6367388cbe4ca6b6e277fb5aa9'

def schedule(session,block):
	n=48 if block.startswith("one-") or block.split('-')[-1] in ('65536','1000000','10000000') else 24
	rng=random.Random(hashlib.sha256(f'{SEED}/{session}/{block}'.encode()).digest())
	families=['ABDC','BCAD']*(n//4)
	rng.shuffle(families)
	result=[]
	for order in families:
		if rng.getrandbits(1):order=order[::-1]
		result.extend((order,order[::-1]))
	assert all(result.count(o)==n//4 for o in ('ABDC','CDBA','BCAD','DACB'))
	return result

def check_rows(rows,orders,k):
	if len(rows)!=12*len(orders):raise ValueError('wrong process count')
	for i,r in enumerate(rows):
		j,t=divmod(i,12)
		l=orders[j][t%4]
		assert (r['round'],r['position'],r['replicate'],r['letter'],r['passes'],r['role'])==(
			j+1,t%4+1,t//4+1,l,k*4 if l in 'BD' else k,'base' if l in 'AB' else 'comparison')
		assert r['wall_ns']>0

def decision(rounds,limit,aa):
	l=F(str(limit))
	r=[F(d['comparison'])/F(d['base']) for d in (x['wall_ns']['deltas'] for x in rounds)]
	assert len(r) in (24,48) and min(r)>0
	products=[u*v for u,v in zip(r[::2],r[1::2])]
	needed={12:10,24:18}[len(products)]
	serial=l==F('1.02')
	bound=F('1.05') if aa and not serial else l
	votes=sum(v<bound*bound for v in products)
	inverse=sum(v*bound*bound>1 for v in products)
	with localcontext() as ctx:
		ctx.prec=60
		q=[(D(v.numerator)/D(v.denominator)).sqrt() for v in products]
		h=len(q)//2
		old=[median(q[:h]),median(q[h:])]
		ps=[math.prod(products[:h]),math.prod(products[h:])]
		halves=[(D(v.numerator)/D(v.denominator))**(D(1)/(2*h)) for v in ps]
		drift=max(halves)/min(halves)-1
		cap=D('0.02' if serial else '0.08' if aa else '0.05')
		errors=[]
		if median(r)>bound or (aa and median(r)<2-bound):errors.append('point')
		if (serial or not aa) and votes<needed:errors.append('vote')
		if aa and serial and inverse<needed:errors.append('inverse')
		slopes={role:[F(x['wall_ns']['deltas'][role]) for x in rounds] for role in ('base','comparison')}
		assert all(min(v)>0 for v in slopes.values())
		worst=max(slopes['comparison'])/min(slopes['base'])
		above=max(ps)/min(ps)>(1+F(cap))**(2*h)
		exception=above and not aa and worst<l
		if above and not exception:errors.append('drift')
		role_drift={}
		for role,v in slopes.items():
			g=[(D(u.numerator)*D(w.numerator)/(D(u.denominator)*D(w.denominator))).sqrt() for u,w in zip(v[::2],v[1::2])]
			a,b=median(g[:h]),median(g[h:])
			role_drift[role]=float(max(a,b)/min(a,b)-1)
		return dict(above=above,old_drift=float(max(old)/min(old)-1),old_halves=list(map(float,old)),role_drift=role_drift,worst=float(worst),exception=exception,median=float(median(r)),pairs=list(map(float,q)),halves=list(map(float,halves)),
			drift=float(drift),cap=float(cap),needed=needed if serial or not aa else None,
			votes=votes if serial or not aa else None,inverse=inverse if aa and serial else None,errors=errors)

def report(rows,serial):
	out=[]
	for role in ('base','comparison'):
		for k in sorted({r['passes'] for r in rows}):
			g=sorted((r for r in rows if r['role']==role and r['passes']==k),key=lambda x:x['wall_ns'])
			z,=detect(g)
			z['role']=role
			if z['split']:
				sides=[]
				for side in (g[:z['lower']],g[z['lower']:]):
					sides.append(dict(cycles=median(sum(x['events'][f'cpu_{p}/cycles/u'] for p in ('core','atom')) for x in side),
						off_ms=median(x['wall_ns']/1e6-x['events']['task-clock:u'] for x in side) if serial[role]['serial_expected'] else None,
						observations=[[x['round'],x['letter'],x['position'],x['replicate'],x['utc']] for x in side]))
				z['sides']=sides
				a,b=sides
				z['cycle_shift']=b['cycles']/a['cycles']-1
				z['cycle_class']='separated' if abs(z['cycle_shift'])>=.04 else 'similar'
				z['off_class']='parallel-unavailable' if a['off_ms'] is None else ('separated' if abs(a['off_ms']-b['off_ms'])>=10 else 'similar')
			out.append(z)
	return out
