package main

import (
	"encoding/json"
	"fmt"
)

func main() {
	var v map[string]any
	if err := json.Unmarshal([]byte(`{"id": 9007199254740993}`), &v); err != nil {
		panic(err)
	}
	out, _ := json.Marshal(v)
	fmt.Println(string(out))
}
