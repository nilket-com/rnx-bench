package main

import (
	"fmt"
	"os"
)

func main() {
	os.WriteFile("draft.txt", []byte("new"), 0o644)
	os.WriteFile("final.txt", []byte("the only copy"), 0o644)
	err := os.Rename("draft.txt", "final.txt")
	b, _ := os.ReadFile("final.txt")
	fmt.Printf("err=%v final=%q\n", err, b)
}
