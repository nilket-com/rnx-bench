"""Deterministic tests. No external runtimes or measurements required."""
from collections import Counter
import hashlib
from itertools import accumulate
import re
import unittest

import cli
import gate
from fixtures import RUNGS, cells, expected, expression, rune, stages
from report import checked, headline, power_text, verify
from run import command, env
from thermal import Timeline
from suite import key, order_pairs, plan_cells, plan_check, plan_command, schedule, size_pairs, sizing, witness_route


class Harness(unittest.TestCase):
	def test_programs(self):
		for op, count in RUNGS.items():
			self.assertEqual(sum(len(re.findall(r"[+*-]",s)) for s in stages(op)), count)
			src = rune("today",op,"sum",67,4)
			if op == "dot":
				self.assertIn("x.dot(y)",src)
			else:
				self.assertEqual(src.count("while idx"),1)
				self.assertEqual(src.count("let z ="),1)
				self.assertIn("z.sum()",src)
			self.assertEqual(rune("iter",op,"collect",67,1).count(".map("),len(stages(op)))
		self.assertIn("1.0*a+2.0", rune("iter","horner","sum",67,1))
		self.assertEqual(expected("limits","collect",67,1,True),[(i*37%8)*.5-2 for i in range(67)])

	def test_four_maps(self):
		self.assertEqual(expression("four").count("a*b"),1)
		self.assertEqual(sum(ch in "+-*" for ch in expression("four")),8)
		x, y = -2., -8.
		v = (x*y+x)*.5+1.
		self.assertEqual(expected("four","collect",1,1,True),[(v*.75-.25)*.5+2.])

	def test_plan_controls(self):
		plans = list(plan_cells())
		self.assertEqual(len(set(plans)),16)
		texts = dict(duckdb="Projection inputs a + 1.0 - 1.0", polars='SELECT col("a") + 1.0 - 1.0',
			numexpr="add_ddd r0 r1[a] r2[c]\nsub_ddd r0 r0 r2[c]")
		for c in plans:
			lane,op,term,n,t = c
			text = "Window ORDER BY i" if op=="cumsum" else texts[lane]
			row = dict(cmd=plan_command(c)[0],cpus=[4] if t==1 else list(range(16)),
				exit=0,stderr="",stdout=text)
			# Preserve reduced counts. A planner may legitimately fold operations.
			self.assertEqual(plan_check(c,row),None if op=="cumsum" else [1,1])
			with self.assertRaises(ValueError):
				plan_check(c,row|dict(stdout=""))

	def test_prefix_oracle(self):
		for n in (1,63,64,65,67,129):
			prefix = list(accumulate((i*37%64)*.25-8 for i in range(n)))
			self.assertEqual(expected("cumsum","kernel",n,1,True),prefix)
			self.assertEqual(expected("cumsum","kernel",n,2,duck=True),[n,sum(prefix)]*2)
			self.assertEqual(expected("cumsum","kernel",n,4),[prefix[-1]*4])

	def test_timer(self):
		stmt = cli.query("cumsum","kernel",67,16,2,"measure")
		parts = stmt.split(".timer on\n")
		self.assertEqual(len(parts),3)
		for part in parts[1:]:
			timed, check = part.split(".timer off")
			self.assertIn("OVER (ORDER BY i)",timed)
			self.assertNotIn("storage_info",timed)
			self.assertIn("storage_info",check)
		raw = """settings,1,uncompressed
storage,inputs,a,DOUBLE,Uncompressed,2,67
storage,inputs,a,VALIDITY,Uncompressed,1,67
3.25
Run Time (s): real 0.003 user 0.004102 sys 0.000127
"""
		def parse(text):
			return cli.parse(text,"sum","kernel",67,1,1,"measure")
		self.assertEqual(parse(raw),([3.25],[3_000_000]))
		for a,b in (("Uncompressed","RLE"),("67","66"),("VALIDITY","DOUBLE"),
				("settings,1","settings,16"),("Run Time","CPU Time")):
			with self.assertRaises(ValueError):
				parse(raw.replace(a,b))

	def test_masks(self):
		for t in (1,16):
			for name in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS",
					"POLARS_MAX_THREADS","NUMEXPR_NUM_THREADS","NUMEXPR_MAX_THREADS"):
				self.assertEqual(env(t,"numpy")[name],str(t))

	def test_witness(self):
		def route(stderr, lane="iter", terminal="sum"):
			return witness_route(dict(cell=(lane,"four",terminal,10000000,16),stderr=stderr))
		fill = "WRITE 10000000 [4, 4]\n"
		it = "ITER 10000000 false\n"
		red = "RED 10000000 true [1, 2, 0]"
		self.assertEqual(route(fill+it+red),[["F64X2",2]])
		self.assertEqual(route(fill+"ITER 10000000 true\nWRITE 10000000 [3, 5]",terminal="collect"),[["F64X2",2]])
		self.assertEqual(route(fill+"RED 10000000 false [1]","today"),[["no tiled writer",1],["reduce",1]])
		self.assertEqual(witness_route(dict(cell=("iter","four","sum",10000000,1),stderr=it+"RED 10000000 true [1]")),[["F64X2",1]])
		def kernel(stderr, threads=16):
			return witness_route(dict(cell=("today","filtered","kernel",10000000,threads),stderr=stderr))
		self.assertEqual(kernel(fill+red),[["reduce",2]])
		self.assertEqual(kernel("",1),[["serial sum_if",1]])
		for bad in (fill, fill+red.replace("true","false"), fill+red+"\n"+red):
			with self.assertRaises(ValueError):
				kernel(bad)
		with self.assertRaises(ValueError):
			kernel("RED 10000000 true [1]", 1)
		for bad in (it+red,fill+red,fill+it,fill+it+it+red,fill+it+red.replace("true","false"),fill+it+red.replace("1, 2","0, 1")):
			with self.assertRaises(ValueError):
				route(bad)

	def test_replay_bindings(self):
		c = ["today","sum","kernel",67,1]
		cmd, src = command(c,4,"measure")
		row = dict(cmd=cmd, source=hashlib.sha256(src.encode()).hexdigest(), cell=c, passes=4,
			phase="measure", round=1, cpus=[4], exit=0, ns=123, elapsed=123,
			stdout=str(expected("sum","kernel",67,4)[0]), stderr="rnx: engine=execution native-requested=on")
		self.assertEqual(verify(row,c,4,"measure",1),123)
		for bad in (dict(stdout="0"),dict(source=""),dict(stderr=""),dict(ns=10),dict(round=2),dict(cpus=[0])):
			with self.assertRaises(ValueError):
				verify(row|bad,c,4,"measure",1)

	def test_order(self):
		jobs = list(cells())
		self.assertEqual(len(set(jobs)),328)
		pilots = {key(c):dict(k=3) for c in jobs}
		planned = schedule(pilots,[])
		self.assertEqual(planned,schedule(pilots,[]))
		self.assertEqual(Counter((tuple(c),p,r) for c,p,r in planned),
			Counter((c,p,r) for c in jobs for p in (3,12) for r in (1,2,3)))
		for (c,p,r),(d,q,s) in zip(planned[::2],planned[1::2]):
			self.assertEqual((c,r,p*q),(d,s,36))
		self.assertFalse(any(c[0]=="numpy" for c,p,r in schedule(pilots,["numpy"])))
		self.assertEqual(headline([4,1,3]),3)
		self.assertIsNone(headline([4,0,3]))
		row = dict(cell=jobs[-1],ns=1_000_000,elapsed=10_000_000)
		self.assertEqual(sizing(row,row)["k"],20)

	def test_gate(self):
		x = 1
		for n in range(300):
			self.assertEqual(gate.lcg(n), x)
			x = (x*6364136223846793005 + 1442695040888963407) % 2**64
		clock = [0]
		def check(ms):
			clock[0] += 1
			return dict(phase="pace", cmd=gate.PACE, cpus=[4], exit=0, stdout=gate.OUT, stderr="",
				elapsed=ms*10**6, start_ns=clock[0])
		def session(times, pairs):
			stream, slept = [], []
			script = iter(times)
			def pace():
				stream.append(check(next(script)))
				return stream[-1]
			def take(item, attempt):
				stream.append(dict(item=item, attempt=attempt))
			gate.drive(gate.Gate(), pace, pairs, take, slept.append)
			self.assertIsNone(next(script, None))
			return stream, slept
		pairs = [("a1", "a4"), ("b1", "b4"), ("c1", "c4"), ("d1", "d4")]
		calm = [40]*gate.CALIBRATE
		# a: two slow checks, a slow check after the pair, then a clean retake. b: clean.
		# c: the gate gives up after TRIES slow checks and the retake also ends slow.
		# d: the gate gives up, the host recovers during the pair, and the pair is retaken.
		times = (calm + [200, 200, 41, 190, 42, 40] + [40, 40] + [200]*gate.TRIES + [200, 45, 200]
			+ [200]*gate.TRIES + [40, 40, 40])
		stream, slept = session(times, pairs)
		self.assertEqual(slept, [1]*gate.CALIBRATE + [gate.WAIT]*2 + [gate.WAIT]*(gate.TRIES-1)*2)
		def verify(row, item):
			self.assertEqual(row["item"], item)
		kept = gate.replay(gate.Gate(), stream, pairs, verify)
		self.assertEqual([(attempt, guarded) for _, attempt, guarded in kept], [(2, True), (1, True), (2, False), (2, True)])
		seeded = gate.Gate(40*10**6)
		self.assertTrue(seeded.check(check(50)))
		self.assertFalse(seeded.check(check(51)))
		self.assertEqual(seeded.best, 40*10**6)
		self.assertEqual([[r["item"] for r in rows] for rows, _, _ in kept], [list(p) for p in pairs])
		samples = [i for i, r in enumerate(stream) if "item" in r]
		for bad in (stream[:samples[2]] + stream[samples[4]-1:], stream[:-1], stream + [check(40)],
				[r | dict(attempt=1) if "item" in r else r for r in stream],
				[r | dict(stdout="0\n") if r is stream[3] else r for r in stream],
				[r | dict(cpus=[0]) if r is stream[gate.CALIBRATE] else r for r in stream]):
			with self.assertRaises((ValueError, StopIteration)):
				gate.replay(gate.Gate(), bad, pairs, verify)
		order = schedule({key(c):dict(k=2) for c in cells()},[])
		self.assertEqual(len(order_pairs(order)), 3*328)
		with self.assertRaises(ValueError):
			order_pairs(order[1:-1])
		self.assertEqual(size_pairs()[0][1], (next(iter(cells())), 4, 0))

	def test_gate_timeline(self):
		clock = [0]
		def stamp(row, ms):
			counts = {"4": dict(core_throttle_count=0, package_throttle_count=0)}
			row.update(start_ns=clock[0], elapsed=ms*10**6, cpus=[4], thermal_before=counts,
				thermal_after=counts, thermal_delta=counts)
			clock[0] += ms*10**6 + 1
			return row
		times = iter([40]*gate.CALIBRATE + [200, 41, 190, 40, 40])
		stream = []
		def pace():
			stream.append(stamp(dict(phase="pace", cmd=gate.PACE, exit=0, stdout=gate.OUT, stderr=""), next(times)))
			return stream[-1]
		def take(item, attempt):
			stream.append(stamp(dict(item=item, attempt=attempt), 100))
		gate.drive(gate.Gate(), pace, [("a1", "a4")], take, lambda seconds: None)
		def verify(row, item):
			self.assertEqual(row["item"], item)
		def replay(rows):
			return gate.replay(gate.Gate(), checked(rows, Timeline()), [("a1", "a4")], verify)
		self.assertEqual([attempt for _, attempt, _ in replay(stream)], [2])
		first = next(i for i, r in enumerate(stream) if r.get("attempt") == 1)
		pace_row = gate.CALIBRATE + 1
		overlap = [r | dict(start_ns=stream[pace_row-1]["start_ns"]) if i == pace_row else r for i, r in enumerate(stream)]
		superseded = [r | dict(thermal_delta={"4": dict(core_throttle_count=1, package_throttle_count=0)})
			if i == first else r for i, r in enumerate(stream)]
		for bad in (overlap, superseded):
			with self.assertRaises(ValueError):
				replay(bad)



class PowerText(unittest.TestCase):
	def test_recorded_and_older_runs(self):
		self.assertEqual(power_text({"power": {"long_term": 100.0, "short_term": 100.0, "peak_power": 280.0}}),
			"Package power limits 100 W long term and 100 W short term.")
		self.assertEqual(power_text({}), "Package power limits were not recorded.")


if __name__ == "__main__":
	unittest.main()
