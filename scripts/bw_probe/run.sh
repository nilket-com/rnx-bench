#!/bin/bash
# Run on an idle host: bash scripts/bw_probe/run.sh. Runs the bandwidth probe at 10M and 100M elements: one P-core (CPU 4),
# then 2, 4 and 8 P-cores, then 8 P-cores plus 16 E-cores.
set -euo pipefail
cd "$(dirname "$0")"
gcc -O2 -Wall -Wextra -pthread -o bw bw.c
for n in 10000000 100000000; do
	for k in axpy fused fused_nt fill fill_nt; do
		for cpus in 4 4,6 0,2,4,6 0,2,4,6,8,10,12,14 0,2,4,6,8,10,12,14,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31; do
			./bw $n $k $cpus
		done
	done
done
