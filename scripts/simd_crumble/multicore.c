/* OpenMP sum and dot over the SIMD crumble inputs: KERNEL LENGTH PASSES.
 * Threads come from the OpenMP default under the process's CPU mask. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
	if (argc != 4) {
		fprintf(stderr, "usage: multicore KERNEL LENGTH PASSES\n");
		return 2;
	}
	const char *k = argv[1];
	int64_t n = atoll(argv[2]), passes = atoll(argv[3]);
	int dot = !strcmp(k, "dot");
	if (!dot && strcmp(k, "sum")) {
		fprintf(stderr, "kernel must be sum or dot\n");
		return 2;
	}
	double *x = malloc(n * sizeof *x), *y = malloc(n * sizeof *y);
#pragma omp parallel for schedule(static)
	for (int64_t i = 0; i < n; i++) {
		x[i] = (double)(i * 37 % 64) * 0.25 - 8.0;
		y[i] = (double)(i * 11 % 32) * 0.5 - 8.0;
	}
	double total = 0.0;
	for (int64_t p = 0; p < passes; p++) {
		double s = 0.0;
		if (dot) {
#pragma omp parallel for simd schedule(static) reduction(+ : s)
			for (int64_t j = 0; j < n; j++) s += x[j] * y[j];
		} else {
#pragma omp parallel for simd schedule(static) reduction(+ : s)
			for (int64_t j = 0; j < n; j++) s += x[j];
		}
		total += s;
		__asm__ volatile("" : : "r"(x), "r"(y) : "memory");
	}
	printf("%.17g\n", total);
	return 0;
}
