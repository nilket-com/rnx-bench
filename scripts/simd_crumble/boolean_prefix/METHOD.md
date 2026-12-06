# ADR 0412 packed Boolean byte-prefix feasibility

The input generator and scalar C comparator are from rnx-bench
0a857293. Freeze the sources, scalar answers and literal order with
`python3 -B paired.py --freeze`. The paired entry consumes both JSON
files and checks the manifest. The baseline is the installed 0411
runner ecafebda and its published Results successor is 4a5bbfea.

On quiet nano CPU 4, use the powersave governor, performance EPP and
turbo enabled. One thread per library. Use 32,768 and 131,072 passes at
65,536 rows and 2,048 and 8,192 at 1M. The amended plan lengthens
both windows by 16× after the first run produced nonpositive slopes.
Five interleaved pairs use the
frozen order. Divide the elapsed difference by the additional rows
and score the median of all five candidate/base ratios at each size.
Each scored slope must be positive and every checksum must equal the
independent scalar C answer. The bar at each size is 0.55×.

Scalar C implements the original byte-Boolean input comparison. The
bitmap C comparator reads the packed representation bit by bit and
using byte software population count. The C builds disable
vectorization and floating-point contraction. The bitmap build uses
baseline x86-64. Both C comparisons and a one-pass native-off run
are context. The native-off and native-on runs check identical counts.
