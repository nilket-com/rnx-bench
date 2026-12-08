object NumericCalls {
	private val Mod: Long = 1000000007L

	private def step(x: Long, y: Long): Long =
		(x * 17L + y * 31L) % 1000003L

	private def kernel(seed: Long): Long = {
		var s = seed
		var i = 0L
		while (i < 10000L) {
			s = step(s, i)
			i += 1L
		}
		s
	}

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
