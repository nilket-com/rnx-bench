"""P0 test suite for rnx Python column kernels over the Arrow C Data Interface."""

import ctypes
import gc
import os
import signal
import subprocess
import sys
import threading
import time

import polars as pl
import pyarrow as pa
import pytest

import rnx

I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1

NARROW_TYPES = [
	("i8", pa.int8(), pl.Int8, [-128, None, -1, 0, 1, 42, 127, None]),
	("i16", pa.int16(), pl.Int16, [-32768, -100, None, 0, 256, 32767, -1, 7]),
	("i32", pa.int32(), pl.Int32, [-2147483648, -5, 12, None, 23, 10, 100, 2147483647]),
	("u8", pa.uint8(), pl.UInt8, [0, 1, 127, 128, 200, 255, None, 5]),
	("u16", pa.uint16(), pl.UInt16, [0, 1, 32767, None, 32768, 65535, 10, 20]),
	("u32", pa.uint32(), pl.UInt32, [0, 1, 2147483647, 2147483648, 4294967295, None, 42, 7]),
]


def checked_i64(val):
	if val < I64_MIN or val > I64_MAX:
		raise OverflowError(val)
	return val


def ref_unary_i64(xs, fn):
	return [None if x is None else checked_i64(fn(int(x))) for x in xs]


def ref_binary_i64(xs, ys, fn):
	return [
		None if (x is None or y is None) else checked_i64(fn(int(x), int(y)))
		for x, y in zip(xs, ys)
	]


def ref_ternary_i64(xs, ys, zs, fn):
	return [
		None if (x is None or y is None or z is None) else checked_i64(fn(int(x), int(y), int(z)))
		for x, y, z in zip(xs, ys, zs)
	]


# ---------------------------------------------------------------------------
# 1. All 9 input dtypes & 3 output dtypes, PyArrow (__arrow_c_array__) and
#    Polars single-chunk Series (__arrow_c_stream__), I64-widened reference.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ty,pa_ty,pl_ty,vals", NARROW_TYPES)
def test_narrow_inputs_pyarrow_and_polars(ty, pa_ty, pl_ty, vals):
	# Expression intentionally exceeds narrow type range (e.g. u8(255)*2 + 1000,
	# i8(-128)*2 + 1000, u32::MAX*2 + 1000) to verify I64-widened semantics.
	k = rnx.kernel(
		"pub fn f(x) { x * 2 + 1000 }",
		"f",
		inputs=[ty],
		output="i64",
		bytes=16 << 20,
		work=1 << 20,
	)
	expected = ref_unary_i64(vals, lambda x: x * 2 + 1000)

	pa_in = pa.array(vals, type=pa_ty)
	out_pa = k(pa_in)
	assert len(out_pa) == len(vals)
	assert out_pa.dtype == "i64"
	assert pa.array(out_pa).to_pylist() == expected
	assert pl.Series(out_pa).to_list() == expected
	assert pl.from_arrow(out_pa).to_list() == expected

	pl_in = pl.Series("x", vals, dtype=pl_ty)
	out_pl = k(pl_in)
	assert pa.array(out_pl).to_pylist() == expected
	assert pl.Series(out_pl).to_list() == expected


def test_wide_inputs_and_all_three_arities():
	# 1-arg f64 -> f64
	kf = rnx.kernel("pub fn f(x) { x * 1.5 + 2.0 }", "f", ["f64"], "f64", 16 << 20, 1 << 20)
	fvals = [-2.5, None, 0.0, 1.25, 100.0]
	fexp = [None if x is None else x * 1.5 + 2.0 for x in fvals]
	assert pa.array(kf(pa.array(fvals, type=pa.float64()))).to_pylist() == fexp
	assert pl.Series(kf(pl.Series("f", fvals, dtype=pl.Float64))).to_list() == fexp

	# 1-arg bool -> bool
	kb = rnx.kernel("pub fn f(x) { !x }", "f", ["bool"], "bool", 16 << 20, 1 << 20)
	bvals = [True, False, None, True, None, False]
	bexp = [None if x is None else (not x) for x in bvals]
	assert pa.array(kb(pa.array(bvals, type=pa.bool_()))).to_pylist() == bexp
	assert pl.Series(kb(pl.Series("b", bvals, dtype=pl.Boolean))).to_list() == bexp

	# 2-arg mixed f64 + i32 -> bool (Q6 predicate, null-in=null-out)
	kq6 = rnx.kernel(
		"pub fn q6(d, q) { (d >= 0.05) & (d <= 0.07) & (q < 24) }",
		"q6",
		["f64", "i32"],
		"bool",
		16 << 20,
		1 << 20,
	)
	ds = [0.05, 0.08, 0.07, 0.06, 0.055, None, 0.049, 0.065]
	qs = [-2147483648, -5, 12, None, 23, 10, 100, 2147483647]
	q6_exp = [
		None if (d is None or q is None) else ((0.05 <= d <= 0.07) and (q < 24))
		for d, q in zip(ds, qs)
	]
	assert pa.array(kq6(pa.array(ds, type=pa.float64()), pa.array(qs, type=pa.int32()))).to_pylist() == q6_exp
	assert pl.Series(kq6(pl.Series("d", ds, dtype=pl.Float64), pl.Series("q", qs, dtype=pl.Int32))).to_list() == q6_exp

	# 3-arg mixed i8 + u16 + i64 -> i64
	k3 = rnx.kernel("pub fn f(a, b, c) { a + b + c }", "f", ["i8", "u16", "i64"], "i64", 16 << 20, 1 << 20)
	a = [-128, 0, None, 127]
	b = [65535, None, 10, 1]
	c = [1000, 2000, 3000, -500]
	exp3 = ref_ternary_i64(a, b, c, lambda x, y, z: x + y + z)
	out3 = k3(pa.array(a, type=pa.int8()), pl.Series("b", b, dtype=pl.UInt16), pa.array(c, type=pa.int64()))
	assert pa.array(out3).to_pylist() == exp3


# ---------------------------------------------------------------------------
# 2. Slice offsets (including non-byte-aligned bit offsets 0..15) & empty arrays
# ---------------------------------------------------------------------------


def test_numeric_and_bool_slice_offsets():
	# Numeric slice offset with nulls (u16 and i64)
	k = rnx.kernel("pub fn f(x, y) { x * 2 + y }", "f", ["u16", "i64"], "i64", 16 << 20, 1 << 20)
	u16_base = [999, 999, 0, 1, None, 32768, 65535, 7, 8, 999]
	i64_base = [-99, 10, -20, 30, 40, None, -60, 70, -80]
	for off in range(1, 4):
		length = 5
		pa_u16 = pa.array(u16_base, type=pa.uint16()).slice(off, length)
		pa_i64 = pa.array(i64_base, type=pa.int64()).slice(off, length)
		exp = ref_binary_i64(
			u16_base[off : off + length],
			i64_base[off : off + length],
			lambda x, y: x * 2 + y,
		)
		assert pa.array(k(pa_u16, pa_i64)).to_pylist() == exp

		pl_u16 = pl.Series("u", u16_base, dtype=pl.UInt16).slice(off, length)
		pl_i64 = pl.Series("i", i64_base, dtype=pl.Int64).slice(off, length)
		assert pl.Series(k(pl_u16, pl_i64)).to_list() == exp

	# Bool slice offsets across every bit alignment 0..15 with embedded nulls
	kb = rnx.kernel("pub fn f(x) { !x }", "f", ["bool"], "bool", 16 << 20, 1 << 20)
	base_bool = [
		True, False, None, True, True, False, None, False,
		False, True, True, None, False, True, False, True,
		None, False, True, True, False, None, True, False,
	]
	full_pa = pa.array(base_bool, type=pa.bool_())
	full_pl = pl.Series("b", base_bool, dtype=pl.Boolean)
	for off in range(16):
		length = 7
		exp = [None if v is None else (not v) for v in base_bool[off : off + length]]
		assert pa.array(kb(full_pa.slice(off, length))).to_pylist() == exp
		assert pl.Series(kb(full_pl.slice(off, length))).to_list() == exp


def test_empty_arrays_and_output_ownership_after_del():
	for ty, pa_ty, pl_ty in [
		("i16", pa.int16(), pl.Int16),
		("i64", pa.int64(), pl.Int64),
		("f64", pa.float64(), pl.Float64),
		("bool", pa.bool_(), pl.Boolean),
	]:
		out_ty = "i64" if ty in ("i16", "i64") else ty
		body = "pub fn f(x) { x }"
		k = rnx.kernel(body, "f", [ty], out_ty, 16 << 20, 1 << 20)
		out_pa = k(pa.array([], type=pa_ty))
		assert len(out_pa) == 0
		assert pa.array(out_pa).to_pylist() == []
		assert pl.Series(out_pa).to_list() == []

		out_pl = k(pl.Series("e", [], dtype=pl_ty))
		assert len(out_pl) == 0
		assert pl.Series(out_pl).to_list() == []

	# Output buffers stay alive via ArrowArray::release after rnx.Column is deleted
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	out = k(pa.array([10, None, 30, 40], type=pa.int64()))
	arr = pa.array(out)
	ser = pl.Series(out)
	del out
	gc.collect()
	assert arr.to_pylist() == [11, None, 31, 41]
	assert ser.to_list() == [11, None, 31, 41]

	# requested_schema casting is explicitly rejected
	out2 = k(pa.array([1, 2], type=pa.int64()))
	with pytest.raises(NotImplementedError):
		out2.__arrow_c_array__(requested_schema=object())


# ---------------------------------------------------------------------------
# 3. Compile-or-refuse contract (no legacy VM fallback)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("inputs,output,src,entry", [
	(["i64"], "i64", "pub fn f(x) { if x < 0 { -x } else { x } }", "f"),
	(["i32"], "i64", "pub fn f(x) { if x < 0 { -x } else { x } }", "f"),
	(["f64"], "f64", "pub fn f(x) { if x < 0.0 { -x } else { x } }", "f"),
	(["i64"], "i64", "pub async fn f(x) { x + 1 }", "f"),
	(["i64"], "i64", "pub fn f(x) { yield x }", "f"),
	(["i64"], "f64", "pub fn f(x) { x }", "f"),
	(["i64"], "i64", "pub fn work(x) { x + 1 } pub use work as f;", "f"),
	(["i64"], "i64", "pub fn f(x, y) { x + y }", "f"),
	(["i64"], "i64", "pub fn other(x) { x + 1 }", "f"),
	(["i64"], "i64", "pub fn f(x) { ", "f"),
	(["i64"], "i32", "pub fn f(x) { x }", "f"),
	([], "i64", "pub fn f() { 1 }", "f"),
	(["i64", "i64", "i64", "i64"], "i64", "pub fn f(a, b, c, d) { a }", "f"),
])
def test_compile_or_refuse_no_vm_fallback(inputs, output, src, entry):
	with pytest.raises(ValueError):
		rnx.kernel(src, entry, inputs=inputs, output=output, bytes=16 << 20, work=1 << 20)


@pytest.mark.parametrize("in_ty", ["i64", "i8"])
@pytest.mark.parametrize("output,src,expected_cause", [
	("i64", "pub fn f(x) { if x < 0 { -x } else { x } }", "refused by execution core: Unsupported"),
	("f64", "pub fn f(x) { x }", "refused by execution core: Type"),
	("i64", "pub fn work(x) { x + 1 } pub use work as f;", "entry missing from execution core: Unsupported"),
	("i64", "pub async fn f(x) { x + 1 }", "rejected by execution frontend (Unsupported)"),
])
def test_prepare_core_structured_refusal_causes(in_ty, output, src, expected_cause):
	with pytest.raises(ValueError) as exc:
		rnx.kernel(src, "f", inputs=[in_ty], output=output, bytes=16 << 20, work=1 << 20)
	assert expected_cause in str(exc.value)


# ---------------------------------------------------------------------------
# 4. Checked overflow, null-masked poison, work override, and bytes ceiling
# ---------------------------------------------------------------------------


def test_checked_overflow_reports_row_and_ignores_null_payload():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	bad = pa.array([0, 1, 2, 3, 4, I64_MAX, 6], type=pa.int64())
	with pytest.raises(OverflowError) as exc:
		k(bad)
	assert "row Some(5)" in str(exc.value) or "row 5" in str(exc.value)

	# Same payload at row 1, but masked out by validity bitmap: must NOT fault
	val_buf = pa.py_buffer(memoryview((ctypes.c_int64 * 3)(10, I64_MAX, 30)).cast("B"))
	mask_buf = pa.py_buffer(bytes([0b101]))  # bit 1 = 0 (null)
	masked = pa.Array.from_buffers(pa.int64(), 3, [mask_buf, val_buf])
	assert pa.array(k(masked)).to_pylist() == [11, None, 31]


def test_work_override_and_bytes_ceiling():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=16 << 20, work=100)
	arr = pa.array(list(range(20)), type=pa.int64())

	# Too little per-call work fails; next call gets a fresh allowance and succeeds
	with pytest.raises(RuntimeError):
		k(arr, work=5)
	assert pa.array(k(arr)).to_pylist() == list(range(1, 21))

	# Byte ceiling enforced with default-features = false (no count-allocations)
	with pytest.raises(MemoryError):
		rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=64, work=1 << 20)

	# 4 MiB fits Rune compilation + retained plan (~2 KB) + scratch + 522,000 bare i64 rows (~4.176 MB),
	# but adding a validity bitmap (~65 KB) or running 600,000 rows (~4.8 MB) exceeds 4 MiB.
	ktight = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=4 << 20, work=1 << 24)
	n_edge = 522_000
	bare_ok = pa.array([1] * n_edge, type=pa.int64())
	assert len(ktight(bare_ok)) == n_edge

	masked_vals = [1] * (n_edge - 1) + [None]
	masked_over = pa.array(masked_vals, type=pa.int64())
	with pytest.raises(MemoryError):
		ktight(masked_over)

	too_big = pa.array([1] * 600_000, type=pa.int64())
	with pytest.raises(MemoryError):
		ktight(too_big)


# ---------------------------------------------------------------------------
# 5. Arrow C Data borrowing rules: alignment, empty/absent buffers,
#    multi-chunk/struct/dict rejections, and release-exactly-once counters.
# ---------------------------------------------------------------------------


class _ArrowSchema(ctypes.Structure):
	pass


_SCHEMA_RELEASE = ctypes.CFUNCTYPE(None, ctypes.POINTER(_ArrowSchema))
_ArrowSchema._fields_ = [
	("format", ctypes.c_char_p),
	("name", ctypes.c_char_p),
	("metadata", ctypes.c_char_p),
	("flags", ctypes.c_int64),
	("n_children", ctypes.c_int64),
	("children", ctypes.c_void_p),
	("dictionary", ctypes.c_void_p),
	("release", _SCHEMA_RELEASE),
	("private_data", ctypes.c_void_p),
]


class _ArrowArray(ctypes.Structure):
	pass


_ARRAY_RELEASE = ctypes.CFUNCTYPE(None, ctypes.POINTER(_ArrowArray))
_ArrowArray._fields_ = [
	("length", ctypes.c_int64),
	("null_count", ctypes.c_int64),
	("offset", ctypes.c_int64),
	("n_buffers", ctypes.c_int64),
	("n_children", ctypes.c_int64),
	("buffers", ctypes.POINTER(ctypes.c_void_p)),
	("children", ctypes.c_void_p),
	("dictionary", ctypes.c_void_p),
	("release", _ARRAY_RELEASE),
	("private_data", ctypes.c_void_p),
]


class _ArrowArrayStream(ctypes.Structure):
	pass


_STREAM_GET_SCHEMA = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(_ArrowArrayStream), ctypes.POINTER(_ArrowSchema))
_STREAM_GET_NEXT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(_ArrowArrayStream), ctypes.POINTER(_ArrowArray))
_STREAM_GET_LAST_ERROR = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.POINTER(_ArrowArrayStream))
_STREAM_RELEASE = ctypes.CFUNCTYPE(None, ctypes.POINTER(_ArrowArrayStream))
_ArrowArrayStream._fields_ = [
	("get_schema", _STREAM_GET_SCHEMA),
	("get_next", _STREAM_GET_NEXT),
	("get_last_error", _STREAM_GET_LAST_ERROR),
	("release", _STREAM_RELEASE),
	("private_data", ctypes.c_void_p),
]

_PYCAPSULE_NEW = ctypes.pythonapi.PyCapsule_New
_PYCAPSULE_NEW.restype = ctypes.py_object
_PYCAPSULE_NEW.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]


class _TrackedArrowArray:
	"""Custom C Data exporter tracking exact schema/array release counts and live-on-entry state."""

	def __init__(
		self,
		fmt: bytes,
		raw_buf,
		length: int,
		misalign_bytes: int = 0,
		null_values: bool = False,
		null_count: int = 0,
		validity_buf=None,
	):
		self.fmt = fmt
		self.raw_buf = raw_buf
		self.length = length
		self.misalign_bytes = misalign_bytes
		self.null_values = null_values
		self.null_count = null_count
		self.validity_buf = validity_buf
		self.schema_releases = 0
		self.array_releases = 0
		self.schema_release_live = []
		self.array_release_live = []
		self._keepalive = []

	def __arrow_c_array__(self, requested_schema=None):
		def rel_schema(ptr):
			self.schema_release_live.append(bool(ptr.contents.release))
			self.schema_releases += 1
			ptr.contents.release = ctypes.cast(0, _SCHEMA_RELEASE)

		def rel_array(ptr):
			self.array_release_live.append(bool(ptr.contents.release))
			self.array_releases += 1
			ptr.contents.release = ctypes.cast(0, _ARRAY_RELEASE)

		cb_s = _SCHEMA_RELEASE(rel_schema)
		cb_a = _ARRAY_RELEASE(rel_array)

		schema = _ArrowSchema(
			format=self.fmt,
			name=b"",
			metadata=None,
			flags=2,
			n_children=0,
			children=None,
			dictionary=None,
			release=cb_s,
			private_data=None,
		)
		validity_ptr = 0 if self.validity_buf is None else ctypes.addressof(self.validity_buf)
		if self.null_values:
			val_ptr = 0
		else:
			val_ptr = ctypes.addressof(self.raw_buf) + self.misalign_bytes
		bufs = (ctypes.c_void_p * 2)(validity_ptr, val_ptr)
		array = _ArrowArray(
			length=self.length,
			null_count=self.null_count,
			offset=0,
			n_buffers=2,
			n_children=0,
			buffers=bufs,
			children=None,
			dictionary=None,
			release=cb_a,
			private_data=None,
		)
		self._keepalive.extend([cb_s, cb_a, schema, bufs, array])
		cap_s = _PYCAPSULE_NEW(ctypes.byref(schema), b"arrow_schema", None)
		cap_a = _PYCAPSULE_NEW(ctypes.byref(array), b"arrow_array", None)
		return (cap_s, cap_a)


def test_release_exactly_once_on_success_and_errors():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	# 1. Success path
	buf_ok = (ctypes.c_int64 * 3)(10, 20, 30)
	exp_ok = _TrackedArrowArray(b"l", buf_ok, 3)
	assert pa.array(k(exp_ok)).to_pylist() == [11, 21, 31]
	assert (exp_ok.schema_releases, exp_ok.array_releases) == (1, 1)
	assert (exp_ok.schema_release_live, exp_ok.array_release_live) == ([True], [True])

	# 2. Empty array with null buffers[0] and null buffers[1]
	exp_empty = _TrackedArrowArray(b"l", None, 0, null_values=True)
	assert pa.array(k(exp_empty)).to_pylist() == []
	assert (exp_empty.schema_releases, exp_empty.array_releases) == (1, 1)
	assert (exp_empty.schema_release_live, exp_empty.array_release_live) == ([True], [True])

	# 3. Type mismatch
	buf_i32 = (ctypes.c_int32 * 2)(1, 2)
	exp_wrong = _TrackedArrowArray(b"i", buf_i32, 2)
	with pytest.raises(TypeError):
		k(exp_wrong)
	assert (exp_wrong.schema_releases, exp_wrong.array_releases) == (1, 1)
	assert (exp_wrong.schema_release_live, exp_wrong.array_release_live) == ([True], [True])

	# 4. Arithmetic overflow
	buf_ovf = (ctypes.c_int64 * 2)(1, I64_MAX)
	exp_ovf = _TrackedArrowArray(b"l", buf_ovf, 2)
	with pytest.raises(OverflowError):
		k(exp_ovf)
	assert (exp_ovf.schema_releases, exp_ovf.array_releases) == (1, 1)
	assert (exp_ovf.schema_release_live, exp_ovf.array_release_live) == ([True], [True])

	# 5. Unaligned buffer rejected (never copied!) and released exactly once
	for ty, fmt, elem_size in [("i64", b"l", 8), ("i32", b"i", 4), ("i16", b"s", 2)]:
		ku = rnx.kernel("pub fn f(x) { x + 1 }", "f", [ty], "i64", 16 << 20, 1 << 20)
		raw = (ctypes.c_uint8 * (elem_size * 4 + 8))()
		# Ensure base + 1 is strictly misaligned for align >= 2
		mis = 1 if (ctypes.addressof(raw) % elem_size == 0) else 0
		assert (ctypes.addressof(raw) + mis) % elem_size != 0
		exp_mis = _TrackedArrowArray(fmt, raw, 2, misalign_bytes=mis)
		with pytest.raises(ValueError, match="unaligned"):
			ku(exp_mis)
		assert (exp_mis.schema_releases, exp_mis.array_releases) == (1, 1)
		assert (exp_mis.schema_release_live, exp_mis.array_release_live) == ([True], [True])


def test_null_count_unknown_and_absent_bitmap_validation():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	# Nonempty with null_count = -1 and no validity bitmap must be rejected
	buf_bad = (ctypes.c_int64 * 2)(10, 20)
	exp_unknown_no_mask = _TrackedArrowArray(b"l", buf_bad, 2, null_count=-1, validity_buf=None)
	with pytest.raises(ValueError, match="null validity bitmap"):
		k(exp_unknown_no_mask)
	assert (exp_unknown_no_mask.schema_releases, exp_unknown_no_mask.array_releases) == (1, 1)
	assert (exp_unknown_no_mask.schema_release_live, exp_unknown_no_mask.array_release_live) == ([True], [True])

	# Nonempty with null_count > 0 and no validity bitmap must be rejected
	exp_pos_no_mask = _TrackedArrowArray(b"l", buf_bad, 2, null_count=1, validity_buf=None)
	with pytest.raises(ValueError, match="null validity bitmap"):
		k(exp_pos_no_mask)
	assert (exp_pos_no_mask.schema_releases, exp_pos_no_mask.array_releases) == (1, 1)
	assert (exp_pos_no_mask.schema_release_live, exp_pos_no_mask.array_release_live) == ([True], [True])

	# Valid unknown null_count (-1) WITH a validity bitmap honors the bitmap
	buf_vals = (ctypes.c_int64 * 3)(10, I64_MAX, 30)
	mask_buf = (ctypes.c_uint8 * 1)(0b101)
	exp_unknown_with_mask = _TrackedArrowArray(b"l", buf_vals, 3, null_count=-1, validity_buf=mask_buf)
	assert pa.array(k(exp_unknown_with_mask)).to_pylist() == [11, None, 31]
	assert (exp_unknown_with_mask.schema_releases, exp_unknown_with_mask.array_releases) == (1, 1)
	assert (exp_unknown_with_mask.schema_release_live, exp_unknown_with_mask.array_release_live) == ([True], [True])

	# Zero-length cases with absent bitmap (both null_count = 0 and null_count = -1)
	for nc in (0, -1):
		exp_zero = _TrackedArrowArray(b"l", None, 0, null_values=True, null_count=nc, validity_buf=None)
		assert pa.array(k(exp_zero)).to_pylist() == []
		assert (exp_zero.schema_releases, exp_zero.array_releases) == (1, 1)
		assert (exp_zero.schema_release_live, exp_zero.array_release_live) == ([True], [True])


def test_unconsumed_exported_capsules_release_cleanly():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	out = k(pa.array([10, 20, 30], type=pa.int64()))
	cap_s, cap_a = out.__arrow_c_array__()
	get_ptr = ctypes.pythonapi.PyCapsule_GetPointer
	get_ptr.restype = ctypes.c_void_p
	get_ptr.argtypes = [ctypes.py_object, ctypes.c_char_p]
	s_ptr = ctypes.cast(get_ptr(cap_s, b"arrow_schema"), ctypes.POINTER(_ArrowSchema))
	a_ptr = ctypes.cast(get_ptr(cap_a, b"arrow_array"), ctypes.POINTER(_ArrowArray))
	assert bool(s_ptr.contents.release) is True
	assert bool(a_ptr.contents.release) is True
	# Drop unconsumed capsules so PyCapsule destructors invoke export release callbacks
	del cap_s, cap_a
	gc.collect()
	# Original rnx.Column remains valid and re-exportable
	assert pa.array(out).to_pylist() == [11, 21, 31]


def test_stream_rejections_and_single_release():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	# Multi-chunk PyArrow ChunkedArray rejected in P0
	ca = pa.chunked_array([pa.array([1, 2], type=pa.int64()), pa.array([3, 4], type=pa.int64())])
	with pytest.raises(ValueError, match="multi-chunk"):
		k(ca)

	# Multi-chunk Polars Series rejected in P0
	s1 = pl.Series("x", [1, 2], dtype=pl.Int64)
	s2 = pl.Series("x", [3, 4], dtype=pl.Int64)
	s1.append(s2)
	assert s1.n_chunks() == 2
	with pytest.raises(ValueError, match="multi-chunk"):
		k(s1)

	# RecordBatch / struct rejected
	rb = pa.record_batch([pa.array([1, 2], type=pa.int64())], names=["x"])
	with pytest.raises(TypeError):
		k(rb)

	# Dictionary-encoded array rejected
	d = pa.array([1, 2, 1], type=pa.int64()).dictionary_encode()
	with pytest.raises(TypeError):
		k(d)

	# Unsupported primitive type (f32, u64, utf8) rejected
	with pytest.raises(TypeError):
		k(pa.array([1.0, 2.0], type=pa.float32()))
	with pytest.raises(TypeError):
		k(pa.array(["a", "b"], type=pa.string()))

	# Mismatched input lengths rejected
	k2 = rnx.kernel("pub fn f(x, y) { x + y }", "f", ["i64", "i64"], "i64", 16 << 20, 1 << 20)
	with pytest.raises(ValueError):
		k2(pa.array([1, 2], type=pa.int64()), pa.array([1, 2, 3], type=pa.int64()))

	# Custom tracked 2-chunk stream: stream, schema, chunk0 and chunk1 each released once
	counts = {"stream": 0, "schema": 0, "chunks": 0}
	live = {"stream": [], "schema": [], "chunks": []}
	buf0 = (ctypes.c_int64 * 2)(1, 2)
	buf1 = (ctypes.c_int64 * 2)(3, 4)
	bufs0 = (ctypes.c_void_p * 2)(0, ctypes.addressof(buf0))
	bufs1 = (ctypes.c_void_p * 2)(0, ctypes.addressof(buf1))
	emitted = [0]
	keep = []

	def rel_s(ptr):
		live["schema"].append(bool(ptr.contents.release))
		counts["schema"] += 1
		ptr.contents.release = ctypes.cast(0, _SCHEMA_RELEASE)

	def rel_a(ptr):
		live["chunks"].append(bool(ptr.contents.release))
		counts["chunks"] += 1
		ptr.contents.release = ctypes.cast(0, _ARRAY_RELEASE)

	def rel_st(ptr):
		live["stream"].append(bool(ptr.contents.release))
		counts["stream"] += 1
		ptr.contents.release = ctypes.cast(0, _STREAM_RELEASE)

	cb_s = _SCHEMA_RELEASE(rel_s)
	cb_a = _ARRAY_RELEASE(rel_a)
	cb_st = _STREAM_RELEASE(rel_st)

	def get_schema(_st, out_schema):
		out_schema.contents.format = b"l"
		out_schema.contents.name = b""
		out_schema.contents.flags = 2
		out_schema.contents.n_children = 0
		out_schema.contents.release = cb_s
		return 0

	def get_next(_st, out_arr):
		idx = emitted[0]
		emitted[0] += 1
		if idx < 2:
			out_arr.contents.length = 2
			out_arr.contents.null_count = 0
			out_arr.contents.offset = 0
			out_arr.contents.n_buffers = 2
			out_arr.contents.n_children = 0
			out_arr.contents.buffers = bufs0 if idx == 0 else bufs1
			out_arr.contents.release = cb_a
		else:
			out_arr.contents.release = ctypes.cast(0, _ARRAY_RELEASE)
		return 0

	def get_err(_st):
		return b""

	cb_gs = _STREAM_GET_SCHEMA(get_schema)
	cb_gn = _STREAM_GET_NEXT(get_next)
	cb_ge = _STREAM_GET_LAST_ERROR(get_err)
	st = _ArrowArrayStream(get_schema=cb_gs, get_next=cb_gn, get_last_error=cb_ge, release=cb_st)
	keep.extend([buf0, buf1, bufs0, bufs1, cb_s, cb_a, cb_st, cb_gs, cb_gn, cb_ge, st])

	class _TrackedStream:
		def __arrow_c_stream__(self, requested_schema=None):
			return _PYCAPSULE_NEW(ctypes.byref(st), b"arrow_array_stream", None)

	with pytest.raises(ValueError, match="multi-chunk"):
		k(_TrackedStream())
	assert counts == {"stream": 1, "schema": 1, "chunks": 2}
	assert live == {"stream": [True], "schema": [True], "chunks": [True, True]}


# ---------------------------------------------------------------------------
# 6. GIL release, cross-thread contention, same-thread reentry, and Ctrl-C
# ---------------------------------------------------------------------------


def test_gil_released_and_cross_thread_contention_no_deadlock():
	# Run in a bounded subprocess so any deadlock fails the test instead of hanging pytest.
	script = """
import threading, time, pyarrow as pa, rnx

n = 4_000_000
arr_a = pa.array([3] * n, type=pa.int64())
arr_b = pa.array([7] * n, type=pa.int64())
k = rnx.kernel("pub fn f(x) { x * 3 + 1 }", "f", ["i64"], "i64", bytes=128 << 20, work=1 << 32)

results = {}
errors = []
start = threading.Barrier(3)

def worker(tag, arr, expected_val):
	try:
		start.wait(timeout=10)
		for _ in range(3):
			out = k(arr)
			assert len(out) == n
			pa_out = pa.array(out)
			assert pa_out[0].as_py() == expected_val
			assert pa_out[-1].as_py() == expected_val
		results[tag] = True
	except BaseException as e:
		errors.append((tag, repr(e)))

t1 = threading.Thread(target=worker, args=("t1", arr_a, 10))
t2 = threading.Thread(target=worker, args=("t2", arr_b, 22))
t1.start()
t2.start()
start.wait(timeout=10)

deadline = time.monotonic() + 20.0
py_iters = 0
while (t1.is_alive() or t2.is_alive()) and time.monotonic() < deadline:
	py_iters += 1

t1.join(timeout=5)
t2.join(timeout=5)
assert not t1.is_alive() and not t2.is_alive(), "worker threads deadlocked"
assert errors == [], errors
assert results == {"t1": True, "t2": True}, results
assert py_iters > 10_000, py_iters
"""
	proc = subprocess.run(
		[sys.executable, "-c", script],
		capture_output=True,
		text=True,
		timeout=30,
	)
	assert proc.returncode == 0, f"stdout={proc.stdout!r} stderr={proc.stderr!r}"


def test_same_thread_reentry_from_signal_handler_raises_without_deadlock():
	# Use a multi-op f64 expression on a large array so it runs long enough to receive SIGINT
	n = 16_000_000
	big = pa.array([1.25] * n, type=pa.float64())
	tiny = pa.array([2.0, 3.0], type=pa.float64())
	k = rnx.kernel(
		"pub fn f(x) { let a = x * 1.0001 + 0.5; let b = a * 1.0001 + 0.5; let c = b * 1.0001 + 0.5; c * 1.0001 + 0.5 }",
		"f",
		["f64"],
		"f64",
		bytes=256 << 20,
		work=1 << 32,
	)

	reentry_errors = []
	fired = threading.Event()

	def handler(_signum, _frame):
		fired.set()
		try:
			k(tiny)
		except RuntimeError as e:
			reentry_errors.append(str(e))

	prev = signal.signal(signal.SIGINT, handler)
	timer = threading.Timer(0.005, lambda: os.kill(os.getpid(), signal.SIGINT))
	try:
		timer.start()
		out = k(big)
		assert len(out) == n
	finally:
		timer.cancel()
		signal.signal(signal.SIGINT, prev)

	assert fired.is_set(), "SIGINT handler did not fire during map"
	assert len(reentry_errors) == 1
	assert "reentrant" in reentry_errors[0].lower()


def test_ctrl_c_cancels_long_call_and_kernel_recovers():
	n = 32_000_000
	big = pa.array([1.25] * n, type=pa.float64())
	k = rnx.kernel(
		"pub fn f(x) { let a = x * 1.0001 + 0.5; let b = a * 1.0001 + 0.5; let c = b * 1.0001 + 0.5; c * 1.0001 + 0.5 }",
		"f",
		["f64"],
		"f64",
		bytes=512 << 20,
		work=1 << 32,
	)

	prev = signal.signal(signal.SIGINT, signal.default_int_handler)
	timer = threading.Timer(0.01, lambda: os.kill(os.getpid(), signal.SIGINT))
	try:
		timer.start()
		with pytest.raises(KeyboardInterrupt):
			k(big)
	finally:
		timer.cancel()
		signal.signal(signal.SIGINT, prev)

	# Kernel remains usable after cancellation
	small = pa.array([1.0, 2.0], type=pa.float64())
	out = k(small)
	assert len(out) == 2
