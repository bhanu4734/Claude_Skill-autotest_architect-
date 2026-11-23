package main

import (
	"encoding/json"
	"net/http"
)

func main() {
	http.HandleFunc("/api/users", listUsers)
	http.ListenAndServe(":8080", nil)
}

func listUsers(w http.ResponseWriter, r *http.Request) {
	json.NewEncoder(w).Encode([]string{})
}
