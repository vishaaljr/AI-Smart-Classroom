
from supabase import create_client, Client

from app.core.config import (
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY,
    SUPABASE_SECRET_KEY,
    validate_supabase_config,
)

validate_supabase_config()

# 1. Authentication client (anon/publishable key)
supabase_auth: Client = create_client(
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY,
)

# 2. Admin client (create/delete Auth users)
supabase_admin: Client = create_client(
    SUPABASE_URL,
    SUPABASE_SECRET_KEY,
)

# 3. Database client (service role, server-side only)
supabase_db: Client = create_client(
    SUPABASE_URL,
    SUPABASE_SECRET_KEY,
)


def get_supabase_db() -> Client:
    return supabase_db
