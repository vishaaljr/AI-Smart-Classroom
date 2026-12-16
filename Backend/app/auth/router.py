
import os

from fastapi import APIRouter, HTTPException
from dotenv import load_dotenv
from supabase import create_client, Client

from app.auth.models import LoginRequest, RegisterRequest
from app.core.supabase_client import (
    supabase_auth,
    supabase_admin,
    supabase_db
)


router = APIRouter(prefix="/auth", tags=["user"])


# --------------------------------------------------
# 1. ENVIRONMENT CONFIGURATION
# --------------------------------------------------

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY")


if not all([
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY,
    SUPABASE_SECRET_KEY
]):
    raise ValueError("Missing Supabase environment variables")

# --------------------------------------------------
# 3. ROLE TABLE MAPPING
# --------------------------------------------------

PROFILE_TABLES = {
    "student": "students",
    "teacher": "teachers",
    "parent": "parents"
}


# --------------------------------------------------
# 4. REGISTER USER
# --------------------------------------------------

@router.post("/api/register")
def register_user(data: RegisterRequest):

    # Validate role
    if data.role not in PROFILE_TABLES:
        raise HTTPException(
            status_code=400,
            detail="Invalid user role"
        )

    # Validate student fields
    if data.role == "student" and not data.roll_number:
        raise HTTPException(
            status_code=400,
            detail="Roll number is required for students"
        )

    # Validate teacher fields
    if data.role == "teacher" and (
        not data.employee_id or not data.department
    ):
        raise HTTPException(
            status_code=400,
            detail="Employee ID and department are required for teachers"
        )

    user_id = None

    try:

        # ------------------------------------------
        # STEP 1: CREATE USER IN SUPABASE AUTH
        # ------------------------------------------

        auth_res = supabase_admin.auth.admin.create_user({
            "email": data.email,
            "password": data.password,
            "email_confirm": True
        })

        user_id = auth_res.user.id

        print("Auth user created:", user_id)


        # ------------------------------------------
        # STEP 2: INSERT INTO public.users
        # ------------------------------------------

        user_record = {
            "user_id": user_id,
            "full_name": data.full_name,
            "email": data.email,
            "phone": data.phone,
            "role": data.role
        }

        supabase_db.schema("public").table("users").insert(
            user_record
        ).execute()

        print("User record created")


        # ------------------------------------------
        # STEP 3: INSERT ROLE-SPECIFIC PROFILE
        # ------------------------------------------

        profile_table = PROFILE_TABLES[data.role]

        profile_record = {
            "user_id": user_id
        }

        if data.role == "student":

            profile_record["roll_number"] = data.roll_number

        elif data.role == "parent":

            profile_record["occupation"] = data.occupation

        elif data.role == "teacher":

            profile_record["employee_id"] = data.employee_id
            profile_record["department"] = data.department


        supabase_db.schema("public").table(
            profile_table
        ).insert(profile_record).execute()

        print("Profile created:", profile_table)


        # ------------------------------------------
        # STEP 4: SUCCESS RESPONSE
        # ------------------------------------------

        return {
            "message": "Registration successful",
            "user_id": user_id,
            "role": data.role
        }


    except Exception as e:

        print("REGISTRATION ERROR:", repr(e))

        # ------------------------------------------
        # ROLLBACK AUTH USER IF REGISTRATION FAILS
        # ------------------------------------------

        if user_id:

            try:
                supabase_admin.auth.admin.delete_user(user_id)
                print("Auth user rollback successful")

            except Exception as rollback_error:
                print("ROLLBACK ERROR:", repr(rollback_error))


        raise HTTPException(
            status_code=500,
            detail="Registration failed. Please try again."
        )


# --------------------------------------------------
# 5. LOGIN USER
# --------------------------------------------------

@router.post("/api/login")
def login_user(data: LoginRequest):

    try:

        # ------------------------------------------
        # STEP 1: AUTHENTICATE USER
        # ------------------------------------------

        auth_res = supabase_auth.auth.sign_in_with_password({
            "email": data.email,
            "password": data.password
        })

        user_id = auth_res.user.id

        access_token = auth_res.session.access_token

        print("Authenticated user:", user_id)


        # ------------------------------------------
        # STEP 2: FETCH BASIC USER INFORMATION
        # ------------------------------------------

        user_record = (
            supabase_db
            .schema("public")
            .table("users")
            .select("*")
            .eq("user_id", user_id)
            .single()
            .execute()
        )

        user_data = user_record.data

        print("User data:", user_data)


        # ------------------------------------------
        # STEP 3: GET USER ROLE
        # ------------------------------------------

        role = user_data["role"]

        profile_table = PROFILE_TABLES.get(role)

        if not profile_table:
            raise HTTPException(
                status_code=403,
                detail="Invalid user role"
            )


        # ------------------------------------------
        # STEP 4: FETCH ROLE-SPECIFIC PROFILE
        # ------------------------------------------

        profile_record = (
            supabase_db
            .schema("public")
            .table(profile_table)
            .select("*")
            .eq("user_id", user_id)
            .single()
            .execute()
        )

        profile_data = profile_record.data

        print("Profile data:", profile_data)


        # ------------------------------------------
        # STEP 5: RETURN LOGIN RESPONSE
        # ------------------------------------------

        return {
            "message": "Login successful",

            "access_token": access_token,

            "token_type": "bearer",

            "user": user_data,

            "profile": profile_data
        }


    except HTTPException:
        raise

    except Exception as e:

        print("LOGIN ERROR:", repr(e))

        raise HTTPException(
            status_code=401,
            detail="Login failed. Check your credentials or account configuration."
        )
