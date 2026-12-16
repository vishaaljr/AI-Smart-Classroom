from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class QuizQuestionSchema(BaseModel):
    question: str = Field(..., min_length=1)
    options: List[str] = Field(..., min_length=2, max_length=6)
    correct_answer: str = Field(..., min_length=1)
    explanation: Optional[str] = ""


class QuizGenerateRequest(BaseModel):
    lecture_id: UUID
    title: Optional[str] = None


class QuizCreateRequest(BaseModel):
    lecture_id: UUID
    title: str = Field(..., min_length=1, max_length=255)
    questions: List[QuizQuestionSchema] = Field(..., min_length=1)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank")
        return cleaned


class QuizUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    questions: Optional[List[QuizQuestionSchema]] = Field(default=None, min_length=1)


class QuizAttemptSubmitRequest(BaseModel):
    answers: List[str] = Field(..., min_length=1)
