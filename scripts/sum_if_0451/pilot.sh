#!/bin/bash
set -euo pipefail
dir=$(dirname "$(realpath "$0")")
awk '$1>0.50{exit 1}' /proc/loadavg
if pgrep -x "rnx|rnx-left|rnx-rght|cargo|rustc|duckdb|valgrind|perf|witness";then exit 1;fi
exec bash "$dir/launch.sh" size
