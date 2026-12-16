import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import auth, courses, quiz, students


class FakeCursor:
    def __init__(self, items):
        self.items = list(items)

    def sort(self, key, direction):
        return self

    def limit(self, n):
        return self

    async def to_list(self, length):
        return self.items if length is None else self.items[:length]


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    async def find_one(self, query, projection=None):
        for doc in self.docs:
            if "_id" in query and doc.get("_id") == query["_id"]:
                return doc
        return None

    def find(self, query=None, projection=None):
        query = query or {}
        matched = []
        for doc in self.docs:
            ok = True
            for k, v in query.items():
                if isinstance(v, dict) and "$regex" in v:
                    pattern = v["$regex"].strip("^$")
                    if (doc.get(k) or "").lower() != pattern.lower():
                        ok = False
                elif isinstance(v, dict) and "$in" in v:
                    if doc.get(k) not in v["$in"]:
                        ok = False
                elif doc.get(k) != v:
                    ok = False
            if ok:
                matched.append(doc)
        return FakeCursor(matched)

    async def insert_one(self, doc):
        self.docs.append(doc)

    async def update_one(self, query, update):
        doc = await self.find_one(query)
        if doc and "$set" in update:
            doc.update(update["$set"])


class CourseAndDepartmentTests(unittest.TestCase):
    def test_faculty_can_create_course_and_student_is_rejected(self):
        fake_db = SimpleNamespace(courses=FakeCollection())
        app = FastAPI()
        app.include_router(courses.router)
        client = TestClient(app)

        faculty_token = auth.create_app_token(
            {"purpose": "session", "user_id": "FAC-1", "role": "faculty"}, 3600
        )
        student_token = auth.create_app_token(
            {"purpose": "session", "user_id": "STU-1", "role": "student"}, 3600
        )

        with patch.object(courses, "db", fake_db):
            denied = client.post(
                "/api/v1/courses",
                headers={"Authorization": f"Bearer {student_token}"},
                json={
                    "code": "CSE101",
                    "name": "Intro",
                    "department": "CSE",
                    "semester": 1,
                    "credits": 3,
                    "topics": ["Basics"],
                },
            )
            self.assertEqual(denied.status_code, 403)

            created = client.post(
                "/api/v1/courses",
                headers={"Authorization": f"Bearer {faculty_token}"},
                json={
                    "code": "cse301",
                    "name": "Machine Learning",
                    "department": "CSE",
                    "semester": 5,
                    "credits": 4,
                    "topics": ["Regression", "Trees"],
                },
            )
            self.assertEqual(created.status_code, 201)
            body = created.json()
            self.assertEqual(body["code"], "CSE301")
            self.assertEqual(body["faculty_id"], "FAC-1")
            self.assertEqual(len(fake_db.courses.docs), 1)

            invalid_dept = client.post(
                "/api/v1/courses",
                headers={"Authorization": f"Bearer {faculty_token}"},
                json={
                    "code": "XYZ101",
                    "name": "Unknown",
                    "department": "UNKNOWN",
                    "semester": 1,
                    "credits": 3,
                    "topics": ["Basics"],
                },
            )
            self.assertEqual(invalid_dept.status_code, 422)

            reserved_topic = client.post(
                "/api/v1/courses",
                headers={"Authorization": f"Bearer {faculty_token}"},
                json={
                    "code": "CSE100",
                    "name": "Intro",
                    "department": "CSE",
                    "semester": 1,
                    "topics": ["__course_wide__"],
                },
            )
            self.assertEqual(reserved_topic.status_code, 422)

            updated = client.put(
                f"/api/v1/courses/{body['_id']}",
                headers={"Authorization": f"Bearer {faculty_token}"},
                json={
                    "code": "cse302",
                    "name": "Deep Learning",
                    "department": "ai & ds",
                    "semester": 6,
                    "credits": 4,
                    "topics": ["CNNs"],
                },
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["code"], "CSE302")
            self.assertEqual(updated.json()["department"], "AI & DS")

            other_faculty = auth.create_app_token(
                {"purpose": "session", "user_id": "FAC-2", "role": "faculty"}, 3600
            )
            forbidden_edit = client.put(
                f"/api/v1/courses/{body['_id']}",
                headers={"Authorization": f"Bearer {other_faculty}"},
                json={
                    "code": "CSE302",
                    "name": "Hijack",
                    "department": "CSE",
                    "semester": 6,
                    "credits": 4,
                    "topics": ["CNNs"],
                },
            )
            self.assertEqual(forbidden_edit.status_code, 403)

    def test_student_dashboard_and_quiz_are_scoped_to_student_department(self):
        fake_db = SimpleNamespace(
            students=FakeCollection(
                [{"_id": "STU-CSE", "name": "Ada", "department": "CSE"}]
            ),
            courses=FakeCollection(
                [
                    {
                        "_id": "CRS-CSE",
                        "code": "CSE301",
                        "name": "ML",
                        "department": "cse",
                        "topics": ["Regression"],
                    },
                    {
                        "_id": "CRS-ECE",
                        "code": "ECE201",
                        "name": "Signals",
                        "department": "ECE",
                        "topics": ["Fourier"],
                    },
                ]
            ),
            attendance=FakeCollection(),
            assessments=FakeCollection(),
            assessment_results=FakeCollection(),
            learning_resources=FakeCollection(),
            activity_events=FakeCollection(),
        )
        app = FastAPI()
        app.include_router(students.router)
        app.include_router(quiz.router)
        client = TestClient(app)

        with patch.object(students, "db", fake_db), patch.object(quiz, "db", fake_db):
            dash = client.get("/api/v1/students/STU-CSE/dashboard")
            self.assertEqual(dash.status_code, 200)
            courses_seen = dash.json()["enrolled_courses"]
            self.assertEqual([c["_id"] for c in courses_seen], ["CRS-CSE"])

            quiz_res = client.post(
                "/api/v1/quiz/sessions",
                json={
                    "student_id": "STU-CSE",
                    "course_id": "CRS-ECE",
                    "topic": "Fourier",
                    "maximum_questions": 5,
                },
            )
            self.assertEqual(quiz_res.status_code, 403)
