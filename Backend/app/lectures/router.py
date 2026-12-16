from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client
from app.core.dependencies import get_current_user
from app.core.supabase_client import supabase_db
from app.lectures.schemas import LectureCreate, LectureOut, LectureResponse, LectureUpdate
from app.lectures.lecture_service import (
    create_and_process_lecture,
    delete_lecture,
    get_lecture,
    list_class_lectures,
    update_lecture,
)

router = APIRouter(prefix="/api/lectures", tags=["Lectures"])


def get_supabase() -> Client:
    return supabase_db


def require_teacher_id(current_user: dict = Depends(get_current_user)) -> str:
    user = current_user.get("user") or {}
    profile = current_user.get("profile") or {}
    teacher_id = profile.get("teacher_id") or current_user.get("teacher_id")

    if user.get("role") != "teacher" or not teacher_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher access required",
        )
    return str(teacher_id)


@router.post(
    "",
    response_model=LectureResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_lecture(
    payload: LectureCreate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase),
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
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase),
):
    return list_class_lectures(
        supabase=supabase,
        teacher_id=teacher_id,
        class_id=class_id,
    )


@router.get(
    "/{lecture_id}",
    response_model=LectureResponse,
)
def get_lecture_route(
    lecture_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase),
):
    return get_lecture(
        supabase=supabase,
        lecture_id=lecture_id,
        teacher_id=teacher_id,
    )


@router.patch(
    "/{lecture_id}",
    response_model=LectureResponse,
)
def update_lecture_route(
    lecture_id: UUID,
    payload: LectureUpdate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase),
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
    supabase: Client = Depends(get_supabase),
):
    delete_lecture(
        supabase=supabase,
        lecture_id=lecture_id,
        teacher_id=teacher_id,
    )


