"""Last part of the samples session. CLI real seconds only, never scored."""
import json,os,subprocess,time
import hashlib
from statistics import median
import cli,thermal
from fixtures import DUCK

def run(out,bench):
	results={}
	exe=bench.ROOT/'duckdb'
	with (out/'duck.jsonl').open('x') as log:
		for (n,mask),k in DUCK.items():
			name=f'{mask}-duck-{n}'
			try:
				assert bench.sha(exe)==cli.CLI_SHA
				cpus=sorted(bench.MASKS[mask])
				t=len(cpus)
				os.sched_setaffinity(0,cpus)
				assert sorted(os.sched_getaffinity(0))==cpus
				env=dict(PATH='/usr/bin:/bin',HOME=str(out),TMPDIR=str(out/'tmp'),LC_ALL='C',
					XDG_CACHE_HOME=str(out/'tmp'),OMP_DYNAMIC='FALSE',PYTHONDONTWRITEBYTECODE='1')
				for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','POLARS_MAX_THREADS',
						'NUMEXPR_MAX_THREADS','NUMEXPR_NUM_THREADS'):
					env[key]=str(t)
				slopes=[]
				for rnd,order in enumerate(((k,4*k),(4*k,k)),1):
					ns={}
					for p in order:
						path=bench.HERE/f'duck-{mask}-{n}-{p}.sql'
						sql=cli.query("filtered","kernel",n,t,p,"measure")
						digest=hashlib.sha256(sql.encode()).hexdigest()
						assert digest==(bench.HERE/(path.name+".sha256")).read_text().strip()
						before=thermal.snapshot(cpus)
						start=time.monotonic_ns()
						row=dict(block=name,role='duckdb',letter='SQL',start_ns=start,cpus=cpus,
							round=rnd,passes=p,binary=cli.CLI_SHA,source=digest,cmd=cli.ARGS)
						try:
							proc=subprocess.run(cli.ARGS,text=True,capture_output=True,input=sql,
								env=env,timeout=60,cwd=bench.ROOT)
							row.update(stdout=proc.stdout,stderr=proc.stderr,exit=proc.returncode)
							assert proc.returncode==0 and not proc.stderr
							got,times=cli.parse(proc.stdout,'filtered','kernel',n,t,p,'measure')
							assert got==bench.EXPECTED[path.name] and sum(times)>0
							ns[p]=sum(times)
							row.update(timer_ns=times,ns=ns[p])
						finally:
							after=thermal.snapshot(cpus)
							row.update(elapsed=time.monotonic_ns()-start,thermal_before=before,thermal_after=after,
								thermal_delta=thermal.difference(cpus,before,after))
							print(json.dumps(row),file=log,flush=True)
							bench.timeline.record(row)
					slopes.append((ns[4*k]-ns[k])/(3*k*n))
				assert min(slopes)>0
				results[name]=dict(rounds=slopes,median=median(slopes))
			except Exception as e:
				results[name]=dict(unavailable=repr(e))
	return results
