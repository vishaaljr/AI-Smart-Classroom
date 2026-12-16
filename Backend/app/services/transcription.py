import os
import boto3
from dotenv import load_dotenv
from groq import Groq

from app.core.config import get_bucket_name
from app.services.s3_service import get_regional_s3_client

# Loads AWS and GROQ variables from .env into your environment
load_dotenv(override=True)

# Initialize clients
s3_client = boto3.client("s3", region_name=os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))
groq_client = Groq()


def transcribe_s3_audio(object_key: str, language: str = "en") -> str:
    """Retrieves an audio file from Amazon S3 in memory and transcribes it using Groq."""
    bucket_name = get_bucket_name()
    regional_s3 = get_regional_s3_client(bucket_name)

    # 1. Fetch the object from S3
    response = regional_s3.get_object(Bucket=bucket_name, Key=object_key)
    audio_bytes = response["Body"].read()
    
    # Extract just the filename (e.g., "uuid_recording.wav") for Groq's file tuple
    filename = os.path.basename(object_key)

    # 2. Send the bytes directly to Groq Whisper API
    transcription = groq_client.audio.transcriptions.create(
        file=(filename, audio_bytes),
        model="whisper-large-v3-turbo",
        response_format="json",
        language=language,
        temperature=0.0
    )
     
    return transcription.text
