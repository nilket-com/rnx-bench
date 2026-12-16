"""Deterministic tests. No external runtimes or measurements required."""
import unittest

from report import cells, headline, throttling, versions
from rnx_vs_scala import expected_crumble_checksum, rune_crumble_source
from suite import CONTENDERS, KERNELS, ROUNDS, SIZES, TERMINALS, route, rune_source

FILL = "WRITE 10000000 [77, 79, 77, 76, 77, 75, 76, 74]"


def simulate(kernel, n, passes):
	"""What ParKernel and the rnx programs compute, written out in Python."""
	x = [(i * 37 % 64) * 0.25 - 8.0 for i in range(n)]
	y = [(i * 11 % 32) * 0.5 - 8.0 for i in range(n)]
	total = 0.0
	for p in range(passes):
		if kernel == "sum":
			total += sum(x)
		elif kernel == "dot":
			total += sum(a * b for a, b in zip(x, y))
		elif kernel == "filtered":
			total += sum(a for a in x if a > 0.0)
		elif kernel == "axpy":
			y = [b + 0.5 * a for a, b in zip(x, y)]
		elif kernel == "fused":
			total += [a * b + a for a, b in zip(x, y)][p % n]
		else:
			total += sum(x)
	return total + sum(y) if kernel == "axpy" else total


class Sources(unittest.TestCase):
	def test_reductions_use_the_terminals(self):
		for kernel in KERNELS:
			text = rune_source(kernel, 67, 3)
			if kernel in TERMINALS:
				self.assertIn(f"\twhile pass < 3 {{\n\t\ttotal += {TERMINALS[kernel]};\n\t\tpass += 1;\n\t}}\n", text)
				self.assertNotIn("while j < n", text)
			else:
				self.assertEqual(text, rune_crumble_source(kernel, 67, 3))

	def test_checksums_match_the_programs(self):
		for kernel in KERNELS:
			for n in (67, 1000):
				for passes in (1, 3, 4):
					self.assertEqual(simulate(kernel, n, passes), expected_crumble_checksum(kernel, n, passes), (kernel, n, passes))


class Routes(unittest.TestCase):
	def test_reduce_and_writer(self):
		red = "RED 10000000 false [37, 40, 40, 38, 38, 38, 38, 37]"
		self.assertEqual(route("sum", 10_000_000, 2, "\n".join([FILL, red, red])), ["RED", [8]])
		tile = "TILE 10000000 true 10000000"
		self.assertEqual(route("cumsum", 10_000_000, 2, "\n".join([FILL, tile, tile])), ["TILE", [1]])
		write = "WRITE 10000000 [76, 78, 78, 76, 0, 0, 0, 0]"
		self.assertEqual(route("fused", 10_000_000, 2, "\n".join([FILL, write, write])), ["WRITE", [4]])

	def test_refusals(self):
		red = "RED 10000000 false [37, 40, 40, 38, 38, 38, 38, 37]"
		serial = "RED 10000000 false [301, 0, 0, 0, 0, 0, 0, 0]"
		for kernel, lines in [
			("sum", [FILL, red]),  # one pass missing
			("filtered", [FILL, red, red]),  # sum_if reports true
			("sum", [red, red]),  # no parallel fill
			("sum", [FILL, serial, serial]),  # one worker
			("axpy", [FILL, red, red]),  # wrong hook
			("sum", [FILL, red, red, "ITER 10000000 false"]),  # unknown line
		]:
			with self.assertRaises(SystemExit):
				route(kernel, 10_000_000, 2, "\n".join(lines))


class Report(unittest.TestCase):
	def test_slope_cancels_setup(self):
		counts, rows = {}, []
		for c in CONTENDERS:
			for kernel in KERNELS:
				for n in SIZES:
					counts[f"{c}-{kernel}-{n}"] = 5
					for rnd in range(ROUNDS):
						for passes in (5, 20):
							wall = 900_000_000 + passes * n * (0.25 if c == "rnx" else 0.5)
							rows.append(dict(phase="round", contender=c, kernel=kernel, n=n, passes=passes,
								round=rnd, wall_ns=wall, cpu_ns=8 * wall))
		data = cells(dict(counts=counts), rows)
		self.assertEqual(headline(data["rnx", "sum", SIZES[0]]), 0.25)
		self.assertEqual(headline(data["scala", "cumsum", SIZES[1]]), 0.5)
		self.assertEqual(data["rnx", "dot", SIZES[0]]["busy"], [8.0] * ROUNDS)

	def test_versions_and_throttling(self):
		meta = dict(scala="Scala code runner version: 1.18.0\nScala version (default): 3.10.1\n",
			jdk='openjdk version "25.0.5.1" 2026-11-17 LTS\nOpenJDK Runtime Environment\n',
			thermal=dict(before={f"cpu{i}": dict(core_throttle_count=0, package_throttle_count=10) for i in range(4)},
				after={f"cpu{i}": dict(core_throttle_count=9 if i in (2, 3) else 1, package_throttle_count=15) for i in range(4)}))
		self.assertEqual(versions(meta), "Scala 3.10.1 (Scala CLI 1.18.0) on Temurin OpenJDK 25.0.5.1")
		ns = {("rnx", "sum", 1): dict(ns=[1.0, 1.01]), ("scala", "dot", 2_000_000): dict(ns=[1.0, 1.5])}
		text = throttling(meta, ns)
		self.assertIn("package counter rose by 5 events", text)
		self.assertIn("at most 9 (CPUs 2, 3)", text)
		self.assertIn("was 50% (Scala dot at 2M), and for rnx 1%", text)


if __name__ == "__main__":
	unittest.main()
