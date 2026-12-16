import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAG_ENV_FILE = PROJECT_ROOT.parent / "RAG" / ".env"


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
            raise HTTPException(status_code=response.status_code, detail=detail if isinstance(detail, str) else "RAG service rejected the request")
        raise HTTPException(status_code=502, detail=f"RAG service failed (HTTP {response.status_code})")
    try:
        data = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="RAG service returned an invalid response") from error
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="RAG service returned an invalid response")
    return data
