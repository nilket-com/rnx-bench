/* Build as a scalar oracle, SIMD on one CPU, or OpenMP SIMD. */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

static void observe(void *ptr) { __asm__ volatile("" : : "r"(ptr) : "memory"); }

int main(int argc, char **argv) {
	if (argc != 6) return 2;
	const char *name = argv[1], *pattern = argv[4];
	int64_t n = atoll(argv[2]), passes = atoll(argv[3]);
	if (n <= 0 || passes <= 0) return 2;
	if (!strcmp(name, "scalar") || !strcmp(name, "pair")) {
		int pair = !strcmp(name, "pair"), mix = !strcmp(pattern, "mix");
		int64_t *x = malloc(8*n), *y = pair ? malloc(8*n) : NULL;
		if (!x || (pair && !y)) return 3;
		int64_t value = !strcmp(pattern, "zero") ? 32 : 1;
#pragma omp parallel for schedule(static)
		for (int64_t i=0; i<n; ++i) {
			x[i] = mix ? i*37%64 : value;
			if (pair) y[i] = 32;
		}
		int64_t total = 0;
		for (int64_t p=0; p<passes; ++p) {
			observe(x);
			observe(y);
			int64_t count = 0;
			if (pair) {
#pragma omp parallel for simd schedule(static) reduction(+:count)
				for (int64_t i=0; i<n; ++i) count += x[i] < y[i];
			} else {
#pragma omp parallel for simd schedule(static) reduction(+:count)
				for (int64_t i=0; i<n; ++i) count += x[i] < 32;
			}
			total += count;
		}
		printf("%lld\n", (long long)total);
		return 0;
	}
	int axpy = !strcmp(name, "axpy");
	if (!axpy && strcmp(name, "fused")) return 2;
	double *x = malloc(8*n), *y = malloc(8*n), *z = axpy ? y : calloc(n,8);
	if (!x || !y || !z) return 3;
#pragma omp parallel for schedule(static)
	for (int64_t i=0; i<n; ++i) {
		x[i] = (i*37%64)*0.25 - 8.0;
		y[i] = (i*11%32)*0.5 - 8.0;
	}
	double total = 0;
	for (int64_t p=0; p<passes; ++p) {
		if (axpy) {
#pragma omp parallel for simd schedule(static)
			for (int64_t i=0; i<n; ++i) y[i] += 0.5*x[i];
		} else {
#pragma omp parallel for simd schedule(static)
			for (int64_t i=0; i<n; ++i) z[i] = x[i]*y[i] + x[i];
		}
		observe(z);
		total += z[p%n];
	}
	if (!strcmp(argv[5],"full")) {
		for (int64_t i=0; i<n; ++i) printf("%.17g\n",z[i]);
	} else printf("%.17g\n",total);
}
