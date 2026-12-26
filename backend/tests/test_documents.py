"""Tests that a completed ingestion fills the question bank exactly once."""

import httpx
import pytest

from app.api import documents
from app.api.auth import create_app_token
from app.main import app
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC


@pytest.fixture
async def faculty_client(course, monkeypatch):
    """Run the app as the course's faculty, with the RAG service reporting completion."""
    async def fake_rag(method, path, **kwargs):
        return {"document_id": "doc-1", "status": "completed", "chunk_count": 3}

    monkeypatch.setattr(documents, "rag_request", fake_rag)
    await db.course_documents.insert_one({"_id": "doc-1", "course_id": COURSE_ID, "topic_id": TOPIC, "status": "processing"})
    token = create_app_token({"purpose": "session", "role": "faculty", "user_id": "FAC-1"}, 3600)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                     headers={"Authorization": f"Bearer {token}"}) as http:
            yield http


async def test_completion_fills_bank_once(faculty_client, fake_llm):
    url = f"/api/v1/courses/{COURSE_ID}/documents/doc-1/status"
    assert (await faculty_client.get(url)).status_code == 200
    assert (await faculty_client.get(url)).status_code == 200

    assert len(fake_llm.calls) == 1
    doc = await db.course_documents.find_one({"_id": "doc-1"})
    assert doc["question_bank"] == {"status": "ready", "added": 12, "failed_topics": []}
    counts = (await faculty_client.get(f"/api/v1/courses/{COURSE_ID}/question-bank")).json()
    assert counts == {TOPIC: {"easy": 4, "medium": 4, "hard": 4}}
