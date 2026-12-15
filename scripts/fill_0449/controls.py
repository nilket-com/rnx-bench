from split import detect

def group(binary, cycles):
	return [dict(session="test", binary_sha256=binary, block="fused", passes=4,
		round=1, wall_ns=v) for v in cycles]

def controls():
	steady = group("base", [100]*72) + group("other", [90]*72)
	s = detect(steady)
	assert len(s)==2 and all(v["count"]==72 and not v["split"] for v in s)
	assert detect(group("base", [100]*36+[110]*36))[0]["split"]
	for n in (72,144,288,301):
		for m in (1,2,3,4):
			for shift in (90,110):
				v = detect(group("base",[100]*(n-m)+[shift]*m))[0]
				assert v["split"] == (m >= (4 if n==301 else 3))
	assert not detect(group("base",[100]*36+[103]*36))[0]["split"]
	assert detect(group("base",[100]*36+[104]*36))[0]["split"]
	assert detect(group("base",[100]*72)*2)[0]["count"]==144
	from decision import schedule
	from paired import HERE, AA, LIMITS, EXTRA
	import json
	expected={s:{b:schedule(s,b)[:2] if b in EXTRA else schedule(s,b) for b in (AA if s=='aa' else list(LIMITS)+EXTRA)} for s in ('aa','prototype','candidate')}
	assert json.loads((HERE/'orders.json').read_text())==expected
	return expected
