class EmployeeService:
    """Business logic for employees."""

    def __init__(self):
        self._rows = {}

    def list_all(self):
        return list(self._rows.values())

    def validate_salary(self, salary):
        if salary < 0:
            raise ValueError("Salary cannot be negative")
        return True

    def create(self, payload):
        self.validate_salary(payload.get("salary", 0))
        new_id = len(self._rows) + 1
        self._rows[new_id] = {"id": new_id, **payload}
        return self._rows[new_id]

    def update(self, employee_id, payload):
        if employee_id not in self._rows:
            raise LookupError("Employee not found")
        self._rows[employee_id].update(payload)
        return self._rows[employee_id]

    def delete(self, employee_id):
        self._rows.pop(employee_id, None)
