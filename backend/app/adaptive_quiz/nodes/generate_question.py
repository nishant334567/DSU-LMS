"""Question-selection node for the adaptive quiz workflow.

Serves an approved, unseen bank question at the target difficulty, or at the
nearest other difficulty when that one has run out.
"""

from typing import Any

from app.adaptive_quiz.policy import FALLBACK_ORDER
from app.adaptive_quiz.services.question_bank import serve_unseen, to_state
from app.adaptive_quiz.state import AdaptiveQuizState


async def generate_question(state: AdaptiveQuizState) -> dict[str, Any]:
    """Pick the next question and record it as seen; finish the quiz early if none are left."""
    for difficulty in FALLBACK_ORDER[state["current_difficulty"]]:
        question = await serve_unseen(
            state["student_id"], state["course_id"], state["topic_id"], difficulty, state["session_id"]
        )
        if question is not None:
            return {"question_id": question.id, "current_question": to_state(question)}
    if state.get("question_count", 0) > 0:
        return {"session_status": "completed", "next_action": "complete"}
    return {
        "session_status": "error",
        "next_action": "error",
        "error": "No approved questions are available for this topic yet",
    }
