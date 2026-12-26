"""Tests for the mastery-to-difficulty policy and both-outcome prediction."""

from app.adaptive_quiz.policy import difficulty_for_mastery
from app.adaptive_quiz.services.bkt_service import DEFAULT_PARAMS
from app.adaptive_quiz.services.prefetch_service import next_difficulties


def test_difficulty_bands():
    assert difficulty_for_mastery(0.2) == "easy"
    assert difficulty_for_mastery(0.53) == "medium"
    assert difficulty_for_mastery(0.82) == "hard"


def test_next_difficulties_cover_both_answers():
    # New student at 0.2: right -> 0.53 (medium), wrong -> 0.13 (easy).
    assert next_difficulties(0.2, DEFAULT_PARAMS) == {"medium", "easy"}


def test_next_difficulties_collapse_when_both_answers_agree():
    # Very strong student stays hard either way: right -> 0.99, wrong -> 0.79.
    assert next_difficulties(0.97, DEFAULT_PARAMS) == {"hard"}
