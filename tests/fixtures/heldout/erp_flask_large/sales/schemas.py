from pydantic import BaseModel, Field


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    email: str = Field(..., max_length=120)
