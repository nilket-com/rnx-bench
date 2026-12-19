//! Python interface to `rnx::column` kernels over the Arrow C Data Interface (P0).
mod arrow_c;

use std::mem::size_of;
use std::sync::{Condvar, Mutex};
use std::thread::{self, ThreadId};

use ::rnx::column::{
	Cause, Chunk, ColumnType, Error as ColumnError, ExecutorLimits, Input, Kernel, Limits, Mode,
	Options,
};
use pyo3::exceptions::{PyMemoryError, PyOverflowError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use arrow_c::{ImportedColumn, PyColumn, import_column};

fn parse_input_type(name: &str) -> PyResult<ColumnType> {
	match name {
		"i8" => Ok(ColumnType::I8),
		"i16" => Ok(ColumnType::I16),
		"i32" => Ok(ColumnType::I32),
		"u8" => Ok(ColumnType::U8),
		"u16" => Ok(ColumnType::U16),
		"u32" => Ok(ColumnType::U32),
		"i64" => Ok(ColumnType::I64),
		"f64" => Ok(ColumnType::F64),
		"bool" => Ok(ColumnType::Bool),
		other => Err(PyValueError::new_err(format!(
			"unsupported input type {other:?}; expected one of i8, i16, i32, u8, u16, u32, i64, f64, bool"
		))),
	}
}

fn parse_output_type(name: &str) -> PyResult<ColumnType> {
	match name {
		"i64" => Ok(ColumnType::I64),
		"f64" => Ok(ColumnType::F64),
		"bool" => Ok(ColumnType::Bool),
		other => Err(PyValueError::new_err(format!(
			"unsupported output type {other:?}; expected one of i64, f64, bool"
		))),
	}
}

fn map_prepare_error(err: ColumnError) -> PyErr {
	match &err.cause {
		Cause::Memory => PyMemoryError::new_err(err.to_string()),
		Cause::Refused(reason) => PyValueError::new_err(format!(
			"column kernel refused by execution core: {reason:?}"
		)),
		Cause::MissingFunction(reason) => PyValueError::new_err(format!(
			"column kernel entry missing from execution core: {reason:?}"
		)),
		Cause::Frontend(reason, diag) => PyValueError::new_err(format!(
			"column kernel rejected by execution frontend ({reason:?}): {diag}"
		)),
		Cause::Invalid(msg) => PyValueError::new_err(*msg),
		Cause::Compile(msg) => PyValueError::new_err(msg.clone()),
		// Pre-admission entry validation error (not a Scalar::Stock fallback).
		Cause::Stock(_) => PyValueError::new_err(err.to_string()),
		Cause::Canceled => PyRuntimeError::new_err("column kernel preparation canceled"),
		Cause::Core(_) | Cause::CoreSetup(_) => PyRuntimeError::new_err(err.to_string()),
	}
}

struct SlotState {
	owner: Option<ThreadId>,
	kernel: Option<Kernel>,
}

struct KernelSlot {
	state: Mutex<SlotState>,
	cv: Condvar,
}

impl KernelSlot {
	fn new(kernel: Kernel) -> Self {
		Self {
			state: Mutex::new(SlotState {
				owner: None,
				kernel: Some(kernel),
			}),
			cv: Condvar::new(),
		}
	}

	/// Acquire exclusive access to the `Kernel` with the GIL released.
	///
	/// - Same-thread reentry (for example from a Python signal handler) raises
	///   immediately without deadlocking.
	/// - Another thread waits on the condition variable without holding the GIL.
	fn acquire(&self) -> Result<KernelGuard<'_>, &'static str> {
		let me = thread::current().id();
		let mut guard = self
			.state
			.lock()
			.unwrap_or_else(|poison| poison.into_inner());
		loop {
			match guard.owner {
				None => {
					guard.owner = Some(me);
					let kernel = guard.kernel.take().expect("kernel present when unowned");
					return Ok(KernelGuard {
						slot: self,
						kernel: Some(kernel),
					});
				}
				Some(owner) if owner == me => {
					return Err("reentrant call to the same rnx.Kernel on the same thread");
				}
				Some(_) => {
					guard = self
						.cv
						.wait(guard)
						.unwrap_or_else(|poison| poison.into_inner());
				}
			}
		}
	}
}

struct KernelGuard<'a> {
	slot: &'a KernelSlot,
	kernel: Option<Kernel>,
}

impl KernelGuard<'_> {
	fn kernel_mut(&mut self) -> &mut Kernel {
		self.kernel.as_mut().expect("kernel held by guard")
	}
}

impl Drop for KernelGuard<'_> {
	fn drop(&mut self) {
		if let Some(kernel) = self.kernel.take() {
			let mut guard = self
				.slot
				.state
				.lock()
				.unwrap_or_else(|poison| poison.into_inner());
			guard.kernel = Some(kernel);
			guard.owner = None;
			self.slot.cv.notify_one();
		}
	}
}

/// Separate signal-polling helper invoked periodically via `Kernel::map`
/// cancellation hook while leaving Python signal handlers untouched.
struct SignalPoller {
	ticks: usize,
	stride: usize,
	pending_err: Option<PyErr>,
}

impl SignalPoller {
	fn new() -> Self {
		Self {
			ticks: 0,
			// Poll every 64 blocks (~64K rows) so normal execution stays fast while
			// Ctrl-C cancels a long call promptly.
			stride: 64,
			pending_err: None,
		}
	}

	fn is_canceled(&mut self) -> bool {
		if self.pending_err.is_some() {
			return true;
		}
		self.ticks = self.ticks.wrapping_add(1);
		if !self.ticks.is_multiple_of(self.stride) {
			return false;
		}
		match Python::with_gil(|py| py.check_signals()) {
			Ok(()) => false,
			Err(err) => {
				self.pending_err = Some(err);
				true
			}
		}
	}

	fn take_err(&mut self) -> Option<PyErr> {
		self.pending_err.take()
	}
}

fn is_memory_cause(cause: &Cause) -> bool {
	use ::rnx::rune::execution::error::ErrorKind;
	match cause {
		Cause::Memory => true,
		Cause::Core(failure) => {
			matches!(
				failure.error.kind,
				ErrorKind::Allocation | ErrorKind::StoreCapacity
			)
		}
		Cause::CoreSetup(err) => {
			matches!(err.kind, ErrorKind::Allocation | ErrorKind::StoreCapacity)
		}
		Cause::Invalid(_)
		| Cause::Canceled
		| Cause::Refused(_)
		| Cause::MissingFunction(_)
		| Cause::Frontend(_, _)
		| Cause::Compile(_)
		| Cause::Stock(_) => false,
	}
}

fn map_runtime_error(kernel: &Kernel, err: ColumnError, signal_err: Option<PyErr>) -> PyErr {
	use ::rnx::rune::execution::error::ErrorKind;
	if is_memory_cause(&err.cause) {
		return PyMemoryError::new_err(kernel.format_error(&err));
	}
	match &err.cause {
		Cause::Canceled => {
			if let Some(sig) = signal_err {
				sig
			} else {
				PyRuntimeError::new_err("column kernel canceled")
			}
		}
		Cause::Memory => unreachable!("handled by is_memory_cause"),
		Cause::Invalid(_) => PyValueError::new_err(kernel.format_error(&err)),
		Cause::Core(failure) => {
			let formatted = kernel.format_error(&err);
			if failure.error.kind == ErrorKind::Overflow {
				PyOverflowError::new_err(formatted)
			} else {
				PyRuntimeError::new_err(formatted)
			}
		}
		Cause::CoreSetup(_)
		| Cause::Refused(_)
		| Cause::MissingFunction(_)
		| Cause::Frontend(_, _)
		| Cause::Compile(_)
		| Cause::Stock(_) => PyRuntimeError::new_err(kernel.format_error(&err)),
	}
}

#[pyclass(name = "Kernel", frozen)]
struct PyKernel {
	slot: KernelSlot,
	input_types: Vec<ColumnType>,
	output_type: ColumnType,
	default_work: usize,
}

#[pymethods]
impl PyKernel {
	#[pyo3(signature = (*args, work=None))]
	fn __call__(
		&self,
		py: Python<'_>,
		args: &Bound<'_, PyTuple>,
		work: Option<usize>,
	) -> PyResult<PyColumn> {
		if args.len() != self.input_types.len() {
			return Err(PyValueError::new_err(format!(
				"kernel expects {} input column(s), got {}",
				self.input_types.len(),
				args.len()
			)));
		}

		// Import and validate all Arrow columns under the GIL, keeping the RAII
		// owners in this outer GIL-held scope so producer release callbacks run
		// with the GIL held after execution returns.
		let mut imported = Vec::with_capacity(self.input_types.len());
		for (i, &ty) in self.input_types.iter().enumerate() {
			let obj = args.get_item(i)?;
			imported.push(import_column(&obj, ty)?);
		}

		let mut chunk_storage: Vec<[Chunk<'_>; 1]> = Vec::with_capacity(imported.len());
		for col in &imported {
			chunk_storage.push([col.as_chunk()?]);
		}
		let mut inputs: Vec<Input<'_>> = Vec::with_capacity(imported.len());
		for (&ty, chunks) in self.input_types.iter().zip(chunk_storage.iter()) {
			inputs.push(Input {
				ty,
				chunks: chunks.as_slice(),
			});
		}

		let adapter_bytes = adapter_metadata_bytes(
			imported.capacity(),
			chunk_storage.capacity(),
			inputs.capacity(),
		);

		let work_budget = work.unwrap_or(self.default_work);
		let output_type = self.output_type;
		let slot = &self.slot;
		let inputs_slice = inputs.as_slice();

		// Run exclusively with the GIL released; waiting threads never hold the GIL
		// and same-thread reentry raises without deadlock.
		let result = py.allow_threads(|| -> PyResult<PyColumn> {
			let mut guard = slot.acquire().map_err(PyRuntimeError::new_err)?;
			let options = Options {
				work: work_budget,
				executor_limits: ExecutorLimits::default(),
				mode: Mode::Auto,
				adapter_bytes,
			};

			let mut poller = SignalPoller::new();
			let kernel = guard.kernel_mut();
			match kernel.map(inputs_slice, options, || poller.is_canceled()) {
				Ok(output) => Ok(PyColumn::from_output(output_type, output)),
				Err(err) => Err(map_runtime_error(kernel, err, poller.take_err())),
			}
		});
		drop(inputs);
		drop(chunk_storage);
		drop(imported);
		result
	}
}

/// Compile a Rune column kernel on the rnx execution core via `Kernel::prepare_core`.
///
/// Until rnx's legacy VM retirement removes it, preparation still compiles the
/// source once with the stock compiler to validate the entry, and nothing runs
/// on the legacy VM. Note that in `Mode::Reference`, `last_path()` reports
/// `ScalarFallback` for core handles too, so callers must never infer legacy VM
/// use from `last_path()`.
#[pyfunction]
#[pyo3(signature = (source, entry, inputs, output, bytes, work))]
fn kernel(
	source: &str,
	entry: &str,
	inputs: Vec<String>,
	output: &str,
	bytes: usize,
	work: usize,
) -> PyResult<PyKernel> {
	if inputs.is_empty() || inputs.len() > 3 {
		return Err(PyValueError::new_err("one to three input types required"));
	}
	let input_types: Vec<ColumnType> = inputs
		.iter()
		.map(|s| parse_input_type(s))
		.collect::<PyResult<_>>()?;
	let output_type = parse_output_type(output)?;
	let limits = Limits {
		bytes,
		..Limits::default()
	};
	let compiled = Kernel::prepare_core(source, entry, &input_types, output_type, limits)
		.map_err(map_prepare_error)?;
	Ok(PyKernel {
		slot: KernelSlot::new(compiled),
		input_types,
		output_type,
		default_work: work,
	})
}

#[pymodule]
fn rnx(m: &Bound<'_, PyModule>) -> PyResult<()> {
	m.add_function(wrap_pyfunction!(kernel, m)?)?;
	m.add_class::<PyKernel>()?;
	m.add_class::<PyColumn>()?;
	Ok(())
}

fn adapter_metadata_bytes(imported_cap: usize, chunk_cap: usize, input_cap: usize) -> usize {
	imported_cap
		.saturating_mul(size_of::<ImportedColumn>())
		.saturating_add(chunk_cap.saturating_mul(size_of::<[Chunk<'_>; 1]>()))
		.saturating_add(input_cap.saturating_mul(size_of::<Input<'_>>()))
}

#[cfg(test)]
mod tests {
	use super::*;
	use ::rnx::column::ColumnSlice;

	#[test]
	fn adapter_metadata_bytes_exact_boundary() {
		// With a fixed 500,000-row bare i64 input (4,000,000 B output, 0 B validity,
		// well above compile peak), isolate Options::adapter_bytes to 1 byte and
		// verify adapter_metadata_bytes shifts the total ceiling by its exact size.
		let source = "pub fn f(x) { x + 1 }";
		let charged = adapter_metadata_bytes(1, 1, 1);
		assert!(charged > 0);

		let data = vec![1i64; 500_000];
		let chunks = [Chunk {
			values: ColumnSlice::I64(&data),
			validity: None,
		}];
		let inputs = [Input {
			ty: ColumnType::I64,
			chunks: &chunks,
		}];

		let total = 8 << 20;
		let mut k = Kernel::prepare_core(
			source,
			"f",
			&[ColumnType::I64],
			ColumnType::I64,
			Limits {
				bytes: total,
				..Limits::default()
			},
		)
		.unwrap();

		let fits = |k: &mut Kernel, adapter_bytes: usize| -> Result<(), bool> {
			k.map(
				&inputs,
				Options {
					work: 1 << 24,
					executor_limits: ExecutorLimits::default(),
					mode: Mode::Auto,
					adapter_bytes,
				},
				|| false,
			)
			.map(|_| ())
			.map_err(|err| is_memory_cause(&err.cause))
		};

		// Binary-search the exact maximum adapter_bytes that fits within `total`.
		let mut lo = 0usize;
		let mut hi = total;
		assert_eq!(fits(&mut k, lo), Ok(()));
		assert_eq!(fits(&mut k, hi), Err(true));
		while lo + 1 < hi {
			let mid = lo + (hi - lo) / 2;
			if fits(&mut k, mid).is_ok() {
				lo = mid;
			} else {
				hi = mid;
			}
		}
		assert_eq!(fits(&mut k, lo), Ok(()));
		assert_eq!(fits(&mut k, lo + 1), Err(true));

		// Fixed total sized for our real `charged` adapter metadata: succeeds at
		// exact_total, fails with Cause::Memory at exact_total - 1, while 0 adapter
		// bytes still succeeds at exact_total - 1.
		let needed_without_adapter = total - lo;
		let exact_total = needed_without_adapter + charged;
		let mut k_fit = Kernel::prepare_core(
			source,
			"f",
			&[ColumnType::I64],
			ColumnType::I64,
			Limits {
				bytes: exact_total,
				..Limits::default()
			},
		)
		.unwrap();
		assert_eq!(fits(&mut k_fit, charged), Ok(()));
		let mut k_short = Kernel::prepare_core(
			source,
			"f",
			&[ColumnType::I64],
			ColumnType::I64,
			Limits {
				bytes: exact_total - 1,
				..Limits::default()
			},
		)
		.unwrap();
		assert_eq!(fits(&mut k_short, charged), Err(true));
		assert_eq!(fits(&mut k_short, 0), Ok(()));
	}
}
