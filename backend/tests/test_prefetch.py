"""Tests for background prefetch: slot claiming, filling and serving candidates."""

import asyncio

from app.adaptive_quiz.services import prefetch_service as prefetch
from app.adaptive_quiz.services import question_bank as bank
from app.adaptive_quiz.services.bkt_service import DEFAULT_PARAMS
from app.mongodb import db
from tests.conftest import COURSE_ID, TOPIC


def _state(question_count: int = 0, mastery: float = 0.2) -> dict:
    return {
        "session_id": "s1", "student_id": "stu-1", "course_id": COURSE_ID, "topic_id": TOPIC,
        "maximum_questions": 5, "question_count": question_count, "mastery_probability": mastery,
        "bkt_parameters": DEFAULT_PARAMS, "asked_concepts": ["intro"],
    }


async def test_plans_both_outcomes_once():
    job = await prefetch.plan_prefetch(_state())

    assert job.difficulties == ("easy", "medium")
    assert job.covered_concepts == ("intro",)
    assert await prefetch.plan_prefetch(_state()) is None  # slots already claimed


async def test_no_prefetch_on_last_question():
    assert await prefetch.plan_prefetch(_state(question_count=4)) is None


async def test_filled_slot_is_served_and_kept_in_bank(course, fake_llm):
    await bank.ensure_indexes()
    await prefetch.run_prefetch(await prefetch.plan_prefetch(_state()))

    question = await prefetch.take_candidate("s1", "stu-1", "medium", wait_seconds=0)

    assert question.difficulty == "medium" and question.origin == "live"
    assert await db.question_bank.count_documents({"session_id": "s1"}) == 2  # unused easy is kept
    assert await prefetch.plan_prefetch(_state()) is not None  # medium slot is free again


async def test_waits_for_a_question_still_generating(course, fake_llm):
    await bank.ensure_indexes()
    fake_llm.delay = 0.5
    background = asyncio.create_task(prefetch.run_prefetch(await prefetch.plan_prefetch(_state())))

    question = await prefetch.take_candidate("s1", "stu-1", "easy", wait_seconds=3)

    assert question is not None and question.difficulty == "easy"
    await background


async def test_gives_up_after_the_wait_and_on_failure(course, fake_llm):
    fake_llm.delay = 1.0
    fake_llm.fail = True
    background = asyncio.create_task(prefetch.run_prefetch(await prefetch.plan_prefetch(_state())))

    assert await prefetch.take_candidate("s1", "stu-1", "easy", wait_seconds=0.3) is None
    await background
    assert await prefetch.take_candidate("s1", "stu-1", "easy", wait_seconds=3) is None  # failed, no wait
    assert await prefetch.plan_prefetch(_state()) is not None  # failed slots can be retried
