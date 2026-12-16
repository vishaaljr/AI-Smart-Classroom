from pydantic import BaseModel, EmailStr, Field


class LinkChildRequest(BaseModel):
    student_roll_number: str = Field(..., min_length=1, max_length=60)
    student_email: EmailStr
    relationship: str = Field(default="Parent", min_length=1, max_length=60)
