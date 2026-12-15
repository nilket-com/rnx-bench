import os, signal, subprocess
UNSET=['env','-u','PERF_BUILDID_DIR']
UNTIMED=300

def interpreted(form,role,phase):
	return (role=="base" or phase=="aa") and form.split("_")[0] in ("horner","limits")

def timeout(form,role,phase):
	return 60 if interpreted(form,role,phase) else 30

def check(events,n,passes,form,role,phase):
	count=sum(events[f'cpu_{kind}/instructions/u'] for kind in ('core','atom'))
	rate=12000 if interpreted(form,role,phase) else 200
	ceiling=300_000_000+n*(200+rate*passes)
	if not 0<count<=ceiling:raise ValueError(('instruction ceiling',count,ceiling))
	return ceiling

def run(cmd,stat,group,env,cwd,*,seconds,negative=False):
	args=[*UNSET,'perf','stat','--no-scale','--no-big-num','-x','|','-e',group,'-o',str(stat),'--',*([] if negative else UNSET),*cmd]
	with subprocess.Popen(args,env=env,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
			text=True,stdin=subprocess.DEVNULL,start_new_session=True) as child:
		try:out,err=child.communicate(timeout=seconds)
		except subprocess.TimeoutExpired:
			try:os.killpg(child.pid,signal.SIGKILL)
			except ProcessLookupError:pass
			child.communicate()
			raise
		return subprocess.CompletedProcess(args,child.returncode,out,err)
