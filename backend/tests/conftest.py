"""Shared test fixtures.

Tests run against a real MongoDB (MONGODB_URI, default localhost) in a
throwaway database, with the LLM replaced by a fake question generator, so no
API key or RAG service is needed. Tests are skipped when MongoDB is not running.
"""

import asyncio
import itertools
import os
from datetime import datetime, timezone

os.environ["DB_NAME"] = "DSU-LMS-test"
os.environ.setdefault("AUTH_SECRET", "test-secret")

import pytest
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.mongodb import DB_NAME, MONGODB_URI, db
from app.schemas.practice import GeneratedQuestion

COURSE_ID = "CRS-TEST"
TOPIC = "Prompting"


def _mongo_available() -> bool:
    try:
        MongoClient(MONGODB_URI, serverSelectionTimeoutMS=1000).admin.command("ping")
        return True
    except PyMongoError:
        return False


if not _mongo_available():
    pytest.skip("MongoDB is not running", allow_module_level=True)


def make_question(difficulty: str, concept: str, topic: str = TOPIC) -> GeneratedQuestion:
    """Build a valid grounded question without calling an LLM."""
    return GeneratedQuestion(
        _id=f"q-{concept}",
        course_id=COURSE_ID,
        topic=topic,
        subtopic=concept,
        difficulty=difficulty,
        question_text=f"What is {concept}?",
        options=["A", "B", "C", "D"],
        correct_option=0,
        explanation=f"{concept} is A.",
        source_resource_id="doc-1",
        source_chunk_id="chunk-1",
        source_quote="Some passage.",
        source_filename="notes.pdf",
        source_page=1,
        generated_at=datetime.now(timezone.utc),
    )


class FakeGenerator:
    """Stands in for QuestionGenerationService.generate and records each call."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.delay = 0.0
        self.fail = False
        self._ids = itertools.count(1)

    async def generate(self, _service, course_id, topic, counts, covered_concepts=()):
        self.calls.append({"counts": dict(counts), "covered": list(covered_concepts)})
        await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("LLM unavailable")
        return [
            make_question(difficulty, f"live-{difficulty}-{next(self._ids)}", topic)
            for difficulty, n in counts.items()
            for _ in range(n)
        ]


@pytest.fixture(autouse=True)
async def clean_db():
    """Start every test from an empty database."""
    await db.client.drop_database(DB_NAME)
    yield


@pytest.fixture
def fake_llm(monkeypatch) -> FakeGenerator:
    """Replace LLM question generation everywhere with a fake."""
    fake = FakeGenerator()

    async def generate(service, *args, **kwargs):
        return await fake.generate(service, *args, **kwargs)

    monkeypatch.setattr(QuestionGenerationService, "generate", generate)
    return fake


@pytest.fixture
async def course():
    """Insert one course with one topic."""
    doc = {"_id": COURSE_ID, "code": "AI101", "name": "Intro AI", "department": "cse", "semester": 1,
           "credits": 3, "faculty_id": "FAC-1", "topics": [TOPIC]}
    await db.courses.insert_one(doc)
    return doc
