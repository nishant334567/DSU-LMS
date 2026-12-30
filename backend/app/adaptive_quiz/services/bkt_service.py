"""Bayesian Knowledge Tracing: mastery per student and topic, stored in MongoDB."""

from datetime import datetime, timezone

from pymongo import ReturnDocument

from app.mongodb import db

COLLECTION = "student_topic_mastery"
DEFAULT_PARAMS = {"p_init": 0.2, "p_transit": 0.1, "p_slip": 0.1, "p_guess": 0.25}
_mastery = db[COLLECTION]


async def ensure_indexes() -> None:
    """Keep one mastery record per student and topic."""
    await _mastery.create_index([("student_id", 1), ("topic_id", 1)], unique=True)


def bkt_posterior(p_known: float, is_correct: bool, p_slip: float, p_guess: float) -> float:
    """Return P(known) after observing one answer."""
    if is_correct:
        known = p_known * (1 - p_slip)
        unknown = (1 - p_known) * p_guess
    else:
        known = p_known * p_slip
        unknown = (1 - p_known) * (1 - p_guess)
    total = known + unknown
    return known / total if total else p_known


def bkt_next_mastery(p_known: float, is_correct: bool, params: dict[str, float]) -> float:
    """Return P(known) for the next question, after evidence and learning."""
    posterior = bkt_posterior(p_known, is_correct, params["p_slip"], params["p_guess"])
    return posterior + (1 - posterior) * params["p_transit"]


async def get_initial_mastery(student_id: str, topic_id: str) -> tuple[float, dict[str, float]]:
    """Return stored mastery and parameters, creating defaults if missing."""
    now = datetime.now(timezone.utc)
    doc = await _mastery.find_one_and_update(
        {"student_id": student_id, "topic_id": topic_id},
        {"$setOnInsert": {
            "p_known": DEFAULT_PARAMS["p_init"],
            "params": DEFAULT_PARAMS,
            "answers_count": 0,
            "created_at": now,
            "updated_at": now,
        }},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return doc["p_known"], doc["params"]


async def record_answer(
    student_id: str, topic_id: str, p_known: float, is_correct: bool, params: dict[str, float]
) -> float:
    """Apply one answer to the stored mastery and return the new value."""
    new_mastery = bkt_next_mastery(p_known, is_correct, params)
    await _mastery.update_one(
        {"student_id": student_id, "topic_id": topic_id},
        {
            "$set": {"p_known": new_mastery, "params": params, "updated_at": datetime.now(timezone.utc)},
            "$inc": {"answers_count": 1},
        },
        upsert=True,
    )
    return new_mastery
