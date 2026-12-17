package main

import (
	"context"
	"fmt"
	"os/exec"
	"time"
)

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	start := time.Now()
	out, err := exec.CommandContext(ctx, "sh", "-c", "sleep 12.25 & echo started; wait").Output()
	fmt.Printf("%q %v after %d ms\n", out, err, time.Since(start).Milliseconds())
}
