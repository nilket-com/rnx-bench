"""Check untimed instrumented count scans on the exact benchmark sources."""
from paired import EXPECTED, LIMITS, short_passes
import json, sys

def check(rows):
	for block in LIMITS:
		mask,method,size=block.split('-')
		n=int(size)
		k=short_passes(mask,method,n)
		for passes in (k,4*k):
			r=rows[block][str(passes)]
			assert r['output']==EXPECTED[f'{method}-{n}-{passes}.rn']
			assert len(r['active'])==passes
			for count in r['active']:
				assert type(count) is int
				if mask=='one' or n==65536:
					assert count==1
					if mask=="one":assert r["cap"]==1
				else:
					assert 1<count<=min(8,r['cap'])
if __name__=='__main__':
	check(json.load(open(sys.argv[1])))
	print('PASS participant witness')
