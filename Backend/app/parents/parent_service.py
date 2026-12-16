from fastapi import HTTPException, status
from supabase import Client

from app.assignments.assignment_service import list_student_assignments
from app.attendance.attendance_service import get_student_attendance
from app.classes.class_services import get_classes_by_student
from app.core.dependencies import ensure_parent_linked_to_student
from app.quizzes.quiz_service import list_my_quiz_attempts


def list_linked_children(supabase: Client, parent_id: str) -> list[dict]:
    links = (
        supabase.table("student_parents")
        .select(
            "relationship, "
            "students(student_id, roll_number, created_at, users(user_id, full_name, email, phone))"
        )
        .eq("parent_id", parent_id)
        .execute()
        .data
        or []
    )
    children = []
    for row in links:
        student = row.get("students") or {}
        usr = student.get("users") or {}
        if student.get("student_id"):
            children.append(
                {
                    "student_id": student["student_id"],
                    "roll_number": student.get("roll_number"),
                    "relationship": row.get("relationship"),
                    "user_id": usr.get("user_id"),
                    "full_name": usr.get("full_name"),
                    "email": usr.get("email"),
                    "phone": usr.get("phone"),
                }
            )
    return children


def link_child_to_parent(
    supabase: Client,
    parent_id: str,
    roll_number: str,
    student_email: str,
    relationship: str,
) -> dict:
    student_res = (
        supabase.table("students")
        .select("student_id, roll_number, users(user_id, full_name, email)")
        .eq("roll_number", roll_number.strip())
        .maybe_single()
        .execute()
    )
    if not student_res or not student_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found",
        )

    student = student_res.data
    usr = student.get("users") or {}
    if (usr.get("email") or "").strip().lower() != student_email.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student roll number and email do not match",
        )

    student_id = str(student["student_id"])
    existing = (
        supabase.table("student_parents")
        .select("*")
        .eq("parent_id", parent_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if existing and existing.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This student is already linked to your account",
        )

    res = (
        supabase.table("student_parents")
        .insert(
            {
                "student_id": student_id,
                "parent_id": parent_id,
                "relationship": relationship.strip() or "Parent",
            }
        )
        .execute()
    )
    return {
        "link": res.data[0],
        "student": {
            "student_id": student_id,
            "roll_number": student.get("roll_number"),
            "full_name": usr.get("full_name"),
            "email": usr.get("email"),
        },
    }


def get_child_profile(supabase: Client, parent_id: str, student_id: str) -> dict:
    link = ensure_parent_linked_to_student(supabase, parent_id, student_id)
    res = (
        supabase.table("students")
        .select("student_id, roll_number, users(user_id, full_name, email, phone)")
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    st = res.data
    usr = st.get("users") or {}
    return {
        "student_id": st["student_id"],
        "roll_number": st.get("roll_number"),
        "relationship": link.get("relationship"),
        "full_name": usr.get("full_name"),
        "email": usr.get("email"),
        "phone": usr.get("phone"),
    }


def get_child_assignments_summary(
    supabase: Client,
    parent_id: str,
    student_id: str,
) -> dict:
    ensure_parent_linked_to_student(supabase, parent_id, student_id)
    assignments = list_student_assignments(supabase, student_id)
    completed = [a for a in assignments if a.get("submission") is not None]
    overdue = [a for a in assignments if a.get("submission") is None and a.get("is_overdue")]
    pending = [a for a in assignments if a.get("submission") is None and not a.get("is_overdue")]
    return {
        "completed": completed,
        "pending": pending,
        "overdue": overdue,
        "all": assignments,
        "counts": {
            "completed": len(completed),
            "pending": len(pending),
            "overdue": len(overdue),
            "total": len(assignments),
        },
    }


def get_child_attendance(
    supabase: Client,
    parent_id: str,
    student_id: str,
) -> dict:
    ensure_parent_linked_to_student(supabase, parent_id, student_id)
    return get_student_attendance(supabase, student_id)


def get_child_quizzes(
    supabase: Client,
    parent_id: str,
    student_id: str,
) -> dict:
    ensure_parent_linked_to_student(supabase, parent_id, student_id)
    attempts = list_my_quiz_attempts(supabase, student_id)
    scores = [float(a.get("score") or 0) for a in attempts]
    return {
        "attempts": attempts,
        "quizzes_taken": len(attempts),
        "average_score": round(sum(scores) / len(scores), 2) if scores else None,
    }


def build_child_dashboard(
    supabase: Client,
    parent_id: str,
    student_id: str,
) -> dict:
    child = get_child_profile(supabase, parent_id, student_id)
    classes = get_classes_by_student(supabase, student_id)
    attendance = get_student_attendance(supabase, student_id)
    assignments = get_child_assignments_summary(supabase, parent_id, student_id)
    quizzes = get_child_quizzes(supabase, parent_id, student_id)

    ivr_res = (
        supabase.table("ivr_calls")
        .select("*, assignments(title)")
        .eq("parent_id", parent_id)
        .eq("student_id", student_id)
        .order("call_time", desc=True)
        .limit(20)
        .execute()
    )

    return {
        "child": child,
        "enrolled_classes": classes,
        "attendance": attendance,
        "assignments": assignments,
        "quizzes": quizzes,
        "academic_performance": {
            "attendance_percentage": attendance["overall_percentage"],
            "average_quiz_score": quizzes["average_score"],
            "quizzes_taken": quizzes["quizzes_taken"],
            "completed_assignments": assignments["counts"]["completed"],
            "pending_assignments": assignments["counts"]["pending"],
            "overdue_assignments": assignments["counts"]["overdue"],
        },
        "ivr_alerts": ivr_res.data or [],
    }
