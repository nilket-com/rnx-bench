# rnx (Python interface, P0)

Python bindings to `rnx::column` over the Arrow C Data Interface, built with
PyO3 and `maturin` as a `cp39-abi3` wheel with **zero runtime Python
dependencies**.

## API (P0)

```python
import polars as pl
import pyarrow as pa
import rnx

k = rnx.kernel(
    "pub fn f(x, y) { x * 2 + y }",
    "f",
    inputs=["i16", "i16"],
    output="i64",
    bytes=16 << 20,
    work=1 << 32,
)
out = k(pa.array([1, None, 3], type=pa.int16()), pl.Series("b", [10, 20, 30], dtype=pl.Int16))
pa.array(out)       # zero-copy Arrow C Data export (__arrow_c_array__)
pl.Series(out)      # works directly in Polars 2.2.0 (as does pl.from_arrow(out))
```

## Contract (P0)

- **Types & arity**: 1 to 3 inputs (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`,
  `i64`, `f64`, `bool`), 1 output (`i64`, `f64`, `bool`). Narrow integers are
  widened in place to checked `i64` (sign-extended for signed types,
  zero-extended for unsigned types).
- **Nulls & overflow**: `null-in = null-out`. Checked `i64` overflow raises
  `OverflowError` with the failing row; poisoned payloads under a null bit do
  not fault.
- **Compile or refuse (no legacy VM fallback)**: `rnx.kernel(...)` calls
  `Kernel::prepare_core` against published `rnx` `914484a2` (ADR 0469),
  mapping structured core-admission refusals (`Refused`, `MissingFunction`,
  `Frontend`) to `ValueError` for both wide and narrow signatures. Until
  `rnx`'s legacy VM retirement removes it, preparation still compiles the
  source once with the stock compiler to validate the entry, and nothing runs
  on the legacy VM. Note that in `Mode::Reference`, `last_path()` reports
  `ScalarFallback` for core handles too, so callers must never infer legacy VM
  use from `last_path()`.
- **Arrow borrowing**: accepts `__arrow_c_array__` (e.g. PyArrow `Array`) and
  single-chunk primitive `__arrow_c_stream__` (e.g. single-chunk Polars
  `Series`). Buffers must be aligned, initialized, and immutable; unaligned
  buffers are rejected with `ValueError` rather than copied. Empty arrays and
  absent buffers are handled explicitly. Every imported C Data structure is
  released exactly once on both success and error. Output buffers transfer
  ownership through `ArrowArray::release` without copying.
- **Limits, GIL & cancellation**: `bytes` enforces `rnx`'s per-kernel budget
  (plan, scratch, adapter metadata, and output including validity) with
  `rnx`'s `default-features = false` (no `count-allocations` global allocator).
  `work` sets the default per-call allowance, overridable via `k(..., work=...)`.
  Calls release the GIL, serialize concurrent threads on the same kernel
  without holding the GIL, raise `RuntimeError` on same-thread reentry without
  deadlocking, and cancel cleanly on `SIGINT` (Ctrl-C) via `Kernel::map`'s
  cancellation hook.
- **Out of P0 (planned for P1/P2)**: multi-chunk streams, direct NumPy buffer
  protocol, `explain()` / `last_path()`, multi-core morsel scheduling, and
  benchmarks against `numexpr` or Polars.

## Build and test

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python maturin==1.16.0 pytest==9.2.0 pyarrow==26.0.1 polars==2.2.0 numpy==2.5.5
.venv/bin/maturin build --release --interpreter .venv/bin/python --out wheels
uv pip install --python .venv/bin/python --force-reinstall --no-deps wheels/*.whl
.venv/bin/pytest -v tests/test_p0.py
```

Verified on Polars `2.2.0` and PyArrow `26.0.1`: `rnx.Column` exports
`__arrow_c_array__` and works directly with `pa.array(out)`, `pl.Series(out)`,
and `pl.from_arrow(out)`.
