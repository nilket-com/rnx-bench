#!/usr/bin/env python3
"""Unit tests for SIMD crumble window sizing, cooldown metadata, and report text."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pipeline_run
import run


def linear_window(setup_s: float, per_pass_s: float):
	def timed(passes: int) -> int:
		return round((setup_s + passes * per_pass_s) * 1e9)

	return lambda k: run.window(timed, k)


class WindowSizingTest(unittest.TestCase):
	def test_setup_ns_linear_intercept(self):
		t_lo = round((2.0 + 18 * 0.0075) * 1e9)
		t_hi = round((2.0 + 72 * 0.0075) * 1e9)
		self.assertAlmostEqual(run.setup_ns(18, 72, t_lo, t_hi), 2.0e9, delta=1e3)
		self.assertEqual(run.setup_ns(10, 40, 100, 500), 0.0)

	def test_fast_setup_meets_target(self):
		win = linear_window(0.05, 0.005)
		t1, t4 = round((0.05 + 0.005) * 1e9), round((0.05 + 4 * 0.005) * 1e9)
		first = run.first_estimate(10_000_000, 1, 4, t1, t4)
		k = run.size_window(first, win)
		d, total, setup = win(k)
		self.assertGreaterEqual(d, run.window_goal_ns(setup))
		self.assertLessEqual(total, run.MAX_RUN_NS)

	def test_high_setup_rnx_10m_reaches_setup_goal(self):
		win = linear_window(2.0, 0.0075)
		t1, t4 = round((2.0 + 0.0075) * 1e9), round((2.0 + 4 * 0.0075) * 1e9)
		first = run.first_estimate(10_000_000, 1, 4, t1, t4)
		k = run.size_window(first, win)
		d, total, setup = win(k)
		self.assertGreaterEqual(d, setup)
		self.assertGreaterEqual(d, run.TARGET_NS)
		self.assertLessEqual(total, run.MAX_RUN_NS)

	def test_high_setup_respects_per_process_cap(self):
		win = linear_window(6.0, 0.05)
		k = run.size_window(1, win)
		_, total, _ = win(k)
		self.assertLessEqual(total, run.MAX_RUN_NS)

	def test_zero_cost_respects_reference_cap(self):
		win = linear_window(0.2, 0.0)
		k = run.size_window(1, win, k_max=50)
		self.assertEqual(k, 50)

	def test_confirm_window_resizes_short_seed(self):
		win = linear_window(2.0, 0.0075)
		k = run.confirm_window(18, win)
		d, total, setup = win(k)
		self.assertGreaterEqual(d, run.window_goal_ns(setup))
		self.assertLessEqual(total, run.MAX_RUN_NS)

	def test_reusable_counts_rejects_old_10m_or_short_window(self):
		versions = {"host": "strix", "rnx": "r1", "python": "p1", "gcc": "g1"}
		prev = {
			"rev": "abc",
			"versions": versions,
			"cooldown_s": run.COOLDOWN_S,
			"cooldown_min_n": run.COOLDOWN_MIN_N,
			"pass_counts": {
				"rnx|sum|1000000": [200, 800],
				"rnx|sum|10000000": [18, 72],
				"C scalar|sum|10000000": [50, 200],
			},
			"samples_ns": {
				"rnx|sum|1000000|k": [{"round": 0, "ns": 400_000_000}],
				"rnx|sum|1000000|4k": [{"round": 0, "ns": 1_200_000_000}],
				"rnx|sum|10000000|k": [{"round": 0, "ns": 2_150_000_000}],
				"rnx|sum|10000000|4k": [{"round": 0, "ns": 2_580_000_000}],
				"C scalar|sum|10000000|k": [{"round": 0, "ns": 250_000_000}],
				"C scalar|sum|10000000|4k": [{"round": 0, "ns": 950_000_000}],
			},
		}
		kept = run.reusable_counts(prev, "abc", versions)
		self.assertIn("rnx|sum|1000000", kept)
		self.assertNotIn("rnx|sum|10000000", kept)
		self.assertIn("C scalar|sum|10000000", kept)

		old = dict(prev)
		old.pop("cooldown_s")
		kept_old = run.reusable_counts(old, "abc", versions)
		self.assertIn("rnx|sum|1000000", kept_old)
		self.assertNotIn("C scalar|sum|10000000", kept_old)

	def test_render_mentions_cooldown_and_write_up(self):
		r = {
			"rev": "4a5bbfea00000000",
			"versions": {"host": "strix", "cpu": 4, "rnx": "rune 0.15", "python": "3.14", "gcc": "gcc 15"},
			"target_ns": run.TARGET_NS,
			"cooldown_s": run.COOLDOWN_S,
			"cooldown_min_n": run.COOLDOWN_MIN_N,
			"kernels": ["sum"],
			"sizes": [10_000_000],
			"contenders": ["rnx"],
			"per_element_ns": {"rnx|sum|10000000": {"median": 0.75, "slopes": [0.75]}},
			"first_result_ms": {},
			"full_output_parity": {},
		}
		md = run.render(r)
		self.assertIn("10,000,000 elements or more pauses 2 s", md)
		self.assertIn("simd-crumble-10m-variance-2026-12-06.md", md)
		self.assertIn("max(0.6 s, setup)", md)

		pr = {
			"rev": "4a5bbfea00000000",
			"versions": {"host": "strix", "cpu": 4, "rnx": "rune 0.15", "python": "3.14", "gcc": "gcc 15"},
			"target_ns": run.TARGET_NS,
			"cooldown_s": run.COOLDOWN_S,
			"cooldown_min_n": run.COOLDOWN_MIN_N,
			"thresholds": [5],
			"sizes": [10_000_000],
			"contenders": ["C scalar fused"],
			"per_row_ns": {"C scalar fused|5|10000000": {"median": 1.2, "slopes": [1.2]}},
			"c_scratch_bytes": {},
		}
		pmd = pipeline_run.render(pr)
		self.assertIn("10,000,000 rows or more pauses 2 s", pmd)
		self.assertIn("simd-crumble-10m-variance-2026-12-06.md", pmd)
		self.assertIn("max(0.6 s, setup)", pmd)


if __name__ == "__main__":
	unittest.main()
