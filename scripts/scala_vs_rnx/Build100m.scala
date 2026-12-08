object Build100m {
	def main(args: Array[String]): Unit = {
		val n = 100_000_000
		val x = new Array[Double](n)
		var i = 0
		while (i < n) {
			x(i) = ((i.toLong * 37L % 64L).toDouble) * 0.25 - 8.0
			i += 1
		}
		println(x(n - 1))
	}
}
