"""LLM generation of practice MCQs grounded in retrieved course material.

One generator serves every caller: a batch per difficulty when a document is
ingested, or a single question at one difficulty during a quiz. Each question
cites the passage it came from, and callers pass the concepts already used so
new questions test something different.
"""

import json
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.adaptive_quiz.prompts import HUMAN_PROMPT, SYSTEM_PROMPT
from app.adaptive_quiz.services.material_service import Passage, document_passages, topic_passages
from app.llm.client import get_chat_model
from app.mongodb import db
from app.schemas.practice import Difficulty, GeneratedQuestion

MAX_COVERED_CONCEPTS = 30


class NoMaterialError(HTTPException):
    """The uploaded material has nothing to base questions about a topic on."""

    def __init__(self) -> None:
        super().__init__(status_code=409, detail="The uploaded material doesn't cover this topic yet")


class _QuestionDraft(BaseModel):
    """Shape the LLM must return per question; metadata is added by the service."""

    subtopic: str = Field(description="Specific concept the question tests")
    difficulty: Difficulty
    question_text: str
    options: list[str] = Field(min_length=4, max_length=4, description="Exactly 4 options")
    correct_option: int = Field(ge=0, lt=4, description="Index (0-3) of the correct option")
    explanation: str
    source_number: int = Field(description="Number of the supporting source passage")


class _QuestionBatch(BaseModel):
    """Shape the LLM must return for one request."""

    questions: list[_QuestionDraft] = Field(description="Empty if the material does not teach the topic")


class QuestionGenerationService:
    """Generate source-grounded MCQs for a course topic."""

    async def generate(
        self,
        course_id: str,
        topic: str,
        counts: Mapping[Difficulty, int],
        covered_concepts: Sequence[str] = (),
        document: dict[str, Any] | None = None,
    ) -> list[GeneratedQuestion]:
        """Return up to `counts[d]` new questions per difficulty, avoiding covered concepts.

        Uses all the topic's material, or only `document` if one is given.
        """
        wanted = {difficulty: n for difficulty, n in counts.items() if n > 0}
        if not wanted:
            raise ValueError("Request at least one question")
        course = await db.courses.find_one({"_id": course_id})
        if course is None:
            raise ValueError(f"Unknown course_id: {course_id}")
        if topic not in course["topics"]:
            raise ValueError(f"Topic {topic!r} is not part of course {course_id}")

        passages = await (document_passages(document, topic) if document else topic_passages(course_id, topic))
        if not passages:
            raise NoMaterialError

        llm = get_chat_model().with_structured_output(_QuestionBatch)
        batch: _QuestionBatch = await llm.ainvoke(_messages(course, topic, passages, wanted, covered_concepts))
        if not batch.questions:
            raise NoMaterialError
        questions = _to_questions(batch.questions, passages, wanted, course_id, topic)
        if not questions:
            raise HTTPException(
                status_code=502,
                detail="Generated questions did not match the request or cite valid source passages",
            )
        return questions


def _messages(
    course: dict,
    topic: str,
    passages: list[Passage],
    wanted: Mapping[Difficulty, int],
    covered_concepts: Sequence[str],
) -> list[SystemMessage | HumanMessage]:
    """Build the system and human messages for one generation request."""
    material = json.dumps(
        [{"source_number": i, "text": p.text} for i, p in enumerate(passages, 1)],
        ensure_ascii=False,
    )
    covered = list(dict.fromkeys(covered_concepts))[-MAX_COVERED_CONCEPTS:]
    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=HUMAN_PROMPT.format(
                course_code=course["code"],
                course_name=course["name"],
                topic=topic,
                material=material,
                difficulty_mix="\n".join(f"- {n} {d}" for d, n in wanted.items()),
                covered_concepts="\n".join(f"- {c}" for c in covered) or "- none yet",
            )
        ),
    ]


def _to_questions(
    drafts: list[_QuestionDraft],
    passages: list[Passage],
    wanted: Mapping[Difficulty, int],
    course_id: str,
    topic: str,
) -> list[GeneratedQuestion]:
    """Keep drafts that cite a real passage, capped at the requested count per difficulty."""
    remaining = dict(wanted)
    now = datetime.now(timezone.utc)
    questions = []
    for draft in drafts:
        if remaining.get(draft.difficulty, 0) < 1 or not 1 <= draft.source_number <= len(passages):
            continue
        remaining[draft.difficulty] -= 1
        passage = passages[draft.source_number - 1]
        questions.append(
            GeneratedQuestion(
                **draft.model_dump(exclude={"source_number"}),
                _id=str(uuid.uuid4()),
                course_id=course_id,
                topic=topic,
                source_resource_id=passage.chunk.doc_id,
                source_chunk_id=passage.chunk.chunk_id,
                source_quote=passage.text,
                source_filename=passage.chunk.source,
                source_page=passage.chunk.page,
                generated_at=now,
            )
        )
    return questions
