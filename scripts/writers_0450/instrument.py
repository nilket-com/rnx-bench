"""Add receipt events to a disposable observer overlay only."""
import sys
from pathlib import Path

def instrument(root):
	def replace(path,needle,change):
		path=root/'rune/crates/rune/src'/path
		text=path.read_text()
		if text.count(needle)!=1:
			raise ValueError((path,needle))
		path.write_text(text.replace(needle,change))
	core='experimental_core/'
	commit=core+'region/commit/'
	k='let parallel = if self.native.live_destination()'
	replace(core+'region/cache.rs',k,'''if self.region.writes_pair() || self.region.writes_three() {
			std::eprintln!("CERT {} {} {}", self.region.writes_three(), self.native.live_destination(), self.native.observed_independence());
		}
		'''+k)
	k='pub(crate) fn live_destination(&self) -> bool {'
	replace('experimental_native/boundary.rs',k,'pub(crate) fn observed_independence(&self) -> bool { self.independent }\n\t'+k)
	k='Ok(Ok(exit)) => Ok(Ok(exit)),'
	replace(commit+'staged_tiles.rs',k,'''Ok(Ok(exit)) => {
			std::eprintln!("SERIAL {} {} {}", LIVE, lo, lo + count);
			Ok(Ok(exit))
		},''')
	k='Ok(final_tile.then_some(Last {'
	replace(commit+'writers.rs',k,'''std::eprintln!("PAR {:?} {} {}", std::thread::current().id(), lo, hi);
		'''+k)
	k='Ok((start + rows == n).then_some(()))'
	replace(commit+'fill/modular.rs',k,'''std::eprintln!("INIT {} {} {}", d, start, start + rows);
			'''+k)
	k='store.array_set(receiver, index, value)'
	replace(core+'execute/packed_array.rs',k,'''store.array_set(receiver, index, value)?;
		std::thread_local! {
			static NEXT: core::cell::Cell<i64> = const { core::cell::Cell::new(0) };
		}
		let Value::I64(j) = index else { panic!() };
		NEXT.with(|next| {
			if j == 0 { next.set(0); }
			if next.replace(j+1) != j && j % 1024 == 0 { std::eprintln!("DISCONTINUITY {}",j); }
			if j % 1024 == 0 { std::eprintln!("INTERP {}",j); }
		});
		Ok(())''')

if __name__=='__main__':
	instrument(Path(sys.argv[1]))
