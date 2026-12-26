"""Practice question and attempt documents."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import IdentifiedDocument, Identifier


Difficulty = Literal["easy", "medium", "hard"]
ReviewStatus = Literal["unreviewed", "approved", "rejected"]


class GeneratedQuestion(IdentifiedDocument):
    course_id: Identifier
    topic: str = Field(min_length=1)
    subtopic: str = Field(min_length=1)
    difficulty: Difficulty
    question_text: str = Field(min_length=1)

    # DSU specification: exactly four options
    options: list[str] = Field(min_length=4, max_length=4)

    # Zero-based index: 0, 1, 2, or 3
    correct_option: int = Field(ge=0, lt=4)

    explanation: str = Field(min_length=1)
    source_resource_id: Optional[Identifier] = None
    source_chunk_id: Optional[Identifier] = None
    source_quote: Optional[str] = None
    source_filename: Optional[str] = None
    source_page: Optional[int] = None
    generated_at: datetime


class BankQuestion(GeneratedQuestion):
    """A generated question kept in a topic's question bank for reuse."""

    origin: Literal["ingestion", "live"]
    review_status: ReviewStatus = "unreviewed"
    session_id: Optional[Identifier] = None


class PracticeAttempt(IdentifiedDocument):
    student_id: Identifier
    question_id: Identifier

    # Zero-based index: 0, 1, 2, or 3
    selected_option: int = Field(ge=0, lt=4)

    is_correct: bool
    submitted_at: datetime
