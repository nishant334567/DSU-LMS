"""Tests for filling the question bank from a document, and for deleting and replacing documents."""

import pytest

from app.adaptive_quiz.services import question_bank as bank
from app.adaptive_quiz.services.question_service import NoMaterialError
from app.api import documents
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC, add_document, make_question


PDF = {"file": ("new.pdf", b"%PDF-1.7 test", "application/pdf")}
URL = f"/api/v1/courses/{COURSE_ID}/documents"


@pytest.fixture
async def rag(monkeypatch):
    """One uploaded document and a fake RAG service that accepts "doc-2" and reports completion; returns its calls."""
    calls = []

    async def fake_rag(method, path, **kwargs):
        calls.append((method, path, kwargs))
        if method == "POST":
            return {"document_id": "doc-2", "status": "PENDING"}
        return {"document_id": "doc-1", "status": "COMPLETED", "chunk_count": 3}

    monkeypatch.setattr(documents, "rag_request", fake_rag)
    await add_document(document_id="doc-1")
    return calls


async def test_completion_fills_bank_once(faculty_client, rag, fake_llm):
    url = f"{URL}/doc-1/status"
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


async def test_deleting_a_document_removes_only_its_questions(faculty_client, rag):
    await add_document(document_id="doc-2")
    await bank.add_questions([make_question("easy", "a"), make_question("easy", "b", document_id="doc-2")])

    assert (await faculty_client.delete(f"{URL}/doc-1")).status_code == 200

    assert await db.course_documents.distinct("_id") == ["doc-2"]
    assert await db.question_bank.distinct("_id") == ["q-b"]
    assert (await faculty_client.delete(f"{URL}/doc-1")).status_code == 404


async def test_replacing_a_document_keeps_its_coverage_and_drops_its_questions(faculty_client, rag):
    await bank.add_questions([make_question("easy", "a")])

    response = await faculty_client.post(f"{URL}/doc-1/replace", files=PDF)

    assert response.status_code == 202, response.text
    [doc] = await db.course_documents.find({}).to_list(None)
    assert (doc["_id"], doc["topic_id"], doc["scope"], doc["filename"]) == ("doc-2", TOPIC, "topic", "new.pdf")
    assert await db.question_bank.count_documents({}) == 0


async def test_rejected_replacement_keeps_the_old_document(faculty_client, rag):
    await bank.add_questions([make_question("easy", "a")])

    response = await faculty_client.post(f"{URL}/doc-1/replace", files={"file": ("x.pdf", b"not a pdf")})

    assert response.status_code == 400 and rag == []
    assert await db.course_documents.distinct("_id") == ["doc-1"]
    assert await db.question_bank.count_documents({}) == 1


async def test_questions_generated_after_deletion_are_discarded(course, fake_llm):
    await documents.fill_question_bank(COURSE_ID, [TOPIC], {"_id": "doc-1"})  # doc-1 no longer exists

    assert len(fake_llm.calls) == 1
    assert await db.question_bank.count_documents({}) == 0
