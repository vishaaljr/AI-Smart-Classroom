from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.supabase_client import get_supabase_db
from app.classes.models import ClassCreate, ClassResponse, ClassUpdate
from app.core.dependencies import (
    ensure_student_enrolled,
    ensure_teacher_owns_class,
    get_current_user,
    require_student_id,
    require_teacher_id,
)
from app.classes.class_services import (
    delete_class_by_id,
    get_available_classes_for_student,
    get_class_by_id,
    get_classes_by_student,
    get_classes_by_teacher,
    get_enrolled_students,
    insert_class,
    update_class_by_id,
)

router = APIRouter(prefix="/api/classes", tags=["classes"])


@router.post("", response_model=ClassResponse, status_code=status.HTTP_201_CREATED)
def create_class(
    payload: ClassCreate,
    teacher_id: str = Depends(require_teacher_id),
    supabase=Depends(get_supabase_db),
):
    return insert_class(
        supabase=supabase,
        teacher_id=teacher_id,
        class_name=payload.class_name,
        section=payload.section,
        academic_year=payload.academic_year,
    )


@router.get("", response_model=list[ClassResponse])
def list_my_classes(
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase_db),
):
    role = current_user["user"]["role"]

    if role == "teacher":
        teacher_id = str(current_user["profile"]["teacher_id"])
        return get_classes_by_teacher(supabase=supabase, teacher_id=teacher_id)

    if role == "student":
        student_id = str(current_user["profile"]["student_id"])
        return get_classes_by_student(supabase=supabase, student_id=student_id)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied",
    )


@router.get("/available")
def list_available_classes(
    student_id: str = Depends(require_student_id),
    supabase=Depends(get_supabase_db),
):
    return get_available_classes_for_student(supabase=supabase, student_id=student_id)


@router.get("/{class_id}", response_model=ClassResponse)
def get_class(
    class_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase_db),
):
    role = current_user["user"]["role"]
    row = get_class_by_id(supabase=supabase, class_id=str(class_id))
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")

    if role == "teacher":
        teacher_id = str(current_user["profile"]["teacher_id"])
        if str(row["teacher_id"]) != teacher_id:
            raise HTTPException(status_code=404, detail="Class not found")
        return row

    if role == "student":
        student_id = str(current_user["profile"]["student_id"])
        ensure_student_enrolled(supabase, student_id, str(class_id))
        return row

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.patch("/{class_id}", response_model=ClassResponse)
def update_class(
    class_id: UUID,
    payload: ClassUpdate,
    teacher_id: str = Depends(require_teacher_id),
    supabase=Depends(get_supabase_db),
):
    updates = {
        key: value.strip()
        for key, value in payload.model_dump(exclude_none=True).items()
    }
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    updated = update_class_by_id(
        supabase=supabase,
        class_id=str(class_id),
        teacher_id=teacher_id,
        updates=updates,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Class not found")
    return updated


@router.delete("/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(
    class_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase=Depends(get_supabase_db),
):
    deleted = delete_class_by_id(
        supabase=supabase,
        class_id=str(class_id),
        teacher_id=teacher_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Class not found")


@router.get("/{class_id}/students")
def list_class_students(
    class_id: UUID,
    teacher_id: str = Depends(require_teacher_id),
    supabase=Depends(get_supabase_db),
):
    ensure_teacher_owns_class(supabase, teacher_id, str(class_id))
    return get_enrolled_students(supabase=supabase, class_id=str(class_id))
