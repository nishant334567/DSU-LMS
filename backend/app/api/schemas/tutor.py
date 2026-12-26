"""Request and response models for the AI tutor API."""

from typing import Literal

from pydantic import Field

from app.api.schemas.quiz import QuizSource
from app.schemas.base import Identifier, SeedModel


class TutorTurn(SeedModel):
    role: Literal["student", "tutor"]
    content: str = Field(min_length=1, max_length=4000)


class TutorRequest(SeedModel):
    student_id: Identifier
    course_id: Identifier
    topic: str = Field(min_length=1)
    question: str = Field(min_length=1, max_length=1000)
    history: list[TutorTurn] = Field(default_factory=list, max_length=12)


class TutorResponse(SeedModel):
    answer: str
    supported: bool
    sources: list[QuizSource]
