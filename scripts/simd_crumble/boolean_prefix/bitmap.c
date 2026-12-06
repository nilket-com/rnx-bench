#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

__attribute__((noinline,noclone))
static uint64_t one_bit(const uint8_t *m, size_t n) {
	uint64_t total = 0;
	for (size_t j = 0; j < n; j++) total += (m[j >> 3] >> (j & 7)) & 1;
	return total;
}

__attribute__((noinline,noclone))
static uint64_t bytes_swar(const uint8_t *m, size_t n) {
	uint64_t total = 0;
	for (size_t j = 0; j < n / 8; j++) {
		uint32_t v = m[j];
		v = v - ((v >> 1) & 0x55);
		v = (v & 0x33) + ((v >> 2) & 0x33);
		total += (v + (v >> 4)) & 0xf;
	}
	for (size_t j = n & ~(size_t)7; j < n; j++) total += (m[j >> 3] >> (j & 7)) & 1;
	return total;
}

int main(int argc, char **argv) {
	if (argc != 4) return 1;
	size_t n = strtoull(argv[2], NULL, 10);
	uint64_t passes = strtoull(argv[3], NULL, 10);
	uint8_t *m = calloc((n + 7) / 8, 1);
	if (!m) return 2;
	for (size_t j = 0; j < n; j++) {
		int found = j * 37 % 64 > 32;
		m[j >> 3] |= found << (j & 7);
	}
	uint64_t (*volatile run)(const uint8_t *, size_t) = strcmp(argv[1], "bit") ? bytes_swar : one_bit;
	uint64_t total = 0;
	for (uint64_t i = 0; i < passes; i++) total += run(m, n);
	printf("%llu\n", (unsigned long long)total);
	free(m);
}
