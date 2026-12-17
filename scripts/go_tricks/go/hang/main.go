package main

import (
	"fmt"
	"net/http"
	"time"
)

func main() {
	start := time.Now()
	_, err := http.Get("http://127.0.0.1:3920/")
	fmt.Println(err, "after", time.Since(start).Milliseconds(), "ms")
}
