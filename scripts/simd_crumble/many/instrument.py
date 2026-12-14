from pathlib import Path
p=Path("candidate-source/rune/crates/rune/src/packed_array/reduce/parallel.rs")
s=p.read_text().replace('testing::record(counts);','''testing::record(counts);
	std::eprintln!("RED {} {} {} {:?}", input.x.len(),input.y.is_some(),outputs.len(),counts);''')
assert s.count('RED ')==1
p.write_text(s)
p=p.parent.parent/'reduce.rs'
s=p.read_text().replace('Ok(reduce(x, y, fuel))','''std::eprintln!("RED {} {} 1 [1]", x.len(), y.is_some());
	Ok(reduce(x, y, fuel))''')
assert s.count('RED ')==1
p.write_text(s)
from pathlib import Path
root=Path("candidate-source/rune/crates/rune/src/experimental_core/region/commit")
def insert(file,anchor,replacement):
 p=root/file
 s=p.read_text()
 assert s.count(anchor)==1
 p.write_text(s.replace(anchor,replacement))
key="if let Some(range) = results.iter().filter_map"
insert("writers/schedule.rs",key,'''std::eprintln!("WRITE {} {:?}",n,results.each_ref().map(|r| r.count));
	'''+key)
insert("staged_tiles.rs","Ok(exited) => return Ok(Ok(exited)),",'''Ok(exited) => {
				if LIVE {std::eprintln!("WRITE {} {:?}",writer.len,[writer.len.div_ceil(width)]);}
				return Ok(Ok(exited));
			},''')
from pathlib import Path
root=Path("candidate-source/rune/crates/rune/src/experimental_core/region")
def insert(file,anchor,replacement):
 p=root/file
 s=p.read_text()
 assert s.count(anchor)==1,anchor
 p.write_text(s.replace(anchor,replacement))
a="self.native.call_pair(buf, record, inputs).unwrap_or(0)"
insert('cache.rs',a,'''let proof=self.native.count_code(buf.len()).and_then(|(p,_)| {
use crate::experimental_native::lower::counts::Bound;
let Some((i,b))=p.outer else {return Some((buf[p.limit],1))};
Some((buf[p.limit],match b{Bound::Literal(v)=>v,Bound::Slot(j)=>buf[j]}-buf[i]))
});
let v='''+a+''';
if v==1 && record.status==1 {if let Some((n,p))=proof{std::eprintln!("SERIAL {n} {p}");}}
v''')
a='let mut lease = parallel::acquire(n.div_ceil(width))?;'
insert('commit/counts.rs',a,a+'\nstd::eprintln!("PASSES {}",scan.passes);')
f='commit/counts/schedule.rs'
for a,b in [('jobs: usize,','jobs: usize, claim:u128,elapsed:u128,'),('execute(s, i);','let start=std::time::Instant::now(); execute(s,i);'),('let next = queue.lock().unwrap().next();','let t=std::time::Instant::now();let next=queue.lock().unwrap().next();s.claim+=t.elapsed().as_nanos();'),('let Some(k) = next else { break };','let Some(k)=next else {s.elapsed=start.elapsed().as_nanos();break};'),('let total = states','std::eprintln!("WORK {n} {} {} {:?}",states.iter().map(|s|s.claim).sum::<u128>(),states.iter().map(|s|s.elapsed).sum::<u128>(),states.each_ref().map(|s|s.jobs));let total = states')]:
 insert(f,a,b)
