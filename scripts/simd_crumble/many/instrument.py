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
f='commit/counts.rs'
a='let outcome = schedule::run'
insert(f,a,'''use core::sync::atomic::{AtomicUsize, Ordering::Relaxed};
let rows = AtomicUsize::new(0);
let probes = AtomicUsize::new(0);
'''+a)
a='let hits = k.count(core::hint::black_box([x, y]))?;'
insert(f,a,a+' rows.fetch_add(len,Relaxed);')
a='let valid = |local:'
insert(f,a,'''if kernel.is_some() {probes.fetch_add(hi-from,Relaxed);}
'''+a)
a='drop(lease);'
insert(f,a,a+'''
std::eprintln!("AVX2 {} {} {}",scan.passes,rows.load(Relaxed),probes.load(Relaxed));''')
a='let total = states'
insert('commit/counts/schedule.rs',a,'''std::eprintln!("WORK {n} {:?}",states.each_ref().map(|s|s.jobs));
'''+a)
