# The six crumble kernels in Julia, using Base and the standard libraries only.
#
#   julia --threads=T,0 kernel.jl LANE KERNEL N PASSES T
#
# base:  the one-line Base or LinearAlgebra call a Julia user writes first.
# tuned: @inbounds @simd loops. With more than one thread, each pass splits
#        the range into one contiguous chunk per thread under
#        Threads.@threads :static and combines partial sums in chunk order.
# Totals match the rnx programs and ParKernel.scala, so all print the same checksum.
# `probe` instead prints the thread, BLAS and CPU settings as JSON.
using LinearAlgebra

const SINK = Ref(0.0)

@inline bounds(n, parts, t) = (div((t - 1) * n, parts) + 1, div(t * n, parts))

function ssum(x, lo, hi)
	s = 0.0
	@inbounds @simd for i in lo:hi
		s += x[i]
	end
	s
end

function sdot(x, y, lo, hi)
	s = 0.0
	@inbounds @simd for i in lo:hi
		s += x[i] * y[i]
	end
	s
end

function spositive(x, lo, hi)
	s = 0.0
	@inbounds @simd for i in lo:hi
		v = x[i]
		s += ifelse(v > 0.0, v, 0.0)
	end
	s
end

function saxpy!(y, x, lo, hi)
	@inbounds @simd for i in lo:hi
		y[i] = y[i] + 0.5 * x[i]
	end
end

function sfused!(z, x, y, lo, hi)
	@inbounds @simd for i in lo:hi
		z[i] = x[i] * y[i] + x[i]
	end
end

# A scan carries acc from one element to the next, so it has no @simd.
function sscan!(z, x, lo, hi, acc)
	@inbounds for i in lo:hi
		acc += x[i]
		z[i] = acc
	end
	acc
end

function reduce_chunks(f::F, n) where {F}
	nt = Threads.nthreads()
	nt == 1 && return f(1, n)
	parts = Vector{Float64}(undef, nt)
	Threads.@threads :static for t in 1:nt
		lo, hi = bounds(n, nt, t)
		parts[t] = f(lo, hi)
	end
	foldl(+, parts)
end

function each_chunk(f::F, n) where {F}
	nt = Threads.nthreads()
	if nt == 1
		f(1, n)
	else
		Threads.@threads :static for t in 1:nt
			lo, hi = bounds(n, nt, t)
			f(lo, hi)
		end
	end
	nothing
end

# Chunk totals, their exclusive prefix, then each chunk scanned from its offset.
function scan!(z, x)
	n = length(x)
	nt = Threads.nthreads()
	nt == 1 && return sscan!(z, x, 1, n, 0.0)
	offsets = Vector{Float64}(undef, nt)
	Threads.@threads :static for t in 1:nt
		lo, hi = bounds(n, nt, t)
		offsets[t] = ssum(x, lo, hi)
	end
	acc = 0.0
	for t in 1:nt
		acc, offsets[t] = acc + offsets[t], acc
	end
	Threads.@threads :static for t in 1:nt
		lo, hi = bounds(n, nt, t)
		sscan!(z, x, lo, hi, offsets[t])
	end
	z[n]
end

function tuned(kernel::Symbol, x, y, z)::Float64
	n = length(x)
	if kernel === :sum
		reduce_chunks((lo, hi) -> ssum(x, lo, hi), n)
	elseif kernel === :dot
		reduce_chunks((lo, hi) -> sdot(x, y, lo, hi), n)
	elseif kernel === :filtered
		reduce_chunks((lo, hi) -> spositive(x, lo, hi), n)
	elseif kernel === :axpy
		each_chunk((lo, hi) -> saxpy!(y, x, lo, hi), n)
		0.0
	elseif kernel === :fused
		each_chunk((lo, hi) -> sfused!(z, x, y, lo, hi), n)
		0.0
	elseif kernel === :cumsum
		scan!(z, x)
	else
		error("unknown kernel $kernel")
	end
end

function base(kernel::Symbol, x, y, z)::Float64
	if kernel === :sum
		sum(x)
	elseif kernel === :dot
		dot(x, y)
	elseif kernel === :filtered
		sum(v for v in x if v > 0.0)
	elseif kernel === :axpy
		y .+= 0.5 .* x
		0.0
	elseif kernel === :fused
		z .= x .* y .+ x
		0.0
	elseif kernel === :cumsum
		cumsum!(z, x)
		z[end]
	else
		error("unknown kernel $kernel")
	end
end

function probe()
	config = BLAS.get_config().loaded_libs
	print("{\"threads\":", Threads.nthreads(), ",\"interactive\":", Threads.nthreads(:interactive),
		",\"gc_threads\":", Threads.ngcthreads(), ",\"cpu_threads\":", Sys.CPU_THREADS,
		",\"blas_threads\":", BLAS.get_num_threads(), ",\"blas\":\"", join((basename(l.libname) for l in config), ","),
		"\",\"cpu\":\"", Sys.CPU_NAME, "\",\"version\":\"", VERSION, "\"}\n")
end

function main(args)
	args[1] == "probe" && return probe()
	length(args) == 5 || error("usage: kernel.jl LANE KERNEL N PASSES THREADS")
	lane, kernel = args[1], Symbol(args[2])
	n, passes, threads = parse(Int, args[3]), parse(Int, args[4]), parse(Int, args[5])
	Threads.nthreads() == threads && Threads.nthreads(:interactive) == 0 ||
		error("expected $threads default threads and no interactive threads")
	pass = lane == "base" ? base : lane == "tuned" ? tuned : error("unknown lane $lane")
	x = Vector{Float64}(undef, n)
	y = Vector{Float64}(undef, n)
	z = zeros(n)
	@inbounds for i in 1:n
		j = i - 1
		x[i] = (j * 37 % 64) * 0.25 - 8.0
		y[i] = (j * 11 % 32) * 0.5 - 8.0
	end
	# Two untimed passes compile every method first. They write a copy, so
	# in-place AXPY still starts from the original y.
	warm = copy(y)
	for _ in 1:2
		SINK[] = pass(kernel, x, warm, z)
	end
	total = 0.0
	for p in 0:passes-1
		r = pass(kernel, x, y, z)
		total += kernel === :fused ? z[p % n + 1] : r
	end
	if kernel === :axpy
		total += foldl(+, y)
	end
	println(total)
end

main(ARGS)
