import asyncio
import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel, Field, field_validator

from app.departments import normalize_department
from app.mongodb import db

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

SESSION_TTL_SECONDS = 60 * 60 * 24 * 7
ONBOARDING_TTL_SECONDS = 60 * 30


def _auth_secret() -> bytes:
    return os.getenv("AUTH_SECRET", "lena-dev-secret").encode("utf-8")


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def create_app_token(payload: dict[str, Any], ttl_seconds: int) -> str:
    body = {**payload, "exp": int(time.time()) + ttl_seconds}
    encoded = _b64_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_auth_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64_encode(sig)}"


def decode_app_token(authorization: str | None) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )
    token = authorization.removeprefix("Bearer ").strip()
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected = hmac.new(_auth_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64_decode(sig_b64), expected):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64_decode(encoded).decode("utf-8"))
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token",
        ) from error

    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    return payload


def require_session(authorization: str | None, role: str, user_id: str | None = None) -> dict[str, Any]:
    """Return the caller's session claims, or raise 403 unless they have this role and user ID."""
    claims = decode_app_token(authorization)
    if (
        claims.get("purpose") != "session"
        or claims.get("role") != role
        or (user_id is not None and claims.get("user_id") != user_id)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"This needs your own {role} session")
    return claims


def verify_google_id_token(token: str) -> dict[str, Any]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_CLIENT_ID is not configured on the server",
        )
    try:
        info = google_id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            client_id,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google sign-in token",
        ) from error

    if not info.get("email_verified"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google email is not verified",
        )
    return info


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=1)


class CompleteProfileRequest(BaseModel):
    role: Literal["student", "faculty"]
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    program: str | None = None
    semester: int | None = Field(default=None, ge=1)
    section: str = "A"
    phone: str = "N/A"
    academic_year: str = "2026-27"
    campus: str = "Main"
    designation: str | None = None

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        return normalize_department(value)


async def _find_user_by_google(google_sub: str, email: str) -> tuple[str, dict[str, Any]] | tuple[None, None]:
    query = {"$or": [{"google_sub": google_sub}, {"email": email}]}
    student = await db.students.find_one(query)
    if student is not None:
        return "student", student
    faculty = await db.faculty.find_one(query)
    if faculty is not None:
        return "faculty", faculty
    return None, None


@router.post("/google")
async def sign_in_with_google(body: GoogleAuthRequest) -> dict[str, Any]:
    info = await asyncio.to_thread(verify_google_id_token, body.id_token)
    google_sub = info["sub"]
    email = info["email"]
    name = info.get("name") or email.split("@")[0]

    role, profile = await _find_user_by_google(google_sub, email)
    if profile is not None and role is not None:
        if not profile.get("google_sub"):
            collection = db.students if role == "student" else db.faculty
            await collection.update_one(
                {"_id": profile["_id"]},
                {"$set": {"google_sub": google_sub}},
            )
            profile["google_sub"] = google_sub
        token = create_app_token(
            {"purpose": "session", "user_id": profile["_id"], "role": role},
            SESSION_TTL_SECONDS,
        )
        return {
            "token": token,
            "needs_profile": False,
            "role": role,
            "profile": profile,
        }

    onboarding_token = create_app_token(
        {"purpose": "onboarding", "google_sub": google_sub, "email": email, "name": name},
        ONBOARDING_TTL_SECONDS,
    )
    return {
        "token": onboarding_token,
        "needs_profile": True,
        "email": email,
        "name": name,
    }


@router.post("/profile", status_code=status.HTTP_201_CREATED)
async def complete_profile(
    body: CompleteProfileRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    claims = decode_app_token(authorization)
    if claims.get("purpose") != "onboarding":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Profile is already completed or token is invalid for onboarding",
        )

    google_sub = claims["google_sub"]
    email = claims["email"]
    existing_role, _ = await _find_user_by_google(google_sub, email)
    if existing_role is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A profile already exists for this Google account",
        )

    if body.role == "student":
        if not body.program or not body.program.strip() or body.semester is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Students must provide program and semester",
            )
        profile = {
            "_id": f"STU-{uuid4().hex[:8].upper()}",
            "google_sub": google_sub,
            "name": body.name.strip(),
            "email": email,
            "phone": body.phone.strip() or "N/A",
            "department": body.department.strip(),
            "program": body.program.strip(),
            "semester": body.semester,
            "section": body.section.strip() or "A",
            "academic_year": body.academic_year.strip() or "2026-27",
            "campus": body.campus.strip() or "Main",
            "status": "active",
        }
        await db.students.insert_one(profile)
    else:
        if not body.designation or not body.designation.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Faculty must provide a designation",
            )
        profile = {
            "_id": f"FAC-{uuid4().hex[:8].upper()}",
            "google_sub": google_sub,
            "name": body.name.strip(),
            "email": email,
            "department": body.department.strip(),
            "designation": body.designation.strip(),
            "status": "active",
        }
        await db.faculty.insert_one(profile)

    token = create_app_token(
        {"purpose": "session", "user_id": profile["_id"], "role": body.role},
        SESSION_TTL_SECONDS,
    )
    return {
        "token": token,
        "needs_profile": False,
        "role": body.role,
        "profile": profile,
    }


@router.get("/me")
async def get_current_user(
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    claims = decode_app_token(authorization)
    if claims.get("purpose") == "onboarding":
        return {
            "needs_profile": True,
            "email": claims["email"],
            "name": claims.get("name", ""),
        }

    role = claims.get("role")
    user_id = claims.get("user_id")
    collection = db.students if role == "student" else db.faculty
    profile = await collection.find_one({"_id": user_id})
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )
    return {
        "needs_profile": False,
        "role": role,
        "profile": profile,
    }
