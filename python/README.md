# rnx (Python interface)

Python bindings to `rnx::column` over the Arrow C Data Interface and the Python
buffer protocol, built with PyO3 and `maturin` as a `cp311-abi3` wheel with
**zero runtime Python dependencies**.

## API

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
    bytes=32 << 20,
    work=1 << 32,
    threads=4,          # optional, default 1
    morsel_rows=16384,  # optional, default 16384 (positive multiple of 64)
)
out = k(pa.array([1, None, 3], type=pa.int16()), pl.Series("b", [10, 20, 30], dtype=pl.Int16))
pa.array(out)       # zero-copy Arrow C Data export (__arrow_c_array__)
pl.Series(out)      # works directly in Polars 2.2.0 (as does pl.from_arrow(out))
k.explain()         # same text rnx-polars prints
k.last_path()       # same wire text rnx-polars prints
k.threads           # configured worker count (4)
k.morsel_rows       # configured morsel size in rows (16384)

a = np.array([1, 2, 3], dtype=np.int16)
a.flags.writeable = False
b = np.frombuffer(b"\x0a\x00\x14\x00\x1e\x00", dtype=np.int16)  # read-only bytes view
pa.array(k(a, b))   # dense 1-D read-only NumPy arrays via buffer protocol
```

## Contract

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
  `k.last_path()` return the exact same text `rnx-polars` prints. Validation
  and conversion errors handled inside `__call__` (argument count, `work`
  conversion, import, alignment/type/length validation, and descriptor budget
  errors) reset `last_path()` rather than retaining a prior success, while
  replay and cancellation observations are preserved. Unexpected keyword
  arguments are rejected by PyO3 before entering `__call__` and leave the
  previous `last_path()` unchanged. On parallel success, `completed=true`,
  `rows`, `valid_rows`, `path`, and `refusal` (taken from the earliest morsel)
  are deterministic. After a parallel failure, `completed=false`, `rows`,
  `path`, and `refusal` (from the earliest failing morsel, or `path=canceled;
  refusal=None` on cancellation) are deterministic, while `valid_rows`,
  `attempts`, and `replays` depend on which morsels ran before workers
  observed the stop signal. Note that in `Mode::Reference`, `last_path()`
  reports `scalar-fallback` (`ScalarFallback`) for core handles too, so
  callers must never infer legacy VM use from `last_path()`.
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
- **Multi-core morsels (`threads` & `morsel_rows`)**: `threads >= 1` eagerly
  prepares `N` independent `rnx::column::Kernel` instances at construction,
  and `morsel_rows` must be a positive multiple of `64` (default `16384`,
  keeping per-morsel `i64`/`f64` buffers at 128 KiB).
  - **Eager-pool byte contract (post-prepare room)**: `rnx`'s `retained_bytes`
    (from `explain()`) includes each prepared `Kernel` shell, and the Python
    binding separately charges the worker table's `Vec<Kernel>` capacity
    (`capacity * size_of::<Kernel>()`). Let
    `overhead(N) = capacity(N) * size_of::<Kernel>() + sum(retained_i)` across
    all `N` workers, so post-prepare room is `room(N, B) = B - overhead(N)`.
    At equal post-prepare room — i.e. `B - B1 = overhead(N) - overhead(1)` —
    any call that fits direct single-core execution preserves its value or its
    language or work error under parallel execution, subject to host
    allocation and OS thread availability; parallel execution may also fit
    some fragmented inputs that direct execution cannot (because per-morsel
    chunk descriptors are bounded by the worst single morsel rather than all
    input chunks at once). If `B` cannot hold `N` prepared plans plus compile
    peak and the worker table, `kernel()` raises `MemoryError` at construction.
  - **Exact work & error parity**: parallel morsel execution activates only
    when `checked_mul(len, row_charge) <= work` (so no morsel can ever
    exhaust work); otherwise the call runs directly on worker 0 (including
    null-heavy inputs whose valid rows fit `work` when `len * row_charge` does
    not). In parallel mode, any non-memory morsel error rebases its row index
    and tightens `stop_after_morsel`, reporting the exact same exception type
    and message as `threads=1` with zero partial output.
  - **Complete byte preflight, admission & memory fallback**: before launching
    threads, every live adapter allocation (retained worker plans, worker
    table, outer/queue/worker metadata, exact worst-case per-morsel chunk
    descriptors, final output capacity, and `active_workers * worker_room`) is
    preflighted with fallible allocations to sum to at most `bytes`. Skewed or
    fragmented streams automatically downshift `active_workers` or fall back
    cleanly to direct single-core execution on worker 0. Because a plan's
    variable-size scratch or replay frame can still exceed one worker's share,
    if the earliest failing morsel fails on memory (`Cause::Memory`, or core
    `Allocation`/`StoreCapacity`), the parallel output is discarded and the
    whole call is rerun directly on worker 0 with the full `work` budget
    (an earlier non-memory morsel error wins directly without rerunning). Once
    direct `Kernel::map` runs, `last_path()` adds the prior parallel `attempts`
    and `replays` plus one replay, and sets `refusal=Some(Memory)` only when
    the direct observation reported no refusal (a direct arithmetic replay
    keeps `Some(Arithmetic)`). Cancellation or a direct descriptor budget
    failure before `Kernel::map` enters returns before that merge. Scoped
    threads are spawned fallibly via `std::thread::Builder::spawn_scoped`,
    canceling and joining cleanly if the OS refuses a thread.
  - **Zero `unsafe` in `morsel.rs` & bit-exact output**: the final output
    buffer (and optional validity bitmap) is fallibly allocated once via
    zeroed POD helpers and split safely on 64-row (8-byte) boundaries with
    `slice::chunks_mut` across `std::thread::scope` workers. Outputs match
    `threads=1` bit-for-bit across all dtypes, nulls, slice offsets, and
    misaligned multi-chunk streams.
  - **Cooperative cancellation**: Python signals are polled before launch,
    bounded during large job setup, inside worker 0's cancellation callback,
    outside the completion mutex while waiting on helper threads, and once
    more before committing `completed=true`. Main-thread contention waits in
    `KernelSlot::acquire` are also interruptible by `SIGINT`.
- **Limits, GIL & cancellation**: `bytes` is a per-call allowance enforced
  with `rnx`'s `default-features = false` (no `count-allocations` global
  allocator). It covers the kernel's shared retained worker pool and
  separately charged worker-table slots plus the active call's live adapter
  metadata, scratch, and output buffers. It is not a global cap across
  simultaneous imports (concurrent callers import their inputs before waiting
  on the kernel slot), and Python interpreter / host OS overhead outside the
  adapter is excluded. `work` sets the default per-call allowance, overridable via
  `k(..., work=...)`. Calls release the GIL while keeping imported owners in
  the GIL-held outer scope, serialize concurrent threads on the same kernel
  without holding the GIL (interruptible on `SIGINT`), and raise
  `RuntimeError` on same-thread reentry without deadlocking.

## Equal-Thread Benchmarks (`optiplex`)

Measured on `optiplex` (`Intel i7-12700K`, `x86_64`, 16 logical CPUs,
unpinned thread-pool configuration) with Python `3.12.13`, `rnx` (`914484a2`,
`morsel_rows=16384`), `numexpr 2.14.2` (`NUMEXPR_MAX_THREADS=16` set before
import), `polars 2.2.0`, `pyarrow 26.0.1`, and `numpy 2.5.5` via
`bench_p2.py` (saved run receipt: `bench_p2_receipt.json`). Medians over 7
runs (`10M` rows) and 5 runs (`100M` rows) after 2 warmups, releasing the
previous iteration's output before `t0`. Polars runs in clean subprocesses
with `POLARS_MAX_THREADS=1` and `16`; `numexpr` runs with
`set_num_threads(1|16)`. The full last timed output array per case was hashed
with SHA-256 and verified **bit-exact** (exact digest match across `rnx` 1
thread, `rnx` 16 threads, `numexpr`, and `polars` for every row below).

| Workload | Rows | Threads | `rnx` (ms) | `numexpr` (ms) | `rnx` vs `numexpr` | `polars` (ms) | `rnx` vs `polars` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `horner8_f64` | 10,000,000 | 1 | 50.31 | 50.28 | 1.00× | 110.33 | 2.19× |
| `horner8_f64` | 10,000,000 | 16 | 7.28 | 9.96 | 1.37× | 110.64 | 15.19× |
| `pricing_f64` | 10,000,000 | 1 | 23.84 | 23.18 | 0.97× | 24.16 | 1.01× |
| `pricing_f64` | 10,000,000 | 16 | 5.83 | 11.31 | 1.94× | 24.02 | 4.12× |
| `linear_i64` | 10,000,000 | 1 | 24.85 | 24.90 | 1.00× | 23.74 | 0.96× |
| `linear_i64` | 10,000,000 | 16 | 5.70 | 11.61 | 2.03× | 23.74 | 4.16× |
| `narrow_i16` | 10,000,000 | 1 | 19.08 | 19.53\* | 1.02× | 27.16 | 1.42× |
| `narrow_i16` | 10,000,000 | 16 | 3.97 | 11.33\* | 2.85× | 27.27 | 6.87× |
| `horner8_f64` | 100,000,000 | 1 | 502.33 | 504.70 | 1.00× | 1251.20 | 2.49× |
| `horner8_f64` | 100,000,000 | 16 | 75.60 | 71.51 | 0.95× | 1372.45 | 18.15× |
| `pricing_f64` | 100,000,000 | 1 | 237.69 | 231.83 | 0.98× | 244.53 | 1.03× |
| `pricing_f64` | 100,000,000 | 16 | 57.10 | 61.88 | 1.08× | 244.90 | 4.29× |
| `linear_i64` | 100,000,000 | 1 | 241.23 | 248.36 | 1.03× | 241.42 | 1.00× |
| `linear_i64` | 100,000,000 | 16 | 56.50 | 62.57 | 1.11× | 240.58 | 4.26× |
| `narrow_i16` | 100,000,000 | 1 | 187.70 | 199.51\* | 1.06× | 281.63 | 1.50× |
| `narrow_i16` | 100,000,000 | 16 | 41.32 | 49.53\* | 1.20× | 320.14 | 7.75× |

Notes on fairness and semantics:
- **`linear_i64` & `narrow_i16`**: `rnx` performs checked `i64` overflow
  detection on every row; `numexpr` and `polars` use wrapping two's-complement
  integer arithmetic.
- **`narrow_i16` (\*)**: `rnx` borrows `int16` buffers in place and widens to
  checked `i64` on load; `polars` casts `Int16 -> Int64` inside `select(expr)`;
  `numexpr` has no native `i16 -> i64` widening expression, so its inputs were
  pre-cast to `int64` outside the timed region (giving `numexpr` a free cast).
- **Polars 1 vs 16 threads**: Polars parallelizes across independent columns
  and query stages rather than splitting a single dense column expression
  across threads, so its single-expression `df.select(expr)` timings are
  roughly flat from 1 to 16 threads.

## Build, test, and benchmark

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python maturin==1.16.0 pytest==9.2.0 pyarrow==26.0.1 polars==2.2.0 numpy==2.5.5 numexpr==2.14.2
.venv/bin/maturin build --release --locked --interpreter .venv/bin/python --out wheels
uv pip install --python .venv/bin/python --force-reinstall --no-deps wheels/*.whl
.venv/bin/pytest -v -W error tests/
.venv/bin/python bench_p2.py
```

Verified on Polars `2.2.0`, PyArrow `26.0.1`, NumPy `2.5.5`, and NumExpr
`2.14.2`: `rnx.Column` exports `__arrow_c_array__` and works directly with
`pa.array(out)`, `pl.Series(out)`, and `pl.from_arrow(out)`.
