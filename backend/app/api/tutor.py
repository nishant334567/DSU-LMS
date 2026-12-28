"""AI tutor API: grounded answers to a student's questions about their courses.

Checks the student's session and searches only the courses they can access, so
the RAG key and other courses' material never reach the browser.
"""

from fastapi import APIRouter, Header

from app.access import department_courses, require_student
from app.api.auth import require_session
from app.api.schemas.tutor import TutorRequest, TutorResponse
from app.llm.errors import llm_errors_as_http
from app.tutor.service import answer_question

router = APIRouter(prefix="/api/v1/tutor", tags=["tutor"])


@router.post("/ask", response_model=TutorResponse)
async def ask_tutor(request: TutorRequest, authorization: str | None = Header(default=None)) -> TutorResponse:
    """Answer one question from the student's course material, citing sources."""
    require_session(authorization, "student", request.student_id)
    courses = await department_courses(await require_student(request.student_id))
    with llm_errors_as_http():
        reply = await answer_question(courses, request.question, [turn.model_dump() for turn in request.history])
    return TutorResponse(**reply)
