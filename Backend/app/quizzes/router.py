from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.dependencies import (
    get_current_user,
    require_student_id,
    require_teacher_id,
)
from app.core.supabase_client import get_supabase_db
from app.quizzes.quiz_service import (
    delete_quiz,
    generate_quiz_draft,
    get_quiz_attempts_for_teacher,
    get_quiz_detail,
    list_my_quiz_attempts,
    list_student_quizzes,
    list_teacher_quizzes,
    publish_quiz,
    submit_quiz_attempt,
    update_quiz,
)
from app.quizzes.schemas import (
    QuizAttemptSubmitRequest,
    QuizCreateRequest,
    QuizGenerateRequest,
    QuizUpdateRequest,
)

router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"])


@router.post("/generate")
def generate_quiz_route(
    payload: QuizGenerateRequest,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return generate_quiz_draft(
        supabase=supabase,
        teacher_id=teacher_id,
        lecture_id=str(payload.lecture_id),
        title=payload.title,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def publish_quiz_route(
    payload: QuizCreateRequest,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return publish_quiz(supabase=supabase, teacher_id=teacher_id, payload=payload)


@router.get("")
def list_quizzes_route(
    lecture_id: Optional[UUID] = Query(default=None),
    class_id: Optional[UUID] = Query(default=None),
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    profile = current_user["profile"]
    cid = str(class_id) if class_id else None
    lid = str(lecture_id) if lecture_id else None

    if role == "teacher":
        return list_teacher_quizzes(supabase, str(profile["teacher_id"]), lid, cid)
    if role == "student":
        return list_student_quizzes(supabase, str(profile["student_id"]), cid)

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.get("/attempts/me")
def my_quiz_attempts_route(
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return list_my_quiz_attempts(supabase, student_id)


@router.get("/{quiz_id}")
def get_quiz_route(
    quiz_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    return get_quiz_detail(supabase, str(quiz_id), current_user)


@router.patch("/{quiz_id}")
def update_quiz_route(
    quiz_id: UUID,
    payload: QuizUpdateRequest,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return update_quiz(supabase, str(quiz_id), teacher_id, payload)


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz_route(
    quiz_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    delete_quiz(supabase, str(quiz_id), teacher_id)


@router.get("/{quiz_id}/attempts")
def quiz_attempts_route(
    quiz_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_quiz_attempts_for_teacher(supabase, str(quiz_id), teacher_id)


@router.post("/{quiz_id}/attempt")
def attempt_quiz_route(
    quiz_id: UUID,
    payload: QuizAttemptSubmitRequest,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return submit_quiz_attempt(
        supabase=supabase,
        quiz_id=str(quiz_id),
        student_id=student_id,
        answers=payload.answers,
    )
