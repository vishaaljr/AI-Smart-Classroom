from datetime import date, datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field


class LectureCreate(BaseModel):
    class_id: UUID
    lecture_title: str
    lecture_date: date
    s3_key: str


class LectureOut(BaseModel):
    lecture_id: UUID
    class_id: UUID
    teacher_id: UUID
    lecture_title: str
    audio_url: Optional[str] = None
    transcript: Optional[str] = None
    lecture_date: date
    created_at: datetime


class LectureSummaryOut(BaseModel):
    summary_id: UUID
    lecture_id: UUID
    summary: str
    created_at: datetime


class AssignmentOut(BaseModel):
    assignment_id: UUID
    class_id: UUID
    teacher_id: UUID
    lecture_id: UUID
    title: str
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    created_at: datetime


class LectureResponse(BaseModel):
    lecture: LectureOut
    summary: Optional[LectureSummaryOut] = None
    assignment: Optional[AssignmentOut] = None

class LectureUpdate(BaseModel):
    lecture_title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    lecture_date: Optional[date] = None
    summary: Optional[str] = Field(default=None, min_length=1)


# Optional: only needed if you switch DELETE from 204 No Content to 200 OK
class LectureDeleteResponse(BaseModel):
    deleted: bool = True
    lecture_id: UUID