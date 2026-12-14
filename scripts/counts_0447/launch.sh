#!/bin/bash
set -euo pipefail
export HOME="$PWD" TMPDIR="$PWD" XDG_CACHE_HOME="$PWD/cache"
exec 8>count.lock
flock -n 8
exec /usr/bin/python3 -B "$(dirname "$(realpath "$0")")/paired.py" "$@"
