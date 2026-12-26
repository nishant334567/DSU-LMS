"""Student dashboard and quiz progress API."""

import re
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Header, HTTPException

from app.adaptive_quiz.services.result_service import student_progress
from app.api.auth import require_session
from app.mongodb import db


router = APIRouter(prefix="/api/v1/students", tags=["students"])


async def department_courses(student: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the courses a student can access: those in their department."""
    department = (student.get("department") or "").strip()
    if not department:
        return []
    return await db.courses.find(
        {"department": {"$regex": f"^{re.escape(department)}$", "$options": "i"}}
    ).to_list(None)


@router.get("/{student_id}/quiz-progress")
async def get_quiz_progress(student_id: str, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Return the signed-in student's mastery and latest quiz result for every course topic."""
    require_session(authorization, "student", student_id)
    student = await db.students.find_one({"_id": student_id})
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return await student_progress(student_id, await department_courses(student))


@router.get("/{student_id}/dashboard")
async def get_student_dashboard(student_id: str) -> Dict[str, Any]:
    student = await db.students.find_one({"_id": student_id})
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    enrolled_courses = await department_courses(student)
    course_ids = [course["_id"] for course in enrolled_courses]
    course_names = {course["_id"]: course["name"] for course in enrolled_courses}

    attendance = await db.attendance.find(
        {"student_id": student_id, "course_id": {"$in": course_ids}}
    ).to_list(None)
    attendance_percentage = (
        round(
            sum(record.get("status") == "present" for record in attendance)
            / len(attendance)
            * 100,
            2,
        )
        if attendance
        else None
    )

    assessments = await db.assessments.find(
        {"course_id": {"$in": course_ids}}
    ).to_list(None)
    assessments_by_id = {assessment["_id"]: assessment for assessment in assessments}
    results = await db.assessment_results.find(
        {
            "student_id": student_id,
            "result_status": "published",
            "course_id": {"$in": course_ids},
        }
    ).to_list(None)
    course_performance = []
    for course in enrolled_courses:
        course_results = [
            result for result in results if result["course_id"] == course["_id"]
        ]
        total_marks = sum(result["marks_obtained"] for result in course_results)
        max_marks = sum(result["max_marks"] for result in course_results)
        course_performance.append(
            {
                "course_id": course["_id"],
                "course_name": course["name"],
                "marks_obtained": total_marks,
                "max_marks": max_marks,
                "percentage": (
                    round(total_marks / max_marks * 100, 2) if max_marks else None
                ),
                "assessments": [
                    {
                        "assessment_id": result["assessment_id"],
                        "title": assessments_by_id[result["assessment_id"]]["title"],
                        "type": assessments_by_id[result["assessment_id"]]["type"],
                        "marks_obtained": result["marks_obtained"],
                        "max_marks": result["max_marks"],
                        "percentage": result["percentage"],
                    }
                    for result in course_results
                ],
            }
        )

    # MongoDB datetimes are stored and returned as naive UTC.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    upcoming_assessments = []
    for assessment in assessments:
        course_id = assessment.get("course_id")
        date_field = "due_at" if "due_at" in assessment else "scheduled_at"
        date_value = assessment.get(date_field)
        if course_id in course_names and date_value and date_value > now:
            upcoming_assessments.append(
                {
                    "assessment_id": assessment["_id"],
                    "title": assessment["title"],
                    "type": assessment["type"],
                    "course_id": course_id,
                    "course_name": course_names[course_id],
                    date_field: date_value,
                }
            )
    upcoming_assessments.sort(
        key=lambda assessment: assessment.get("due_at", assessment.get("scheduled_at"))
    )

    resources = {
        resource["_id"]: resource
        for resource in await db.learning_resources.find(
            {}, {"title": 1}
        ).to_list(None)
    }
    recent_activity = (
        await db.activity_events.find({"student_id": student_id})
        .sort("timestamp", -1)
        .limit(5)
        .to_list(None)
    )

    return {
        "student": student,
        "enrolled_courses": enrolled_courses,
        "overall_attendance_percentage": attendance_percentage,
        "course_performance": course_performance,
        "upcoming_assessments": upcoming_assessments,
        "recent_learning_activity": [
            {
                "event_id": event["_id"],
                "event_type": event["event_type"],
                "course_id": event["course_id"],
                "course_name": course_names.get(event["course_id"]),
                "resource_id": event["resource_id"],
                "resource_title": resources.get(event["resource_id"], {}).get("title"),
                "duration_seconds": event["duration_seconds"],
                "timestamp": event["timestamp"],
            }
            for event in recent_activity
        ],
    }
