"""Background prefetch of the next quiz question.

After a question is shown, the API schedules generation of the next question
for both possible answers (right and wrong), so it is usually ready when the
student submits. Each prefetch is a slot per session and difficulty, stored in
MongoDB so a resumed session finds it. Generated questions go straight into the
question bank, so a late or unused one is kept for later instead of wasted.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.adaptive_quiz.policy import difficulty_for_mastery
from app.adaptive_quiz.services.bkt_service import bkt_next_mastery
from app.adaptive_quiz.services.question_bank import add_questions, serve_by_id
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.mongodb import db
from app.schemas.practice import BankQuestion, Difficulty

WAIT_SECONDS = 5.0
POLL_SECONDS = 0.25
STALE_AFTER = timedelta(minutes=2)
EXPIRE_AFTER_SECONDS = 24 * 60 * 60
_slots = db.quiz_prefetch
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PrefetchJob:
    """Everything a background task needs to generate the next question."""

    session_id: str
    course_id: str
    topic: str
    difficulties: tuple[Difficulty, ...]
    covered_concepts: tuple[str, ...]


async def ensure_indexes() -> None:
    """Expire old prefetch slots automatically."""
    await _slots.create_index("updated_at", expireAfterSeconds=EXPIRE_AFTER_SECONDS)


def next_difficulties(mastery: float, bkt_parameters: dict[str, float]) -> set[Difficulty]:
    """Return the difficulties the next question could need, one per possible answer."""
    return {
        difficulty_for_mastery(bkt_next_mastery(mastery, is_correct, bkt_parameters))
        for is_correct in (True, False)
    }


async def plan_prefetch(state: dict[str, Any]) -> PrefetchJob | None:
    """Claim prefetch slots for the question after the one being shown, if any."""
    if state.get("question_count", 0) + 1 >= state["maximum_questions"]:
        return None
    session_id = state["session_id"]
    needed = sorted(next_difficulties(state["mastery_probability"], state["bkt_parameters"]))
    claimed = tuple([difficulty for difficulty in needed if await _claim(session_id, difficulty)])
    if not claimed:
        return None
    return PrefetchJob(
        session_id=session_id,
        course_id=state["course_id"],
        topic=state["topic_id"],
        difficulties=claimed,
        covered_concepts=tuple(state.get("asked_concepts", [])),
    )


async def run_prefetch(job: PrefetchJob) -> None:
    """Generate one question per claimed difficulty, concurrently."""
    await asyncio.gather(*(_fill(job, difficulty) for difficulty in job.difficulties))


async def take_candidate(
    session_id: str, student_id: str, difficulty: Difficulty, wait_seconds: float = WAIT_SECONDS
) -> BankQuestion | None:
    """Serve this session's prefetched question, waiting briefly if it is still generating."""
    slot_id = _slot_id(session_id, difficulty)
    deadline = time.monotonic() + wait_seconds
    while True:
        slot = await _slots.find_one_and_delete({"_id": slot_id, "status": "ready"})
        if slot is not None:
            return await serve_by_id(student_id, slot["question_id"], session_id)
        if time.monotonic() >= deadline or not await _is_generating(slot_id):
            return None
        await asyncio.sleep(POLL_SECONDS)


async def _fill(job: PrefetchJob, difficulty: Difficulty) -> None:
    """Generate one question into the bank and mark its slot ready, or failed on error."""
    slot_id = _slot_id(job.session_id, difficulty)
    try:
        questions = await QuestionGenerationService().generate(
            job.course_id, job.topic, {difficulty: 1}, job.covered_concepts
        )
        [question] = await add_questions(questions[:1], "live", job.session_id)
        await _set_status(slot_id, "ready", question_id=question.id)
    except Exception:
        logger.exception("Prefetch failed for %s", slot_id)
        await _set_status(slot_id, "failed")


async def _claim(session_id: str, difficulty: Difficulty) -> bool:
    """Take a free slot; False if a question is already ready or generating for it."""
    slot_id = _slot_id(session_id, difficulty)
    now = datetime.now(timezone.utc)
    try:
        await _slots.insert_one(
            {"_id": slot_id, "session_id": session_id, "difficulty": difficulty, "status": "pending", "updated_at": now}
        )
        return True
    except DuplicateKeyError:
        result = await _slots.update_one(
            {"_id": slot_id, "$or": [{"status": "failed"}, {"status": "pending", "updated_at": {"$lt": now - STALE_AFTER}}]},
            {"$set": {"status": "pending", "updated_at": now}},
        )
        return result.modified_count == 1


async def _is_generating(slot_id: str) -> bool:
    cutoff = datetime.now(timezone.utc) - STALE_AFTER
    return await _slots.count_documents({"_id": slot_id, "status": "pending", "updated_at": {"$gte": cutoff}}) > 0


async def _set_status(slot_id: str, status: str, **fields: Any) -> None:
    await _slots.update_one(
        {"_id": slot_id}, {"$set": {"status": status, "updated_at": datetime.now(timezone.utc), **fields}}
    )


def _slot_id(session_id: str, difficulty: Difficulty) -> str:
    return f"{session_id}:{difficulty}"
