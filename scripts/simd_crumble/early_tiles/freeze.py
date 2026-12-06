"""Freeze the ADR 0411 probes, scalar answers, and paired order."""
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
PRIOR = PARENT / "scalar_prefix/freeze"
FROZEN = HERE / "freeze"
WRITERS = ("axpy", "fused", "cumsum")
SIZES = (65_536, 1_000_000)
PARITY = (65_535, 65_536, 65_537, 1_000_000)
WINDOWS = {1_000: (131_072, 524_288), 8_192: (16_384, 65_536),
           65_536: (2_048, 8_192), 1_000_000: (128, 512)}
ROUNDS = range(1, 6)
CASES = tuple((writer, size) for writer in WRITERS for size in SIZES)
CONTEXT = (("axpy", 1_000), ("axpy", 8_192))
LIMITS = {(writer, size): cap for writer, caps in
          (("axpy", (0.75, 0.75)), ("fused", (1.05, 0.90)), ("cumsum", (1.05, 0.85)))
          for size, cap in zip(SIZES, caps, strict=True)}
RUNNERS = ("base", "candidate", "scalar_c", "simd_c")
sys.path.insert(0, str(PRIOR))
spec = importlib.util.spec_from_file_location("paired_base", PRIOR / "paired.py")
paired_base = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = paired_base
current_freeze = sys.modules.pop("freeze", None)
try:
	spec.loader.exec_module(paired_base)
finally:
	if current_freeze is not None:
		sys.modules["freeze"] = current_freeze
C_FLAGS = paired_base.C_FLAGS
binary_values = paired_base.binary_values
sha = paired_base.sha


def input_path(writer, size, passes, full=False):
	return FROZEN / f"{writer}-{size}-{passes}{'-full' if full else ''}.rn"


def order():
	for group in (CASES, CONTEXT):
		for rnd in ROUNDS:
			for writer, size in group if rnd % 2 else reversed(group):
				counts = WINDOWS[size]
				for passes in counts if rnd % 2 else reversed(counts):
					for runner in RUNNERS if rnd % 2 else reversed(RUNNERS):
						yield rnd, writer, size, passes, runner


def freeze():
	subprocess.run(["sha256sum", "-c", "--status", "SHA256SUMS"], cwd=PRIOR, check=True)
	FROZEN.mkdir()
	generate = runpy.run_path(str(PARENT / "run.py"))["rune_source"]
	data = {"timed": {}, "full": {}, "route": {}}
	with TemporaryDirectory(prefix="rnx-0411-c-") as tmp:
		scalar = Path(tmp) / "scalar"
		subprocess.run(["gcc", *C_FLAGS["scalar_c"], PRIOR / "reference.c", "-o", scalar], check=True)

		def add(writer, size, passes, kind):
			full = kind == "full"
			path = input_path(writer, size, passes, full)
			path.write_text(generate(writer, size, passes, full))
			old = PRIOR / path.name
			if old.is_file():
				assert path.read_bytes() == old.read_bytes(), path
			out = subprocess.check_output([scalar, writer, str(size), str(passes), *(["full"] if full else [])], timeout=180)
			bits = binary_values(out, size if full else 1)
			data[kind][path.name] = hashlib.sha256(bits).hexdigest() if full else bits.hex()

		for writer, size in (*CASES, *CONTEXT):
			for passes in WINDOWS[size]:
				add(writer, size, passes, "timed")
		for writer in WRITERS:
			for size in PARITY:
				add(writer, size, 3, "full")
				if size != 1_000_000:
					add(writer, size, 1, "route")
	(FROZEN / "EXPECTED.json").write_text(json.dumps(data, indent=2) + "\n")
	(FROZEN / "SCHEDULE.json").write_text(json.dumps(list(order()), indent=2) + "\n")
	paths = [PRIOR / "SHA256SUMS", PARENT / "run.py", HERE / "METHOD.md",
	         HERE / "freeze.py", HERE / "paired.py", *sorted(FROZEN.iterdir())]
	(FROZEN / "SHA256SUMS").write_text("".join(f"{sha(path)}  {path.relative_to(PARENT)}\n" for path in paths))


if __name__ == "__main__":
	freeze()
