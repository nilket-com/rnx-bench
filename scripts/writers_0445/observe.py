import json,os,math
import paired as p
rows={}
for b in p.LIMITS:
 mask,m,n=b.split('-');n=int(n)
 k=p.short_passes(mask,m,n)
 rows[b]={}
 for j in [k,4*k]:
  os.sched_setaffinity(0,p.MASKS[mask])
  assert os.sched_getaffinity(0)==p.MASKS[mask]
  src=p.HERE/f'{m}-{n}-{j}.rn'
  stat=p.ROOT/'witness'/f'{b}-{j}.csv'
  env=dict(PATH='/usr/bin:/bin',HOME=str(p.Path.home()),LC_ALL='C',XDG_CACHE_HOME=str(p.ROOT/'witness'),TMPDIR=str(p.ROOT/'witness'))
  z=p.run(['./rnx-witness','--color=never','run','--native=on','--budget',p.BUDGET,str(src)],stat,p.GROUP,env,p.ROOT)
  z.check_returncode()
  p.check(p.read_counter(stat.read_text(),mask)['events'],n,j)
  active=[]
  with open(f'witness/{b}-{j}.log','x') as f:f.write(z.stderr)
  for line in z.stderr.splitlines():
   tag,l,c=line.split(' ',2)
   assert tag=='WORK' and int(l)==n
   counts=json.loads(c)
   assert sum(counts)==math.ceil(n/16384) and counts[0]>0
   active.append(sum(t>0 for t in counts))
  rows[b][str(j)]=dict(cap=min(8,len(p.MASKS[mask])),active=active,output=list(map(float,z.stdout.split())))
json.dump(rows,open('witness.json','x'))
