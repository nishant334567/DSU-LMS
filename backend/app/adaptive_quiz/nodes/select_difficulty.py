"""Difficulty-selection node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.policy import difficulty_for_mastery
from app.adaptive_quiz.state import AdaptiveQuizState


async def select_difficulty(state: AdaptiveQuizState) -> dict[str, Any]:
    """Choose a question difficulty from the student's current topic mastery."""
    return {"current_difficulty": difficulty_for_mastery(state["mastery_probability"])}
