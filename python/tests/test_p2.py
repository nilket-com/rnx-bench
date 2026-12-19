import os
import re
import signal
import subprocess
import sys
import threading
import time

import numpy as np
import polars as pl
import pyarrow as pa
import pytest

import rnx


def _parse_row_charge(explain: str) -> int:
	m = re.search(r"row_charge=Some\((\d+)\)", explain)
	assert m is not None, f"missing row_charge in explain: {explain!r}"
	return int(m.group(1))


def _capture_error(fn):
	try:
		fn()
	except BaseException as exc:
		return type(exc), str(exc)
	raise AssertionError("expected call to raise")


def test_threads_and_morsel_rows_validation_and_properties():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 30)
	assert k.threads == 1
	assert k.morsel_rows == 16384

	k4 = rnx.kernel(
		"pub fn f(x) { x + 1 }",
		"f",
		["i64"],
		"i64",
		16 << 20,
		1 << 30,
		threads=4,
		morsel_rows=128,
	)
	assert k4.threads == 4
	assert k4.morsel_rows == 128

	with pytest.raises(ValueError, match="threads"):
		rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 30, threads=0)

	for bad_morsel in (0, 1, 32, 63, 65, 100):
		with pytest.raises(ValueError, match="morsel_rows"):
			rnx.kernel(
				"pub fn f(x) { x + 1 }",
				"f",
				["i64"],
				"i64",
				16 << 20,
				1 << 30,
				threads=2,
				morsel_rows=bad_morsel,
			)


@pytest.mark.parametrize(
	"ty,pa_ty,lo,hi",
	[
		("i8", pa.int8(), -100, 100),
		("i16", pa.int16(), -10000, 10000),
		("i32", pa.int32(), -100000, 100000),
		("u8", pa.uint8(), 0, 200),
		("u16", pa.uint16(), 0, 50000),
		("u32", pa.uint32(), 0, 200000),
		("i64", pa.int64(), -1000000, 1000000),
	],
)
def test_parallel_parity_all_integer_types_with_nulls_and_slices(ty, pa_ty, lo, hi):
	rng = np.random.default_rng(1234)
	n = 1003  # 15 full 64-row morsels + 43-row tail morsel (non-multiple of 8)
	raw = rng.integers(lo, hi, size=n + 7).tolist()
	vals = [None if (i % 13 == 0 or i % 29 == 0) else v for i, v in enumerate(raw)]
	arr = pa.array(vals, type=pa_ty).slice(3, n)

	src = "pub fn f(x) { x * 3 + 7 }"
	k1 = rnx.kernel(src, "f", [ty], "i64", 32 << 20, 1 << 30, threads=1, morsel_rows=64)
	k4 = rnx.kernel(src, "f", [ty], "i64", 32 << 20, 1 << 30, threads=4, morsel_rows=64)
	k8 = rnx.kernel(src, "f", [ty], "i64", 32 << 20, 1 << 30, threads=8, morsel_rows=64)

	out1 = pa.array(k1(arr))
	out4 = pa.array(k4(arr))
	out8 = pa.array(k8(arr))
	assert out4.equals(out1)
	assert out8.equals(out1)
	assert out4.null_count == out1.null_count
	assert out8.null_count == out1.null_count


def test_parallel_parity_f64_ieee_bits_and_bool_outputs():
	n = 1003
	base = np.linspace(-50.0, 50.0, n, dtype=np.float64).copy()
	base[0] = -0.0
	base[1] = 0.0
	base[63] = float("nan")
	base[64] = float("inf")
	base[65] = float("-inf")
	base[127] = -0.0
	base.flags.writeable = False

	# f64 -> f64 (reuses per-worker f64 buffers via map_reusing)
	src_f64 = "pub fn poly(x) { ((x * 0.5 + 1.25) * x - 3.0) * x + 0.125 }"
	k1 = rnx.kernel(src_f64, "poly", ["f64"], "f64", 32 << 20, 1 << 30, threads=1, morsel_rows=64)
	k4 = rnx.kernel(src_f64, "poly", ["f64"], "f64", 32 << 20, 1 << 30, threads=4, morsel_rows=64)
	r1 = pa.array(k1(base)).to_numpy(zero_copy_only=False)
	r4 = pa.array(k4(base)).to_numpy(zero_copy_only=False)
	assert np.array_equal(r1.view(np.uint64), r4.view(np.uint64))

	# f64 -> bool with non-multiple-of-8 tail (n = 1003) and nulls
	f_with_nulls = pa.array(
		[None if i % 17 == 0 else float(i - 500) for i in range(n + 5)],
		type=pa.float64(),
	).slice(5, n)
	src_pred = "pub fn pred(x) { x > 0.0 }"
	kp1 = rnx.kernel(src_pred, "pred", ["f64"], "bool", 32 << 20, 1 << 30, threads=1, morsel_rows=64)
	kp4 = rnx.kernel(src_pred, "pred", ["f64"], "bool", 32 << 20, 1 << 30, threads=4, morsel_rows=64)
	p1 = pa.array(kp1(f_with_nulls))
	p4 = pa.array(kp4(f_with_nulls))
	assert p4.equals(p1)
	assert p4.null_count == p1.null_count

	# bool, bool -> bool with non-byte-aligned slice offsets
	b_a = pa.array(
		[None if i % 11 == 0 else (i % 3 == 0) for i in range(n + 11)],
		type=pa.bool_(),
	).slice(3, n)
	b_b = pa.array(
		[None if i % 19 == 0 else (i % 5 == 0) for i in range(n + 11)],
		type=pa.bool_(),
	).slice(7, n)
	src_bool = "pub fn logic(a, b) { !(a == b) }"
	kb1 = rnx.kernel(
		src_bool, "logic", ["bool", "bool"], "bool", 32 << 20, 1 << 30, threads=1, morsel_rows=64
	)
	kb4 = rnx.kernel(
		src_bool, "logic", ["bool", "bool"], "bool", 32 << 20, 1 << 30, threads=4, morsel_rows=64
	)
	o1 = pa.array(kb1(b_a, b_b))
	o4 = pa.array(kb4(b_a, b_b))
	assert o4.equals(o1)
	assert o4.null_count == o1.null_count


def test_parallel_parity_misaligned_multichunk_and_mixed_validity():
	# Chunk 0 has NO validity bitmap (dense), chunk 1 HAS nulls, chunk 2 is empty,
	# chunk 3 is dense again — crossing morsel boundaries at prime offsets.
	c0 = pa.array(list(range(1, 130)), type=pa.int16())
	c1 = pa.array([None if i % 7 == 0 else i for i in range(200)], type=pa.int16())
	c2 = pa.array([], type=pa.int16())
	c3 = pa.array(list(range(500, 777)), type=pa.int16())
	col_a = pa.chunked_array([c0, c1, c2, c3])

	total = len(col_a)
	assert total == 129 + 200 + 0 + 277

	s1 = pl.Series("b", list(range(total // 3)), dtype=pl.UInt16)
	s2 = pl.Series(
		"b",
		[None if i % 13 == 0 else i for i in range(total - total // 3)],
		dtype=pl.UInt16,
	)
	s1.append(s2)

	c_np = np.arange(total, dtype=np.int32)
	c_np.flags.writeable = False

	src = "pub fn mix(a, b, c) { a * 2 + b * 3 - c }"
	k1 = rnx.kernel(
		src, "mix", ["i16", "u16", "i32"], "i64", 32 << 20, 1 << 30, threads=1, morsel_rows=64
	)
	k4 = rnx.kernel(
		src, "mix", ["i16", "u16", "i32"], "i64", 32 << 20, 1 << 30, threads=4, morsel_rows=64
	)

	out1 = pa.array(k1(col_a, s1, c_np))
	out4 = pa.array(k4(col_a, s1, c_np))
	assert out4.equals(out1)
	assert out4.null_count == out1.null_count

	lp1 = k1.last_path()
	lp4 = k4.last_path()
	assert "completed=true;" in lp4
	assert f"rows={total};" in lp4
	valid_m = re.search(r"valid_rows=(\d+);", lp1)
	assert valid_m is not None
	assert f"valid_rows={valid_m.group(1)};" in lp4


def test_parallel_deterministic_earliest_overflow_and_null_poison():
	n = 1024
	data = list(range(n))
	for idx in (5, 130, 460, 999):
		data[idx] = (1 << 63) - 1
	arr = pa.array(data, type=pa.int64())

	k1 = rnx.kernel(
		"pub fn inc(x) { x + 1 }",
		"inc",
		["i64"],
		"i64",
		32 << 20,
		1 << 30,
		threads=1,
		morsel_rows=64,
	)
	k8 = rnx.kernel(
		"pub fn inc(x) { x + 1 }",
		"inc",
		["i64"],
		"i64",
		32 << 20,
		1 << 30,
		threads=8,
		morsel_rows=64,
	)
	expected_ty, expected_msg = _capture_error(lambda: k1(arr))
	assert expected_ty is OverflowError
	assert "row Some(5)" in expected_msg

	for _ in range(20):
		got_ty, got_msg = _capture_error(lambda: k8(arr))
		assert (got_ty, got_msg) == (expected_ty, expected_msg)
		lp = k8.last_path()
		assert "completed=false;" in lp
		assert "refusal=Some(Arithmetic)" in lp

	# Nulling out the overflowing rows must succeed cleanly across morsels.
	masked = [None if i in (5, 130, 460, 999) else v for i, v in enumerate(data)]
	out = pa.array(k8(pa.array(masked, type=pa.int64())))
	assert out.null_count == 4
	assert out[0].as_py() == 1
	assert out[5].as_py() is None
	assert "completed=true;" in k8.last_path()


def test_work_and_competing_overflow_exact_parity_with_serial():
	# Exact Codex boundary cases:
	# 1. f(x) = x * 2 + 1, 128 valid i64s, T=2, morsel_rows=64, work = 64 * q
	#    Serial fails on fuel at row 64; T=2 MUST match exact exception type and str.
	# 2. Same with i64::MAX at row 65: T=2 MUST report the earlier fuel error at row 64,
	#    never OverflowError at row 65.
	src = "pub fn f(x) { x * 2 + 1 }"
	k1 = rnx.kernel(src, "f", ["i64"], "i64", 32 << 20, 1 << 30, threads=1, morsel_rows=64)
	k2 = rnx.kernel(src, "f", ["i64"], "i64", 32 << 20, 1 << 30, threads=2, morsel_rows=64)
	k4 = rnx.kernel(src, "f", ["i64"], "i64", 32 << 20, 1 << 30, threads=4, morsel_rows=64)
	q = _parse_row_charge(k1.explain())

	arr_clean = pa.array(list(range(128)), type=pa.int64())
	e1 = _capture_error(lambda: k1(arr_clean, work=64 * q))
	assert e1[0] is RuntimeError and "row Some(64)" in e1[1]
	for _ in range(10):
		assert _capture_error(lambda: k2(arr_clean, work=64 * q)) == e1
		assert "completed=false;" in k2.last_path()
		assert "refusal=Some(Fuel)" in k2.last_path()

	# Competing overflow at row 65 while work runs out at row 64: fuel at 64 MUST win.
	competing = [0] * 128
	competing[65] = (1 << 63) - 1
	arr_comp = pa.array(competing, type=pa.int64())
	e1_comp = _capture_error(lambda: k1(arr_comp, work=64 * q))
	assert e1_comp[0] is RuntimeError and "row Some(64)" in e1_comp[1]
	for _ in range(10):
		assert _capture_error(lambda: k2(arr_comp, work=64 * q)) == e1_comp

	# With enough work for all 128 rows (parallel schedule), row 65 OverflowError matches T=1.
	e1_ovf = _capture_error(lambda: k1(arr_comp, work=128 * q))
	assert e1_ovf[0] is OverflowError and "row Some(65)" in e1_ovf[1]
	for _ in range(10):
		assert _capture_error(lambda: k2(arr_comp, work=128 * q)) == e1_ovf

	# Null-heavy boundary: 500 rows, 50 nulls -> 450 valid rows.
	vals = [None if i % 10 == 0 else i for i in range(500)]
	arr_nulls = pa.array(vals, type=pa.int64())
	valid_rows = 450

	# Exact valid_rows * q succeeds on both (direct fallback when total_len * q > work).
	out1 = pa.array(k1(arr_nulls, work=valid_rows * q))
	out4_exact = pa.array(k4(arr_nulls, work=valid_rows * q))
	assert out4_exact.equals(out1)
	assert "completed=true;" in k4.last_path()
	assert f"valid_rows={valid_rows};" in k4.last_path()

	# valid_rows * q - 1 fails with exact same exception type and message as T=1.
	e1_short = _capture_error(lambda: k1(arr_nulls, work=valid_rows * q - 1))
	e4_short = _capture_error(lambda: k4(arr_nulls, work=valid_rows * q - 1))
	assert e4_short == e1_short
	assert "completed=false;" in k4.last_path()
	assert "refusal=Some(Fuel)" in k4.last_path()

	# When total_len * q <= work, parallel schedule executes across all 8 morsels.
	out4_par = pa.array(k4(arr_nulls, work=500 * q))
	assert out4_par.equals(out1)
	assert "attempts=8;" in k4.last_path()


def test_parallel_bytes_limit_skewed_stream_and_eager_pool_contract():
	# 1. Huge thread count relative to bytes fails cleanly at preparation with MemoryError.
	with pytest.raises(MemoryError):
		rnx.kernel(
			"pub fn f(x) { x + 1 }",
			"f",
			["i64"],
			"i64",
			bytes=64 << 10,
			work=1 << 30,
			threads=10_000,
			morsel_rows=64,
		)

	# 2. Budget too small for compile peak raises MemoryError (never ValueError).
	with pytest.raises(MemoryError):
		rnx.kernel(
			"pub fn f(x) { x + 1 }",
			"f",
			["i64"],
			"i64",
			bytes=512 << 10,
			work=1 << 30,
			threads=4,
			morsel_rows=64,
		)

	# 3. Runtime budget exceeded: 1,000,000 i64 rows require 8,000,000 B output; 4 MiB fails.
	k_small = rnx.kernel(
		"pub fn f(x) { x + 1 }",
		"f",
		["i64"],
		"i64",
		bytes=4 << 20,
		work=1 << 30,
		threads=4,
		morsel_rows=64,
	)
	big = pa.array(np.arange(1_000_000, dtype=np.int64))
	with pytest.raises(MemoryError):
		k_small(big)
	assert "completed=false;" in k_small.last_path()

	# 4. Tight-budget direct fallback integration check (exact 1-byte pool room
	#    equality using actual Vec::<Kernel>::capacity() and retained_bytes() is
	#    verified in Rust unit test eager_pool_equal_post_prepare_room_matches_single_core_at_exact_byte).
	k1_tight = rnx.kernel(
		"pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=9 << 20, work=1 << 30, threads=1
	)
	out1_tight = pa.array(k1_tight(big))
	k4_tight = rnx.kernel(
		"pub fn f(x) { x + 1 }",
		"f",
		["i64"],
		"i64",
		bytes=10 << 20,
		work=1 << 30,
		threads=4,
		morsel_rows=16384,
	)
	out4_tight = pa.array(k4_tight(big))
	assert out4_tight.equals(out1_tight)
	assert "completed=true;" in k4_tight.last_path()

	# 5. Skewed stream: first 16,384 rows as 1-row Arrow chunks, remaining 49,152 rows as 1 chunk.
	#    Under a tight budget (6 MiB) that fits direct execution but cannot fit 4 parallel workers'
	#    16K descriptors each, T=4 MUST downshift/fall back cleanly and match T=1 (never spurious MemoryError).
	one_row_chunks = [pa.array([i], type=pa.int64()) for i in range(16_384)]
	tail_chunk = pa.array(np.arange(16_384, 65_536, dtype=np.int64))
	skewed = pa.chunked_array(one_row_chunks + [tail_chunk])
	assert len(skewed) == 65_536

	k1_skew = rnx.kernel(
		"pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=6 << 20, work=1 << 30, threads=1
	)
	out1_skew = pa.array(k1_skew(skewed))

	k4_skew_tight = rnx.kernel(
		"pub fn f(x) { x + 1 }",
		"f",
		["i64"],
		"i64",
		bytes=7 << 20,
		work=1 << 30,
		threads=4,
		morsel_rows=16384,
	)
	out4_skew_tight = pa.array(k4_skew_tight(skewed))
	assert out4_skew_tight.equals(out1_skew)
	assert "completed=true;" in k4_skew_tight.last_path()

	# 6. Wide expression with 24 live intermediates (scratch exceeds 64 KiB heuristic)
	#    matches T=1 cleanly even under a tight per-worker budget.
	lets = " ".join(f"let v{i} = x + {i + 1};" for i in range(24))
	expr = " + ".join(f"(v{i} * v{(i + 1) % 24})" for i in range(24))
	wide_src = f"pub fn wide(x) {{ {lets} {expr} }}"
	wide_arr = pa.array(list(range(256)), type=pa.int64())
	kw1 = rnx.kernel(wide_src, "wide", ["i64"], "i64", bytes=4 << 20, work=1 << 30, threads=1)
	kw4 = rnx.kernel(
		wide_src, "wide", ["i64"], "i64", bytes=4 << 20, work=1 << 30, threads=4, morsel_rows=64
	)
	assert pa.array(kw4(wide_arr)).equals(pa.array(kw1(wide_arr)))
	assert "completed=true;" in kw4.last_path()

	# With generous budget (64 MiB), the same skewed stream runs parallel morsels (attempts=4).
	k4_skew_par = rnx.kernel(
		"pub fn f(x) { x + 1 }",
		"f",
		["i64"],
		"i64",
		bytes=64 << 20,
		work=1 << 30,
		threads=4,
		morsel_rows=16384,
	)
	out4_skew_par = pa.array(k4_skew_par(skewed))
	assert out4_skew_par.equals(out1_skew)
	assert "completed=true;" in k4_skew_par.last_path()
	assert "attempts=4;" in k4_skew_par.last_path()


def test_parallel_mismatched_lengths_and_last_path_unexpected_kwarg():
	k = rnx.kernel(
		"pub fn f(x, y) { x + y }",
		"f",
		["i64", "i64"],
		"i64",
		32 << 20,
		1 << 30,
		threads=4,
		morsel_rows=64,
	)
	a = pa.array(list(range(200)), type=pa.int64())
	b = pa.array(list(range(200)), type=pa.int64())
	pa.array(k(a, b))
	good_lp = k.last_path()
	assert "completed=true;" in good_lp
	assert "rows=200;" in good_lp

	# PyO3 rejects unexpected kwargs before entering __call__, leaving last_path() unchanged.
	with pytest.raises(TypeError):
		k(a, b, bogus=1)
	assert k.last_path() == good_lp

	# Mismatched column lengths are handled inside __call__ and reset last_path().
	short = pa.array(list(range(199)), type=pa.int64())
	with pytest.raises(ValueError, match="lengths"):
		k(a, short)
	assert (
		k.last_path()
		== "path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
	)


def test_parallel_ctrl_c_cancels_all_workers_and_recovers():
	code = r"""
import os, signal, threading, time
import numpy as np
import pyarrow as pa
import rnx

src = '''
pub fn horner(x) {
	(((((((x * 1.1 + 0.2) * x + 0.3) * x + 0.4) * x + 0.5) * x + 0.6) * x + 0.7) * x + 0.8) * x + 0.9
}
'''
k = rnx.kernel(src, "horner", ["f64"], "f64", 1 << 30, 1 << 40, threads=4, morsel_rows=16384)
x = np.linspace(0.0, 1.0, 40_000_000, dtype=np.float64).copy()
x.flags.writeable = False

def send_sigint():
	time.sleep(0.02)
	os.kill(os.getpid(), signal.SIGINT)

t = threading.Thread(target=send_sigint, daemon=True)
t.start()
t0 = time.monotonic()
try:
	k(x)
	raise SystemExit("ERROR: call completed without KeyboardInterrupt")
except KeyboardInterrupt:
	elapsed = time.monotonic() - t0
t.join(timeout=5.0)
assert elapsed < 3.0, f"cancel took too long: {elapsed:.3f}s"
lp = k.last_path()
assert "path=canceled;" in lp and "completed=false;" in lp, f"unexpected last_path: {lp}"

# Kernel must remain fully usable after parallel cancellation.
small = pa.array([1.0, 2.0, 3.0], type=pa.float64())
out = pa.array(k(small))
assert len(out) == 3
assert "completed=true;" in k.last_path()
print("CANCEL_OK")
"""
	proc = subprocess.run(
		[sys.executable, "-c", code],
		capture_output=True,
		text=True,
		timeout=30,
	)
	assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
	assert "CANCEL_OK" in proc.stdout


def test_parallel_contention_wait_interrupted_by_sigint_and_reusable():
	code = r"""
import os, signal, threading, time
import numpy as np
import pyarrow as pa
import rnx

src = '''
pub fn horner(x) {
	(((((((x * 1.1 + 0.2) * x + 0.3) * x + 0.4) * x + 0.5) * x + 0.6) * x + 0.7) * x + 0.8) * x + 0.9
}
'''
# Background thread runs a ~600 ms single-core call; a latching Arrow exporter signals
# when bg has finished importing and is entering KernelSlot::acquire, and we assert
# KeyboardInterrupt lands on the main thread while bg_done is STILL False (no brittle
# wall-clock threshold).
k = rnx.kernel(src, "horner", ["f64"], "f64", 2 << 30, 1 << 40, threads=1, morsel_rows=16384)
big_pa = pa.array(np.linspace(0.0, 1.0, 120_000_000, dtype=np.float64).copy())
small = pa.array([1.0, 2.0, 3.0], type=pa.float64())

bg_imported = threading.Event()
bg_done = threading.Event()
main_waiting = threading.Event()
main_interrupted = threading.Event()
bg_err = []

class LatchArray:
	def __arrow_c_array__(self, requested_schema=None):
		pair = big_pa.__arrow_c_array__(requested_schema)
		bg_imported.set()
		return pair

def bg_runner():
	try:
		pa.array(k(LatchArray()))
	except BaseException as exc:
		bg_err.append(exc)
	finally:
		bg_done.set()

bg = threading.Thread(target=bg_runner)
bg.start()
assert bg_imported.wait(timeout=10.0)

def send_sigint_while_waiting():
	main_waiting.wait(timeout=10.0)
	while not main_interrupted.is_set() and not bg_done.is_set():
		time.sleep(0.02)
		if not main_interrupted.is_set() and not bg_done.is_set():
			os.kill(os.getpid(), signal.SIGINT)

sig_t = threading.Thread(target=send_sigint_while_waiting, daemon=True)
sig_t.start()

# Retry if main ever raced ahead of bg before bg acquired the slot; once bg holds
# the slot, k(small) blocks in KernelSlot::acquire and must wake on SIGINT while bg
# is still running.
interrupted_while_bg_active = False
main_waiting.set()
while not bg_done.is_set():
	try:
		k(small)
	except KeyboardInterrupt:
		interrupted_while_bg_active = not bg_done.is_set()
		main_interrupted.set()
		break

main_interrupted.set()
sig_t.join(timeout=5.0)
bg.join(timeout=30.0)
assert interrupted_while_bg_active, "main thread was not interrupted while bg held slot"
assert bg_done.is_set() and not bg_err, f"background thread failed: {bg_err}"

# Kernel must remain reusable after interrupted slot wait.
out = pa.array(k(small))
assert len(out) == 3
assert "completed=true;" in k.last_path()
print("CONTENTION_INTERRUPT_OK")
"""
	proc = subprocess.run(
		[sys.executable, "-c", code],
		capture_output=True,
		text=True,
		timeout=45,
	)
	assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
	assert "CONTENTION_INTERRUPT_OK" in proc.stdout


def test_parallel_gil_release_contention_and_reentry():
	code = r"""
import os, signal, threading, time
import numpy as np
import pyarrow as pa
import rnx

src = '''
pub fn horner(x) {
	(((((((x * 1.1 + 0.2) * x + 0.3) * x + 0.4) * x + 0.5) * x + 0.6) * x + 0.7) * x + 0.8) * x + 0.9
}
'''
k = rnx.kernel(src, "horner", ["f64"], "f64", 1 << 30, 1 << 40, threads=4, morsel_rows=16384)
x = np.linspace(0.0, 1.0, 4_000_000, dtype=np.float64).copy()
x.flags.writeable = False

# 1. GIL release + cross-thread contention on the same multi-thread kernel.
ticks = 0
stop = threading.Event()
def heartbeat():
	global ticks
	while not stop.is_set():
		ticks += 1
		time.sleep(0.001)

hb = threading.Thread(target=heartbeat, daemon=True)
hb.start()

results = [None, None]
def worker(idx):
	results[idx] = pa.array(k(x))

t1 = threading.Thread(target=worker, args=(0,))
t2 = threading.Thread(target=worker, args=(1,))
t1.start()
t2.start()
t1.join(timeout=20.0)
t2.join(timeout=20.0)
stop.set()
hb.join(timeout=5.0)

assert not t1.is_alive() and not t2.is_alive(), "contention deadlocked"
assert results[0] is not None and results[1] is not None
assert results[0].equals(results[1])
assert ticks > 0, "GIL was not released during parallel execution"

# 2. Same-thread reentry from a signal handler during parallel execution must raise without deadlock.
big = np.linspace(0.0, 1.0, 40_000_000, dtype=np.float64).copy()
big.flags.writeable = False
reentry_err = []

def handler(_signum, _frame):
	try:
		k(pa.array([1.0], type=pa.float64()))
	except RuntimeError as exc:
		reentry_err.append(str(exc))
		raise

old_handler = signal.signal(signal.SIGUSR1, handler)
try:
	def fire():
		time.sleep(0.02)
		os.kill(os.getpid(), signal.SIGUSR1)

	ft = threading.Thread(target=fire, daemon=True)
	ft.start()
	try:
		k(big)
		raise SystemExit("ERROR: reentry test did not raise")
	except RuntimeError as exc:
		assert "reentrant" in str(exc), f"unexpected RuntimeError: {exc}"
	ft.join(timeout=5.0)
finally:
	signal.signal(signal.SIGUSR1, old_handler)

assert reentry_err and "reentrant" in reentry_err[0]
# Kernel remains usable afterwards.
assert len(pa.array(k(pa.array([1.0, 2.0], type=pa.float64())))) == 2
print("CONCURRENCY_OK")
"""
	proc = subprocess.run(
		[sys.executable, "-c", code],
		capture_output=True,
		text=True,
		timeout=30,
	)
	assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
	assert "CONCURRENCY_OK" in proc.stdout
