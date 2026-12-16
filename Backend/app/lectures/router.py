from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client
from app.core.dependencies import get_current_user, require_teacher_id
from app.core.supabase_client import get_supabase_db
from app.lectures.schemas import LectureCreate, LectureOut, LectureResponse, LectureUpdate
from app.lectures.lecture_service import (
    create_and_process_lecture,
    delete_lecture,
    get_lecture,
    get_lecture_for_student,
    list_class_lectures,
    list_student_lectures,
    update_lecture,
)

router = APIRouter(prefix="/api/lectures", tags=["Lectures"])


@router.post(
    "",
    response_model=LectureResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_lecture(
    payload: LectureCreate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return create_and_process_lecture(
        supabase=supabase,
        teacher_id=teacher_id,
        class_id=str(payload.class_id),
        lecture_title=payload.lecture_title,
        lecture_date=payload.lecture_date.isoformat(),
        s3_key=payload.s3_key,
    )
@router.get(
    "",
    response_model=list[LectureOut],
)
def list_lectures_route(
    class_id: Optional[UUID] = Query(default=None),
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    profile = current_user["profile"]
    if role == "teacher":
        return list_class_lectures(
            supabase=supabase,
            teacher_id=str(profile["teacher_id"]),
            class_id=class_id,
        )
    if role == "student":
        return list_student_lectures(
            supabase=supabase,
            student_id=str(profile["student_id"]),
            class_id=class_id,
        )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.get(
    "/{lecture_id}",
    response_model=LectureResponse,
)
def get_lecture_route(
    lecture_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    profile = current_user["profile"]
    if role == "teacher":
        return get_lecture(
            supabase=supabase,
            lecture_id=lecture_id,
            teacher_id=str(profile["teacher_id"]),
        )
    if role == "student":
        return get_lecture_for_student(
            supabase=supabase,
            lecture_id=lecture_id,
            student_id=str(profile["student_id"]),
        )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.patch(
    "/{lecture_id}",
    response_model=LectureResponse,
)
def update_lecture_route(
    lecture_id: UUID,
    payload: LectureUpdate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return update_lecture(
        supabase=supabase,
        lecture_id=lecture_id,
        teacher_id=teacher_id,
        payload=payload,
    )


@router.delete(
    "/{lecture_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_lecture_route(
    lecture_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    delete_lecture(
        supabase=supabase,
        lecture_id=lecture_id,
        teacher_id=teacher_id,
    )


