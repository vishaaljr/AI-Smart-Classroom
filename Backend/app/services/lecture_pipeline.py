from app.services.extract_details import extract_details
from app.services.generate_quiz import generate_mcq_quiz
from app.services.transcription import transcribe_s3_audio


def run_lecture_pipeline(object_key: str) -> dict:
    # 1. Transcribe audio from S3
    transcript = transcribe_s3_audio(object_key)
    # 2. Extract topic, assignment, deadline, and summary
    extracted = extract_details(transcript)

    result = {
        "object_key": object_key,
        "transcript": transcript,
        "transcription": transcript,
        **extracted.model_dump(mode="json"),
    }

    return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        print(run_lecture_pipeline(sys.argv[1]))

    

    