#include <assert.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint64_t bits(double value)
{
	uint64_t result;
	memcpy(&result, &value, sizeof result);
	return result;
}

static double filtered(double sum, const double *values, size_t count)
{
	for (size_t j = 0; j < count; j++) {
		double v = values[j];
		if (v > 0.0)
			sum += v;
	}
	return sum;
}

int main(void)
{
	const double all_skip[] = {-INFINITY, -1.0, -0.0, +0.0, NAN};
	const double mixed[] = {1.0, -INFINITY, NAN, -0.0, 2.0, +0.0};
	const double ordered[] = {0x1p53, 1.0, 1.0};
	const double include_infinity[] = {1.0, NAN, +INFINITY, -INFINITY};
	const double subnormal[] = {0x0.0000000000001p-1022, -0.0, NAN};
	volatile double negative_zero = -0.0;
	volatile double positive_zero = +0.0;

	assert(bits(filtered(negative_zero, all_skip, 5)) == UINT64_C(0x8000000000000000));
	assert(bits(negative_zero + positive_zero) == 0);
	assert(bits(filtered(+0.0, all_skip, 5)) == 0);
	assert(bits(filtered(+0.0, mixed, 6)) == bits(3.0));
	assert(bits(filtered(+0.0, ordered, 3)) == bits(0x1p53));
	assert(bits(filtered(+0.0, include_infinity, 4)) == bits(+INFINITY));
	assert(bits(filtered(+0.0, subnormal, 3)) == 1);
	puts("PASS branch-and-skip reference and signed-zero counterexample");
}
