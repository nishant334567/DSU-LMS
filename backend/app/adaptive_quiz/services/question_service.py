"""LLM-backed generation of practice MCQs grounded in course learning resources."""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError

from app.adaptive_quiz.prompts import GROUNDING_PROMPT, HUMAN_PROMPT, SYSTEM_PROMPT
from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.llm.client import get_chat_model
from app.mongodb import db
from app.rag import rag_request
from app.schemas.practice import GeneratedQuestion

MAX_MATERIAL_CHARS = 12000
PASSAGE_SIZE = 500
PASSAGE_STEP = 400
logger = logging.getLogger(__name__)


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
    """Shape the LLM must return; metadata is added by the service."""

    subtopic: str = Field(description="Specific concept the question tests")
    question_text: str
    options: list[str] = Field(min_length=4, max_length=4, description="Exactly 4 options")
    correct_option: int = Field(ge=0, lt=4, description="Index (0-3) of the correct option")
    explanation: str
    source_number: int = Field(description="Number of the supporting source passage")


class _GroundingReview(BaseModel):
    supported: bool = Field(description="Whether the question and answer are supported by the source")
    reason: str = Field(description="Brief reason for the grounding decision")


async def _retrieve_chunks(course_id: str, topic: str) -> list[_Chunk]:
    chunks: list[_Chunk] = []
    seen: set[str] = set()
    for topic_id in (topic, COURSE_WIDE_TOPIC_ID):
        remaining = MAX_MATERIAL_CHARS // 2
        response = await rag_request(
            "POST", "/retrieve",
            json={"query": topic, "course_id": course_id, "topic_id": topic_id, "top_k": 5},
        )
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
    """Generate one MCQ for a course topic and difficulty."""

    async def generate_question(
        self,
        course_id: str,
        topic: str,
        difficulty: Literal["easy", "medium", "hard"],
    ) -> GeneratedQuestion:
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
        reviewer = get_chat_model().with_structured_output(_GroundingReview)
        feedback = ""
        for attempt in range(2):
            retry_messages = messages + [HumanMessage(content=feedback)] if feedback else messages
            draft: _QuestionDraft = await llm.ainvoke(retry_messages)
            if not 1 <= draft.source_number <= len(passages):
                feedback = f"Choose a source_number between 1 and {len(passages)}."
                error = "Generated question did not select a valid source; please try again"
            else:
                source, source_quote = passages[draft.source_number - 1]
                review: _GroundingReview = await reviewer.ainvoke([
                    SystemMessage(content=GROUNDING_PROMPT),
                    HumanMessage(content=json.dumps({
                        "topic": topic,
                        "source": source_quote,
                        "question": draft.model_dump(),
                    }, ensure_ascii=False)),
                ])
                if review.supported:
                    break
                feedback = (
                    "The previous question did not pass source verification. "
                    "Write a new question supported by a single passage. "
                    + json.dumps({"previous_question": draft.model_dump(), "review_reason": review.reason}, ensure_ascii=False)
                )
                error = "Generated question could not be verified against the uploaded material"
            if attempt == 0:
                logger.warning("Question did not pass source validation; retrying")
        else:
            raise HTTPException(status_code=502, detail=error)

        return GeneratedQuestion(
            **draft.model_dump(exclude={"source_number"}),
            _id=str(uuid.uuid4()),
            course_id=course_id,
            topic=topic,
            difficulty=difficulty,
            source_resource_id=source.doc_id,
            source_chunk_id=source.chunk_id,
            source_quote=source_quote,
            source_filename=source.source,
            source_page=source.page,
            generated_at=datetime.now(timezone.utc),
        )
