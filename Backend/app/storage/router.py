from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from supabase import Client

from app.core.config import get_bucket_name
from app.core.dependencies import (
    ensure_parent_linked_to_student,
    ensure_student_enrolled,
    ensure_teacher_owns_class,
    get_current_user,
    require_student_id,
    require_teacher_id,
)
from app.core.supabase_client import get_supabase_db
from app.services.s3_service import (
    build_lecture_s3_key,
    build_submission_s3_key,
    generate_presigned_download_url,
    generate_presigned_upload_url,
)

router = APIRouter(prefix="/api/storage", tags=["Storage"])


class LectureUploadUrlRequest(BaseModel):
    class_id: UUID
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(default="audio/webm", min_length=1, max_length=120)


class SubmissionUploadUrlRequest(BaseModel):
    assignment_id: UUID
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(default="application/pdf", min_length=1, max_length=120)


class PresignedUrlResponse(BaseModel):
    upload_url: str
    s3_key: str
    bucket: str
    expires_in: int


@router.post("/lecture-upload-url", response_model=PresignedUrlResponse)
def create_lecture_upload_url(
    payload: LectureUploadUrlRequest,
    teacher_id: str = Depends(require_teacher_id),
    supabase: Client = Depends(get_supabase_db),
):
    ensure_teacher_owns_class(supabase, teacher_id, str(payload.class_id))
    s3_key = build_lecture_s3_key(str(payload.class_id), teacher_id, payload.filename)
    expires_in = 900
    upload_url = generate_presigned_upload_url(
        object_key=s3_key,
        content_type=payload.content_type,
        expires_in=expires_in,
    )
    return {
        "upload_url": upload_url,
        "s3_key": s3_key,
        "bucket": get_bucket_name(),
        "expires_in": expires_in,
    }


@router.post("/submission-upload-url", response_model=PresignedUrlResponse)
def create_submission_upload_url(
    payload: SubmissionUploadUrlRequest,
    student_id: str = Depends(require_student_id),
    supabase: Client = Depends(get_supabase_db),
):
    assignment_res = (
        supabase.table("assignments")
        .select("assignment_id, class_id")
        .eq("assignment_id", str(payload.assignment_id))
        .maybe_single()
        .execute()
    )
    if not assignment_res or not assignment_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found",
        )

    class_id = str(assignment_res.data["class_id"])
    ensure_student_enrolled(supabase, student_id, class_id)

    s3_key = build_submission_s3_key(str(payload.assignment_id), student_id, payload.filename)
    expires_in = 900
    upload_url = generate_presigned_upload_url(
        object_key=s3_key,
        content_type=payload.content_type,
        expires_in=expires_in,
    )
    return {
        "upload_url": upload_url,
        "s3_key": s3_key,
        "bucket": get_bucket_name(),
        "expires_in": expires_in,
    }


@router.get("/download-url")
def get_download_url(
    s3_key: str = Query(..., min_length=1),
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    profile = current_user["profile"]

    # Check if key belongs to a lecture
    lecture_res = (
        supabase.table("lectures")
        .select("lecture_id, class_id, teacher_id")
        .eq("audio_url", s3_key)
        .limit(1)
        .execute()
    )
    if lecture_res.data:
        lecture = lecture_res.data[0]
        if role == "teacher" and str(lecture["teacher_id"]) == str(profile["teacher_id"]):
            return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        if role == "student":
            ensure_student_enrolled(supabase, str(profile["student_id"]), str(lecture["class_id"]))
            return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        if role == "parent":
            parent_id = str(profile["parent_id"])
            children = (
                supabase.table("student_parents")
                .select("student_id")
                .eq("parent_id", parent_id)
                .execute()
            )
            child_ids = [c["student_id"] for c in (children.data or [])]
            if child_ids:
                enrolled = (
                    supabase.table("enrollments")
                    .select("enrollment_id")
                    .eq("class_id", str(lecture["class_id"]))
                    .in_("student_id", child_ids)
                    .limit(1)
                    .execute()
                )
                if enrolled.data:
                    return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Check if key belongs to a submission
    sub_res = (
        supabase.table("submissions")
        .select("submission_id, student_id, assignments(class_id, teacher_id)")
        .eq("submission_url", s3_key)
        .limit(1)
        .execute()
    )
    if sub_res.data:
        sub = sub_res.data[0]
        assignment_info = sub.get("assignments") or {}
        if role == "student" and str(sub["student_id"]) == str(profile["student_id"]):
            return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        if role == "teacher" and str(assignment_info.get("teacher_id")) == str(profile["teacher_id"]):
            return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        if role == "parent":
            ensure_parent_linked_to_student(supabase, str(profile["parent_id"]), str(sub["student_id"]))
            return {"download_url": generate_presigned_download_url(s3_key), "expires_in": 900}
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
