/* Vector kernels for the vector shootoff: KERNEL LENGTH PASSES.
 * Inputs are exact in binary64, so every summation order gives the same total. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void observe(const void *p) { __asm__ volatile("" : : "r"(p) : "memory"); }

int main(int argc, char **argv) {
	if (argc != 4 && !(argc == 5 && !strcmp(argv[4], "full"))) {
		fprintf(stderr, "usage: vector KERNEL LENGTH PASSES [full]\n");
		return 2;
	}
	const char *k = argv[1];
	int64_t n = atoll(argv[2]), passes = atoll(argv[3]);
	double *x = malloc(n * sizeof *x), *y = malloc(n * sizeof *y), *z = calloc(n, sizeof *z);
	_Bool *m = malloc(n * sizeof *m);
	for (int64_t i = 0; i < n; i++) {
		x[i] = (double)(i * 37 % 64) * 0.25 - 8.0;
		y[i] = (double)(i * 11 % 32) * 0.5 - 8.0;
		m[i] = x[i] > 0.0;
	}
	double total = 0.0;
	int64_t count = 0;
	for (int64_t p = 0; p < passes; p++) {
		observe(x);
		observe(y);
		observe(z);
		observe(m);
		if (!strcmp(k, "sum")) {
			double s = 0.0;
			for (int64_t j = 0; j < n; j++) s += x[j];
			total += s;
		} else if (!strcmp(k, "dot")) {
			double s = 0.0;
			for (int64_t j = 0; j < n; j++) s += x[j] * y[j];
			total += s;
		} else if (!strcmp(k, "count")) {
			int64_t c = 0;
			for (int64_t j = 0; j < n; j++) c += m[j];
			count += c;
		} else if (!strcmp(k, "filtered")) {
			double s = 0.0;
			for (int64_t j = 0; j < n; j++) s += x[j] > 0.0 ? x[j] : 0.0;
			total += s;
		} else if (!strcmp(k, "axpy")) {
			for (int64_t j = 0; j < n; j++) y[j] = y[j] + 0.5 * x[j];
		} else if (!strcmp(k, "fused")) {
			for (int64_t j = 0; j < n; j++) z[j] = x[j] * y[j] + x[j];
			observe(z);
			total += z[p % n];
		} else if (!strcmp(k, "cumsum")) {
			double acc = 0.0;
			for (int64_t j = 0; j < n; j++) {
				acc += x[j];
				z[j] = acc;
			}
			observe(z);
			total += z[n - 1];
		} else {
			fprintf(stderr, "unknown kernel %s\n", k);
			return 2;
		}
	}
	if (argc == 5) {
		const double *out = !strcmp(k, "axpy") ? y : z;
		for (int64_t j = 0; j < n; j++) printf("%.17g\n", out[j]);
		return 0;
	}
	if (!strcmp(k, "axpy"))
		for (int64_t j = 0; j < n; j++) total += y[j];
	if (!strcmp(k, "count"))
		printf("%lld\n", (long long)count);
	else
		printf("%.17g\n", total);
	return 0;
}
