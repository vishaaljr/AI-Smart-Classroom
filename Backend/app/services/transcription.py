import os
import boto3
from dotenv import load_dotenv
from groq import Groq

# Loads AWS and GROQ variables from .env into your environment


# Initialize clients
s3_client = boto3.client("s3")
groq_client = Groq()

BUCKET_NAME = "audio-files-bucket-123"

def transcribe_s3_audio(object_key: str, language: str = "en") -> str:
    """Retrieves an audio file from Amazon S3 in memory and transcribes it using Groq."""
    
    # 1. Fetch the object from S3
    response = s3_client.get_object(Bucket=BUCKET_NAME, Key=object_key)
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
