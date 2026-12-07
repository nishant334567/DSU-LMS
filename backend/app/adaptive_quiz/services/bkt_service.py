"""Bayesian Knowledge Tracing operations backed by MongoDB."""

from datetime import datetime, timezone
from typing import Any

from pymongo import ReturnDocument

from app.mongodb import db


COLLECTION = "student_topic_mastery"
DEFAULT_PARAMS = {"p_init": 0.2, "p_transit": 0.1, "p_slip": 0.1, "p_guess": 0.25}
_index_ready = False


async def _ensure_index() -> None:
    global _index_ready
    if not _index_ready:
        await db[COLLECTION].create_index(
            [("student_id", 1), ("topic_id", 1)], unique=True
        )
        _index_ready = True


def bkt_posterior(
    p_known: float, is_correct: bool, p_slip: float, p_guess: float
) -> float:
    """Return P(known) after observing one answer."""
    if is_correct:
        known = p_known * (1 - p_slip)
        unknown = (1 - p_known) * p_guess
    else:
        known = p_known * p_slip
        unknown = (1 - p_known) * (1 - p_guess)
    total = known + unknown
    return known / total if total else p_known


def bkt_next_mastery(
    p_known: float, is_correct: bool, bkt_parameters: dict[str, float]
) -> float:
    """Return P(known) for the next question, after evidence and learning."""
    posterior = bkt_posterior(
        p_known,
        is_correct,
        bkt_parameters["p_slip"],
        bkt_parameters["p_guess"],
    )
    return posterior + (1 - posterior) * bkt_parameters["p_transit"]


class BKTService:
    """Define the async mastery operations used by the adaptive quiz workflow."""

    async def get_initial_mastery(
        self, student_id: str, topic_id: str
    ) -> tuple[float, dict[str, float]]:
        """Return stored mastery and parameters, creating defaults if missing."""
        await _ensure_index()
        now = datetime.now(timezone.utc)
        doc: dict[str, Any] = await db[COLLECTION].find_one_and_update(
            {"student_id": student_id, "topic_id": topic_id},
            {
                "$setOnInsert": {
                    "p_known": DEFAULT_PARAMS["p_init"],
                    "params": DEFAULT_PARAMS,
                    "answers_count": 0,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return doc["p_known"], doc["params"]

    async def update_mastery(
        self,
        student_id: str,
        topic_id: str,
        mastery_probability: float,
        is_correct: bool,
        bkt_parameters: dict[str, float],
    ) -> float:
        """Apply one BKT update to the stored mastery and return the new value."""
        await _ensure_index()
        new_mastery = bkt_next_mastery(mastery_probability, is_correct, bkt_parameters)
        await db[COLLECTION].update_one(
            {"student_id": student_id, "topic_id": topic_id},
            {
                "$set": {
                    "p_known": new_mastery,
                    "params": bkt_parameters,
                    "updated_at": datetime.now(timezone.utc),
                },
                "$inc": {"answers_count": 1},
            },
            upsert=True,
        )
        return new_mastery
