object Loops {
	private val Mod: Long = 1000000007L

	private def kernel(seed: Long): Long = {
		var total = seed
		var i = 0L
		while (i < 10000L) {
			total = (total + i % 97L) % Mod
			i += 1L
		}
		total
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
