"""Linux thermal counters for one child launch. Never add counts across CPUs."""
from pathlib import Path

from fixtures import require

CPU_ROOT = Path("/sys/devices/system/cpu")
COUNTERS = ("core_throttle_count", "package_throttle_count")


def snapshot(cpus):
	values = {}
	for cpu in cpus:
		root = CPU_ROOT / f"cpu{cpu}" / "thermal_throttle"
		values[str(cpu)] = {}
		for name in COUNTERS:
			path = root / name
			text = path.read_text(encoding="ascii").strip()
			require(text.isdecimal(), f"invalid counter in {path}")
			values[str(cpu)][name] = int(text)
	return values


def difference(cpus, before, after):
	for reading in (before, after):
		require(isinstance(reading, dict) and reading.keys() == set(map(str, cpus)), "thermal CPU mask")
		for counts in reading.values():
			require(isinstance(counts, dict) and counts.keys() == set(COUNTERS), "thermal counters")
			require(all(type(n) is int and n >= 0 for n in counts.values()), "thermal reading")
	delta = {}
	for cpu in before:
		delta[cpu] = {}
		for name in COUNTERS:
			change = after[cpu][name] - before[cpu][name]
			require(change >= 0, f"CPU {cpu} {name} decreased")
			delta[cpu][name] = change
	return delta


def validate(row, earliest):
	start = row.get("start_ns")
	require(type(start) is int and start >= earliest, "invalid or overlapping monotonic start")
	require(all(type(cpu) is int for cpu in row["cpus"]), "invalid CPU id")
	before, after = row.get("thermal_before"), row.get("thermal_after")
	delta = difference(row["cpus"], before, after)
	saved = row.get("thermal_delta")
	require(saved == delta and all(type(n) is int for counts in saved.values()
		for n in counts.values()), "thermal delta mismatch")
	return delta


class Timeline:
	"""Check one serial suite invocation, including intervals between launches."""

	def __init__(self):
		self.end = 0
		self.last = {}
		self.flags = []
		self.count = 0

	def record(self, row, timed=True):
		delta = validate(row, self.end)
		elapsed = row["elapsed"]
		if timed:
			require(type(elapsed) is int and elapsed > 0, "invalid process duration")
		else:
			require(elapsed is None, "unexpected timing on control")
		for cpu, counts in row["thermal_before"].items():
			if cpu in self.last:
				require(all(counts[n] >= self.last[cpu][n] for n in COUNTERS),
					f"CPU {cpu} counter decreased between launches")
		self.end = row["start_ns"] + (elapsed or 1)
		self.last.update(row["thermal_after"])
		self.count += 1
		if any(any(counts.values()) for counts in delta.values()):
			self.flags.append(row)
