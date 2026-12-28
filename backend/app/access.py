"""Course access by department, used until real enrollment exists.

A student can use a course's quizzes and tutor when their department matches
the course's department, compared without regard to case.
"""

import re
from typing import Any

from fastapi import HTTPException, status

from app.mongodb import db


def department_filter(department: str | None) -> dict[str, Any] | None:
    """Return a case-insensitive MongoDB filter on department, or None if it is blank."""
    department = (department or "").strip()
    if not department:
        return None
    return {"department": {"$regex": f"^{re.escape(department)}$", "$options": "i"}}


async def require_student(student_id: str) -> dict[str, Any]:
    """Return the student, or raise 404."""
    student = await db.students.find_one({"_id": student_id})
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return student


async def department_courses(student: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the courses a student can access: those in their department."""
    query = department_filter(student.get("department"))
    return [] if query is None else await db.courses.find(query).to_list(None)


async def authorized_course(student_id: str, course_id: str) -> dict[str, Any]:
    """Return the course if the student may use it; raise 404 or 403 otherwise."""
    student = await require_student(student_id)
    course = await db.courses.find_one({"_id": course_id})
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    student_dept = (student.get("department") or "").strip().lower()
    course_dept = (course.get("department") or "").strip().lower()
    if not student_dept or student_dept != course_dept:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Course does not belong to student's department")
    return course


async def authorized_topic(student_id: str, course_id: str, topic: str) -> dict[str, Any]:
    """Return the course if the student may use it and the topic belongs to it."""
    course = await authorized_course(student_id, course_id)
    if topic not in (course.get("topics") or []):
        raise HTTPException(status_code=422, detail="Topic is not part of this course")
    return course
