"""Zero-dependency abi3-py311 smoke test (stdlib + rnx only; runs on Python 3.11+)."""

import struct
import sys

import rnx


def test_abi3_bytes_and_memoryview_smoke():
	# Raw bytes directly exercises CPython PyBuffer_FillInfo (shape=&view->len, strides=&view->itemsize)
	ku8 = rnx.kernel("pub fn f(x) { x * 2 + 1 }", "f", ["u8"], "i64", 16 << 20, 1 << 20)
	assert "inputs=[U8]; output=I64" in ku8.explain()
	assert ku8.last_path() == (
		"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
	)
	out_u8 = ku8(b"\x00\x01\x02\xff")
	assert len(out_u8) == 4 and out_u8.dtype == "i64"
	assert "completed=true; rows=4; valid_rows=4;" in ku8.last_path()

	# Read-only memoryview backed by bytes
	ki64 = rnx.kernel("pub fn f(x) { x + 1 }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
	mv = memoryview(struct.pack("=3q", 10, 20, 30)).cast("q")
	out_i64 = ki64(mv)
	assert len(out_i64) == 3 and out_i64.dtype == "i64"
	assert "completed=true; rows=3; valid_rows=3;" in ki64.last_path()

	# Writable bytearray and readonly memoryview over bytearray must both be rejected and reset last_path
	for bad in (bytearray(24), memoryview(bytearray(24)).cast("q").toreadonly()):
		try:
			ki64(bad)
			raise AssertionError("expected ValueError for writable backing")
		except ValueError:
			pass
		assert ki64.last_path().startswith("path=none; completed=false;")

	# Multi-core morsels over raw bytes without PyArrow/Polars/NumPy
	kpar = rnx.kernel(
		"pub fn f(x) { x * 2 + 1 }",
		"f",
		["u8"],
		"i64",
		32 << 20,
		1 << 24,
		threads=4,
		morsel_rows=64,
	)
	assert kpar.threads == 4 and kpar.morsel_rows == 64
	out_par = kpar(bytes(range(256)) * 2)
	assert len(out_par) == 512 and out_par.dtype == "i64"
	assert "completed=true; rows=512; valid_rows=512; attempts=8;" in kpar.last_path()

	# Core-only refusal
	try:
		rnx.kernel("pub fn f(x) { if x < 0 { -x } else { x } }", "f", ["i64"], "i64", 16 << 20, 1 << 20)
		raise AssertionError("expected ValueError")
	except ValueError as err:
		assert "refused by execution core: Unsupported" in str(err)


if __name__ == "__main__":
	test_abi3_bytes_and_memoryview_smoke()
	print("abi3 smoke PASS on Python", sys.version.split()[0])
