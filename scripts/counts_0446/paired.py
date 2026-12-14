import csv,hashlib,json,os,shutil,socket,statistics,subprocess,sys,time,traceback
from decimal import Decimal
from pathlib import Path
import re
if not __debug__:
	raise RuntimeError("checks require assertions")
ROOT=Path.cwd()
HERE=Path(__file__).resolve().parent
EXPECTED=json.loads((HERE/'EXPECTED.json').read_text(),parse_float=Decimal)
from fixtures import short_passes
BASE="f7c2759284a864b8bb57d0e41cb64215332b8f37"
MASKS={'one':{6},'P':set(range(0,16,2)),'all':set(range(16))}
METHODS=('scalar','pair')
AA=[f'{mask}-{m}-{n}' for mask,n in [('P',10000000),('one',100000000),('P',65536)] for m in METHODS]
LIMITS={b:0.35 if b.endswith('-10000000') else 1.02 for b in AA}
LIMITS.update({f'P-{m}-{n}':limit for m in METHODS for n,limit in [(1000000,0.40),(100000000,0.35)]})
EXTRA=[f'{mask}-{m}{suffix}-{n}' for m in METHODS for mask,suffix,n in
	[('one','',10000000),('P','mix',100000000),('all','',10000000),('all','',100000000)]]
GROUP = "cycles:u,instructions:u,task-clock,duration_time"
BUDGET = "1099511627775"
ROLES = ("base", "comparison")
CACHE = dict(base="left", comparison="rght")
from wrapper import UNSET,run,check


def sha(path):
	with path.open("rb") as stream:
		return hashlib.file_digest(stream, "sha256").hexdigest()


def read_counter(raw,mask):
	events={}
	for r in csv.reader(raw.splitlines(),delimiter='|'):
		if not r or r[0].startswith('#'):continue
		assert r[2] not in events
		if r[2].startswith('cpu_atom/'):continue
		events[r[2]]=float(r[0])
	for field in ['cycles','instructions']:
		assert events[f'cpu_core/{field}/u']>0
		events[f'cpu_atom/{field}/u']=0
	assert events['task-clock:u']>0 and events['duration_time']>0
	return dict(events=events,wall_ns=int(events['duration_time']))

def capture(out,block,role,passes,round_no,pos,rep,letter):
	global last
	mask,kernel,n=block.split('-')
	assert os.sched_getaffinity(0)==MASKS[mask]
	source=HERE/f'{kernel}-{n}-{passes}.rn'
	binary=out/('rnx-'+CACHE[role])
	warm=round_no==0
	cmd=[str(binary),'--color=never','run','--native=on','--budget',BUDGET]+(['--debug-engine'] if warm else [])+[str(source)]
	tmp=out/'tmp'
	stat=tmp/'perf.csv'
	stat.unlink(missing_ok=True)
	env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C',XDG_CACHE_HOME=str(out/CACHE[role]),TMPDIR=str(tmp))
	t=time.perf_counter_ns()
	row=dict(block=block,role=role,passes=passes,round=round_no,position=pos,replicate=rep,letter=letter,
		start=t,utc=time.time(),gap_ns=t-last,cmd=cmd,binary_sha256=hashes[binary.name],session=session)
	try:
		p=run(cmd,stat,GROUP,env,out)
		last=time.perf_counter_ns()
		row.update(end=last,outer_ns=last-t,exit=p.returncode,stdout=p.stdout,stderr=p.stderr)
		assert p.returncode==0 and list(map(Decimal,p.stdout.split()))==EXPECTED[source.name]
		if warm:assert 'engine=execution native-requested=on' in p.stderr
		row.update(read_counter(stat.read_text(),mask))
		row["ceiling"]=check(row["events"],int(n),passes)
	finally:
		row['perf_raw']=stat.read_text() if stat.exists() else ''
		print(json.dumps(row),file=log,flush=True)
	return row
def round_metric(samples, n, k, field):
	values = {}
	for role in ROLES:
		for passes in (k, 4*k):
			cell = [s[field] for s in samples if s["role"] == role and s["passes"] == passes]
			if len(cell) != 3:
				raise ValueError("expected three processes per cell")
			values[role, passes] = statistics.median(cell)
	deltas = {role: values[role, 4*k] - values[role, k] for role in ROLES}
	if min(deltas.values()) <= 0 and samples[0]["block"] in LIMITS:
		raise ValueError(f"nonpositive scored delta: {deltas}")
	return {"deltas": deltas, "slopes_per_element": {r: d/(3*k*n) for r,d in deltas.items()},
		"ratio": deltas["comparison"]/deltas["base"] if deltas["base"] else None}

from controls import controls
from decision import check_rows,decision,report

def order_median(values):
	return None if None in values else statistics.median(values)

def interference(rows):
	report={}
	for role in ROLES:
		values=sorted(r["wall_ns"]/1e6-r["events"]["task-clock:u"]
			for r in rows if r["round"] and r["role"]==role)
		serial=(role=="base" or rows[0]["session"]=="aa" or
			rows[0]["block"].startswith("one-") or rows[0]["block"].endswith("-65536"))
		report[role]=dict(serial_expected=serial,count=len(values),
			median_ms=statistics.median(values),max_ms=values[-1],
			over_10ms=sum(v>10 for v in values))
	return report

def snapshot():
	assert Path('/sys/devices/system/cpu/online').read_text().strip()=='0-15'
	assert Path('/sys/devices/cpu_core/cpus').read_text().strip()=='0-15'
	assert not Path('/sys/devices/cpu_atom/cpus').read_text().strip()
	return dict(host=socket.gethostname(),cpu=sorted(os.sched_getaffinity(0)),utc=time.time(),
		load=Path('/proc/loadavg').read_text(),kernel=os.uname().release,
		perf=subprocess.check_output([*UNSET,'perf','--version'],text=True))

def diagnostic(out,b,orders):
	mask,m,n=b.split('-')
	os.sched_setaffinity(0,MASKS[mask])
	k=short_passes(mask,m,int(n))
	for label in ('preflight','warm'):
		for pos,r in enumerate(ROLES):
			capture(out,b,r,k,0,pos+1,1,label)
	values=[]
	for j,o in enumerate(orders,1):
		w={l:capture(out,b,ROLES[l in 'CD'],4*k if l in 'BD' else k,j,i+1,1,l)['wall_ns'] for i,l in enumerate(o)}
		a,d=w['B']-w['A'],w['D']-w['C']
		if min(a,d)<=0:raise ValueError("nonpositive descriptive slope")
		values.append(d/a)
	return dict(ratios=values,median=statistics.median(values))

def main():
	global hashes,log,last,session
	session=sys.argv[1]
	assert session in ("aa","prototype","candidate")
	assert len(sys.argv)==(3 if session=="aa" else 6)
	manifest=HERE/"SHA256SUMS"
	assert sha(manifest)==sys.argv[2]
	subprocess.run(["sha256sum","--quiet","-c","SHA256SUMS"],cwd=HERE,check=True)
	schedule=controls()
	if session!='aa':
		import witness
		proof=ROOT/(session+'-witness.json')
		proof_data=json.loads(proof.read_text())
		assert proof_data['revision']==sys.argv[4] and proof_data['runner']==sys.argv[5] and proof_data['manifest']==sys.argv[2]
		witness.check(proof_data['blocks'])
	out=ROOT/session
	os.sched_setaffinity(0,MASKS["all"])
	before=snapshot()
	assert before["cpu"]==sorted(MASKS["all"]) and before["host"]=="optiplex"
	base=(ROOT/"base",BASE,(HERE/"base.sha256").read_text().strip())
	other=base
	if session!="aa":
		other=(Path(sys.argv[3]).resolve(strict=True),sys.argv[4],sys.argv[5])
		assert re.fullmatch("[a-f0-9]{40}",other[1]) and other[1]!=BASE and other[2]!=base[2]
	out.mkdir()
	data=dict(session=session,manifest=sha(manifest),status="INCOMPLETE",before=before,
		runners={},blocks={},splits=[],limits=LIMITS)
	try:
		hashes={}
		for role,(path,rev,h) in zip(ROLES,(base,other)):
			(out/CACHE[role]).mkdir()
			dst=out/("rnx-"+CACHE[role])
			shutil.copy2(path,dst)
			assert sha(dst)==h
			hashes[dst.name]=h
			version=subprocess.check_output([str(dst),"version"],text=True)
			assert f"monorepo {rev};" in version and "dirty=false" in version
			data["runners"][role]=dict(revision=rev,version=version,sha256=h)
		(out/"tmp").mkdir()
		blocks=AA if session=='aa' else list(LIMITS)
		last=time.perf_counter_ns()
		with (out/"preflight.jsonl").open("x") as log:
			for block in blocks:
				mask,method,size=block.split('-')
				os.sched_setaffinity(0,MASKS[mask])
				for pos,role in enumerate(ROLES):
					capture(out,block,role,short_passes(mask,method,int(size)),0,pos+1,1,'preflight')
		with (out/"processes.jsonl").open("x") as log:
			for block in blocks:
				n=int(block.split("-")[-1])
				mask,method,_=block.split('-')
				os.sched_setaffinity(0,MASKS[mask])
				k=short_passes(mask,method,n)
				rows=[]
				for pos,role in enumerate(ROLES):
					capture(out,block,role,k,0,pos+1,1,"warm")
				orders=schedule[session][block]
				rounds=[]
				for num,order in enumerate(orders,1):
					samples=[]
					for rep in (1,2,3):
						for pos,letter in enumerate(order,1):
							role=ROLES[letter in "CD"]
							samples.append(capture(out,block,role,4*k if letter in "BD" else k,num,pos,rep,letter))
					rows.extend(samples)
					rounds.append({f:round_metric(samples,n,k,f) for f in ("wall_ns",)})
				check_rows(rows,orders,k)
				data["blocks"][block]=rounds
				data.setdefault("wall_minus_task_clock",{})[block]=interference(rows)
				data.setdefault("order_strata",{})[block]={
					order:order_median([r["wall_ns"]["ratio"] for o,r in zip(orders,rounds) if o==order])
					for order in sorted(set(orders))}
				data["splits"].extend(report(rows,data["wall_minus_task_clock"][block]))
				if block in LIMITS:
					data.setdefault("decisions",{})[block]=decision(rounds,LIMITS[block],session=="aa")
		if session!='aa':
			data['diagnostics']={}
			with (out/'diagnostics.jsonl').open('x') as log:
				for b in EXTRA:
					try:data['diagnostics'][b]=diagnostic(out,b,schedule[session][b][:2])
					except Exception as e:data['diagnostics'][b]=dict(unavailable=repr(e))
		os.sched_setaffinity(0,MASKS['all'])
		data["after"]=snapshot()
		assert all(sha(out/name)==h for name,h in hashes.items())
		assert set(data["decisions"])==set(AA if session=="aa" else LIMITS)
		if session!="aa":data['witness_sha256']=sha(proof)
		data["medians"]={b:v["median"] for b,v in data["decisions"].items()}
		data["status"]="FAIL" if any(v["errors"] for v in data["decisions"].values()) else "PASS"
	except BaseException:
		data["error"]=traceback.format_exc()
		raise
	finally:
		(out/"RESULT.json").write_text(json.dumps(data,indent=2)+"\n")
		print(data["status"],out/"RESULT.json",data.get("medians",{}))
	if data["status"]!="PASS":
		sys.exit(1)

if __name__=="__main__":
	main()
