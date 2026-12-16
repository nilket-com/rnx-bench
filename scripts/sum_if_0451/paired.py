import csv,hashlib,json,os,shutil,socket,statistics,subprocess,sys,time,traceback
from decimal import Decimal
from pathlib import Path
import re,thermal
timeline=thermal.Timeline()
if not __debug__:
	raise RuntimeError("checks require assertions")
ROOT=Path.cwd()
HERE=Path(__file__).resolve().parent
EXPECTED=json.loads((HERE/'EXPECTED.json').read_text(),parse_float=Decimal)
from fixtures import short_passes,timed_source
from fixtures import LIMITS,EXTRA
BASE="a173bbe4af0a9142908c7b6c391bed1214800d1c"
MASKS={'one':{4},'all':set(range(16))}
AA=list(LIMITS)
GROUP = "cycles:u,instructions:u,task-clock,duration_time"
BUDGET = "1099511627775"
ROLES = ("base", "comparison")
CACHE = dict(base="left", comparison="rght")
from wrapper import UNSET,run,check,timeout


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
	source=HERE/timed_source(kernel,int(n),passes,role,session)
	binary=out/('rnx-'+CACHE[role])
	warm=round_no==0
	cmd=[str(binary),'--color=never','run','--native=on','--budget',BUDGET]+(['--debug-engine'] if warm else [])+[str(source)]
	tmp=out/'tmp'
	stat=tmp/'perf.csv'
	stat.unlink(missing_ok=True)
	env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),LC_ALL='C',XDG_CACHE_HOME=str(out/CACHE[role]),TMPDIR=str(tmp))
	cpus=sorted(MASKS[mask])
	before=thermal.snapshot(cpus)
	t=time.perf_counter_ns()
	row=dict(block=block,role=role,passes=passes,round=round_no,position=pos,replicate=rep,letter=letter,
		start=t,utc=time.time(),gap_ns=t-last,cmd=cmd,binary_sha256=hashes[binary.name],session=session)
	try:
		row["timeout"]=timeout(kernel,role,session)
		p=run(cmd,stat,GROUP,env,out,seconds=row["timeout"])
		last=time.perf_counter_ns()
		row.update(end=last,outer_ns=last-t,exit=p.returncode,stdout=p.stdout,stderr=p.stderr)
		assert p.returncode==0 and list(map(Decimal,p.stdout.split()))==EXPECTED[source.name]
		if warm:assert 'engine=execution native-requested=on' in p.stderr
		row.update(read_counter(stat.read_text(),mask))
		row["ceiling"]=check(row["events"],int(n),passes,kernel,role,session)
	finally:
		end=time.perf_counter_ns()
		after=thermal.snapshot(cpus)
		row.update(start_ns=t,elapsed=end-t,cpus=cpus,thermal_before=before,thermal_after=after,
			thermal_delta=thermal.difference(cpus,before,after))
		timeline.record(row)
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
		serial=rows[0]["block"].startswith("one-")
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
	raw={l:[] for l in 'ABCD'}
	values=[]
	for j,o in enumerate(orders,1):
		samples=[capture(out,b,ROLES[l in 'CD'],(4*k or 1) if l in 'BD' else k,j,i+1,rep,l)
			for rep in (1,2,3) for i,l in enumerate(o)]
		for r in samples:
			raw[r['letter']].append(r['wall_ns'])
		if k:
			v=round_metric(samples,int(n),k,'wall_ns')
			if min(v['deltas'].values())<=0:raise ValueError("nonpositive descriptive slope")
			values.append(v)
	return dict(raw_ns=raw,rounds=values,median=statistics.median(v['ratio'] for v in values))

def main():
	global hashes,log,last,session
	part=sys.argv.pop(2)
	assert part in ("filtered","samples")
	session=sys.argv[1]
	assert session in ("aa","prototype","candidate")
	assert len(sys.argv)==(3 if session=="aa" else 6)
	manifest=HERE/"SHA256SUMS"
	assert sha(manifest)==sys.argv[2]
	subprocess.run(["sha256sum","--quiet","-c","SHA256SUMS"],cwd=HERE,check=True)
	schedule=controls()
	assert session!='aa' or part!='samples'
	if session!='aa':
		import witness
		proof=ROOT/(session+'-witness.json')
		proof_data=json.loads(proof.read_text())
		assert proof_data['revision']==sys.argv[4] and proof_data['runner']==sys.argv[5] and proof_data['manifest']==sys.argv[2]
		assert proof_data['phase']==session
		witness.verify(proof_data)
	out=ROOT/(session+"-"+part)
	os.sched_setaffinity(0,MASKS["all"])
	before=snapshot()
	assert before["cpu"]==sorted(MASKS["all"]) and before["host"]=="optiplex"
	base=(ROOT/"base",BASE,(HERE/"base.sha256").read_text().split()[0])
	other=base
	if session!="aa":
		other=(Path(sys.argv[3]).resolve(strict=True),sys.argv[4],sys.argv[5])
		assert re.fullmatch("[a-f0-9]{40}",other[1]) and other[1]!=BASE and other[2]!=base[2]
	out.mkdir()
	data=dict(session=session,part=part,manifest=sha(manifest),status="INCOMPLETE",before=before,
		runners={},blocks={},decisions={},splits=[],limits=LIMITS)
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
		blocks=list(LIMITS) if part!="samples" else []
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
					data.setdefault("decisions",{})[block]=decision(rounds,LIMITS[block],session=="aa",block)
					if data["decisions"][block]["errors"]:raise ValueError("failed block "+block)
		if part=='samples':
			data['diagnostics']={}
			with (out/'diagnostics.jsonl').open('x') as log:
				for b in EXTRA:
					try:data['diagnostics'][b]=diagnostic(out,b,schedule[session][b][:2])
					except Exception as e:data['diagnostics'][b]=dict(unavailable=repr(e))
			import context
			data["duckdb"]=context.run(out,sys.modules[__name__])
		os.sched_setaffinity(0,MASKS['all'])
		data["after"]=snapshot()
		assert all(sha(out/name)==h for name,h in hashes.items())
		assert set(data["decisions"])==set(blocks)
		if session!="aa":data['witness_sha256']=sha(proof)
		data["medians"]={b:v["median"] for b,v in data["decisions"].items()}
		data["status"]="FAIL" if any(v["errors"] for v in data["decisions"].values()) else "PASS"
	except BaseException:
		data["status"]="FAIL"
		data["error"]=traceback.format_exc()
		raise
	finally:
		data['thermal_flags']=[{k:r[k] for k in ('block','role','letter','start_ns','thermal_delta')} for r in timeline.flags]
		(out/"RESULT.json").write_text(json.dumps(data,indent=2)+"\n")
		print(data["status"],out/"RESULT.json",data.get("medians",{}))
	if data["status"]!="PASS":
		sys.exit(1)

if __name__=="__main__":
	main()
