"""Deterministic counter and timing controls, independent of host sysfs."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import report
import run
import thermal


def reading(cpus, n):
	return {str(cpu): dict.fromkeys(thermal.COUNTERS, n) for cpu in cpus}


def sample(start=10):
	return dict(cpus=[4], start_ns=start, elapsed=2, thermal_before=reading([4], 5),
		thermal_after=reading([4], 5), thermal_delta=reading([4], 0),
		lane="today", pair=0)


class Thermal(TestCase):
	def test_sysfs(self):
		with TemporaryDirectory() as tmp, patch.object(thermal, "CPU_ROOT", Path(tmp)):
			root = Path(tmp)/"cpu4"/"thermal_throttle"
			root.mkdir(parents=True)
			with self.assertRaises(FileNotFoundError):
				thermal.snapshot([4])
			for name in thermal.COUNTERS:
				(root/name).write_text("11\n")
			self.assertEqual(thermal.snapshot([4]), reading([4], 11))
			for bad in ("", "-1", "N/A", "1.2"):
				(root/name).write_text(bad)
				with self.assertRaises(ValueError):
					thermal.snapshot([4])

	def test_timer_excludes_counter_reads(self):
		cpus = run.mask(16)
		before = reading(cpus, 3)
		after = deepcopy(before)
		after["4"]["core_throttle_count"] += 2
		for cpu in ("0", "4", "15"):
			after[cpu]["package_throttle_count"] += 1
		steps = []

		def snapshot(mask):
			self.assertEqual(mask, cpus)
			steps.append("read")
			return before if len(steps) == 1 else after

		def clock():
			steps.append("clock")
			return len(steps)*10

		def child(*args, **kwargs):
			steps.append("child")
			return CompletedProcess([], 0, "ok", "")

		with patch.object(run.os, "sched_setaffinity") as pin, \
				patch.object(run.os, "sched_getaffinity", side_effect=[{1},set(cpus)]), \
				patch.object(run.thermal, "snapshot", snapshot), \
				patch.object(run.time, "monotonic_ns", clock), \
				patch.object(run.subprocess, "run", child):
			row = run.launch(["./test"], 16, "iter", timed=True)
		self.assertEqual(steps, ["read","clock","child","clock","read"])
		pin.assert_called_with(0, {1})
		self.assertEqual((row["start_ns"],row["elapsed"]), (20,20))
		row.update(cell=["iter","dot","sum",100000000,16], passes=28, round=2)
		series = thermal.Timeline()
		series.record(row)
		self.assertEqual(row["thermal_delta"]["4"]["core_throttle_count"], 2)
		self.assertEqual(report.event(row)[-2:], ["4", "0, 4, 15"])
		self.assertEqual(series.flags, [row])

	def test_restores_mask_on_failure(self):
		for reads, error in [([PermissionError()], PermissionError),
				([reading([4],0), PermissionError()], PermissionError),
				([reading([4],0)], TimeoutExpired)]:
			with patch.object(run.os, "sched_setaffinity") as pin, \
					patch.object(run.os, "sched_getaffinity", side_effect=[{1}, {4}]), \
					patch.object(run.thermal, "snapshot", side_effect=reads), \
					patch.object(run.subprocess, "run", return_value=CompletedProcess([],0),
						side_effect=TimeoutExpired("test",1) if error is TimeoutExpired else None), \
					self.assertRaises(error):
				run.launch(["./test"], 1, "today", timed=True)
			pin.assert_called_with(0, {1})

	def test_replay_rejects_tampering(self):
		for field in ("thermal_before","thermal_after","thermal_delta","start_ns"):
			row = sample()
			del row[field]
			with self.assertRaises(ValueError):
				thermal.Timeline().record(row)
		for change in (dict(cpus=[4.0]), dict(start_ns=True), dict(start_ns=-1), dict(elapsed=0),
				dict(thermal_after=reading([4],4)), dict(thermal_delta=reading([4],1)),
				dict(thermal_before=reading([4],5.0)), dict(thermal_after={"4":{}}),
				dict(thermal_delta=reading([4],False)), dict(thermal_before=reading([0,4],5))):
			with self.assertRaises(ValueError):
				thermal.Timeline().record(sample() | change)
		series = thermal.Timeline()
		series.record(sample())
		for row in (sample(11), sample(12) | dict(thermal_before=reading([4],4),
				thermal_after=reading([4],4))):
			with self.assertRaises(ValueError):
				series.record(row)

	def test_flags_and_gaps(self):
		pilot, measured = thermal.Timeline(), thermal.Timeline()
		clean = sample()
		measured.record(clean)
		flagged = sample(14)
		flagged.update(thermal_before=reading([4],7),thermal_after=reading([4],7))
		flagged["thermal_after"]["4"]["package_throttle_count"] += 3
		flagged["thermal_delta"]["4"]["package_throttle_count"] = 3
		measured.record(flagged)
		self.assertEqual(measured.flags, [flagged])
		out = StringIO()
		with redirect_stdout(out):
			report.thermal_report(pilot, measured)
		self.assertIn("1 of 2 kept measurement launches", out.getvalue())
		self.assertIn("| 14 | rnx today | startup | exit | — | 1 | 1 | 1 | — | 4 |", out.getvalue())
