import java.util.Arrays;
import java.util.concurrent.ForkJoinPool;
import java.util.stream.IntStream;

public final class Parallel {
	static volatile double sink;
	static double scan(double[] x, double[] y) {
		if (y == null) return Arrays.stream(x).parallel().sum();
		return IntStream.range(0, x.length).parallel().mapToDouble(i -> x[i] * y[i]).sum();
	}
	public static void main(String[] args) {
		if (Runtime.getRuntime().availableProcessors() != 16 ||
			ForkJoinPool.getCommonPoolParallelism() != 15) throw new IllegalStateException();
		int n = Integer.parseInt(args[1]), passes = Integer.parseInt(args[2]);
		double[] x = new double[n], y = args[0].equals("dot") ? new double[n] : null;
		for (int i = 0; i < n; i++) {
			x[i] = i * 37L % 64 * 0.25 - 8.0;
			if (y != null) y[i] = i * 11L % 32 * 0.5 - 8.0;
		}
		for (int p = 0; p < 8; p++) sink = scan(x, y);
		double total = 0;
		for (int p = 0; p < passes; p++) total += scan(x, y);
		System.out.println(total);
	}
}
