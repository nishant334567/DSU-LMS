"""Adaptive quiz API: start, resume and answer quiz sessions."""

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, status
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from app.access import authorized_course, authorized_topic
from app.adaptive_quiz.services.question_bank import count_unseen
from app.adaptive_quiz.state import AdaptiveQuizState
from app.api.auth import require_session
from app.api.schemas.quiz import (
    QuizAnswerRequest,
    QuizAnswerResponse,
    QuizQuestionResponse,
    QuizSessionStartRequest,
    QuizSessionStartResponse,
    QuizSource,
    QuizSourceReference,
)

router = APIRouter(prefix="/api/v1/quiz", tags=["quiz"])


def _graph_config(session_id: str) -> dict[str, dict[str, str]]:
    """Return the graph config that selects a session's checkpoints."""
    return {"configurable": {"thread_id": session_id}}


async def _advance(
    request: Request, session_id: str, graph_input: AdaptiveQuizState | Command | None
) -> dict[str, Any]:
    """Run the quiz until it next waits for an answer or ends, and return its state."""
    graph: CompiledStateGraph = request.app.state.quiz_graph
    state = await graph.ainvoke(graph_input, config=_graph_config(session_id))
    if state.get("session_status") == "error":
        raise HTTPException(status_code=500, detail=state.get("error") or "Quiz session failed")
    return state


async def _load_active_session(request: Request, session_id: str, student_id: str) -> StateSnapshot:
    """Return the student's unfinished session, or raise if it is missing, not theirs or over."""
    graph: CompiledStateGraph = request.app.state.quiz_graph
    snapshot = await graph.aget_state(_graph_config(session_id))
    state = snapshot.values
    if state.get("session_id") != session_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz session not found")
    if state.get("student_id") != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student does not own this quiz session")
    await authorized_course(student_id, state["course_id"])
    if state.get("session_status") in {"completed", "error"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not active")
    return snapshot


def _awaits_answer(snapshot: StateSnapshot) -> bool:
    """Whether the session is paused on a question."""
    return any(task.interrupts for task in snapshot.tasks)


def _stopped_before_next_question(snapshot: StateSnapshot) -> bool:
    """Whether an answer was recorded but the next question failed to load, so the graph can be re-run."""
    return "generate_question" in snapshot.next and snapshot.values.get("next_action") == "continue"


def _not_waiting() -> HTTPException:
    """Return the error for a session that can't take an answer."""
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not waiting for an answer")


def _question_source(question: dict[str, Any]) -> QuizSource:
    """Return the question's citation, or raise 409 for old questions stored without one."""
    keys = ("source_filename", "source_page", "source_quote", "source_chunk_id", "source_resource_id")
    if any(question.get(key) in (None, "") for key in keys):
        raise HTTPException(status_code=409, detail="This quiz has no source citation. Please start a new quiz")
    return QuizSource(
        filename=question["source_filename"], page=question["source_page"], quote=question["source_quote"]
    )


def _public_question(state: dict[str, Any]) -> QuizQuestionResponse:
    """Return the session's current question without its answer."""
    question = state["current_question"]
    source = _question_source(question)
    return QuizQuestionResponse(
        question_id=state["question_id"],
        question_text=question["question_text"],
        options=question["options"],
        difficulty=question["difficulty"],
        source=QuizSourceReference(filename=source.filename, page=source.page),
    )


def _session_response(state: dict[str, Any]) -> QuizSessionStartResponse:
    """Return a session's progress and current question."""
    return QuizSessionStartResponse(
        session_id=state["session_id"],
        question_number=state.get("question_count", 0) + 1,
        maximum_questions=state["maximum_questions"],
        correct_answers=state.get("correct_answer_count", 0),
        question=_public_question(state),
    )


@router.post("/sessions", response_model=QuizSessionStartResponse, status_code=status.HTTP_201_CREATED)
async def start_quiz_session(
    body: QuizSessionStartRequest, request: Request, authorization: str | None = Header(default=None)
) -> QuizSessionStartResponse:
    """Start a quiz on a topic, no longer than the approved questions the student hasn't seen."""
    require_session(authorization, "student", body.student_id)
    await authorized_topic(body.student_id, body.course_id, body.topic)
    available = await count_unseen(body.student_id, body.course_id, body.topic)
    if available == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No new approved questions are available for this topic yet"
        )

    session_id = str(uuid4())
    state = await _advance(request, session_id, {
        "student_id": body.student_id,
        "session_id": session_id,
        "course_id": body.course_id,
        "topic_id": body.topic,
        "maximum_questions": min(body.maximum_questions, available),
    })
    return _session_response(state)


@router.get("/sessions/{session_id}", response_model=QuizSessionStartResponse)
async def resume_quiz_session(
    session_id: str, student_id: str, request: Request, authorization: str | None = Header(default=None)
) -> QuizSessionStartResponse:
    """Return an unfinished session at its current question."""
    require_session(authorization, "student", student_id)
    snapshot = await _load_active_session(request, session_id, student_id)
    if _awaits_answer(snapshot):
        return _session_response(snapshot.values)
    if not _stopped_before_next_question(snapshot):
        raise _not_waiting()
    state = await _advance(request, session_id, None)
    if state["session_status"] == "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Quiz session is not active")
    return _session_response(state)


@router.post("/sessions/{session_id}/answers", response_model=QuizAnswerResponse)
async def submit_quiz_answer(
    session_id: str, body: QuizAnswerRequest, request: Request, authorization: str | None = Header(default=None)
) -> QuizAnswerResponse:
    """Mark an answer and return the next question, or the mastery change when the quiz is over."""
    require_session(authorization, "student", body.student_id)
    snapshot = await _load_active_session(request, session_id, body.student_id)
    if snapshot.values.get("question_id") != body.question_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Question does not match the active session question"
        )
    source = _question_source(snapshot.values["current_question"])

    if _awaits_answer(snapshot):
        graph_input = Command(resume={"question_id": body.question_id, "student_answer": body.selected_option})
    elif _stopped_before_next_question(snapshot) and snapshot.values.get("student_answer") == body.selected_option:
        graph_input = None
    else:
        raise _not_waiting()
    state = await _advance(request, session_id, graph_input)

    completed = state["session_status"] == "completed"
    return QuizAnswerResponse(
        session_id=session_id,
        question_id=body.question_id,
        is_correct=state["is_correct"],
        explanation=state["explanation"],
        status=state["session_status"],
        next_question=None if completed else _public_question(state),
        source=source,
        initial_mastery=state.get("initial_mastery") if completed else None,
        final_mastery=state.get("mastery_probability") if completed else None,
    )
