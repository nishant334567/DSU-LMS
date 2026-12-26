"""Faculty class analytics: the concept mastery heatmap for a course.

Shows every student in the course against every topic, coloured by BKT
mastery level and grouped by tier, plus a per-topic summary of how much of the
class is still getting started (product guide, section 3.2).
"""

from statistics import mean
from typing import Any

from fastapi import APIRouter, Header

from app.access import department_filter
from app.adaptive_quiz.policy import MasteryLevel, mastery_level
from app.adaptive_quiz.services.result_service import class_progress
from app.api.documents import require_course_owner
from app.mongodb import db

router = APIRouter(prefix="/api/v1/courses", tags=["class analytics"])
TIER_ORDER: tuple[MasteryLevel | None, ...] = ("beginning", "developing", "proficient", None)


@router.get("/{course_id}/mastery-heatmap")
async def mastery_heatmap(course_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Return students x topics mastery for the course owner, with tiers and topic summaries."""
    course = await require_course_owner(course_id, authorization)
    students = await _course_students(course)
    progress = await class_progress(course, [student["_id"] for student in students])
    rows = sorted(
        (_student_row(student, progress[student["_id"]]) for student in students),
        key=lambda row: (TIER_ORDER.index(row["tier"]), row["name"].lower()),
    )
    return {
        "course_id": course_id,
        "course_name": course.get("name"),
        "topics": course.get("topics", []),
        "students": rows,
        "topic_summary": [_topic_summary(topic, i, rows) for i, topic in enumerate(course.get("topics", []))],
    }


async def _course_students(course: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the students who can take this course's quizzes: those in its department."""
    query = department_filter(course.get("department"))
    return [] if query is None else await db.students.find(query, {"name": 1}).to_list(None)


def _student_row(student: dict[str, Any], cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Build one heatmap row; the tier comes from the student's average over started topics."""
    started = [cell["mastery"] for cell in cells if cell["mastery"] is not None]
    average = mean(started) if started else None
    return {
        "student_id": student["_id"],
        "name": student.get("name") or student["_id"],
        "average": average,
        "tier": mastery_level(average) if average is not None else None,
        "cells": [
            {key: cell[key] for key in ("topic", "mastery", "level", "attempts", "latest_result")}
            for cell in cells
        ],
    }


def _topic_summary(topic: str, index: int, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarise one topic column: average mastery and share of started students still beginning."""
    started = [row["cells"][index] for row in rows if row["cells"][index]["mastery"] is not None]
    beginning = sum(cell["level"] == "beginning" for cell in started)
    return {
        "topic": topic,
        "students_started": len(started),
        "average": mean(cell["mastery"] for cell in started) if started else None,
        "beginning_share": beginning / len(started) if started else None,
    }
