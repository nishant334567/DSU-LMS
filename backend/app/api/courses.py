from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from app.api.auth import decode_app_token
from app.departments import normalize_department
from app.mongodb import db

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])
COURSE_WIDE_TOPIC_ID = "__course_wide__"


class CoursePayload(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    semester: int = Field(ge=1)
    credits: int = Field(default=3, gt=0)
    topics: list[str] = Field(min_length=1)

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        return normalize_department(value)


def _clean_topics(raw_topics: list[str]) -> list[str]:
    topics = [topic.strip() for topic in raw_topics if topic.strip()]
    if not topics:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one non-empty topic",
        )
    if COURSE_WIDE_TOPIC_ID in topics:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="This topic name is reserved for course-wide documents",
        )
    return topics


@router.get("")
async def list_courses(
    faculty_id: str | None = None,
    department: str | None = None,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if faculty_id:
        query["faculty_id"] = faculty_id
    if department:
        query["department"] = normalize_department(department)
    return await db.courses.find(query).to_list(None)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_course(
    body: CoursePayload,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    claims = decode_app_token(authorization)
    if claims.get("role") != "faculty":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only faculty can create courses",
        )

    course = {
        "_id": f"CRS-{uuid4().hex[:8].upper()}",
        "code": body.code.strip().upper(),
        "name": body.name.strip(),
        "department": body.department,
        "semester": body.semester,
        "credits": body.credits,
        "faculty_id": claims["user_id"],
        "topics": _clean_topics(body.topics),
    }
    await db.courses.insert_one(course)
    return course


@router.put("/{course_id}")
async def update_course(
    course_id: str,
    body: CoursePayload,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    claims = decode_app_token(authorization)
    if claims.get("role") != "faculty":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only faculty can edit courses",
        )

    existing = await db.courses.find_one({"_id": course_id})
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found",
        )
    if existing.get("faculty_id") != claims["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own courses",
        )

    updates = {
        "code": body.code.strip().upper(),
        "name": body.name.strip(),
        "department": body.department,
        "semester": body.semester,
        "credits": body.credits,
        "topics": _clean_topics(body.topics),
    }
    await db.courses.update_one({"_id": course_id}, {"$set": updates})
    return {**existing, **updates}
