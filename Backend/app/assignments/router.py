from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.assignments.assignment_service import (
    create_assignment,
    delete_assignment,
    evaluate_submission,
    get_assignment_detail,
    get_assignment_submissions_for_teacher,
    list_student_assignments,
    list_teacher_assignments,
    submit_student_assignment,
    update_assignment,
)
from app.assignments.schemas import (
    AssignmentCreate,
    AssignmentUpdate,
    SubmissionCreate,
    SubmissionEvaluate,
)
from app.core.dependencies import (
    get_current_user,
    require_student_id,
    require_teacher_id,
)
from app.core.supabase_client import get_supabase_db

router = APIRouter(prefix="/api/assignments", tags=["Assignments"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_assignment_route(
    payload: AssignmentCreate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return create_assignment(supabase=supabase, teacher_id=teacher_id, payload=payload)


@router.get("")
def list_assignments_route(
    class_id: Optional[UUID] = Query(default=None),
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    profile = current_user["profile"]
    cid = str(class_id) if class_id else None

    if role == "teacher":
        return list_teacher_assignments(supabase, str(profile["teacher_id"]), cid)
    if role == "student":
        return list_student_assignments(supabase, str(profile["student_id"]), cid)

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.get("/{assignment_id}")
def get_assignment_route(
    assignment_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    return get_assignment_detail(supabase, str(assignment_id), current_user)


@router.patch("/{assignment_id}")
def update_assignment_route(
    assignment_id: UUID,
    payload: AssignmentUpdate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return update_assignment(supabase, str(assignment_id), teacher_id, payload)


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment_route(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    delete_assignment(supabase, str(assignment_id), teacher_id)


@router.get("/{assignment_id}/submissions")
def list_submissions_route(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_assignment_submissions_for_teacher(supabase, str(assignment_id), teacher_id)


@router.post("/{assignment_id}/submit")
def submit_assignment_route(
    assignment_id: UUID,
    payload: SubmissionCreate,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    return submit_student_assignment(
        supabase=supabase,
        assignment_id=str(assignment_id),
        student_id=student_id,
        submission_url=payload.submission_url,
    )


@router.patch("/submissions/{submission_id}")
def evaluate_submission_route(
    submission_id: UUID,
    payload: SubmissionEvaluate,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    return evaluate_submission(
        supabase=supabase,
        submission_id=str(submission_id),
        teacher_id=teacher_id,
        new_status=payload.status,
    )
