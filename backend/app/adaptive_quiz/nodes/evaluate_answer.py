"""Answer-evaluation node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.state import AdaptiveQuizState


async def evaluate_answer(state: AdaptiveQuizState) -> dict[str, Any]:
    """Mark the answer correct when it matches the question's correct option index."""
    question = state.get("current_question") or {}
    correct_option = question.get("correct_option")
    if correct_option is None or "student_answer" not in state:
        return {
            "session_status": "error",
            "next_action": "error",
            "error": "Cannot evaluate an answer without a question and response",
        }
    is_correct = state["student_answer"].strip() == str(correct_option)
    return {"is_correct": is_correct, "explanation": question.get("explanation", "")}
