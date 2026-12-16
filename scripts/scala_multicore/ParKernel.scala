import java.util.Arrays
import java.util.concurrent.ForkJoinPool
import java.util.stream.IntStream

// The six CrumbleKernel workloads on JDK parallel streams and the common
// ForkJoin pool: the multi-core route Scala 3 has without extra libraries.
// Totals match CrumbleKernel, so both programs print the same checksum.
object ParKernel {
	@volatile var sink = 0.0

	def pass(kernel: String, x: Array[Double], y: Array[Double], z: Array[Double]): Double = kernel match {
		case "sum" => Arrays.stream(x).parallel().sum()
		case "dot" => IntStream.range(0, x.length).parallel().mapToDouble((j: Int) => x(j) * y(j)).sum()
		case "filtered" => Arrays.stream(x).parallel().filter((v: Double) => v > 0.0).sum()
		case "axpy" =>
			IntStream.range(0, x.length).parallel().forEach((j: Int) => y(j) = y(j) + 0.5 * x(j))
			0.0
		case "fused" =>
			IntStream.range(0, x.length).parallel().forEach((j: Int) => z(j) = x(j) * y(j) + x(j))
			0.0
		case "cumsum" =>
			System.arraycopy(x, 0, z, 0, x.length)
			Arrays.parallelPrefix(z, (a: Double, b: Double) => a + b)
			z(x.length - 1)
		case other => throw new IllegalArgumentException(other)
	}

	def main(args: Array[String]): Unit = {
		if (Runtime.getRuntime.availableProcessors != 16 || ForkJoinPool.getCommonPoolParallelism != 15)
			throw new IllegalStateException("expected 16 CPUs and 15 pool workers")
		val kernel = args(0)
		val n = args(1).toInt
		val passes = args(2).toInt
		val x = new Array[Double](n)
		val y = new Array[Double](n)
		val z = new Array[Double](n)
		var i = 0
		while (i < n) {
			x(i) = (i.toLong * 37L % 64L).toDouble * 0.25 - 8.0
			y(i) = (i.toLong * 11L % 32L).toDouble * 0.5 - 8.0
			i += 1
		}
		// Eight untimed passes let the JIT compile the stream pipelines first.
		// They write a copy, so in-place AXPY still starts from the original y.
		val warm = y.clone()
		var w = 0
		while (w < 8) {
			sink = pass(kernel, x, warm, z)
			w += 1
		}
		var total = 0.0
		var p = 0
		while (p < passes) {
			val r = pass(kernel, x, y, z)
			total += (if (kernel == "fused") z(p % n) else r)
			p += 1
		}
		if (kernel == "axpy") {
			var k = 0
			while (k < n) {
				total += y(k)
				k += 1
			}
		}
		println(total)
	}
}
