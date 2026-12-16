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
        supabase.table("enrollments")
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


def get_enrolled_students(supabase, class_id: str) -> list[dict[str, Any]]:
    response = (
        supabase.table("enrollments")
        .select(
            "enrollment_id, enrolled_at, "
            "students(student_id, roll_number, users(user_id, full_name, email, phone))"
        )
        .eq("class_id", class_id)
        .execute()
    )
    students = []
    for row in response.data or []:
        student = row.get("students") or {}
        user = student.get("users") or {}
        if student.get("student_id"):
            students.append(
                {
                    "enrollment_id": row["enrollment_id"],
                    "enrolled_at": row.get("enrolled_at"),
                    "student_id": student["student_id"],
                    "roll_number": student.get("roll_number"),
                    "user_id": user.get("user_id"),
                    "full_name": user.get("full_name"),
                    "email": user.get("email"),
                    "phone": user.get("phone"),
                }
            )
    return students


def get_available_classes_for_student(supabase, student_id: str) -> list[dict[str, Any]]:
    all_classes_res = (
        supabase.table("classes")
        .select("*, teachers(teacher_id, department, users(full_name))")
        .order("created_at", desc=True)
        .execute()
    )
    enrolled_res = (
        supabase.table("enrollments")
        .select("class_id")
        .eq("student_id", student_id)
        .execute()
    )
    enrolled_ids = {str(r["class_id"]) for r in (enrolled_res.data or [])}

    results = []
    for c in all_classes_res.data or []:
        teacher = c.get("teachers") or {}
        teacher_user = teacher.get("users") or {}
        results.append(
            {
                "class_id": c["class_id"],
                "class_name": c["class_name"],
                "section": c["section"],
                "academic_year": c["academic_year"],
                "teacher_id": c["teacher_id"],
                "created_at": c["created_at"],
                "teacher_name": teacher_user.get("full_name"),
                "department": teacher.get("department"),
                "is_enrolled": str(c["class_id"]) in enrolled_ids,
            }
        )
    return results
