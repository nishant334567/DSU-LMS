import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import httpx
from dotenv import dotenv_values
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile, status
from pymongo.errors import PyMongoError

from app.api.auth import decode_app_token
from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.mongodb import db

router = APIRouter(prefix="/api/v1/courses", tags=["course documents"])
MAX_PDF_SIZE = 15 * 1024 * 1024
PROJECT_ROOT = Path(__file__).resolve().parents[3]
RAG_ENV_FILE = PROJECT_ROOT.parent / "RAG" / ".env"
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


def rag_config() -> tuple[str, str]:
    key = os.getenv("LMS_INGEST_API_KEY", "").strip()
    if not key:
        env_file = Path(os.getenv("RAG_ENV_FILE", str(RAG_ENV_FILE)))
        if not env_file.is_absolute():
            env_file = PROJECT_ROOT / env_file
        key = (dotenv_values(env_file).get("LMS_INGEST_API_KEY") or "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="RAG service API key is not configured")
    return os.getenv("RAG_BASE_URL", "http://127.0.0.1:8001").rstrip("/"), key


async def rag_request(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    base_url, key = rag_config()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.request(method, f"{base_url}{path}", headers={"X-API-Key": key}, **kwargs)
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Could not reach the RAG service") from error
    if not response.is_success:
        if response.status_code in (400, 413, 422):
            try:
                detail = response.json().get("detail")
            except (ValueError, AttributeError):
                detail = None
            raise HTTPException(status_code=response.status_code, detail=detail if isinstance(detail, str) else "RAG service rejected the document")
        raise HTTPException(status_code=502, detail=f"RAG service failed (HTTP {response.status_code})")
    try:
        data = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="RAG service returned an invalid response") from error
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="RAG service returned an invalid response")
    return data


@router.get("/{course_id}/documents")
async def list_documents(course_id: str, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    await require_course_owner(course_id, authorization)
    return await db.course_documents.find({"course_id": course_id}, {"_id": 0}).sort("uploaded_at", -1).to_list(None)


@router.post("/{course_id}/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    course_id: str,
    file: UploadFile = File(...),
    topic_id: str | None = Form(default=None, min_length=1, max_length=200),
    scope: Literal["course", "topic"] = Form(default="topic"),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    course = await require_course_owner(course_id, authorization)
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


@router.get("/{course_id}/documents/{document_id}/status")
async def document_status(
    course_id: str, document_id: str, authorization: str | None = Header(default=None)
) -> dict[str, Any]:
    await require_course_owner(course_id, authorization)
    document = await db.course_documents.find_one({"_id": document_id, "course_id": course_id})
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    result = await rag_request("GET", f"/academic/ingest/status/{quote(document_id, safe='')}")
    if result.get("document_id") != document_id or not isinstance(result.get("status"), str):
        raise HTTPException(status_code=502, detail="RAG service returned an invalid status response")
    await db.course_documents.update_one(
        {"_id": document_id, "course_id": course_id},
        {"$set": {"status": result["status"], "chunk_count": result.get("chunk_count"), "error": result.get("error")}},
    )
    return {"document_id": document_id, "status": result["status"], "chunk_count": result.get("chunk_count"), "error": result.get("error")}
