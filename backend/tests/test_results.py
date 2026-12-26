"""Tests for saved quiz results and the student progress endpoint."""

from app.adaptive_quiz.policy import mastery_level
from app.adaptive_quiz.services import question_bank as bank
from app.adaptive_quiz.services.result_service import save_result
from app.mongodb import db
from tests.conftest import COURSE_ID, STUDENT_ID, TOPIC, answer, make_question


def test_mastery_levels_follow_difficulty_bands():
    assert [mastery_level(p) for p in (0.2, 0.5, 0.9)] == ["beginning", "developing", "proficient"]


async def test_save_result_is_idempotent():
    state = {"session_id": "s1", "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic_id": TOPIC,
             "correct_answer_count": 3, "question_count": 5, "initial_mastery": 0.2, "mastery_probability": 0.7}
    await save_result(state)
    await save_result({**state, "correct_answer_count": 5})

    docs = await db.quiz_results.find({}).to_list(None)
    assert len(docs) == 1 and docs[0]["correct_answers"] == 3


async def test_completed_quiz_shows_in_progress(client, fake_llm):
    await bank.add_questions([make_question(d, f"b-{d}-{i}") for d in ("easy", "medium", "hard") for i in range(3)],
                             "ingestion")
    empty = (await client.get(f"/api/v1/students/{STUDENT_ID}/quiz-progress")).json()
    assert empty == [{"course_id": COURSE_ID, "course_name": "Intro AI", "topic": TOPIC, "mastery": None,
                      "level": None, "answers_count": 0, "attempts": 0, "latest_result": None}]

    start = (await client.post("/api/v1/quiz/sessions", json={
        "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": TOPIC, "maximum_questions": 2,
    })).json()
    first = await answer(client, start["session_id"], start["question"]["question_id"], correct=True)
    last = await answer(client, start["session_id"], first["next_question"]["question_id"], correct=True)
    assert last["status"] == "completed" and last["initial_mastery"] == 0.2 and last["final_mastery"] > 0.8

    [row] = (await client.get(f"/api/v1/students/{STUDENT_ID}/quiz-progress")).json()
    assert row["attempts"] == 1 and row["answers_count"] == 2
    assert row["latest_result"]["correct_answers"] == 2 and row["latest_result"]["total_questions"] == 2
    assert row["latest_result"]["initial_mastery"] == 0.2
    assert row["mastery"] == row["latest_result"]["final_mastery"] > 0.8
    assert row["level"] == "proficient"


async def test_progress_needs_the_students_own_session(client):
    response = await client.get("/api/v1/students/SOMEONE-ELSE/quiz-progress")
    assert response.status_code == 403
