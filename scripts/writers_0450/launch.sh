#!/bin/bash
set -euo pipefail
export HOME="$PWD" TMPDIR="$PWD" XDG_CACHE_HOME="$PWD/cache"
dir=$(dirname "$(realpath "$0")")
test "$(hostname)" = optiplex
if [[ $1 == size ]]; then exec /usr/bin/python3 -B "$dir/size.py"; fi
exec /usr/bin/python3 -B "$dir/paired.py" "$@"
