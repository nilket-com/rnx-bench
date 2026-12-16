"""Deterministic tests. No external runtimes or measurements required."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from report import cells, route_text, versus
from suite import CONTENDERS, KERNELS, ROUNDS, SETTINGS, SIZES, Runner, environment, key, route

FILL = "WRITE 10000000 [77, 79, 77, 76, 77, 75, 76, 74]"


class Routes(unittest.TestCase):
	def test_one_cpu_reductions_are_one_job(self):
		self.assertEqual(route("sum", 100, 2, "RED 100 false [1]\nRED 100 false [1]\n", 1), ["RED", [1]])
		self.assertEqual(route("filtered", 100, 2, "", 1), ["SERIAL", [1]])
		with self.assertRaises(SystemExit):
			route("filtered", 100, 1, "RED 100 true [1]\n", 1)

	def test_one_cpu_writers_are_one_participant(self):
		for kernel in ("axpy", "fused", "cumsum"):
			self.assertEqual(route(kernel, 100, 2, "TILE 100 true 100\nTILE 100 true 100\n", 1), ["TILE", [1]])

	def test_one_cpu_refuses_other_routes(self):
		for kernel, stderr in (("sum", "RED 100 false [1, 1]\nRED 100 false [1]\n"), ("sum", "RED 100 false [1]\n"),
				("fused", "WRITE 100 [5]\nTILE 100 true 100\n"), ("dot", "RED 100 true [1]\nRED 100 true [1]\n")):
			with self.assertRaises(SystemExit):
				route(kernel, 100, 2, stderr, 1)

	def test_sixteen_cpus_need_the_parallel_fill(self):
		red = "RED 10000000 false [38, 39, 39, 39, 38, 37, 37, 39]"
		self.assertEqual(route("sum", 10**7, 2, f"{FILL}\n{red}\n{red}\n", 16), ["RED", [8]])
		with self.assertRaises(SystemExit):
			route("sum", 10**7, 2, f"{red}\n{red}\n", 16)


class Launch(unittest.TestCase):
	def test_julia_threads_follow_the_setting(self):
		r = Runner("/opt/julia", None)
		for cpus in SETTINGS:
			cmd = r.command("julia-tuned", "dot", 1000, 3, cpus, False)
			self.assertEqual(cmd[3:], [f"--threads={cpus},0", "kernel.jl", "tuned", "dot", "1000", "3", str(cpus)])
		self.assertEqual(r.command("julia-base", "sum", 67, 3, 1, False)[5], "base")

	def test_environment_isolates_julia(self):
		with patch.dict(os.environ, {"JULIA_NUM_THREADS": "4", "JULIA_DEPOT_PATH": "/home/x/.julia", "OPENBLAS_NUM_THREADS": "2"}):
			env = environment(Path("/run"))
		self.assertEqual(env["JULIA_DEPOT_PATH"], "/run/depot:")
		self.assertNotIn("JULIA_NUM_THREADS", env)
		self.assertNotIn("OPENBLAS_NUM_THREADS", env)


class Report(unittest.TestCase):
	def test_cells_take_the_slope_over_the_extra_passes(self):
		meta = dict(counts={key(c, k, n, s): 2 for c in CONTENDERS for k in KERNELS for n in SIZES for s in SETTINGS})
		rows = []
		for c in CONTENDERS:
			for k in KERNELS:
				for n in SIZES:
					for s in SETTINGS:
						for rnd in range(ROUNDS):
							for passes in (2, 8):
								rows.append(dict(phase="round", contender=c, kernel=k, n=n, cpus=s, round=rnd, passes=passes,
									wall_ns=10**9 + passes * n * (rnd + 1), cpu_ns=10**9 + 2 * passes * n * (rnd + 1)))
		data = cells(meta, rows)
		cell = data["rnx", "sum", SIZES[0], 1]
		self.assertEqual(cell["ns"], [float(r + 1) for r in range(ROUNDS)])
		self.assertEqual(cell["busy"], [2.0] * ROUNDS)
		with self.assertRaises(SystemExit):
			cells(meta, rows[1:])

	def test_wording(self):
		def cell(*ns):
			return dict(ns=list(ns))
		self.assertEqual(versus(cell(0.1), cell(0.25)), "rnx 2.50× faster")
		self.assertEqual(versus(cell(0.3), cell(0.15)), "Julia 2.00× faster")
		self.assertEqual(versus(cell(0.303), cell(0.302)), "even")
		self.assertEqual(versus(cell(0.10, 0.11), cell(0.115, 0.115)), "even")
		self.assertEqual(versus(cell(0.10, 0.10), cell(0.115, 0.115)), "rnx 1.15× faster")
		meta = dict(routes={"sum-100-1": ["rnx: engine=execution native-requested=on", "RED", [1]],
			"sum-100-16": ["rnx: engine=execution native-requested=on", "RED", [8]],
			"cumsum-100-16": ["rnx: engine=execution native-requested=on", "TILE", [1]]})
		self.assertEqual(route_text(meta, "sum", 100, 1), "reduce, 1 job")
		meta["routes"]["filtered-100-1"] = ["rnx: engine=execution native-requested=on", "SERIAL", [1]]
		self.assertEqual(route_text(meta, "filtered", 100, 1), "serial sum_if, 1 job")
		self.assertEqual(route_text(meta, "sum", 100, 16), "reduce, 8 workers")
		self.assertEqual(route_text(meta, "cumsum", 100, 16), "live writer, 1 participant")


if __name__ == "__main__":
	unittest.main()
