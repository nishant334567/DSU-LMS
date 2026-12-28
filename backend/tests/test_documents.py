"""Tests that a completed ingestion fills the question bank exactly once."""

import pytest

from app.adaptive_quiz.services.question_service import NoMaterialError
from app.api import documents
from app.mongodb import db
from tests.conftest import COURSE_ID, FACULTY_ID, TOPIC, app_client


@pytest.fixture
async def faculty_client(course, monkeypatch):
    """Run the app as the course's faculty, with the RAG service reporting completion."""
    async def fake_rag(method, path, **kwargs):
        return {"document_id": "doc-1", "status": "COMPLETED", "chunk_count": 3}

    monkeypatch.setattr(documents, "rag_request", fake_rag)
    await db.course_documents.insert_one({"_id": "doc-1", "course_id": COURSE_ID, "topic_id": TOPIC, "status": "processing"})
    async with app_client("faculty", FACULTY_ID) as http:
        yield http


async def test_completion_fills_bank_once(faculty_client, fake_llm):
    url = f"/api/v1/courses/{COURSE_ID}/documents/doc-1/status"
    assert (await faculty_client.get(url)).status_code == 200
    assert (await faculty_client.get(url)).status_code == 200

    assert [call["document"]["_id"] for call in fake_llm.calls] == ["doc-1"]
    doc = await db.course_documents.find_one({"_id": "doc-1"})
    assert doc["question_bank"] == {"status": "ready", "added": 12, "skipped_topics": [], "failed_topics": []}
    counts = (await faculty_client.get(f"/api/v1/courses/{COURSE_ID}/question-bank")).json()
    assert counts == {TOPIC: {"easy": 4, "medium": 4, "hard": 4}}


async def test_fill_skips_topics_the_document_does_not_cover(course, monkeypatch):
    async def top_up(course_id, topic, document):
        """Cover one topic, lack material for another and fail on a third."""
        if topic != TOPIC:
            raise NoMaterialError if topic == "Uncovered" else RuntimeError("LLM unavailable")
        return 12

    monkeypatch.setattr(documents, "top_up", top_up)
    await db.course_documents.insert_one({"_id": "doc-1"})

    await documents.fill_question_bank(COURSE_ID, [TOPIC, "Uncovered", "Broken"], {"_id": "doc-1"})

    assert (await db.course_documents.find_one({"_id": "doc-1"}))["question_bank"] == {
        "status": "failed", "added": 12, "skipped_topics": ["Uncovered"], "failed_topics": ["Broken"],
    }
