# Replay the ADR 0403 paired AXPY run

Run from `scripts/simd_crumble/axpy/paired` with Python 3, GCC, and
the two installed rnx runners. Use a quiet Nano on CPU 4 with
`energy_performance_preference` set to `performance`. Set
`BASE_RNX` and `CANDIDATE_RNX` to absolute paths to the recorded
installed runners and `OUT` to an absolute path to a new output
directory whose parent already exists.

The base installer embeds build revision `d9a8658e` and is bound by
the published `f438b7ef` receipt. The measured candidate embeds
`9061ef49`. The signed candidate `45a0b427` has the same source
tree. A rebuild at another revision has a different build identity
and requires its own receipt.

```sh
(
  set -eu
  : "${BASE_RNX:?Set BASE_RNX to the recorded installed baseline runner}"
  : "${CANDIDATE_RNX:?Set CANDIDATE_RNX to the recorded installed candidate runner}"
  : "${OUT:?Set OUT to a new output directory}"
  checkout=$(git rev-parse --show-toplevel)
  replay_dir=$(mktemp -d)
  trap 'rm -rf -- "$replay_dir"' EXIT
  mkdir "$replay_dir/probe"
  cp -- paired.py "$replay_dir/"
  cp -- METHOD.md schedule.tsv SHA256SUMS UPSTREAM.SHA256SUMS ./*.rn "$replay_dir/probe/"
  probe_0402=f0f6a3bbf19c6999bba1f9e3c56da337b8771507
  crumble_0401=e9d0320feb24c65e13f3032368c0e8555f50dd20
  git -C "$checkout" show "$probe_0402:scripts/simd_crumble/axpy/measure.py" > "$replay_dir/probe/measure.py"
  git -C "$checkout" show "$crumble_0401:scripts/simd_crumble/run.py" > "$replay_dir/probe/crumble_run.py"
  git -C "$checkout" show "$crumble_0401:scripts/simd_crumble/vector.c" > "$replay_dir/probe/vector.c"
  (
    cd "$replay_dir"
    sha256sum -c <<'SHA256'
fa0e3c90d025d176b8f9b7e109985771382308d9031dfe1536ef1cb288aca0a0  paired.py
22a994337f485d510591e8ba680ebda5bea419b5908299e33bfd5f3008b7585e  probe/SHA256SUMS
SHA256
  )
  (cd "$replay_dir/probe" && sha256sum -c UPSTREAM.SHA256SUMS && sha256sum -c SHA256SUMS)
  printf '%s  %s\n' \
    d9b8fbbe2ce834dd2ab25da17c8ff019bedb9a7582490d3bfb5328b412e321dd "$BASE_RNX" \
    9391fb5172ef2cdd021f4882c95b88a0156b27ff92e1cae7e022e51d83182c09 "$CANDIDATE_RNX" |
    sha256sum -c
  python3 -B "$replay_dir/paired.py" \
    --base "$BASE_RNX" \
    --candidate "$CANDIDATE_RNX" \
    --revision 9061ef494df513dcca12bd7ac7b3b25297a1737c \
    --out "$OUT"
)
```

The driver writes the raw samples, binary identities, parity results,
and median paired ratio to `$OUT/RESULT.json`. Its untimed control
generates a 1M-element full-output fixture from the pinned generator
and checks every value in both modes on each runner. The five timed
rounds use the frozen sources and literal schedule.

Keep `METHOD.md` byte-for-byte as published here. It is an input to
the frozen probe manifest. This replay appendix supplies the staging
and launch instructions.
