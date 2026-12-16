"""Deterministic tests. No external runtimes or measurements required."""
from collections import Counter
import hashlib
from itertools import accumulate
import re
import unittest

import cli
from fixtures import RUNGS, cells, expected, expression, rune, stages
from report import headline, verify
from run import command, env
from suite import key, plan_cells, plan_check, plan_command, schedule, sizing, witness_route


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


if __name__ == "__main__":
	unittest.main()
