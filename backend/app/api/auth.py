"""Google sign-in, profile setup and signed session tokens."""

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
from pymongo.asynchronous.collection import AsyncCollection

from app.departments import normalize_department
from app.mongodb import db

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

SESSION_TTL_SECONDS = 60 * 60 * 24 * 7
ONBOARDING_TTL_SECONDS = 60 * 30


def _b64_encode(data: bytes) -> str:
    """Encode bytes as unpadded URL-safe base64."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64_decode(value: str) -> bytes:
    """Decode unpadded URL-safe base64."""
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _sign(encoded: str) -> bytes:
    """Return the HMAC signature of an encoded token body."""
    secret = os.getenv("AUTH_SECRET", "lena-dev-secret").encode("utf-8")
    return hmac.new(secret, encoded.encode("ascii"), hashlib.sha256).digest()


def create_app_token(payload: dict[str, Any], ttl_seconds: int) -> str:
    """Return a signed token carrying the payload and its expiry time."""
    body = {**payload, "exp": int(time.time()) + ttl_seconds}
    encoded = _b64_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    return f"{encoded}.{_b64_encode(_sign(encoded))}"


def decode_app_token(authorization: str | None) -> dict[str, Any]:
    """Return the claims of a valid bearer token, or raise 401."""
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized("Missing or invalid authorization header")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        encoded, signature = token.split(".", 1)
        if not hmac.compare_digest(_b64_decode(signature), _sign(encoded)):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64_decode(encoded).decode("utf-8"))
    except Exception as error:
        raise _unauthorized("Invalid session token") from error
    if payload.get("exp", 0) < int(time.time()):
        raise _unauthorized("Session expired. Please sign in again.")
    return payload


def _unauthorized(detail: str) -> HTTPException:
    """Return a 401 error."""
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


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
    """Return the claims of a Google ID token issued for this app to a verified email."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_CLIENT_ID is not configured on the server",
        )
    try:
        info = google_id_token.verify_oauth2_token(token, google_requests.Request(), client_id)
    except ValueError as error:
        raise _unauthorized("Invalid Google sign-in token") from error
    if not info.get("email_verified"):
        raise _unauthorized("Google email is not verified")
    return info


class GoogleAuthRequest(BaseModel):
    """The ID token returned by Google sign-in."""

    id_token: str = Field(min_length=1)


class CompleteProfileRequest(BaseModel):
    """First-time profile details for a student or faculty member."""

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
        """Use the department's canonical spelling."""
        return normalize_department(value)


def _users(role: str) -> AsyncCollection:
    """Return the collection that holds profiles for a role."""
    return db.students if role == "student" else db.faculty


async def _find_user_by_google(google_sub: str, email: str) -> tuple[str, dict[str, Any]] | tuple[None, None]:
    """Return the role and profile matching a Google account, or (None, None)."""
    for role in ("student", "faculty"):
        profile = await _users(role).find_one({"$or": [{"google_sub": google_sub}, {"email": email}]})
        if profile is not None:
            return role, profile
    return None, None


def _session_response(role: str, profile: dict[str, Any]) -> dict[str, Any]:
    """Return a new session token with the signed-in user's role and profile."""
    token = create_app_token({"purpose": "session", "user_id": profile["_id"], "role": role}, SESSION_TTL_SECONDS)
    return {"token": token, "needs_profile": False, "role": role, "profile": profile}


@router.post("/google")
async def sign_in_with_google(body: GoogleAuthRequest) -> dict[str, Any]:
    """Sign in a known user, or return an onboarding token for a new one."""
    info = await asyncio.to_thread(verify_google_id_token, body.id_token)
    google_sub, email = info["sub"], info["email"]

    role, profile = await _find_user_by_google(google_sub, email)
    if profile is not None:
        if not profile.get("google_sub"):
            await _users(role).update_one({"_id": profile["_id"]}, {"$set": {"google_sub": google_sub}})
            profile["google_sub"] = google_sub
        return _session_response(role, profile)

    name = info.get("name") or email.split("@")[0]
    token = create_app_token(
        {"purpose": "onboarding", "google_sub": google_sub, "email": email, "name": name},
        ONBOARDING_TTL_SECONDS,
    )
    return {"token": token, "needs_profile": True, "email": email, "name": name}


@router.post("/profile", status_code=status.HTTP_201_CREATED)
async def complete_profile(
    body: CompleteProfileRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Create the profile of a newly signed-in user and start their session."""
    claims = decode_app_token(authorization)
    if claims.get("purpose") != "onboarding":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Profile is already completed or token is invalid for onboarding",
        )
    existing_role, _ = await _find_user_by_google(claims["google_sub"], claims["email"])
    if existing_role is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A profile already exists for this Google account",
        )

    profile = _new_profile(body, claims["google_sub"], claims["email"])
    await _users(body.role).insert_one(profile)
    return _session_response(body.role, profile)


def _new_profile(body: CompleteProfileRequest, google_sub: str, email: str) -> dict[str, Any]:
    """Build a student or faculty document, or raise 422 if the role's fields are missing."""
    prefix = "STU" if body.role == "student" else "FAC"
    profile = {
        "_id": f"{prefix}-{uuid4().hex[:8].upper()}",
        "google_sub": google_sub,
        "name": body.name.strip(),
        "email": email,
        "department": body.department,
        "status": "active",
    }
    if body.role == "student":
        if not body.program or not body.program.strip() or body.semester is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Students must provide program and semester",
            )
        return {
            **profile,
            "phone": body.phone.strip() or "N/A",
            "program": body.program.strip(),
            "semester": body.semester,
            "section": body.section.strip() or "A",
            "academic_year": body.academic_year.strip() or "2026-27",
            "campus": body.campus.strip() or "Main",
        }
    if not body.designation or not body.designation.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Faculty must provide a designation",
        )
    return {**profile, "designation": body.designation.strip()}


@router.get("/me")
async def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Return the caller's profile, or their Google details if the profile isn't set up yet."""
    claims = decode_app_token(authorization)
    if claims.get("purpose") == "onboarding":
        return {"needs_profile": True, "email": claims["email"], "name": claims.get("name", "")}

    role = claims.get("role")
    profile = await _users(role).find_one({"_id": claims.get("user_id")})
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found")
    return {"needs_profile": False, "role": role, "profile": profile}
