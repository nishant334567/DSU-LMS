"""Typed state passed between adaptive quiz workflow nodes."""

from typing import Any, Literal, NotRequired, TypedDict


class AdaptiveQuizState(TypedDict):
    """State carried through one adaptive quiz session."""

    student_id: str
    session_id: str
    course_id: str
    topic_id: str
    maximum_questions: int
    initial_mastery: NotRequired[float]
    mastery_probability: NotRequired[float]
    bkt_parameters: NotRequired[dict[str, float]]
    current_difficulty: NotRequired[str]
    current_question: NotRequired[dict[str, Any]]
    question_id: NotRequired[str]
    student_answer: NotRequired[int]
    is_correct: NotRequired[bool]
    correct_answer_count: NotRequired[int]
    explanation: NotRequired[str]
    question_count: NotRequired[int]
    session_status: NotRequired[Literal["in_progress", "completed", "error"]]
    next_action: NotRequired[Literal["continue", "complete", "error"]]
    error: NotRequired[str]


def error_state(message: str) -> dict[str, Any]:
    """Return the state update that ends a session with an error."""
    return {"session_status": "error", "next_action": "error", "error": message}
