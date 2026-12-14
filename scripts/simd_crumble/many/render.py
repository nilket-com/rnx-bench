"""Render the three multi-core tables directly from the dated Markdown report."""
from pathlib import Path
import re
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from render_graphic import ACCENT, BEST, GRID, INK, MONO, MUTED, NEUTRAL, PANEL, SANS, SURFACE
from report import LABELS, PANELS, TITLE
import suite

def extract(md):
	data = {}
	for name,ops in PANELS+[('Java parallel streams',suite.RED)]:
		block = md.split('\n## '+name+'\n')[1].split('\n## ')[0]
		for n in suite.old.SIZES:
			body = block.split(f'### {n:,} elements\n')[1].split('\n### ')[0]
			table = [[v.strip() for v in row.strip('|').split('|')] for row in body.splitlines() if row.startswith('|')]
			if table[0][1:3]!=[TITLE[op] for op in ops]:
				raise ValueError(table[0])
			for row in table[2:]:
				for op,v in zip(ops,row[1:3],strict=True):
					key = row[0],op,n
					if float(v)<=0 or data.setdefault(key,float(v))!=float(v):
						raise ValueError(key)
	if len(data)!=96:
		raise ValueError('incomplete report')
	return data

def draw(path,out):
	md = path.read_text()
	data = extract(md)
	rev = re.search(r'rnx `([0-9a-f]{8})`',md)[1]
	day = re.search(r'\d{4}-\d{2}-\d{2}',path.name)[0]
	width,height = 1190,1370
	fig = Figure(figsize=(width/100,height/100),dpi=180,facecolor=SURFACE)
	ax = fig.add_axes([0,0,1,1])
	ax.set_xlim(0,width)
	ax.set_ylim(height,0)
	ax.axis('off')
	def label(x,y,s,size=11,color=INK,bold=False,mono=False,align='left'):
		ax.text(x,y,s,ha=align,va='center',family=MONO if mono else SANS,
			fontsize=size,color=color,weight='bold' if bold else 'normal')
	def box(x,y,w,h,color,r=0):
		if r:
			ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle=f'round,pad=0,rounding_size={r}',fc=color,ec='none'))
		else:
			ax.add_patch(Rectangle((x,y),w,h,fc=color,ec='none'))
	box(38,25,1114,1,GRID)
	box(38,24,98,3,ACCENT)
	label(38,65,'Multi-core array performance',26,INK,True)
	label(1152,61,'rnx  '+rev,16,ACCENT,True,True,'right')
	label(38,106,'Optiplex   /   Core i7-12700K   /   8 physical cores   /   16 logical CPUs',12,MUTED)
	label(1152,106,day,11,MUTED,False,True,'right')
	label(38,149,'Median ns per element    ↓  lower is faster',13,INK,True)
	label(1152,149,'Gold marks the lowest time outside the nested rows',11,BEST,False,False,'right')
	left,step = 254,222
	y = 176
	for name,ops in PANELS:
		lanes = suite.LANES+(['java'] if ops==suite.RED else [])
		labels = LABELS.copy()
		if ops==suite.COUNT:
			lanes = ['entry','cpu4',*suite.LANES[2:],'rnx','one']
			labels.update(rnx='rnx, repeated scans, cache reuse',one='rnx, nested on CPU 4')
		box(38,y,1114,96+len(lanes)*32,PANEL,10)
		label(56,y+32,name,15,INK,True)
		for i,op in enumerate(ops):
			x = left+2*i*step
			label(x+step,y+24,TITLE[op],13,INK,True,False,'center')
			for j,n in enumerate(suite.old.SIZES):
				title = f'{n//1000000}M'
				if ops==suite.COUNT:
					title += '  ·  50% hits' if j==0 else '  ·  100% hits'
				label(x+step*(j+0.5),y+53,title,10,MUTED,False,False,'center')
		box(55,y+71,1080,1,GRID)
		box(left+2*step,y+14,1,69+len(lanes)*32,GRID)
		for row,lane in enumerate(lanes):
			yy = y+92+row*32
			if ops==suite.COUNT and row==7:
				box(55,yy-16,1080,1,GRID)
			primary = lane==('entry' if ops==suite.COUNT else 'rnx')
			title = labels[lane]
			if ops==suite.COUNT:
				title = dict(entry='rnx, once per scan',cpu4='rnx, scan on CPU 4',rnx='rnx, cache reuse',one='rnx, nest on CPU 4').get(lane,title)
			label(56,yy,title,11.5,ACCENT if primary else INK,primary)
			for col,(op,n) in enumerate((op,n) for op in ops for n in suite.old.SIZES):
				x = left+step*col+14
				values = [data[labels[k],op,n] for k in lanes]
				v = values[row]
				winner = (row<7 and v==min(values[:7])) if ops==suite.COUNT else v==min(values)
				box(x,yy-5,122,10,GRID,2)
				box(x,yy-5,max(2,122*v/max(values)),10,ACCENT if primary else NEUTRAL,2)
				label(x+190,yy,f'{v:.3f}',11.5,BEST if winner else INK,winner or primary,True,'right')
		y += 114+len(lanes)*32
	label(38,y+8,'Seven rounds per cell. Each column has its own scale. One-CPU rows use CPU 4. Native rnx uses up to eight threads.',11,MUTED)
	label(38,y+34,'The last two rows show repeated scans. Only the parallel nest reuses 32,768-row slices. Java uses parallel streams.',11,MUTED)
	fig.savefig(out,facecolor=SURFACE)

if __name__=='__main__':
	draw(Path(sys.argv[1]),Path(sys.argv[2]))
