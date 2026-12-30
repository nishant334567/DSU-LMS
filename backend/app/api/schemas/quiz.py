"""Request and response models for the adaptive quiz API."""

from typing import Literal

from pydantic import Field

from app.schemas.base import Identifier, StrictModel
from app.schemas.practice import Difficulty


class QuizSessionStartRequest(StrictModel):
    """A student's request to start a quiz on a topic."""

    student_id: Identifier
    course_id: Identifier
    topic: str = Field(min_length=1)
    maximum_questions: int = Field(gt=0)


class QuizSourceReference(StrictModel):
    """The page a question comes from."""

    filename: str
    page: int


class QuizQuestionResponse(StrictModel):
    """A question as shown to the student, without its answer."""

    question_id: Identifier
    question_text: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    difficulty: Difficulty
    source: QuizSourceReference


class QuizSessionStartResponse(StrictModel):
    """A session's progress and current question."""

    session_id: Identifier
    question_number: int = Field(gt=0)
    maximum_questions: int = Field(gt=0)
    correct_answers: int = Field(ge=0)
    question: QuizQuestionResponse


class QuizAnswerRequest(StrictModel):
    """A student's answer to the current question."""

    student_id: Identifier
    question_id: Identifier
    selected_option: int = Field(ge=0, lt=4)


class QuizSource(QuizSourceReference):
    """A cited page with the supporting passage."""

    quote: str


class QuizAnswerResponse(StrictModel):
    """Feedback on an answer, with the next question or the final mastery."""

    session_id: Identifier
    question_id: Identifier
    is_correct: bool
    explanation: str = Field(min_length=1)
    status: Literal["in_progress", "completed"]
    next_question: QuizQuestionResponse | None = None
    source: QuizSource | None = None
    initial_mastery: float | None = None
    final_mastery: float | None = None
