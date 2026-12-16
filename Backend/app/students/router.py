from fastapi import APIRouter, Depends
from supabase import Client

from app.core.dependencies import require_student
from app.core.supabase_client import get_supabase_db
from app.students.student_service import build_student_dashboard

router = APIRouter(prefix="/api/students", tags=["Students"])


@router.get("/dashboard")
def student_dashboard_route(
    current_user: dict = Depends(require_student),
    supabase: Client = Depends(get_supabase_db),
):
    student_id = str(current_user["profile"]["student_id"])
    user_id = str(current_user["user"]["user_id"])
    return build_student_dashboard(supabase=supabase, student_id=student_id, user_id=user_id)
