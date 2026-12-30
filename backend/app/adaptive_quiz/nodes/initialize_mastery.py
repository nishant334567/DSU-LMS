"""Initial mastery node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.bkt_service import get_initial_mastery
from app.adaptive_quiz.state import AdaptiveQuizState


async def initialize_mastery(state: AdaptiveQuizState) -> dict[str, Any]:
    """Load the student's topic mastery as the session's starting point."""
    mastery, parameters = await get_initial_mastery(state["student_id"], state["topic_id"])
    return {"initial_mastery": mastery, "mastery_probability": mastery, "bkt_parameters": parameters}
