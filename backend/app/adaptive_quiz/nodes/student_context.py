"""Student-context node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.state import AdaptiveQuizState
from app.mongodb import db


async def load_student_context(state: AdaptiveQuizState) -> dict[str, Any]:
    """Load the student's record from MongoDB into workflow state."""
    student = await db.students.find_one({"_id": state["student_id"]})
    if student is None:
        return {
            "session_status": "error",
            "next_action": "error",
            "error": f"Student {state['student_id']} not found",
        }

    return {"student_metadata": student}
