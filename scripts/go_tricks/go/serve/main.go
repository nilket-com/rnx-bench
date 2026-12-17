package main

import (
	"fmt"
	"net/http"
	"os"
)

func main() {
	http.HandleFunc("/ok", func(w http.ResponseWriter, r *http.Request) { fmt.Fprintln(w, "fine") })
	http.HandleFunc("/spin", func(w http.ResponseWriter, r *http.Request) {
		n := 0
		for {
			n++
		}
	})
	fmt.Println(http.ListenAndServe(os.Args[1], nil))
}
