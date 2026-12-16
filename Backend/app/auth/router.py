from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.models import LoginRequest, RegisterRequest
from app.core.dependencies import PROFILE_TABLES, get_current_user
from app.core.supabase_client import (
    supabase_admin,
    supabase_auth,
    supabase_db,
)

router = APIRouter(prefix="/auth", tags=["user"])


@router.post("/api/register")
def register_user(data: RegisterRequest):
    if data.role not in PROFILE_TABLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user role",
        )

    if data.role == "student" and not (data.roll_number and data.roll_number.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Roll number is required for students",
        )

    if data.role == "teacher" and (
        not (data.employee_id and data.employee_id.strip())
        or not (data.department and data.department.strip())
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employee ID and department are required for teachers",
        )

    linked_student_id = None
    if data.role == "parent" and data.student_roll_number and data.student_roll_number.strip():
        student_res = (
            supabase_db.schema("public")
            .table("students")
            .select("student_id")
            .eq("roll_number", data.student_roll_number.strip())
            .maybe_single()
            .execute()
        )
        if not student_res or not student_res.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student with that roll number was not found",
            )
        linked_student_id = student_res.data["student_id"]

    user_id = None

    try:
        auth_res = supabase_admin.auth.admin.create_user(
            {
                "email": data.email,
                "password": data.password,
                "email_confirm": True,
            }
        )
        user_id = auth_res.user.id

        user_record = {
            "user_id": user_id,
            "full_name": data.full_name.strip(),
            "email": data.email,
            "phone": data.phone.strip(),
            "role": data.role,
        }
        supabase_db.schema("public").table("users").insert(user_record).execute()

        profile_table = PROFILE_TABLES[data.role]
        profile_record = {"user_id": user_id}

        if data.role == "student":
            profile_record["roll_number"] = data.roll_number.strip()
        elif data.role == "parent":
            profile_record["occupation"] = data.occupation.strip() if data.occupation else None
        elif data.role == "teacher":
            profile_record["employee_id"] = data.employee_id.strip()
            profile_record["department"] = data.department.strip()

        profile_res = (
            supabase_db.schema("public")
            .table(profile_table)
            .insert(profile_record)
            .execute()
        )

        if data.role == "parent" and linked_student_id and profile_res.data:
            parent_id = profile_res.data[0]["parent_id"]
            supabase_db.schema("public").table("student_parents").insert(
                {
                    "student_id": linked_student_id,
                    "parent_id": parent_id,
                    "relationship": (data.relationship or "Parent").strip() or "Parent",
                }
            ).execute()

        return {
            "message": "Registration successful",
            "user_id": user_id,
            "role": data.role,
        }

    except HTTPException:
        raise

    except Exception as e:
        print("REGISTRATION ERROR:", repr(e))

        if user_id:
            try:
                supabase_admin.auth.admin.delete_user(user_id)
            except Exception as rollback_error:
                print("ROLLBACK ERROR:", repr(rollback_error))

        err_msg = str(e).lower()
        if "already" in err_msg or "duplicate" in err_msg or "23505" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email, roll number, or employee ID already exists.",
            )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed. Please try again.",
        )


@router.post("/api/login")
def login_user(data: LoginRequest):
    try:
        auth_res = supabase_auth.auth.sign_in_with_password(
            {
                "email": data.email,
                "password": data.password,
            }
        )

        user_id = str(auth_res.user.id)
        access_token = auth_res.session.access_token

        user_record = (
            supabase_db.schema("public")
            .table("users")
            .select("*")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        user_data = user_record.data if user_record else None
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile record not found",
            )

        role = user_data["role"]
        profile_table = PROFILE_TABLES.get(role)
        if not profile_table:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid user role",
            )

        profile_record = (
            supabase_db.schema("public")
            .table(profile_table)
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
            "message": "Login successful",
            "access_token": access_token,
            "token_type": "bearer",
            "user": user_data,
            "profile": profile_data,
        }

    except HTTPException:
        raise

    except Exception as e:
        print("LOGIN ERROR:", repr(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login failed. Check your credentials or account configuration.",
        )


@router.get("/api/me")
def get_me(current_user: dict = Depends(get_current_user)):
    """Return the authenticated user's record, role profile, and linked children (if parent)."""
    user = current_user["user"]
    profile = current_user["profile"]
    response = {
        "user": user,
        "profile": profile,
    }

    if user.get("role") == "parent":
        links = (
            supabase_db.table("student_parents")
            .select("relationship, students(student_id, roll_number, users(user_id, full_name, email, phone))")
            .eq("parent_id", profile["parent_id"])
            .execute()
        )
        children = []
        for row in links.data or []:
            student = row.get("students") or {}
            student_user = student.get("users") or {}
            if student.get("student_id"):
                children.append(
                    {
                        "student_id": student["student_id"],
                        "roll_number": student.get("roll_number"),
                        "relationship": row.get("relationship"),
                        "full_name": student_user.get("full_name"),
                        "email": student_user.get("email"),
                    }
                )
        response["children"] = children

    return response
