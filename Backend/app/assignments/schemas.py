from datetime import datetime
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class AssignmentCreate(BaseModel):
    class_id: UUID
    lecture_id: Optional[UUID] = None
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    due_date: datetime

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank")
        return cleaned


class AssignmentUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    due_date: Optional[datetime] = None


class SubmissionCreate(BaseModel):
    submission_url: str = Field(..., min_length=1, max_length=1000)

    @field_validator("submission_url")
    @classmethod
    def strip_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("submission_url cannot be blank")
        return cleaned


class SubmissionEvaluate(BaseModel):
    status: Literal["submitted", "approved", "graded", "needs_revision", "late"]
