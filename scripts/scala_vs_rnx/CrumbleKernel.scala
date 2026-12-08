object CrumbleKernel {
	def main(args: Array[String]): Unit = {
		val kernel = args(0)
		val n = args(1).toInt
		val passes = args(2).toInt
		val x = new Array[Double](n)
		var i = 0
		while (i < n) {
			x(i) = ((i.toLong * 37L % 64L).toDouble) * 0.25 - 8.0
			i += 1
		}
		var total = 0.0
		kernel match {
			case "sum" =>
				var p = 0
				while (p < passes) {
					var s = 0.0
					var j = 0
					while (j < n) {
						s += x(j)
						j += 1
					}
					total += s
					p += 1
				}
			case "dot" =>
				val y = new Array[Double](n)
				var iy = 0
				while (iy < n) {
					y(iy) = ((iy.toLong * 11L % 32L).toDouble) * 0.5 - 8.0
					iy += 1
				}
				var p = 0
				while (p < passes) {
					var s = 0.0
					var j = 0
					while (j < n) {
						s += x(j) * y(j)
						j += 1
					}
					total += s
					p += 1
				}
			case "filtered" =>
				var p = 0
				while (p < passes) {
					var s = 0.0
					var j = 0
					while (j < n) {
						val v = x(j)
						if (v > 0.0) {
							s += v
						}
						j += 1
					}
					total += s
					p += 1
				}
			case "axpy" =>
				val y = new Array[Double](n)
				var iy = 0
				while (iy < n) {
					y(iy) = ((iy.toLong * 11L % 32L).toDouble) * 0.5 - 8.0
					iy += 1
				}
				var p = 0
				while (p < passes) {
					var j = 0
					while (j < n) {
						y(j) = y(j) + 0.5 * x(j)
						j += 1
					}
					p += 1
				}
				var k = 0
				while (k < n) {
					total += y(k)
					k += 1
				}
			case "fused" =>
				val y = new Array[Double](n)
				val z = new Array[Double](n)
				var iy = 0
				while (iy < n) {
					y(iy) = ((iy.toLong * 11L % 32L).toDouble) * 0.5 - 8.0
					iy += 1
				}
				var p = 0
				while (p < passes) {
					var j = 0
					while (j < n) {
						z(j) = x(j) * y(j) + x(j)
						j += 1
					}
					total += z(p % n)
					p += 1
				}
			case "cumsum" =>
				val c = new Array[Double](n)
				var p = 0
				while (p < passes) {
					var acc = 0.0
					var j = 0
					while (j < n) {
						acc += x(j)
						c(j) = acc
						j += 1
					}
					total += c(n - 1)
					p += 1
				}
		}
		println(total)
	}
}
