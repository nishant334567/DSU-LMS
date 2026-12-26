"""Difficulty policy for the adaptive quiz.

Maps a mastery probability to a question difficulty, and defines which
difficulty to try next when the preferred one has no question available.
"""

from app.schemas.practice import Difficulty

EASY_BELOW = 0.4
HARD_FROM = 0.75

DIFFICULTIES: tuple[Difficulty, ...] = ("easy", "medium", "hard")

FALLBACK_ORDER: dict[Difficulty, tuple[Difficulty, ...]] = {
    "easy": ("easy", "medium", "hard"),
    "medium": ("medium", "hard", "easy"),
    "hard": ("hard", "medium", "easy"),
}


def difficulty_for_mastery(mastery_probability: float) -> Difficulty:
    """Return the difficulty that fits a student's current mastery."""
    if mastery_probability < EASY_BELOW:
        return "easy"
    if mastery_probability < HARD_FROM:
        return "medium"
    return "hard"
