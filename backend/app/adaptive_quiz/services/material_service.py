"""Course material search in the RAG service, split into short passages for prompts."""

import asyncio
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

from app.mongodb import db
from app.rag import COURSE_WIDE_TOPIC_ID, rag_request

MAX_MATERIAL_CHARS = 6000
PASSAGE_SIZE = 500
RAG_TOP_K = 4
RAG_MAX_TOP_K = 20
CACHE_TTL_SECONDS = 10 * 60

Scope = tuple[str, str]


class Chunk(BaseModel):
    """One retrieved chunk as returned by the RAG service."""

    chunk_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source: str = Field(min_length=1)
    page: int
    course_id: str
    topic_id: str
    score: float = Field(allow_inf_nan=False)


@dataclass(frozen=True)
class Passage:
    """A short slice of a chunk that a question or answer can cite."""

    chunk: Chunk
    text: str


_cache: dict[tuple[str, str], tuple[float, asyncio.Task[list[Passage]]]] = {}


async def retrieve_chunks(course_id: str, topic: str, query: str) -> list[Chunk]:
    """Return the best chunks for a query, split evenly between topic and course-wide material."""
    groups = await _search([(course_id, topic), (course_id, COURSE_WIDE_TOPIC_ID)], query)
    return [chunk for group in groups for chunk in _fit(group, MAX_MATERIAL_CHARS // len(groups))]


async def search_courses(course_ids: Sequence[str], query: str) -> list[Chunk]:
    """Return the best chunks for a query from all material uploaded to the given courses."""
    uploads = db.course_documents.find({"course_id": {"$in": list(course_ids)}}, {"course_id": 1, "topic_id": 1})
    scopes = sorted({(upload["course_id"], upload["topic_id"]) async for upload in uploads})
    chunks = [chunk for group in await _search(scopes, query) for chunk in group]
    return _fit(sorted(chunks, key=lambda chunk: chunk.score, reverse=True), MAX_MATERIAL_CHARS)


async def _search(scopes: Sequence[Scope], query: str, top_k: int = RAG_TOP_K) -> list[list[Chunk]]:
    """Return the chunks matching each (course ID, topic ID) scope, without those of deleted documents."""
    responses = await asyncio.gather(*(
        rag_request("POST", "/retrieve", json={
            "query": query, "course_id": course_id, "topic_id": topic_id, "top_k": top_k,
        })
        for course_id, topic_id in scopes
    ))
    groups = [_parse_chunks(response) for response in responses]
    if any((chunk.course_id, chunk.topic_id) != scope for scope, group in zip(scopes, groups) for chunk in group):
        raise HTTPException(status_code=502, detail="RAG returned material for a different course or topic")
    current = set(await db.course_documents.distinct("_id", {"course_id": {"$in": [scope[0] for scope in scopes]}}))
    return [[chunk for chunk in group if chunk.doc_id in current] for group in groups]


def _fit(chunks: Iterable[Chunk], budget: int) -> list[Chunk]:
    """Keep chunks in order until the character budget runs out, shortening the last one."""
    kept = []
    for chunk in chunks:
        if budget > 0 and chunk.text.strip():
            chunk.text = chunk.text[:budget]
            budget -= len(chunk.text)
            kept.append(chunk)
    return kept


def to_passages(chunks: list[Chunk]) -> list[Passage]:
    """Split chunks into consecutive passages of at most PASSAGE_SIZE characters."""
    return [
        Passage(chunk, text)
        for chunk in chunks
        for start in range(0, len(chunk.text), PASSAGE_SIZE)
        if (text := chunk.text[start:start + PASSAGE_SIZE].strip())
    ]


async def topic_passages(course_id: str, topic: str) -> list[Passage]:
    """Return cached passages for a topic, retrieving them once per cache window."""
    key = (course_id, topic)
    cached = _cache.get(key)
    if not _is_usable(cached):
        cached = (time.monotonic() + CACHE_TTL_SECONDS, asyncio.ensure_future(_load_passages(course_id, topic)))
        _cache[key] = cached
    return await asyncio.shield(cached[1])


async def document_passages(document: dict[str, Any], topic: str) -> list[Passage]:
    """Return one document's passages on a topic, kept from the largest result the RAG service allows."""
    [chunks] = await _search([(document["course_id"], document["topic_id"])], topic, RAG_MAX_TOP_K)
    return to_passages(_fit([chunk for chunk in chunks if chunk.doc_id == document["_id"]], MAX_MATERIAL_CHARS))


def invalidate_course(course_id: str) -> None:
    """Drop cached passages for a course, for example after material is ingested or deleted."""
    for key in [key for key in _cache if key[0] == course_id]:
        del _cache[key]


def _is_usable(entry: tuple[float, asyncio.Task[list[Passage]]] | None) -> bool:
    """Whether a cache entry is current and its retrieval is running or succeeded."""
    if entry is None or entry[0] < time.monotonic():
        return False
    task = entry[1]
    return not task.done() or (not task.cancelled() and task.exception() is None)


async def _load_passages(course_id: str, topic: str) -> list[Passage]:
    """Retrieve a topic's passages, using the topic name as the query."""
    return to_passages(await retrieve_chunks(course_id, topic, topic))


def _parse_chunks(response: dict) -> list[Chunk]:
    """Return the chunks in a RAG response, or raise 502 if they are malformed."""
    raw_chunks = response.get("chunks")
    if not isinstance(raw_chunks, list):
        raise HTTPException(status_code=502, detail="RAG service returned invalid chunks")
    try:
        return [Chunk.model_validate(item) for item in raw_chunks]
    except ValidationError as error:
        raise HTTPException(status_code=502, detail="RAG service returned invalid chunks") from error
