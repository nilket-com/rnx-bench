//! Minimal Arrow C Data Interface and C Stream Interface implementation (no Arrow crate).
//!
//! Safety invariants enforced at the FFI boundary:
//! - Every imported ArrowSchema, ArrowArray and ArrowArrayStream is moved out of its
//!   PyCapsule into an RAII owner that invokes its `release` callback exactly once, on
//!   both success and error.
//! - Every borrowed value and validity buffer is validated for type, child/dictionary
//!   absence, buffer count, non-negative length/offset, overflow-checked bounds, and
//!   strict Rust alignment (unaligned buffers are rejected, never copied).
//! - Empty arrays (`length == 0`) and absent/null buffers are handled explicitly.
//! - Exported `Column` outputs transfer ownership via `Arc` + `ArrowArray::release`
//!   with zero copies.

use std::alloc::{Layout, alloc_zeroed};
use std::ffi::{CStr, c_char, c_int, c_void};
use std::mem::{align_of, size_of};
use std::ptr;
use std::sync::Arc;

use pyo3::exceptions::{
	PyMemoryError, PyNotImplementedError, PyRuntimeError, PyTypeError, PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyCapsule, PyTuple};
use rnx_core::column::{BitSlice, Chunk, ColumnSlice, ColumnType, ColumnValues, Output};

const ARROW_FLAG_NULLABLE: i64 = 2;

#[repr(C)]
pub struct ArrowSchema {
	pub format: *const c_char,
	pub name: *const c_char,
	pub metadata: *const c_char,
	pub flags: i64,
	pub n_children: i64,
	pub children: *mut *mut ArrowSchema,
	pub dictionary: *mut ArrowSchema,
	pub release: Option<unsafe extern "C" fn(*mut ArrowSchema)>,
	pub private_data: *mut c_void,
}

// Safety: C Data ArrowSchema is an immutable FFI descriptor released once on drop.
unsafe impl Send for ArrowSchema {}

impl ArrowSchema {
	pub const fn empty() -> Self {
		Self {
			format: ptr::null(),
			name: ptr::null(),
			metadata: ptr::null(),
			flags: 0,
			n_children: 0,
			children: ptr::null_mut(),
			dictionary: ptr::null_mut(),
			release: None,
			private_data: ptr::null_mut(),
		}
	}
}

#[repr(C)]
pub struct ArrowArray {
	pub length: i64,
	pub null_count: i64,
	pub offset: i64,
	pub n_buffers: i64,
	pub n_children: i64,
	pub buffers: *mut *const c_void,
	pub children: *mut *mut ArrowArray,
	pub dictionary: *mut ArrowArray,
	pub release: Option<unsafe extern "C" fn(*mut ArrowArray)>,
	pub private_data: *mut c_void,
}

// Safety: C Data ArrowArray owns immutable buffers released once on drop.
unsafe impl Send for ArrowArray {}

impl ArrowArray {
	pub const fn empty() -> Self {
		Self {
			length: 0,
			null_count: 0,
			offset: 0,
			n_buffers: 0,
			n_children: 0,
			buffers: ptr::null_mut(),
			children: ptr::null_mut(),
			dictionary: ptr::null_mut(),
			release: None,
			private_data: ptr::null_mut(),
		}
	}
}

#[repr(C)]
pub struct ArrowArrayStream {
	pub get_schema: Option<unsafe extern "C" fn(*mut ArrowArrayStream, *mut ArrowSchema) -> c_int>,
	pub get_next: Option<unsafe extern "C" fn(*mut ArrowArrayStream, *mut ArrowArray) -> c_int>,
	pub get_last_error: Option<unsafe extern "C" fn(*mut ArrowArrayStream) -> *const c_char>,
	pub release: Option<unsafe extern "C" fn(*mut ArrowArrayStream)>,
	pub private_data: *mut c_void,
}

impl ArrowArrayStream {
	pub const fn empty() -> Self {
		Self {
			get_schema: None,
			get_next: None,
			get_last_error: None,
			release: None,
			private_data: ptr::null_mut(),
		}
	}
}

pub struct OwnedSchema {
	raw: ArrowSchema,
}

// Safety: OwnedSchema holds an immutable C Data schema whose release callback is
// only invoked on drop after all borrows end.
unsafe impl Send for OwnedSchema {}

impl Drop for OwnedSchema {
	fn drop(&mut self) {
		if let Some(release) = self.raw.release {
			unsafe { release(&mut self.raw) };
		}
	}
}

pub struct OwnedArray {
	raw: ArrowArray,
}

// Safety: OwnedArray owns immutable Arrow buffers exported via C Data Interface
// and is released once on drop after all borrows end.
unsafe impl Send for OwnedArray {}

impl Drop for OwnedArray {
	fn drop(&mut self) {
		if let Some(release) = self.raw.release {
			unsafe { release(&mut self.raw) };
		}
	}
}

struct OwnedStream {
	raw: ArrowArrayStream,
}

impl Drop for OwnedStream {
	fn drop(&mut self) {
		if let Some(release) = self.raw.release {
			unsafe { release(&mut self.raw) };
		}
	}
}

impl OwnedStream {
	fn last_error(&mut self) -> String {
		let Some(f) = self.raw.get_last_error else {
			return "stream error (no get_last_error callback)".to_string();
		};
		let ptr = unsafe { f(&mut self.raw) };
		if ptr.is_null() {
			"stream error".to_string()
		} else {
			unsafe { CStr::from_ptr(ptr) }
				.to_string_lossy()
				.into_owned()
		}
	}

	fn get_schema(&mut self) -> PyResult<OwnedSchema> {
		let f = self
			.raw
			.get_schema
			.ok_or_else(|| PyValueError::new_err("ArrowArrayStream has null get_schema"))?;
		let mut schema = ArrowSchema::empty();
		let rc = unsafe { f(&mut self.raw, &mut schema) };
		if rc != 0 {
			return Err(PyRuntimeError::new_err(format!(
				"ArrowArrayStream::get_schema failed (code {rc}): {}",
				self.last_error()
			)));
		}
		if schema.release.is_none() {
			return Err(PyValueError::new_err(
				"ArrowArrayStream::get_schema returned a released schema",
			));
		}
		Ok(OwnedSchema { raw: schema })
	}

	fn get_next(&mut self) -> PyResult<Option<OwnedArray>> {
		let f = self
			.raw
			.get_next
			.ok_or_else(|| PyValueError::new_err("ArrowArrayStream has null get_next"))?;
		let mut array = ArrowArray::empty();
		let rc = unsafe { f(&mut self.raw, &mut array) };
		if rc != 0 {
			return Err(PyRuntimeError::new_err(format!(
				"ArrowArrayStream::get_next failed (code {rc}): {}",
				self.last_error()
			)));
		}
		if array.release.is_none() {
			Ok(None)
		} else {
			Ok(Some(OwnedArray { raw: array }))
		}
	}
}

fn take_capsule<T>(
	obj: &Bound<'_, PyAny>,
	expected_name: &'static CStr,
	empty: T,
	is_released: impl FnOnce(&T) -> bool,
) -> PyResult<T> {
	let cap = obj.downcast::<PyCapsule>().map_err(|_| {
		PyTypeError::new_err(format!(
			"expected PyCapsule({}), got {}",
			expected_name.to_string_lossy(),
			obj.get_type()
				.name()
				.map(|n| n.to_string())
				.unwrap_or_default()
		))
	})?;
	let actual_name = cap
		.name()
		.map_err(|e| PyTypeError::new_err(format!("failed to read Arrow PyCapsule name: {e}")))?;
	if actual_name != Some(expected_name) {
		return Err(PyTypeError::new_err(format!(
			"expected Arrow PyCapsule({}), got {:?}",
			expected_name.to_string_lossy(),
			actual_name.map(|n| n.to_string_lossy().into_owned())
		)));
	}
	#[allow(deprecated)]
	let ptr = cap.pointer() as *mut T;
	if ptr.is_null() {
		return Err(PyValueError::new_err("Arrow PyCapsule has null pointer"));
	}
	let raw = unsafe { ptr::replace(ptr, empty) };
	if is_released(&raw) {
		return Err(PyValueError::new_err(format!(
			"Arrow capsule ({}) was already released",
			expected_name.to_string_lossy()
		)));
	}
	Ok(raw)
}

fn parse_schema_type(schema: &ArrowSchema) -> PyResult<ColumnType> {
	if schema.format.is_null() {
		return Err(PyValueError::new_err("ArrowSchema has null format"));
	}
	if schema.n_children != 0 {
		return Err(PyTypeError::new_err(
			"unsupported Arrow schema: nested/struct arrays and RecordBatches are not primitive columns",
		));
	}
	if !schema.dictionary.is_null() {
		return Err(PyTypeError::new_err(
			"unsupported Arrow schema: dictionary-encoded arrays are not supported",
		));
	}
	let fmt = unsafe { CStr::from_ptr(schema.format) }
		.to_str()
		.map_err(|_| PyValueError::new_err("ArrowSchema format is not valid UTF-8"))?;
	match fmt {
		"c" => Ok(ColumnType::I8),
		"s" => Ok(ColumnType::I16),
		"i" => Ok(ColumnType::I32),
		"C" => Ok(ColumnType::U8),
		"S" => Ok(ColumnType::U16),
		"I" => Ok(ColumnType::U32),
		"l" => Ok(ColumnType::I64),
		"g" => Ok(ColumnType::F64),
		"b" => Ok(ColumnType::Bool),
		other => Err(PyTypeError::new_err(format!(
			"unsupported Arrow column format {other:?}; expected primitive i8/i16/i32/u8/u16/u32/i64/f64/bool"
		))),
	}
}

/// Validated, sliceable bit-packed view over an immutable Arrow bitmap.
///
/// Mirrors `rnx::column::BitSlice` while keeping `bytes`, `offset`, and `len`
/// accessible so multi-core morsel execution can zero-copy sub-slice arbitrary
/// row ranges without copying bitmaps or modifying `rnx`.
#[derive(Clone, Copy, Debug)]
pub struct BorrowedBitSlice<'a> {
	pub bytes: &'a [u8],
	pub offset: usize,
	pub len: usize,
}

impl<'a> BorrowedBitSlice<'a> {
	pub const fn empty() -> Self {
		Self {
			bytes: &[],
			offset: 0,
			len: 0,
		}
	}

	pub fn to_rnx(self) -> BitSlice<'a> {
		BitSlice::new(self.bytes, self.offset, self.len).expect("validated BorrowedBitSlice")
	}

	pub fn subslice(self, start: usize, len: usize) -> Self {
		assert!(
			start.checked_add(len).is_some_and(|end| end <= self.len),
			"BorrowedBitSlice::subslice out of bounds"
		);
		if len == 0 {
			return Self::empty();
		}
		let total_offset = self.offset + start;
		let byte_start = total_offset / 8;
		let bit_offset = total_offset % 8;
		let byte_len = (bit_offset + len).div_ceil(8);
		Self {
			bytes: &self.bytes[byte_start..byte_start + byte_len],
			offset: bit_offset,
			len,
		}
	}
}

/// Validated, sliceable typed values view over an immutable column chunk.
#[derive(Clone, Copy)]
pub enum BorrowedValues<'a> {
	I8(&'a [i8]),
	I16(&'a [i16]),
	I32(&'a [i32]),
	U8(&'a [u8]),
	U16(&'a [u16]),
	U32(&'a [u32]),
	I64(&'a [i64]),
	F64(&'a [f64]),
	Bool(BorrowedBitSlice<'a>),
}

impl<'a> BorrowedValues<'a> {
	pub fn len(&self) -> usize {
		match self {
			Self::I8(s) => s.len(),
			Self::I16(s) => s.len(),
			Self::I32(s) => s.len(),
			Self::U8(s) => s.len(),
			Self::U16(s) => s.len(),
			Self::U32(s) => s.len(),
			Self::I64(s) => s.len(),
			Self::F64(s) => s.len(),
			Self::Bool(b) => b.len,
		}
	}

	pub fn to_rnx(self) -> ColumnSlice<'a> {
		match self {
			Self::I8(s) => ColumnSlice::I8(s),
			Self::I16(s) => ColumnSlice::I16(s),
			Self::I32(s) => ColumnSlice::I32(s),
			Self::U8(s) => ColumnSlice::U8(s),
			Self::U16(s) => ColumnSlice::U16(s),
			Self::U32(s) => ColumnSlice::U32(s),
			Self::I64(s) => ColumnSlice::I64(s),
			Self::F64(s) => ColumnSlice::F64(s),
			Self::Bool(b) => ColumnSlice::Bool(b.to_rnx()),
		}
	}

	pub fn subslice(self, start: usize, len: usize) -> ColumnSlice<'a> {
		let end = start + len;
		match self {
			Self::I8(s) => ColumnSlice::I8(&s[start..end]),
			Self::I16(s) => ColumnSlice::I16(&s[start..end]),
			Self::I32(s) => ColumnSlice::I32(&s[start..end]),
			Self::U8(s) => ColumnSlice::U8(&s[start..end]),
			Self::U16(s) => ColumnSlice::U16(&s[start..end]),
			Self::U32(s) => ColumnSlice::U32(&s[start..end]),
			Self::I64(s) => ColumnSlice::I64(&s[start..end]),
			Self::F64(s) => ColumnSlice::F64(&s[start..end]),
			Self::Bool(b) => ColumnSlice::Bool(b.subslice(start, len).to_rnx()),
		}
	}
}

/// Validated, sliceable immutable column chunk.
#[derive(Clone, Copy)]
pub struct BorrowedChunk<'a> {
	pub values: BorrowedValues<'a>,
	pub validity: Option<BorrowedBitSlice<'a>>,
}

impl<'a> BorrowedChunk<'a> {
	pub fn len(&self) -> usize {
		self.values.len()
	}

	pub fn to_rnx(self) -> Chunk<'a> {
		Chunk {
			values: self.values.to_rnx(),
			validity: self.validity.map(BorrowedBitSlice::to_rnx),
		}
	}

	pub fn subslice(self, start: usize, len: usize) -> Chunk<'a> {
		Chunk {
			values: self.values.subslice(start, len),
			validity: self.validity.map(|v| v.subslice(start, len).to_rnx()),
		}
	}
}

/// Imported column owner (Arrow C Data/Stream or dense 1-D Python buffer)
/// held alive in the GIL-held outer scope across `Kernel::map`.
pub enum ImportedColumn {
	Arrow {
		_schema: OwnedSchema,
		arrays: Vec<OwnedArray>,
		ty: ColumnType,
	},
	Buffer(crate::buffer::OwnedBuffer),
}

impl ImportedColumn {
	/// Borrow all chunks as sliceable `BorrowedChunk<'_>` views without copying.
	pub fn as_borrowed_chunks(&self) -> PyResult<Vec<BorrowedChunk<'_>>> {
		match self {
			Self::Arrow { arrays, ty, .. } => {
				let mut out = Vec::new();
				out.try_reserve_exact(arrays.len()).map_err(|_| {
					PyMemoryError::new_err("failed to allocate borrowed chunk descriptors")
				})?;
				for owned in arrays {
					out.push(validate_and_borrow(&owned.raw, *ty)?);
				}
				Ok(out)
			}
			Self::Buffer(buf) => {
				let mut out = Vec::new();
				out.try_reserve_exact(1).map_err(|_| {
					PyMemoryError::new_err("failed to allocate borrowed chunk descriptor")
				})?;
				out.push(buf.as_borrowed_chunk()?);
				Ok(out)
			}
		}
	}

	/// Extra heap-owned descriptor bytes held by this column owner.
	pub fn owned_metadata_bytes(&self) -> usize {
		match self {
			Self::Arrow { arrays, .. } => arrays.capacity().saturating_mul(size_of::<OwnedArray>()),
			Self::Buffer(_) => crate::buffer::OwnedBuffer::heap_metadata_bytes(),
		}
	}
}

/// Borrow an immutable typed slice `[offset .. offset + length)` from an FFI buffer.
///
/// # Safety
/// When `length > 0`:
/// - `base` must point to a live, single allocated object containing at least
///   `(offset + length) * size_of::<T>()` initialized bytes valid for reads of `T`.
/// - The memory must remain immutable and live for the entire returned lifetime `'a`
///   (callers must tie `'a` to the RAII owner keeping the FFI buffer alive).
pub(crate) unsafe fn borrow_typed_slice<'a, T>(
	base: *const c_void,
	offset: usize,
	length: usize,
	label: &str,
) -> PyResult<&'a [T]> {
	if length == 0 {
		return Ok(&[]);
	}
	if base.is_null() {
		return Err(PyValueError::new_err(format!(
			"ArrowArray has null value buffer for non-empty {label} array (length={length})"
		)));
	}
	let elem_size = size_of::<T>();
	let byte_offset = offset
		.checked_mul(elem_size)
		.ok_or_else(|| PyValueError::new_err("ArrowArray offset byte overflow"))?;
	let end_bytes = offset
		.checked_add(length)
		.and_then(|n| n.checked_mul(elem_size))
		.ok_or_else(|| PyValueError::new_err("ArrowArray length byte overflow"))?;
	if end_bytes > isize::MAX as usize {
		return Err(PyValueError::new_err(
			"ArrowArray byte extent exceeds isize::MAX",
		));
	}
	// SAFETY: `end_bytes <= isize::MAX` and caller guarantees `base` spans at least `end_bytes`.
	let ptr = unsafe { (base as *const u8).add(byte_offset) };
	let align = align_of::<T>();
	if !(ptr as usize).is_multiple_of(align) {
		return Err(PyValueError::new_err(format!(
			"unaligned Arrow {label} value buffer (ptr={ptr:p}, required alignment={align}); rnx rejects unaligned buffers rather than copying"
		)));
	}
	// SAFETY: `ptr` is non-null, properly aligned for `T`, and valid/immutable for `length`
	// elements of `T` over `'a` per caller contract.
	Ok(unsafe { std::slice::from_raw_parts(ptr as *const T, length) })
}

/// Borrow an immutable Arrow bit-packed bitmap `[offset .. offset + length)`.
///
/// # Safety
/// When `length > 0`:
/// - `base` must point to a live, single allocated object containing at least
///   `ceil((offset + length) / 8)` initialized bytes.
/// - The memory must remain immutable and live for the entire returned lifetime `'a`
///   (callers must tie `'a` to the RAII `OwnedArray` keeping the buffer alive).
unsafe fn borrow_bit_slice<'a>(
	base: *const c_void,
	offset: usize,
	length: usize,
	label: &str,
) -> PyResult<BorrowedBitSlice<'a>> {
	if length == 0 {
		return Ok(BorrowedBitSlice::empty());
	}
	if base.is_null() {
		return Err(PyValueError::new_err(format!(
			"ArrowArray has null {label} bitmap for non-empty array (length={length})"
		)));
	}
	let total_bits = offset
		.checked_add(length)
		.ok_or_else(|| PyValueError::new_err("ArrowArray bit length overflow"))?;
	let byte_len = total_bits.div_ceil(8);
	if byte_len > isize::MAX as usize {
		return Err(PyValueError::new_err(
			"ArrowArray bitmap byte extent exceeds isize::MAX",
		));
	}
	let byte_offset = offset / 8;
	let bit_offset = offset % 8;
	let slice_bytes = byte_len
		.checked_sub(byte_offset)
		.ok_or_else(|| PyValueError::new_err("ArrowArray bit offset underflow"))?;
	// SAFETY: `byte_offset <= byte_len <= isize::MAX` and caller guarantees `base` spans `byte_len`.
	let ptr = unsafe { (base as *const u8).add(byte_offset) };
	// SAFETY: `ptr` is non-null and valid/immutable for `slice_bytes` over `'a` per caller contract.
	let bytes = unsafe { std::slice::from_raw_parts(ptr, slice_bytes) };
	let _ = BitSlice::new(bytes, bit_offset, length)
		.map_err(|_| PyValueError::new_err(format!("invalid Arrow {label} BitSlice")))?;
	Ok(BorrowedBitSlice {
		bytes,
		offset: bit_offset,
		len: length,
	})
}

/// Fallibly allocate a zero-initialized `Vec<T>` backed by `alloc_zeroed` (`calloc`).
///
/// Returns `Err` instead of aborting on layout overflow or allocation failure,
/// while letting the OS hand out demand-paged zero pages so worker threads fault
/// disjoint morsels in parallel without a single-threaded `memset`.
///
/// # Safety
/// All-zero bytes must be a valid bit pattern for `T`, and `size_of::<T>() > 0`.
unsafe fn try_alloc_zeroed_pod<T>(len: usize, label: &'static str) -> Result<Vec<T>, &'static str> {
	if len == 0 {
		return Ok(Vec::new());
	}
	let layout = Layout::array::<T>(len).map_err(|_| label)?;
	// SAFETY: `len > 0` and `size_of::<T>() > 0`, so `layout.size() > 0`.
	let ptr = unsafe { alloc_zeroed(layout) };
	if ptr.is_null() {
		return Err(label);
	}
	// SAFETY: `ptr` was allocated with the global allocator using `Layout::array::<T>(len)`,
	// all `len` elements are zero-initialized (valid for `T`), and `Vec` will free with the
	// matching layout.
	Ok(unsafe { Vec::from_raw_parts(ptr as *mut T, len, len) })
}

pub(crate) fn try_alloc_zeroed_i64(len: usize) -> Result<Vec<i64>, &'static str> {
	// SAFETY: all-zero bytes represent `0i64` and `size_of::<i64>() == 8 > 0`.
	unsafe { try_alloc_zeroed_pod(len, "failed to allocate i64 output buffer") }
}

pub(crate) fn try_alloc_zeroed_f64(len: usize) -> Result<Vec<f64>, &'static str> {
	// SAFETY: all-zero bytes represent `+0.0f64` and `size_of::<f64>() == 8 > 0`.
	unsafe { try_alloc_zeroed_pod(len, "failed to allocate f64 output buffer") }
}

pub(crate) fn try_alloc_zeroed_u8(len: usize) -> Result<Vec<u8>, &'static str> {
	// SAFETY: all-zero bytes represent `0u8` and `size_of::<u8>() == 1 > 0`.
	unsafe { try_alloc_zeroed_pod(len, "failed to allocate byte output buffer") }
}

fn validate_and_borrow<'a>(array: &'a ArrowArray, ty: ColumnType) -> PyResult<BorrowedChunk<'a>> {
	if array.n_children != 0 {
		return Err(PyTypeError::new_err(
			"unsupported ArrowArray: child arrays are not supported for primitive columns",
		));
	}
	if !array.dictionary.is_null() {
		return Err(PyTypeError::new_err(
			"unsupported ArrowArray: dictionary arrays are not supported",
		));
	}
	if array.length < 0 {
		return Err(PyValueError::new_err(format!(
			"invalid ArrowArray negative length {}",
			array.length
		)));
	}
	if array.offset < 0 {
		return Err(PyValueError::new_err(format!(
			"invalid ArrowArray negative offset {}",
			array.offset
		)));
	}
	if array.null_count < -1 || (array.null_count >= 0 && array.null_count > array.length) {
		return Err(PyValueError::new_err(format!(
			"invalid ArrowArray null_count {} for length {}",
			array.null_count, array.length
		)));
	}
	if array.n_buffers != 2 {
		return Err(PyValueError::new_err(format!(
			"invalid ArrowArray n_buffers={} (expected 2 for primitive/bool layout)",
			array.n_buffers
		)));
	}
	if array.buffers.is_null() {
		return Err(PyValueError::new_err(
			"invalid ArrowArray: buffers pointer is null",
		));
	}
	let length = usize::try_from(array.length)
		.map_err(|_| PyValueError::new_err("ArrowArray length exceeds usize"))?;
	let offset = usize::try_from(array.offset)
		.map_err(|_| PyValueError::new_err("ArrowArray offset exceeds usize"))?;
	let buffers = unsafe { std::slice::from_raw_parts(array.buffers, 2) };
	let validity_ptr = buffers[0];
	let values_ptr = buffers[1];

	// SAFETY: Returned borrows are tied to `array: &'a ArrowArray`, which stays owned and
	// unreleased in `ImportedColumn` for `'a`. Under the Arrow C Data Interface contract,
	// exported buffers are initialized, readable, and immutable until `release` runs.
	let validity = if length == 0 {
		None
	} else if validity_ptr.is_null() {
		if array.null_count != 0 {
			return Err(PyValueError::new_err(format!(
				"invalid ArrowArray: null validity bitmap with null_count={}",
				array.null_count
			)));
		}
		None
	} else {
		Some(unsafe { borrow_bit_slice(validity_ptr, offset, length, "validity") }?)
	};

	let values = match ty {
		ColumnType::I8 => BorrowedValues::I8(unsafe {
			borrow_typed_slice::<i8>(values_ptr, offset, length, "i8")
		}?),
		ColumnType::I16 => BorrowedValues::I16(unsafe {
			borrow_typed_slice::<i16>(values_ptr, offset, length, "i16")
		}?),
		ColumnType::I32 => BorrowedValues::I32(unsafe {
			borrow_typed_slice::<i32>(values_ptr, offset, length, "i32")
		}?),
		ColumnType::U8 => BorrowedValues::U8(unsafe {
			borrow_typed_slice::<u8>(values_ptr, offset, length, "u8")
		}?),
		ColumnType::U16 => BorrowedValues::U16(unsafe {
			borrow_typed_slice::<u16>(values_ptr, offset, length, "u16")
		}?),
		ColumnType::U32 => BorrowedValues::U32(unsafe {
			borrow_typed_slice::<u32>(values_ptr, offset, length, "u32")
		}?),
		ColumnType::I64 => BorrowedValues::I64(unsafe {
			borrow_typed_slice::<i64>(values_ptr, offset, length, "i64")
		}?),
		ColumnType::F64 => BorrowedValues::F64(unsafe {
			borrow_typed_slice::<f64>(values_ptr, offset, length, "f64")
		}?),
		ColumnType::Bool => {
			BorrowedValues::Bool(unsafe { borrow_bit_slice(values_ptr, offset, length, "bool") }?)
		}
	};

	Ok(BorrowedChunk { values, validity })
}

/// Import a column via `__arrow_c_array__`, `__arrow_c_stream__` (0..N primitive chunks),
/// or the Python buffer protocol, bounding descriptor growth against `remaining_descriptor_bytes`.
pub fn import_column(
	obj: &Bound<'_, PyAny>,
	expected: ColumnType,
	remaining_descriptor_bytes: &mut usize,
) -> PyResult<ImportedColumn> {
	if obj.hasattr("__arrow_c_array__")? {
		let pair = obj.call_method0("__arrow_c_array__")?;
		let tuple = pair.downcast::<PyTuple>().map_err(|_| {
			PyTypeError::new_err("__arrow_c_array__ must return a (schema, array) tuple")
		})?;
		if tuple.len() != 2 {
			return Err(PyTypeError::new_err(
				"__arrow_c_array__ must return a 2-tuple (schema, array)",
			));
		}
		let schema = OwnedSchema {
			raw: take_capsule(
				&tuple.get_item(0)?,
				c"arrow_schema",
				ArrowSchema::empty(),
				|s| s.release.is_none(),
			)?,
		};
		let array = OwnedArray {
			raw: take_capsule(
				&tuple.get_item(1)?,
				c"arrow_array",
				ArrowArray::empty(),
				|a| a.release.is_none(),
			)?,
		};
		let actual = parse_schema_type(&schema.raw)?;
		if actual != expected {
			return Err(PyTypeError::new_err(format!(
				"column type mismatch: kernel expects {expected:?}, got {actual:?}"
			)));
		}
		let chunk_desc = size_of::<BorrowedChunk<'_>>().saturating_add(size_of::<usize>());
		let needed_bytes = size_of::<OwnedArray>().saturating_add(chunk_desc);
		if needed_bytes > *remaining_descriptor_bytes {
			return Err(PyMemoryError::new_err(
				"column descriptor metadata exceeds kernel byte budget during import",
			));
		}
		let mut arrays = Vec::new();
		arrays
			.try_reserve_exact(1)
			.map_err(|_| PyMemoryError::new_err("failed to allocate column descriptor storage"))?;
		arrays.push(array);
		let actual_desc = arrays
			.capacity()
			.saturating_mul(size_of::<OwnedArray>())
			.saturating_add(chunk_desc);
		*remaining_descriptor_bytes = remaining_descriptor_bytes
			.checked_sub(actual_desc)
			.ok_or_else(|| {
				PyMemoryError::new_err(
					"column descriptor metadata exceeds kernel byte budget during import",
				)
			})?;
		let imported = ImportedColumn::Arrow {
			_schema: schema,
			arrays,
			ty: actual,
		};
		let _ = imported.as_borrowed_chunks()?;
		return Ok(imported);
	}

	if obj.hasattr("__arrow_c_stream__")? {
		let cap = obj.call_method0("__arrow_c_stream__")?;
		let mut stream = OwnedStream {
			raw: take_capsule(
				&cap,
				c"arrow_array_stream",
				ArrowArrayStream::empty(),
				|s| s.release.is_none(),
			)?,
		};
		let schema = stream.get_schema()?;
		let actual = parse_schema_type(&schema.raw)?;
		if actual != expected {
			return Err(PyTypeError::new_err(format!(
				"column type mismatch: kernel expects {expected:?}, got {actual:?}"
			)));
		}
		let chunk_desc = size_of::<BorrowedChunk<'_>>().saturating_add(size_of::<usize>());
		let per_chunk_min = size_of::<OwnedArray>().saturating_add(chunk_desc);
		let max_chunks = *remaining_descriptor_bytes / per_chunk_min;
		let mut arrays: Vec<OwnedArray> = Vec::new();
		while let Some(array) = stream.get_next()? {
			let next_len = arrays.len().saturating_add(1);
			// Enforce descriptor budget BEFORE growing `arrays` so capacity never exceeds
			// `*remaining_descriptor_bytes`; `array`'s RAII Drop releases it on early error.
			if next_len > max_chunks {
				return Err(PyMemoryError::new_err(
					"Arrow stream descriptor metadata exceeds kernel byte budget during import",
				));
			}
			if arrays.len() == arrays.capacity() {
				let want_cap = arrays.capacity().saturating_mul(2).max(4).min(max_chunks);
				let add = want_cap.saturating_sub(arrays.len());
				arrays.try_reserve_exact(add).map_err(|_| {
					PyMemoryError::new_err("failed to allocate Arrow stream descriptor storage")
				})?;
			}
			let projected_desc = arrays
				.capacity()
				.saturating_mul(size_of::<OwnedArray>())
				.saturating_add(next_len.saturating_mul(chunk_desc));
			if projected_desc > *remaining_descriptor_bytes {
				return Err(PyMemoryError::new_err(
					"Arrow stream descriptor metadata exceeds kernel byte budget during import",
				));
			}
			let _ = validate_and_borrow(&array.raw, actual)?;
			arrays.push(array);
		}
		let final_desc = arrays
			.capacity()
			.saturating_mul(size_of::<OwnedArray>())
			.saturating_add(arrays.len().saturating_mul(chunk_desc));
		*remaining_descriptor_bytes = remaining_descriptor_bytes.saturating_sub(final_desc);
		return Ok(ImportedColumn::Arrow {
			_schema: schema,
			arrays,
			ty: actual,
		});
	}

	let chunk_desc = size_of::<BorrowedChunk<'_>>().saturating_add(size_of::<usize>());
	let buf_desc_bytes =
		crate::buffer::OwnedBuffer::heap_metadata_bytes().saturating_add(chunk_desc);
	if buf_desc_bytes > *remaining_descriptor_bytes {
		return Err(PyMemoryError::new_err(
			"buffer descriptor metadata exceeds kernel byte budget during import",
		));
	}
	if let Some(buf) = crate::buffer::import_buffer(obj, expected)? {
		*remaining_descriptor_bytes = remaining_descriptor_bytes.saturating_sub(buf_desc_bytes);
		return Ok(ImportedColumn::Buffer(buf));
	}

	Err(PyTypeError::new_err(format!(
		"object of type {} does not implement __arrow_c_array__, __arrow_c_stream__, or the Python buffer protocol",
		obj.get_type()
			.name()
			.map(|n| n.to_string())
			.unwrap_or_default()
	)))
}

struct ExportedColumn {
	ty: ColumnType,
	values: ColumnValues,
	validity: Option<Vec<u8>>,
	len: usize,
	null_count: usize,
}

fn count_nulls(validity: &[u8], len: usize) -> usize {
	let full_bytes = len / 8;
	let rem_bits = len % 8;
	let mut valid = 0usize;
	for &b in &validity[..full_bytes] {
		valid += b.count_ones() as usize;
	}
	if rem_bits != 0 {
		let mask = (1u8 << rem_bits) - 1;
		valid += (validity[full_bytes] & mask).count_ones() as usize;
	}
	len - valid
}

fn format_for_output(ty: ColumnType) -> &'static CStr {
	match ty {
		ColumnType::I64 => c"l",
		ColumnType::F64 => c"g",
		ColumnType::Bool => c"b",
		_ => unreachable!("verified wide output"),
	}
}

pub fn dtype_name(ty: ColumnType) -> &'static str {
	match ty {
		ColumnType::I8 => "i8",
		ColumnType::I16 => "i16",
		ColumnType::I32 => "i32",
		ColumnType::U8 => "u8",
		ColumnType::U16 => "u16",
		ColumnType::U32 => "u32",
		ColumnType::I64 => "i64",
		ColumnType::F64 => "f64",
		ColumnType::Bool => "bool",
	}
}

struct ExportArrayPrivate {
	_owner: Arc<ExportedColumn>,
	buffers: [*const c_void; 2],
}

unsafe extern "C" fn release_exported_schema(schema: *mut ArrowSchema) {
	if schema.is_null() {
		return;
	}
	let s = unsafe { &mut *schema };
	s.release = None;
}

unsafe extern "C" fn release_exported_array(array: *mut ArrowArray) {
	if array.is_null() {
		return;
	}
	let a = unsafe { &mut *array };
	if !a.private_data.is_null() {
		let private = a.private_data as *mut ExportArrayPrivate;
		a.private_data = ptr::null_mut();
		a.buffers = ptr::null_mut();
		drop(unsafe { Box::from_raw(private) });
	}
	a.release = None;
}

/// Owned Arrow column returned by `Kernel.__call__`. Exports `__arrow_c_array__` with zero copies.
#[pyclass(name = "Column", frozen)]
pub struct PyColumn {
	inner: Arc<ExportedColumn>,
}

impl PyColumn {
	pub fn from_output(ty: ColumnType, output: Output) -> Self {
		Self::from_parts(ty, output.values, output.validity, output.len)
	}

	pub fn from_parts(
		ty: ColumnType,
		values: ColumnValues,
		validity: Option<Vec<u8>>,
		len: usize,
	) -> Self {
		let null_count = match &validity {
			Some(bits) if len > 0 => count_nulls(bits, len),
			_ => 0,
		};
		Self {
			inner: Arc::new(ExportedColumn {
				ty,
				values,
				validity,
				len,
				null_count,
			}),
		}
	}
}

#[pymethods]
impl PyColumn {
	fn __len__(&self) -> usize {
		self.inner.len
	}

	#[getter]
	fn dtype(&self) -> &'static str {
		dtype_name(self.inner.ty)
	}

	#[pyo3(signature = (requested_schema=None))]
	fn __arrow_c_array__<'py>(
		&self,
		py: Python<'py>,
		requested_schema: Option<&Bound<'py, PyAny>>,
	) -> PyResult<Bound<'py, PyTuple>> {
		if requested_schema.is_some() {
			return Err(PyNotImplementedError::new_err(
				"requested_schema casting is not supported on rnx.Column.__arrow_c_array__",
			));
		}

		let length = i64::try_from(self.inner.len)
			.map_err(|_| PyValueError::new_err("output length exceeds i64"))?;
		let null_count = i64::try_from(self.inner.null_count)
			.map_err(|_| PyValueError::new_err("output null_count exceeds i64"))?;

		let schema = ArrowSchema {
			format: format_for_output(self.inner.ty).as_ptr(),
			name: c"".as_ptr(),
			metadata: ptr::null(),
			flags: ARROW_FLAG_NULLABLE,
			n_children: 0,
			children: ptr::null_mut(),
			dictionary: ptr::null_mut(),
			release: Some(release_exported_schema),
			private_data: ptr::null_mut(),
		};
		let schema_cap = PyCapsule::new_with_destructor(
			py,
			schema,
			Some(c"arrow_schema".to_owned()),
			|mut s: ArrowSchema, _| {
				if let Some(release) = s.release {
					unsafe { release(&mut s) };
				}
			},
		)?;

		let array_cap =
			build_exported_array_capsule(Arc::clone(&self.inner), length, null_count, |array| {
				PyCapsule::new_with_destructor(
					py,
					array,
					Some(c"arrow_array".to_owned()),
					|mut a: ArrowArray, _| {
						if let Some(release) = a.release {
							unsafe { release(&mut a) };
						}
					},
				)
			})?;

		PyTuple::new(py, [schema_cap.into_any(), array_cap.into_any()])
	}
}

/// Rollback guard reclaiming `ExportArrayPrivate` if capsule creation fails
/// before ownership transfers to the `PyCapsule` destructor.
struct ExportPrivateGuard(*mut ExportArrayPrivate);

impl ExportPrivateGuard {
	fn disarm(self) {
		std::mem::forget(self);
	}
}

impl Drop for ExportPrivateGuard {
	fn drop(&mut self) {
		unsafe { drop(Box::from_raw(self.0)) };
	}
}

fn build_exported_array_capsule<T, E, F>(
	owner: Arc<ExportedColumn>,
	length: i64,
	null_count: i64,
	make_capsule: F,
) -> Result<T, E>
where
	F: FnOnce(ArrowArray) -> Result<T, E>,
{
	let validity_ptr = match &owner.validity {
		Some(bits) if owner.len > 0 => bits.as_ptr() as *const c_void,
		_ => ptr::null(),
	};
	let values_ptr = if owner.len == 0 {
		ptr::null()
	} else {
		match &owner.values {
			ColumnValues::I64(v) => v.as_ptr() as *const c_void,
			ColumnValues::F64(v) => v.as_ptr() as *const c_void,
			ColumnValues::Bool(v) => v.as_ptr() as *const c_void,
		}
	};

	let private = Box::new(ExportArrayPrivate {
		_owner: owner,
		buffers: [validity_ptr, values_ptr],
	});
	let guard = ExportPrivateGuard(Box::into_raw(private));
	// Derive buffers_ptr from the raw pointer after into_raw so moving the Box
	// never invalidates the pointer under Rust aliasing rules.
	let buffers_ptr = unsafe { (*guard.0).buffers.as_mut_ptr() };

	let array = ArrowArray {
		length,
		null_count,
		offset: 0,
		n_buffers: 2,
		n_children: 0,
		buffers: buffers_ptr,
		children: ptr::null_mut(),
		dictionary: ptr::null_mut(),
		release: Some(release_exported_array),
		private_data: guard.0 as *mut c_void,
	};
	let cap = make_capsule(array)?;
	guard.disarm();
	Ok(cap)
}

#[cfg(test)]
mod tests {
	use super::*;

	#[test]
	fn export_capsule_creation_error_reclaims_private_and_arc() {
		let owner = Arc::new(ExportedColumn {
			ty: ColumnType::I64,
			values: ColumnValues::I64(vec![10, 20, 30]),
			validity: None,
			len: 3,
			null_count: 0,
		});
		assert_eq!(Arc::strong_count(&owner), 1);

		let res: Result<(), &'static str> =
			build_exported_array_capsule(Arc::clone(&owner), 3, 0, |arr| {
				assert_eq!(Arc::strong_count(&owner), 2);
				assert!(arr.release.is_some());
				assert!(!arr.private_data.is_null());
				Err("injected PyCapsule_New failure")
			});
		assert_eq!(res, Err("injected PyCapsule_New failure"));
		assert_eq!(Arc::strong_count(&owner), 1);
	}

	#[test]
	fn export_capsule_success_releases_arc_via_release_callback() {
		let owner = Arc::new(ExportedColumn {
			ty: ColumnType::I64,
			values: ColumnValues::I64(vec![10, 20, 30]),
			validity: None,
			len: 3,
			null_count: 0,
		});
		assert_eq!(Arc::strong_count(&owner), 1);

		let mut arr = build_exported_array_capsule(Arc::clone(&owner), 3, 0, Ok::<_, ()>).unwrap();
		assert_eq!(Arc::strong_count(&owner), 2);
		let release = arr.release.expect("release callback live on entry");
		unsafe { release(&mut arr) };
		assert!(arr.release.is_none());
		assert_eq!(Arc::strong_count(&owner), 1);
	}

	#[test]
	fn try_alloc_zeroed_handles_empty_valid_and_overflow() {
		assert!(try_alloc_zeroed_i64(0).unwrap().is_empty());
		assert!(try_alloc_zeroed_f64(0).unwrap().is_empty());
		assert!(try_alloc_zeroed_u8(0).unwrap().is_empty());

		let vi = try_alloc_zeroed_i64(16).unwrap();
		assert_eq!(vi.len(), 16);
		assert!(vi.iter().all(|&x| x == 0));

		let vf = try_alloc_zeroed_f64(16).unwrap();
		assert_eq!(vf.len(), 16);
		assert!(vf.iter().all(|&x| x.to_bits() == 0));

		let vb = try_alloc_zeroed_u8(16).unwrap();
		assert_eq!(vb.len(), 16);
		assert!(vb.iter().all(|&x| x == 0));

		assert!(try_alloc_zeroed_i64(usize::MAX).is_err());
		assert!(try_alloc_zeroed_f64(usize::MAX).is_err());
		assert!(try_alloc_zeroed_u8(usize::MAX).is_err());
	}
}
