"""Practice question documents."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.base import IdentifiedDocument, Identifier

Difficulty = Literal["easy", "medium", "hard"]
ReviewStatus = Literal["pending", "approved", "rejected"]


class GeneratedQuestion(IdentifiedDocument):
    """A four-option question with the course passage it is based on."""

    course_id: Identifier
    topic: str = Field(min_length=1)
    subtopic: str = Field(min_length=1)
    difficulty: Difficulty
    question_text: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option: int = Field(ge=0, lt=4)
    explanation: str = Field(min_length=1)
    source_resource_id: Identifier | None = None
    source_chunk_id: Identifier | None = None
    source_quote: str | None = None
    source_filename: str | None = None
    source_page: int | None = None
    generated_at: datetime


class BankQuestion(GeneratedQuestion):
    """A stored question with its review status; origin "live" and session_id exist only on old ones."""

    origin: Literal["ingestion", "live"] = "ingestion"
    review_status: ReviewStatus = "pending"
    session_id: Identifier | None = None
