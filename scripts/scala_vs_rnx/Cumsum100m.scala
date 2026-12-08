object Cumsum100m {
	def main(args: Array[String]): Unit = {
		val n = 100_000_000
		val x = new Array[Double](n)
		val c = new Array[Double](n)
		var i = 0
		while (i < n) {
			x(i) = ((i.toLong * 37L % 64L).toDouble) * 0.25 - 8.0
			c(i) = 0.0
			i += 1
		}
		var acc = 0.0
		var j = 0
		while (j < n) {
			acc += x(j)
			c(j) = acc
			j += 1
		}
		var s = 0.0
		var k = 0
		while (k < n) {
			s += c(k)
			k += 1024
		}
		println(s + c(n - 1))
	}
}
