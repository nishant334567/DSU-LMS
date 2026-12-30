"""Course API: list courses, and let faculty create and edit their own."""

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from app.api.auth import require_session
from app.departments import normalize_department
from app.mongodb import db
from app.rag import COURSE_WIDE_TOPIC_ID

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


class CoursePayload(BaseModel):
    """The course fields faculty can set."""

    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    semester: int = Field(ge=1)
    credits: int = Field(default=3, gt=0)
    topics: list[str] = Field(min_length=1)

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        """Use the department's canonical spelling."""
        return normalize_department(value)


async def require_course_owner(course_id: str, authorization: str | None) -> dict[str, Any]:
    """Return the course if the signed-in faculty member owns it; raise 403 or 404 otherwise."""
    faculty_id = require_session(authorization, "faculty")["user_id"]
    course = await db.courses.find_one({"_id": course_id})
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.get("faculty_id") != faculty_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only manage your own courses")
    return course


def _course_fields(body: CoursePayload) -> dict[str, Any]:
    """Return the cleaned fields to store, or raise 422 if the topics are unusable."""
    topics = [topic.strip() for topic in body.topics if topic.strip()]
    if not topics:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Provide at least one non-empty topic"
        )
    if COURSE_WIDE_TOPIC_ID in topics:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="This topic name is reserved for course-wide documents",
        )
    return {**body.model_dump(), "code": body.code.strip().upper(), "name": body.name.strip(), "topics": topics}


@router.get("")
async def list_courses(faculty_id: str | None = None, department: str | None = None) -> list[dict[str, Any]]:
    """Return all courses, optionally of one faculty member or department."""
    query: dict[str, Any] = {}
    if faculty_id:
        query["faculty_id"] = faculty_id
    if department:
        query["department"] = normalize_department(department)
    return await db.courses.find(query).to_list(None)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_course(body: CoursePayload, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Create a course owned by the signed-in faculty member."""
    faculty_id = require_session(authorization, "faculty")["user_id"]
    course = {"_id": f"CRS-{uuid4().hex[:8].upper()}", **_course_fields(body), "faculty_id": faculty_id}
    await db.courses.insert_one(course)
    return course


@router.put("/{course_id}")
async def update_course(
    course_id: str, body: CoursePayload, authorization: str | None = Header(default=None)
) -> dict[str, Any]:
    """Update one of the signed-in faculty member's courses."""
    course = await require_course_owner(course_id, authorization)
    updates = _course_fields(body)
    await db.courses.update_one({"_id": course_id}, {"$set": updates})
    return {**course, **updates}
