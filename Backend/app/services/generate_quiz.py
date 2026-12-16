import os
import json
from typing import List, Optional
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ConfigDict

# Load GROQ_API_KEY from .env file
load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# 1. Define the strict Pydantic schema for Groq Structured Outputs
class MCQQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Sets additionalProperties: False
    question: str
    options: List[str]
    correct_answer: str
    explanation: str

class Quiz(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Sets additionalProperties: False
    topic: str
    questions: List[MCQQuestion]


def generate_mcq_quiz(topic: str, summary: str, transcript: Optional[str] = None) -> Quiz:
    transcript_section = ""
    if transcript and transcript.strip():
        transcript_excerpt = transcript.strip()[:12000]
        transcript_section = f"\n    Lecture Transcript:\n    {transcript_excerpt}\n"

    prompt = f"""
    Generate a 5-question multiple-choice quiz based strictly on the following lecture details.
    Each question must have 4 distinct options, clearly identify the exact correct answer from the options, 
    and provide a brief explanation.

    Lecture Topic: {topic}
    Lecture Summary: {summary}
    {transcript_section}
    """

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "system",
                "content": "You are an expert educator creating accurate multiple-choice assessments from lecture notes.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "lecture_mcq_quiz",
                "strict": True,
                "schema": Quiz.model_json_schema(),
            },
        },
        temperature=0.3,
    )

    # Parse and validate the JSON response into the Pydantic model
    raw_content = response.choices[0].message.content
    return Quiz.model_validate_json(raw_content)


