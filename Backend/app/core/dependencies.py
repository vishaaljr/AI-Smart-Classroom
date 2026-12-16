from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.supabase_client import (
    supabase_auth,
    supabase_db
)

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        # Get access token
        token = credentials.credentials

        # Verify token with Supabase Auth
        auth_response = supabase_auth.auth.get_user(token)

        if not auth_response.user:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

        user_id = auth_response.user.id

        # Fetch user details
        user_record = (
            supabase_db.table("users")
            .select("*")
            .eq("user_id", user_id)
            .single()
            .execute()
        )

        user_data = user_record.data

        # Fetch role-specific profile
        profile_tables = {
            "student": "students",
            "teacher": "teachers",
            "parent": "parents"
        }

        profile_table = profile_tables.get(user_data["role"])

        if not profile_table:
            raise HTTPException(
                status_code=403,
                detail="Invalid user role"
            )

        profile_record = (
            supabase_db.table(profile_table)
            .select("*")
            .eq("user_id", user_id)
            .single()
            .execute()
        )

        return {
            "user": user_data,
            "profile": profile_record.data
        }

    except HTTPException:
        raise

    except Exception as e:
        print("AUTHENTICATION ERROR:", repr(e))

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )