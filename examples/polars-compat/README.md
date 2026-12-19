# Polars column-kernel compatibility demo

Reproducible demonstration of `rnx-polars` prepared column kernels
(`polars::column_kernel`) at published `rnx` commit `1f0b911f` (Polars `0.55.2`).

## Reproduce

With `rnx` checked out at `1f0b911f` and `rnx-bench` checked out at this commit:

```sh
cargo build --release --locked \
  --manifest-path /path/to/rnx/adapters/polars/Cargo.toml \
  --bin rnx-polars

/path/to/rnx/adapters/polars/target/release/rnx-polars \
  run examples/polars-compat/demo.rn
```

The script generates its 8-row DataFrame in memory, requires no external data
files, and exits non-zero if any assertion fails.

## What `demo.rn` checks

1. Builds one 8-row Polars `DataFrame` covering all nine supported column
   kernel input dtypes (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `i64`, `f64`,
   `bool`), including:
   - nulls across every dtype;
   - signed and unsigned endpoints (`-128`/`127`, `-32768`/`32767`,
     `-2147483648`/`2147483647`, `0`/`255`, `0`/`65535`, `0`/`4294967295`) to
     show sign- versus zero-extension into checked `i64`;
   - non-zero Arrow slice offsets on `u16` (offset 2), `f64` (offset 1) and
     `bool` (offset 3, both values and validity bitmaps);
   - multi-chunk columns on `i32` (3 chunks) and `i64` (2 chunks).
2. Prepares Rune column kernels with `polars::column_kernel(...)` and maps them
   over the `DataFrame` columns:
   - `(i8, u8) -> i64`: `a * 10 + b`, checked against its `(i64, i64)` twin;
   - `(i16, sliced u16) -> i64`: `hi - lo`, checked against its `(i64, i64)` twin;
   - `(multi-chunk i32, u32) -> i64`: `a + b`, checked against both its
     `(i64, i64)` twin and Polars lazy `col("c_i32").cast(Int64) + col("c_u32").cast(Int64)`,
     asserting `c_i32.n_chunks() == 3` afterwards;
   - `(sliced f64, multi-chunk i32) -> bool`: `(d >= 0.05) & (d <= 0.07) & (q < 24)`,
     checked against both its `(f64, i64)` twin and the Polars lazy expression;
   - `(multi-chunk i64) -> i64`: `x + 100`, checked against Polars `col("c_i64") + lit(100)`,
     asserting `c_i64.n_chunks() == 2` afterwards;
   - `(sliced f64) -> f64`: `x + 1.5`, checked against Polars `col("c_f64") + lit(1.5)`;
   - `(sliced bool) -> bool`: `!x`, checked against Polars `col("c_bool").not_()`.
3. Prints `explain()` and `last_path()` for each kernel so the executed path is
   directly visible: `path=avx2` on every integer kernel, narrow or wide, and
   on the `f64` kernel; `path=scalar-primitives` on the Q6 predicate, the same
   driver its `(f64, i64)` twin takes, and on the `bool` kernel.
4. Demonstrates the execution-engine boundary on a branched function
   (`if x < 0 { -x } else { x }`):
   - wide `(i64) -> i64` prepares with `scalar=stock-vm; primitives=none; refusal=Some(Unsupported)`
     and executes via `path=scalar-fallback`;
   - narrow `(i32) -> i64` fails at preparation with `Err(column: Refused(Unsupported))`
     and never reaches the stock VM.

All comparisons use `Series::equals_missing`. Under the column kernel null
policy (`null-in=null-out`), any null input yields null without evaluating the
function; Kleene three-valued logic for nullable `bool` is not implemented.

## Published evidence and current limits

All performance and zero-copy statements below come strictly from published
`rnx` records; this demo does not benchmark against Polars.

- **Narrow integer compatibility and zero-copy reading (ADR 0466, published
  `ee932846`)**:
  - `i8`, `i16`, `i32`, `u8`, `u16` and `u32` inputs are borrowed in place from
    Polars Arrow buffers without casting or rechunking and widened exactly to
    checked `i64` (map `cee55a72`, frozen answers `rows.bin` `0143d9a0`,
    observer `observe.jsonl` `56561f6b`, scaling `count.jsonl` `2676ed9a`,
    `FINAL-v1` `1642907a`, 115/115 checks passed).
  - At `ee932846`, preparation disabled the specialized and AVX2 drivers
    whenever any input was narrow, so every narrow kernel ran the scalar
    generic path, 6.54 to 27.34x slower than its `i64` twin on optiplex CPU 4
    (`points.tsv` `bbce623e`, `samples.tsv` `e65421dc`).
- **Narrow inputs on the `i64` drivers (ADR 0468, published `1f0b911f`)**:
  - Each driver reads a narrow input through a 1,024-row block widened onto
    the stack, with no heap copy, so a narrow kernel takes the driver of its
    `i64` twin. Every answer ADR 0466 froze is unchanged, and the observer
    found every narrow read at its owner's address and stride (map
    `d7216490`, `observe.jsonl` `3f6c4286`, `FINAL-v1` `832469c9`, 115/115
    checks passed).
  - On optiplex CPU 4, every timed narrow point ran at 0.777 to 1.369 times
    its `i64` twin's time. Whole-column checked scans ran faster than their
    twins, and scans of 16,384 or 65,536 rows per call ran 1.01 to 1.37 times
    (`points.tsv` `916ce49f`, `samples.tsv` `f20e93d5`).

![rnx kernels on Polars: nine column types, and narrow integers at I64 speed](../../results/optiplex-polars-compat-2026-12-18-1f0b911f.png)

The graphic is drawn by `graphic.py` from the `plans/impl` records of ADR 0466
and ADR 0468 and from this demo's output at `1f0b911f`.

- **Published `i64` and `f64` morsel throughput (ADR 0465, published
  `a0dacecb`)**:
  - Single-core measurements on optiplex CPU 4 over 1,048,593 rows with zero
    throttle counts (`points.tsv` `13fd6526`, `samples.tsv` `351f10e5`, map
    `141324d2`, `FINAL-v1` `d3f8142d`):
    - Q1 pricing (`f64`): whole median `1.628` ns/row single-chunk (`1.743`
      split); 16,384-row morsels ran at `0.872x` (`0.868x` split) and cut
      single-chunk peak live bytes above resident owners and plan from
      `8,405,344` to `147,672` bytes.
    - Q6 product (`f64`): whole `0.358` ns/row single-chunk (`0.584` split);
      16,384-row morsels `0.672x` (`0.597x` split).
    - Q6 predicate (`f64`, `i64` -> `bool`): whole `0.526` ns/row single-chunk
      (`0.605` split); morsels did not help it: 16,384-row morsels `1.033x`,
      above the A/A band (`1.049x` split, inside), and 65,536-row morsels
      `1.013x` (`1.017x` split), both inside.
    - Checked `i64`: whole `0.552` ns/row single-chunk (`0.768` split);
      16,384-row morsels `0.702x` (`0.571x` split).
    - `f64` add: whole `0.503` ns/row single-chunk (`0.759` split); 16,384-row
      morsels `0.800x` (`0.651x` split).
    - Masked `f64` add: whole `0.489` ns/row single-chunk (`0.624` split);
      16,384-row morsels `0.792x` (`0.706x` split).
  - No speed comparison against Polars is claimed here.
- **Legacy VM boundary**: this is not a "zero legacy VM" build. The enclosing
  `rnx-polars` script runs on the stock VM because handles and `Series` are
  opaque host objects, and `i64`/`f64`/`bool` column signatures that the
  execution engine refuses still fall back to the stock VM (`adapters/polars/README.md`,
  lines 23–34), as case 8a shows.
- **Not claimed or out of scope at `1f0b911f`**: narrow outputs, `f32`, `u64`,
  per-operation narrow arithmetic, Kleene logic for nullable `bool`,
  untrusted-code security claims, compilation-latency claims, and Cranelift
  code generation for column plans.
