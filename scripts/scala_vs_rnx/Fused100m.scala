object Fused100m {
	def main(args: Array[String]): Unit = {
		val n = 100_000_000
		val x = new Array[Double](n)
		val y = new Array[Double](n)
		val z = new Array[Double](n)
		var i = 0
		while (i < n) {
			x(i) = ((i.toLong * 37L % 64L).toDouble) * 0.25 - 8.0
			y(i) = ((i.toLong * 11L % 32L).toDouble) * 0.5 - 8.0
			z(i) = 0.0
			i += 1
		}
		var j = 0
		while (j < n) {
			z(j) = x(j) * y(j) + x(j)
			j += 1
		}
		var s = 0.0
		var k = 0
		while (k < n) {
			s += z(k)
			k += 1
		}
		println(s)
	}
}
