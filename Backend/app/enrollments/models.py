from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class EnrollmentCreate(BaseModel):
    class_id: UUID


class EnrollmentResponse(BaseModel):
    enrollment_id: UUID
    student_id: UUID
    class_id: UUID
    enrolled_at: Optional[datetime] = None


