import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.api import auth, documents


class FakeCursor:
    def __init__(self, items):
        self.items = items

    def sort(self, key, direction):
        return self

    async def to_list(self, length):
        return self.items


class FakeCollection:
    def __init__(self, items=()):
        self.items = list(items)

    async def find_one(self, query):
        return next((
            item for item in self.items
            if all((k in item) == v["$exists"] if isinstance(v, dict) and "$exists" in v else item.get(k) == v for k, v in query.items())
        ), None)

    def find(self, query, projection):
        return FakeCursor([
            {k: v for k, v in item.items() if k != "_id"}
            for item in self.items if all(item.get(k) == v for k, v in query.items())
        ])

    async def insert_one(self, item):
        self.items.append(item)

    async def update_one(self, query, update):
        item = await self.find_one(query)
        if item:
            item.update(update["$set"])


class CourseDocumentTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(documents.router)
        self.client = TestClient(app)
        self.db = SimpleNamespace(
            courses=FakeCollection([{"_id": "CRS-1", "faculty_id": "FAC-1", "topics": ["Stacks"]}]),
            course_documents=FakeCollection(),
        )
        self.owner = self.headers("FAC-1", "faculty")
        self.db_patch = patch.object(documents, "db", self.db)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

    @staticmethod
    def headers(user_id, role):
        token = auth.create_app_token({"purpose": "session", "user_id": user_id, "role": role}, 3600)
        return {"Authorization": f"Bearer {token}"}

    def upload(self, headers, topic="Stacks", content=b"%PDF-1.4 example", scope=None):
        data = {}
        if topic is not None:
            data["topic_id"] = topic
        if scope is not None:
            data["scope"] = scope
        return self.client.post(
            "/api/v1/courses/CRS-1/documents",
            headers=headers,
            data=data,
            files={"file": ("notes.pdf", content, "application/pdf")},
        )

    def test_owner_uploads_and_checks_status(self):
        rag = AsyncMock(side_effect=[
            {"document_id": "doc-1", "status": "QUEUED"},
            {"document_id": "doc-1", "status": "COMPLETED", "chunk_count": 3},
        ])
        with patch.object(documents, "rag_request", rag):
            response = self.upload(self.owner)
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json()["topic_id"], "Stacks")
            self.assertEqual(rag.await_args_list[0].kwargs["data"], {"course_id": "CRS-1", "topic_id": "Stacks"})
            listed = self.client.get("/api/v1/courses/CRS-1/documents", headers=self.owner)
            self.assertEqual(listed.json()[0]["filename"], "notes.pdf")
            status_response = self.client.get("/api/v1/courses/CRS-1/documents/doc-1/status", headers=self.owner)
            self.assertEqual(status_response.json()["status"], "COMPLETED")
            self.assertEqual(self.db.course_documents.items[0]["chunk_count"], 3)

    def test_course_wide_upload_is_indexed_once_and_listed(self):
        with patch.object(documents, "rag_request", new_callable=AsyncMock, side_effect=[
            {"document_id": "doc-wide", "status": "QUEUED"},
            {"document_id": "doc-wide-2", "status": "QUEUED"},
        ]) as rag:
            response = self.upload(self.owner, topic=None, scope="course")
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json()["scope"], "course")
            self.assertEqual(response.json()["topic_id"], "__course_wide__")
            rag.assert_awaited_once()
            self.assertEqual(rag.await_args.kwargs["data"], {"course_id": "CRS-1", "topic_id": "__course_wide__"})
            self.assertEqual(self.upload(self.owner, topic=None, scope="course").status_code, 202)
            self.assertEqual(rag.await_count, 2)
            listed = self.client.get("/api/v1/courses/CRS-1/documents", headers=self.owner)
            self.assertEqual([doc["scope"] for doc in listed.json()], ["course", "course"])

    def test_course_wide_rejects_conflicting_inputs_and_legacy_topic(self):
        with patch.object(documents, "rag_request", new_callable=AsyncMock) as rag:
            self.assertEqual(self.upload(self.owner, scope="course").status_code, 422)
            self.assertEqual(self.upload(self.owner, topic=None, scope="topic").status_code, 422)
            self.assertEqual(self.upload(self.owner, topic=None, scope="invalid").status_code, 422)
            self.assertEqual(self.upload(self.headers("FAC-2", "faculty"), topic=None, scope="course").status_code, 403)
            self.db.courses.items[0]["topics"].append("__course_wide__")
            self.assertEqual(self.upload(self.owner, topic=None, scope="course").status_code, 409)
            self.assertEqual(self.upload(self.owner, topic="__course_wide__").status_code, 422)
            self.db.courses.items[0]["topics"].remove("__course_wide__")
            self.db.course_documents.items.append({"_id": "legacy", "course_id": "CRS-1", "topic_id": "__course_wide__"})
            self.assertEqual(self.upload(self.owner, topic=None, scope="course").status_code, 409)
            rag.assert_not_awaited()

    def test_unauthorized_and_wrong_course_documents_never_call_rag(self):
        self.db.course_documents.items.append({"_id": "other", "course_id": "CRS-OTHER"})
        with patch.object(documents, "rag_request", new_callable=AsyncMock) as rag:
            for headers in ({}, self.headers("STU-1", "student"), self.headers("FAC-2", "faculty")):
                self.assertIn(self.upload(headers).status_code, (401, 403))
            response = self.client.get("/api/v1/courses/CRS-1/documents/other/status", headers=self.owner)
            self.assertEqual(response.status_code, 404)
            rag.assert_not_awaited()

    def test_invalid_inputs_are_not_sent_to_rag(self):
        with patch.object(documents, "rag_request", new_callable=AsyncMock) as rag:
            self.assertEqual(self.upload(self.owner, topic="Other").status_code, 422)
            self.assertEqual(self.upload(self.owner, content=b"not a pdf").status_code, 400)
            self.assertEqual(self.upload(self.owner, content=b"%PDF-" + b"x" * documents.MAX_PDF_SIZE).status_code, 413)
            rag.assert_not_awaited()

    def test_upstream_errors_are_reported(self):
        with patch.object(documents, "rag_request", new_callable=AsyncMock, side_effect=documents.HTTPException(503, "RAG unavailable")):
            response = self.upload(self.owner)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["detail"], "RAG unavailable")
            self.assertEqual(self.db.course_documents.items, [])

    def test_upstream_request_uses_backend_key_and_multipart_fields(self):
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(202, json={"document_id": "doc-1", "status": "QUEUED"})

        transport = httpx.MockTransport(respond)
        client_class = httpx.AsyncClient
        with patch.dict("os.environ", {"LMS_INGEST_API_KEY": "test-key"}), patch.object(
            documents.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=transport, **kwargs)
        ):
            self.assertEqual(self.upload(self.owner).status_code, 202)
        self.assertEqual(requests[0].headers["X-API-Key"], "test-key")
        self.assertEqual(str(requests[0].url), "http://127.0.0.1:8001/academic/ingest")
        self.assertIn(b'name="course_id"\r\n\r\nCRS-1', requests[0].content)
        self.assertIn(b'name="topic_id"\r\n\r\nStacks', requests[0].content)
        self.assertIn(b"%PDF-1.4 example", requests[0].content)

    def test_tracking_failure_reports_that_document_was_queued(self):
        self.db.course_documents.insert_one = AsyncMock(side_effect=PyMongoError("database down"))
        with patch.object(documents, "rag_request", new_callable=AsyncMock, return_value={"document_id": "doc-1", "status": "QUEUED"}):
            with self.assertLogs(documents.logger, level="ERROR"):
                response = self.upload(self.owner)
        self.assertEqual(response.status_code, 500)
        self.assertIn("queued as doc-1", response.json()["detail"])
