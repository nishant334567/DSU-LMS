"""Question-generation node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.adaptive_quiz.state import AdaptiveQuizState


async def generate_question(state: AdaptiveQuizState) -> dict[str, Any]:
    """Generate a question for the current topic and difficulty from course material."""
    try:
        question = await QuestionGenerationService().generate_question(
            state["student_id"],
            state["course_id"],
            state["topic_id"],
            state["current_difficulty"],
        )
    except ValueError as error:
        return {"session_status": "error", "next_action": "error", "error": str(error)}

    return {
        "question_id": question.id,
        "current_question": question.model_dump(by_alias=True, mode="json"),
    }
