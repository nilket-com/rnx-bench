//! Dense 1-D Python buffer-protocol importer (`bytes`, read-only `numpy.ndarray`,
//! and `memoryview` chains backed by them).
//!
//! Zero-copy borrowing requires native byte order, C-contiguous 1-D layout, natural
//! alignment, stable heap-pinned `Py_buffer` storage, and verified read-only
//! ownership so buffers are never borrowed silently across a mutation.

use std::collections::VecDeque;
use std::ffi::{CStr, c_int};
use std::mem::size_of;
use std::pin::Pin;

use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::ffi;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use rnx_core::column::{Chunk, ColumnType};

use crate::arrow_c::{BorrowedChunk, BorrowedValues, borrow_typed_slice};

const MAX_OWNER_CHAIN_NODES: usize = 32;

/// Stable heap-pinned wrapper around a CPython `Py_buffer`.
///
/// CPython's `PyBuffer_FillInfo` (used by `bytes` and other exporters) stores
/// self-referential pointers (`shape = &view->len`, `strides = &view->itemsize`),
/// and exporters may compare the `Py_buffer*` passed to `bf_releasebuffer`
/// against the pointer passed to `bf_getbuffer`. Pinning the `Py_buffer` on the
/// heap before calling `PyObject_GetBuffer` guarantees its address never moves.
///
/// Must always be dropped with the GIL held because `PyBuffer_Release` is a
/// CPython C API call.
struct PinnedBuffer {
	view: Pin<Box<ffi::Py_buffer>>,
}

impl PinnedBuffer {
	fn acquire(obj: &Bound<'_, PyAny>, flags: c_int) -> Result<Self, i32> {
		let mut view = Box::pin(ffi::Py_buffer::new());
		// Safety: we obtain a mutable pointer to the pinned heap allocation without
		// moving it; `view` stays at this address until `Drop` calls `PyBuffer_Release`.
		let ptr = unsafe { view.as_mut().get_unchecked_mut() as *mut ffi::Py_buffer };
		let rc = unsafe { ffi::PyObject_GetBuffer(obj.as_ptr(), ptr, flags) };
		if rc != 0 { Err(rc) } else { Ok(Self { view }) }
	}

	fn as_ref(&self) -> &ffi::Py_buffer {
		&self.view
	}
}

impl Drop for PinnedBuffer {
	fn drop(&mut self) {
		let ptr = unsafe { self.view.as_mut().get_unchecked_mut() as *mut ffi::Py_buffer };
		unsafe { ffi::PyBuffer_Release(ptr) };
	}
}

/// Owned, validated dense 1-D Python buffer held alive in the GIL-held outer scope.
pub struct OwnedBuffer {
	buf: PinnedBuffer,
	ty: ColumnType,
	len: usize,
}

impl OwnedBuffer {
	/// Heap metadata bytes allocated for the pinned `Py_buffer` box.
	pub const fn heap_metadata_bytes() -> usize {
		size_of::<ffi::Py_buffer>()
	}

	/// Borrow the dense 1-D buffer as a sliceable `BorrowedChunk<'a>` tied to `&'a self`.
	pub fn as_borrowed_chunk<'a>(&'a self) -> PyResult<BorrowedChunk<'a>> {
		let ptr = self.buf.as_ref().buf as *const std::ffi::c_void;
		let len = self.len;
		// SAFETY: Returned borrows are tied to `&'a self`, whose `PinnedBuffer` keeps the
		// verified read-only 1-D C-contiguous buffer exported and unreleased for `'a` under
		// the documented immutable-exporter contract.
		let values = match self.ty {
			ColumnType::I8 => {
				BorrowedValues::I8(unsafe { borrow_typed_slice::<i8>(ptr, 0, len, "i8") }?)
			}
			ColumnType::I16 => {
				BorrowedValues::I16(unsafe { borrow_typed_slice::<i16>(ptr, 0, len, "i16") }?)
			}
			ColumnType::I32 => {
				BorrowedValues::I32(unsafe { borrow_typed_slice::<i32>(ptr, 0, len, "i32") }?)
			}
			ColumnType::U8 => {
				BorrowedValues::U8(unsafe { borrow_typed_slice::<u8>(ptr, 0, len, "u8") }?)
			}
			ColumnType::U16 => {
				BorrowedValues::U16(unsafe { borrow_typed_slice::<u16>(ptr, 0, len, "u16") }?)
			}
			ColumnType::U32 => {
				BorrowedValues::U32(unsafe { borrow_typed_slice::<u32>(ptr, 0, len, "u32") }?)
			}
			ColumnType::I64 => {
				BorrowedValues::I64(unsafe { borrow_typed_slice::<i64>(ptr, 0, len, "i64") }?)
			}
			ColumnType::F64 => {
				BorrowedValues::F64(unsafe { borrow_typed_slice::<f64>(ptr, 0, len, "f64") }?)
			}
			ColumnType::Bool => unreachable!("bool rejected in parse_pep3118_format"),
		};
		Ok(BorrowedChunk {
			values,
			validity: None,
		})
	}

	/// Borrow the dense 1-D buffer as an `rnx::column::Chunk<'_>` without copying.
	pub fn as_chunk(&self) -> PyResult<Chunk<'_>> {
		Ok(self.as_borrowed_chunk()?.to_rnx())
	}
}

#[derive(Debug, PartialEq, Eq)]
enum FormatError {
	NonNativeEndian(String),
	BoolUnsupported,
	Unsupported(String),
}

fn parse_pep3118_format(format: &str, itemsize: usize) -> Result<ColumnType, FormatError> {
	let bytes = format.as_bytes();
	if bytes.is_empty() {
		return Err(FormatError::Unsupported(format.to_owned()));
	}
	let (endian, code) = match bytes[0] {
		b'@' | b'=' | b'<' | b'>' | b'!' => (Some(bytes[0]), &format[1..]),
		_ => (None, format),
	};
	match endian {
		None | Some(b'@') | Some(b'=') => {}
		Some(b'<') if cfg!(target_endian = "little") => {}
		Some(b'>') if cfg!(target_endian = "big") => {}
		Some(b'!') if cfg!(target_endian = "big") => {}
		Some(_) => return Err(FormatError::NonNativeEndian(format.to_owned())),
	}
	match (code, itemsize) {
		("b", 1) => Ok(ColumnType::I8),
		("h", 2) => Ok(ColumnType::I16),
		("i" | "l", 4) => Ok(ColumnType::I32),
		("l" | "q", 8) => Ok(ColumnType::I64),
		("B", 1) => Ok(ColumnType::U8),
		("H", 2) => Ok(ColumnType::U16),
		("I" | "L", 4) => Ok(ColumnType::U32),
		("d", 8) => Ok(ColumnType::F64),
		("?", 1) => Err(FormatError::BoolUnsupported),
		_ => Err(FormatError::Unsupported(format.to_owned())),
	}
}

/// Look up `numpy.ndarray` from `sys.modules` without importing `numpy`.
fn loaded_numpy_ndarray_type(py: Python<'_>) -> PyResult<Option<Bound<'_, PyAny>>> {
	let sys = py.import("sys")?;
	let modules = sys.getattr("modules")?;
	let Ok(numpy) = modules.get_item("numpy") else {
		return Ok(None);
	};
	match numpy.getattr("ndarray") {
		Ok(ty) => Ok(Some(ty)),
		Err(_) => Ok(None),
	}
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum VerifiedNodeKind {
	Bytes,
	MemoryView,
	NumpyNdarray,
}

fn classify_verified_node(
	obj: &Bound<'_, PyAny>,
	ndarray_ty: Option<&Bound<'_, PyAny>>,
) -> Option<VerifiedNodeKind> {
	if obj.is_exact_instance_of::<PyBytes>() {
		return Some(VerifiedNodeKind::Bytes);
	}
	if unsafe { ffi::PyMemoryView_Check(obj.as_ptr()) != 0 } {
		return Some(VerifiedNodeKind::MemoryView);
	}
	if let Some(nd_ty) = ndarray_ty
		&& obj.get_type().is(nd_ty)
	{
		return Some(VerifiedNodeKind::NumpyNdarray);
	}
	None
}

/// Verify that `root` and every distinct backing owner reachable through `.base`
/// and `.obj` belongs exclusively to the allowlisted read-only types (`bytes`,
/// `numpy.ndarray`, and `memoryview` chains ending in them).
///
/// Rejects arbitrary or opaque exporters (including PEP 688 wrappers,
/// subclasses, `bytearray`, `array.array`, `ctypes`, `mmap`, and unverified
/// non-buffer `.base` objects) with a clear `ValueError`.
fn verify_readonly_owner_chain(root: &Bound<'_, PyAny>) -> PyResult<()> {
	let ndarray_ty = loaded_numpy_ndarray_type(root.py())?;
	let mut visited: Vec<usize> = Vec::with_capacity(8);
	let mut queue: VecDeque<(Bound<'_, PyAny>, bool)> = VecDeque::new();
	visited.push(root.as_ptr() as usize);
	queue.push_back((root.clone(), false));

	let mut inspected = 0usize;
	while let Some((node, needs_buffer_probe)) = queue.pop_front() {
		inspected += 1;
		if inspected > MAX_OWNER_CHAIN_NODES {
			return Err(PyValueError::new_err(
				"buffer ownership chain exceeded node limit; refusing to borrow",
			));
		}

		let Some(kind) = classify_verified_node(&node, ndarray_ty.as_ref()) else {
			let ty_name = node
				.get_type()
				.name()
				.map(|n| n.to_string())
				.unwrap_or_default();
			return Err(PyValueError::new_err(format!(
				"unverified buffer owner of type {ty_name}; only read-only bytes, numpy.ndarray, and memoryview chains backed by them are accepted"
			)));
		};

		if needs_buffer_probe {
			match PinnedBuffer::acquire(&node, ffi::PyBUF_STRIDES | ffi::PyBUF_ND) {
				Ok(pinned) => {
					if pinned.as_ref().readonly == 0 {
						return Err(PyValueError::new_err(
							"buffer view is backed by a writable object; rnx rejects writable or writable-backed buffers rather than borrowing across a mutation",
						));
					}
					// `pinned` releases cleanly at end of arm before continuing.
				}
				Err(_) => {
					unsafe { ffi::PyErr_Clear() };
					let ty_name = node
						.get_type()
						.name()
						.map(|n| n.to_string())
						.unwrap_or_default();
					return Err(PyValueError::new_err(format!(
						"backing owner of type {ty_name} did not export a readable buffer"
					)));
				}
			}
		}

		match kind {
			VerifiedNodeKind::Bytes => {
				// Built-in `bytes` is an immutable terminal owner.
			}
			VerifiedNodeKind::MemoryView => {
				let mut found_owner = false;
				for attr in ["obj", "base"] {
					if node.hasattr(attr)? {
						let val = node.getattr(attr)?;
						if !val.is_none() {
							found_owner = true;
							enqueue_owner(&val, &mut visited, &mut queue)?;
						}
					}
				}
				if !found_owner {
					return Err(PyValueError::new_err(
						"memoryview has no verifiable backing owner (obj is None); refusing to borrow",
					));
				}
			}
			VerifiedNodeKind::NumpyNdarray => {
				let mut has_backing = false;
				for attr in ["base", "obj"] {
					if node.hasattr(attr)? {
						let val = node.getattr(attr)?;
						if !val.is_none() {
							has_backing = true;
							enqueue_owner(&val, &mut visited, &mut queue)?;
						}
					}
				}
				if !has_backing {
					let owndata: bool = node.getattr("flags")?.getattr("owndata")?.extract()?;
					if !owndata {
						return Err(PyValueError::new_err(
							"numpy.ndarray does not own its data and has base=None; refusing to borrow unverified external memory",
						));
					}
				}
			}
		}
	}

	Ok(())
}

fn enqueue_owner<'py>(
	owner: &Bound<'py, PyAny>,
	visited: &mut Vec<usize>,
	queue: &mut VecDeque<(Bound<'py, PyAny>, bool)>,
) -> PyResult<()> {
	let addr = owner.as_ptr() as usize;
	if visited.contains(&addr) {
		return Err(PyValueError::new_err(
			"buffer ownership chain contains a cycle; refusing to borrow",
		));
	}
	if visited.len() >= MAX_OWNER_CHAIN_NODES {
		return Err(PyValueError::new_err(
			"buffer ownership chain exceeded node limit; refusing to borrow",
		));
	}
	visited.push(addr);
	queue.push_back((owner.clone(), true));
	Ok(())
}

/// Try to import `obj` through the Python buffer protocol.
///
/// Returns `Ok(None)` if `obj` does not support the buffer protocol at all
/// (`TypeError` from `PyObject_GetBuffer`), `Ok(Some(OwnedBuffer))` on success,
/// or `Err(...)` for validation failures (writable, unverified exporter/base,
/// non-native byte order, strided, wrong ndim, unaligned, wrong dtype, etc.).
pub fn import_buffer(
	obj: &Bound<'_, PyAny>,
	expected: ColumnType,
) -> PyResult<Option<OwnedBuffer>> {
	let py = obj.py();
	let flags = ffi::PyBUF_FORMAT | ffi::PyBUF_STRIDES | ffi::PyBUF_ND;
	let pinned = match PinnedBuffer::acquire(obj, flags) {
		Ok(p) => p,
		Err(_) => {
			let is_type_err = unsafe { ffi::PyErr_ExceptionMatches(ffi::PyExc_TypeError) != 0 };
			if is_type_err {
				unsafe { ffi::PyErr_Clear() };
				return Ok(None);
			}
			return Err(PyErr::fetch(py));
		}
	};

	let view = pinned.as_ref();
	if view.readonly == 0 {
		return Err(PyValueError::new_err(
			"buffer is writable; set arr.flags.writeable = False on a self-owning array or use bytes/np.frombuffer(bytes) so rnx never borrows across a mutation",
		));
	}
	verify_readonly_owner_chain(obj)?;

	if view.ndim != 1 {
		return Err(PyValueError::new_err(format!(
			"expected a 1-D dense buffer, got {}-D",
			view.ndim
		)));
	}
	if !view.suboffsets.is_null() {
		return Err(PyValueError::new_err(
			"indirect buffers with suboffsets are not supported",
		));
	}
	if view.format.is_null() {
		return Err(PyValueError::new_err(
			"buffer did not provide a PEP 3118 format string",
		));
	}
	let format = unsafe { CStr::from_ptr(view.format) }
		.to_str()
		.map_err(|_| PyValueError::new_err("non-UTF-8 buffer format string"))?;
	let itemsize = usize::try_from(view.itemsize)
		.map_err(|_| PyValueError::new_err("invalid negative buffer itemsize"))?;

	let actual = match parse_pep3118_format(format, itemsize) {
		Ok(ty) => ty,
		Err(FormatError::NonNativeEndian(fmt)) => {
			return Err(PyValueError::new_err(format!(
				"non-native byte order in buffer format {fmt:?}; rnx requires native byte order without copying"
			)));
		}
		Err(FormatError::BoolUnsupported) => {
			return Err(PyTypeError::new_err(
				"NumPy/buffer boolean arrays are 1 byte per element, whereas rnx borrows bit-packed Arrow booleans without copying; pass a PyArrow bool array or Polars Boolean Series",
			));
		}
		Err(FormatError::Unsupported(fmt)) => {
			return Err(PyTypeError::new_err(format!(
				"unsupported buffer format {fmt:?} (itemsize={itemsize})"
			)));
		}
	};
	if actual != expected {
		return Err(PyTypeError::new_err(format!(
			"column type mismatch: kernel expects {expected:?}, got {actual:?}"
		)));
	}

	if view.shape.is_null() {
		return Err(PyValueError::new_err("1-D buffer missing shape pointer"));
	}
	let shape0 = unsafe { *view.shape };
	let length = usize::try_from(shape0)
		.map_err(|_| PyValueError::new_err(format!("invalid buffer length {shape0}")))?;
	let expected_bytes = length
		.checked_mul(itemsize)
		.ok_or_else(|| PyValueError::new_err("buffer byte length overflow"))?;
	let view_len = usize::try_from(view.len)
		.map_err(|_| PyValueError::new_err("invalid negative buffer len"))?;
	if view_len != expected_bytes {
		return Err(PyValueError::new_err(format!(
			"buffer byte length {view_len} does not match shape*itemsize ({expected_bytes})"
		)));
	}
	if !view.strides.is_null() {
		let stride0 = unsafe { *view.strides };
		if length > 1 && stride0 != view.itemsize {
			return Err(PyValueError::new_err(format!(
				"non-contiguous 1-D buffer (stride={stride0}, itemsize={}); rnx rejects strided or reversed buffers rather than copying",
				view.itemsize
			)));
		}
	}

	let owned = OwnedBuffer {
		buf: pinned,
		ty: actual,
		len: length,
	};
	let _ = owned.as_chunk()?;
	Ok(Some(owned))
}

#[cfg(test)]
mod tests {
	use super::*;

	#[test]
	fn pep3118_format_accepts_native_numeric_types() {
		assert_eq!(parse_pep3118_format("b", 1), Ok(ColumnType::I8));
		assert_eq!(parse_pep3118_format("h", 2), Ok(ColumnType::I16));
		assert_eq!(parse_pep3118_format("i", 4), Ok(ColumnType::I32));
		assert_eq!(parse_pep3118_format("l", 8), Ok(ColumnType::I64));
		assert_eq!(parse_pep3118_format("q", 8), Ok(ColumnType::I64));
		assert_eq!(parse_pep3118_format("=q", 8), Ok(ColumnType::I64));
		assert_eq!(parse_pep3118_format("@l", 8), Ok(ColumnType::I64));
		assert_eq!(parse_pep3118_format("B", 1), Ok(ColumnType::U8));
		assert_eq!(parse_pep3118_format("H", 2), Ok(ColumnType::U16));
		assert_eq!(parse_pep3118_format("I", 4), Ok(ColumnType::U32));
		assert_eq!(parse_pep3118_format("d", 8), Ok(ColumnType::F64));
		if cfg!(target_endian = "little") {
			assert_eq!(parse_pep3118_format("<q", 8), Ok(ColumnType::I64));
			assert_eq!(parse_pep3118_format("<d", 8), Ok(ColumnType::F64));
		}
	}

	#[test]
	fn pep3118_format_rejects_non_native_bool_and_unsupported() {
		if cfg!(target_endian = "little") {
			assert!(matches!(
				parse_pep3118_format(">h", 2),
				Err(FormatError::NonNativeEndian(_))
			));
			assert!(matches!(
				parse_pep3118_format(">i", 4),
				Err(FormatError::NonNativeEndian(_))
			));
			assert!(matches!(
				parse_pep3118_format(">q", 8),
				Err(FormatError::NonNativeEndian(_))
			));
			assert!(matches!(
				parse_pep3118_format(">d", 8),
				Err(FormatError::NonNativeEndian(_))
			));
			assert!(matches!(
				parse_pep3118_format("!i", 4),
				Err(FormatError::NonNativeEndian(_))
			));
		}
		assert_eq!(
			parse_pep3118_format("?", 1),
			Err(FormatError::BoolUnsupported)
		);
		assert!(matches!(
			parse_pep3118_format("f", 4),
			Err(FormatError::Unsupported(_))
		));
		assert!(matches!(
			parse_pep3118_format("Q", 8),
			Err(FormatError::Unsupported(_))
		));
		assert!(matches!(
			parse_pep3118_format("T{l:x:}", 8),
			Err(FormatError::Unsupported(_))
		));
	}

	#[test]
	fn pinned_buffer_address_and_self_pointers_survive_move() {
		// Simulate CPython's PyBuffer_FillInfo layout (shape = &view.len,
		// strides = &view.itemsize) and verify moving the Pin<Box<Py_buffer>>
		// into OwnedBuffer keeps the exact address and self-pointers valid.
		let data = [10u8, 20, 30, 40];
		let mut view = Box::pin(ffi::Py_buffer::new());
		let addr_before = {
			let v = unsafe { view.as_mut().get_unchecked_mut() };
			v.buf = data.as_ptr() as *mut std::ffi::c_void;
			v.len = data.len() as ffi::Py_ssize_t;
			v.itemsize = 1;
			v.readonly = 1;
			v.ndim = 1;
			v.shape = &raw mut v.len;
			v.strides = &raw mut v.itemsize;
			v as *const ffi::Py_buffer as usize
		};
		// obj is NULL, so PyBuffer_Release (if dropped) is a no-op; still test
		// via OwnedBuffer and clear obj=null before Drop.
		let pinned = PinnedBuffer { view };
		let owned = OwnedBuffer {
			buf: pinned,
			ty: ColumnType::U8,
			len: data.len(),
		};
		let v_after = owned.buf.as_ref();
		let addr_after = v_after as *const ffi::Py_buffer as usize;
		assert_eq!(addr_before, addr_after);
		assert_eq!(v_after.shape as *const _, &raw const v_after.len);
		assert_eq!(v_after.strides as *const _, &raw const v_after.itemsize);
		assert_eq!(unsafe { *v_after.shape }, 4);
		assert_eq!(unsafe { *v_after.strides }, 1);
		let chunk = owned.as_chunk().unwrap();
		assert!(matches!(
			chunk.values,
			rnx_core::column::ColumnSlice::U8(&[10, 20, 30, 40])
		));
		// Free the pinned Box directly without calling CPython PyBuffer_Release
		// (no initialized interpreter in pure Rust unit tests).
		let mut owned = std::mem::ManuallyDrop::new(owned);
		unsafe { std::ptr::drop_in_place(&mut owned.buf.view) };
	}
}
