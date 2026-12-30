"""Request and response models for the AI tutor API."""

from typing import Literal

from pydantic import Field

from app.api.schemas.quiz import QuizSource
from app.schemas.base import Identifier, StrictModel


class TutorTurn(StrictModel):
    """One earlier message in the conversation."""

    role: Literal["student", "tutor"]
    content: str = Field(min_length=1, max_length=4000)


class TutorRequest(StrictModel):
    """A student's question with the recent conversation."""

    student_id: Identifier
    question: str = Field(min_length=1, max_length=1000)
    history: list[TutorTurn] = Field(default_factory=list, max_length=12)


class TutorResponse(StrictModel):
    """The tutor's answer and the pages it cites."""

    answer: str
    supported: bool
    sources: list[QuizSource]
