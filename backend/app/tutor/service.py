"""Grounded tutor answers.

Retrieves the topic and course-wide passages most relevant to a question, asks
the LLM to answer only from them, and returns the answer with the passages it
cites. When no material exists or the material does not support an answer, it
says so plainly instead of guessing.
"""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.adaptive_quiz.policy import mastery_level
from app.adaptive_quiz.services.bkt_service import COLLECTION as MASTERY_COLLECTION
from app.adaptive_quiz.services.material_service import Passage, retrieve_chunks, to_passages
from app.llm.client import get_chat_model
from app.mongodb import db
from app.tutor.prompts import HUMAN_PROMPT, LEVEL_HINTS, SYSTEM_PROMPT

NO_MATERIAL = "There's no uploaded course material for this topic yet, so I can't answer from it. Please ask your faculty."
NOT_SUPPORTED = "The course material doesn't cover this clearly enough for me to answer. Please ask your faculty."
MAX_HISTORY_TURNS = 6


class _TutorDraft(BaseModel):
    """Shape the LLM must return."""

    supported: bool = Field(description="Whether the passages support an answer")
    answer: str = Field(description="The answer, or what the material does not cover")
    source_numbers: list[int] = Field(default_factory=list, description="Numbers of the passages used")


async def answer_question(
    course: dict[str, Any], topic: str, student_id: str, question: str, history: Sequence[dict[str, str]] = ()
) -> dict[str, Any]:
    """Answer a student's question from course material, with cited sources."""
    passages = to_passages(await retrieve_chunks(course["_id"], topic, question))
    if not passages:
        return _reply(NO_MATERIAL, supported=False)

    level = await _student_level(student_id, topic)
    llm = get_chat_model().with_structured_output(_TutorDraft)
    draft: _TutorDraft = await llm.ainvoke(_messages(course, topic, passages, question, history, level))

    cited = [passages[n - 1] for n in dict.fromkeys(draft.source_numbers) if 1 <= n <= len(passages)]
    if not draft.supported or not cited:
        return _reply(draft.answer if not draft.supported and draft.answer.strip() else NOT_SUPPORTED, supported=False)
    return _reply(draft.answer, supported=True, passages=cited)


def _messages(
    course: dict[str, Any],
    topic: str,
    passages: list[Passage],
    question: str,
    history: Sequence[dict[str, str]],
    level: str | None,
) -> list[SystemMessage | HumanMessage]:
    """Build the system and human messages for one tutor answer."""
    material = json.dumps([{"source_number": i, "text": p.text} for i, p in enumerate(passages, 1)], ensure_ascii=False)
    turns = "\n".join(f"{turn['role']}: {turn['content']}" for turn in history[-MAX_HISTORY_TURNS:]) or "none"
    return [
        SystemMessage(content=SYSTEM_PROMPT.format(level=LEVEL_HINTS.get(level, LEVEL_HINTS[None]))),
        HumanMessage(content=HUMAN_PROMPT.format(
            course_code=course["code"], course_name=course["name"], topic=topic,
            material=material, history=turns, question=question,
        )),
    ]


async def _student_level(student_id: str, topic: str) -> str | None:
    """Return the student's mastery level for the topic, if they have answered any questions."""
    doc = await db[MASTERY_COLLECTION].find_one({"student_id": student_id, "topic_id": topic})
    return mastery_level(doc["p_known"]) if doc and doc.get("answers_count") else None


def _reply(answer: str, supported: bool, passages: Sequence[Passage] = ()) -> dict[str, Any]:
    """Shape the API reply, listing each cited page once."""
    sources: dict[tuple[str, int], dict[str, Any]] = {}
    for passage in passages:
        key = (passage.chunk.source, passage.chunk.page)
        sources.setdefault(key, {"filename": key[0], "page": key[1], "quote": passage.text})
    return {"answer": answer, "supported": supported, "sources": list(sources.values())}
