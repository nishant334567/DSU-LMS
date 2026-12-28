"""Grounded tutor answers.

Searches all material in the student's courses for the passages most relevant
to a question, asks the LLM to answer only from them, and returns the answer
with the passages it cites. When no material exists, or the material does not
support an answer, it returns a fixed reply saying so instead of guessing.
"""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.adaptive_quiz.services.material_service import Passage, search_courses, to_passages
from app.llm.client import get_chat_model
from app.tutor.prompts import HUMAN_PROMPT, SYSTEM_PROMPT

NO_MATERIAL = "I couldn't find anything about this in your uploaded course material. Please ask your faculty."
NOT_SUPPORTED = "The course material doesn't cover this clearly enough for me to answer. Please ask your faculty."
MAX_HISTORY_TURNS = 6
MAX_QUERY_CHARS = 4000  # limit of the RAG service


class _TutorDraft(BaseModel):
    """Shape the LLM must return."""

    supported: bool = Field(description="Whether the passages support an answer")
    answer: str = Field(description="The answer, or empty if not supported")
    source_numbers: list[int] = Field(default_factory=list, description="Numbers of the passages used")


async def answer_question(
    courses: Sequence[dict[str, Any]], question: str, history: Sequence[dict[str, str]] = ()
) -> dict[str, Any]:
    """Answer a student's question from the material of their courses, with cited sources."""
    course_names = {course["_id"]: course["name"] for course in courses}
    passages = to_passages(await search_courses(list(course_names), _search_query(question, history)))
    if not passages:
        return _reply(NO_MATERIAL, supported=False)

    llm = get_chat_model().with_structured_output(_TutorDraft)
    draft: _TutorDraft = await llm.ainvoke(_messages(course_names, passages, question, history))

    cited = [passages[n - 1] for n in dict.fromkeys(draft.source_numbers) if 1 <= n <= len(passages)]
    if not draft.supported or not cited or not draft.answer.strip():
        return _reply(NOT_SUPPORTED, supported=False)
    return _reply(draft.answer, supported=True, passages=cited)


def _search_query(question: str, history: Sequence[dict[str, str]]) -> str:
    """Add the student's previous question, so a follow-up like "give an example" finds its subject."""
    previous = next((turn["content"] for turn in reversed(history) if turn["role"] == "student"), "")
    return f"{question}\n{previous}".strip()[:MAX_QUERY_CHARS]


def _messages(
    course_names: dict[str, str], passages: list[Passage], question: str, history: Sequence[dict[str, str]]
) -> list[SystemMessage | HumanMessage]:
    """Build the system and human messages for one tutor answer."""
    material = json.dumps([
        {"source_number": i, "course": course_names[p.chunk.course_id], "text": p.text}
        for i, p in enumerate(passages, 1)
    ], ensure_ascii=False)
    turns = "\n".join(f"{turn['role']}: {turn['content']}" for turn in history[-MAX_HISTORY_TURNS:]) or "none"
    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=HUMAN_PROMPT.format(material=material, history=turns, question=question)),
    ]


def _reply(answer: str, supported: bool, passages: Sequence[Passage] = ()) -> dict[str, Any]:
    """Shape the API reply, listing each cited page once."""
    sources: dict[tuple[str, int], dict[str, Any]] = {}
    for passage in passages:
        key = (passage.chunk.source, passage.chunk.page)
        sources.setdefault(key, {"filename": key[0], "page": key[1], "quote": passage.text})
    return {"answer": answer, "supported": supported, "sources": list(sources.values())}
