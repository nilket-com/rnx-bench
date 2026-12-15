#!/bin/bash
# Run on nano after publication, in a fresh directory.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
src=$(realpath "$1")
rev=$2
out=$PWD
test "$rev" = "$(git -C "$src" rev-parse HEAD)"
test -z "$(git -C "$src" status --porcelain)"
test ! -e observer
test ! -e rnx
test ! -e witness
build() {
	systemd-run --user --wait --pipe --collect --working-directory="$1" \
		/usr/bin/env PATH=/home/me/.cargo/bin:/usr/bin:/bin CARGO_TARGET_DIR="$out/target" \
		/home/me/.cargo/bin/cargo +1.100.1 build --locked --offline --release --bin rnx
	install -m755 target/release/rnx "$2"
}
build "$src" rnx
./rnx version | tee version | grep -F "$rev" | grep -F 'dirty=false'
git -C "$src" worktree add --detach "$out/observer" "$rev"
python3 -B "$here/instrument.py" observer
git -C observer diff --no-color >witness.patch
build "$out/observer" witness
test -z "$(git -C "$src" status --porcelain)"
sha256sum rnx witness witness.patch version >runner.sha256
