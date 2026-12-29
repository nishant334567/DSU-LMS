"""Shared test fixtures.

Tests run against a real MongoDB (MONGODB_URI, default localhost) in a
throwaway database, with the LLM replaced by a fake question generator, so no
API key or RAG service is needed. Tests are skipped when MongoDB is not running.
"""

import asyncio
import itertools
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

os.environ["DB_NAME"] = "DSU-LMS-test"
os.environ.setdefault("AUTH_SECRET", "test-secret")

import httpx
import pytest
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.adaptive_quiz.services import question_bank
from app.adaptive_quiz.services.question_service import QuestionGenerationService
from app.api.auth import create_app_token
from app.api.courses import COURSE_WIDE_TOPIC_ID
from app.main import app
from app.mongodb import DB_NAME, MONGODB_URI, db
from app.schemas.practice import GeneratedQuestion

COURSE_ID = "CRS-TEST"
TOPIC = "Prompting"
STUDENT_ID = "STU-1"
FACULTY_ID = "FAC-1"


def _mongo_available() -> bool:
    try:
        MongoClient(MONGODB_URI, serverSelectionTimeoutMS=1000).admin.command("ping")
        return True
    except PyMongoError:
        return False


if not _mongo_available():
    pytest.skip("MongoDB is not running", allow_module_level=True)


def make_question(difficulty: str, concept: str, topic: str = TOPIC, document_id: str = "doc-1") -> GeneratedQuestion:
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
        source_resource_id=document_id,
        source_chunk_id="chunk-1",
        source_quote="Some passage.",
        source_filename="notes.pdf",
        source_page=1,
        generated_at=datetime.now(timezone.utc),
    )


async def add_approved(*questions: GeneratedQuestion) -> None:
    """Store questions in the bank as already approved by faculty."""
    await question_bank.add_questions(questions)
    await db.question_bank.update_many({}, {"$set": {"review_status": "approved"}})


async def add_document(topic_id: str = TOPIC, document_id: str | None = None, course_id: str = COURSE_ID) -> str:
    """Record an uploaded document and return its ID, by default the one fake RAG chunks cite."""
    document_id = document_id or f"{course_id}-{topic_id}"
    await db.course_documents.insert_one({
        "_id": document_id, "document_id": document_id, "course_id": course_id, "topic_id": topic_id,
        "scope": "course" if topic_id == COURSE_WIDE_TOPIC_ID else "topic", "status": "processing",
    })
    return document_id


class FakeGenerator:
    """Stands in for QuestionGenerationService.generate and records each call."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.delay = 0.0
        self.fail = False
        self._ids = itertools.count(1)

    async def generate(self, _service, course_id, topic, counts, covered_concepts=(), document=None):
        self.calls.append({"counts": dict(counts), "covered": list(covered_concepts), "document": document})
        await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("LLM unavailable")
        return [
            make_question(difficulty, f"new-{difficulty}-{next(self._ids)}", topic)
            for difficulty, n in counts.items()
            for _ in range(n)
        ]


class FakeStructuredLLM:
    """Stands in for a chat model: returns a fixed structured reply and keeps the prompts."""

    def __init__(self, **reply) -> None:
        self.reply, self.prompts = reply, []

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    async def ainvoke(self, messages):
        self.prompts.append([message.content for message in messages])
        return self.schema(**self.reply)


def fake_rag_chunks(calls: list, chunks_per_topic: int = 1, text: str = "x" * 700):
    """Return a fake rag_request that serves chunks for whatever course and topic is asked."""
    async def rag_request(method, path, json):
        calls.append(json)
        return {"chunks": [
            {"chunk_id": f"c-{json['topic_id']}-{i}", "doc_id": f"{json['course_id']}-{json['topic_id']}", "text": text, "source": "notes.pdf",
             "page": i + 1, "course_id": json["course_id"], "topic_id": json["topic_id"], "score": 0.9}
            for i in range(chunks_per_topic)
        ]}
    return rag_request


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
           "credits": 3, "faculty_id": FACULTY_ID, "topics": [TOPIC]}
    await db.courses.insert_one(doc)
    return doc


@asynccontextmanager
async def app_client(role: str, user_id: str):
    """Run the app with its lifespan and an HTTP client signed in as the given user."""
    token = create_app_token({"purpose": "session", "role": role, "user_id": user_id}, 3600)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                     headers={"Authorization": f"Bearer {token}"}) as http:
            yield http


@pytest.fixture
async def faculty_client(course):
    """An HTTP client signed in as the course's owner."""
    async with app_client("faculty", FACULTY_ID) as http:
        yield http


@pytest.fixture
async def client(course):
    """An HTTP client signed in as a student in the course's department."""
    await db.students.insert_one({"_id": STUDENT_ID, "department": "cse"})
    async with app_client("student", STUDENT_ID) as http:
        yield http


async def answer(client: httpx.AsyncClient, session_id: str, question_id: str, correct: bool) -> dict:
    """Submit a right or wrong answer to a bank question and return the response body."""
    option = (await db.question_bank.find_one({"_id": question_id}))["correct_option"]
    response = await client.post(f"/api/v1/quiz/sessions/{session_id}/answers", json={
        "student_id": STUDENT_ID, "question_id": question_id,
        "selected_option": option if correct else (option + 1) % 4,
    })
    assert response.status_code == 200, response.text
    return response.json()
