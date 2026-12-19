# rnx (Python interface, P1)

Python bindings to `rnx::column` over the Arrow C Data Interface and the Python
buffer protocol, built with PyO3 and `maturin` as a `cp311-abi3` wheel with
**zero runtime Python dependencies**.

## API (P1)

```python
import numpy as np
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
k.explain()         # same text rnx-polars prints
k.last_path()       # same wire text rnx-polars prints

a = np.array([1, 2, 3], dtype=np.int16)
a.flags.writeable = False
b = np.frombuffer(b"\x0a\x00\x14\x00\x1e\x00", dtype=np.int16)  # read-only bytes view
pa.array(k(a, b))   # dense 1-D read-only NumPy arrays via buffer protocol
```

## Contract (P1)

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
  on the legacy VM.
- **Observability (`explain()` & `last_path()`)**: `k.explain()` and
  `k.last_path()` return the exact same text `rnx-polars` prints. Failed calls
  (including argument, `work` conversion, import, and validation errors) reset
  `last_path()` rather than retaining a prior success, while replay and
  cancellation observations are preserved. Note that in `Mode::Reference`,
  `last_path()` reports `scalar-fallback` (`ScalarFallback`) for core handles
  too, so callers must never infer legacy VM use from `last_path()`.
- **Arrow borrowing (single- and multi-chunk)**: accepts `__arrow_c_array__`
  (e.g. PyArrow `Array`) and primitive `__arrow_c_stream__` with 0, 1, or
  multiple chunks (e.g. multi-chunk Polars `Series` and PyArrow `ChunkedArray`,
  without rechunking). Record-batch streams stay rejected with `TypeError`.
  Buffers must be aligned, initialized, and immutable; unaligned buffers are
  rejected with `ValueError` rather than copied. Empty arrays and absent
  buffers are handled explicitly. Every imported C Data structure is released
  exactly once (with a live `release` field on entry) on both success and
  error. Output buffers transfer ownership through `ArrowArray::release`
  without copying.
- **NumPy / Python buffer borrowing**: accepts dense 1-D read-only buffers in
  native byte order (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `i64`, `f64`)
  through the CPython Stable ABI (`abi3-py311`) buffer protocol into stable
  heap-pinned `Py_buffer` storage without importing NumPy or copying. Only
  exact `bytes`, read-only `numpy.ndarray` (self-owning with `flags.writeable
  = False`, or `np.frombuffer(bytes, ...)`), and `memoryview` chains ending in
  them are admitted. Rejects:
  - writable buffers (`view.readonly == 0`, including default writable
    `np.ndarray`), read-only views with any writable or unverified owner in
    their `.base`/`.obj` graph, and arbitrary/opaque buffer exporters
    (`ValueError`),
  - non-native byte order such as `>i8` / `>f8` (`ValueError`),
  - non-1-D, strided, reversed, or unaligned buffers (`ValueError`),
  - 1-byte NumPy booleans (`np.bool_`, `TypeError` — `rnx` borrows bit-packed
    Arrow booleans without copying; pass a PyArrow `bool_` array or Polars
    `Boolean` Series instead).
  Caller contract: no mutation by any alias or callback (including re-enabling
  `writeable = True` on a self-owning `ndarray`) for the entire call lifetime,
  including during other input imports, signal handlers, and GIL-free waits.
- **Limits, GIL & cancellation**: `bytes` enforces `rnx`'s per-kernel budget
  (plan, scratch, adapter metadata including multi-chunk descriptors, and
  output including validity) with `rnx`'s `default-features = false` (no
  `count-allocations` global allocator). `work` sets the default per-call
  allowance, overridable via `k(..., work=...)`. Calls release the GIL while
  keeping imported owners in the GIL-held outer scope, serialize concurrent
  threads on the same kernel without holding the GIL, raise `RuntimeError` on
  same-thread reentry without deadlocking, and cancel cleanly on `SIGINT`
  (Ctrl-C) via `Kernel::map`'s cancellation hook.
- **Out of P1 (planned for P2)**: record-batch streams, multi-core morsel
  scheduling, and benchmarks against `numexpr` or Polars.

## Build and test

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python maturin==1.16.0 pytest==9.2.0 pyarrow==26.0.1 polars==2.2.0 numpy==2.5.5
.venv/bin/maturin build --release --interpreter .venv/bin/python --out wheels
uv pip install --python .venv/bin/python --force-reinstall --no-deps wheels/*.whl
.venv/bin/pytest -v tests/
```

Verified on Polars `2.2.0`, PyArrow `26.0.1`, and NumPy `2.5.5`: `rnx.Column`
exports `__arrow_c_array__` and works directly with `pa.array(out)`,
`pl.Series(out)`, and `pl.from_arrow(out)`.
