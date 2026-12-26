"""Request and response models for the adaptive quiz API."""

from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import Identifier, SeedModel
from app.schemas.practice import Difficulty


class QuizSessionStartRequest(SeedModel):
    student_id: Identifier
    course_id: Identifier
    topic: str = Field(min_length=1)
    maximum_questions: int = Field(gt=0)


class QuizSourceReference(SeedModel):
    filename: str
    page: int


class QuizQuestionResponse(SeedModel):
    question_id: Identifier
    question_text: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    difficulty: Difficulty
    source: QuizSourceReference


class QuizSessionStartResponse(SeedModel):
    session_id: Identifier
    question_number: int = Field(gt=0)
    maximum_questions: int = Field(gt=0)
    correct_answers: int = Field(ge=0)
    question: QuizQuestionResponse
    generation_time_seconds: Optional[float] = None


class QuizAnswerRequest(SeedModel):
    student_id: Identifier
    question_id: Identifier
    selected_option: int = Field(ge=0, lt=4)


class QuizSource(QuizSourceReference):
    quote: str


class QuizAnswerResponse(SeedModel):
    session_id: Identifier
    question_id: Identifier
    is_correct: bool
    explanation: str = Field(min_length=1)
    status: Literal["in_progress", "completed"]
    next_question: Optional[QuizQuestionResponse] = None
    source: Optional[QuizSource] = None
    initial_mastery: Optional[float] = None
    final_mastery: Optional[float] = None
