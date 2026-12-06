# Scalar-prefix AXPY

Replay the ADR 0410 comparison on quiet nano CPU 4 with the power
settings in [the frozen method](freeze/METHOD.md).

```sh
python3 -B compare.py --base BASE_RUNNER --candidate CANDIDATE_RUNNER \
	--revision CANDIDATE_COMMIT --out RECEIPT_DIRECTORY
```

The output directory must be new. The baseline runner is the installed
0409 runner identified in the frozen driver. The command binds the
candidate's version and SHA-256, checks output bits, and scores the
median paired slope ratio at each size against 0.80.

The freeze preserves the input hashes and order of the original AXPY
experiment. The wrapper binds ADR 0410's scalar-prefix plan and cutoff
in the new receipt.
