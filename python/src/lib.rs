//! Python interface to `rnx::column` kernels over the Arrow C Data Interface,
//! Python buffer protocol, and multi-core morsel execution.
mod arrow_c;
mod buffer;
mod morsel;

use std::mem::size_of;
use std::sync::{Condvar, Mutex};
use std::thread::{self, ThreadId};
use std::time::Duration;

use pyo3::exceptions::{PyMemoryError, PyOverflowError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;
use rnx_core::column::{
	Cause, Chunk, ColumnRefusal, ColumnType, Error as ColumnError, ExecutorLimits, Input, Kernel,
	Limits, Mode, Observation, Options, Path,
};

use arrow_c::{ImportedColumn, PyColumn, import_column};
use morsel::{
	BorrowedColumn, BorrowedColumnError, CancelPoller, ParallelOutcome, execute_parallel,
};

const DEFAULT_MORSEL_ROWS: usize = 16_384;
const SLOT_WAIT_POLL: Duration = Duration::from_millis(5);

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
	use rnx_core::rune::execution::error::ErrorKind;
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
		Cause::Compile(msg) => {
			if msg.starts_with("Failed to allocate ") {
				PyMemoryError::new_err(msg.clone())
			} else {
				PyValueError::new_err(msg.clone())
			}
		}
		// Pre-admission entry validation error (not a Scalar::Stock fallback).
		Cause::Stock(_) => PyValueError::new_err(err.to_string()),
		Cause::Canceled => PyRuntimeError::new_err("column kernel preparation canceled"),
		Cause::Core(failure) => {
			if matches!(
				failure.error.kind,
				ErrorKind::Allocation | ErrorKind::StoreCapacity
			) {
				PyMemoryError::new_err(err.to_string())
			} else {
				PyRuntimeError::new_err(err.to_string())
			}
		}
		Cause::CoreSetup(setup_err) => {
			if matches!(
				setup_err.kind,
				ErrorKind::Allocation | ErrorKind::StoreCapacity
			) {
				PyMemoryError::new_err(err.to_string())
			} else {
				PyRuntimeError::new_err(err.to_string())
			}
		}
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

enum AcquireError {
	Reentrant(&'static str),
	Interrupted(PyErr),
}

impl From<AcquireError> for PyErr {
	fn from(err: AcquireError) -> Self {
		match err {
			AcquireError::Reentrant(msg) => PyRuntimeError::new_err(msg),
			AcquireError::Interrupted(py_err) => py_err,
		}
	}
}

struct SlotState {
	owner: Option<ThreadId>,
	workers: Option<Vec<Kernel>>,
	last_observation: Observation,
}

struct KernelSlot {
	state: Mutex<SlotState>,
	cv: Condvar,
}

impl KernelSlot {
	fn new(workers: Vec<Kernel>) -> Self {
		Self {
			state: Mutex::new(SlotState {
				owner: None,
				workers: Some(workers),
				last_observation: Observation::default(),
			}),
			cv: Condvar::new(),
		}
	}

	/// Reset the kernel's observation if the slot is currently unowned.
	///
	/// Used when argument validation fails inside `__call__` before execution so
	/// a sequential failed call never retains a prior success in `last_path()`,
	/// without blocking or deadlocking if another thread or outer call owns the
	/// slot.
	fn try_reset_observation(&self) {
		let mut guard = self
			.state
			.lock()
			.unwrap_or_else(|poison| poison.into_inner());
		if guard.owner.is_none() {
			guard.last_observation = Observation::default();
			if let Some(workers) = guard.workers.as_mut() {
				for worker in workers {
					worker.reset_observation();
				}
			}
		}
	}

	/// Acquire exclusive access to the worker `Kernel` pool with the GIL released.
	///
	/// - Same-thread reentry (for example from a Python signal handler) raises
	///   immediately without deadlocking.
	/// - Another thread waits on the condition variable without holding the GIL,
	///   polling Python signals outside the mutex so main-thread Ctrl-C interrupts
	///   contention promptly.
	fn acquire(&self, poller: &mut SignalPoller) -> Result<KernelGuard<'_>, AcquireError> {
		let me = thread::current().id();
		loop {
			let waited = {
				let mut guard = self
					.state
					.lock()
					.unwrap_or_else(|poison| poison.into_inner());
				match guard.owner {
					None => {
						guard.owner = Some(me);
						let workers = guard.workers.take().expect("workers present when unowned");
						let last_observation = guard.last_observation.clone();
						return Ok(KernelGuard {
							slot: self,
							workers: Some(workers),
							last_observation,
						});
					}
					Some(owner) if owner == me => {
						return Err(AcquireError::Reentrant(
							"reentrant call to the same rnx.Kernel on the same thread",
						));
					}
					Some(_) => {
						let _ = self
							.cv
							.wait_timeout(guard, SLOT_WAIT_POLL)
							.unwrap_or_else(|poison| poison.into_inner());
						true
					}
				}
			};
			// Mutex is dropped before invoking Python signal checks.
			if waited && poller.poll_now() {
				let err = poller
					.take_err()
					.unwrap_or_else(|| PyRuntimeError::new_err("column kernel wait interrupted"));
				return Err(AcquireError::Interrupted(err));
			}
		}
	}
}

struct KernelGuard<'a> {
	slot: &'a KernelSlot,
	workers: Option<Vec<Kernel>>,
	last_observation: Observation,
}

impl KernelGuard<'_> {
	fn workers(&self) -> &[Kernel] {
		self.workers.as_deref().expect("workers held by guard")
	}

	fn workers_mut(&mut self) -> &mut [Kernel] {
		self.workers.as_deref_mut().expect("workers held by guard")
	}

	fn observation(&self) -> &Observation {
		&self.last_observation
	}

	fn set_observation(&mut self, obs: Observation) {
		self.last_observation = obs;
	}
}

impl Drop for KernelGuard<'_> {
	fn drop(&mut self) {
		if let Some(workers) = self.workers.take() {
			let mut guard = self
				.slot
				.state
				.lock()
				.unwrap_or_else(|poison| poison.into_inner());
			guard.workers = Some(workers);
			guard.last_observation = self.last_observation.clone();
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

	fn poll_now(&mut self) -> bool {
		if self.pending_err.is_some() {
			return true;
		}
		match Python::with_gil(|py| py.check_signals()) {
			Ok(()) => false,
			Err(err) => {
				self.pending_err = Some(err);
				true
			}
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
		self.poll_now()
	}

	fn take_err(&mut self) -> Option<PyErr> {
		self.pending_err.take()
	}
}

impl CancelPoller for SignalPoller {
	fn is_canceled(&mut self) -> bool {
		SignalPoller::is_canceled(self)
	}

	fn poll_now(&mut self) -> bool {
		SignalPoller::poll_now(self)
	}
}

fn map_runtime_error(kernel: &Kernel, err: ColumnError, signal_err: Option<PyErr>) -> PyErr {
	use rnx_core::rune::execution::error::ErrorKind;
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
	extra_workers_bytes: usize,
	threads: usize,
	morsel_rows: usize,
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

	/// Configured number of worker kernels/threads for parallel morsel execution.
	#[getter]
	fn threads(&self) -> usize {
		self.threads
	}

	/// Configured morsel size in rows (positive multiple of 64).
	#[getter]
	fn morsel_rows(&self) -> usize {
		self.morsel_rows
	}

	/// Report the execution path observed on the most recent call.
	///
	/// Returns the same wire text as `rnx-polars`'s `last_path()`. Note that in
	/// `Mode::Reference`, `last_path()` reports `scalar-fallback` for core handles
	/// too, so callers must never infer legacy VM use from `last_path()`.
	fn last_path(&self, py: Python<'_>) -> PyResult<String> {
		let slot = &self.slot;
		py.allow_threads(|| {
			let mut poller = SignalPoller::new();
			let guard = slot.acquire(&mut poller)?;
			Ok(format_last_path(guard.observation()))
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
		let outer_overhead = outer_metadata_bytes(arity, 0, arity, 0);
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
		let mut imported = Vec::new();
		if imported.try_reserve_exact(arity).is_err() {
			self.slot.try_reset_observation();
			return Err(PyMemoryError::new_err(
				"failed to allocate imported column list",
			));
		}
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

		let mut borrowed_cols: Vec<BorrowedColumn<'_>> = Vec::new();
		if borrowed_cols.try_reserve_exact(imported.len()).is_err() {
			self.slot.try_reset_observation();
			return Err(PyMemoryError::new_err(
				"failed to allocate borrowed column descriptors",
			));
		}
		for (&ty, col) in self.input_types.iter().zip(imported.iter()) {
			let chunks = match col.as_borrowed_chunks() {
				Ok(c) => c,
				Err(err) => {
					self.slot.try_reset_observation();
					return Err(err);
				}
			};
			match BorrowedColumn::new(ty, chunks) {
				Ok(bc) => borrowed_cols.push(bc),
				Err(BorrowedColumnError::Allocation(msg)) => {
					self.slot.try_reset_observation();
					return Err(PyMemoryError::new_err(msg));
				}
				Err(BorrowedColumnError::LengthOverflow(msg)) => {
					self.slot.try_reset_observation();
					return Err(PyValueError::new_err(msg));
				}
			}
		}

		let total_len = borrowed_cols[0].total_len;
		if borrowed_cols.iter().any(|c| c.total_len != total_len) {
			self.slot.try_reset_observation();
			return Err(PyValueError::new_err("column row lengths do not match"));
		}

		let extra_owner_bytes = imported
			.iter()
			.map(ImportedColumn::owned_metadata_bytes)
			.fold(0usize, usize::saturating_add);
		let borrowed_meta_bytes = borrowed_cols
			.iter()
			.map(BorrowedColumn::metadata_bytes)
			.fold(0usize, usize::saturating_add);
		let outer_adapter_bytes = outer_metadata_bytes(
			imported.capacity(),
			extra_owner_bytes,
			borrowed_cols.capacity(),
			borrowed_meta_bytes,
		);

		let output_type = self.output_type;
		let budget_room = self.budget_room;
		let extra_workers_bytes = self.extra_workers_bytes;
		let threads = self.threads;
		let morsel_rows = self.morsel_rows;
		let slot = &self.slot;

		// Run exclusively with the GIL released; waiting threads never hold the GIL,
		// main-thread waits interrupt promptly on Ctrl-C, and same-thread reentry raises
		// without deadlock.
		let result = py.allow_threads(|| -> PyResult<PyColumn> {
			let mut poller = SignalPoller::new();
			let mut guard = slot.acquire(&mut poller)?;
			guard.set_observation(Observation::default());

			// Enter parallel execution ONLY when `checked_mul(total_len, row_charge) <= work_budget`
			// so no morsel can ever exhaust work and earliest errors match single-core execution
			// in both type and message.
			let parallel_work_safe = guard.workers()[0]
				.row_charge()
				.and_then(|q| total_len.checked_mul(q))
				.is_some_and(|needed| needed <= work_budget);

			let mut prior_attempts = 0usize;
			let mut prior_replays = 0usize;

			if threads > 1 && total_len > morsel_rows && parallel_work_safe {
				match execute_parallel(
					guard.workers_mut(),
					&borrowed_cols,
					output_type,
					total_len,
					morsel_rows,
					budget_room,
					outer_adapter_bytes,
					work_budget,
					&mut poller,
				) {
					ParallelOutcome::Ok {
						values,
						validity,
						len,
						obs,
					} => {
						guard.set_observation(obs);
						return Ok(PyColumn::from_parts(output_type, values, validity, len));
					}
					ParallelOutcome::KernelError {
						worker_idx,
						err,
						obs,
					} => {
						guard.set_observation(obs);
						return Err(map_runtime_error(&guard.workers()[worker_idx], err, None));
					}
					ParallelOutcome::Canceled { obs } => {
						guard.set_observation(obs);
						return Err(poller
							.take_err()
							.unwrap_or_else(|| PyRuntimeError::new_err("column kernel canceled")));
					}
					ParallelOutcome::MemoryExhausted { obs, message } => {
						guard.set_observation(obs);
						return Err(PyMemoryError::new_err(message));
					}
					ParallelOutcome::SpawnError { obs, message } => {
						guard.set_observation(obs);
						return Err(PyRuntimeError::new_err(message));
					}
					ParallelOutcome::FallbackSingleCore => {
						// Tight budget cannot fit >= 2 workers plus pre-allocated output and
						// worst-case descriptors; run directly on worker 0 without an extra copy.
					}
					ParallelOutcome::MemoryFallbackToDirect { attempts, replays } => {
						// A worker hit a memory refusal (e.g. variable-size plan scratch or
						// replay frame exceeded its worker share); discard parallel output
						// and rerun the whole call directly on worker 0 with full work budget.
						prior_attempts = attempts;
						prior_replays = replays.saturating_add(1);
					}
				}
			}

			// Check pending signals before allocating direct descriptors or entering `map`.
			if poller.poll_now() {
				guard.set_observation(Observation {
					path: Some(Path::Canceled),
					rows: total_len,
					..Observation::default()
				});
				return Err(poller
					.take_err()
					.unwrap_or_else(|| PyRuntimeError::new_err("column kernel canceled")));
			}

			// Preflight direct descriptor storage BEFORE allocating it.
			let direct_chunk_count: usize = borrowed_cols
				.iter()
				.map(|bc| bc.chunks.len())
				.fold(0usize, usize::saturating_add);
			let direct_desc_est = borrowed_cols
				.len()
				.saturating_mul(size_of::<Vec<Chunk<'_>>>())
				.saturating_add(direct_chunk_count.saturating_mul(size_of::<Chunk<'_>>()));
			if outer_adapter_bytes
				.checked_add(direct_desc_est)
				.is_none_or(|n| n > budget_room)
			{
				guard.set_observation(Observation {
					rows: total_len,
					..Observation::default()
				});
				return Err(PyMemoryError::new_err(
					"column descriptor metadata exceeds kernel byte budget",
				));
			}

			let mut chunk_storage: Vec<Vec<Chunk<'_>>> = Vec::new();
			if chunk_storage
				.try_reserve_exact(borrowed_cols.len())
				.is_err()
			{
				guard.set_observation(Observation {
					rows: total_len,
					..Observation::default()
				});
				return Err(PyMemoryError::new_err(
					"failed to allocate direct column chunk table",
				));
			}
			for bc in &borrowed_cols {
				let mut chunks: Vec<Chunk<'_>> = Vec::new();
				if chunks.try_reserve_exact(bc.chunks.len()).is_err() {
					guard.set_observation(Observation {
						rows: total_len,
						..Observation::default()
					});
					return Err(PyMemoryError::new_err(
						"failed to allocate direct chunk descriptors",
					));
				}
				for &c in &bc.chunks {
					chunks.push(c.to_rnx());
				}
				chunk_storage.push(chunks);
			}
			// Stack-allocated inputs array (arity is 1..=3): zero heap allocation.
			let mut inputs_arr = [
				Input {
					ty: ColumnType::I64,
					chunks: &[],
				},
				Input {
					ty: ColumnType::I64,
					chunks: &[],
				},
				Input {
					ty: ColumnType::I64,
					chunks: &[],
				},
			];
			for (i, (bc, chunks)) in borrowed_cols.iter().zip(chunk_storage.iter()).enumerate() {
				inputs_arr[i] = Input {
					ty: bc.ty,
					chunks: chunks.as_slice(),
				};
			}
			let inputs = &inputs_arr[..borrowed_cols.len()];

			let chunk_elems_cap = chunk_storage
				.iter()
				.map(Vec::capacity)
				.fold(0usize, usize::saturating_add);
			let single_adapter_bytes = outer_adapter_bytes
				.saturating_add(
					chunk_storage
						.capacity()
						.saturating_mul(size_of::<Vec<Chunk<'_>>>()),
				)
				.saturating_add(chunk_elems_cap.saturating_mul(size_of::<Chunk<'_>>()))
				.saturating_add(extra_workers_bytes);

			let options = Options {
				work: work_budget,
				executor_limits: ExecutorLimits::default(),
				mode: Mode::Auto,
				adapter_bytes: single_adapter_bytes,
			};

			let worker0 = &mut guard.workers_mut()[0];
			let map_res = worker0.map(inputs, options, || poller.is_canceled());
			let mut obs = worker0.last_path().clone();
			let res = match map_res {
				Ok(output) => {
					if poller.poll_now() {
						worker0.discard_output();
						obs = worker0.last_path().clone();
						obs.path = Some(Path::Canceled);
						obs.completed = false;
						Err(poller
							.take_err()
							.unwrap_or_else(|| PyRuntimeError::new_err("column kernel canceled")))
					} else {
						Ok(PyColumn::from_output(output_type, output))
					}
				}
				Err(err) => Err(map_runtime_error(worker0, err, poller.take_err())),
			};
			if prior_attempts > 0 || prior_replays > 0 {
				obs.attempts = obs.attempts.saturating_add(prior_attempts);
				obs.replays = obs.replays.saturating_add(prior_replays);
				if obs.refusal.is_none() {
					obs.refusal = Some(ColumnRefusal::Memory);
				}
			}
			guard.set_observation(obs);
			res
		});
		drop(borrowed_cols);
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
#[pyo3(signature = (source, entry, inputs, output, bytes, work, threads=1, morsel_rows=DEFAULT_MORSEL_ROWS))]
#[allow(clippy::too_many_arguments, clippy::result_large_err)]
fn kernel(
	py: Python<'_>,
	source: &str,
	entry: &str,
	inputs: Vec<String>,
	output: &str,
	bytes: usize,
	work: usize,
	threads: usize,
	morsel_rows: usize,
) -> PyResult<PyKernel> {
	if inputs.is_empty() || inputs.len() > 3 {
		return Err(PyValueError::new_err("one to three input types required"));
	}
	if threads == 0 {
		return Err(PyValueError::new_err("threads must be >= 1"));
	}
	if morsel_rows == 0 || !morsel_rows.is_multiple_of(64) {
		return Err(PyValueError::new_err(
			"morsel_rows must be a positive multiple of 64",
		));
	}
	let input_types: Vec<ColumnType> = inputs
		.iter()
		.map(|s| parse_input_type(s))
		.collect::<PyResult<_>>()?;
	let output_type = parse_output_type(output)?;

	let vec_bytes_est = threads
		.checked_mul(size_of::<Kernel>())
		.ok_or_else(|| PyMemoryError::new_err("worker kernel table exceeds byte budget"))?;
	let first_budget = bytes
		.checked_sub(vec_bytes_est)
		.ok_or_else(|| PyMemoryError::new_err("worker kernel table exceeds byte budget"))?;

	let first = py
		.allow_threads(|| {
			Kernel::prepare_core(
				source,
				entry,
				&input_types,
				output_type,
				Limits {
					bytes: first_budget,
					..Limits::default()
				},
			)
		})
		.map_err(map_prepare_error)?;

	let first_retained = first.retained_bytes();
	let est_total_retained = first_retained
		.checked_mul(threads)
		.and_then(|n| n.checked_add(vec_bytes_est));
	if est_total_retained.is_none_or(|n| n > bytes) {
		return Err(PyMemoryError::new_err(format!(
			"preparing {threads} worker kernels requires more than bytes={bytes}"
		)));
	}

	let explain_text = first.explain();
	let mut workers = Vec::new();
	workers
		.try_reserve_exact(threads)
		.map_err(|_| PyMemoryError::new_err("failed to allocate worker kernel table"))?;
	workers.push(first);
	let actual_vec_bytes = workers.capacity().saturating_mul(size_of::<Kernel>());
	let mut used_retained = first_retained;

	for _ in 1..threads {
		py.check_signals()?;
		let remaining_for_worker = bytes
			.checked_sub(actual_vec_bytes)
			.and_then(|n| n.checked_sub(used_retained))
			.ok_or_else(|| {
				PyMemoryError::new_err(format!(
					"preparing {threads} worker kernels exceeded bytes={bytes}"
				))
			})?;
		let worker = py
			.allow_threads(|| {
				Kernel::prepare_core(
					source,
					entry,
					&input_types,
					output_type,
					Limits {
						bytes: remaining_for_worker,
						..Limits::default()
					},
				)
			})
			.map_err(map_prepare_error)?;
		used_retained = used_retained
			.checked_add(worker.retained_bytes())
			.ok_or_else(|| PyMemoryError::new_err("retained worker bytes overflow"))?;
		workers.push(worker);
	}

	let budget_room = bytes
		.checked_sub(actual_vec_bytes)
		.and_then(|n| n.checked_sub(used_retained))
		.ok_or_else(|| {
			PyMemoryError::new_err(format!(
				"prepared {threads} worker kernels exceed bytes={bytes}"
			))
		})?;
	// `workers[0]` was prepared with `Limits { bytes: first_budget }`, where
	// `first_budget = bytes - vec_bytes_est`. Account for any extra retained bytes
	// from workers[1..] and any Vec capacity rounding above `vec_bytes_est`.
	let extra_workers_bytes = used_retained
		.saturating_sub(workers[0].retained_bytes())
		.saturating_add(actual_vec_bytes.saturating_sub(vec_bytes_est));

	Ok(PyKernel {
		slot: KernelSlot::new(workers),
		explain_text,
		budget_room,
		extra_workers_bytes,
		threads,
		morsel_rows,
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

fn outer_metadata_bytes(
	imported_cap: usize,
	extra_owner_bytes: usize,
	borrowed_cols_cap: usize,
	borrowed_meta_bytes: usize,
) -> usize {
	imported_cap
		.saturating_mul(size_of::<ImportedColumn>())
		.saturating_add(extra_owner_bytes)
		.saturating_add(borrowed_cols_cap.saturating_mul(size_of::<BorrowedColumn<'_>>()))
		.saturating_add(borrowed_meta_bytes)
}

#[cfg(test)]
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
	use rnx_core::column::ColumnSlice;

	use crate::morsel::is_memory_cause;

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

	#[test]
	fn eager_pool_equal_post_prepare_room_matches_single_core_at_exact_byte() {
		// Prove the exact eager-pool byte formula using real Vec::<Kernel>::capacity()
		// and real retained_bytes() (no guessed slack): at equal post-prepare room,
		// N=4 workers succeed on the exact byte where N=1 succeeds, and fail 1 byte below.
		let source = "pub fn f(x) { x + 1 }";
		let data = vec![1i64; 500_000];
		let chunks = [Chunk {
			values: ColumnSlice::I64(&data),
			validity: None,
		}];
		let inputs = [Input {
			ty: ColumnType::I64,
			chunks: &chunks,
		}];

		let build_pool =
			|threads: usize, bytes: usize| -> Result<(Vec<Kernel>, usize, usize), ()> {
				let vec_est = threads * size_of::<Kernel>();
				let first = Kernel::prepare_core(
					source,
					"f",
					&[ColumnType::I64],
					ColumnType::I64,
					Limits {
						bytes: bytes.checked_sub(vec_est).ok_or(())?,
						..Limits::default()
					},
				)
				.map_err(|_| ())?;
				let mut workers = Vec::new();
				workers.try_reserve_exact(threads).map_err(|_| ())?;
				let mut used_retained = first.retained_bytes();
				workers.push(first);
				let actual_vec_bytes = workers.capacity() * size_of::<Kernel>();
				for _ in 1..threads {
					let rem = bytes
						.checked_sub(actual_vec_bytes)
						.and_then(|n| n.checked_sub(used_retained))
						.ok_or(())?;
					let w = Kernel::prepare_core(
						source,
						"f",
						&[ColumnType::I64],
						ColumnType::I64,
						Limits {
							bytes: rem,
							..Limits::default()
						},
					)
					.map_err(|_| ())?;
					used_retained += w.retained_bytes();
					workers.push(w);
				}
				let extra_workers_bytes = used_retained
					.saturating_sub(workers[0].retained_bytes())
					.saturating_add(actual_vec_bytes.saturating_sub(vec_est));
				let pool_overhead = actual_vec_bytes + used_retained;
				Ok((workers, extra_workers_bytes, pool_overhead))
			};

		let run_direct = |threads: usize, bytes: usize| -> Result<usize, bool> {
			let (mut workers, extra_bytes, pool_overhead) =
				build_pool(threads, bytes).map_err(|_| true)?;
			workers[0]
				.map(
					&inputs,
					Options {
						work: 1 << 24,
						executor_limits: ExecutorLimits::default(),
						mode: Mode::Auto,
						adapter_bytes: extra_bytes,
					},
					|| false,
				)
				.map(|_| pool_overhead)
				.map_err(|err| is_memory_cause(&err.cause))
		};

		// Binary search the exact 1-byte ceiling B1 for threads=1.
		let mut lo = 3 << 20;
		let mut hi = 8 << 20;
		assert_eq!(run_direct(1, lo), Err(true));
		let overhead_1 = run_direct(1, hi).unwrap();
		while lo + 1 < hi {
			let mid = lo + (hi - lo) / 2;
			if run_direct(1, mid).is_ok() {
				hi = mid;
			} else {
				lo = mid;
			}
		}
		let b1_exact = hi;
		assert_eq!(run_direct(1, b1_exact), Ok(overhead_1));
		assert_eq!(run_direct(1, b1_exact - 1), Err(true));

		// Measure exact pool_overhead for threads=4 and shift B1 by the exact delta.
		let overhead_4 = run_direct(4, 16 << 20).unwrap();
		assert!(overhead_4 > overhead_1);
		let b4_exact = b1_exact + (overhead_4 - overhead_1);
		assert_eq!(run_direct(4, b4_exact), Ok(overhead_4));
		assert_eq!(run_direct(4, b4_exact - 1), Err(true));
	}
}
