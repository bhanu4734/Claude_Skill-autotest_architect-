from pydantic import BaseModel, Field


class EmployeeCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=50)
    email: str = Field(..., max_length=120)
    salary: float = Field(default=0, ge=0, le=1000000)
    department_id: int
    nickname: str | None = Field(default=None, max_length=20)
