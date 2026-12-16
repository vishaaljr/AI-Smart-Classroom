from fastapi import HTTPException, status
from supabase import Client
from app.lectures.schemas import LectureUpdate
from app.services.lecture_pipeline import run_lecture_pipeline
from typing import Any
from fastapi import HTTPException, status
from supabase import Client


def _get_field(source: Any, key: str, default: Any = None) -> Any:
    if source is None:
        return default
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def create_and_process_lecture(
    supabase: Client,
    teacher_id: str,
    class_id: str,
    lecture_title: str,
    lecture_date: str,
    s3_key: str,
) -> dict:
    # 1. Verify the class exists and belongs to this teacher
    class_check = (
        supabase.table("classes")
        .select("class_id")
        .eq("class_id", class_id)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not class_check.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class not found or you do not own this class",
        )

    # 2. Run S3 -> Groq Whisper -> LLM extraction pipeline
    result = run_lecture_pipeline(s3_key)

    transcript = _get_field(result, "transcript")
    extracted = _get_field(result, "extracted", result)

    topic = _get_field(extracted, "topic") or lecture_title
    summary_text = _get_field(extracted, "summary")
    assignment_text = _get_field(extracted, "assignment")
    deadline = _get_field(extracted, "deadline") or None

    # 3. Insert into `lectures` (summary_id, assignment_id, lecture_id auto-generate)
    lecture_payload = {
        "class_id": class_id,
        "teacher_id": teacher_id,
        "lecture_title": lecture_title,
        "audio_url": s3_key,
        "transcript": transcript,
        "lecture_date": lecture_date,
    }
    lecture_res = supabase.table("lectures").insert(lecture_payload).execute()
    lecture_row = lecture_res.data[0]
    lecture_id = lecture_row["lecture_id"]

    # 4. Insert into `lecture_summaries` (summary is required)
    summary_row = None
    if summary_text:
        summary_payload = {
            "lecture_id": lecture_id,
            "summary": summary_text,
        }
        summary_res = (
            supabase.table("lecture_summaries").insert(summary_payload).execute()
        )
        summary_row = summary_res.data[0]

    # 5. Insert into `assignments` only if an assignment was extracted
    assignment_row = None
    if assignment_text:
        assignment_payload = {
            "class_id": class_id,
            "teacher_id": teacher_id,
            "lecture_id": lecture_id,
            "title": topic,
            "description": assignment_text,
            "due_date": deadline,
        }
        assignment_res = (
            supabase.table("assignments").insert(assignment_payload).execute()
        )
        assignment_row = assignment_res.data[0]

    return {
        "lecture": lecture_row,
        "summary": summary_row,
        "assignment": assignment_row,
    }


from typing import Optional
from uuid import UUID



def list_class_lectures(
    supabase: Client,
    teacher_id: str,
    class_id: Optional[UUID] = None,
) -> list[dict]:
    query = (
        supabase.table("lectures")
        .select("*")
        .eq("teacher_id", teacher_id)
        .order("lecture_date", desc=True)
    )
    if class_id is not None:
        query = query.eq("class_id", str(class_id))

    res = query.execute()
    return res.data


def get_lecture(
    supabase: Client,
    lecture_id: UUID,
    teacher_id: str,
) -> dict:
    lecture_id_str = str(lecture_id)

    lecture_res = (
        supabase.table("lectures")
        .select("*")
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not lecture_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found",
        )

    summary_res = (
        supabase.table("lecture_summaries")
        .select("*")
        .eq("lecture_id", lecture_id_str)
        .limit(1)
        .execute()
    )
    assignment_res = (
        supabase.table("assignments")
        .select("*")
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .limit(1)
        .execute()
    )

    return {
        "lecture": lecture_res.data[0],
        "summary": summary_res.data[0] if summary_res.data else None,
        "assignment": assignment_res.data[0] if assignment_res.data else None,
    }


def update_lecture(
    supabase: Client,
    lecture_id: UUID,
    teacher_id: str,
    payload: LectureUpdate,
) -> dict:
    lecture_id_str = str(lecture_id)

    existing = (
        supabase.table("lectures")
        .select("lecture_id")
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not existing.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found",
        )

    lecture_changes = {}
    if payload.lecture_title is not None:
        lecture_changes["lecture_title"] = payload.lecture_title
    if payload.lecture_date is not None:
        lecture_changes["lecture_date"] = payload.lecture_date.isoformat()

    if lecture_changes:
        (
            supabase.table("lectures")
            .update(lecture_changes)
            .eq("lecture_id", lecture_id_str)
            .eq("teacher_id", teacher_id)
            .execute()
        )

    if payload.summary is not None:
        existing_summary = (
            supabase.table("lecture_summaries")
            .select("summary_id")
            .eq("lecture_id", lecture_id_str)
            .limit(1)
            .execute()
        )
        if existing_summary.data:
            (
                supabase.table("lecture_summaries")
                .update({"summary": payload.summary})
                .eq("summary_id", existing_summary.data[0]["summary_id"])
                .execute()
            )
        else:
            (
                supabase.table("lecture_summaries")
                .insert({"lecture_id": lecture_id_str, "summary": payload.summary})
                .execute()
            )

    return get_lecture(
        supabase=supabase,
        lecture_id=lecture_id,
        teacher_id=teacher_id,
    )


def delete_lecture(
    supabase: Client,
    lecture_id: UUID,
    teacher_id: str,
) -> None:
    lecture_id_str = str(lecture_id)

    existing = (
        supabase.table("lectures")
        .select("lecture_id")
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not existing.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found",
        )

    # Delete child rows first in case foreign keys do not use ON DELETE CASCADE
    (
        supabase.table("lecture_summaries")
        .delete()
        .eq("lecture_id", lecture_id_str)
        .execute()
    )
    (
        supabase.table("assignments")
        .delete()
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    (
        supabase.table("lectures")
        .delete()
        .eq("lecture_id", lecture_id_str)
        .eq("teacher_id", teacher_id)
        .execute()
    )

