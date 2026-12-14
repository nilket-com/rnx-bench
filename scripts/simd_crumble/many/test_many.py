import unittest
import suite as s

class TableTests(unittest.TestCase):
	def test_schedule(self):
		all_cells = set()
		for group in ("first","second"):
			cells = s.cells(group)
			self.assertEqual(len(cells),44)
			self.assertFalse(all_cells.intersection(cells))
			all_cells.update(cells)
			order = list(s.schedule(group))
			self.assertEqual(order,list(s.schedule(group)))
			self.assertCountEqual(order,[(i,c,m) for i in range(1,8) for c in cells for m in (1,4)])

	def test_sources(self):
		for op in s.WRITE+s.COUNT:
			for n in s.old.SIZES:
				k = (16 if n==10000000 else 4) if op in s.WRITE else (24 if n==10000000 else 1)
				folder = 'writers_0445' if op in s.WRITE else 'counts_0446'
				base = s.HERE.parents[1]/folder/f'{op}-{n}-{k}.rn'
				self.assertEqual(s.source(op,n,k,s.pattern(n),False),base.read_text())

	def test_oracles(self):
		for n in (1,63,64,67):
			x = [(i*37%64)*0.25-8 for i in range(n)]
			y = [(i*11%32)*0.5-8 for i in range(n)]
			for op in s.WRITE:
				b = y.copy()
				total = 0
				for p in range(71):
					b = [u+v*0.5 for u,v in zip(b,x)] if op=='axpy' else [u*v+v for u,v in zip(y,x)]
					total += b[p%n]
				self.assertEqual([total],s.expected(op,n,71,'all'))
				self.assertEqual(b,s.expected(op,n,71,'all',True))
			for op in s.COUNT:
				self.assertEqual(s.expected(op,n,3,'mix'),[3*sum(i*37%64<32 for i in range(n))])
				self.assertEqual(s.expected(op,n,3,'zero'),[0])
				self.assertEqual(s.expected(op,n,3,'all'),[3*n])
			self.assertEqual(s.expected('sum',n,3,'all'),[3*sum(x)])
			self.assertEqual(s.expected('dot',n,3,'all'),[3*sum(a*b for a,b in zip(x,y))])

	def test_observer(self):
		self.assertEqual(len(s.cells("counts")),36)
		self.assertEqual(s.participation("PASSES 1\nWORK 65536 0 1 [1,1]\n"*3,"entry","pair",65536,3),[2]*3)
		with self.assertRaises(ValueError):
			s.participation("PASSES 3\nWORK 65536 0 1 [1,1]","entry","pair",65536,3)
		self.assertEqual(s.participation('SERIAL 65536 5','one','pair',65536,5),[1]*5)
		self.assertEqual(s.participation('PASSES 3\nWORK 65536 3 6 [1, 1]','rnx','scalar',65536,3),[2]*3)
		for bad in ('WRITE 65536 [1,2]','WRITE 65536 [4]','WRITE 65536 [2,2]\nWRITE 65536 [2,2]'):
			with self.assertRaises(ValueError):
				s.participation(bad,'rnx','axpy',65536,1)
		with self.assertRaises(ValueError):
			s.participation('RED 65536 true 2 [1,1]','rnx','sum',65536,1)

if __name__=='__main__':
	unittest.main()
