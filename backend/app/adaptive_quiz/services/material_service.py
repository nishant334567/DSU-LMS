"""Course material retrieval from the RAG service.

Fetches topic-specific and course-wide chunks for a topic, checks that they
belong to the requested course and topic, and splits them into short numbered
passages for question prompts. Results are cached per topic for a few minutes,
so a quiz session and its background prefetches retrieve material only once.
"""

import asyncio
import time
from dataclasses import dataclass

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.rag import rag_request

MAX_MATERIAL_CHARS = 6000
PASSAGE_SIZE = 500
RAG_TOP_K = 4
CACHE_TTL_SECONDS = 10 * 60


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
    """Return the best chunks for a query from the topic and course-wide material."""
    topic_ids = (topic, COURSE_WIDE_TOPIC_ID)
    responses = await asyncio.gather(
        *(
            rag_request(
                "POST",
                "/retrieve",
                json={"query": query, "course_id": course_id, "topic_id": tid, "top_k": RAG_TOP_K},
            )
            for tid in topic_ids
        )
    )

    chunks: list[Chunk] = []
    seen: set[str] = set()
    for topic_id, response in zip(topic_ids, responses):
        remaining = MAX_MATERIAL_CHARS // len(topic_ids)
        for chunk in _parse_chunks(response):
            if chunk.course_id != course_id or chunk.topic_id != topic_id:
                raise HTTPException(status_code=502, detail="RAG returned material for a different course or topic")
            if chunk.chunk_id not in seen and remaining > 0 and chunk.text.strip():
                chunk.text = chunk.text[:remaining]
                chunks.append(chunk)
                seen.add(chunk.chunk_id)
                remaining -= len(chunk.text)
    return chunks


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


def invalidate_course(course_id: str) -> None:
    """Drop cached passages for a course, for example after new material is ingested."""
    for key in [key for key in _cache if key[0] == course_id]:
        del _cache[key]


def _is_usable(entry: tuple[float, asyncio.Task[list[Passage]]] | None) -> bool:
    if entry is None or entry[0] < time.monotonic():
        return False
    task = entry[1]
    return not task.done() or (not task.cancelled() and task.exception() is None)


async def _load_passages(course_id: str, topic: str) -> list[Passage]:
    return to_passages(await retrieve_chunks(course_id, topic, topic))


def _parse_chunks(response: dict) -> list[Chunk]:
    raw_chunks = response.get("chunks")
    if not isinstance(raw_chunks, list):
        raise HTTPException(status_code=502, detail="RAG service returned invalid chunks")
    try:
        return [Chunk.model_validate(item) for item in raw_chunks]
    except ValidationError as error:
        raise HTTPException(status_code=502, detail="RAG service returned invalid chunks") from error
