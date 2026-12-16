from uuid import UUID
from app.core.supabase_client import get_supabase_db 
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from supabase import Client
from app.enrollments.models import EnrollmentCreate, EnrollmentResponse
from app.core.dependencies import get_current_user
from app.core.supabase_client import supabase_db
from app.enrollments.enrollment_services import (
    enroll_student,
    list_student_enrollments,
    unenroll_student,
)

router = APIRouter(prefix="/api/enrollments", tags=["Enrollments"])


def require_student_id(current_user: dict = Depends(get_current_user)) -> str:
    user = current_user.get("user") or {}
    profile = current_user.get("profile") or {}
    student_id = profile.get("student_id") or current_user.get("student_id")

    if user.get("role") != "student" or not student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student access required",
        )
    return str(student_id)


@router.post(
    "",
    response_model=EnrollmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_enrollment(
    payload: EnrollmentCreate,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return enroll_student(supabase, student_id, str(payload.class_id))


@router.get("/me")
def get_my_enrollments(
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return list_student_enrollments(supabase, student_id)


@router.get("/{enrollment_id}", response_model=EnrollmentResponse)
def get_enrollment_by_id(
    enrollment_id: UUID,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    res = (
        supabase.table("enrollments")
        .select("enrollment_id, student_id, class_id, enrolled_at")
        .eq("enrollment_id", str(enrollment_id))
        .eq("student_id", student_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enrollment not found",
        )
    return res.data[0]


@router.delete("/{class_id}")
def delete_enrollment(
    class_id: UUID,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return unenroll_student(supabase, student_id, str(class_id))
