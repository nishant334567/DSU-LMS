"""Question-generation node for the adaptive quiz workflow."""

from typing import Any

from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.adaptive_quiz.state import AdaptiveQuizState

_DIFFICULTY_FALLBACK: dict[str, tuple[str, ...]] = {
    "easy": ("easy", "medium", "hard"),
    "medium": ("medium", "hard", "easy"),
    "hard": ("hard", "medium", "easy"),
}


def _pop_question(
    pool: list[dict[str, Any]],
    target_difficulty: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Select and remove the best-matching difficulty question from the pool."""
    order = _DIFFICULTY_FALLBACK.get(target_difficulty, ("medium", "easy", "hard"))
    for difficulty in order:
        for idx, question in enumerate(pool):
            if question.get("difficulty") == difficulty:
                return question, pool[:idx] + pool[idx + 1 :]
    return pool[0], pool[1:]


async def generate_question(state: AdaptiveQuizState) -> dict[str, Any]:
    """Serve the next difficulty-matched question from the session pool."""
    pool = list(state.get("question_pool") or [])
    if not pool:
        remaining = max(1, state["maximum_questions"] - state.get("question_count", 0))
        try:
            generated = await QuestionGenerationService().generate_question_pool(
                state["course_id"],
                state["topic_id"],
                remaining,
            )
        except ValueError as error:
            return {"session_status": "error", "next_action": "error", "error": str(error)}
        pool = [q.model_dump(by_alias=True, mode="json") for q in generated]

    question, remaining_pool = _pop_question(pool, state["current_difficulty"])
    return {
        "question_pool": remaining_pool,
        "question_id": question["_id"],
        "current_question": question,
    }
