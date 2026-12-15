"""Generate a self-contained CLI session. Only the repeated statements use .timer."""
from decimal import Decimal
import re

from fixtures import CAP, expression, inputs, paired, require, writes

ARCHIVE_SHA = "b676268be4d39e4e41a904442c9796c9914e645cc085c7505f048f2c992b5eca"
CLI_SHA = "47d96c334a04beb3b6b9d6571eb49b97af9f6ab2d4f96d4d8eb9a3f406962117"
TIMER = re.compile(r"Run Time \(s\): real ([0-9]+\.[0-9]+) user [0-9.]+ sys [0-9.]+")
ARGS = ["./duckdb", "-init", "/dev/null", "-batch", "-bail", "-csv", "-noheader", ":memory:"]


def storage(table):
	return (f"SELECT 'storage', '{table}', column_name, segment_type, compression, count(*), sum(count) "
			f"FROM pragma_storage_info('{table}') GROUP BY ALL ORDER BY column_name, segment_type;")


def query(op, term, n, threads, passes, phase):
	mod, scale, sub = inputs(term == "kernel")
	cols = [f"((i*37%{mod})::DOUBLE*{scale}-{sub}) AS a"]
	if paired(op):
		cols.append("((i*11%32)::DOUBLE*0.5-8.0) AS b")
	full = phase == "full"
	writer = writes(op, term)
	if op == "cumsum" or full:
		cols.append("i")
	lines = [
		"SET enable_progress_bar=false;", f"SET threads={threads};",
		"SET force_compression='uncompressed';",
		"SELECT 'settings', current_setting('threads'), current_setting('force_compression');",
		f"CREATE TABLE inputs AS SELECT {', '.join(cols)} FROM range({n}) AS t(i);",
		storage("inputs"),
	]
	value = expression(op)
	if op == "limits":
		for name, v in CAP.items():
			value = value.replace(name, str(v))
	if op == "cumsum":
		value = "sum(a) OVER (ORDER BY i)"
	if writer:
		index = "i, " if full else ""
		# Name the output in the schema so EXPLAIN shows the expression.
		stmt = f"CREATE OR REPLACE TABLE dest({index}v) AS SELECT {index}{value} FROM inputs;"
	else:
		stmt = f"SELECT sum({value}) FROM inputs" + (" WHERE a>0" if op == "filtered" else "") + ";"
	if phase == "explain":
		return "\n".join(lines + ["EXPLAIN " + stmt, ""])
	for _ in range(passes):
		lines += [".timer on", stmt, ".timer off"] if phase in ("size", "measure") else [stmt]
		if writer:
			lines += [storage("dest"), "SELECT v FROM dest ORDER BY i;" if full else "SELECT count(*),sum(v) FROM dest;"]
	return "\n".join(lines) + "\n"


def parse(text, op, term, n, threads, passes, phase):
	lines = text.splitlines()
	require(lines and lines[0] == f"settings,{threads},uncompressed", lines[:1])
	stores, times, values = [], [], []
	for line in lines[1:]:
		if match := TIMER.fullmatch(line):
			times.append(int(Decimal(match[1])*10**9))
		elif line.startswith("storage,"):
			_, table, col, kind, encoding, segments, rows = line.split(",")
			require(encoding == "Uncompressed" and int(rows) == n and int(segments) > 0, line)
			stores.append((table, col, kind))
		else:
			values.extend(map(float, line.split(",")))
	cols = ["a"] + (["b"] if paired(op) else [])
	if op == "cumsum" or phase == "full":
		cols.append("i")
	def layout(table, names):
		return [(table, c, t) for c in names for t in ("VALIDITY", "BIGINT" if c == "i" else "DOUBLE")]
	want = layout("inputs", cols)
	if writes(op, term):
		want += layout("dest", ["i", "v"] if phase == "full" else ["v"])*passes
	require(sorted(stores) == sorted(want), (stores, want))
	require(len(times) == (passes if phase in ("measure", "size") else 0), times)
	return values, times
