from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from openai import APIStatusError, OpenAIError

from app.adaptive_quiz.graph import build_adaptive_quiz_graph
from app.adaptive_quiz.state import AdaptiveQuizState
from app.api.schemas.quiz import (
    QuizAnswerRequest,
    QuizAnswerResponse,
    QuizQuestionResponse,
    QuizSessionStartRequest,
    QuizSessionStartResponse,
)
from app.llm.client import LLMConfigurationError
from app.mongodb import db


router = APIRouter(prefix="/api/v1/quiz", tags=["quiz"])
quiz_graph = build_adaptive_quiz_graph(MemorySaver())


def _graph_config(session_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": session_id}}


def _public_question(
    question_id: str, question: dict[str, Any]
) -> QuizQuestionResponse:
    return QuizQuestionResponse(
        question_id=question_id,
        question_text=question["question_text"],
        options=question["options"],
        difficulty=question["difficulty"],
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


async def _invoke_graph(
    input_value: AdaptiveQuizState | Command,
    config: dict[str, dict[str, str]],
) -> dict[str, Any]:
    try:
        return await quiz_graph.ainvoke(input_value, config=config)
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
) -> QuizSessionStartResponse:
    student = await db.students.find_one({"_id": request.student_id}, {"_id": 1})
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Student not found"
        )

    course = await db.courses.find_one({"_id": request.course_id}, {"topics": 1})
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Course not found"
        )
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
    result = await _invoke_graph(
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

    return QuizSessionStartResponse(
        session_id=session_id,
        question=_public_question(prompt["question_id"], prompt["question"]),
    )


@router.post(
    "/sessions/{session_id}/answers",
    response_model=QuizAnswerResponse,
)
async def submit_quiz_answer(
    session_id: str,
    request: QuizAnswerRequest,
) -> QuizAnswerResponse:
    config = _graph_config(session_id)
    snapshot = await quiz_graph.aget_state(config)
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
    if state.get("session_status") in {"completed", "error"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not active"
        )
    if state.get("question_id") != request.question_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Question does not match the active session question",
        )
    if not any(task.interrupts for task in snapshot.tasks):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Quiz session is not waiting for an answer",
        )

    result = await _invoke_graph(
        Command(
            resume={
                "question_id": request.question_id,
                "student_answer": request.selected_option,
            }
        ),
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
        return QuizAnswerResponse(
            session_id=session_id,
            question_id=request.question_id,
            is_correct=result["is_correct"],
            explanation=result["explanation"],
            status="in_progress",
            next_question=_public_question(prompt["question_id"], prompt["question"]),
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
    )
