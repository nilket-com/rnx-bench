"""Run offline with the saved 0444 session directory. Never modify the source receipts."""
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
	return decision(r,p.LIMITS[b],aa)

def plant(g,s,b,aa):
	mask,m,n=b.split('-')
	k=short_passes(mask,m,int(n))
	orders=schedule(s,b)
	pairs=len(orders)//2
	votes={12:10,24:18}[pairs]
	L=F(str(p.LIMITS[b]))
	if aa:L=F('1.02') if L==F('1.02') else F('1.05')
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
			q=[L-F('.01')]*(votes-1)+[L+F('.01')]*(pairs-votes+1)
			check(q,[vote],inv)
			q[votes-1]=L
			check(q,[vote],inv)
			q[votes-1]=L-F('0.000000001')
			check(q,[],inv)
		d=F('.03') if serial else F('.09') if aa else F('.06')
		hi=L-F('.003')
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

if __name__=='__main__':
	saved=Path(sys.argv[1])
	p.controls()
	from synthetic import synthetic
	synthetic()
	for session,h in [('aa','4bbf5ec5a13f7883443ad6cf803ad15d1e761c50ee22ac2ed84d25b081896691'),('prototype','fe511254969cd0c08b98d548b62218c6e2269e2a22946c4eb66b6e28af22d9e6'),('candidate','cd6d45da0ab6f46b7a566b7cff3ac2763c1bc3a7e7e460f60fe60ffa62bfd488')]:
		path=saved/('replacement/v9' if session=='candidate' else 'v9')/session/'processes.jsonl'
		assert p.sha(path)==h
		allrows=[x for x in map(json.loads,path.open()) if x['round']]
		for b in dict.fromkeys(x['block'] for x in allrows):
			g=[x for x in allrows if x['block']==b]
			orders=[''.join(x['letter'] for x in g[i:i+12:3]) for i in range(0,len(g),12)]
			k=min(x['passes'] for x in g)
			assert len(report(g,p.interference(g)))==4
			target=b.replace('-sum-','-axpy-').replace('-dot-','-fused-')
			if target in (p.AA if session=='aa' else p.LIMITS):
				# Transpose each archived 0444 round for offline scoring only.
				transposed=sorted(g,key=lambda x:(x['round'],x['replicate'],x['position']))
				print('historical diagnostic only',session,b,score(transposed,orders,k,target,session=='aa')['median'])
				plant(g,session,target,session=='aa')
	print('PASS offline replay')
