from uuid import UUID
from fastapi import APIRouter, Depends, status
from supabase import Client

from app.core.dependencies import require_parent_id
from app.core.supabase_client import get_supabase_db
from app.parents.parent_service import (
    build_child_dashboard,
    get_child_assignments_summary,
    get_child_attendance,
    get_child_quizzes,
    link_child_to_parent,
    list_linked_children,
)
from app.parents.schemas import LinkChildRequest

router = APIRouter(prefix="/api/parents", tags=["Parents"])


@router.get("/children")
def list_children_route(
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return list_linked_children(supabase=supabase, parent_id=parent_id)


@router.post("/link-child", status_code=status.HTTP_201_CREATED)
def link_child_route(
    payload: LinkChildRequest,
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return link_child_to_parent(
        supabase=supabase,
        parent_id=parent_id,
        roll_number=payload.student_roll_number,
        student_email=payload.student_email,
        relationship=payload.relationship,
    )


@router.get("/children/{student_id}/dashboard")
def child_dashboard_route(
    student_id: UUID,
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return build_child_dashboard(
        supabase=supabase,
        parent_id=parent_id,
        student_id=str(student_id),
    )


@router.get("/children/{student_id}/attendance")
def child_attendance_route(
    student_id: UUID,
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_child_attendance(
        supabase=supabase,
        parent_id=parent_id,
        student_id=str(student_id),
    )


@router.get("/children/{student_id}/assignments")
def child_assignments_route(
    student_id: UUID,
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_child_assignments_summary(
        supabase=supabase,
        parent_id=parent_id,
        student_id=str(student_id),
    )


@router.get("/children/{student_id}/quizzes")
def child_quizzes_route(
    student_id: UUID,
    parent_id: str = Depends(require_parent_id),
    supabase: Client = Depends(get_supabase_db),
):
    return get_child_quizzes(
        supabase=supabase,
        parent_id=parent_id,
        student_id=str(student_id),
    )
