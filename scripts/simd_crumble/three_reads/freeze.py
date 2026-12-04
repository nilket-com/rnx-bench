"""Regenerate the frozen ADR 0404 source variants for hash verification."""
from pathlib import Path
import sys

from paired import N, THRESHOLD, WINDOWS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pipeline_run import rune_source

ORIGINAL = "total += x[j] * y[j] + 0.5 * x[j] - y[j];"
HOISTED = ("let a = x[j];\n\t\t\t\tlet b = y[j];\n\t\t\t\t"
           "total += a * b + 0.5 * a - b;")


def main():
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    for k in WINDOWS:
        fused = rune_source("fused", THRESHOLD, N, k)
        if fused.count(ORIGINAL) != 1:
            raise ValueError("Published fused source changed")
        for name, source in (("original", fused), ("hoisted", fused.replace(ORIGINAL, HOISTED)),
                             ("element", rune_source("element", THRESHOLD, N, k))):
            (out / f"{name}-{k}.rn").write_text(source)


if __name__ == "__main__":
    main()
