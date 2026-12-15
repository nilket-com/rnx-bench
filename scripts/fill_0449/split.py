"""ADR 0443 D7. No filtering or pooling of distinct runner identities."""
import math
from collections import defaultdict
from statistics import median

def detect(rows):
	groups = defaultdict(list)
	for r in rows:
		if r["round"]:
			key = (r["session"], r["binary_sha256"], r["block"], r["passes"])
			groups[key].append(r["wall_ns"])
	result = []
	for key, values in groups.items():
		x = sorted(values)
		n = len(x)
		side = max(3, math.ceil(n / 100))
		gap, i = max(((x[j] / x[j-1] - 1, j) for j in range(side, n-side+1)),
			key=lambda pair: (pair[0], -pair[1]))
		sep = median(x[i:]) / median(x[:i]) - 1
		result.append(dict(group=key, count=n, min_side=side, lower=i, upper=n-i,
			gap=gap, separation=sep, split=gap >= 0.02 and sep >= 0.04))
	return result
