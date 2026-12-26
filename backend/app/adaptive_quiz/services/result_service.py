"""Saved quiz results and per-student topic progress.

A finished session is stored once in quiz_results with the session ID as its
key, so a retried completion never creates a duplicate. Progress combines each
topic's stored BKT mastery with the latest result and attempt count, for one
student across courses or for a whole class in one course.
"""

from datetime import datetime, timezone
from typing import Any

from app.adaptive_quiz.policy import mastery_level
from app.adaptive_quiz.services.bkt_service import COLLECTION as MASTERY_COLLECTION
from app.mongodb import db

_results = db.quiz_results


async def ensure_indexes() -> None:
    """Index results for the latest-result lookups dashboards make."""
    await _results.create_index([("student_id", 1), ("course_id", 1), ("topic", 1), ("completed_at", -1)])
    await _results.create_index([("course_id", 1), ("topic", 1)])


async def save_result(state: dict[str, Any]) -> None:
    """Store a completed session's score and mastery, once per session."""
    await _results.update_one(
        {"_id": state["session_id"]},
        {"$setOnInsert": {
            "student_id": state["student_id"],
            "course_id": state["course_id"],
            "topic": state["topic_id"],
            "correct_answers": state.get("correct_answer_count", 0),
            "total_questions": state.get("question_count", 0),
            "initial_mastery": state.get("initial_mastery"),
            "final_mastery": state.get("mastery_probability"),
            "completed_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )


async def student_progress(student_id: str, courses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return one row per course topic with mastery, latest result and attempt count."""
    topics = [topic for course in courses for topic in course.get("topics", [])]
    mastery = await _mastery_docs([student_id], topics)
    latest = await latest_results({"student_id": student_id, "course_id": {"$in": [c["_id"] for c in courses]}})
    return [
        topic_progress(course, topic, mastery.get((student_id, topic)), latest.get((student_id, course["_id"], topic)))
        for course in courses
        for topic in course.get("topics", [])
    ]


async def class_progress(course: dict[str, Any], student_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Return each student's per-topic progress rows for one course."""
    topics = course.get("topics", [])
    mastery = await _mastery_docs(student_ids, topics)
    latest = await latest_results({"student_id": {"$in": student_ids}, "course_id": course["_id"]})
    return {
        student_id: [
            topic_progress(course, topic, mastery.get((student_id, topic)), latest.get((student_id, course["_id"], topic)))
            for topic in topics
        ]
        for student_id in student_ids
    }


async def latest_results(match: dict[str, Any]) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Return the latest result and attempt count per (student, course, topic) for a filter."""
    rows = await _results.aggregate([
        {"$match": match},
        {"$sort": {"completed_at": -1}},
        {"$group": {
            "_id": {"student_id": "$student_id", "course_id": "$course_id", "topic": "$topic"},
            "latest": {"$first": "$$ROOT"},
            "attempts": {"$sum": 1},
        }},
    ])
    return {
        (row["_id"]["student_id"], row["_id"]["course_id"], row["_id"]["topic"]): {**row["latest"], "attempts": row["attempts"]}
        async for row in rows
    }


def topic_progress(
    course: dict[str, Any], topic: str, mastery: dict[str, Any] | None, latest: dict[str, Any] | None
) -> dict[str, Any]:
    """Shape one topic's progress for the API, with nulls where the student has no data."""
    has_answers = bool(mastery and mastery.get("answers_count"))
    p_known = mastery["p_known"] if has_answers else None
    return {
        "course_id": course["_id"],
        "course_name": course.get("name"),
        "topic": topic,
        "mastery": p_known,
        "level": mastery_level(p_known) if p_known is not None else None,
        "answers_count": mastery.get("answers_count", 0) if mastery else 0,
        "attempts": latest["attempts"] if latest else 0,
        "latest_result": None if latest is None else {
            "correct_answers": latest["correct_answers"],
            "total_questions": latest["total_questions"],
            "initial_mastery": latest.get("initial_mastery"),
            "final_mastery": latest.get("final_mastery"),
            "completed_at": latest["completed_at"],
        },
    }


async def _mastery_docs(student_ids: list[str], topics: list[str]) -> dict[tuple[str, str], dict[str, Any]]:
    """Return stored BKT mastery keyed by (student, topic)."""
    cursor = db[MASTERY_COLLECTION].find({"student_id": {"$in": student_ids}, "topic_id": {"$in": topics}})
    return {(doc["student_id"], doc["topic_id"]): doc async for doc in cursor}
