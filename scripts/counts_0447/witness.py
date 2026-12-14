"""Check both observation-only routes on each frozen full-scan program."""
from paired import EXPECTED, LIMITS, short_passes
import json, sys

def check(rows):
	assert set(rows)==set(LIMITS)
	for block in LIMITS:
		mask,method,size=block.split('-')
		n=int(size)
		k=short_passes(mask,method,n)
		for passes in (k,4*k):
			sample=rows[block][str(passes)]
			for route in ('kernel','portable'):
				r=sample[route]
				assert r['output']==EXPECTED[f'{method}-{n}-{passes}.rn']
				assert len(r['scans'])==passes
				for scan in r['scans']:
					count=scan['active']
					a,g=scan['kernel'],scan['generated']
					assert all(type(x) is int for x in (count,a,g))
					assert count==1 if mask=='one' else 1<count<=8
					assert min(a,g)>=0 and a+g==n
					if route=='kernel':
						assert a>0 and g<=32768
					else:
						assert a==0
if __name__=='__main__':
	check(json.load(open(sys.argv[1])))
	print('PASS count witness')
