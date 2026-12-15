"""Instrument ONLY a disposable observer checkout, never the timed source."""
from pathlib import Path
import sys


def instrument(src):
	root = src/"rune/crates/rune/src"

	def add(path, anchor, statement):
		path = root/path
		text = path.read_text()
		if text.count(anchor) != 1:
			raise ValueError((path, anchor))
		path.write_text(text.replace(anchor, statement))

	heap = "experimental_core/heap/packed_array.rs"
	commit = "experimental_core/region/commit/"
	k = "let parallel = _eligible && *fuel >= x.len();"
	add(heap, k, k + '\n std::eprintln!("ITER {} {}",x.len(),site.collect);')
	k = "testing::record(counts);"
	add("packed_array/reduce/parallel.rs", k, k +
		'\n std::eprintln!("RED {} {} {:?}",input.x.len(),input.mapped.is_some(),counts);')
	k = "Ok(reduce(x, y, fuel))"
	add("packed_array/reduce.rs", k, 'std::eprintln!("RED {} false [1]",x.len());\n ' + k)
	k = "let mut tree = reduce::Tree::new();\n\tfor (a, b) in x.chunks(reduce::CHUNK)"
	add(heap, k, 'std::eprintln!("RED {} true [1]",x.len());\n ' + k)
	k = "if let Some(range) = results.iter().filter_map"
	add(commit+"writers/schedule.rs", k,
		'std::eprintln!("WRITE {} {:?}",n,results.each_ref().map(|r|r.count));\n ' + k)
	k = "Ok(exited) => return Ok(Ok(exited)),"
	add(commit+"staged_tiles.rs", k, 'Ok(exited) => { std::eprintln!("TILE {} {} {}",writer.len,LIVE,hi); return Ok(Ok(exited)); },')


if __name__ == "__main__":
	instrument(Path(sys.argv[1]))
