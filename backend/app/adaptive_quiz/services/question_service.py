"""LLM-backed generation of practice MCQs grounded in course learning resources."""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError

from app.adaptive_quiz.prompts import HUMAN_PROMPT, SYSTEM_PROMPT
from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.llm.client import get_chat_model
from app.mongodb import db
from app.rag import rag_request
from app.schemas.practice import GeneratedQuestion

MAX_MATERIAL_CHARS = 6000
PASSAGE_SIZE = 500
PASSAGE_STEP = 500
RAG_TOP_K = 4


class _Chunk(BaseModel):
    chunk_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source: str = Field(min_length=1)
    page: int
    course_id: str
    topic_id: str
    score: float = Field(allow_inf_nan=False)


class _QuestionDraft(BaseModel):
    """Shape the LLM must return per question; metadata is added by the service."""

    subtopic: str = Field(description="Specific concept the question tests")
    difficulty: Literal["easy", "medium", "hard"]
    question_text: str
    options: list[str] = Field(min_length=4, max_length=4, description="Exactly 4 options")
    correct_option: int = Field(ge=0, lt=4, description="Index (0-3) of the correct option")
    explanation: str
    source_number: int = Field(description="Number of the supporting source passage")


class _QuestionBatch(BaseModel):
    questions: list[_QuestionDraft] = Field(min_length=1)


def _difficulty_counts(total: int) -> tuple[int, int, int]:
    """Split total questions into a balanced (easy, medium, hard) mix."""
    base, rem = divmod(total, 3)
    easy = base + (1 if rem == 2 else 0)
    medium = base + (1 if rem >= 1 else 0)
    hard = base
    return easy, medium, hard


async def _retrieve_chunks(course_id: str, topic: str) -> list[_Chunk]:
    topic_ids = (topic, COURSE_WIDE_TOPIC_ID)
    responses = await asyncio.gather(
        *(
            rag_request(
                "POST",
                "/retrieve",
                json={"query": topic, "course_id": course_id, "topic_id": tid, "top_k": RAG_TOP_K},
            )
            for tid in topic_ids
        )
    )

    chunks: list[_Chunk] = []
    seen: set[str] = set()
    for topic_id, response in zip(topic_ids, responses):
        remaining = MAX_MATERIAL_CHARS // len(topic_ids)
        raw_chunks = response.get("chunks")
        if not isinstance(raw_chunks, list):
            raise HTTPException(status_code=502, detail="RAG service returned invalid chunks")
        try:
            retrieved = [_Chunk.model_validate(item) for item in raw_chunks]
        except ValidationError as error:
            raise HTTPException(status_code=502, detail="RAG service returned invalid chunks") from error
        for chunk in retrieved:
            if chunk.course_id != course_id or chunk.topic_id != topic_id:
                raise HTTPException(status_code=502, detail="RAG returned material for a different course or topic")
            if chunk.chunk_id not in seen and remaining > 0 and chunk.text.strip():
                chunk.text = chunk.text[:remaining]
                chunks.append(chunk)
                seen.add(chunk.chunk_id)
                remaining -= len(chunk.text)
    return chunks


def _source_passages(chunks: list[_Chunk]) -> list[tuple[_Chunk, str]]:
    passages = []
    for chunk in chunks:
        for start in range(0, len(chunk.text), PASSAGE_STEP):
            passage = chunk.text[start:start + PASSAGE_SIZE].strip()
            if passage:
                passages.append((chunk, passage))
            if start + PASSAGE_SIZE >= len(chunk.text):
                break
    return passages


class QuestionGenerationService:
    """Generate a mixed-difficulty pool of MCQs for a course topic."""

    async def generate_question_pool(
        self,
        course_id: str,
        topic: str,
        total_questions: int,
    ) -> list[GeneratedQuestion]:
        if total_questions < 1:
            raise ValueError("total_questions must be at least 1")

        course = await db.courses.find_one({"_id": course_id})
        if course is None:
            raise ValueError(f"Unknown course_id: {course_id}")
        if topic not in course["topics"]:
            raise ValueError(f"Topic {topic!r} is not part of course {course_id}")

        chunks = await _retrieve_chunks(course_id, topic)
        if not chunks:
            raise HTTPException(status_code=409, detail="No uploaded material is available for this topic yet")
        passages = _source_passages(chunks)
        material = json.dumps(
            [{"source_number": i, "text": text} for i, (_, text) in enumerate(passages, 1)],
            ensure_ascii=False,
        )

        easy_count, medium_count, hard_count = _difficulty_counts(total_questions)
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=HUMAN_PROMPT.format(
                    course_code=course["code"],
                    course_name=course["name"],
                    topic=topic,
                    material=material,
                    total_count=total_questions,
                    easy_count=easy_count,
                    medium_count=medium_count,
                    hard_count=hard_count,
                )
            ),
        ]

        llm = get_chat_model().with_structured_output(_QuestionBatch)
        batch: _QuestionBatch = await llm.ainvoke(messages)

        now = datetime.now(timezone.utc)
        questions: list[GeneratedQuestion] = []
        for draft in batch.questions:
            if not 1 <= draft.source_number <= len(passages):
                continue
            source, source_quote = passages[draft.source_number - 1]
            questions.append(
                GeneratedQuestion(
                    **draft.model_dump(exclude={"source_number"}),
                    _id=str(uuid.uuid4()),
                    course_id=course_id,
                    topic=topic,
                    source_resource_id=source.doc_id,
                    source_chunk_id=source.chunk_id,
                    source_quote=source_quote,
                    source_filename=source.source,
                    source_page=source.page,
                    generated_at=now,
                )
            )

        if not questions:
            raise HTTPException(
                status_code=502,
                detail="Generated questions did not reference valid source passages; please try again",
            )
        return questions
