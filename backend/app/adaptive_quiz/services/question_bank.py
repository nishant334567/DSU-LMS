"""Topic question bank and per-student seen tracking.

Every generated question, whether made at ingestion or live during a quiz, is
stored here and never discarded. Serving a question records it as seen for
that student under a unique index, so no student gets the same question twice.
"""

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from pymongo.errors import DuplicateKeyError

from app.adaptive_quiz.policy import DIFFICULTIES
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.mongodb import db
from app.schemas.practice import BankQuestion, Difficulty, GeneratedQuestion

TARGET_PER_DIFFICULTY = 4
_bank = db.question_bank
_seen = db.student_seen_questions
_usable = {"review_status": {"$ne": "rejected"}}


async def ensure_indexes() -> None:
    """Create the indexes the bank and seen lookups rely on."""
    await _bank.create_index([("course_id", 1), ("topic", 1), ("difficulty", 1), ("review_status", 1)])
    await _seen.create_index([("student_id", 1), ("question_id", 1)], unique=True)
    await _seen.create_index([("student_id", 1), ("course_id", 1), ("topic", 1)])


async def add_questions(
    questions: Sequence[GeneratedQuestion],
    origin: Literal["ingestion", "live"],
    session_id: str | None = None,
) -> list[BankQuestion]:
    """Store generated questions as unreviewed bank entries and return them."""
    entries = [
        BankQuestion(**question.model_dump(by_alias=True), origin=origin, session_id=session_id)
        for question in questions
    ]
    if entries:
        await _bank.insert_many([entry.model_dump(by_alias=True) for entry in entries])
    return entries


def to_state(question: BankQuestion) -> dict[str, Any]:
    """Return a JSON-safe copy of a question for the quiz checkpoint."""
    return question.model_dump(by_alias=True, mode="json")


async def serve_by_id(student_id: str, question_id: str, session_id: str) -> BankQuestion | None:
    """Serve a specific bank question, or None if it is missing or already seen."""
    doc = await _bank.find_one({"_id": question_id})
    if doc is None:
        return None
    question = BankQuestion.model_validate(doc)
    return question if await _mark_seen(student_id, question, session_id) else None


async def serve_unseen(
    student_id: str, course_id: str, topic: str, difficulty: Difficulty, session_id: str
) -> BankQuestion | None:
    """Serve the oldest usable bank question at a difficulty that the student hasn't seen."""
    seen_ids = await _seen.distinct("question_id", {"student_id": student_id, "course_id": course_id, "topic": topic})
    cursor = _bank.find(
        {"course_id": course_id, "topic": topic, "difficulty": difficulty, "_id": {"$nin": seen_ids}, **_usable}
    ).sort([("review_status", 1), ("generated_at", 1)])  # "approved" sorts before "unreviewed"
    async for doc in cursor:
        question = BankQuestion.model_validate(doc)
        if await _mark_seen(student_id, question, session_id):
            return question
    return None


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
    return len(await add_questions(questions, "ingestion"))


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
