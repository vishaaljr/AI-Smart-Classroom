from datetime import date
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from supabase import Client

from app.attendance.attendance_service import (
    get_class_attendance_report,
    get_student_attendance,
    mark_class_attendance,
)
from app.attendance.schemas import AttendanceMarkRequest
from app.core.dependencies import require_student_id, require_teacher_id
from app.core.supabase_client import get_supabase_db

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


@router.post("/mark")
def mark_attendance_route(
    payload: AttendanceMarkRequest,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return mark_class_attendance(supabase=supabase, teacher_id=teacher_id, payload=payload)


@router.get("/class/{class_id}")
def class_attendance_route(
    class_id: UUID,
    attendance_date: Optional[date] = Query(default=None),
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_class_attendance_report(
        supabase=supabase,
        teacher_id=teacher_id,
        class_id=str(class_id),
        attendance_date=attendance_date,
    )


@router.get("/me")
def my_attendance_route(
    class_id: Optional[UUID] = Query(default=None),
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_student_attendance(
        supabase=supabase,
        student_id=student_id,
        class_id=str(class_id) if class_id else None,
    )
