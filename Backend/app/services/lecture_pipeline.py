from app.services.extract_details import extract_details
from app.services.generate_quiz import generate_mcq_quiz
from app.services.transcription import transcribe_s3_audio


def run_lecture_pipeline(object_key:str):
    

    # 2. Transcribe audio from S3
    transcript = transcribe_s3_audio(object_key)
    # 3. Extract topic, assignment, deadline, and summary
    extracted = extract_details(transcript)

    result = {
        "object_key": object_key,
        "transcription":transcript
        **extracted.model_dump(mode="json"),
    }

    return result



    # 4. Generate 5-question MCQ quiz from extracted topic & summary
    # quiz_data = generate_mcq_quiz(extracted.topic, extracted.summary)
    # for idx, q in enumerate(quiz_data.questions, start=1):
    #     print(f"Q{idx}: {q.question}")
    #     for opt in q.options:
    #         print(f"   - {opt}")
    #     print(f"   Answer: {q.correct_answer}")
    #     print(f"   Explanation: {q.explanation}\n")


if __name__ == "__main__":
    run_lecture_pipeline()

    

    