//! Multi-core morsel execution over immutable borrowed columns.
//!
//! Safety and correctness guarantees:
//! - Zero `unsafe` code in this module: the final output buffer (and optional
//!   validity bitmap) is fallibly allocated once via zeroed POD helpers and
//!   split into disjoint mutable morsel slices via `slice::chunks_mut` on
//!   64-row (8-byte) boundaries, then distributed through `std::thread::scope`
//!   with fallible `std::thread::Builder::spawn_scoped`.
//! - Exact work and error parity: callers enter parallel execution only when
//!   `checked_mul(total_len, row_charge) <= work_budget`, so no morsel can ever
//!   exhaust work and the earliest failing morsel/row always matches single-core
//!   execution in both exception type and message.
//! - Complete memory accounting: every live allocation (retained worker plans,
//!   worker table, outer/queue/worker/descriptor capacities, final output
//!   capacity, and `active_workers * worker_room`) is preflighted with fallible
//!   reserves before launch and sums to at most `limits.bytes`.
//! - Cooperative cancellation: Python signals are polled before launch, bounded
//!   during job construction, inside worker 0's callback, outside the completion
//!   mutex while waiting on helper threads, and once more before committing
//!   `completed=true`.

use std::collections::VecDeque;
use std::mem::size_of;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Condvar, Mutex};
use std::thread;
use std::time::Duration;

use rnx_core::column::{
	Cause, Chunk, ColumnRefusal, ColumnType, ColumnValues, Error as ColumnError, ExecutorLimits,
	Input, Kernel, Mode, Observation, Options, Path,
};

use crate::arrow_c::{
	BorrowedChunk, try_alloc_zeroed_f64, try_alloc_zeroed_i64, try_alloc_zeroed_u8,
};

const MIN_WORKER_SCRATCH_BYTES: usize = 64 * 1024;
const CANCEL_POLL_WAIT: Duration = Duration::from_millis(5);
const SETUP_POLL_STRIDE: usize = 4096;

/// Structured error from constructing `BorrowedColumn` (separates OOM from length overflow).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BorrowedColumnError {
	Allocation(&'static str),
	LengthOverflow(&'static str),
}

pub(crate) fn is_memory_cause(cause: &Cause) -> bool {
	use rnx_core::rune::execution::error::ErrorKind;
	match cause {
		Cause::Memory => true,
		Cause::Core(failure) => matches!(
			failure.error.kind,
			ErrorKind::Allocation | ErrorKind::StoreCapacity
		),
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

/// Validated multi-chunk column with O(log C) prefix-sum lookup for morsel slicing.
pub struct BorrowedColumn<'a> {
	pub ty: ColumnType,
	pub chunks: Vec<BorrowedChunk<'a>>,
	pub chunk_ends: Vec<usize>,
	pub total_len: usize,
}

impl<'a> BorrowedColumn<'a> {
	pub fn new(
		ty: ColumnType,
		chunks: Vec<BorrowedChunk<'a>>,
	) -> Result<Self, BorrowedColumnError> {
		let mut chunk_ends = Vec::new();
		chunk_ends.try_reserve_exact(chunks.len()).map_err(|_| {
			BorrowedColumnError::Allocation("failed to allocate column chunk index")
		})?;
		let mut total_len = 0usize;
		for chunk in &chunks {
			total_len =
				total_len
					.checked_add(chunk.len())
					.ok_or(BorrowedColumnError::LengthOverflow(
						"column row count exceeds usize",
					))?;
			chunk_ends.push(total_len);
		}
		Ok(Self {
			ty,
			chunks,
			chunk_ends,
			total_len,
		})
	}

	pub fn has_validity(&self) -> bool {
		self.chunks.iter().any(|c| c.validity.is_some())
	}

	pub fn metadata_bytes(&self) -> usize {
		self.chunks
			.capacity()
			.saturating_mul(size_of::<BorrowedChunk<'_>>())
			.saturating_add(
				self.chunk_ends
					.capacity()
					.saturating_mul(size_of::<usize>()),
			)
	}

	/// Compute the exact maximum number of non-empty chunks overlapping any
	/// `[m * morsel_rows .. (m + 1) * morsel_rows)` morsel in O(C) time with
	/// zero allocations.
	pub fn max_chunks_per_morsel(&self, morsel_rows: usize) -> usize {
		if self.chunks.len() <= 1 {
			return self.chunks.iter().filter(|c| c.len() > 0).count();
		}
		let mut max_count = 0usize;
		let mut cur_morsel = usize::MAX;
		let mut cur_count = 0usize;
		let mut pos = 0usize;
		for chunk in &self.chunks {
			let clen = chunk.len();
			if clen == 0 {
				continue;
			}
			let start_m = pos / morsel_rows;
			let end_m = (pos + clen - 1) / morsel_rows;
			if start_m == cur_morsel {
				cur_count += 1;
			} else {
				max_count = max_count.max(cur_count);
				cur_count = 1;
				cur_morsel = start_m;
			}
			if end_m > start_m {
				max_count = max_count.max(cur_count);
				cur_morsel = end_m;
				cur_count = 1;
			}
			pos += clen;
		}
		max_count.max(cur_count)
	}

	/// Fill `out` with zero-copy `rnx::column::Chunk` slices covering `[start .. start + len)`.
	///
	/// Caller pre-reserves `out` to at least `max_chunks_per_morsel(morsel_rows)` so
	/// this never reallocates inside a worker thread.
	pub fn slice_into(&self, start: usize, len: usize, out: &mut Vec<Chunk<'a>>) {
		out.clear();
		if len == 0 {
			return;
		}
		let end = start + len;
		let mut idx = self
			.chunk_ends
			.partition_point(|&chunk_end| chunk_end <= start);
		let mut pos = start;
		while pos < end {
			let chunk = self.chunks[idx];
			let clen = chunk.len();
			let chunk_end = self.chunk_ends[idx];
			let chunk_start = chunk_end - clen;
			if clen > 0 {
				let take = (chunk_end - pos).min(end - pos);
				out.push(chunk.subslice(pos - chunk_start, take));
				pos += take;
			}
			idx += 1;
		}
	}
}

/// Signal polling hook implemented by the caller thread (worker 0).
pub trait CancelPoller {
	/// Periodic poll invoked inside `Kernel::map`'s cancellation callback.
	fn is_canceled(&mut self) -> bool;
	/// Immediate poll invoked outside locks (before launch, during setup, waiting, and pre-commit).
	fn poll_now(&mut self) -> bool;
}

#[allow(clippy::large_enum_variant)]
pub enum ParallelOutcome {
	/// Tight budget cannot fit >= 2 parallel workers plus the pre-allocated output
	/// and worst-case per-morsel descriptors; caller runs direct single-core on worker 0.
	FallbackSingleCore,
	/// A worker hit a memory refusal (e.g., variable-size plan scratch or replay frame
	/// exceeded its per-worker share); parallel output was discarded and caller should
	/// rerun the whole call directly on worker 0 with the full work budget and report
	/// these prior attempts/replays in `last_path()`.
	MemoryFallbackToDirect { attempts: usize, replays: usize },
	/// Fallible allocation failed before worker launch.
	MemoryExhausted { obs: Observation, message: String },
	/// OS refused to spawn a scoped worker thread; all already-spawned helpers were
	/// canceled and joined cleanly.
	SpawnError { obs: Observation, message: String },
	/// All morsels completed within byte and work limits.
	Ok {
		values: ColumnValues,
		validity: Option<Vec<u8>>,
		len: usize,
		obs: Observation,
	},
	/// A worker failed with a `Kernel::map` error (earliest morsel, global `err.row`).
	KernelError {
		worker_idx: usize,
		err: ColumnError,
		obs: Observation,
	},
	/// Hard cancellation (`SIGINT` / signal error) stopped execution before commit.
	Canceled { obs: Observation },
}

enum OutputBuffer {
	I64(Vec<i64>),
	F64(Vec<f64>),
	Bool(Vec<u8>),
}

impl OutputBuffer {
	fn try_alloc_zeroed(ty: ColumnType, len: usize) -> Result<(Self, usize), &'static str> {
		match ty {
			ColumnType::I64 => {
				let v = try_alloc_zeroed_i64(len)?;
				let bytes = v.capacity().saturating_mul(size_of::<i64>());
				Ok((Self::I64(v), bytes))
			}
			ColumnType::F64 => {
				let v = try_alloc_zeroed_f64(len)?;
				let bytes = v.capacity().saturating_mul(size_of::<f64>());
				Ok((Self::F64(v), bytes))
			}
			ColumnType::Bool => {
				let v = try_alloc_zeroed_u8(len.div_ceil(8))?;
				let bytes = v.capacity();
				Ok((Self::Bool(v), bytes))
			}
			_ => unreachable!("verified wide output type"),
		}
	}

	fn into_column_values(self) -> ColumnValues {
		match self {
			Self::I64(v) => ColumnValues::I64(v),
			Self::F64(v) => ColumnValues::F64(v),
			Self::Bool(v) => ColumnValues::Bool(v),
		}
	}
}

enum OutputSlice<'a> {
	I64(&'a mut [i64]),
	F64(&'a mut [f64]),
	Bool(&'a mut [u8]),
}

struct MorselJob<'a> {
	index: usize,
	start: usize,
	len: usize,
	values: OutputSlice<'a>,
	validity: Option<&'a mut [u8]>,
}

#[derive(Default)]
struct WorkerStats {
	valid_rows: usize,
	attempts: usize,
	replays: usize,
	any_avx2: bool,
	any_scalar_primitives: bool,
	any_scalar_fallback: bool,
	any_replay: bool,
	earliest_refusal: Option<(usize, ColumnRefusal)>,
}

impl WorkerStats {
	fn record(&mut self, morsel_idx: usize, obs: &Observation) {
		self.valid_rows = self.valid_rows.saturating_add(obs.valid_rows);
		self.attempts = self.attempts.saturating_add(obs.attempts);
		self.replays = self.replays.saturating_add(obs.replays);
		match obs.path {
			Some(Path::Avx2) => self.any_avx2 = true,
			Some(Path::ScalarPrimitives) => self.any_scalar_primitives = true,
			Some(Path::ScalarFallback) => self.any_scalar_fallback = true,
			Some(Path::Replay) => self.any_replay = true,
			Some(Path::Canceled) | None => {}
		}
		if let Some(refusal) = obs.refusal {
			let replace = self
				.earliest_refusal
				.is_none_or(|(prev_idx, _)| morsel_idx < prev_idx);
			if replace {
				self.earliest_refusal = Some((morsel_idx, refusal));
			}
		}
	}
}

#[allow(clippy::large_enum_variant)]
struct WorkerFailure {
	morsel_idx: usize,
	worker_idx: usize,
	err: ColumnError,
	obs: Observation,
}

struct HelperDoneGuard<'a> {
	state: &'a (Mutex<usize>, Condvar),
}

impl Drop for HelperDoneGuard<'_> {
	fn drop(&mut self) {
		let (lock, cv) = self.state;
		let mut rem = lock.lock().unwrap_or_else(|p| p.into_inner());
		*rem = rem.saturating_sub(1);
		if *rem == 0 {
			cv.notify_one();
		}
	}
}

fn estimated_output_bytes(ty: ColumnType, len: usize, any_validity: bool) -> Option<usize> {
	let val_bytes = match ty {
		ColumnType::I64 | ColumnType::F64 => len.checked_mul(8)?,
		ColumnType::Bool => len.div_ceil(8),
		_ => unreachable!("verified wide output type"),
	};
	let valid_bytes = if any_validity { len.div_ceil(8) } else { 0 };
	val_bytes.checked_add(valid_bytes)
}

fn push_morsel_jobs<'a, I>(
	jobs: &mut VecDeque<MorselJob<'a>>,
	values_iter: I,
	mut valid_iter: Option<std::slice::ChunksMut<'a, u8>>,
	total_len: usize,
	morsel_rows: usize,
	poller: &mut impl CancelPoller,
) -> bool
where
	I: Iterator<Item = OutputSlice<'a>>,
{
	for (index, values) in values_iter.enumerate() {
		if index > 0 && index.is_multiple_of(SETUP_POLL_STRIDE) && poller.poll_now() {
			return false;
		}
		let start = index * morsel_rows;
		let len = morsel_rows.min(total_len - start);
		let validity = valid_iter
			.as_mut()
			.map(|it| it.next().expect("validity chunk matches morsel count"));
		jobs.push_back(MorselJob {
			index,
			start,
			len,
			values,
			validity,
		});
	}
	true
}

/// Execute `columns` in parallel morsels across `workers`.
///
/// Preconditions:
/// - `workers.len() >= 2`
/// - `morsel_rows >= 64 && morsel_rows % 64 == 0`
/// - `total_len > morsel_rows`
/// - all columns in `columns` have `col.total_len == total_len`
/// - `workers[0].row_charge()` is `Some(q)` with `total_len.checked_mul(q) <= Some(work_budget)`
#[allow(clippy::too_many_arguments)]
pub fn execute_parallel<'a>(
	workers: &mut [Kernel],
	columns: &[BorrowedColumn<'a>],
	output_type: ColumnType,
	total_len: usize,
	morsel_rows: usize,
	budget_room: usize,
	outer_adapter_bytes: usize,
	work_budget: usize,
	poller: &mut impl CancelPoller,
) -> ParallelOutcome {
	execute_parallel_with_min_scratch(
		workers,
		columns,
		output_type,
		total_len,
		morsel_rows,
		budget_room,
		outer_adapter_bytes,
		work_budget,
		MIN_WORKER_SCRATCH_BYTES,
		poller,
	)
}

#[allow(clippy::too_many_arguments)]
fn execute_parallel_with_min_scratch<'a>(
	workers: &mut [Kernel],
	columns: &[BorrowedColumn<'a>],
	output_type: ColumnType,
	total_len: usize,
	morsel_rows: usize,
	budget_room: usize,
	outer_adapter_bytes: usize,
	work_budget: usize,
	min_worker_scratch: usize,
	poller: &mut impl CancelPoller,
) -> ParallelOutcome {
	debug_assert!(workers.len() >= 2);
	debug_assert!(!columns.is_empty() && columns.len() <= 3);
	debug_assert!(morsel_rows >= 64 && morsel_rows.is_multiple_of(64));
	debug_assert!(total_len > morsel_rows);
	debug_assert!(
		workers[0]
			.row_charge()
			.and_then(|q| total_len.checked_mul(q))
			.is_some_and(|needed| needed <= work_budget)
	);

	// Check pending Python signals before allocating or launching threads.
	if poller.poll_now() {
		return ParallelOutcome::Canceled {
			obs: Observation {
				path: Some(Path::Canceled),
				rows: total_len,
				..Observation::default()
			},
		};
	}

	let arity = columns.len();
	let any_validity = columns.iter().any(BorrowedColumn::has_validity);
	let num_morsels = total_len.div_ceil(morsel_rows);
	let max_workers = workers.len().min(num_morsels);

	let Some(est_final_bytes) = estimated_output_bytes(output_type, total_len, any_validity) else {
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "output buffer byte size overflow".to_owned(),
		};
	};
	let Some(est_morsel_bytes) = estimated_output_bytes(output_type, morsel_rows, any_validity)
	else {
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "morsel buffer byte size overflow".to_owned(),
		};
	};

	// Exact worst-case chunk count any single morsel can touch per column (O(C)).
	let mut max_chunks_per_col = [0usize; 3];
	let mut worst_chunk_count = 0usize;
	for (i, col) in columns.iter().enumerate() {
		let c = col.max_chunks_per_morsel(morsel_rows);
		max_chunks_per_col[i] = c;
		worst_chunk_count = worst_chunk_count.saturating_add(c);
	}

	// Preflight ALL live allocations:
	// - `jobs` queue (`num_morsels * size_of::<MorselJob>`)
	// - per-worker fixed structs + pre-sized `chunk_bufs` (zero growth in workers)
	// - per-worker `Kernel::map` room: morsel output + `rnx` internal descriptors + scratch
	let Some(queue_bytes_est) = num_morsels.checked_mul(size_of::<MorselJob<'_>>()) else {
		return ParallelOutcome::FallbackSingleCore;
	};
	let Some(per_worker_chunk_buf_bytes) = worst_chunk_count
		.checked_mul(size_of::<Chunk<'_>>())
		.and_then(|n| n.checked_add(arity.saturating_mul(size_of::<Vec<Chunk<'_>>>())))
	else {
		return ParallelOutcome::FallbackSingleCore;
	};
	let per_worker_fixed_est = size_of::<WorkerStats>()
		.saturating_add(size_of::<Option<WorkerFailure>>())
		.saturating_add(size_of::<Vec<Vec<Chunk<'_>>>>())
		.saturating_add(per_worker_chunk_buf_bytes);
	// `rnx::column::views::descriptors` allocates one `ColumnChunk` (~size_of::<Chunk>) per
	// input chunk plus small per-column Vec headers; charge 2x Chunk size per worst-case chunk
	// plus fixed scratch headroom so fragmented/skewed streams downshift or fall back cleanly.
	let Some(rnx_desc_bound) = worst_chunk_count
		.checked_mul(size_of::<Chunk<'_>>().saturating_mul(2))
		.and_then(|n| n.checked_add(arity.saturating_mul(64)))
	else {
		return ParallelOutcome::FallbackSingleCore;
	};
	let min_worker_room = est_morsel_bytes
		.saturating_add(rnx_desc_bound)
		.saturating_add(min_worker_scratch);
	let Some(per_worker_total) = per_worker_fixed_est.checked_add(min_worker_room) else {
		return ParallelOutcome::FallbackSingleCore;
	};

	let Some(rem_for_workers) = budget_room
		.checked_sub(outer_adapter_bytes)
		.and_then(|n| n.checked_sub(est_final_bytes))
		.and_then(|n| n.checked_sub(queue_bytes_est))
	else {
		return ParallelOutcome::FallbackSingleCore;
	};

	let affordable_workers = rem_for_workers / per_worker_total;
	if affordable_workers < 2 {
		return ParallelOutcome::FallbackSingleCore;
	}
	let active_workers = max_workers.min(affordable_workers);

	// Fallibly pre-allocate final output buffer and optional validity bitmap.
	let (mut out_buf, actual_val_bytes) =
		match OutputBuffer::try_alloc_zeroed(output_type, total_len) {
			Ok(pair) => pair,
			Err(msg) => {
				return ParallelOutcome::MemoryExhausted {
					obs: Observation {
						rows: total_len,
						..Observation::default()
					},
					message: msg.to_owned(),
				};
			}
		};
	let mut out_validity = if any_validity {
		match try_alloc_zeroed_u8(total_len.div_ceil(8)) {
			Ok(v) => Some(v),
			Err(msg) => {
				return ParallelOutcome::MemoryExhausted {
					obs: Observation {
						rows: total_len,
						..Observation::default()
					},
					message: msg.to_owned(),
				};
			}
		}
	} else {
		None
	};
	let actual_valid_bytes = out_validity.as_ref().map_or(0, Vec::capacity);
	let actual_final_bytes = actual_val_bytes.saturating_add(actual_valid_bytes);

	// Build disjoint morsel jobs directly from iterators (no intermediate Vec<OutputSlice>).
	let mut jobs: VecDeque<MorselJob<'_>> = VecDeque::new();
	if jobs.try_reserve_exact(num_morsels).is_err() {
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "failed to allocate morsel queue".to_owned(),
		};
	}

	let bit_morsel_bytes = morsel_rows / 8;
	let valid_iter = out_validity
		.as_mut()
		.map(|v| v.chunks_mut(bit_morsel_bytes));
	let setup_ok = match &mut out_buf {
		OutputBuffer::I64(v) => push_morsel_jobs(
			&mut jobs,
			v.chunks_mut(morsel_rows).map(OutputSlice::I64),
			valid_iter,
			total_len,
			morsel_rows,
			poller,
		),
		OutputBuffer::F64(v) => push_morsel_jobs(
			&mut jobs,
			v.chunks_mut(morsel_rows).map(OutputSlice::F64),
			valid_iter,
			total_len,
			morsel_rows,
			poller,
		),
		OutputBuffer::Bool(v) => push_morsel_jobs(
			&mut jobs,
			v.chunks_mut(bit_morsel_bytes).map(OutputSlice::Bool),
			valid_iter,
			total_len,
			morsel_rows,
			poller,
		),
	};
	if !setup_ok {
		return ParallelOutcome::Canceled {
			obs: Observation {
				path: Some(Path::Canceled),
				rows: total_len,
				..Observation::default()
			},
		};
	}

	// Fallibly allocate per-worker bookkeeping and pre-sized chunk buffers BEFORE launch.
	let mut stats_per_worker: Vec<WorkerStats> = Vec::new();
	if stats_per_worker.try_reserve_exact(active_workers).is_err() {
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "failed to allocate worker statistics".to_owned(),
		};
	}
	for _ in 0..active_workers {
		stats_per_worker.push(WorkerStats::default());
	}

	let mut failure_per_worker: Vec<Option<WorkerFailure>> = Vec::new();
	if failure_per_worker
		.try_reserve_exact(active_workers)
		.is_err()
	{
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "failed to allocate worker failure slots".to_owned(),
		};
	}
	for _ in 0..active_workers {
		failure_per_worker.push(None);
	}

	let mut worker_chunk_bufs: Vec<Vec<Vec<Chunk<'a>>>> = Vec::new();
	if worker_chunk_bufs.try_reserve_exact(active_workers).is_err() {
		return ParallelOutcome::MemoryExhausted {
			obs: Observation {
				rows: total_len,
				..Observation::default()
			},
			message: "failed to allocate worker chunk buffer table".to_owned(),
		};
	}
	let mut actual_chunk_bufs_bytes = worker_chunk_bufs
		.capacity()
		.saturating_mul(size_of::<Vec<Vec<Chunk<'_>>>>());
	for _ in 0..active_workers {
		let mut bufs: Vec<Vec<Chunk<'a>>> = Vec::new();
		if bufs.try_reserve_exact(arity).is_err() {
			return ParallelOutcome::MemoryExhausted {
				obs: Observation {
					rows: total_len,
					..Observation::default()
				},
				message: "failed to allocate per-worker chunk buffers".to_owned(),
			};
		}
		actual_chunk_bufs_bytes = actual_chunk_bufs_bytes
			.saturating_add(bufs.capacity().saturating_mul(size_of::<Vec<Chunk<'_>>>()));
		for &cap in &max_chunks_per_col[..arity] {
			let mut v: Vec<Chunk<'a>> = Vec::new();
			if v.try_reserve_exact(cap).is_err() {
				return ParallelOutcome::MemoryExhausted {
					obs: Observation {
						rows: total_len,
						..Observation::default()
					},
					message: "failed to allocate morsel chunk descriptor buffer".to_owned(),
				};
			}
			actual_chunk_bufs_bytes = actual_chunk_bufs_bytes
				.saturating_add(v.capacity().saturating_mul(size_of::<Chunk<'_>>()));
			bufs.push(v);
		}
		worker_chunk_bufs.push(bufs);
	}

	let actual_overhead_bytes = jobs
		.capacity()
		.saturating_mul(size_of::<MorselJob<'_>>())
		.saturating_add(
			stats_per_worker
				.capacity()
				.saturating_mul(size_of::<WorkerStats>()),
		)
		.saturating_add(
			failure_per_worker
				.capacity()
				.saturating_mul(size_of::<Option<WorkerFailure>>()),
		)
		.saturating_add(actual_chunk_bufs_bytes);

	// Re-verify exact budget with actual Vec/VecDeque capacities before launching threads.
	let Some(morsel_room_total) = budget_room
		.checked_sub(outer_adapter_bytes)
		.and_then(|n| n.checked_sub(actual_overhead_bytes))
		.and_then(|n| n.checked_sub(actual_final_bytes))
	else {
		return ParallelOutcome::FallbackSingleCore;
	};
	let worker_room = morsel_room_total / active_workers;
	if worker_room < min_worker_room {
		return ParallelOutcome::FallbackSingleCore;
	}

	// Final signal check right before spawning threads.
	if poller.poll_now() {
		return ParallelOutcome::Canceled {
			obs: Observation {
				path: Some(Path::Canceled),
				rows: total_len,
				..Observation::default()
			},
		};
	}

	let queue = Mutex::new(jobs);
	let stop_after_morsel = AtomicUsize::new(usize::MAX);
	let hard_cancel = AtomicBool::new(false);
	let helper_state = (Mutex::new(0usize), Condvar::new());

	let active_slice = &mut workers[..active_workers];
	let (worker0_slice, helper_workers) = active_slice.split_at_mut(1);
	let worker0 = &mut worker0_slice[0];
	let (stats0_slice, helper_stats) = stats_per_worker.split_at_mut(1);
	let stats0 = &mut stats0_slice[0];
	let (fail0_slice, helper_fails) = failure_per_worker.split_at_mut(1);
	let fail0 = &mut fail0_slice[0];
	let (bufs0_slice, helper_bufs) = worker_chunk_bufs.split_at_mut(1);
	let bufs0 = &mut bufs0_slice[0];

	let run_worker = |worker_idx: usize,
	                  worker: &mut Kernel,
	                  stats: &mut WorkerStats,
	                  failure_slot: &mut Option<WorkerFailure>,
	                  chunk_bufs: &mut [Vec<Chunk<'a>>],
	                  mut poller_opt: Option<&mut dyn CancelPoller>| {
		let worker_cap = worker
			.limits()
			.bytes
			.saturating_sub(worker.retained_bytes());
		debug_assert!(worker_cap >= worker_room);
		let worker_adapter_bytes = worker_cap.saturating_sub(worker_room);

		let mut reusable_f64: Option<Vec<f64>> = None;

		loop {
			if hard_cancel.load(Ordering::Acquire) {
				break;
			}
			let job = {
				let mut q = queue.lock().unwrap_or_else(|p| p.into_inner());
				match q.front() {
					Some(front) if front.index < stop_after_morsel.load(Ordering::Acquire) => {
						q.pop_front()
					}
					_ => None,
				}
			};
			let Some(job) = job else {
				break;
			};

			for (col, buf) in columns.iter().zip(chunk_bufs.iter_mut()) {
				let cap_before = buf.capacity();
				col.slice_into(job.start, job.len, buf);
				debug_assert_eq!(buf.capacity(), cap_before);
			}
			// Stack-allocated inputs slice (arity is 1..=3): zero heap allocation per job.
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
			for (i, (col, buf)) in columns.iter().zip(chunk_bufs.iter()).enumerate() {
				inputs_arr[i] = Input {
					ty: col.ty,
					chunks: buf.as_slice(),
				};
			}
			let inputs = &inputs_arr[..arity];

			let options = Options {
				work: work_budget,
				executor_limits: ExecutorLimits::default(),
				mode: Mode::Auto,
				adapter_bytes: worker_adapter_bytes,
			};

			let job_idx = job.index;
			let mut cancel_cb = || -> bool {
				if hard_cancel.load(Ordering::Relaxed)
					|| job_idx >= stop_after_morsel.load(Ordering::Relaxed)
				{
					return true;
				}
				if let Some(p) = poller_opt.as_deref_mut()
					&& p.is_canceled()
				{
					hard_cancel.store(true, Ordering::Release);
					return true;
				}
				false
			};

			let map_res = if output_type == ColumnType::F64 {
				worker.map_reusing(inputs, options, reusable_f64.take(), &mut cancel_cb)
			} else {
				worker.map(inputs, options, &mut cancel_cb)
			};

			match map_res {
				Ok(output) => {
					let obs = worker.last_path().clone();
					stats.record(job.index, &obs);
					match (job.values, output.values) {
						(OutputSlice::I64(dst), ColumnValues::I64(src)) => {
							dst.copy_from_slice(&src);
						}
						(OutputSlice::F64(dst), ColumnValues::F64(src)) => {
							dst.copy_from_slice(&src);
							reusable_f64 = Some(src);
						}
						(OutputSlice::Bool(dst), ColumnValues::Bool(src)) => {
							dst.copy_from_slice(&src);
						}
						_ => unreachable!("output dtype matches kernel output_type"),
					}
					if let Some(dst) = job.validity {
						if let Some(src) = output.validity {
							dst.copy_from_slice(&src);
						} else {
							dst.fill(0xFFu8);
							let rem_bits = job.len % 8;
							if rem_bits != 0
								&& let Some(last) = dst.last_mut()
							{
								*last = (1u8 << rem_bits) - 1;
							}
						}
					}
				}
				Err(mut err) => {
					if matches!(err.cause, Cause::Canceled) {
						// Either hard_cancel (SIGINT) or an earlier morsel already failed.
						break;
					}
					err.row = err.row.map(|local| job.start.saturating_add(local));
					stop_after_morsel.fetch_min(job.index, Ordering::AcqRel);
					let obs = worker.last_path().clone();
					stats.record(job.index, &obs);
					let replace = failure_slot
						.as_ref()
						.is_none_or(|prev_f| job.index < prev_f.morsel_idx);
					if replace {
						*failure_slot = Some(WorkerFailure {
							morsel_idx: job.index,
							worker_idx,
							err,
							obs,
						});
					}
					break;
				}
			}
		}
	};

	let mut spawn_error: Option<String> = None;

	thread::scope(|scope| {
		for (offset, (((worker, stats), fail_slot), bufs)) in helper_workers
			.iter_mut()
			.zip(helper_stats.iter_mut())
			.zip(helper_fails.iter_mut())
			.zip(helper_bufs.iter_mut())
			.enumerate()
		{
			let worker_idx = offset + 1;
			let helper_state_ref = &helper_state;
			{
				let mut rem = helper_state.0.lock().unwrap_or_else(|p| p.into_inner());
				*rem += 1;
			}
			let spawned = thread::Builder::new().spawn_scoped(scope, move || {
				let _done_guard = HelperDoneGuard {
					state: helper_state_ref,
				};
				run_worker(worker_idx, worker, stats, fail_slot, bufs, None);
			});
			if let Err(err) = spawned {
				{
					let (lock, cv) = &helper_state;
					let mut rem = lock.lock().unwrap_or_else(|p| p.into_inner());
					*rem = rem.saturating_sub(1);
					if *rem == 0 {
						cv.notify_one();
					}
				}
				hard_cancel.store(true, Ordering::Release);
				spawn_error = Some(format!("failed to spawn worker thread {worker_idx}: {err}"));
				break;
			}
		}

		if spawn_error.is_none() {
			run_worker(0, worker0, stats0, fail0, bufs0, Some(poller));
		}

		// Wait for all spawned helper threads to finish, always dropping the completion
		// mutex BEFORE invoking `poller.poll_now()` (which calls into Python).
		let (lock, cv) = &helper_state;
		loop {
			let done = {
				let rem = lock.lock().unwrap_or_else(|p| p.into_inner());
				if *rem == 0 {
					true
				} else {
					let (guard, _) = cv
						.wait_timeout(rem, CANCEL_POLL_WAIT)
						.unwrap_or_else(|p| p.into_inner());
					*guard == 0
				}
			};
			if done {
				break;
			}
			if !hard_cancel.load(Ordering::Acquire) && poller.poll_now() {
				hard_cancel.store(true, Ordering::Release);
			}
		}
	});

	// Aggregate observations across all workers.
	let mut total_valid_rows = 0usize;
	let mut total_attempts = 0usize;
	let mut total_replays = 0usize;
	let mut any_avx2 = false;
	let mut any_scalar_primitives = false;
	let mut any_scalar_fallback = false;
	let mut any_replay = false;
	let mut earliest_refusal: Option<(usize, ColumnRefusal)> = None;

	for s in &stats_per_worker {
		total_valid_rows = total_valid_rows.saturating_add(s.valid_rows);
		total_attempts = total_attempts.saturating_add(s.attempts);
		total_replays = total_replays.saturating_add(s.replays);
		any_avx2 |= s.any_avx2;
		any_scalar_primitives |= s.any_scalar_primitives;
		any_scalar_fallback |= s.any_scalar_fallback;
		any_replay |= s.any_replay;
		if let Some((idx, refusal)) = s.earliest_refusal {
			let replace = earliest_refusal.is_none_or(|(prev_idx, _)| idx < prev_idx);
			if replace {
				earliest_refusal = Some((idx, refusal));
			}
		}
	}

	if let Some(message) = spawn_error {
		return ParallelOutcome::SpawnError {
			message,
			obs: Observation {
				path: None,
				rows: total_len,
				valid_rows: total_valid_rows,
				attempts: total_attempts,
				replays: total_replays,
				refusal: None,
				completed: false,
			},
		};
	}

	if hard_cancel.load(Ordering::Acquire) {
		return ParallelOutcome::Canceled {
			obs: Observation {
				path: Some(Path::Canceled),
				rows: total_len,
				valid_rows: total_valid_rows,
				attempts: total_attempts,
				replays: total_replays,
				refusal: None,
				completed: false,
			},
		};
	}

	let earliest_failure = failure_per_worker
		.into_iter()
		.flatten()
		.min_by_key(|f| f.morsel_idx);

	if let Some(failure) = earliest_failure {
		if is_memory_cause(&failure.err.cause) {
			drop(out_buf);
			drop(out_validity);
			return ParallelOutcome::MemoryFallbackToDirect {
				attempts: total_attempts,
				replays: total_replays,
			};
		}
		return ParallelOutcome::KernelError {
			worker_idx: failure.worker_idx,
			err: failure.err,
			obs: Observation {
				path: failure.obs.path,
				rows: total_len,
				valid_rows: total_valid_rows,
				attempts: total_attempts,
				replays: total_replays,
				refusal: failure.obs.refusal,
				completed: false,
			},
		};
	}

	// Final signal poll before committing `completed=true` (catches pending signals
	// even if helper threads completed every morsel before worker 0 polled).
	if poller.poll_now() {
		return ParallelOutcome::Canceled {
			obs: Observation {
				path: Some(Path::Canceled),
				rows: total_len,
				valid_rows: total_valid_rows,
				attempts: total_attempts,
				replays: total_replays,
				refusal: None,
				completed: false,
			},
		};
	}

	let path = if any_replay {
		Some(Path::Replay)
	} else if any_scalar_fallback {
		Some(Path::ScalarFallback)
	} else if any_avx2 && !any_scalar_primitives {
		Some(Path::Avx2)
	} else if any_scalar_primitives {
		Some(Path::ScalarPrimitives)
	} else {
		None
	};

	ParallelOutcome::Ok {
		values: out_buf.into_column_values(),
		validity: out_validity,
		len: total_len,
		obs: Observation {
			path,
			rows: total_len,
			valid_rows: total_valid_rows,
			attempts: total_attempts,
			replays: total_replays,
			refusal: earliest_refusal.map(|(_, r)| r),
			completed: true,
		},
	}
}

#[cfg(test)]
mod tests {
	use super::*;
	use crate::arrow_c::{BorrowedBitSlice, BorrowedValues};
	use rnx_core::column::Limits;

	struct NeverCancel;
	impl CancelPoller for NeverCancel {
		fn is_canceled(&mut self) -> bool {
			false
		}
		fn poll_now(&mut self) -> bool {
			false
		}
	}

	struct ImmediateCancel;
	impl CancelPoller for ImmediateCancel {
		fn is_canceled(&mut self) -> bool {
			true
		}
		fn poll_now(&mut self) -> bool {
			true
		}
	}

	struct CancelOnFinalPoll {
		polls: usize,
	}
	impl CancelPoller for CancelOnFinalPoll {
		fn is_canceled(&mut self) -> bool {
			false
		}
		fn poll_now(&mut self) -> bool {
			self.polls += 1;
			// Polls 1 and 2 are pre-alloc and pre-launch; poll 3+ is pre-commit.
			self.polls >= 3
		}
	}

	#[test]
	fn borrowed_bit_slice_subslice_handles_all_offsets() {
		let raw = [0b1011_0010u8, 0b0100_1101u8, 0b1110_0011u8];
		let bit_at = |i: usize| ((raw[i / 8] >> (i % 8)) & 1) != 0;

		for base_off in 0..8 {
			let full_len = 24 - base_off;
			let base = BorrowedBitSlice {
				bytes: &raw,
				offset: base_off,
				len: full_len,
			};
			for start in 0..=full_len {
				for len in 0..=(full_len - start) {
					let sub = base.subslice(start, len);
					let rnx_bits = sub.to_rnx();
					assert_eq!(rnx_bits.len(), len);
					for k in 0..len {
						assert_eq!(
							rnx_bits.get(k),
							Some(bit_at(base_off + start + k)),
							"mismatch at base_off={base_off} start={start} len={len} k={k}"
						);
					}
				}
			}
		}
	}

	#[test]
	fn max_chunks_per_morsel_exact_on_skewed_and_spanning_chunks() {
		let ones = vec![1i64; 128];
		let tail = vec![2i64; 192];
		// First 64 rows as 64 single-row chunks (morsel 0), remaining 192 rows as 1 chunk (morsels 1..3).
		let mut chunks: Vec<BorrowedChunk<'_>> = (0..64)
			.map(|i| BorrowedChunk {
				values: BorrowedValues::I64(&ones[i..i + 1]),
				validity: None,
			})
			.collect();
		chunks.push(BorrowedChunk {
			values: BorrowedValues::I64(&tail),
			validity: None,
		});
		let col = BorrowedColumn::new(ColumnType::I64, chunks).unwrap();
		assert_eq!(col.total_len, 256);
		assert_eq!(col.max_chunks_per_morsel(64), 64);

		// Chunk spanning morsel boundary: [0..10), [10..100), [100..128) under morsel_rows=64:
		// morsel 0 has 2 chunks ([0..10) and [10..64)), morsel 1 has 2 chunks ([64..100) and [100..128)).
		let span_chunks = vec![
			BorrowedChunk {
				values: BorrowedValues::I64(&ones[0..10]),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&ones[10..100]),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&ones[100..128]),
				validity: None,
			},
		];
		let span_col = BorrowedColumn::new(ColumnType::I64, span_chunks).unwrap();
		assert_eq!(span_col.max_chunks_per_morsel(64), 2);
	}

	#[test]
	fn borrowed_column_slice_into_spans_empty_and_misaligned_chunks() {
		let a = [10i64, 20, 30];
		let b = [40i64, 50, 60, 70, 80];
		let chunks = vec![
			BorrowedChunk {
				values: BorrowedValues::I64(&[]),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&a),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&[]),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&b),
				validity: None,
			},
			BorrowedChunk {
				values: BorrowedValues::I64(&[]),
				validity: None,
			},
		];
		let col = BorrowedColumn::new(ColumnType::I64, chunks).unwrap();
		assert_eq!(col.total_len, 8);

		let mut out = Vec::with_capacity(col.max_chunks_per_morsel(4));
		col.slice_into(2, 4, &mut out);
		assert_eq!(out.len(), 2);
		assert!(matches!(
			out[0].values,
			rnx_core::column::ColumnSlice::I64(&[30])
		));
		assert!(matches!(
			out[1].values,
			rnx_core::column::ColumnSlice::I64(&[40, 50, 60])
		));

		col.slice_into(3, 5, &mut out);
		assert_eq!(out.len(), 1);
		assert!(matches!(
			out[0].values,
			rnx_core::column::ColumnSlice::I64(&[40, 50, 60, 70, 80])
		));
	}

	#[test]
	fn parallel_execution_reports_earliest_overflow_and_honors_pre_and_post_cancel() {
		let source = "pub fn f(x) { x + 1 }";
		let budget = 16 << 20;
		let mut workers: Vec<Kernel> = (0..4)
			.map(|_| {
				Kernel::prepare_core(
					source,
					"f",
					&[ColumnType::I64],
					ColumnType::I64,
					Limits {
						bytes: budget,
						..Limits::default()
					},
				)
				.unwrap()
			})
			.collect();
		let total_retained: usize = workers.iter().map(Kernel::retained_bytes).sum();
		let budget_room = budget - total_retained;

		// Two overflows: row 5 (morsel 0) and row 200 (morsel 3). Must always report row 5.
		let mut data: Vec<i64> = (0..300).collect();
		data[5] = i64::MAX;
		data[200] = i64::MAX;

		let mut poller = NeverCancel;
		for _ in 0..8 {
			let col = BorrowedColumn::new(
				ColumnType::I64,
				vec![BorrowedChunk {
					values: BorrowedValues::I64(&data),
					validity: None,
				}],
			)
			.unwrap();
			match execute_parallel(
				&mut workers,
				&[col],
				ColumnType::I64,
				data.len(),
				64,
				budget_room,
				0,
				1 << 24,
				&mut poller,
			) {
				ParallelOutcome::KernelError { err, obs, .. } => {
					assert_eq!(err.row, Some(5));
					assert!(!obs.completed);
				}
				_ => panic!("expected KernelError at row 5"),
			}
		}

		// Clean data with pre-launch cancel and pre-commit cancel must both cancel cleanly.
		let clean: Vec<i64> = (0..300).collect();
		let col_pre = BorrowedColumn::new(
			ColumnType::I64,
			vec![BorrowedChunk {
				values: BorrowedValues::I64(&clean),
				validity: None,
			}],
		)
		.unwrap();
		let mut pre_cancel = ImmediateCancel;
		assert!(matches!(
			execute_parallel(
				&mut workers,
				&[col_pre],
				ColumnType::I64,
				clean.len(),
				64,
				budget_room,
				0,
				1 << 24,
				&mut pre_cancel,
			),
			ParallelOutcome::Canceled {
				obs: Observation {
					path: Some(Path::Canceled),
					completed: false,
					..
				}
			}
		));

		let col_post = BorrowedColumn::new(
			ColumnType::I64,
			vec![BorrowedChunk {
				values: BorrowedValues::I64(&clean),
				validity: None,
			}],
		)
		.unwrap();
		let mut post_cancel = CancelOnFinalPoll { polls: 0 };
		assert!(matches!(
			execute_parallel(
				&mut workers,
				&[col_post],
				ColumnType::I64,
				clean.len(),
				64,
				budget_room,
				0,
				1 << 24,
				&mut post_cancel,
			),
			ParallelOutcome::Canceled {
				obs: Observation {
					path: Some(Path::Canceled),
					completed: false,
					..
				}
			}
		));
	}

	#[test]
	fn worker_memory_error_triggers_fallback_to_direct_and_wide_plan_matches_serial() {
		// 1. Construct a wide plan with 24 simultaneous live intermediates (~192 KiB
		//    vectorized scratch, well above the 64 KiB admission heuristic).
		let source = "pub fn wide(x) { 			let v0 = x + 1; let v1 = x + 2; let v2 = x + 3; let v3 = x + 4; 			let v4 = x + 5; let v5 = x + 6; let v6 = x + 7; let v7 = x + 8; 			let v8 = x + 9; let v9 = x + 10; let v10 = x + 11; let v11 = x + 12; 			let v12 = x + 13; let v13 = x + 14; let v14 = x + 15; let v15 = x + 16; 			let v16 = x + 17; let v17 = x + 18; let v18 = x + 19; let v19 = x + 20; 			let v20 = x + 21; let v21 = x + 22; let v22 = x + 23; let v23 = x + 24; 			(v0 * v1) + (v1 * v2) + (v2 * v3) + (v3 * v4) + (v4 * v5) + (v5 * v6) 			+ (v6 * v7) + (v7 * v8) + (v8 * v9) + (v9 * v10) + (v10 * v11) + (v11 * v12) 			+ (v12 * v13) + (v13 * v14) + (v14 * v15) + (v15 * v16) + (v16 * v17) + (v17 * v18) 			+ (v18 * v19) + (v19 * v20) + (v20 * v21) + (v21 * v22) + (v22 * v23) + (v23 * v0) 		}";
		let prep_budget = 16 << 20;
		let mut workers: Vec<Kernel> = (0..2)
			.map(|_| {
				Kernel::prepare_core(
					source,
					"wide",
					&[ColumnType::I64],
					ColumnType::I64,
					Limits {
						bytes: prep_budget,
						..Limits::default()
					},
				)
				.unwrap()
			})
			.collect();
		let data: Vec<i64> = (0..128).collect();

		let ref_chunks = [Chunk {
			values: rnx_core::column::ColumnSlice::I64(&data),
			validity: None,
		}];
		let ref_inputs = [Input {
			ty: ColumnType::I64,
			chunks: &ref_chunks,
		}];
		let ref_out = workers[0]
			.map(
				&ref_inputs,
				Options {
					work: 1 << 24,
					executor_limits: ExecutorLimits::default(),
					mode: Mode::Auto,
					adapter_bytes: 0,
				},
				|| false,
			)
			.unwrap();
		let ColumnValues::I64(ref_vals) = ref_out.values else {
			unreachable!();
		};

		// 1a. Find exact minimum room where direct worker 0 succeeds, then run
		//     execute_parallel_with_min_scratch at tight_room = direct_min + 512:
		//     each of 2 parallel workers gets < direct_min/2 (hitting a genuine
		//     CoreSetup(Allocation) / Cause::Memory inside Kernel::map -> returns
		//     MemoryFallbackToDirect), while direct worker 0 at tight_room succeeds!
		let worker0_cap = workers[0]
			.limits()
			.bytes
			.saturating_sub(workers[0].retained_bytes());
		let mut lo = 0usize;
		let mut hi = 64 * 1024;
		while lo + 1 < hi {
			let mid = lo + (hi - lo) / 2;
			let ok = workers[0]
				.map(
					&ref_inputs,
					Options {
						work: 1 << 24,
						executor_limits: ExecutorLimits::default(),
						mode: Mode::Auto,
						adapter_bytes: worker0_cap - mid,
					},
					|| false,
				)
				.is_ok();
			if ok {
				hi = mid;
			} else {
				lo = mid;
			}
		}
		let tight_room = hi + 512;

		let col_tight = BorrowedColumn::new(
			ColumnType::I64,
			vec![BorrowedChunk {
				values: BorrowedValues::I64(&data),
				validity: None,
			}],
		)
		.unwrap();
		let mut poller = NeverCancel;
		let outcome = execute_parallel_with_min_scratch(
			&mut workers,
			&[col_tight],
			ColumnType::I64,
			data.len(),
			64,
			tight_room,
			0,
			1 << 24,
			0,
			&mut poller,
		);
		assert!(
			matches!(
				outcome,
				ParallelOutcome::MemoryFallbackToDirect { attempts, .. } if attempts >= 1
			),
			"expected MemoryFallbackToDirect when worker hits memory refusal (tight_room={tight_room})"
		);
		let direct_after = workers[0]
			.map(
				&ref_inputs,
				Options {
					work: 1 << 24,
					executor_limits: ExecutorLimits::default(),
					mode: Mode::Auto,
					adapter_bytes: worker0_cap - tight_room,
				},
				|| false,
			)
			.unwrap();
		assert!(matches!(direct_after.values, ColumnValues::I64(v) if v == ref_vals));

		// 1b. With normal 64 KiB admission heuristic and budget_room = 180 KiB (per-worker
		//     share ~85 KiB < 192 KiB wide-plan scratch), parallel execution still succeeds
		//     (via replay or direct fallback) and matches T=1 bit-for-bit.
		let col_wide = BorrowedColumn::new(
			ColumnType::I64,
			vec![BorrowedChunk {
				values: BorrowedValues::I64(&data),
				validity: None,
			}],
		)
		.unwrap();
		match execute_parallel(
			&mut workers,
			&[col_wide],
			ColumnType::I64,
			data.len(),
			64,
			180 * 1024,
			0,
			1 << 24,
			&mut poller,
		) {
			ParallelOutcome::Ok {
				values: ColumnValues::I64(vals),
				obs,
				..
			} => {
				assert!(obs.completed);
				assert_eq!(vals, ref_vals);
			}
			ParallelOutcome::MemoryFallbackToDirect { attempts, .. } => {
				assert!(attempts >= 1);
				let direct = workers[0]
					.map(
						&ref_inputs,
						Options {
							work: 1 << 24,
							executor_limits: ExecutorLimits::default(),
							mode: Mode::Auto,
							adapter_bytes: worker0_cap - 180 * 1024,
						},
						|| false,
					)
					.unwrap();
				assert!(matches!(direct.values, ColumnValues::I64(v) if v == ref_vals));
			}
			_ => panic!("expected wide plan to succeed or trigger MemoryFallbackToDirect"),
		}
	}
}
