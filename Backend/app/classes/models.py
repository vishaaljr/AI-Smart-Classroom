from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, field_validator

class ClassCreate(BaseModel):
    class_name: str = Field(..., min_length=1, max_length=120)
    section: str = Field(..., min_length=1, max_length=40)
    academic_year: str = Field(..., examples=["2026-2027"], max_length=20)

    @field_validator("class_name", "section", "academic_year")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned


class ClassUpdate(BaseModel):
    class_name: str | None = Field(default=None, min_length=1, max_length=120)
    section: str | None = Field(default=None, min_length=1, max_length=40)
    academic_year: str | None = Field(default=None, max_length=20)


class ClassResponse(BaseModel):
    class_id: UUID
    class_name: str
    section: str
    academic_year: str
    teacher_id: UUID
    created_at: datetime

