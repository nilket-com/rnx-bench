//! Python interface to `rnx::column` kernels over the Arrow C Data Interface and Python buffer protocol (P1).
mod arrow_c;
mod buffer;

use std::mem::size_of;
use std::sync::{Condvar, Mutex};
use std::thread::{self, ThreadId};

use ::rnx::column::{
	Cause, Chunk, ColumnRefusal, ColumnType, Error as ColumnError, ExecutorLimits, Input, Kernel,
	Limits, Mode, Observation, Options, Path,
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

/// Format `Observation` with the exact wire text `rnx-polars` prints.
fn format_last_path(observed: &Observation) -> String {
	let path = match observed.path {
		None => "none",
		Some(Path::ScalarPrimitives) => "scalar-primitives",
		Some(Path::Avx2) => "avx2",
		Some(Path::ScalarFallback) => "scalar-fallback",
		Some(Path::Replay) => "replay",
		Some(Path::Canceled) => "canceled",
	};
	// These spellings are the documented wire format, independent of Debug.
	let refusal = match observed.refusal {
		None => "None",
		Some(ColumnRefusal::Unsupported) => "Some(Unsupported)",
		Some(ColumnRefusal::EntryAuthority) => "Some(EntryAuthority)",
		Some(ColumnRefusal::Type) => "Some(Type)",
		Some(ColumnRefusal::Bounds) => "Some(Bounds)",
		Some(ColumnRefusal::Memory) => "Some(Memory)",
		Some(ColumnRefusal::Fuel) => "Some(Fuel)",
		Some(ColumnRefusal::Canceled) => "Some(Canceled)",
		Some(ColumnRefusal::Arithmetic) => "Some(Arithmetic)",
	};
	format!(
		"path={path}; completed={}; rows={}; valid_rows={}; attempts={}; replays={}; refusal={refusal}",
		observed.completed, observed.rows, observed.valid_rows, observed.attempts, observed.replays
	)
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

	/// Reset the kernel's observation if the slot is currently unowned.
	///
	/// Used when argument validation fails before `Kernel::map` so a sequential
	/// failed call never retains a prior success in `last_path()`, without
	/// blocking or deadlocking if another thread or outer call owns the slot.
	fn try_reset_observation(&self) {
		let mut guard = self
			.state
			.lock()
			.unwrap_or_else(|poison| poison.into_inner());
		if guard.owner.is_none()
			&& let Some(kernel) = guard.kernel.as_mut()
		{
			kernel.reset_observation();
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
	fn kernel(&self) -> &Kernel {
		self.kernel.as_ref().expect("kernel held by guard")
	}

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

fn map_runtime_error(kernel: &Kernel, err: ColumnError, signal_err: Option<PyErr>) -> PyErr {
	use ::rnx::rune::execution::error::ErrorKind;
	match &err.cause {
		Cause::Canceled => {
			if let Some(sig) = signal_err {
				sig
			} else {
				PyRuntimeError::new_err("column kernel canceled")
			}
		}
		Cause::Memory => PyMemoryError::new_err(kernel.format_error(&err)),
		Cause::Invalid(_) => PyValueError::new_err(kernel.format_error(&err)),
		Cause::Core(failure) => {
			let formatted = kernel.format_error(&err);
			match failure.error.kind {
				ErrorKind::Overflow => PyOverflowError::new_err(formatted),
				ErrorKind::Allocation | ErrorKind::StoreCapacity => {
					PyMemoryError::new_err(formatted)
				}
				_ => PyRuntimeError::new_err(formatted),
			}
		}
		Cause::CoreSetup(setup_err) => {
			let formatted = kernel.format_error(&err);
			if matches!(
				setup_err.kind,
				ErrorKind::Allocation | ErrorKind::StoreCapacity
			) {
				PyMemoryError::new_err(formatted)
			} else {
				PyRuntimeError::new_err(formatted)
			}
		}
		Cause::Refused(_)
		| Cause::MissingFunction(_)
		| Cause::Frontend(_, _)
		| Cause::Compile(_)
		| Cause::Stock(_) => PyRuntimeError::new_err(kernel.format_error(&err)),
	}
}

#[pyclass(name = "Kernel", frozen)]
struct PyKernel {
	slot: KernelSlot,
	explain_text: String,
	budget_room: usize,
	input_types: Vec<ColumnType>,
	output_type: ColumnType,
	default_work: usize,
}

#[pymethods]
impl PyKernel {
	/// Describe the prepared signature, null policy, preparation result, and available paths.
	///
	/// Returns the same descriptive text as `rnx-polars`'s `explain()`.
	fn explain(&self) -> &str {
		&self.explain_text
	}

	/// Report the execution path observed on the most recent call.
	///
	/// Returns the same wire text as `rnx-polars`'s `last_path()`. Note that in
	/// `Mode::Reference`, `last_path()` reports `scalar-fallback` for core handles
	/// too, so callers must never infer legacy VM use from `last_path()`.
	fn last_path(&self, py: Python<'_>) -> PyResult<String> {
		let slot = &self.slot;
		py.allow_threads(|| {
			let guard = slot.acquire().map_err(PyRuntimeError::new_err)?;
			Ok(format_last_path(guard.kernel().last_path()))
		})
	}

	#[pyo3(signature = (*args, work=None))]
	fn __call__(
		&self,
		py: Python<'_>,
		args: &Bound<'_, PyTuple>,
		work: Option<&Bound<'_, PyAny>>,
	) -> PyResult<PyColumn> {
		let work_budget = match work {
			None => self.default_work,
			Some(obj) => match obj.extract::<usize>() {
				Ok(v) => v,
				Err(err) => {
					self.slot.try_reset_observation();
					return Err(err);
				}
			},
		};

		if args.len() != self.input_types.len() {
			self.slot.try_reset_observation();
			return Err(PyValueError::new_err(format!(
				"kernel expects {} input column(s), got {}",
				self.input_types.len(),
				args.len()
			)));
		}

		// Reserve the fixed outer descriptor overhead up front so multi-chunk
		// stream imports stop immediately if their descriptors exceed limits.bytes.
		let arity = self.input_types.len();
		let outer_overhead = adapter_metadata_bytes(arity, 0, arity, 0, arity);
		let mut remaining_descriptor_bytes = match self.budget_room.checked_sub(outer_overhead) {
			Some(room) => room,
			None => {
				self.slot.try_reset_observation();
				return Err(PyMemoryError::new_err(
					"column descriptor metadata exceeds kernel byte budget",
				));
			}
		};

		// Import and validate all columns under the GIL, keeping the RAII owners
		// in this outer GIL-held scope so Arrow release callbacks and
		// PyBuffer_Release always run with the GIL held after execution returns.
		let mut imported = Vec::with_capacity(arity);
		for (i, &ty) in self.input_types.iter().enumerate() {
			let obj = args.get_item(i)?;
			match import_column(&obj, ty, &mut remaining_descriptor_bytes) {
				Ok(col) => imported.push(col),
				Err(err) => {
					self.slot.try_reset_observation();
					return Err(err);
				}
			}
		}

		let mut chunk_storage: Vec<Vec<Chunk<'_>>> = Vec::with_capacity(imported.len());
		for col in &imported {
			match col.as_chunks() {
				Ok(chunks) => chunk_storage.push(chunks),
				Err(err) => {
					self.slot.try_reset_observation();
					return Err(err);
				}
			}
		}
		let mut inputs: Vec<Input<'_>> = Vec::with_capacity(imported.len());
		for (&ty, chunks) in self.input_types.iter().zip(chunk_storage.iter()) {
			inputs.push(Input {
				ty,
				chunks: chunks.as_slice(),
			});
		}

		let extra_owner_bytes = imported
			.iter()
			.map(ImportedColumn::owned_metadata_bytes)
			.fold(0usize, usize::saturating_add);
		let chunk_elems_cap = chunk_storage
			.iter()
			.map(Vec::capacity)
			.fold(0usize, usize::saturating_add);
		let adapter_bytes = adapter_metadata_bytes(
			imported.capacity(),
			extra_owner_bytes,
			chunk_storage.capacity(),
			chunk_elems_cap,
			inputs.capacity(),
		);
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
	let explain_text = compiled.explain();
	let budget_room = compiled
		.limits()
		.bytes
		.saturating_sub(compiled.retained_bytes());
	Ok(PyKernel {
		slot: KernelSlot::new(compiled),
		explain_text,
		budget_room,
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

fn adapter_metadata_bytes(
	imported_cap: usize,
	extra_owner_bytes: usize,
	chunk_vecs_cap: usize,
	chunk_elems_cap: usize,
	input_cap: usize,
) -> usize {
	imported_cap
		.saturating_mul(size_of::<ImportedColumn>())
		.saturating_add(extra_owner_bytes)
		.saturating_add(chunk_vecs_cap.saturating_mul(size_of::<Vec<Chunk<'_>>>()))
		.saturating_add(chunk_elems_cap.saturating_mul(size_of::<Chunk<'_>>()))
		.saturating_add(input_cap.saturating_mul(size_of::<Input<'_>>()))
}

#[cfg(test)]
mod tests {
	use super::*;
	use ::rnx::column::ColumnSlice;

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

	#[test]
	fn format_last_path_matches_polars_wire_format() {
		assert_eq!(
			format_last_path(&Observation::default()),
			"path=none; completed=false; rows=0; valid_rows=0; attempts=0; replays=0; refusal=None"
		);
		let obs = Observation {
			path: Some(Path::Replay),
			rows: 10,
			valid_rows: 7,
			attempts: 1,
			replays: 1,
			refusal: Some(ColumnRefusal::Arithmetic),
			completed: false,
		};
		assert_eq!(
			format_last_path(&obs),
			"path=replay; completed=false; rows=10; valid_rows=7; attempts=1; replays=1; refusal=Some(Arithmetic)"
		);
	}

	#[test]
	fn adapter_metadata_bytes_exact_boundary() {
		// With a fixed 500,000-row bare i64 input (4,000,000 B output, 0 B validity,
		// well above compile peak), isolate Options::adapter_bytes to 1 byte and
		// verify adapter_metadata_bytes shifts the total ceiling by its exact size.
		let source = "pub fn f(x) { x + 1 }";
		let charged = adapter_metadata_bytes(1, 0, 1, 3, 1);
		assert!(charged > adapter_metadata_bytes(1, 0, 1, 1, 1));

		let data = vec![1i64; 500_000];
		let chunks = [
			Chunk {
				values: ColumnSlice::I64(&data[..150_000]),
				validity: None,
			},
			Chunk {
				values: ColumnSlice::I64(&data[150_000..350_000]),
				validity: None,
			},
			Chunk {
				values: ColumnSlice::I64(&data[350_000..]),
				validity: None,
			},
		];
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
