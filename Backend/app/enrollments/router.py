from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.dependencies import require_student_id
from app.core.supabase_client import get_supabase_db
from app.enrollments.enrollment_services import (
    enroll_student,
    list_student_enrollments,
    unenroll_student,
)
from app.enrollments.models import EnrollmentCreate, EnrollmentResponse

router = APIRouter(prefix="/api/enrollments", tags=["Enrollments"])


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
