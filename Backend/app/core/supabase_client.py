
import os
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables
load_dotenv(override=True)

# Supabase credentials
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY")

# Validate credentials
if not all([
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY,
    SUPABASE_SECRET_KEY
]):
    raise ValueError("Missing Supabase environment variables")


# 1. Authentication client
supabase_auth: Client = create_client(
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY
)


# 2. Admin client (create/delete Auth users)
supabase_admin: Client = create_client(
    SUPABASE_URL,
    SUPABASE_SECRET_KEY
)


# 3. Database client

supabase_db: Client = create_client(
    SUPABASE_URL,
    SUPABASE_SECRET_KEY
)

def get_supabase_db() -> Client:
    return supabase_db
