"""HTTP client for the RAG service that ingests and searches course material."""

import os
from typing import Any

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

from app.config import PROJECT_ROOT

COURSE_WIDE_TOPIC_ID = "__course_wide__"
DEFAULT_ENV_FILE = PROJECT_ROOT.parent / "RAG" / ".env"


def rag_config() -> tuple[str, str]:
    """Return the RAG service's base URL and API key, or raise 503 if no key is configured."""
    key = os.getenv("LMS_INGEST_API_KEY", "").strip()
    if not key:
        env_file = PROJECT_ROOT / os.getenv("RAG_ENV_FILE", str(DEFAULT_ENV_FILE))
        key = (dotenv_values(env_file).get("LMS_INGEST_API_KEY") or "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="RAG service API key is not configured")
    return os.getenv("RAG_BASE_URL", "http://127.0.0.1:8001").rstrip("/"), key


async def rag_request(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    """Call the RAG service and return its JSON object, turning failures into HTTP errors."""
    base_url, key = rag_config()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.request(method, f"{base_url}{path}", headers={"X-API-Key": key}, **kwargs)
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Could not reach the RAG service") from error
    data = _json_object(response)
    if response.is_success and data is not None:
        return data
    if response.is_success:
        raise HTTPException(status_code=502, detail="RAG service returned an invalid response")
    if response.status_code in (400, 413, 422):
        detail = (data or {}).get("detail")
        raise HTTPException(
            status_code=response.status_code,
            detail=detail if isinstance(detail, str) else "RAG service rejected the request",
        )
    raise HTTPException(status_code=502, detail=f"RAG service failed (HTTP {response.status_code})")


def _json_object(response: httpx.Response) -> dict[str, Any] | None:
    """Return the response's JSON object, or None if the body is anything else."""
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
