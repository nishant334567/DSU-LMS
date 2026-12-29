"""End-to-end quiz tests through the FastAPI app: quizzes use approved questions only."""

from app.adaptive_quiz.services import question_bank as bank
from app.mongodb import db
from tests.conftest import COURSE_ID, STUDENT_ID, TOPIC, add_approved, answer, make_question


async def _start(client, maximum_questions: int = 5):
    """Ask for a new quiz on the test topic."""
    return await client.post("/api/v1/quiz/sessions", json={
        "student_id": STUDENT_ID, "course_id": COURSE_ID, "topic": TOPIC, "maximum_questions": maximum_questions,
    })


async def test_full_quiz_serves_distinct_approved_questions_from_all_documents(client):
    await add_approved(*[make_question(d, f"{d}-{i}", document_id=f"doc-{i}")
                         for d in ("easy", "medium", "hard") for i in range(2)])
    await bank.add_questions([make_question("easy", "unreviewed")])

    session = (await _start(client)).json()
    served = [session["question"]["question_id"]]
    for correct in (True, True, True, False, True):
        result = await answer(client, session["session_id"], served[-1], correct)
        if result["next_question"]:
            served.append(result["next_question"]["question_id"])

    assert result["status"] == "completed"
    assert len(set(served)) == 5 and "q-unreviewed" not in served
    assert {q["source_resource_id"] async for q in db.question_bank.find({"_id": {"$in": served}})} == {"doc-0", "doc-1"}
    seen = await db.student_seen_questions.distinct("question_id", {"student_id": STUDENT_ID})
    assert sorted(seen) == sorted(served)


async def test_quiz_needs_an_approved_question(client):
    await bank.add_questions([make_question("easy", "waiting")])

    response = await _start(client)

    assert response.status_code == 409 and "approved" in response.json()["detail"]


async def test_quiz_is_shortened_to_the_approved_questions(client):
    await add_approved(make_question("easy", "a"), make_question("hard", "b"))

    session = (await _start(client)).json()
    assert session["maximum_questions"] == 2
    first = await answer(client, session["session_id"], session["question"]["question_id"], correct=True)
    last = await answer(client, session["session_id"], first["next_question"]["question_id"], correct=True)

    assert last["status"] == "completed"


async def test_quiz_finishes_early_when_questions_are_removed_midway(client):
    await add_approved(make_question("easy", "a"), make_question("easy", "b"))
    session = (await _start(client)).json()
    question_id = session["question"]["question_id"]
    await db.question_bank.update_many({"_id": {"$ne": question_id}}, {"$set": {"review_status": "rejected"}})

    result = await answer(client, session["session_id"], question_id, correct=True)

    assert result["status"] == "completed" and result["is_correct"] is True
    assert (await db.quiz_results.find_one({}))["total_questions"] == 1
