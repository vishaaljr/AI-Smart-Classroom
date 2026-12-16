from typing import Callable
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from supabase import Client

from app.core.supabase_client import (
    get_supabase_db,
    supabase_auth,
    supabase_db,
)

security = HTTPBearer()

PROFILE_TABLES = {
    "student": "students",
    "teacher": "teachers",
    "parent": "parents",
}


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """Validate Supabase Bearer JWT and load user + role-specific profile."""
    try:
        token = credentials.credentials
        auth_response = supabase_auth.auth.get_user(token)

        if not auth_response or not auth_response.user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
            )

        user_id = str(auth_response.user.id)

        user_record = (
            supabase_db.table("users")
            .select("*")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        user_data = user_record.data if user_record else None
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User profile not found",
            )

        profile_table = PROFILE_TABLES.get(user_data.get("role"))
        if not profile_table:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid user role",
            )

        profile_record = (
            supabase_db.table(profile_table)
            .select("*")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        profile_data = profile_record.data if profile_record else None
        if not profile_data:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Role profile not configured",
            )

        return {
            "user": user_data,
            "profile": profile_data,
        }

    except HTTPException:
        raise

    except Exception as e:
        print("AUTHENTICATION ERROR:", repr(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


def require_role(*allowed_roles: str) -> Callable:
    """Dependency factory enforcing that the authenticated user has one of allowed_roles."""

    def _role_dependency(current_user: dict = Depends(get_current_user)) -> dict:
        role = (current_user.get("user") or {}).get("role")
        if role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this resource",
            )
        return current_user

    return _role_dependency


def require_teacher(current_user: dict = Depends(require_role("teacher"))) -> dict:
    return current_user


def require_teacher_id(current_user: dict = Depends(require_teacher)) -> str:
    teacher_id = (current_user.get("profile") or {}).get("teacher_id")
    if not teacher_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher access required",
        )
    return str(teacher_id)


def require_student(current_user: dict = Depends(require_role("student"))) -> dict:
    return current_user


def require_student_id(current_user: dict = Depends(require_student)) -> str:
    student_id = (current_user.get("profile") or {}).get("student_id")
    if not student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student access required",
        )
    return str(student_id)


def require_parent(current_user: dict = Depends(require_role("parent"))) -> dict:
    return current_user


def require_parent_id(current_user: dict = Depends(require_parent)) -> str:
    parent_id = (current_user.get("profile") or {}).get("parent_id")
    if not parent_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Parent access required",
        )
    return str(parent_id)


def ensure_teacher_owns_class(
    supabase: Client,
    teacher_id: str,
    class_id: str,
) -> dict:
    res = (
        supabase.table("classes")
        .select("*")
        .eq("class_id", class_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found or access denied",
        )
    return res.data


def ensure_student_enrolled(
    supabase: Client,
    student_id: str,
    class_id: str,
) -> dict:
    res = (
        supabase.table("enrollments")
        .select("*")
        .eq("student_id", student_id)
        .eq("class_id", class_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student is not enrolled in this class",
        )
    return res.data


def ensure_parent_linked_to_student(
    supabase: Client,
    parent_id: str,
    student_id: str,
) -> dict:
    res = (
        supabase.table("student_parents")
        .select("*")
        .eq("parent_id", parent_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: student is not linked to this parent account",
        )
    return res.data
