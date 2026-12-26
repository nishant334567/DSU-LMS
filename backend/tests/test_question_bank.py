"""Tests for the question bank: storage, unseen serving and topping up."""

from app.adaptive_quiz.services import question_bank as bank
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC, make_question


async def _serve(student: str, difficulty: str):
    return await bank.serve_unseen(student, COURSE_ID, TOPIC, difficulty, "s1")


async def test_serves_each_question_once_per_student():
    await bank.ensure_indexes()
    await bank.add_questions([make_question("easy", "a"), make_question("easy", "b")], "ingestion")

    served = {(await _serve("stu-1", "easy")).id, (await _serve("stu-1", "easy")).id}

    assert served == {"q-a", "q-b"}
    assert await _serve("stu-1", "easy") is None
    assert (await _serve("stu-2", "easy")).id == "q-a"  # another student still gets it


async def test_prefers_approved_and_skips_rejected():
    await bank.ensure_indexes()
    await bank.add_questions([make_question("hard", c) for c in ("old", "approved", "rejected")], "ingestion")
    await db.question_bank.update_one({"_id": "q-approved"}, {"$set": {"review_status": "approved"}})
    await db.question_bank.update_one({"_id": "q-rejected"}, {"$set": {"review_status": "rejected"}})

    assert (await _serve("stu-1", "hard")).id == "q-approved"
    assert (await _serve("stu-1", "hard")).id == "q-old"
    assert await _serve("stu-1", "hard") is None


async def test_serve_by_id_refuses_a_seen_question():
    await bank.ensure_indexes()
    [question] = await bank.add_questions([make_question("medium", "m")], "live", "s1")

    assert (await bank.serve_by_id("stu-1", question.id, "s1")).id == question.id
    assert await bank.serve_by_id("stu-1", question.id, "s1") is None


async def test_top_up_requests_only_missing_questions(course, fake_llm):
    await bank.add_questions([make_question("easy", f"e{i}") for i in range(4)], "ingestion")

    added = await bank.top_up(COURSE_ID, TOPIC)

    assert added == 8
    assert fake_llm.calls[0]["counts"] == {"easy": 0, "medium": 4, "hard": 4}
    assert set(fake_llm.calls[0]["covered"]) == {"e0", "e1", "e2", "e3"}
    assert await bank.counts_by_difficulty(COURSE_ID, TOPIC) == {"easy": 4, "medium": 4, "hard": 4}
    assert await bank.top_up(COURSE_ID, TOPIC) == 0
