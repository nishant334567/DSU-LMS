"""Tests for the grounded question generator and the cached material retrieval."""

import pytest

from app.adaptive_quiz.services import material_service, question_service
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from tests.conftest import COURSE_ID, TOPIC, FakeStructuredLLM, fake_rag_chunks


def _draft(difficulty: str, source_number: int = 1) -> dict:
    return {"subtopic": f"{difficulty}-concept", "difficulty": difficulty, "question_text": "Q?",
            "options": ["a", "b", "c", "d"], "correct_option": 1, "explanation": "Because.",
            "source_number": source_number}


@pytest.fixture
def rag_calls(monkeypatch):
    """Serve one chunk per topic id from a fake RAG service and count requests."""
    calls = []
    material_service.invalidate_course(COURSE_ID)
    monkeypatch.setattr(material_service, "rag_request", fake_rag_chunks(calls))
    return calls


async def test_keeps_only_requested_and_grounded_questions(course, rag_calls, monkeypatch):
    llm = FakeStructuredLLM(questions=[_draft("medium"), _draft("medium"), _draft("hard"), _draft("medium", 99)])
    monkeypatch.setattr(question_service, "get_chat_model", lambda: llm)

    questions = await QuestionGenerationService().generate(COURSE_ID, TOPIC, {"medium": 1}, ["already-asked"])

    assert [q.difficulty for q in questions] == ["medium"]
    assert questions[0].source_filename == "notes.pdf" and len(questions[0].source_quote) == 500
    assert "- 1 medium" in llm.prompts[0][1] and "- already-asked" in llm.prompts[0][1]


async def test_material_is_retrieved_once_per_topic(course, rag_calls, monkeypatch):
    monkeypatch.setattr(question_service, "get_chat_model", lambda: FakeStructuredLLM(questions=[_draft("easy")]))

    for _ in range(3):
        await QuestionGenerationService().generate(COURSE_ID, TOPIC, {"easy": 1})

    assert len(rag_calls) == 2  # topic + course-wide, fetched once
    material_service.invalidate_course(COURSE_ID)
    await QuestionGenerationService().generate(COURSE_ID, TOPIC, {"easy": 1})
    assert len(rag_calls) == 4
