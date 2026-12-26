"""Initial mastery node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.bkt_service import BKTService
from app.adaptive_quiz.state import AdaptiveQuizState


async def initialize_mastery(state: AdaptiveQuizState) -> dict[str, Any]:
    """Prepare initial topic mastery for the quiz session."""
    mastery_probability, bkt_parameters = await BKTService().get_initial_mastery(
        state["student_id"], state["topic_id"]
    )
    return {
        "initial_mastery": mastery_probability,
        "mastery_probability": mastery_probability,
        "bkt_parameters": bkt_parameters,
    }
