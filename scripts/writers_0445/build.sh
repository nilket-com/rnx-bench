#!/bin/bash
# Execute on strix with a clean checkout, a full commit and a new destination.
set -euo pipefail
src=$(realpath "$1")
rev=$2
out=$(realpath -m "$3")
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
test -z "$(git -C "$src" status --porcelain)"
test ! -e "$out"
target=/home/me/work/.scratch/0445-writers/v5/base-target
systemd-run --user --wait --pipe --collect --working-directory="$src" /usr/bin/env PATH=/home/me/.cargo/bin:/usr/bin:/bin CARGO_TARGET_DIR="$target" /home/me/.cargo/bin/cargo +1.100.1 build --locked --offline --release --bin rnx
install -m755 "$target/release/rnx" "$out"
"$out" version | tee "$out.version"
grep -F "$rev" "$out.version" | grep -F 'dirty=false'
sha256sum "$out"
