#!/bin/bash
# Acquire the entire phase once, with a separate hard budget for each part.
set -euo pipefail
dir=$(dirname "$(realpath "$0")")
exec 8>/tmp/rnx-vs-scala-bench.lock
flock -n 8
test "$(hostname)" = optiplex
cat /proc/loadavg
awk '$1>0.50{exit 1}' /proc/loadavg
if pgrep -x "rnx|rnx-left|rnx-rght|cargo|rustc|duckdb|valgrind|perf|witness";then exit 1;fi
phase=$1
shift
case "$phase" in
	aa) test "$#" = 1 ;;
	prototype|candidate)
		test "$#" = 6
		timeout -k 5s 2690s bash "$dir/session.sh" "$phase" witness "$@"
		set -- "$1" "$2" "$3" "$4"
		;;
	*) exit 2 ;;
esac
for part in writers horner;do
	timeout -k 5s 2690s bash "$dir/session.sh" "$phase" "$part" "$@"
done
if [[ "$phase" != aa ]];then
	timeout -k 5s 2690s bash "$dir/session.sh" "$phase" samples "$@"
fi
