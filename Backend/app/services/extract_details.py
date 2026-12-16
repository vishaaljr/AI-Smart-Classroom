import os
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ConfigDict, Field

# Automatically reads GROQ_API_KEY from your .env file
load_dotenv()
client = Groq()


class ExtractedInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str = Field(
        description="The main subject or topic of the lecture."
    )
    assignment: str = Field(
        description="The name, title, or main task of the assignment, or 'None' if not mentioned."
    )
    deadline: str = Field(
        description="The due date and time, or 'Not specified' if missing."
    )
    summary: str = Field(
        description="A concise 1-2 sentence summary of the lecture text."
    )


def extract_details(raw_text: str) -> ExtractedInfo:
    completion = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract the main lecture topic, assignment details, deadline, "
                    "and a brief summary from the provided text."
                ),
            },
            {"role": "user", "content": raw_text},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "extracted_info",
                "strict": True,
                "schema": ExtractedInfo.model_json_schema(),
            },
        },
    )

    raw_json = completion.choices[0].message.content
    return ExtractedInfo.model_validate_json(raw_json)
