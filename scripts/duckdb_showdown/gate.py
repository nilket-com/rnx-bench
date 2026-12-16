"""Host-speed gate. A fixed compute check on CPU 4 runs before and after each timed pair.

Optiplex has host-wide slow periods lasting tens of seconds in which every lane runs up to six
times slower. A pair starts after the first check within LIMIT of the fastest check so far or
after TRIES checks, whichever comes first. It is retaken once unless the checks before and
after it were both fast. Both attempts stay in the receipts.
"""
from fixtures import require

PACE = ["./pace"]
ITERATIONS = 50_000_000
LIMIT = 1.25
WAIT = 5
TRIES = 24
CALIBRATE = 9
MASK = 2**64 - 1


def lcg(n):
	"""pace.c's state after n steps of x -> 6364136223846793005x + 1442695040888963407 from 1."""
	a, c, x = 6364136223846793005, 1442695040888963407, 1
	while n:
		if n & 1:
			x = (a*x + c) & MASK
		a, c = a*a & MASK, (a*c + c) & MASK
		n >>= 1
	return x


OUT = f"{lcg(ITERATIONS)}\n"


class Gate:
	"""The fastest check so far and the verdict for each new check."""

	def __init__(self, best=None):
		self.best = best
		self.checks = []

	def check(self, row):
		require(row.get("phase") == "pace" and row["cmd"] == PACE and row["cpus"] == [4]
			and row["exit"] == 0 and row["stdout"] == OUT and not row["stderr"], "pace check")
		elapsed = row["elapsed"]
		require(type(elapsed) is int and elapsed > 0, "pace time")
		self.best = elapsed if self.best is None else min(self.best, elapsed)
		fast = elapsed <= LIMIT*self.best
		self.checks.append((row["start_ns"], elapsed, fast))
		return fast


def drive(gate, pace, pairs, take, sleep):
	"""Run each pair between checks. pace() launches and saves one check; take(item, attempt) one sample."""
	for _ in range(CALIBRATE):
		gate.check(pace())
		sleep(1)
	for pair in pairs:
		for attempt in (1, 2):
			for i in range(TRIES):
				before = gate.check(pace())
				if before:
					break
				if i < TRIES-1:
					sleep(WAIT)
			for item in pair:
				take(item, attempt)
			if gate.check(pace()) and before:
				break


def replay(gate, rows, pairs, verify):
	"""Check a saved stream against the rule. Returns, per pair, the kept rows, attempt and guard."""
	it = iter(rows)
	for _ in range(CALIBRATE):
		gate.check(next(it))
	kept = []
	for pair in pairs:
		for attempt in (1, 2):
			before = False
			for _ in range(TRIES):
				before = gate.check(next(it))
				if before:
					break
			taken = []
			for item in pair:
				row = next(it)
				require(row.get("attempt") == attempt, ("attempt", item))
				verify(row, item)
				taken.append(row)
			after = gate.check(next(it))
			if before and after:
				break
		kept.append((taken, attempt, before and after))
	require(next(it, None) is None, "trailing rows")
	return kept
