/* SIMD crumble pipeline: STRATEGY THRESHOLD LENGTH PASSES.
 *
 * One workload, filter -> expression -> sum: over the rows with s < THRESHOLD,
 * count them and sum e = x*y + 0.5*x - y. The expression is applied only to
 * selected rows. Strategies:
 *   element    one row at a time through separate primitive calls;
 *   crumbN     selection vector and three intermediates per crumb of N rows;
 *   column     the same primitives over the whole column (one crumb of LENGTH);
 *   fused      one loop with no intermediates.
 * Every strategy uses the same primitives' arithmetic, so the inputs, exact in
 * binary64, give the same count and total. Prints "COUNT TOTAL SCRATCH_BYTES". */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NOINLINE __attribute__((noinline))

static void observe(const void *p) { __asm__ volatile("" : : "r"(p) : "memory"); }

static uint64_t mix(int64_t i) {
	uint64_t h1 = (uint64_t)(i * 1597334677LL) % 2147483648ULL;
	uint64_t h2 = ((h1 ^ (h1 >> 13)) * 1103515245ULL) % 2147483648ULL;
	return h2 ^ (h2 >> 16);
}

/* Row-at-a-time primitives. */
static NOINLINE int sel1(int64_t s, int64_t t) { return s < t; }
static NOINLINE double mul1(double a, double b) { return a * b; }
static NOINLINE double addhalf1(double a, double x) { return a + 0.5 * x; }
static NOINLINE double sub1(double b, double y) { return b - y; }

/* Crumb primitives over a selection vector. */
static NOINLINE int64_t sel_lt(const int64_t *s, int64_t t, int64_t len, int32_t *idx) {
	int64_t k = 0;
	for (int64_t j = 0; j < len; j++) {
		idx[k] = (int32_t)j;
		k += s[j] < t;
	}
	return k;
}
static NOINLINE void mul_sel(const double *x, const double *y, const int32_t *idx, int64_t k, double *a) {
	for (int64_t m = 0; m < k; m++) a[m] = x[idx[m]] * y[idx[m]];
}
static NOINLINE void addhalf_sel(const double *a, const double *x, const int32_t *idx, int64_t k, double *b) {
	for (int64_t m = 0; m < k; m++) b[m] = a[m] + 0.5 * x[idx[m]];
}
static NOINLINE void sub_sel(const double *b, const double *y, const int32_t *idx, int64_t k, double *e) {
	for (int64_t m = 0; m < k; m++) e[m] = b[m] - y[idx[m]];
}
static NOINLINE double sum(const double *e, int64_t k) {
	double s = 0.0;
	for (int64_t m = 0; m < k; m++) s += e[m];
	return s;
}

int main(int argc, char **argv) {
	if (argc != 5) {
		fprintf(stderr, "usage: pipeline STRATEGY THRESHOLD LENGTH PASSES\n");
		return 2;
	}
	const char *strategy = argv[1];
	int64_t t = atoll(argv[2]), n = atoll(argv[3]), passes = atoll(argv[4]);
	double *x = malloc(n * sizeof *x), *y = malloc(n * sizeof *y);
	int64_t *s = malloc(n * sizeof *s);
	for (int64_t i = 0; i < n; i++) {
		uint64_t h = mix(i);
		x[i] = (double)(h % 64) * 0.25 - 8.0;
		y[i] = (double)((h >> 6) % 32) * 0.5 - 8.0;
		s[i] = (int64_t)((h >> 11) % 100);
	}
	int64_t crumb = 0;
	if (!strcmp(strategy, "column"))
		crumb = n;
	else if (!strncmp(strategy, "crumb", 5))
		crumb = atoll(strategy + 5);
	else if (strcmp(strategy, "element") && strcmp(strategy, "fused")) {
		fprintf(stderr, "unknown strategy %s\n", strategy);
		return 2;
	}
	int32_t *idx = NULL;
	double *a = NULL, *b = NULL, *e = NULL;
	if (crumb > 0) {
		idx = malloc(crumb * sizeof *idx);
		a = malloc(crumb * sizeof *a);
		b = malloc(crumb * sizeof *b);
		e = malloc(crumb * sizeof *e);
	}
	int64_t count = 0;
	double total = 0.0;
	for (int64_t p = 0; p < passes; p++) {
		observe(x);
		observe(y);
		observe(s);
		if (crumb > 0) {
			for (int64_t base = 0; base < n; base += crumb) {
				int64_t len = n - base < crumb ? n - base : crumb;
				int64_t k = sel_lt(s + base, t, len, idx);
				mul_sel(x + base, y + base, idx, k, a);
				addhalf_sel(a, x + base, idx, k, b);
				sub_sel(b, y + base, idx, k, e);
				observe(e);
				total += sum(e, k);
				count += k;
			}
		} else if (!strcmp(strategy, "element")) {
			for (int64_t j = 0; j < n; j++) {
				if (sel1(s[j], t)) {
					total += sub1(addhalf1(mul1(x[j], y[j]), x[j]), y[j]);
					count++;
				}
			}
		} else {
			for (int64_t j = 0; j < n; j++) {
				if (s[j] < t) {
					total += x[j] * y[j] + 0.5 * x[j] - y[j];
					count++;
				}
			}
		}
	}
	printf("%lld %.17g %lld\n", (long long)count, total, (long long)(crumb * (int64_t)(sizeof *idx + 3 * sizeof *a)));
	return 0;
}
