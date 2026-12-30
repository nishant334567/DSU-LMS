"""Mastery bands that set question difficulty, its fallbacks and the dashboard level."""

from typing import Literal

from app.schemas.practice import Difficulty

MasteryLevel = Literal["beginning", "developing", "proficient"]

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


def mastery_level(mastery_probability: float) -> MasteryLevel:
    """Return the dashboard level for a mastery probability, using the difficulty bands."""
    levels: dict[Difficulty, MasteryLevel] = {"easy": "beginning", "medium": "developing", "hard": "proficient"}
    return levels[difficulty_for_mastery(mastery_probability)]
