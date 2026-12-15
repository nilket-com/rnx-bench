import paired as p
from pathlib import Path
import os, time
out=Path.cwd()/'sizing'
out.mkdir()
p.session='aa'
assert p.snapshot()['host']=='optiplex'
binary=out/'rnx-left'
p.shutil.copy2('base',binary)
p.hashes={binary.name:p.sha(binary)}
assert p.hashes[binary.name]==(p.HERE/'base.sha256').read_text().split()[0]
(out/'tmp').mkdir()
(out/'left').mkdir()
p.last=time.perf_counter_ns()
with (out/'size.jsonl').open('x') as p.log:
	for b in p.AA+p.EXTRA:
		mask,m,n=b.split('-')
		os.sched_setaffinity(0,p.MASKS[mask])
		k=p.short_passes(mask,m,int(n))
		for i,v in enumerate([k,k,4*k or 1]):
			p.capture(out,b,'base',v,0,i+1,1,'pilot')
print('PASS sizing/size.jsonl')
