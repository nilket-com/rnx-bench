/* OPS is a generated header of five explicit scalar expressions.
 * Each worker accumulates independent lanes in source order. */
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ops.h"

static inline void observe(double *p) {
	__asm__ volatile("" : : "r"(p) : "memory");
}

#define DEFINE(NAME) \
__attribute__((noinline)) static double NAME(long n, double *restrict x, \
		double *restrict y, double *restrict z, int *active) { \
	double result = 0.; \
	_Pragma("omp parallel reduction(+:result)") \
	{ \
		if (omp_get_thread_num() == 0) *active = omp_get_num_threads(); \
		if (z) { \
			_Pragma("omp for simd schedule(static)") \
			for (long i=0; i<n; i++) z[i] = OP_##NAME(x[i], y[i]); \
		} else { \
			double lanes[8] = {0}; \
			_Pragma("omp for schedule(static)") \
			for (long i=0; i<n-n%8; i+=8) { \
				_Pragma("omp simd") \
				for (int j=0; j<8; j++) lanes[j] += OP_##NAME(x[i+j], y[i+j]); \
			} \
			for (int j=0; j<8; j++) result += lanes[j]; \
		} \
	} \
	if (!z) for (long i=n-n%8; i<n; i++) result += OP_##NAME(x[i], y[i]); \
	return result; \
}
#define EACH(F) F(dot) F(compound) F(four) F(horner) F(limits)
EACH(DEFINE)

int main(int argc, char **argv) {
	if (argc != 6) return 2;
	long n = atol(argv[3]), passes = atol(argv[4]);
	int full = !strcmp(argv[5], "full"), collect = !strcmp(argv[2], "collect"), active = 0;
	double (*method)(long, double*, double*, double*, int*) = NULL;
#define PICK(NAME) if (!strcmp(argv[1], #NAME)) method = NAME;
	EACH(PICK)
	if (!method || n <= 0 || passes <= 0) return 3;
	double *x = malloc(n*sizeof(double)), *y = malloc(n*sizeof(double));
	if (!x || !y || (full && !collect)) return 4;
	for (long i=0; i<n; i++) {
		x[i] = (i*37%8)*0.5-2.;
		y[i] = (i*11%32)*0.5-8.;
	}
	double total = 0.;
	for (long p=0; p<passes; p++) {
		double *z = collect ? malloc(n*sizeof(double)) : NULL;
		if (collect && !z) return 4;
		observe(x); observe(y);
		double s = method(n,x,y,z,&active);
		observe(z);
		total += collect ? z[p%n] : s;
		if (full) for (long i=0; i<n; i++) printf("%.17g\n",z[i]);
		free(z);
	}
	fprintf(stderr,"pool %d\n",active);
	if (!full) printf("%.17g\n",total);
	free(x); free(y);
	return 0;
}
