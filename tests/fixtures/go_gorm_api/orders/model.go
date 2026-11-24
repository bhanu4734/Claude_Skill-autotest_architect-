package orders

import "time"

type Order struct {
	ID        uint      `gorm:"primaryKey"`
	Reference string    `gorm:"size:40;uniqueIndex;not null"`
	Total     float64   `gorm:"not null"`
	CreatedAt time.Time
}

type OrderItem struct {
	ID      uint `gorm:"primaryKey"`
	OrderID uint `gorm:"index"`
	Qty     int  `gorm:"not null"`
}
