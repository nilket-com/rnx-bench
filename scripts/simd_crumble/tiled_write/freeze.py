"""Freeze the exact Crumble sources and paired timing order for ADR 0408."""

import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from run import rune_source

WRITERS = ("axpy", "fused", "cumsum")
SIZE = 10_000_000
WINDOWS = (8, 32, 1)
ROUNDS = range(1, 6)
PARITY = (1_000, 4_099, 1_048_576, 1_048_577)
CASES = (("base", "on"), ("candidate", "on"), ("base", "off"),
         ("candidate", "off"), ("scalar", "-"))


def source_name(writer, size, passes, full=False):
    return f"{writer}-{size}-{passes}{'-full' if full else ''}.rn"


def order():
    for rnd in ROUNDS:
        writers = WRITERS if rnd % 2 else WRITERS[::-1]
        modes = ("on", "off") if rnd % 2 else ("off", "on")
        runners = ("base", "candidate") if rnd % 2 else ("candidate", "base")
        windows = WINDOWS if rnd % 2 else (WINDOWS[1], WINDOWS[0], WINDOWS[2])
        for writer in writers:
            for passes in windows:
                for mode in modes:
                    for runner in runners:
                        yield rnd, writer, runner, mode, passes
                yield rnd, writer, "scalar", "-", passes


def freeze(out):
    out.mkdir(parents=True, exist_ok=True)
    for writer in WRITERS:
        for size, passes, full in (
            *((SIZE, window, False) for window in WINDOWS),
            *((size, 3, True) for size in PARITY),
        ):
            with (out / source_name(writer, size, passes, full)).open("x") as stream:
                stream.write(rune_source(writer, size, passes, full))
    with (out / "schedule.tsv").open("x", newline="") as stream:
        table = csv.writer(stream, delimiter="\t", lineterminator="\n")
        table.writerow(("round", "writer", "runner", "mode", "passes"))
        table.writerows(order())


if __name__ == "__main__":
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("out", type=Path)
    freeze(command.parse_args().out)
