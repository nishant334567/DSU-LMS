"""Student-response collection node for the adaptive quiz workflow."""

from typing import Any

from langgraph.types import interrupt

from app.adaptive_quiz.state import AdaptiveQuizState, error_state


async def collect_student_response(state: AdaptiveQuizState) -> dict[str, Any]:
    """Pause the graph until the student submits an answer."""
    question_id = state.get("question_id")
    if not question_id:
        return error_state("Cannot collect an answer without a question identifier")

    response = interrupt({"question_id": question_id, "question": state.get("current_question")})
    if not isinstance(response, dict) or response.get("question_id") != question_id:
        return error_state("Resumed answer does not match the current question")

    student_answer = response.get("student_answer")
    if not isinstance(student_answer, int) or isinstance(student_answer, bool):
        return error_state("Resumed answer must be an integer option index")
    return {"student_answer": student_answer}
