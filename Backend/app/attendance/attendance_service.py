from datetime import date
from typing import Optional
from fastapi import HTTPException, status
from supabase import Client

from app.attendance.schemas import AttendanceMarkRequest
from app.core.dependencies import ensure_student_enrolled, ensure_teacher_owns_class


def _calc_percentage(present_like: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((present_like / total) * 100.0, 2)


def mark_class_attendance(
    supabase: Client,
    teacher_id: str,
    payload: AttendanceMarkRequest,
) -> dict:
    class_id = str(payload.class_id)
    ensure_teacher_owns_class(supabase, teacher_id, class_id)

    enrolled_res = (
        supabase.table("enrollments")
        .select("student_id")
        .eq("class_id", class_id)
        .execute()
    )
    enrolled_ids = {str(r["student_id"]) for r in (enrolled_res.data or [])}

    for rec in payload.records:
        if str(rec.student_id) not in enrolled_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Student {rec.student_id} is not enrolled in this class",
            )

    date_str = payload.attendance_date.isoformat()
    existing_res = (
        supabase.table("attendance")
        .select("attendance_id, student_id")
        .eq("class_id", class_id)
        .eq("attendance_date", date_str)
        .execute()
    )
    existing_by_student = {
        str(r["student_id"]): r["attendance_id"] for r in (existing_res.data or [])
    }

    saved = []
    for rec in payload.records:
        sid = str(rec.student_id)
        if sid in existing_by_student:
            res = (
                supabase.table("attendance")
                .update({"status": rec.status})
                .eq("attendance_id", existing_by_student[sid])
                .execute()
            )
        else:
            res = (
                supabase.table("attendance")
                .insert(
                    {
                        "student_id": sid,
                        "class_id": class_id,
                        "attendance_date": date_str,
                        "status": rec.status,
                    }
                )
                .execute()
            )
        if res.data:
            saved.append(res.data[0])

    return {
        "class_id": class_id,
        "attendance_date": date_str,
        "marked_count": len(saved),
        "records": saved,
    }


def get_class_attendance_report(
    supabase: Client,
    teacher_id: str,
    class_id: str,
    attendance_date: Optional[date] = None,
) -> dict:
    ensure_teacher_owns_class(supabase, teacher_id, class_id)

    enrollments = (
        supabase.table("enrollments")
        .select("students(student_id, roll_number, users(full_name, email))")
        .eq("class_id", class_id)
        .execute()
        .data
        or []
    )
    student_map = {}
    for row in enrollments:
        st = row.get("students") or {}
        usr = st.get("users") or {}
        if st.get("student_id"):
            student_map[str(st["student_id"])] = {
                "student_id": str(st["student_id"]),
                "roll_number": st.get("roll_number"),
                "full_name": usr.get("full_name"),
                "email": usr.get("email"),
                "total": 0,
                "present": 0,
                "absent": 0,
                "late": 0,
                "attendance_percentage": 0.0,
            }

    all_records = (
        supabase.table("attendance")
        .select("*")
        .eq("class_id", class_id)
        .order("attendance_date", desc=True)
        .execute()
        .data
        or []
    )

    present_total = 0
    absent_total = 0
    late_total = 0
    for r in all_records:
        sid = str(r["student_id"])
        st_status = (r.get("status") or "").lower()
        if st_status == "present":
            present_total += 1
        elif st_status == "absent":
            absent_total += 1
        elif st_status == "late":
            late_total += 1

        if sid in student_map:
            student_map[sid]["total"] += 1
            if st_status in ("present", "absent", "late"):
                student_map[sid][st_status] += 1

    for st_stat in student_map.values():
        st_stat["attendance_percentage"] = _calc_percentage(
            st_stat["present"] + st_stat["late"], st_stat["total"]
        )

    filtered_records = all_records
    if attendance_date is not None:
        d_str = attendance_date.isoformat()
        filtered_records = [r for r in all_records if r.get("attendance_date") == d_str]

    enriched_records = []
    for r in filtered_records:
        info = student_map.get(str(r["student_id"]), {})
        enriched_records.append(
            {
                **r,
                "full_name": info.get("full_name"),
                "roll_number": info.get("roll_number"),
            }
        )

    total_records = len(all_records)
    return {
        "class_id": class_id,
        "class_stats": {
            "total_records": total_records,
            "present": present_total,
            "absent": absent_total,
            "late": late_total,
            "attendance_percentage": _calc_percentage(present_total + late_total, total_records),
        },
        "student_stats": list(student_map.values()),
        "records": enriched_records,
    }


def get_student_attendance(
    supabase: Client,
    student_id: str,
    class_id: Optional[str] = None,
) -> dict:
    if class_id:
        ensure_student_enrolled(supabase, student_id, class_id)

    query = (
        supabase.table("attendance")
        .select("*, classes(class_name, section)")
        .eq("student_id", student_id)
        .order("attendance_date", desc=True)
    )
    if class_id:
        query = query.eq("class_id", class_id)

    records = query.execute().data or []

    per_class: dict[str, dict] = {}
    present = 0
    absent = 0
    late = 0
    cleaned_records = []

    for r in records:
        cls = r.pop("classes", None) or {}
        cid = str(r["class_id"])
        st_status = (r.get("status") or "").lower()
        if st_status == "present":
            present += 1
        elif st_status == "absent":
            absent += 1
        elif st_status == "late":
            late += 1

        bucket = per_class.setdefault(
            cid,
            {
                "class_id": cid,
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
                "total": 0,
                "present": 0,
                "absent": 0,
                "late": 0,
                "attendance_percentage": 0.0,
            },
        )
        bucket["total"] += 1
        if st_status in ("present", "absent", "late"):
            bucket[st_status] += 1

        cleaned_records.append(
            {
                **r,
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
            }
        )

    for b in per_class.values():
        b["attendance_percentage"] = _calc_percentage(b["present"] + b["late"], b["total"])

    total = len(records)
    return {
        "overall_percentage": _calc_percentage(present + late, total),
        "total_sessions": total,
        "present": present,
        "absent": absent,
        "late": late,
        "per_class": list(per_class.values()),
        "records": cleaned_records,
    }
