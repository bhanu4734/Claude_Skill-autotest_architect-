from enum import Enum


class OrderStatus(Enum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class SalesService:
    def create_order(self, payload):
        if not payload.get("lines"):
            raise ValueError("Order must contain at least one line")
        return payload

    def confirm(self, order_id):
        return {"id": order_id, "status": OrderStatus.CONFIRMED.value}

    def cancel(self, order_id):
        return {"id": order_id, "status": OrderStatus.CANCELLED.value}
