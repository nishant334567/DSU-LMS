"""Question-selection node for the adaptive quiz workflow.

Serves the next question at the target difficulty from the fastest source that
has one: this session's prefetched question, then an unseen bank question, then
a live generation, then the bank at the nearest other difficulty.
"""

import logging
from typing import Any

from app.adaptive_quiz.policy import FALLBACK_ORDER
from app.adaptive_quiz.services.prefetch_service import take_candidate
from app.adaptive_quiz.services.question_bank import add_questions, serve_by_id, serve_unseen, to_state
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.adaptive_quiz.state import AdaptiveQuizState
from app.schemas.practice import BankQuestion, Difficulty

logger = logging.getLogger(__name__)


async def generate_question(state: AdaptiveQuizState) -> dict[str, Any]:
    """Pick the next question for the session and record it as seen by the student."""
    difficulty = state["current_difficulty"]
    question = await take_candidate(state["session_id"], state["student_id"], difficulty)
    question = question or await _from_bank(state, difficulty)

    live_error: Exception | None = None
    if question is None:
        try:
            question = await _generate_live(state, difficulty)
        except Exception as error:
            logger.warning("Live question generation failed for session %s: %s", state["session_id"], error)
            live_error = error

    for fallback in FALLBACK_ORDER[difficulty][1:]:
        question = question or await _from_bank(state, fallback)

    if question is None:
        if live_error is not None and not isinstance(live_error, ValueError):
            raise live_error
        return {
            "session_status": "error",
            "next_action": "error",
            "error": str(live_error or "No questions are available for this topic yet"),
        }
    return {
        "question_id": question.id,
        "current_question": to_state(question),
        "asked_concepts": [*state.get("asked_concepts", []), question.subtopic],
    }


async def _from_bank(state: AdaptiveQuizState, difficulty: Difficulty) -> BankQuestion | None:
    """Serve an unseen bank question at the given difficulty."""
    return await serve_unseen(
        state["student_id"], state["course_id"], state["topic_id"], difficulty, state["session_id"]
    )


async def _generate_live(state: AdaptiveQuizState, difficulty: Difficulty) -> BankQuestion | None:
    """Generate one question now, keep it in the bank, and serve it."""
    questions = await QuestionGenerationService().generate(
        state["course_id"], state["topic_id"], {difficulty: 1}, state.get("asked_concepts", [])
    )
    [question] = await add_questions(questions[:1], "live", state["session_id"])
    return await serve_by_id(state["student_id"], question.id, state["session_id"])
