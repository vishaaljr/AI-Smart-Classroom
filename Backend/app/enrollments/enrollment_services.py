from fastapi import HTTPException, status
from supabase import Client


def enroll_student(supabase: Client, student_id: str, class_id: str) -> dict:
    class_check = (
        supabase.table("classes")
        .select("class_id")
        .eq("class_id", class_id)
        .execute()
    )
    if not class_check.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found",
        )

    existing = (
        supabase.table("enrollments")
        .select("enrollment_id")
        .eq("class_id", class_id)
        .eq("student_id", student_id)
        .execute()
    )
    if existing.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this class",
        )

    res = (
        supabase.table("enrollments")
        .insert({"student_id": student_id, "class_id": class_id})
        .execute()
    )
    return res.data[0]


def list_student_enrollments(supabase: Client, student_id: str) -> list[dict]:
    res = (
        supabase.table("enrollments")
        .select(
            "enrollment_id, student_id, class_id, enrolled_at, "
            "classes(class_name, section, academic_year, teacher_id)"
        )
        .eq("student_id", student_id)
        .execute()
    )
    return res.data


def unenroll_student(supabase: Client, student_id: str, class_id: str) -> dict:
    res = (
        supabase.table("enrollments")
        .delete()
        .eq("class_id", class_id)
        .eq("student_id", student_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enrollment not found",
        )
    return {"message": "Unenrolled successfully", "class_id": class_id}
