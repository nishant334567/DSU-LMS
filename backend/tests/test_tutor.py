"""Tests for the grounded AI tutor endpoint."""

import pytest

from app.adaptive_quiz.services import material_service
from app.mongodb import db
from app.tutor import service as tutor
from tests.conftest import COURSE_ID, STUDENT_ID, FakeStructuredLLM, fake_rag_chunks

URL = "/api/v1/tutor/ask"


def _ask(question: str = "What is few-shot prompting?", history: list | None = None) -> dict:
    """Build a tutor request body."""
    return {"student_id": STUDENT_ID, "question": question, "history": history or []}


async def _upload(course_id: str, topic_id: str) -> None:
    """Record material uploaded to a course under a topic."""
    await db.course_documents.insert_one({"_id": f"{course_id}-{topic_id}", "course_id": course_id, "topic_id": topic_id})


@pytest.fixture
async def rag(client, monkeypatch):
    """One upload and a fake RAG service with two chunks per scope; returns the list of requests."""
    calls = []
    await _upload(COURSE_ID, "Prompting")
    monkeypatch.setattr(material_service, "rag_request", fake_rag_chunks(calls, chunks_per_topic=2, text="Few-shot."))
    return calls


def _llm(monkeypatch, **reply) -> FakeStructuredLLM:
    llm = FakeStructuredLLM(**reply)
    monkeypatch.setattr(tutor, "get_chat_model", lambda: llm)
    return llm


async def test_answers_with_cited_sources(client, rag, monkeypatch):
    _llm(monkeypatch, supported=True, answer="It uses a few examples.", source_numbers=[1, 1, 42])

    body = (await client.post(URL, json=_ask())).json()

    assert body["supported"] is True and body["answer"] == "It uses a few examples."
    assert [(s["filename"], s["page"]) for s in body["sources"]] == [("notes.pdf", 1)]
    assert rag[0]["query"] == "What is few-shot prompting?"


async def test_says_so_when_material_does_not_support_an_answer(client, rag, monkeypatch):
    _llm(monkeypatch, supported=False, answer="From general knowledge, RLHF is...", source_numbers=[])

    body = (await client.post(URL, json=_ask("What is RLHF?"))).json()

    assert body == {"answer": tutor.NOT_SUPPORTED, "supported": False, "sources": []}


async def test_uncited_answer_is_not_presented_as_supported(client, rag, monkeypatch):
    _llm(monkeypatch, supported=True, answer="Made up.", source_numbers=[99])

    body = (await client.post(URL, json=_ask())).json()

    assert body["supported"] is False and body["answer"] == tutor.NOT_SUPPORTED


async def test_no_material_skips_the_llm(client, monkeypatch):
    llm = _llm(monkeypatch, supported=True, answer="x", source_numbers=[1])

    body = (await client.post(URL, json=_ask())).json()

    assert body["answer"] == tutor.NO_MATERIAL and llm.prompts == []


async def test_searches_all_material_of_accessible_courses_only(client, rag, monkeypatch):
    course = await db.courses.find_one({"_id": COURSE_ID})
    await db.courses.insert_many([
        {**course, "_id": "CRS-SAME-DEPT", "department": "CSE"},
        {**course, "_id": "CRS-OTHER-DEPT", "department": "ece"},
    ])
    await _upload("CRS-SAME-DEPT", "__course_wide__")
    await _upload("CRS-OTHER-DEPT", "__course_wide__")
    _llm(monkeypatch, supported=True, answer="x", source_numbers=[1])

    assert (await client.post(URL, json=_ask())).status_code == 200

    assert {(call["course_id"], call["topic_id"]) for call in rag} == {
        (COURSE_ID, "Prompting"), ("CRS-SAME-DEPT", "__course_wide__"),
    }


async def test_follow_up_searches_with_the_previous_question(client, rag, monkeypatch):
    _llm(monkeypatch, supported=True, answer="x", source_numbers=[1])
    history = [{"role": "student", "content": "What is an LSTM?"}, {"role": "tutor", "content": "A network."}]

    await client.post(URL, json=_ask("Give an example", history))

    assert rag[0]["query"] == "Give an example\nWhat is an LSTM?"


async def test_needs_the_students_own_session(client, rag):
    response = await client.post(URL, json={**_ask(), "student_id": "STU-OTHER"})

    assert response.status_code in (401, 403) and rag == []
