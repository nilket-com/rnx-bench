"""Reproduce the frozen ADR 0405 Rune sources and literal schedule."""

import argparse
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from run import rune_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for size, passes, full in (
        (1_000_000, 1, False), (1_000_000, 64, False),
        (1_000_000, 256, False), (1_000_000, 3, False),
        (10_000_000, 3, False), (1_000, 3, True),
        (4_099, 3, True), (1_000_000, 3, True),
    ):
        suffix = "-full" if full else ""
        path = args.out / f"cumsum-{size}-{passes}{suffix}.rn"
        with path.open("x") as stream:
            stream.write(rune_source("cumsum", size, passes, full))

    with (args.out / "schedule.tsv").open("x", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("round", "runner", "mode", "passes"))
        for rnd in range(1, 6):
            runners = ("base", "candidate") if rnd % 2 else ("candidate", "base")
            modes = ("on", "off") if rnd % 2 else ("off", "on")
            windows = (64, 256, 1) if rnd % 2 else (256, 64, 1)
            for passes in windows:
                for mode in modes:
                    for runner in runners:
                        writer.writerow((rnd, runner, mode, passes))
                writer.writerow((rnd, "scalar", "-", passes))


if __name__ == "__main__":
    main()
