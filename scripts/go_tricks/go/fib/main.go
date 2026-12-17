package main

import "fmt"

func main() {
	var a uint64 = 1
	for i := uint64(0); i < 200000000; i++ {
		a = (a*31 + i) % 1000003
	}
	fmt.Println(a)
}
