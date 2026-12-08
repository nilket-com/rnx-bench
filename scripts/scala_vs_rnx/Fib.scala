object Fib {
	private val Mod: Long = 1000000007L

	private def fib(n: Long): Long =
		if (n < 2L) n else fib(n - 1L) + fib(n - 2L)

	private def kernel(seed: Long): Long =
		fib(20L + seed % 2L)

	def main(args: Array[String]): Unit = {
		var checksum = 0L
		var i = 0L
		while (i < 16L) {
			checksum = (checksum + kernel(i % 97L + 1L)) % Mod
			i += 1L
		}
		println(checksum)
	}
}
