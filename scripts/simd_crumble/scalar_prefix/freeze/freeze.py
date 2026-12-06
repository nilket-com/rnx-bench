"""Freeze the 0410 AXPY rows from the pinned SIMD crumble generator."""
import argparse
import csv
import runpy
from pathlib import Path

SIZES = (65_536, 1_000_000)
WINDOWS = {65_536: (2_048, 8_192), 1_000_000: (128, 512)}
PARITY = (1, 2, 3, 65_535, 65_536, 1_048_576, 1_048_577)
PARITY_PASSES = 3
ROUNDS = range(1, 6)


def source_name(rows, passes, full=False):
	return f"axpy-{rows}-{passes}{'-full' if full else ''}.rn"


def order():
	for rnd in ROUNDS:
		sizes = SIZES if rnd % 2 else SIZES[::-1]
		runners = ("base", "candidate", "scalar_c", "simd_c")
		if not rnd % 2:
			runners = runners[::-1]
		for rows in sizes:
			counts = WINDOWS[rows] if rnd % 2 else WINDOWS[rows][::-1]
			for passes in counts:
				for runner in runners:
					yield rnd, rows, passes, runner


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("generator", type=Path)
	parser.add_argument("out", type=Path)
	args = parser.parse_args()
	rune_source = runpy.run_path(str(args.generator))["rune_source"]
	samples = [(rows, passes, False) for rows in SIZES for passes in (1, *WINDOWS[rows])]
	samples.extend((rows, PARITY_PASSES, True) for rows in PARITY)
	for rows, passes, full in samples:
		with (args.out / source_name(rows, passes, full)).open("x") as stream:
			stream.write(rune_source("axpy", rows, passes, full))
	with (args.out / "schedule.tsv").open("x", newline="") as stream:
		writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
		writer.writerow(("round", "rows", "passes", "runner"))
		writer.writerows(order())


if __name__ == "__main__":
	main()
