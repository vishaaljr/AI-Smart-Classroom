import os
from dotenv import load_dotenv

# Load environment variables from project root .env
load_dotenv(override=True)

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_PUBLISHABLE_KEY: str = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
SUPABASE_SECRET_KEY: str = os.getenv("SUPABASE_SECRET_KEY", "")

GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")

AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY", "")
AWS_DEFAULT_REGION: str = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")
BUCKET_NAME: str = os.getenv("BUCKET_NAME", "")


def validate_supabase_config() -> None:
    if not all([SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY]):
        raise ValueError("Missing Supabase environment variables")


def get_bucket_name() -> str:
    if not BUCKET_NAME:
        raise ValueError("Missing BUCKET_NAME environment variable")
    return BUCKET_NAME
