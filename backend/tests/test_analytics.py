"""Tests for the faculty concept mastery heatmap."""

from app.mongodb import db
from tests.conftest import COURSE_ID, FACULTY_ID, TOPIC, app_client


async def _seed_class():
    await db.courses.update_one({"_id": COURSE_ID}, {"$set": {"topics": [TOPIC, "RAG"]}})
    await db.students.insert_many([
        {"_id": "S-A", "name": "Asha", "department": "CSE"},
        {"_id": "S-B", "name": "Bilal", "department": "cse"},
        {"_id": "S-C", "name": "Chen", "department": "cse"},
        {"_id": "S-X", "name": "Other dept", "department": "ece"},
    ])
    await db.student_topic_mastery.insert_many([
        {"student_id": "S-A", "topic_id": TOPIC, "p_known": 0.9, "answers_count": 5},
        {"student_id": "S-A", "topic_id": "RAG", "p_known": 0.8, "answers_count": 5},
        {"student_id": "S-B", "topic_id": TOPIC, "p_known": 0.2, "answers_count": 5},
        {"student_id": "S-C", "topic_id": TOPIC, "p_known": 0.2, "answers_count": 0},  # opened, never answered
    ])


async def test_heatmap_groups_students_and_summarises_topics(course):
    await _seed_class()
    async with app_client("faculty", FACULTY_ID) as http:
        body = (await http.get(f"/api/v1/courses/{COURSE_ID}/mastery-heatmap")).json()

    assert body["topics"] == [TOPIC, "RAG"]
    assert [(row["name"], row["tier"]) for row in body["students"]] == [
        ("Bilal", "beginning"), ("Asha", "proficient"), ("Chen", None),
    ]
    asha = body["students"][1]
    assert [cell["level"] for cell in asha["cells"]] == ["proficient", "proficient"]
    prompting, rag = body["topic_summary"]
    assert prompting["students_started"] == 2 and prompting["beginning_share"] == 0.5
    assert rag["students_started"] == 1 and rag["beginning_share"] == 0.0


async def test_heatmap_is_only_for_the_course_owner(course):
    async with app_client("faculty", "SOMEONE-ELSE") as http:
        response = await http.get(f"/api/v1/courses/{COURSE_ID}/mastery-heatmap")
    assert response.status_code == 403
