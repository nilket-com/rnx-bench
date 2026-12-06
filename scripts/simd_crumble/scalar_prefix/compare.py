"""Measure the signed ADR 0410 scalar-prefix AXPY comparison."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "freeze"))
import paired


if __name__ == "__main__":
	paired.PLAN = "1bd158f755f4afcba66accdac7ea73f3cf242d1c"
	paired.LIMIT = 0.80
	paired.main()
