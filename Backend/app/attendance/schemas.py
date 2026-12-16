from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class AttendanceRecordInput(BaseModel):
    student_id: UUID
    status: Literal["present", "absent", "late"]


class AttendanceMarkRequest(BaseModel):
    class_id: UUID
    attendance_date: date
    records: list[AttendanceRecordInput] = Field(..., min_length=1)
