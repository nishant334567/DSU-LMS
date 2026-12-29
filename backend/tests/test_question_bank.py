"""Tests for the question bank: storage, unseen serving and topping up."""

from app.adaptive_quiz.services import question_bank as bank
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC, add_approved, make_question


async def _serve(student: str, difficulty: str):
    return await bank.serve_unseen(student, COURSE_ID, TOPIC, difficulty, "s1")


async def test_serves_each_question_once_per_student():
    await bank.ensure_indexes()
    await add_approved(make_question("easy", "a"), make_question("easy", "b"))

    served = {(await _serve("stu-1", "easy")).id, (await _serve("stu-1", "easy")).id}

    assert served == {"q-a", "q-b"}
    assert await _serve("stu-1", "easy") is None
    assert (await _serve("stu-2", "easy")).id == "q-a"  # another student still gets it


async def test_serves_only_approved_questions_from_all_of_the_topics_documents():
    await bank.add_questions([make_question("hard", "pending"), make_question("hard", "rejected")])
    await db.question_bank.update_one({"_id": "q-rejected"}, {"$set": {"review_status": "rejected"}})
    assert await _serve("stu-1", "hard") is None

    await db.question_bank.delete_many({})
    await add_approved(make_question("hard", "a", document_id="doc-1"), make_question("hard", "b", document_id="doc-2"),
                       make_question("hard", "c", topic="Other topic"))
    assert await bank.count_unseen("stu-1", COURSE_ID, TOPIC) == 2
    assert {(await _serve("stu-1", "hard")).id, (await _serve("stu-1", "hard")).id} == {"q-a", "q-b"}
    assert await bank.count_unseen("stu-1", COURSE_ID, TOPIC) == 0


async def test_old_unreviewed_questions_become_pending():
    await bank.add_questions([make_question("easy", "old")])
    await db.question_bank.update_one({}, {"$set": {"review_status": "unreviewed", "origin": "live", "session_id": "s1"}})

    await bank.ensure_indexes()

    [question] = await bank.document_questions("doc-1")
    assert question.review_status == "pending"


async def test_top_up_requests_only_missing_questions(course, fake_llm):
    await bank.add_questions([make_question("easy", f"e{i}") for i in range(4)])

    added = await bank.top_up(COURSE_ID, TOPIC)

    assert added == 8
    assert fake_llm.calls[0]["counts"] == {"easy": 0, "medium": 4, "hard": 4}
    assert set(fake_llm.calls[0]["covered"]) == {"e0", "e1", "e2", "e3"}
    assert await bank.counts_by_difficulty(COURSE_ID, TOPIC) == {"easy": 4, "medium": 4, "hard": 4}
    assert await bank.top_up(COURSE_ID, TOPIC) == 0
