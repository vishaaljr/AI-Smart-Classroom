from typing import Any


def insert_class(
    supabase,
    teacher_id: str,
    class_name: str,
    section: str,
    academic_year: str,
) -> dict[str, Any]:
    row = {
        "class_name": class_name,
        "section": section,
        "academic_year": academic_year,
        "teacher_id": teacher_id,
    }
    response = supabase.table("classes").insert(row).execute()
    return response.data[0]


def get_classes_by_teacher(supabase, teacher_id: str) -> list[dict[str, Any]]:
    response = (
        supabase.table("classes")
        .select("*")
        .eq("teacher_id", teacher_id)
        .order("created_at", desc=True)
        .execute()
    )
    return response.data

def get_classes_by_student(supabase, student_id: str) -> list[dict]:
    response = (
        supabase.table("class_enrollments")
        .select("classes(*)")
        .eq("student_id", student_id)
        .execute()
    )
    return [row["classes"] for row in (response.data or []) if row.get("classes")]


def get_class_by_id(supabase, class_id: str) -> dict[str, Any] | None:
    response = (
        supabase.table("classes")
        .select("*")
        .eq("class_id", class_id)
        .maybe_single()
        .execute()
    )
    return response.data


def update_class_by_id(
    supabase,
    class_id: str,
    teacher_id: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    response = (
        supabase.table("classes")
        .update(updates)
        .eq("class_id", class_id)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    return response.data[0] if response.data else None


def delete_class_by_id(supabase, class_id: str, teacher_id: str) -> bool:
    response = (
        supabase.table("classes")
        .delete()
        .eq("class_id", class_id)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    return bool(response.data)
