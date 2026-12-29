"""Faculty question review API.

Lists the questions generated from a course document and lets the course owner
edit, approve or reject each one, or approve all pending ones at once.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import Field, StringConstraints

from app.adaptive_quiz.services.question_bank import approve_pending, document_questions, update_question
from app.api.documents import require_course_owner, require_document
from app.schemas.base import SeedModel
from app.schemas.practice import BankQuestion, Difficulty, ReviewStatus

router = APIRouter(prefix="/api/v1/courses", tags=["question review"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class QuestionUpdate(SeedModel):
    """The fields faculty can change; omitted ones stay as they are."""

    question_text: Text | None = None
    options: list[Text] | None = Field(default=None, min_length=4, max_length=4)
    correct_option: int | None = Field(default=None, ge=0, lt=4)
    explanation: Text | None = None
    difficulty: Difficulty | None = None
    review_status: ReviewStatus | None = None


@router.get("/{course_id}/documents/{document_id}/questions")
async def list_document_questions(
    course_id: str, document_id: str, authorization: str | None = Header(default=None)
) -> list[BankQuestion]:
    """Return every question generated from a document."""
    await require_document(course_id, document_id, authorization)
    return await document_questions(document_id)


@router.post("/{course_id}/documents/{document_id}/questions/approve-all")
async def approve_all_questions(
    course_id: str, document_id: str, authorization: str | None = Header(default=None)
) -> list[BankQuestion]:
    """Approve a document's pending questions and return all its questions."""
    await require_document(course_id, document_id, authorization)
    await approve_pending(document_id)
    return await document_questions(document_id)


@router.patch("/{course_id}/questions/{question_id}")
async def review_question(
    course_id: str, question_id: str, update: QuestionUpdate, authorization: str | None = Header(default=None)
) -> BankQuestion:
    """Edit, approve or reject one question and return it."""
    await require_course_owner(course_id, authorization)
    changes: dict[str, Any] = update.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one change")
    question = await update_question(course_id, question_id, changes)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")
    return question
