"""Small independent ports for the cross-runtime compute and AWFY matrix."""

PYTHON = '''def fib(n):
	return n if n < 2 else fib(n - 1) + fib(n - 2)

def sieve():
	flags = [True] * 5000
	count = 0
	for i in range(2, 5001):
		if flags[i - 2]:
			count += 1
			for j in range(i + i, 5001, i):
				flags[j - 2] = False
	assert count == 669
	return count

def permute():
	v = [0] * 6
	count = 0
	def visit(n):
		nonlocal count
		count += 1
		if n:
			j = n - 1
			visit(j)
			for i in range(j, -1, -1):
				v[j], v[i] = v[i], v[j]
				visit(j)
				v[j], v[i] = v[i], v[j]
	visit(6)
	assert count == 8660
	return count

def kernel(seed):
	if NAME == "fib":
		return fib(20 + seed % 2)
	if NAME == "loops":
		total = seed
		for i in range(10000):
			total = (total + i % 97) % 1000000007
		return total
	if NAME == "numeric_calls":
		def step(x, y):
			return (x * 17 + y * 31) % 1000003
		for i in range(10000):
			seed = step(seed, i)
		return seed
	if NAME == "awfy_sieve":
		return sieve()
	if NAME == "awfy_permute":
		return permute()
	values = []
	for i in range(SIZE):
		values.append((i + seed) % 3 == 0 if BOOL else (i + seed) % 97)
	total = 0
	for _ in range(8):
		subtotal = 0
		for value in values:
			if BOOL:
				if value:
					subtotal += 1
			else:
				subtotal += value
		total = (total + subtotal) % 1000000007
	return total

checksum = 0
for i in range(ROUNDS):
	checksum = (checksum + kernel(i % 97 + 1)) % 1000000007
print(checksum)
'''

JAVASCRIPT = '''function fib(n) {
	return n < 2 ? n : fib(n - 1) + fib(n - 2);
}
function step(x, y) { return (x * 17 + y * 31) % 1000003; }
function sieve() {
	const flags = new Array(5000).fill(true);
	let count = 0;
	for (let i = 2; i <= 5000; ++i) {
		if (flags[i - 2]) {
			++count;
			for (let j = i + i; j <= 5000; j += i) flags[j - 2] = false;
		}
	}
	if (count !== 669) throw new Error("sieve");
	return count;
}
function permute() {
	const v = [0, 0, 0, 0, 0, 0];
	let count = 0;
	function visit(n) {
		++count;
		if (n !== 0) {
			const j = n - 1;
			visit(j);
			for (let i = j; i >= 0; --i) {
				const t = v[j]; v[j] = v[i]; v[i] = t;
				visit(j);
				const u = v[j]; v[j] = v[i]; v[i] = u;
			}
		}
	}
	visit(6);
	if (count !== 8660) throw new Error("permute");
	return count;
}
function kernel(seed) {
	if (NAME === "fib") return fib(20 + seed % 2);
	if (NAME === "loops") {
		let total = seed;
		for (let i = 0; i < 10000; ++i) total = (total + i % 97) % 1000000007;
		return total;
	}
	if (NAME === "numeric_calls") {
		for (let i = 0; i < 10000; ++i) seed = step(seed, i);
		return seed;
	}
	if (NAME === "awfy_sieve") return sieve();
	if (NAME === "awfy_permute") return permute();
	const values = [];
	for (let i = 0; i < SIZE; ++i) values.push(BOOL ? (i + seed) % 3 === 0 : (i + seed) % 97);
	let total = 0;
	for (let repeat = 0; repeat < 8; ++repeat) {
		let subtotal = 0;
		for (const value of values) {
			if (BOOL) { if (value) ++subtotal; }
			else subtotal += value;
		}
		total = (total + subtotal) % 1000000007;
	}
	return total;
}
let checksum = 0;
for (let i = 0; i < ROUNDS; ++i) checksum = (checksum + kernel(i % 97 + 1)) % 1000000007;
console.log(checksum);
'''

JULIA = '''const MOD = Int64(1000000007)

function fib(n::Int64)::Int64
	return n < 2 ? n : fib(n - 1) + fib(n - 2)
end

@inline step(x::Int64, y::Int64)::Int64 = (x * 17 + y * 31) % 1000003

function sieve()::Int64
	flags = fill(true, 5000)
	count = Int64(0)
	@inbounds for i in 2:5000
		if flags[i - 1]
			count += 1
			for j in (i + i):i:5000
				flags[j - 1] = false
			end
		end
	end
	count == 669 || error("sieve")
	return count
end

function permute()::Int64
	v = zeros(Int64, 6)
	count = Ref{Int64}(0)
	function visit(n::Int64)
		count[] += 1
		if n != 0
			j = n - 1
			visit(j)
			@inbounds for i in j:-1:0
				v[j + 1], v[i + 1] = v[i + 1], v[j + 1]
				visit(j)
				v[j + 1], v[i + 1] = v[i + 1], v[j + 1]
			end
		end
	end
	visit(Int64(6))
	count[] == 8660 || error("permute")
	return count[]
end

function kernel(seed::Int64)::Int64
	if NAME == "fib"
		return fib(Int64(20) + seed % 2)
	elseif NAME == "loops"
		total = seed
		for i in Int64(0):Int64(9999)
			total = (total + i % 97) % MOD
		end
		return total
	elseif NAME == "numeric_calls"
		s = seed
		for i in Int64(0):Int64(9999)
			s = step(s, i)
		end
		return s
	elseif NAME == "awfy_sieve"
		return sieve()
	elseif NAME == "awfy_permute"
		return permute()
	elseif BOOL
		values = Bool[]
		for i in Int64(0):Int64(SIZE - 1)
			push!(values, (i + seed) % 3 == 0)
		end
		total = Int64(0)
		for _ in 1:8
			subtotal = Int64(0)
			for value in values
				if value
					subtotal += 1
				end
			end
			total = (total + subtotal) % MOD
		end
		return total
	else
		values = Int64[]
		for i in Int64(0):Int64(SIZE - 1)
			push!(values, (i + seed) % 97)
		end
		total = Int64(0)
		for _ in 1:8
			subtotal = Int64(0)
			for value in values
				subtotal += value
			end
			total = (total + subtotal) % MOD
		end
		return total
	end
end

function run()::Int64
	checksum = Int64(0)
	for i in Int64(0):Int64(ROUNDS - 1)
		checksum = (checksum + kernel(i % 97 + 1)) % MOD
	end
	return checksum
end

println(run())
'''

PERL = '''use strict;
use warnings;

sub fib {
	my ($n) = @_;
	return $n < 2 ? $n : fib($n - 1) + fib($n - 2);
}

sub step_fn {
	my ($x, $y) = @_;
	return ($x * 17 + $y * 31) % 1000003;
}

sub sieve {
	my @flags = (1) x 5000;
	my $count = 0;
	for my $i (2 .. 5000) {
		if ($flags[$i - 2]) {
			$count++;
			for (my $j = $i + $i; $j <= 5000; $j += $i) {
				$flags[$j - 2] = 0;
			}
		}
	}
	die "sieve" unless $count == 669;
	return $count;
}

sub permute {
	my @v = (0) x 6;
	my $count = 0;
	my $visit;
	$visit = sub {
		my ($n) = @_;
		$count++;
		if ($n) {
			my $j = $n - 1;
			$visit->($j);
			for (my $i = $j; $i >= 0; $i--) {
				($v[$j], $v[$i]) = ($v[$i], $v[$j]);
				$visit->($j);
				($v[$j], $v[$i]) = ($v[$i], $v[$j]);
			}
		}
	};
	$visit->(6);
	die "permute" unless $count == 8660;
	return $count;
}

sub kernel {
	my ($seed) = @_;
	return fib(20 + $seed % 2) if $NAME eq "fib";
	if ($NAME eq "loops") {
		my $total = $seed;
		for my $i (0 .. 9999) {
			$total = ($total + $i % 97) % 1000000007;
		}
		return $total;
	}
	if ($NAME eq "numeric_calls") {
		for my $i (0 .. 9999) {
			$seed = step_fn($seed, $i);
		}
		return $seed;
	}
	return sieve() if $NAME eq "awfy_sieve";
	return permute() if $NAME eq "awfy_permute";
	my @values;
	if ($BOOL) {
		for my $i (0 .. $SIZE - 1) {
			push @values, (($i + $seed) % 3 == 0 ? 1 : 0);
		}
	} else {
		for my $i (0 .. $SIZE - 1) {
			push @values, ($i + $seed) % 97;
		}
	}
	my $total = 0;
	for (1 .. 8) {
		my $subtotal = 0;
		if ($BOOL) {
			for my $v (@values) { $subtotal++ if $v; }
		} else {
			for my $v (@values) { $subtotal += $v; }
		}
		$total = ($total + $subtotal) % 1000000007;
	}
	return $total;
}

my $checksum = 0;
for my $i (0 .. $ROUNDS - 1) {
	$checksum = ($checksum + kernel($i % 97 + 1)) % 1000000007;
}
print "$checksum\\n";
'''

KOTLIN = '''const val MOD = 1000000007L

fun fib(n: Long): Long = if (n < 2L) n else fib(n - 1L) + fib(n - 2L)

fun step(x: Long, y: Long): Long = (x * 17L + y * 31L) % 1000003L

fun sieve(): Long {
	val flags = BooleanArray(5000) { true }
	var count = 0L
	for (i in 2..5000) {
		if (flags[i - 2]) {
			count++
			var j = i + i
			while (j <= 5000) {
				flags[j - 2] = false
				j += i
			}
		}
	}
	require(count == 669L) { "sieve" }
	return count
}

fun permute(): Long {
	val v = IntArray(6)
	var count = 0L
	fun visit(n: Int) {
		count++
		if (n != 0) {
			val j = n - 1
			visit(j)
			for (i in j downTo 0) {
				val t = v[j]; v[j] = v[i]; v[i] = t
				visit(j)
				val u = v[j]; v[j] = v[i]; v[i] = u
			}
		}
	}
	visit(6)
	require(count == 8660L) { "permute" }
	return count
}

fun kernel(seed: Long): Long {
	return when (NAME) {
		"fib" -> fib(20L + seed % 2L)
		"loops" -> {
			var total = seed
			for (i in 0L until 10000L) total = (total + i % 97L) % MOD
			total
		}
		"numeric_calls" -> {
			var s = seed
			for (i in 0L until 10000L) s = step(s, i)
			s
		}
		"awfy_sieve" -> sieve()
		"awfy_permute" -> permute()
		else -> {
			if (BOOL) {
				val values = ArrayList<Boolean>(SIZE)
				for (i in 0 until SIZE) values.add((i.toLong() + seed) % 3L == 0L)
				var total = 0L
				repeat(8) {
					var subtotal = 0L
					for (value in values) if (value) subtotal++
					total = (total + subtotal) % MOD
				}
				total
			} else {
				val values = ArrayList<Long>(SIZE)
				for (i in 0 until SIZE) values.add((i.toLong() + seed) % 97L)
				var total = 0L
				repeat(8) {
					var subtotal = 0L
					for (value in values) subtotal += value
					total = (total + subtotal) % MOD
				}
				total
			}
		}
	}
}

fun main() {
	var checksum = 0L
	for (i in 0L until ROUNDS.toLong()) checksum = (checksum + kernel(i % 97L + 1L)) % MOD
	println(checksum)
}
'''

SCALA = '''import scala.collection.mutable.ArrayBuffer

object Bench {
	val MOD: Long = 1000000007L

	def fib(n: Long): Long = if (n < 2L) n else fib(n - 1L) + fib(n - 2L)

	def step(x: Long, y: Long): Long = (x * 17L + y * 31L) % 1000003L

	def sieve(): Long = {
		val flags = Array.fill(5000)(true)
		var count = 0L
		var i = 2
		while (i <= 5000) {
			if (flags(i - 2)) {
				count += 1L
				var j = i + i
				while (j <= 5000) {
					flags(j - 2) = false
					j += i
				}
			}
			i += 1
		}
		require(count == 669L, "sieve")
		count
	}

	def permute(): Long = {
		val v = new Array[Int](6)
		var count = 0L
		def visit(n: Int): Unit = {
			count += 1L
			if (n != 0) {
				val j = n - 1
				visit(j)
				var i = j
				while (i >= 0) {
					val t = v(j); v(j) = v(i); v(i) = t
					visit(j)
					val u = v(j); v(j) = v(i); v(i) = u
					i -= 1
				}
			}
		}
		visit(6)
		require(count == 8660L, "permute")
		count
	}

	def kernel(seed: Long): Long = NAME match {
		case "fib" => fib(20L + seed % 2L)
		case "loops" =>
			var total = seed
			var i = 0L
			while (i < 10000L) {
				total = (total + i % 97L) % MOD
				i += 1L
			}
			total
		case "numeric_calls" =>
			var s = seed
			var i = 0L
			while (i < 10000L) {
				s = step(s, i)
				i += 1L
			}
			s
		case "awfy_sieve" => sieve()
		case "awfy_permute" => permute()
		case _ =>
			if (BOOL) {
				val values = new ArrayBuffer[Boolean](SIZE)
				var i = 0
				while (i < SIZE) {
					values += ((i.toLong + seed) % 3L == 0L)
					i += 1
				}
				var total = 0L
				var r = 0
				while (r < 8) {
					var subtotal = 0L
					var k = 0
					while (k < values.length) {
						if (values(k)) subtotal += 1L
						k += 1
					}
					total = (total + subtotal) % MOD
					r += 1
				}
				total
			} else {
				val values = new ArrayBuffer[Long](SIZE)
				var i = 0
				while (i < SIZE) {
					values += ((i.toLong + seed) % 97L)
					i += 1
				}
				var total = 0L
				var r = 0
				while (r < 8) {
					var subtotal = 0L
					var k = 0
					while (k < values.length) {
						subtotal += values(k)
						k += 1
					}
					total = (total + subtotal) % MOD
					r += 1
				}
				total
			}
	}

	def main(args: Array[String]): Unit = {
		var checksum = 0L
		var i = 0L
		while (i < ROUNDS.toLong) {
			checksum = (checksum + kernel(i % 97L + 1L)) % MOD
			i += 1L
		}
		println(checksum)
	}
}
'''


def port(name, language, rounds):
	if name == "shared_rows":
		return None
	assert name in ("fib", "loops", "numeric_calls", "awfy_sieve", "awfy_permute",
					"vec_iter_i64", "vec_iter_bool",
					"vec_append_million_i64", "vec_append_million_bool")
	size = 1000000 if "million" in name else 10000
	boolean = name.endswith("bool")
	if language == "python":
		return f'NAME={name!r}\nSIZE={size}\nBOOL={boolean!r}\nROUNDS={rounds}\n' + PYTHON
	if language == "javascript":
		return (f'const NAME={name!r}, SIZE={size}, BOOL={str(boolean).lower()}, ROUNDS={rounds};\n'
				+ JAVASCRIPT)
	if language == "julia":
		return (f'const NAME = "{name}"\nconst SIZE = {size}\nconst BOOL = {str(boolean).lower()}\nconst ROUNDS = {rounds}\n'
				+ JULIA)
	if language == "perl":
		b = 1 if boolean else 0
		return f'my $NAME = "{name}";\nmy $SIZE = {size};\nmy $BOOL = {b};\nmy $ROUNDS = {rounds};\n' + PERL
	if language == "kotlin":
		return (f'const val NAME = "{name}"\nconst val SIZE = {size}\nconst val BOOL = {str(boolean).lower()}\nconst val ROUNDS = {rounds}\n'
				+ KOTLIN)
	if language == "scala":
		header = f'val NAME: String = "{name}"\nval SIZE: Int = {size}\nval BOOL: Boolean = {str(boolean).lower()}\nval ROUNDS: Int = {rounds}\n'
		return header + SCALA
	raise ValueError(f'unsupported language: {language}')
