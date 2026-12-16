from datetime import datetime, timezone
from typing import Optional
from dateutil import parser as date_parser
from fastapi import HTTPException, status
from supabase import Client

from app.assignments.schemas import AssignmentCreate, AssignmentUpdate
from app.core.dependencies import ensure_student_enrolled, ensure_teacher_owns_class


def _parse_iso(dt_str: str) -> datetime:
    parsed = date_parser.isoparse(dt_str)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def create_assignment(
    supabase: Client,
    teacher_id: str,
    payload: AssignmentCreate,
) -> dict:
    class_id = str(payload.class_id)
    ensure_teacher_owns_class(supabase, teacher_id, class_id)

    lecture_id = str(payload.lecture_id) if payload.lecture_id else None
    if lecture_id:
        lec_res = (
            supabase.table("lectures")
            .select("lecture_id, class_id, teacher_id")
            .eq("lecture_id", lecture_id)
            .eq("teacher_id", teacher_id)
            .maybe_single()
            .execute()
        )
        if not lec_res or not lec_res.data or str(lec_res.data["class_id"]) != class_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lecture not found for this class",
            )

    due_dt = payload.due_date
    if due_dt.tzinfo is None:
        due_dt = due_dt.replace(tzinfo=timezone.utc)

    row = {
        "class_id": class_id,
        "teacher_id": teacher_id,
        "lecture_id": lecture_id,
        "title": payload.title.strip(),
        "description": payload.description.strip() if payload.description else None,
        "due_date": due_dt.isoformat(),
    }
    res = supabase.table("assignments").insert(row).execute()
    return res.data[0]


def list_teacher_assignments(
    supabase: Client,
    teacher_id: str,
    class_id: Optional[str] = None,
) -> list[dict]:
    query = (
        supabase.table("assignments")
        .select("*, classes(class_name, section)")
        .eq("teacher_id", teacher_id)
        .order("due_date", desc=False)
    )
    if class_id:
        query = query.eq("class_id", class_id)

    assignments = query.execute().data or []
    if not assignments:
        return []

    assignment_ids = [a["assignment_id"] for a in assignments]
    class_ids = list({a["class_id"] for a in assignments})

    enrollments_res = (
        supabase.table("enrollments")
        .select("class_id, student_id")
        .in_("class_id", class_ids)
        .execute()
    )
    enrolled_by_class: dict[str, set[str]] = {}
    for row in enrollments_res.data or []:
        enrolled_by_class.setdefault(str(row["class_id"]), set()).add(str(row["student_id"]))

    submissions_res = (
        supabase.table("submissions")
        .select("assignment_id, student_id, status")
        .in_("assignment_id", assignment_ids)
        .execute()
    )
    subs_by_assignment: dict[str, list[dict]] = {}
    for s in submissions_res.data or []:
        subs_by_assignment.setdefault(str(s["assignment_id"]), []).append(s)

    now = datetime.now(timezone.utc)
    enriched = []
    for a in assignments:
        aid = str(a["assignment_id"])
        cid = str(a["class_id"])
        cls = a.pop("classes", None) or {}
        total_students = len(enrolled_by_class.get(cid, set()))
        subs = subs_by_assignment.get(aid, [])
        submitted_count = len(subs)
        due_dt = _parse_iso(a["due_date"])
        enriched.append(
            {
                **a,
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
                "total_students": total_students,
                "submitted_count": submitted_count,
                "pending_count": max(0, total_students - submitted_count),
                "is_overdue": now > due_dt,
            }
        )
    return enriched


def list_student_assignments(
    supabase: Client,
    student_id: str,
    class_id: Optional[str] = None,
) -> list[dict]:
    enroll_query = (
        supabase.table("enrollments")
        .select("class_id")
        .eq("student_id", student_id)
    )
    if class_id:
        enroll_query = enroll_query.eq("class_id", class_id)
    enrollments = enroll_query.execute().data or []
    class_ids = [str(e["class_id"]) for e in enrollments]
    if not class_ids:
        return []

    assignments = (
        supabase.table("assignments")
        .select("*, classes(class_name, section)")
        .in_("class_id", class_ids)
        .order("due_date", desc=False)
        .execute()
        .data
        or []
    )
    if not assignments:
        return []

    assignment_ids = [a["assignment_id"] for a in assignments]
    subs_res = (
        supabase.table("submissions")
        .select("*")
        .eq("student_id", student_id)
        .in_("assignment_id", assignment_ids)
        .execute()
    )
    sub_by_aid = {str(s["assignment_id"]): s for s in (subs_res.data or [])}

    now = datetime.now(timezone.utc)
    results = []
    for a in assignments:
        aid = str(a["assignment_id"])
        cls = a.pop("classes", None) or {}
        sub = sub_by_aid.get(aid)
        due_dt = _parse_iso(a["due_date"])
        is_overdue = (sub is None) and (now > due_dt)
        effective_status = sub["status"] if sub else ("overdue" if is_overdue else "pending")
        results.append(
            {
                **a,
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
                "submission": sub,
                "effective_status": effective_status,
                "is_overdue": is_overdue,
            }
        )
    return results


def get_assignment_detail(
    supabase: Client,
    assignment_id: str,
    current_user: dict,
) -> dict:
    res = (
        supabase.table("assignments")
        .select("*, classes(class_name, section)")
        .eq("assignment_id", assignment_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    assignment = res.data
    role = current_user["user"]["role"]
    profile = current_user["profile"]
    cls = assignment.pop("classes", None) or {}
    assignment["class_name"] = cls.get("class_name")
    assignment["section"] = cls.get("section")

    if role == "teacher":
        if str(assignment["teacher_id"]) != str(profile["teacher_id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        return assignment

    if role == "student":
        student_id = str(profile["student_id"])
        ensure_student_enrolled(supabase, student_id, str(assignment["class_id"]))
        sub_res = (
            supabase.table("submissions")
            .select("*")
            .eq("assignment_id", assignment_id)
            .eq("student_id", student_id)
            .maybe_single()
            .execute()
        )
        sub = sub_res.data if sub_res else None
        due_dt = _parse_iso(assignment["due_date"])
        now = datetime.now(timezone.utc)
        is_overdue = (sub is None) and (now > due_dt)
        assignment["submission"] = sub
        assignment["effective_status"] = sub["status"] if sub else ("overdue" if is_overdue else "pending")
        assignment["is_overdue"] = is_overdue
        return assignment

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


def update_assignment(
    supabase: Client,
    assignment_id: str,
    teacher_id: str,
    payload: AssignmentUpdate,
) -> dict:
    updates = {}
    if payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Title cannot be blank")
        updates["title"] = cleaned
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.due_date is not None:
        due_dt = payload.due_date
        if due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=timezone.utc)
        updates["due_date"] = due_dt.isoformat()

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    res = (
        supabase.table("assignments")
        .update(updates)
        .eq("assignment_id", assignment_id)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
    return res.data[0]


def delete_assignment(
    supabase: Client,
    assignment_id: str,
    teacher_id: str,
) -> None:
    existing = (
        supabase.table("assignments")
        .select("assignment_id")
        .eq("assignment_id", assignment_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not existing or not existing.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    supabase.table("ivr_calls").delete().eq("assignment_id", assignment_id).execute()
    supabase.table("submissions").delete().eq("assignment_id", assignment_id).execute()
    supabase.table("assignments").delete().eq("assignment_id", assignment_id).eq("teacher_id", teacher_id).execute()


def get_assignment_submissions_for_teacher(
    supabase: Client,
    assignment_id: str,
    teacher_id: str,
) -> dict:
    a_res = (
        supabase.table("assignments")
        .select("*")
        .eq("assignment_id", assignment_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not a_res or not a_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    assignment = a_res.data
    due_dt = _parse_iso(assignment["due_date"])
    now = datetime.now(timezone.utc)

    enrollments = (
        supabase.table("enrollments")
        .select("students(student_id, roll_number, users(full_name, email))")
        .eq("class_id", assignment["class_id"])
        .execute()
        .data
        or []
    )

    submissions = (
        supabase.table("submissions")
        .select("*")
        .eq("assignment_id", assignment_id)
        .execute()
        .data
        or []
    )
    sub_by_student = {str(s["student_id"]): s for s in submissions}

    roster = []
    submitted_count = 0
    pending_count = 0
    overdue_count = 0

    for row in enrollments:
        student = row.get("students") or {}
        user = student.get("users") or {}
        sid = str(student.get("student_id", ""))
        if not sid:
            continue
        sub = sub_by_student.get(sid)
        if sub:
            submitted_count += 1
            roster.append(
                {
                    "student_id": sid,
                    "roll_number": student.get("roll_number"),
                    "full_name": user.get("full_name"),
                    "email": user.get("email"),
                    "submission_id": sub["submission_id"],
                    "submission_url": sub.get("submission_url"),
                    "submitted_at": sub.get("submitted_at"),
                    "status": sub.get("status", "submitted"),
                }
            )
        else:
            st = "overdue" if now > due_dt else "pending"
            if st == "overdue":
                overdue_count += 1
            else:
                pending_count += 1
            roster.append(
                {
                    "student_id": sid,
                    "roll_number": student.get("roll_number"),
                    "full_name": user.get("full_name"),
                    "email": user.get("email"),
                    "submission_id": None,
                    "submission_url": None,
                    "submitted_at": None,
                    "status": st,
                }
            )

    return {
        "assignment": assignment,
        "summary": {
            "total_students": len(roster),
            "submitted": submitted_count,
            "pending": pending_count,
            "overdue": overdue_count,
        },
        "students": roster,
    }


def submit_student_assignment(
    supabase: Client,
    assignment_id: str,
    student_id: str,
    submission_url: str,
) -> dict:
    a_res = (
        supabase.table("assignments")
        .select("assignment_id, class_id, due_date")
        .eq("assignment_id", assignment_id)
        .maybe_single()
        .execute()
    )
    if not a_res or not a_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    assignment = a_res.data
    ensure_student_enrolled(supabase, student_id, str(assignment["class_id"]))

    expected_prefix = f"submissions/{assignment_id}/{student_id}/"
    if not submission_url.startswith(expected_prefix):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid submission key for this student and assignment",
        )

    now = datetime.now(timezone.utc)
    due_dt = _parse_iso(assignment["due_date"])
    sub_status = "late" if now > due_dt else "submitted"

    existing = (
        supabase.table("submissions")
        .select("submission_id")
        .eq("assignment_id", assignment_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if existing and existing.data:
        res = (
            supabase.table("submissions")
            .update(
                {
                    "submission_url": submission_url,
                    "submitted_at": now.isoformat(),
                    "status": sub_status,
                }
            )
            .eq("submission_id", existing.data["submission_id"])
            .execute()
        )
        return res.data[0]

    res = (
        supabase.table("submissions")
        .insert(
            {
                "assignment_id": assignment_id,
                "student_id": student_id,
                "submission_url": submission_url,
                "submitted_at": now.isoformat(),
                "status": sub_status,
            }
        )
        .execute()
    )
    return res.data[0]


def evaluate_submission(
    supabase: Client,
    submission_id: str,
    teacher_id: str,
    new_status: str,
) -> dict:
    sub_res = (
        supabase.table("submissions")
        .select("*, assignments(teacher_id)")
        .eq("submission_id", submission_id)
        .maybe_single()
        .execute()
    )
    if not sub_res or not sub_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    assignment = sub_res.data.get("assignments") or {}
    if str(assignment.get("teacher_id")) != teacher_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    res = (
        supabase.table("submissions")
        .update({"status": new_status})
        .eq("submission_id", submission_id)
        .execute()
    )
    return res.data[0]
