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

	lower = "experimental_native/lower.rs"
	k = "pub(in crate::experimental_native) fn filtered_prefix_limit"
	add(lower,k,"pub(crate) fn filtered_prefix_limit")
	k = "region.nodes = crate::alloc::Vec::new();"
	add("experimental_core/region/cache.rs", k, 'std::eprintln!("LOADED header={} filtered={}",region.header,crate::experimental_native::lower::filtered_prefix_limit(&region).is_some());\n'+k)
	k = "self.native.call_pair(buf, record, inputs).unwrap_or(0)"
	add("experimental_core/region/cache.rs", k, """
						let before = record.fuel;
						let status = self.native.call_pair(buf, record, inputs).unwrap_or(0);
						std::eprintln!("PAIR header={} status={} used={} thread={:?}", self.region.header,status,before.saturating_sub(record.fuel),std::thread::current().id());
						status""")
	k = "if exited.rejected_tile {"
	add("experimental_core/region/cache.rs",k, 'std::eprintln!("ACCEPT header={} status={:?}",self.region.header,exited.status);\n'+k)
if __name__ == '__main__':
	instrument(Path(sys.argv[1]))
