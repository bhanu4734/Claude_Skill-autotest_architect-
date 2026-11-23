class InventoryService:
    def add_product(self, payload):
        return payload

    def move(self, payload):
        if payload.get("quantity", 0) < 0 and payload.get("on_hand", 0) + payload["quantity"] < 0:
            raise ValueError("Stock cannot go negative")
        return payload
