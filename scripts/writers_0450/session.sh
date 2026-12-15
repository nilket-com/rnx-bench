#!/bin/bash
# Invoke from the remote scratch root under the exclusive bench lock and a 2690s timeout.
set -euo pipefail
dir=$(dirname "$(realpath "$0")")
phase=$1
part=$2
manifest=$3
(
	cd "$dir"
	echo "$manifest  SHA256SUMS" | sha256sum -c -
	sha256sum --quiet -c SHA256SUMS
)
mkdir "$phase-$part-controls"
python3 -B "$dir/guard.py" >"$phase-$part-controls/guard.log" 2>&1
python3 -B "$dir/plants.py" >"$phase-$part-controls/plants.log" 2>&1
if [[ "$part" = witness ]]; then
	shift 3
	exec python3 -B "$dir/witness.py" "$phase" "$manifest" "$@"
fi
exec bash "$dir/launch.sh" "$@"
