#!/bin/bash
set -euo pipefail
exec 8>/tmp/rnx-vs-scala-bench.lock
flock -n 8
folder=$(dirname "$(realpath "$0")")
systemd-run --user --wait --collect --pipe --working-directory="$PWD" /usr/bin/python3 -B "$folder/paired.py" "$@"
