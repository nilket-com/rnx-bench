package main

import (
	"fmt"
	"os"
	"strconv"
	"sync"
	"time"
)

// serial: the loop a Go programmer writes first.
func serial(x []float64) float64 {
	s := 0.0
	for _, v := range x {
		s += v
	}
	return s
}

// split: the usual fix, one goroutine per chunk, then add the partial sums.
func split(x []float64, workers int) float64 {
	part := make([]float64, workers)
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		lo, hi := len(x)*w/workers, len(x)*(w+1)/workers
		wg.Add(1)
		go func(w int) {
			defer wg.Done()
			part[w] = serial(x[lo:hi])
		}(w)
	}
	wg.Wait()
	s := 0.0
	for _, p := range part {
		s += p
	}
	return s
}

func main() {
	workers, _ := strconv.Atoi(os.Args[1])
	n := 100000000
	x := make([]float64, n)
	for i := range x {
		x[i] = (float64(i*37%1000) + 0.1) / 7.0
	}
	best := time.Duration(1 << 62)
	s := 0.0
	for r := 0; r < 10; r++ {
		t0 := time.Now()
		if workers == 0 {
			s = serial(x)
		} else {
			s = split(x, workers)
		}
		if t := time.Since(t0); t < best {
			best = t
		}
	}
	fmt.Println(strconv.FormatFloat(s, 'g', -1, 64), best.Nanoseconds())
}
