"""Tests for the mastery-to-difficulty policy."""

from app.adaptive_quiz.policy import difficulty_for_mastery


def test_difficulty_bands():
    assert difficulty_for_mastery(0.2) == "easy"
    assert difficulty_for_mastery(0.53) == "medium"
    assert difficulty_for_mastery(0.82) == "hard"
