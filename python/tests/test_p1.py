"""P1 test suite: multi-chunk Arrow streams, dense 1-D NumPy/buffer protocol, explain(), and last_path()."""

import ctypes
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import sysconfig
import threading

import numpy as np
import polars as pl
import pyarrow as pa
import pytest

import rnx

I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1


def ref_unary_i64(xs, fn):
	return [None if x is None else fn(int(x)) for x in xs]


def ref_ternary_i64(xs, ys, zs, fn):
	return [
		None if (x is None or y is None or z is None) else fn(int(x), int(y), int(z))
		for x, y, z in zip(xs, ys, zs)
	]


def _make_polars_chunks(dtype, chunks):
	series = pl.Series("x", chunks[0], dtype=dtype)
	for ch in chunks[1:]:
		series.append(pl.Series("x", ch, dtype=dtype))
	assert series.n_chunks() == sum(1 for ch in chunks if len(ch) > 0)
	return series


def _ro(arr: np.ndarray) -> np.ndarray:
	arr.flags.writeable = False
	return arr


# ---------------------------------------------------------------------------
# 1. Multi-chunk primitive Arrow streams (Polars Series & PyArrow ChunkedArray)
# ---------------------------------------------------------------------------


ALL_NINE_CHUNKS = [
	("i8", pa.int8(), pl.Int8, [[-128, None, 0], [], [1, 42, 127], [None, -1]]),
	("i16", pa.int16(), pl.Int16, [[-32768, 10], [None, 32767], [-1, 0, 256]]),
	("i32", pa.int32(), pl.Int32, [[-2147483648, None], [0, 12], [2147483647]]),
	("u8", pa.uint8(), pl.UInt8, [[0, 128, None], [255, 1], [42]]),
	("u16", pa.uint16(), pl.UInt16, [[0, 32768], [None], [65535, 7]]),
	("u32", pa.uint32(), pl.UInt32, [[0, 2147483648], [4294967295, None, 9]]),
	("i64", pa.int64(), pl.Int64, [[-10, None, 0], [100, 200], [None, 300]]),
	("f64", pa.float64(), pl.Float64, [[1.5, None], [-2.25, 0.0, 4.5]]),
	("bool", pa.bool_(), pl.Boolean, [[True, None, False], [False, True], [None, True]]),
]


@pytest.mark.parametrize("ty,pa_ty,pl_ty,chunks", ALL_NINE_CHUNKS)
def test_multichunk_all_nine_types_polars_and_pyarrow(ty, pa_ty, pl_ty, chunks):
	flat = [v for ch in chunks for v in ch]
	if ty == "bool":
		k = rnx.kernel("pub fn f(x) { !x }", "f", ["bool"], "bool", 16 << 20, 1 << 20)
		expected = [None if v is None else (not v) for v in flat]
	elif ty == "f64":
		k = rnx.kernel("pub fn f(x) { x * 2.0 + 1.0 }", "f", ["f64"], "f64", 16 << 20, 1 << 20)
		expected = [None if v is None else (v * 2.0 + 1.0) for v in flat]
	else:
		k = rnx.kernel("pub fn f(x) { x * 2 + 1000 }", "f", [ty], "i64", 16 << 20, 1 << 20)
		expected = ref_unary_i64(flat, lambda x: x * 2 + 1000)

	ca = pa.chunked_array([pa.array(ch, type=pa_ty) for ch in chunks], type=pa_ty)
	assert ca.num_chunks == len(chunks)
	assert pa.array(k(ca)).to_pylist() == expected

	# Also test sliced chunks with non-byte-aligned bit offsets inside a ChunkedArray
	sliced_chunks = [pa.array([None, None, None] + ch, type=pa_ty).slice(3) for ch in chunks]
	ca_sliced = pa.chunked_array(sliced_chunks, type=pa_ty)
	assert pa.array(k(ca_sliced)).to_pylist() == expected

	pl_ser = _make_polars_chunks(pl_ty, chunks)
	assert pl.Series(k(pl_ser)).to_list() == expected


def test_multichunk_misaligned_boundaries_and_mixed_inputs():
	# Three inputs with completely different chunk splits, plus mixing Arrow, Polars, and NumPy
	k = rnx.kernel(
		"pub fn f(a, b, c) { a * 10 + b + c }",
		"f",
		["i16", "u32", "i64"],
		"i64",
		16 << 20,
		1 << 20,
	)
	a_chunks = [[1, None], [3, 4, 5, 6, 7], [8, 9, 10]]  # 2 + 5 + 3 = 10
	b_chunks = [[10, 20, 30, 40], [50, None, 70, 80, 90, 100]]  # 4 + 6 = 10
	c_vals = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]

	a_flat = [v for ch in a_chunks for v in ch]
	b_flat = [v for ch in b_chunks for v in ch]
	expected = ref_ternary_i64(a_flat, b_flat, c_vals, lambda x, y, z: x * 10 + y + z)

	a_ca = pa.chunked_array([pa.array(ch, type=pa.int16()) for ch in a_chunks])
	b_pl = _make_polars_chunks(pl.UInt32, b_chunks)
	c_np = _ro(np.array(c_vals, dtype=np.int64))
	assert pa.array(k(a_ca, b_pl, c_np)).to_pylist() == expected


def test_multichunk_empty_and_record_batch_stream_rejected():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	# 0-chunk empty ChunkedArray
	ca0 = pa.chunked_array([], type=pa.int64())
	assert ca0.num_chunks == 0
	assert pa.array(k(ca0)).to_pylist() == []

	# Multi-chunk all-empty ChunkedArray
	ca_empty = pa.chunked_array([pa.array([], type=pa.int64()), pa.array([], type=pa.int64())])
	assert pa.array(k(ca_empty)).to_pylist() == []

	# RecordBatchReader (__arrow_c_stream__ yielding struct schema) stays rejected in P1
	rb1 = pa.record_batch([pa.array([1, 2], type=pa.int64())], names=["x"])
	rb2 = pa.record_batch([pa.array([3, 4], type=pa.int64())], names=["x"])
	reader = pa.RecordBatchReader.from_batches(rb1.schema, [rb1, rb2])
	with pytest.raises(TypeError):
		k(reader)

	# Mismatched total lengths across multi-chunk streams rejected
	k2 = rnx.kernel("pub fn f(x, y) { x + y }", "f", ["i64", "i64"], "i64", 16 << 20, 1 << 20)
	ca_a = pa.chunked_array([pa.array([1, 2], type=pa.int64()), pa.array([3], type=pa.int64())])
	ca_b = pa.chunked_array([pa.array([10], type=pa.int64()), pa.array([20], type=pa.int64())])
	with pytest.raises(ValueError):
		k2(ca_a, ca_b)


def test_multichunk_tracked_stream_mid_stream_error_and_overflow_release():
	from test_p0 import (
		_ARRAY_RELEASE,
		_ArrowArray,
		_ArrowArrayStream,
		_ArrowSchema,
		_PYCAPSULE_NEW,
		_SCHEMA_RELEASE,
		_STREAM_GET_LAST_ERROR,
		_STREAM_GET_NEXT,
		_STREAM_GET_SCHEMA,
		_STREAM_RELEASE,
	)

	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	def run_stream(chunk_specs, fail_on_idx=None):
		counts = {"stream": 0, "schema": 0, "chunks": 0}
		live = {"stream": [], "schema": [], "chunks": []}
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
			if fail_on_idx is not None and idx == fail_on_idx:
				return 5  # EIO
			if idx < len(chunk_specs):
				bufs, length, null_count = chunk_specs[idx]
				out_arr.contents.length = length
				out_arr.contents.null_count = null_count
				out_arr.contents.offset = 0
				out_arr.contents.n_buffers = 2
				out_arr.contents.n_children = 0
				out_arr.contents.buffers = bufs
				out_arr.contents.release = cb_a
			else:
				out_arr.contents.release = ctypes.cast(0, _ARRAY_RELEASE)
			return 0

		err_buf = ctypes.create_string_buffer(b"simulated stream failure")

		def get_err(_st):
			return ctypes.addressof(err_buf)

		cb_gs = _STREAM_GET_SCHEMA(get_schema)
		cb_gn = _STREAM_GET_NEXT(get_next)
		cb_ge_raw = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(_ArrowArrayStream))(get_err)
		cb_ge = ctypes.cast(cb_ge_raw, _STREAM_GET_LAST_ERROR)
		st = _ArrowArrayStream(get_schema=cb_gs, get_next=cb_gn, get_last_error=cb_ge, release=cb_st)
		keep.extend([err_buf, cb_s, cb_a, cb_st, cb_gs, cb_gn, cb_ge_raw, cb_ge, st])

		class _S:
			def __arrow_c_stream__(self, requested_schema=None):
				return _PYCAPSULE_NEW(ctypes.byref(st), b"arrow_array_stream", None)

		return _S(), counts, live, keep

	# Case 1: 3-chunk overflow in chunk 2 -> all 3 chunks, schema, and stream released once with live=True
	b0 = (ctypes.c_int64 * 2)(1, 2)
	b1 = (ctypes.c_int64 * 2)(3, 4)
	b2 = (ctypes.c_int64 * 2)(5, I64_MAX)
	specs_ovf = [
		((ctypes.c_void_p * 2)(0, ctypes.addressof(b0)), 2, 0),
		((ctypes.c_void_p * 2)(0, ctypes.addressof(b1)), 2, 0),
		((ctypes.c_void_p * 2)(0, ctypes.addressof(b2)), 2, 0),
	]
	s_ovf, c_ovf, l_ovf, _k1 = run_stream(specs_ovf)
	with pytest.raises(OverflowError, match="row Some\\(5\\)"):
		k(s_ovf)
	assert c_ovf == {"stream": 1, "schema": 1, "chunks": 3}
	assert l_ovf == {"stream": [True], "schema": [True], "chunks": [True, True, True]}

	# Case 2: mid-stream get_next errno on chunk 2 -> chunks 0 and 1, schema, and stream all released once
	s_err, c_err, l_err, _k2 = run_stream(specs_ovf, fail_on_idx=2)
	with pytest.raises(RuntimeError, match="simulated stream failure"):
		k(s_err)
	assert c_err == {"stream": 1, "schema": 1, "chunks": 2}
	assert l_err == {"stream": [True], "schema": [True], "chunks": [True, True]}

	# Case 3: mid-stream validation error (chunk 1 has null_count=-1 with no validity bitmap)
	specs_bad = [
		((ctypes.c_void_p * 2)(0, ctypes.addressof(b0)), 2, 0),
		((ctypes.c_void_p * 2)(0, ctypes.addressof(b1)), 2, -1),
	]
	s_bad, c_bad, l_bad, _k3 = run_stream(specs_bad)
	with pytest.raises(ValueError, match="null validity bitmap"):
		k(s_bad)
	assert c_bad == {"stream": 1, "schema": 1, "chunks": 2}
	assert l_bad == {"stream": [True], "schema": [True], "chunks": [True, True]}


# ---------------------------------------------------------------------------
# 2. Dense 1-D NumPy arrays & Python buffer protocol
# ---------------------------------------------------------------------------


NUMPY_TYPES = [
	("i8", np.int8, [-128, -1, 0, 1, 42, 127]),
	("i16", np.int16, [-32768, -100, 0, 256, 32767]),
	("i32", np.int32, [-2147483648, -5, 0, 12, 2147483647]),
	("u8", np.uint8, [0, 1, 127, 128, 255]),
	("u16", np.uint16, [0, 1, 32767, 32768, 65535]),
	("u32", np.uint32, [0, 1, 2147483647, 2147483648, 4294967295]),
	("i64", np.int64, [-1000, -1, 0, 1, 1000]),
	("f64", np.float64, [-3.5, 0.0, 1.25, 42.5]),
]


@pytest.mark.parametrize("ty,np_ty,vals", NUMPY_TYPES)
def test_numpy_readonly_all_eight_numeric_dtypes(ty, np_ty, vals):
	if ty == "f64":
		k = rnx.kernel("pub fn f(x) { x * 2.0 + 0.5 }", "f", ["f64"], "f64", 16 << 20, 1 << 20)
		expected = [v * 2.0 + 0.5 for v in vals]
	else:
		k = rnx.kernel("pub fn f(x) { x * 2 + 1000 }", "f", [ty], "i64", 16 << 20, 1 << 20)
		expected = [int(v) * 2 + 1000 for v in vals]

	arr = _ro(np.array(vals, dtype=np_ty))
	assert pa.array(k(arr)).to_pylist() == expected

	# Contiguous 1-D slice of a read-only NumPy array (arr.base is read-only)
	sliced = arr[1:-1]
	assert sliced.base is arr
	assert pa.array(k(sliced)).to_pylist() == expected[1:-1]

	# Empty read-only NumPy array
	empty = _ro(np.empty(0, dtype=np_ty))
	assert pa.array(k(empty)).to_pylist() == []


def test_bytes_frombuffer_memoryview_and_overflow():
	# Raw bytes directly exercises CPython PyBuffer_FillInfo (shape=&view->len, strides=&view->itemsize)
	ku8 = rnx.kernel("pub fn f(x) { x * 2 + 1 }", "f", ["u8"], "i64", 16 << 20, 1 << 20)
	assert pa.array(ku8(b"\x00\x01\x7f\xff")).to_pylist() == [1, 3, 255, 511]
	assert pa.array(ku8(b"")).to_pylist() == []

	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	raw = struct.pack("=4q", 10, 20, 30, 40)
	fb = np.frombuffer(raw, dtype=np.int64)
	assert pa.array(k(fb)).to_pylist() == [11, 21, 31, 41]

	mv = memoryview(raw).cast("q")
	assert pa.array(k(mv)).to_pylist() == [11, 21, 31, 41]

	# Checked i64 overflow on read-only NumPy array reports failing row
	ovf = _ro(np.array([1, 2, I64_MAX, 4], dtype=np.int64))
	with pytest.raises(OverflowError, match="row Some\\(2\\)"):
		k(ovf)


def test_numpy_mutability_aliasing_endianness_layout_and_type_rejections():
	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)

	# 1. Writable NumPy array rejected
	w = np.array([1, 2, 3], dtype=np.int64)
	with pytest.raises(ValueError, match="writable"):
		k(w)

	# 2. Read-only view of a writable NumPy array rejected (base is writable!)
	v = w[:]
	v.flags.writeable = False
	assert v.base is w
	with pytest.raises(ValueError, match="writable"):
		k(v)

	# 3. Read-only NumPy frombuffer over writable bytearray rejected
	ba = bytearray(24)
	fba = np.frombuffer(ba, dtype=np.int64)
	fba.flags.writeable = False
	with pytest.raises(ValueError, match="writable"):
		k(fba)

	# 4. memoryview(bytearray).cast('q').toreadonly() rejected (obj is writable!)
	mv_ro_ba = memoryview(ba).cast("q").toreadonly()
	with pytest.raises(ValueError, match="unverified|writable"):
		k(mv_ro_ba)

	# 5. Read-only NumPy view with unverified non-buffer base (Polars PySeries) rejected
	pl_np = pl.Series("x", [1, 2, 3], dtype=pl.Int64).to_numpy(allow_copy=False)
	with pytest.raises(ValueError, match="unverified"):
		k(pl_np)

	# 5b. numpy.ndarray subclass rejected (exact type check via sys.modules["numpy"].ndarray)
	class _SubArray(np.ndarray):
		pass

	sub = _ro(np.array([1, 2, 3], dtype=np.int64).view(_SubArray))
	with pytest.raises(ValueError, match="unverified"):
		k(sub)

	# 6. Non-native byte order rejected for all multi-byte types
	for ty, dt in [
		("i16", ">i2"),
		("i32", ">i4"),
		("i64", ">i8"),
		("u16", ">u2"),
		("u32", ">u4"),
		("f64", ">f8"),
	]:
		out_ty = "f64" if ty == "f64" else "i64"
		kt = rnx.kernel("pub fn f(x) { x }", "f", [ty], out_ty, 16 << 20, 1 << 20)
		be = _ro(np.array([1, 2, 3], dtype=dt))
		with pytest.raises(ValueError, match="non-native byte order"):
			kt(be)

	# 7. Strided and reversed 1-D arrays rejected (never copied)
	base = _ro(np.array([1, 2, 3, 4, 5, 6], dtype=np.int64))
	with pytest.raises(ValueError, match="non-contiguous"):
		k(base[::2])
	with pytest.raises(ValueError, match="non-contiguous"):
		k(base[::-1])

	# 8. 0-D scalar and 2-D array rejected
	with pytest.raises(ValueError, match="1-D"):
		k(_ro(np.array(5, dtype=np.int64)))
	with pytest.raises(ValueError, match="1-D"):
		k(_ro(np.zeros((2, 3), dtype=np.int64)))

	# 9. Unaligned read-only NumPy buffer rejected (never copied)
	unaligned = np.frombuffer(bytes(24), dtype=np.int64, count=2, offset=1)
	assert unaligned.ctypes.data % 8 != 0
	with pytest.raises(ValueError, match="unaligned"):
		k(unaligned)

	# 10. NumPy bool_ (1 byte per bool vs Arrow bit-packed bool) rejected with TypeError
	kb = rnx.kernel("pub fn f(x) { !x }", "f", ["bool"], "bool", 16 << 20, 1 << 20)
	with pytest.raises(TypeError, match="bit-packed Arrow booleans"):
		kb(_ro(np.array([True, False], dtype=np.bool_)))

	# 11. Unsupported NumPy dtypes & mismatched dtypes & non-buffer Python objects
	with pytest.raises(TypeError):
		k(_ro(np.array([1.0, 2.0], dtype=np.float32)))
	with pytest.raises(TypeError):
		k(_ro(np.array([1, 2], dtype=np.uint64)))
	with pytest.raises(TypeError):
		k(_ro(np.array([1, 2], dtype=np.int32)))
	with pytest.raises(TypeError):
		k([1, 2, 3])
	with pytest.raises(TypeError):
		k(42)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 688 __buffer__ requires Python 3.12+")
def test_opaque_pep688_and_ambiguous_owner_chain_rejected_with_single_release():
	# Opaque PEP 688 exporters (over bytes, bytearray, or with conflicting .base/.obj)
	# are rejected as unverified roots and still release Py_buffer exactly once.
	class _OpaqueBuf:
		def __init__(self, backing, base_attr=None, obj_attr=None):
			self._backing = backing
			if base_attr is not None:
				self.base = base_attr
			if obj_attr is not None:
				self.obj = obj_attr
			self.acquires = 0
			self.releases = 0

		def __buffer__(self, flags):
			self.acquires += 1
			return memoryview(self._backing).cast("q").toreadonly()

		def __release_buffer__(self, view):
			self.releases += 1
			view.release()

	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	raw_bytes = struct.pack("=2q", 10, 20)
	raw_ba = bytearray(raw_bytes)

	# 1. PEP 688 wrapper over writable bytearray
	w_ba = _OpaqueBuf(raw_ba)
	with pytest.raises(ValueError, match="unverified"):
		k(w_ba)
	assert (w_ba.acquires, w_ba.releases) == (1, 1)

	# 2. PEP 688 wrapper over immutable bytes
	w_b = _OpaqueBuf(raw_bytes)
	with pytest.raises(ValueError, match="unverified"):
		k(w_b)
	assert (w_b.acquires, w_b.releases) == (1, 1)

	# 3. Ambiguous exporter with immutable .base AND writable .obj
	w_amb = _OpaqueBuf(raw_bytes, base_attr=raw_bytes, obj_attr=raw_ba)
	with pytest.raises(ValueError, match="unverified"):
		k(w_amb)
	assert (w_amb.acquires, w_amb.releases) == (1, 1)


def test_py_buffer_stable_address_on_release(tmp_path):
	# Build a tiny CPython buffer exporter that records the Py_buffer* address seen
	# by bf_getbuffer and bf_releasebuffer, verifying Py_buffer never moves on heap.
	cc = shutil.which("gcc") or shutil.which("cc")
	include = sysconfig.get_path("include")
	if not cc or not include or not os.path.exists(os.path.join(include, "Python.h")):
		pytest.skip("C compiler or Python.h unavailable")

	c_src = tmp_path / "addr_probe.c"
	so_path = tmp_path / "addr_probe.so"
	c_src.write_text(
		"""
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>

typedef struct {
	PyObject_HEAD
	int64_t data[2];
	Py_ssize_t shape[1];
	Py_ssize_t strides[1];
	uintptr_t get_addr;
	uintptr_t rel_addr;
	long acquires;
	long releases;
} AddrProbe;

static int probe_getbuffer(PyObject *obj, Py_buffer *view, int flags) {
	AddrProbe *self = (AddrProbe *)obj;
	self->get_addr = (uintptr_t)view;
	self->acquires += 1;
	view->buf = self->data;
	view->obj = Py_NewRef(obj);
	view->len = (Py_ssize_t)sizeof(self->data);
	view->itemsize = (Py_ssize_t)sizeof(int64_t);
	view->readonly = 1;
	view->ndim = 1;
	view->format = (flags & PyBUF_FORMAT) ? "q" : NULL;
	view->shape = (flags & PyBUF_ND) ? self->shape : NULL;
	view->strides = (flags & PyBUF_STRIDES) ? self->strides : NULL;
	view->suboffsets = NULL;
	view->internal = NULL;
	return 0;
}

static void probe_releasebuffer(PyObject *obj, Py_buffer *view) {
	AddrProbe *self = (AddrProbe *)obj;
	self->rel_addr = (uintptr_t)view;
	self->releases += 1;
}

static PyBufferProcs probe_as_buffer = {
	.bf_getbuffer = probe_getbuffer,
	.bf_releasebuffer = probe_releasebuffer,
};

static PyObject *probe_new(PyTypeObject *type, PyObject *args, PyObject *kwds) {
	AddrProbe *self = (AddrProbe *)type->tp_alloc(type, 0);
	if (!self) return NULL;
	self->data[0] = 10;
	self->data[1] = 20;
	self->shape[0] = 2;
	self->strides[0] = (Py_ssize_t)sizeof(int64_t);
	return (PyObject *)self;
}

static PyObject *probe_stats(PyObject *obj, PyObject *Py_UNUSED(ignored)) {
	AddrProbe *self = (AddrProbe *)obj;
	return Py_BuildValue("(llKK)", self->acquires, self->releases,
							(unsigned long long)self->get_addr,
							(unsigned long long)self->rel_addr);
}

static PyMethodDef probe_methods[] = {
	{"stats", probe_stats, METH_NOARGS, NULL},
	{NULL, NULL, 0, NULL},
};

static PyTypeObject AddrProbeType = {
	PyVarObject_HEAD_INIT(NULL, 0)
	.tp_name = "addr_probe.AddrProbe",
	.tp_basicsize = sizeof(AddrProbe),
	.tp_flags = Py_TPFLAGS_DEFAULT,
	.tp_new = probe_new,
	.tp_as_buffer = &probe_as_buffer,
	.tp_methods = probe_methods,
};

static PyModuleDef probe_module = {
	PyModuleDef_HEAD_INIT,
	"addr_probe",
	NULL,
	-1,
	NULL,
};

PyMODINIT_FUNC PyInit_addr_probe(void) {
	if (PyType_Ready(&AddrProbeType) < 0) return NULL;
	PyObject *m = PyModule_Create(&probe_module);
	if (!m) return NULL;
	Py_INCREF(&AddrProbeType);
	if (PyModule_AddObject(m, "AddrProbe", (PyObject *)&AddrProbeType) < 0) {
		Py_DECREF(&AddrProbeType);
		Py_DECREF(m);
		return NULL;
	}
	return m;
}
"""
	)
	subprocess.run(
		[cc, "-shared", "-fPIC", f"-I{include}", str(c_src), "-o", str(so_path)],
		check=True,
	)

	import importlib.util

	spec = importlib.util.spec_from_file_location("addr_probe", so_path)
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)

	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	probe = mod.AddrProbe()
	with pytest.raises(ValueError, match="unverified"):
		k(probe)
	acq, rel, get_addr, rel_addr = probe.stats()
	assert (acq, rel) == (1, 1)
	assert get_addr != 0 and get_addr == rel_addr


def test_multichunk_stream_descriptor_budget_bounds_import():
	# An unbounded stream under a bounded kernel bytes cap stops pulling early
	# with MemoryError rather than draining the entire stream before Kernel::map.
	from test_p0 import (
		_ARRAY_RELEASE,
		_ArrowArray,
		_ArrowArrayStream,
		_ArrowSchema,
		_PYCAPSULE_NEW,
		_SCHEMA_RELEASE,
		_STREAM_GET_LAST_ERROR,
		_STREAM_GET_NEXT,
		_STREAM_GET_SCHEMA,
		_STREAM_RELEASE,
	)

	k = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", bytes=4 << 20, work=1 << 20)
	counts = {"stream": 0, "schema": 0, "chunks": 0}
	live = {"stream": [], "schema": [], "chunks": []}
	emitted = [0]
	keep = []
	buf0 = (ctypes.c_int64 * 1)(1)
	bufs0 = (ctypes.c_void_p * 2)(0, ctypes.addressof(buf0))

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
		# Hard safety cap far above where 4 MiB descriptor budget trips (~25K chunks)
		if emitted[0] >= 1_000_000:
			out_arr.contents.release = ctypes.cast(0, _ARRAY_RELEASE)
			return 0
		emitted[0] += 1
		out_arr.contents.length = 1
		out_arr.contents.null_count = 0
		out_arr.contents.offset = 0
		out_arr.contents.n_buffers = 2
		out_arr.contents.n_children = 0
		out_arr.contents.buffers = bufs0
		out_arr.contents.release = cb_a
		return 0

	cb_gs = _STREAM_GET_SCHEMA(get_schema)
	cb_gn = _STREAM_GET_NEXT(get_next)
	cb_ge = ctypes.cast(0, _STREAM_GET_LAST_ERROR)
	st = _ArrowArrayStream(get_schema=cb_gs, get_next=cb_gn, get_last_error=cb_ge, release=cb_st)
	keep.extend([buf0, bufs0, cb_s, cb_a, cb_st, cb_gs, cb_gn, st])

	class _HugeStream:
		def __arrow_c_stream__(self, requested_schema=None):
			return _PYCAPSULE_NEW(ctypes.byref(st), b"arrow_array_stream", None)

	with pytest.raises(MemoryError, match="descriptor metadata"):
		k(_HugeStream())
	assert 0 < emitted[0] < 100_000
	assert counts == {"stream": 1, "schema": 1, "chunks": emitted[0]}
	assert live["stream"] == [True] and live["schema"] == [True]
	assert len(live["chunks"]) == emitted[0] and all(live["chunks"])


# ---------------------------------------------------------------------------
# 3. explain() and last_path() (matching rnx-polars wire text)
# ---------------------------------------------------------------------------


def test_explain_and_last_path_wire_format_and_reset():
	k = rnx.kernel("pub fn f(x, y) { x * 2 + y }", "f", ["i16", "i64"], "i64", 16 << 20, 1 << 20)

	exp = k.explain()
	assert exp.startswith(
		"inputs=[I16, I64]; output=I64; null-in=null-out; "
		"scalar=execution-engine; primitives=portable/runtime-avx2; refusal=None; "
		"row_charge=Some("
	)
	assert "; retained_bytes=" in exp

	# Fresh kernel before any call
	assert k.last_path() == (
		"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
	)

	# Normal call with nulls
	out = k(
		pa.array([1, None, 3, 4], type=pa.int16()),
		pa.array([10, 20, None, 40], type=pa.int64()),
	)
	assert pa.array(out).to_pylist() == [12, None, None, 48]
	lp_ok = k.last_path()
	assert re.fullmatch(
		r"path=(avx2|scalar-primitives); completed=true; rows=4; valid_rows=2; attempts=1; replays=0; refusal=None",
		lp_ok,
	), lp_ok

	# Overflow triggers replay and reports Arithmetic refusal
	with pytest.raises(OverflowError):
		k(
			pa.array([1, 2], type=pa.int16()),
			pa.array([10, I64_MAX], type=pa.int64()),
		)
	assert k.last_path() == (
		"path=replay; completed=false; rows=2; valid_rows=1; attempts=1; replays=1; refusal=Some(Arithmetic)"
	)

	# Run a success, then trigger an input-validation error -> must NOT retain prior success
	k(pa.array([1], type=pa.int16()), pa.array([2], type=pa.int64()))
	assert "completed=true" in k.last_path()
	with pytest.raises(ValueError):
		k(pa.array([1], type=pa.int16()))  # wrong arity
	assert k.last_path() == (
		"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
	)

	k(pa.array([1], type=pa.int16()), pa.array([2], type=pa.int64()))
	assert "completed=true" in k.last_path()
	with pytest.raises(ValueError, match="writable"):
		k(np.array([1], dtype=np.int16), pa.array([2], type=pa.int64()))
	assert k.last_path() == (
		"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
	)

	# Invalid work argument conversions must also reset last_path()
	for bad_work, exc_ty in [(-1, OverflowError), (1 << 100, OverflowError), ("x", TypeError)]:
		k(pa.array([1], type=pa.int16()), pa.array([2], type=pa.int64()))
		assert "completed=true" in k.last_path()
		with pytest.raises(exc_ty):
			k(pa.array([1], type=pa.int16()), pa.array([2], type=pa.int64()), work=bad_work)
		assert k.last_path() == (
			"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
		)


def test_last_path_after_cancel_and_reentrant_signal_handler():
	n = 24_000_000
	big = pa.array([1.25] * n, type=pa.float64())
	k = rnx.kernel(
		"pub fn f(x) { let a = x * 1.0001 + 0.5; let b = a * 1.0001 + 0.5; let c = b * 1.0001 + 0.5; c * 1.0001 + 0.5 }",
		"f",
		["f64"],
		"f64",
		bytes=512 << 20,
		work=1 << 32,
	)

	# 1. Reentrant last_path() from signal handler raises RuntimeError without deadlocking,
	#    while explain() succeeds cleanly.
	observed = {}

	def handler(_signum, _frame):
		observed["explain"] = k.explain()
		try:
			k.last_path()
		except RuntimeError as e:
			observed["reentrant_err"] = str(e)

	prev = signal.signal(signal.SIGINT, handler)
	timer = threading.Timer(0.005, lambda: os.kill(os.getpid(), signal.SIGINT))
	try:
		timer.start()
		out = k(big)
		assert len(out) == n
	finally:
		timer.cancel()
		signal.signal(signal.SIGINT, prev)

	assert "inputs=[F64]" in observed.get("explain", "")
	assert "reentrant" in observed.get("reentrant_err", "").lower()

	# 2. Ctrl-C cancellation records path=canceled; completed=false
	prev2 = signal.signal(signal.SIGINT, signal.default_int_handler)
	timer2 = threading.Timer(0.01, lambda: os.kill(os.getpid(), signal.SIGINT))
	try:
		timer2.start()
		with pytest.raises(KeyboardInterrupt):
			k(big)
	finally:
		timer2.cancel()
		signal.signal(signal.SIGINT, prev2)

	lp_cancel = k.last_path()
	assert lp_cancel.startswith("path=canceled; completed=false;"), lp_cancel
