"""Faculty course documents and question bank API.

Uploads, replaces and deletes a course's PDFs, tracks their ingestion status,
and once a document finishes ingesting, fills the question bank from it in the
background with pending questions for the topics it covers. A document's
questions are removed with it.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, Form, Header, HTTPException, UploadFile, status
from pymongo.errors import PyMongoError

from app.adaptive_quiz.services.material_service import invalidate_course
from app.adaptive_quiz.services.question_bank import (
    counts_by_difficulty,
    delete_document_questions,
    review_counts,
    top_up,
)
from app.adaptive_quiz.services.question_service import NoMaterialError
from app.api.auth import decode_app_token
from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.mongodb import db
from app.rag import rag_request

router = APIRouter(prefix="/api/v1/courses", tags=["course documents"])
Scope = Literal["course", "topic"]
MAX_PDF_SIZE = 15 * 1024 * 1024
logger = logging.getLogger(__name__)


async def require_course_owner(course_id: str, authorization: str | None) -> dict[str, Any]:
    claims = decode_app_token(authorization)
    if claims.get("purpose") != "session" or claims.get("role") != "faculty":
        raise HTTPException(status_code=403, detail="Only faculty can manage course documents")
    course = await db.courses.find_one({"_id": course_id})
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if not claims.get("user_id") or course.get("faculty_id") != claims["user_id"]:
        raise HTTPException(status_code=403, detail="You can only manage your own courses")
    return course


async def require_document(
    course_id: str, document_id: str, authorization: str | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the faculty member's own course and one of its documents, or raise."""
    course = await require_course_owner(course_id, authorization)
    document = await db.course_documents.find_one({"_id": document_id, "course_id": course_id})
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return course, document


@router.get("/{course_id}/documents")
async def list_documents(course_id: str, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Return a course's documents, newest first, each with its question count per review status."""
    await require_course_owner(course_id, authorization)
    documents = await db.course_documents.find({"course_id": course_id}, {"_id": 0}).sort("uploaded_at", -1).to_list(None)
    counts = await review_counts(course_id)
    return [{**doc, "questions": {"pending": 0, "approved": 0, **counts.get(doc["document_id"], {})}} for doc in documents]


@router.post("/{course_id}/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    course_id: str,
    file: UploadFile = File(...),
    topic_id: str | None = Form(default=None, min_length=1, max_length=200),
    scope: Scope = Form(default="topic"),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Queue a new PDF for the whole course or one topic."""
    course = await require_course_owner(course_id, authorization)
    return await _ingest(course, file, scope, topic_id)


async def _ingest(course: dict[str, Any], file: UploadFile, scope: Scope, topic_id: str | None) -> dict[str, Any]:
    """Validate a PDF and its coverage, queue it in the RAG service and record it."""
    course_id = course["_id"]
    if scope == "course":
        if topic_id is not None:
            raise HTTPException(status_code=422, detail="Course-wide documents cannot specify a topic")
        legacy_document = await db.course_documents.find_one({
            "course_id": course_id, "topic_id": COURSE_WIDE_TOPIC_ID, "scope": {"$exists": False}
        })
        if COURSE_WIDE_TOPIC_ID in course.get("topics", []) or legacy_document:
            raise HTTPException(status_code=409, detail="This course has a conflicting reserved topic; contact an administrator")
        topic_id = COURSE_WIDE_TOPIC_ID
    elif topic_id == COURSE_WIDE_TOPIC_ID or topic_id not in course.get("topics", []):
        raise HTTPException(status_code=422, detail="Choose a topic from this course")
    filename = file.filename or "document.pdf"
    if len(filename) > 255:
        raise HTTPException(status_code=422, detail="Filename is too long")
    content = await file.read(MAX_PDF_SIZE + 1)
    if len(content) > MAX_PDF_SIZE:
        raise HTTPException(status_code=413, detail="PDF must be 15 MB or smaller")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a PDF")
    result = await rag_request(
        "POST",
        "/academic/ingest",
        data={"course_id": course_id, "topic_id": topic_id},
        files={"file": (filename, content, "application/pdf")},
    )
    document_id = result.get("document_id")
    job_status = result.get("status")
    if not isinstance(document_id, str) or not document_id or not isinstance(job_status, str):
        raise HTTPException(status_code=502, detail="RAG service returned an invalid ingestion response")
    document = {
        "document_id": document_id,
        "course_id": course_id,
        "topic_id": topic_id,
        "scope": scope,
        "filename": filename,
        "status": job_status,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        await db.course_documents.insert_one({"_id": document_id, **document})
    except PyMongoError as error:
        logger.exception("Could not save queued document %s for course %s", document_id, course_id)
        raise HTTPException(
            status_code=500,
            detail=f"Document was queued as {document_id}, but could not be saved in the LMS. Contact an administrator before retrying.",
        ) from error
    return document


@router.post("/{course_id}/documents/{document_id}/replace", status_code=status.HTTP_202_ACCEPTED)
async def replace_document(
    course_id: str, document_id: str, file: UploadFile = File(...), authorization: str | None = Header(default=None)
) -> dict[str, Any]:
    """Queue a new PDF with the old one's coverage, then remove the old one and its questions."""
    course, old = await require_document(course_id, document_id, authorization)
    is_course_wide = old.get("scope") == "course"
    new = await _ingest(course, file, "course" if is_course_wide else "topic", None if is_course_wide else old["topic_id"])
    await _remove(course_id, document_id)
    return new


@router.delete("/{course_id}/documents/{document_id}")
async def delete_document(
    course_id: str, document_id: str, authorization: str | None = Header(default=None)
) -> dict[str, str]:
    """Remove a document and its questions."""
    await require_document(course_id, document_id, authorization)
    await _remove(course_id, document_id)
    return {"document_id": document_id, "status": "deleted"}


@router.get("/{course_id}/documents/{document_id}/status")
async def document_status(
    course_id: str,
    document_id: str,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    course, document = await require_document(course_id, document_id, authorization)
    result = await rag_request("GET", f"/academic/ingest/status/{quote(document_id, safe='')}")
    if result.get("document_id") != document_id or not isinstance(result.get("status"), str):
        raise HTTPException(status_code=502, detail="RAG service returned an invalid status response")
    await db.course_documents.update_one(
        {"_id": document_id, "course_id": course_id},
        {"$set": {"status": result["status"], "chunk_count": result.get("chunk_count"), "error": result.get("error")}},
    )
    if result["status"].lower() == "completed" and await _claim_bank_fill(document_id):
        background_tasks.add_task(fill_question_bank, course_id, _covered_topics(course, document["topic_id"]), document)
    return {"document_id": document_id, "status": result["status"], "chunk_count": result.get("chunk_count"), "error": result.get("error")}


@router.get("/{course_id}/question-bank")
async def question_bank_counts(course_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Return how many usable bank questions each topic has per difficulty."""
    course = await require_course_owner(course_id, authorization)
    return {topic: await counts_by_difficulty(course_id, topic) for topic in course.get("topics", [])}


@router.post("/{course_id}/question-bank/refill", status_code=status.HTTP_202_ACCEPTED)
async def refill_question_bank(
    course_id: str, background_tasks: BackgroundTasks, authorization: str | None = Header(default=None)
) -> dict[str, Any]:
    """Top up every topic's bank in the background, for material ingested before the bank existed."""
    course = await require_course_owner(course_id, authorization)
    background_tasks.add_task(fill_question_bank, course_id, course.get("topics", []))
    return {"status": "queued"}


async def fill_question_bank(course_id: str, topics: list[str], document: dict[str, Any] | None = None) -> None:
    """Top up the bank for each topic, skipping topics the material doesn't cover.

    With a document, use only its material and record the outcome on it.
    """
    invalidate_course(course_id)
    added, skipped, failed = 0, [], []
    for topic in topics:
        try:
            added += await top_up(course_id, topic, document)
        except NoMaterialError:
            skipped.append(topic)
        except Exception:
            logger.exception("Could not fill the question bank for %s / %s", course_id, topic)
            failed.append(topic)
    if document is not None:
        outcome = {"status": "failed" if failed else "ready", "added": added, "skipped_topics": skipped, "failed_topics": failed}
        saved = await db.course_documents.update_one({"_id": document["_id"]}, {"$set": {"question_bank": outcome}})
        if saved.matched_count == 0:  # the document was deleted while its questions were being generated
            await delete_document_questions(document["_id"])


async def _claim_bank_fill(document_id: str) -> bool:
    """Mark a document's bank fill as queued; False if it was already queued once."""
    result = await db.course_documents.update_one(
        {"_id": document_id, "question_bank": {"$exists": False}},
        {"$set": {"question_bank": {"status": "queued"}}},
    )
    return result.modified_count == 1


def _covered_topics(course: dict[str, Any], topic_id: str) -> list[str]:
    """Return the topics a document's material applies to."""
    return list(course.get("topics", [])) if topic_id == COURSE_WIDE_TOPIC_ID else [topic_id]


async def _remove(course_id: str, document_id: str) -> None:
    """Delete a document's record, then its questions, and stop using its cached material."""
    await db.course_documents.delete_one({"_id": document_id})
    await delete_document_questions(document_id)
    invalidate_course(course_id)
