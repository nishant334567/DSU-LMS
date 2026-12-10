"""Mastery-update and session-progress node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.bkt_service import BKTService
from app.adaptive_quiz.state import AdaptiveQuizState


async def update_mastery(state: AdaptiveQuizState) -> dict[str, Any]:
    """Prepare a mastery update and determine whether the quiz should continue."""
    if state.get("session_status") == "error":
        return {"next_action": "error"}

    mastery_updates: dict[str, Any] = {}
    if "is_correct" in state:
        mastery_probability = await BKTService().update_mastery(
            state["student_id"],
            state["topic_id"],
            state["mastery_probability"],
            state["is_correct"],
            state["bkt_parameters"],
        )
        mastery_updates["mastery_probability"] = mastery_probability

    question_count = state.get("question_count", 0) + 1
    correct_answer_count = state.get("correct_answer_count", 0)
    if "is_correct" in state:
        correct_answer_count += int(state["is_correct"])
    is_complete = question_count >= state["maximum_questions"]
    return {
        **mastery_updates,
        "question_count": question_count,
        "correct_answer_count": correct_answer_count,
        "session_status": "completed" if is_complete else "in_progress",
        "next_action": "complete" if is_complete else "continue",
    }
