"""Adaptive quiz API: start, resume and answer quiz sessions.

Each handler checks the student's session token and course access, drives the
LangGraph quiz, and, whenever a question is shown, schedules a background
prefetch of the next question so the following answer returns quickly.
"""

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, status
from langgraph.types import Command
from openai import APIStatusError, OpenAIError

from app.adaptive_quiz.services.prefetch_service import plan_prefetch, run_prefetch
from app.adaptive_quiz.state import AdaptiveQuizState
from app.api.auth import decode_app_token
from app.api.schemas.quiz import (
    QuizAnswerRequest,
    QuizAnswerResponse,
    QuizQuestionResponse,
    QuizSessionStartRequest,
    QuizSessionStartResponse,
    QuizSource,
    QuizSourceReference,
)
from app.llm.client import LLMConfigurationError
from app.mongodb import db


router = APIRouter(prefix="/api/v1/quiz", tags=["quiz"])


def _require_student(authorization: str | None, student_id: str) -> None:
    claims = decode_app_token(authorization)
    if claims.get("purpose") != "session" or claims.get("role") != "student" or claims.get("user_id") != student_id:
        raise HTTPException(status_code=403, detail="Student session does not match the requested student")


async def _authorized_course(student_id: str, course_id: str) -> dict[str, Any]:
    student = await db.students.find_one({"_id": student_id}, {"_id": 1, "department": 1})
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    course = await db.courses.find_one({"_id": course_id}, {"topics": 1, "department": 1})
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    student_dept = (student.get("department") or "").strip().lower()
    course_dept = (course.get("department") or "").strip().lower()
    if not student_dept or not course_dept or student_dept != course_dept:
        raise HTTPException(status_code=403, detail="Course does not belong to student's department")
    return course


async def _authorize_session_course(student_id: str, state: dict[str, Any]) -> None:
    course_id = state.get("course_id")
    if not isinstance(course_id, str) or not course_id:
        raise HTTPException(status_code=500, detail="Quiz session has no course")
    await _authorized_course(student_id, course_id)


def _question_source(question: Any) -> QuizSource | None:
    if not isinstance(question, dict):
        return None
    filename, page, quote = question.get("source_filename"), question.get("source_page"), question.get("source_quote")
    if isinstance(filename, str) and filename and isinstance(page, int) and isinstance(quote, str) and quote:
        return QuizSource(filename=filename, page=page, quote=quote)
    return None


def _require_grounded_question(question: Any) -> QuizSource:
    source = _question_source(question)
    if (
        source is None
        or not question.get("source_chunk_id")
        or not question.get("source_resource_id")
    ):
        raise HTTPException(status_code=409, detail="This quiz has no source citation. Please start a new quiz")
    return source


def _generation_pending(snapshot: Any) -> bool:
    return (
        "generate_question" in snapshot.next
        and snapshot.values.get("next_action") == "continue"
        and "student_answer" in snapshot.values
        and "is_correct" in snapshot.values
    )


def _graph_config(session_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": session_id}}


def _get_quiz_graph(request: Request) -> Any:
    graph = getattr(request.app.state, "quiz_graph", None)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quiz service is not initialized",
        )
    return graph


def _public_question(
    question_id: str, question: dict[str, Any]
) -> QuizQuestionResponse:
    source = _require_grounded_question(question)
    return QuizQuestionResponse(
        question_id=question_id,
        question_text=question["question_text"],
        options=question["options"],
        difficulty=question["difficulty"],
        source=QuizSourceReference(filename=source.filename, page=source.page),
    )


def _get_interrupt(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__", [])
    if not interrupts:
        return None
    value = interrupts[0].value
    if not isinstance(value, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quiz graph returned an invalid question prompt",
        )
    return value


def _raise_if_graph_error(result: dict[str, Any]) -> None:
    if result.get("session_status") == "error":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result.get("error") or "Quiz session failed",
        )


async def _prefetch_next(background_tasks: BackgroundTasks, state: dict[str, Any]) -> None:
    """Schedule generation of the next question for both possible answers."""
    job = await plan_prefetch(state)
    if job is not None:
        background_tasks.add_task(run_prefetch, job)


async def _invoke_graph(
    graph: Any,
    input_value: AdaptiveQuizState | Command | None,
    config: dict[str, dict[str, str]],
) -> dict[str, Any]:
    try:
        return await graph.ainvoke(input_value, config=config)
    except LLMConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except OpenAIError as error:
        detail = "LLM provider request failed. Check LLM_MODEL, LLM_BASE_URL, and the API key."
        if isinstance(error, APIStatusError) and error.status_code == 404:
            detail = (
                "The LLM provider could not find this model. Check that LLM_MODEL "
                "matches a model available at LLM_BASE_URL."
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        ) from error


@router.post(
    "/sessions",
    response_model=QuizSessionStartResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_quiz_session(
    request: QuizSessionStartRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
) -> QuizSessionStartResponse:
    _require_student(authorization, request.student_id)
    course = await _authorized_course(request.student_id, request.course_id)
    if request.topic not in (course.get("topics") or []):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Topic is not part of this course",
        )

    session_id = str(uuid4())
    initial_state: AdaptiveQuizState = {
        "student_id": request.student_id,
        "session_id": session_id,
        "course_id": request.course_id,
        "topic_id": request.topic,
        "maximum_questions": request.maximum_questions,
    }
    graph = _get_quiz_graph(http_request)
    result = await _invoke_graph(
        graph,
        initial_state,
        _graph_config(session_id),
    )
    _raise_if_graph_error(result)

    prompt = _get_interrupt(result)
    if prompt is None or not prompt.get("question_id") or not prompt.get("question"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quiz graph did not provide the first question",
        )

    await _prefetch_next(background_tasks, result)
    return QuizSessionStartResponse(
        session_id=session_id,
        question_number=result.get("question_count", 0) + 1,
        maximum_questions=initial_state["maximum_questions"],
        correct_answers=result.get("correct_answer_count", 0),
        question=_public_question(prompt["question_id"], prompt["question"]),
    )


@router.get(
    "/sessions/{session_id}",
    response_model=QuizSessionStartResponse,
)
async def resume_quiz_session(
    session_id: str,
    student_id: str,
    http_request: Request,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
) -> QuizSessionStartResponse:
    _require_student(authorization, student_id)
    graph = _get_quiz_graph(http_request)
    snapshot = await graph.aget_state(_graph_config(session_id))
    state = snapshot.values
    if not state or state.get("session_id") != session_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found"
        )
    if state.get("student_id") != student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student does not own this quiz session",
        )
    await _authorize_session_course(student_id, state)
    if state.get("session_status") in {"completed", "error"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not active"
        )
    if not any(task.interrupts for task in snapshot.tasks):
        if not _generation_pending(snapshot):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Quiz session is not waiting for an answer",
            )
        state = await _invoke_graph(graph, None, _graph_config(session_id))
        _raise_if_graph_error(state)
        if _get_interrupt(state) is None:
            raise HTTPException(status_code=500, detail="Quiz graph did not provide the next question")

    question_id = state.get("question_id")
    question = state.get("current_question")
    if not question_id or not isinstance(question, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quiz session has no active question",
        )

    await _prefetch_next(background_tasks, state)
    return QuizSessionStartResponse(
        session_id=session_id,
        question_number=state.get("question_count", 0) + 1,
        maximum_questions=state["maximum_questions"],
        correct_answers=state.get("correct_answer_count", 0),
        question=_public_question(question_id, question),
    )


@router.post(
    "/sessions/{session_id}/answers",
    response_model=QuizAnswerResponse,
)
async def submit_quiz_answer(
    session_id: str,
    request: QuizAnswerRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
) -> QuizAnswerResponse:
    _require_student(authorization, request.student_id)
    config = _graph_config(session_id)
    graph = _get_quiz_graph(http_request)
    snapshot = await graph.aget_state(config)
    state = snapshot.values
    if not state or state.get("session_id") != session_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found"
        )
    if state.get("student_id") != request.student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student does not own this quiz session",
        )
    await _authorize_session_course(request.student_id, state)
    if state.get("session_status") in {"completed", "error"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not active"
        )
    if state.get("question_id") != request.question_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Question does not match the active session question",
        )
    source = _require_grounded_question(state.get("current_question"))
    graph_input: Command | None
    if any(task.interrupts for task in snapshot.tasks):
        graph_input = Command(
            resume={
                "question_id": request.question_id,
                "student_answer": request.selected_option,
            }
        )
    elif (
        _generation_pending(snapshot)
        and state.get("student_answer") == request.selected_option
    ):
        graph_input = None
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Quiz session is not waiting for an answer",
        )

    result = await _invoke_graph(
        graph,
        graph_input,
        config,
    )
    _raise_if_graph_error(result)

    if "is_correct" not in result or "explanation" not in result:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quiz graph did not evaluate the submitted answer",
        )

    prompt = _get_interrupt(result)
    if prompt is not None:
        if not prompt.get("question_id") or not prompt.get("question"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Quiz graph returned an invalid next question",
            )
        await _prefetch_next(background_tasks, result)
        return QuizAnswerResponse(
            session_id=session_id,
            question_id=request.question_id,
            is_correct=result["is_correct"],
            explanation=result["explanation"],
            status="in_progress",
            next_question=_public_question(prompt["question_id"], prompt["question"]),
            source=source,
        )

    if result.get("session_status") != "completed":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quiz graph stopped before completing the session",
        )
    return QuizAnswerResponse(
        session_id=session_id,
        question_id=request.question_id,
        is_correct=result["is_correct"],
        explanation=result["explanation"],
        status="completed",
        source=source,
    )
