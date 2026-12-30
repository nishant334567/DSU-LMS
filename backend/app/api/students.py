"""Student dashboard and quiz progress API."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Header

from app.access import department_courses, require_student
from app.adaptive_quiz.services.result_service import student_progress
from app.api.auth import require_session
from app.mongodb import db

router = APIRouter(prefix="/api/v1/students", tags=["students"])
RECENT_ACTIVITY_LIMIT = 5


@router.get("/{student_id}/quiz-progress")
async def get_quiz_progress(student_id: str, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Return the signed-in student's mastery and latest quiz result for every course topic."""
    require_session(authorization, "student", student_id)
    student = await require_student(student_id)
    return await student_progress(student_id, await department_courses(student))


@router.get("/{student_id}/dashboard")
async def get_student_dashboard(student_id: str) -> dict[str, Any]:
    """Return a student's profile, courses, attendance, results, upcoming assessments and activity."""
    student = await require_student(student_id)
    courses = await department_courses(student)
    course_names = {course["_id"]: course["name"] for course in courses}
    in_courses = {"course_id": {"$in": list(course_names)}}
    assessments = await db.assessments.find(in_courses).to_list(None)
    return {
        "student": student,
        "enrolled_courses": courses,
        "overall_attendance_percentage": await _attendance_percentage({"student_id": student_id, **in_courses}),
        "course_performance": await _course_performance({"student_id": student_id, **in_courses}, courses, assessments),
        "upcoming_assessments": _upcoming_assessments(assessments, course_names),
        "recent_learning_activity": await _recent_activity(student_id, course_names),
    }


def _percentage(part: float, whole: float) -> float | None:
    """Return part of whole as a percentage, or None when there is nothing to measure."""
    return round(part / whole * 100, 2) if whole else None


async def _attendance_percentage(query: dict[str, Any]) -> float | None:
    """Return the share of matching attendance records marked present."""
    records = await db.attendance.find(query).to_list(None)
    return _percentage(sum(record.get("status") == "present" for record in records), len(records))


async def _course_performance(
    query: dict[str, Any], courses: list[dict[str, Any]], assessments: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Return each course's total marks and its published assessment results."""
    results = await db.assessment_results.find({**query, "result_status": "published"}).to_list(None)
    assessments_by_id = {assessment["_id"]: assessment for assessment in assessments}
    performance = []
    for course in courses:
        course_results = [result for result in results if result["course_id"] == course["_id"]]
        marks_obtained = sum(result["marks_obtained"] for result in course_results)
        max_marks = sum(result["max_marks"] for result in course_results)
        performance.append({
            "course_id": course["_id"],
            "course_name": course["name"],
            "marks_obtained": marks_obtained,
            "max_marks": max_marks,
            "percentage": _percentage(marks_obtained, max_marks),
            "assessments": [
                {
                    **{key: assessments_by_id[result["assessment_id"]][key] for key in ("title", "type")},
                    **{key: result[key] for key in ("assessment_id", "marks_obtained", "max_marks", "percentage")},
                }
                for result in course_results
            ],
        })
    return performance


def _upcoming_assessments(assessments: list[dict[str, Any]], course_names: dict[str, str]) -> list[dict[str, Any]]:
    """Return assessments still ahead, soonest first, using the naive UTC dates MongoDB returns."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    upcoming = []
    for assessment in assessments:
        date_field = "due_at" if "due_at" in assessment else "scheduled_at"
        date = assessment.get(date_field)
        if date and date > now:
            upcoming.append((date, {
                "assessment_id": assessment["_id"],
                "title": assessment["title"],
                "type": assessment["type"],
                "course_id": assessment["course_id"],
                "course_name": course_names[assessment["course_id"]],
                date_field: date,
            }))
    return [assessment for _, assessment in sorted(upcoming, key=lambda item: item[0])]


async def _recent_activity(student_id: str, course_names: dict[str, str]) -> list[dict[str, Any]]:
    """Return the student's latest learning events with their course and resource names."""
    events = await (
        db.activity_events.find({"student_id": student_id}).sort("timestamp", -1).to_list(RECENT_ACTIVITY_LIMIT)
    )
    resources = db.learning_resources.find({"_id": {"$in": [event["resource_id"] for event in events]}}, {"title": 1})
    titles = {resource["_id"]: resource.get("title") async for resource in resources}
    return [
        {
            "event_id": event["_id"],
            "course_name": course_names.get(event["course_id"]),
            "resource_title": titles.get(event["resource_id"]),
            **{key: event[key] for key in ("event_type", "course_id", "resource_id", "duration_seconds", "timestamp")},
        }
        for event in events
    ]
