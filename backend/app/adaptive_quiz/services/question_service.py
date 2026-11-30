"""LLM-backed generation of practice MCQs grounded in course learning resources."""

import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from pypdf import PdfReader

from app.adaptive_quiz.prompts import HUMAN_PROMPT, NO_MATERIAL, SYSTEM_PROMPT
from app.llm.client import get_chat_model
from app.mongodb import db
from app.schemas.practice import GeneratedQuestion

MAX_RESOURCES = 3
MAX_MATERIAL_CHARS = 6000


class _QuestionDraft(BaseModel):
    """Shape the LLM must return; metadata is added by the service."""

    subtopic: str = Field(description="Specific concept the question tests")
    question_text: str
    options: list[str] = Field(min_length=4, max_length=4, description="Exactly 4 options")
    correct_option: int = Field(ge=0, lt=4, description="Index (0-3) of the correct option")
    explanation: str


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


class QuestionGenerationService:
    """Generate one MCQ for a course topic and difficulty."""

    async def generate_question(
        self,
        student_id: str,
        course_id: str,
        topic: str,
        difficulty: Literal["easy", "medium", "hard"],
    ) -> GeneratedQuestion:
        # student_id is accepted for the student-context step; it does not
        # affect the prompt yet.
        course = await db.courses.find_one({"_id": course_id})
        if course is None:
            raise ValueError(f"Unknown course_id: {course_id}")
        if topic not in course["topics"]:
            raise ValueError(f"Topic {topic!r} is not part of course {course_id}")

        resources = await db.learning_resources.find(
            {"course_id": course_id, "topic": topic},
            {"file_data": 1},
        ).to_list(length=MAX_RESOURCES)
        with_files = [r for r in resources if r.get("file_data")]
        text = "\n\n".join(_pdf_text(bytes(r["file_data"])) for r in with_files)
        material = text[:MAX_MATERIAL_CHARS] or NO_MATERIAL
        source_resource_id = with_files[0]["_id"] if with_files else None

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=HUMAN_PROMPT.format(
                    course_code=course["code"],
                    course_name=course["name"],
                    topic=topic,
                    difficulty=difficulty,
                    material=material,
                )
            ),
        ]
        llm = get_chat_model().with_structured_output(_QuestionDraft)
        draft: _QuestionDraft = await llm.ainvoke(messages)

        return GeneratedQuestion(
            **draft.model_dump(),
            _id=str(uuid.uuid4()),
            course_id=course_id,
            topic=topic,
            difficulty=difficulty,
            source_resource_id=source_resource_id,
            generated_at=datetime.now(timezone.utc),
        )
