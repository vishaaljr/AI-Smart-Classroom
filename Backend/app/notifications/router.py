from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.dependencies import get_current_user, require_teacher_id
from app.core.supabase_client import get_supabase_db
from app.notifications.notification_service import (
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    process_deadline_reminders_and_overdue,
)

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def get_my_notifications(
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    user_id = str(current_user["user"]["user_id"])
    return list_user_notifications(supabase=supabase, user_id=user_id)


@router.patch("/{notification_id}/read")
def read_notification_route(
    notification_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    user_id = str(current_user["user"]["user_id"])
    updated = mark_notification_read(
        supabase=supabase,
        notification_id=str(notification_id),
        user_id=user_id,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    return updated


@router.post("/mark-all-read")
def read_all_notifications_route(
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    user_id = str(current_user["user"]["user_id"])
    return mark_all_notifications_read(supabase=supabase, user_id=user_id)


@router.post("/run-checks")
def run_notification_checks_route(
    _teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    """Allow teachers to trigger an immediate deadline & overdue check."""
    return process_deadline_reminders_and_overdue(supabase)
