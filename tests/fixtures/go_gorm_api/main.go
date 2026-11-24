package main

import (
	"net/http"

	"example.com/shop/orders"
	"github.com/gin-gonic/gin"
)

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("POST /api/orders", orders.CreateOrder)
	mux.HandleFunc("GET /api/orders/{id}", orders.GetOrder)

	r := gin.Default()
	r.DELETE("/api/items/:id", deleteItem)
	r.GET("/api/items", listItems)
	r.Run(":8080")
}
