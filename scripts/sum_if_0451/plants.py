"""Offline planted controls for ADR 0451."""
import json,sys
from fractions import Fraction as F
from pathlib import Path
import paired as p
from decision import decision,check_rows,schedule,report
from fixtures import short_passes

def score(rows,orders,k,b,aa):
	check_rows(rows,orders,k)
	n=int(b.split('-')[-1])
	r=[{'wall_ns':p.round_metric(rows[i:i+12],n,k,'wall_ns')} for i in range(0,len(rows),12)]
	return decision(r,p.LIMITS[b],aa,b)

def plant(g,s,b,aa):
	mask,m,n=b.split('-')
	k=short_passes(mask,m,int(n))
	orders=schedule(s,b)
	pairs=len(orders)//2
	votes={12:10,24:18}[pairs]
	L=F(str(p.LIMITS[b]))
	if aa:L=F('1.02')
	base=[x for x in g if x['role']=='base']
	min_pass=min(x["passes"] for x in base)
	def build(q,inv=False,steady=False):
		rows=[]
		for j,o in enumerate(orders):
			for i in range(3):
				for pos,l in enumerate(o):
					t=k if l in 'AC' else 4*k
					x=next(x for x in base if x['round']==(1 if steady else j%(len(base)//6)+1) and x['replicate']==i+1 and x['passes']==(min_pass if t==k else min_pass*4))
					role='base' if l in 'AB' else 'comparison'
					w=F(x['wall_ns'])*(q[j//2] if (role=='comparison')!=inv else 1)
					rows.append(dict(x,passes=t,block=b,wall_ns=w,role=role,letter=l,round=j+1,position=pos+1))
		return rows
	def check(q,errors,inv=False):
		v=score(build(q,inv),orders,k,b,aa)
		assert v['errors']==errors,(s,b,q,v,errors)
	rows=build([L]*pairs)
	assert ''.join(x['letter'] for x in rows)==''.join(o*3 for o in orders)
	for bad in (sorted(rows,key=lambda x:(x['round'],x['position'],x['replicate'])),
	            [rows[4],*rows[1:4],rows[0],*rows[5:]]):
		try:check_rows(bad,orders,k)
		except AssertionError:pass
		else:raise AssertionError('wrong physical order accepted')
	serial=L==F('1.02')
	for inv in ([False,True] if aa else [False]):
		vote='inverse' if inv else 'vote'
		check([L+F('.01')]*pairs,['point']+([vote] if serial or not aa else []),inv)
		if serial or not aa:
			q=[L*F('.999')]*(votes-1)+[L*F('1.001')]*(pairs-votes+1)
			check(q,[vote],inv)
			q[votes-1]=L
			check(q,[vote],inv)
			q[votes-1]=L-F('0.000000001')
			check(q,[],inv)
		d=F('.03')
		hi=L*F('.997')
		q=[hi/(1+d)]*(pairs//2)+[hi]*(pairs//2)
		for seq in (q,q[::-1]):
			rows=build(seq,inv,True)
			v=score(rows,orders,k,b,aa)
			assert v['errors']==(['drift'] if aa else []) and v['exception']==(not aa)
			if not aa:
				for r in rows:
					if r['round']==1:r['wall_ns']*=2
				v=score(rows,orders,k,b,aa)
				assert v['errors']==['drift'] and not v['exception'] and v['worst']>=float(L)
				for r in rows:
					if r['round']==1:r['wall_ns']*=L/seq[0]/2
				v=score(rows,orders,k,b,aa)
				assert v['errors']==['drift'] and not v['exception'] and v['worst']==float(L)
			try:score(rows[:-1],orders,k,b,aa)
			except ValueError:pass
			else:raise AssertionError('missing process accepted')
	print('PASS plants',s,b)

def spikes():
	for mode in (0,1,2):
		orders=schedule('candidate','all-filtered-100000000')
		rows=[]
		for j,o in enumerate(orders):
			for rep in range(3):
				for i,l in enumerate(o):
					w=3600 if l in 'BD' else 1200
					if mode and rep<2 and j<6 and l=='B':w+=150
					if mode==2 and rep<2 and j==22 and l=='D':w+=60
					rows.append(dict(block='all-filtered-100000000',round=j+1,position=i+1,letter=l,replicate=rep+1,
						wall_ns=w*1000000,role='base' if l in 'AB' else 'comparison',passes=12 if l in 'AC' else 48))
		v=decision([{'wall_ns':p.round_metric(rows[i:i+12],100000000,12,'wall_ns')} for i in range(0,len(rows),12)],1.02,False)
		assert v['errors']==(['drift'] if mode==2 else []) and v['exception']==(mode==1)
		assert v['votes']==12 and v['median']==1 and v['worst']==(1.025 if mode==2 else 1)
		print('plant',mode,v['drift'],v['errors'],v['exception'])

if __name__=='__main__':
	from synthetic import synthetic,role_plants
	from verify_plants import verify
	verify()
	p.controls()
	synthetic()
	role_plants()
	spikes()
	g=[dict(round=j,replicate=i,passes=k,wall_ns=(1200 if k==1 else 3600)*1000000,role='base')
		for j in range(1,25) for i in (1,2,3) for k in (1,4)]
	for s in ('aa','prototype','candidate'):
		for b in (p.AA if s=='aa' else p.LIMITS):
			plant(g,s,b,s=='aa')
	print('PASS offline')
