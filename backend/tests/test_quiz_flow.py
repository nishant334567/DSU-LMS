"""End-to-end quiz tests through the FastAPI app, with a fake LLM.

Covers dry run B: Q1 comes from the ingestion bank, later questions come from
background prefetch, a student never sees a question twice, and unused live
questions stay in the bank.
"""

import httpx
import pytest

from app.adaptive_quiz.services import question_bank as bank
from app.api.auth import create_app_token
from app.main import app
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC, make_question

STUDENT_ID = "STU-1"


@pytest.fixture
async def client(course):
    """Run the app with its lifespan and a signed-in student."""
    await db.students.insert_one({"_id": STUDENT_ID, "department": "cse"})
    token = create_app_token({"purpose": "session", "role": "student", "user_id": STUDENT_ID}, 3600)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test",
                                     headers={"Authorization": f"Bearer {token}"}) as http:
            yield http


async def _correct_option(question_id: str) -> int:
    return (await db.question_bank.find_one({"_id": question_id}))["correct_option"]


async def _answer(client, session_id: str, question_id: str, correct: bool) -> dict:
    option = await _correct_option(question_id)
    response = await client.post(f"/api/v1/quiz/sessions/{session_id}/answers", json={
        "student_id": STUDENT_ID, "question_id": question_id,
        "selected_option": option if correct else (option + 1) % 4,
    })
    assert response.status_code == 200, response.text
    return response.json()


async def test_full_quiz_uses_bank_then_prefetch(client, fake_llm):
    await bank.add_questions([make_question(d, f"bank-{d}-{i}") for d in ("easy", "medium", "hard") for i in range(4)],
                             "ingestion")

    start = await client.post("/api/v1/quiz/sessions", json={
        "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": TOPIC, "maximum_questions": 5,
    })
    assert start.status_code == 201, start.text
    session_id, question = start.json()["session_id"], start.json()["question"]
    assert question["question_id"].startswith("q-bank-easy")  # Q1 served instantly from the bank

    served = [question["question_id"]]
    for number, correct in enumerate([True, True, True, False, True], start=1):
        result = await _answer(client, session_id, served[-1], correct)
        if number < 5:
            served.append(result["next_question"]["question_id"])
    assert result["status"] == "completed"

    assert len(set(served)) == 5
    assert all("live" in qid for qid in served[1:])  # Q2 to Q5 came from prefetch
    assert all(len(call["counts"]) == 1 for call in fake_llm.calls)  # one question per generation
    assert len(fake_llm.calls) <= 7  # at most two per prefetched question, minus shared slots
    live_in_bank = await db.question_bank.count_documents({"origin": "live", "session_id": session_id})
    assert live_in_bank == len(fake_llm.calls)  # unused live questions were kept
    seen = await db.student_seen_questions.distinct("question_id", {"student_id": STUDENT_ID})
    assert sorted(seen) == sorted(served)


async def test_falls_back_to_bank_when_llm_fails(client, fake_llm):
    fake_llm.fail = True
    await bank.add_questions([make_question("easy", "only-easy"), make_question("medium", "only-medium")],
                             "ingestion")

    start = await client.post("/api/v1/quiz/sessions", json={
        "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": TOPIC, "maximum_questions": 2,
    })
    session_id, first = start.json()["session_id"], start.json()["question"]["question_id"]
    result = await _answer(client, session_id, first, correct=True)

    assert result["next_question"]["question_id"] == "q-only-medium"


async def test_empty_bank_generates_first_question_live(client, fake_llm):
    start = await client.post("/api/v1/quiz/sessions", json={
        "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": TOPIC, "maximum_questions": 3,
    })

    assert start.status_code == 201, start.text
    assert start.json()["question"]["question_id"].startswith("q-live-easy")
