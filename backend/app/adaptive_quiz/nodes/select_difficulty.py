"""Difficulty-selection node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.state import AdaptiveQuizState


async def select_difficulty(state: AdaptiveQuizState) -> dict[str, Any]:
    """Choose a question difficulty for the current topic."""
    mastery_probability = state["mastery_probability"]
    if mastery_probability < 0.4:
        difficulty = "easy"
    elif mastery_probability < 0.75:
        difficulty = "medium"
    else:
        difficulty = "hard"
    return {"current_difficulty": difficulty}
