"""Tests for the grounded AI tutor endpoint."""

import pytest

from app.adaptive_quiz.services import material_service
from app.mongodb import db
from app.tutor import service as tutor
from tests.conftest import COURSE_ID, STUDENT_ID, TOPIC, FakeStructuredLLM, fake_rag_chunks

URL = "/api/v1/tutor/ask"


def _ask(question: str = "What is few-shot prompting?", topic: str = TOPIC) -> dict:
    return {"student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": topic, "question": question}


@pytest.fixture
def rag(monkeypatch):
    """A fake RAG service with two chunks per topic; returns the list of requests."""
    calls = []
    monkeypatch.setattr(material_service, "rag_request", fake_rag_chunks(calls, chunks_per_topic=2, text="Few-shot."))
    return calls


def _llm(monkeypatch, **reply) -> FakeStructuredLLM:
    llm = FakeStructuredLLM(**reply)
    monkeypatch.setattr(tutor, "get_chat_model", lambda: llm)
    return llm


async def test_answers_with_cited_sources_at_the_students_level(client, rag, monkeypatch):
    await db.student_topic_mastery.insert_one({"student_id": STUDENT_ID, "topic_id": TOPIC, "p_known": 0.9, "answers_count": 4})
    llm = _llm(monkeypatch, supported=True, answer="It uses a few examples.", source_numbers=[1, 1, 3, 42])

    body = (await client.post(URL, json=_ask())).json()

    assert body["supported"] is True and body["answer"] == "It uses a few examples."
    assert [(s["filename"], s["page"]) for s in body["sources"]] == [("notes.pdf", 1)]  # 1 and 3 are both page 1
    assert rag[0]["query"] == "What is few-shot prompting?"
    assert "proficient" in llm.prompts[0][0]


async def test_says_so_when_material_does_not_support_an_answer(client, rag, monkeypatch):
    _llm(monkeypatch, supported=False, answer="The notes don't cover RLHF.", source_numbers=[])

    body = (await client.post(URL, json=_ask("What is RLHF?"))).json()

    assert body == {"answer": "The notes don't cover RLHF.", "supported": False, "sources": []}


async def test_uncited_answer_is_not_presented_as_supported(client, rag, monkeypatch):
    _llm(monkeypatch, supported=True, answer="Made up.", source_numbers=[99])

    body = (await client.post(URL, json=_ask())).json()

    assert body["supported"] is False and body["answer"] == tutor.NOT_SUPPORTED


async def test_no_material_skips_the_llm(client, monkeypatch):
    calls = []
    monkeypatch.setattr(material_service, "rag_request", fake_rag_chunks(calls, chunks_per_topic=0))
    llm = _llm(monkeypatch, supported=True, answer="x", source_numbers=[1])

    body = (await client.post(URL, json=_ask())).json()

    assert body["answer"] == tutor.NO_MATERIAL and llm.prompts == []


async def test_checks_access_before_retrieval(client, rag):
    await db.courses.update_one({"_id": COURSE_ID}, {"$set": {"department": "ece"}})
    assert (await client.post(URL, json=_ask())).status_code == 403
    await db.courses.update_one({"_id": COURSE_ID}, {"$set": {"department": "cse"}})
    assert (await client.post(URL, json=_ask(topic="Not a topic"))).status_code == 422
    assert rag == []
