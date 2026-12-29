"""Question bank: storage, faculty review and per-student serving.

Every question generated from a document is stored here with its document and
chunk IDs and starts as pending. Quizzes serve only approved questions, pulled
per topic across all documents. Serving a question records it as seen for that
student under a unique index, so no student gets the same question twice.
"""

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.adaptive_quiz.policy import DIFFICULTIES
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.mongodb import db
from app.schemas.practice import BankQuestion, Difficulty, GeneratedQuestion, ReviewStatus

TARGET_PER_DIFFICULTY = 4
_bank = db.question_bank
_seen = db.student_seen_questions
_usable = {"review_status": {"$ne": "rejected"}}


async def ensure_indexes() -> None:
    """Create the bank and seen indexes, and rename the old "unreviewed" status to "pending"."""
    await _bank.update_many({"review_status": "unreviewed"}, {"$set": {"review_status": "pending"}})
    await _bank.create_index([("source_resource_id", 1), ("review_status", 1)])
    await _bank.create_index([("course_id", 1), ("topic", 1), ("difficulty", 1), ("review_status", 1)])
    await _seen.create_index([("student_id", 1), ("question_id", 1)], unique=True)
    await _seen.create_index([("student_id", 1), ("course_id", 1), ("topic", 1)])


async def add_questions(questions: Sequence[GeneratedQuestion]) -> list[BankQuestion]:
    """Store generated questions as pending bank entries and return them."""
    entries = [BankQuestion(**question.model_dump(by_alias=True)) for question in questions]
    if entries:
        await _bank.insert_many([entry.model_dump(by_alias=True) for entry in entries])
    return entries


def to_state(question: BankQuestion) -> dict[str, Any]:
    """Return a JSON-safe copy of a question for the quiz checkpoint."""
    return question.model_dump(by_alias=True, mode="json")


async def count_unseen(student_id: str, course_id: str, topic: str) -> int:
    """Count the topic's approved questions that the student hasn't seen."""
    return await _bank.count_documents(await _unseen_filter(student_id, course_id, topic))


async def serve_unseen(
    student_id: str, course_id: str, topic: str, difficulty: Difficulty, session_id: str
) -> BankQuestion | None:
    """Serve the topic's oldest approved question at a difficulty that the student hasn't seen."""
    unseen = await _unseen_filter(student_id, course_id, topic)
    async for doc in _bank.find({**unseen, "difficulty": difficulty}).sort("generated_at", 1):
        question = BankQuestion.model_validate(doc)
        if await _mark_seen(student_id, question, session_id):
            return question
    return None


async def _unseen_filter(student_id: str, course_id: str, topic: str) -> dict[str, Any]:
    """Match a topic's approved questions, from any document, that the student hasn't seen."""
    seen_ids = await _seen.distinct("question_id", {"student_id": student_id, "course_id": course_id, "topic": topic})
    return {"course_id": course_id, "topic": topic, "review_status": "approved", "_id": {"$nin": seen_ids}}


async def review_counts(course_id: str) -> dict[str, dict[ReviewStatus, int]]:
    """Count a course's questions per source document and review status."""
    rows = await _bank.aggregate([
        {"$match": {"course_id": course_id}},
        {"$group": {"_id": {"document": "$source_resource_id", "status": "$review_status"}, "count": {"$sum": 1}}},
    ])
    counts: dict[str, dict[ReviewStatus, int]] = {}
    async for row in rows:
        counts.setdefault(row["_id"].get("document"), {})[row["_id"]["status"]] = row["count"]
    return counts


async def document_questions(document_id: str) -> list[BankQuestion]:
    """Return every question generated from a document, grouped by topic, oldest first."""
    cursor = _bank.find({"source_resource_id": document_id}).sort([("topic", 1), ("generated_at", 1), ("_id", 1)])
    return [BankQuestion.model_validate(doc) async for doc in cursor]


async def update_question(course_id: str, question_id: str, changes: dict[str, Any]) -> BankQuestion | None:
    """Apply a faculty edit or review decision; None if the course has no such question."""
    doc = await _bank.find_one_and_update(
        {"_id": question_id, "course_id": course_id}, {"$set": changes}, return_document=ReturnDocument.AFTER
    )
    return doc and BankQuestion.model_validate(doc)


async def approve_pending(document_id: str) -> None:
    """Approve a document's pending questions, leaving rejected ones rejected."""
    await _bank.update_many(
        {"source_resource_id": document_id, "review_status": "pending"}, {"$set": {"review_status": "approved"}}
    )


async def delete_document_questions(document_id: str) -> None:
    """Delete every question generated from a document."""
    await _bank.delete_many({"source_resource_id": document_id})


async def top_up(course_id: str, topic: str, document: dict[str, Any] | None = None) -> int:
    """Generate questions until each difficulty has enough usable ones; return how many were added.

    With a document, count and generate only questions based on that document.
    """
    have = await counts_by_difficulty(course_id, topic, document and document["_id"])
    missing = {difficulty: max(0, TARGET_PER_DIFFICULTY - have[difficulty]) for difficulty in DIFFICULTIES}
    if not any(missing.values()):
        return 0
    covered = await _bank.distinct("subtopic", {"course_id": course_id, "topic": topic})
    questions = await QuestionGenerationService().generate(course_id, topic, missing, covered, document)
    return len(await add_questions(questions))


async def counts_by_difficulty(course_id: str, topic: str, document_id: str | None = None) -> dict[Difficulty, int]:
    """Count usable bank questions per difficulty for a topic, optionally from one document only."""
    source = {"source_resource_id": document_id} if document_id else {}
    rows = await _bank.aggregate([
        {"$match": {"course_id": course_id, "topic": topic, **source, **_usable}},
        {"$group": {"_id": "$difficulty", "count": {"$sum": 1}}},
    ])
    counts = {row["_id"]: row["count"] async for row in rows}
    return {difficulty: counts.get(difficulty, 0) for difficulty in DIFFICULTIES}


async def _mark_seen(student_id: str, question: BankQuestion, session_id: str) -> bool:
    """Record that the student was shown the question; False if it was already seen."""
    try:
        await _seen.insert_one({
            "student_id": student_id,
            "question_id": question.id,
            "course_id": question.course_id,
            "topic": question.topic,
            "session_id": session_id,
            "served_at": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        return False
    return True
