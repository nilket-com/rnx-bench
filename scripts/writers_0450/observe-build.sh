#!/bin/bash
# Run from a fresh scratch directory, with a clean checkout and exact revision.
set -euo pipefail
s=$(realpath "$1")
h=$(realpath "$(dirname "$0")")
test "$(git -C "$s" rev-parse HEAD)" = "$2"
test -z "$(git -C "$s" status --porcelain)"
export OVERLAY="$PWD/overlay"
mkdir "$OVERLAY"
mkdir -p "$OVERLAY/rune/crates"
cp -a "$s/rune/crates/rune" "$OVERLAY/rune/crates/"
for name in probes plans tests tools scripts fixtures; do
	if [[ -d $s/$name ]]; then ln -s "$s/$name" "$OVERLAY/"; fi
done
python3 -B "$h/instrument.py" "$OVERLAY"
diff -ru "$s/rune/crates/rune" "$OVERLAY/rune/crates/rune" >observer.patch || test $? = 1
systemd-run --user --wait --pipe --collect --working-directory="$s" /usr/bin/env PATH=/home/me/.cargo/bin:/usr/bin:/bin OVERLAY="$OVERLAY" CARGO_TARGET_DIR="$PWD/observer-target" RUSTC_WRAPPER="$h/overlay.sh" /home/me/.cargo/bin/cargo +1.100.1 build --release --bin rnx --locked --offline
install -m755 observer-target/release/rnx observer
./observer version | grep -F "$2"
sha256sum observer observer.patch
