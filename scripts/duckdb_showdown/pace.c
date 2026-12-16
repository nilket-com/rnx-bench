// Fixed compute check for the host-speed gate. Prints the final state so the loop stays live.
#include <stdint.h>
#include <stdio.h>

int main(void) {
	uint64_t x = 1;
	for (long i = 0; i < 50000000; i++)
		x = x * 6364136223846793005ULL + 1442695040888963407ULL;
	printf("%llu\n", (unsigned long long)x);
	return 0;
}
