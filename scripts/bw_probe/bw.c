// Single- and multi-core DRAM bandwidth probe for streaming F64 kernels.
// Kernels: axpy (y += c*x), fused (z = x*y + x), fill (z = c), with normal
// or non-temporal stores. Arrays are 64-byte aligned, so movntpd needs no peel.
#define _GNU_SOURCE
#include <emmintrin.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { AXPY, FUSED, FUSED_NT, FILL, FILL_NT, KERNELS };
static const char *NAME[] = {"axpy", "fused", "fused_nt", "fill", "fill_nt"};
// Bytes per element counting the read-for-ownership of a normal store.
static const int BYTES[] = {24, 32, 24, 16, 8};

typedef struct {
	double *x, *y, *z;
	size_t n;
	int kernel, cpu;
	pthread_barrier_t *start;
	double seconds;
} Job;

static double now(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec * 1e-9;
}

static void run(const Job *j) {
	double *x = j->x, *y = j->y, *z = j->z;
	size_t n = j->n;
	__m128d c = _mm_set1_pd(0.5);
	switch (j->kernel) {
	case AXPY:
		for (size_t i = 0; i < n; i += 2)
			_mm_store_pd(y + i, _mm_add_pd(_mm_load_pd(y + i), _mm_mul_pd(c, _mm_load_pd(x + i))));
		break;
	case FUSED:
	case FUSED_NT:
		for (size_t i = 0; i < n; i += 2) {
			__m128d a = _mm_load_pd(x + i);
			__m128d r = _mm_add_pd(_mm_mul_pd(a, _mm_load_pd(y + i)), a);
			if (j->kernel == FUSED) _mm_store_pd(z + i, r);
			else _mm_stream_pd(z + i, r);
		}
		break;
	case FILL:
		for (size_t i = 0; i < n; i += 2) _mm_store_pd(z + i, c);
		break;
	case FILL_NT:
		for (size_t i = 0; i < n; i += 2) _mm_stream_pd(z + i, c);
		break;
	}
	_mm_sfence();
}

static void *worker(void *p) {
	Job *j = p;
	cpu_set_t set;
	CPU_ZERO(&set);
	CPU_SET(j->cpu, &set);
	pthread_setaffinity_np(pthread_self(), sizeof set, &set);
	// First touch on the owning thread.
	for (size_t i = 0; i < j->n; i++) j->x[i] = 1.0 + i % 7, j->y[i] = 2.0, j->z[i] = 0.0;
	run(j);
	double best = 1e9;
	for (int rep = 0; rep < 5; rep++) {
		pthread_barrier_wait(j->start);
		double t = now();
		run(j);
		t = now() - t;
		if (t < best) best = t;
	}
	j->seconds = best;
	return NULL;
}

static double *alloc(size_t n) {
	void *p = aligned_alloc(64, (n * sizeof(double) + 63) / 64 * 64);
	if (!p) { perror("aligned_alloc"); exit(1); }
	return p;
}

int main(int argc, char **argv) {
	if (argc < 4) {
		fprintf(stderr, "usage: bw ELEMENTS KERNEL CPU[,CPU...]\n");
		return 2;
	}
	size_t total = strtoull(argv[1], NULL, 10);
	int kernel = -1;
	for (int k = 0; k < KERNELS; k++) if (!strcmp(argv[2], NAME[k])) kernel = k;
	if (kernel < 0) { fprintf(stderr, "unknown kernel\n"); return 2; }
	int cpus[64], threads = 0;
	for (char *s = strtok(argv[3], ","); s && threads < 64; s = strtok(NULL, ",")) cpus[threads++] = atoi(s);
	pthread_barrier_t start;
	pthread_barrier_init(&start, NULL, threads);
	Job jobs[64];
	pthread_t tid[64];
	size_t per = total / threads / 8 * 8;
	for (int t = 0; t < threads; t++) {
		jobs[t] = (Job){alloc(per), alloc(per), alloc(per), per, kernel, cpus[t], &start, 0};
		pthread_create(&tid[t], NULL, worker, &jobs[t]);
	}
	double worst = 0;
	for (int t = 0; t < threads; t++) {
		pthread_join(tid[t], NULL);
		if (jobs[t].seconds > worst) worst = jobs[t].seconds;
	}
	double n = (double)per * threads;
	printf("%s\t%zu\t%d\t%.3f ns/elem\t%.1f GB/s\n", NAME[kernel], (size_t)n, threads,
		worst * 1e9 / n, n * BYTES[kernel] / worst / 1e9);
	return 0;
}
