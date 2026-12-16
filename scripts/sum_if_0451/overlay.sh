#!/bin/bash
set -eu
args=("$@")
if [[ " $* " == *" --crate-name rune "* ]]; then
 for i in "${!args[@]}"; do
  case "${args[i]}" in
  *rune/crates/rune/src/lib.rs) args[i]="$OVERLAY/rune/crates/rune/src/lib.rs";;
  esac
 done
fi
exec "${args[@]}"
