"""Result-saving node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.result_service import save_result as store_result
from app.adaptive_quiz.state import AdaptiveQuizState


async def save_result(state: AdaptiveQuizState) -> dict[str, Any]:
    """Store the completed session's result; safe to run more than once."""
    await store_result(dict(state))
    return {}
