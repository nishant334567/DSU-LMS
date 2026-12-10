import asyncio
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import OpenAIError

from app import main
from app.api import quiz
from app.llm.client import LLMConfigurationError


QUESTION = {
    "_id": "question-1",
    "question_text": "Which option is correct?",
    "options": ["A", "B", "C", "D"],
    "difficulty": "easy",
    "correct_option": 1,
    "explanation": "The answer is B.",
}


class FakeCollection:
    def __init__(self, records):
        self.records = records

    async def find_one(self, query, projection=None):
        return self.records.get(query["_id"])


class FakeGraph:
    def __init__(self, start_result, answer_result, state):
        self.start_result = start_result
        self.answer_result = answer_result
        self.state = state
        self.config = None
        self.initial_state = None

    async def ainvoke(self, input_value, config):
        self.config = config
        if isinstance(input_value, dict):
            self.initial_state = input_value
            return self.start_result
        return self.answer_result

    async def aget_state(self, config):
        return SimpleNamespace(
            values=self.state,
            tasks=(SimpleNamespace(interrupts=("waiting",)),),
        )


def _client(monkeypatch, graph):
    monkeypatch.setattr(
        quiz,
        "db",
        SimpleNamespace(
            students=FakeCollection({"student-1": {"_id": "student-1"}}),
            courses=FakeCollection(
                {"course-1": {"_id": "course-1", "topics": ["Loops"]}}
            ),
        ),
    )
    app = FastAPI()
    app.state.quiz_graph = graph
    app.include_router(quiz.router)
    return TestClient(app)


def _interrupt(question_id, question):
    return {
        "__interrupt__": [
            SimpleNamespace(
                value={"question_id": question_id, "question": question}
            )
        ]
    }


def test_lifespan_builds_graph_with_checkpoint_saver_and_closes_client(
    monkeypatch,
):
    class FakeCheckpointClient:
        closed = False

        def close(self):
            self.closed = True

    client = FakeCheckpointClient()
    checkpointer = object()
    graph = object()
    app = FastAPI()

    monkeypatch.setattr(
        main,
        "create_checkpoint_saver",
        lambda: (client, checkpointer),
    )
    monkeypatch.setattr(
        main,
        "build_adaptive_quiz_graph",
        lambda saver: graph if saver is checkpointer else None,
    )

    async def run_lifespan():
        async with main.lifespan(app):
            assert app.state.quiz_graph is graph
            assert not client.closed
        assert client.closed

    asyncio.run(run_lifespan())


def test_start_quiz_returns_safe_question_and_session_id(monkeypatch):
    graph = FakeGraph(_interrupt("question-1", QUESTION), {}, {})
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions",
            json={
                "student_id": "student-1",
                "course_id": "course-1",
                "topic": "Loops",
                "maximum_questions": 3,
            },
        )

    assert response.status_code == 201
    body = response.json()
    assert body["session_id"] == graph.config["configurable"]["thread_id"]
    assert body["question_number"] == 1
    assert body["maximum_questions"] == 3
    assert body["correct_answers"] == 0
    assert body["question"]["question_id"] == "question-1"
    assert "correct_option" not in body["question"]
    assert "explanation" not in body["question"]
    assert graph.initial_state["session_id"] == body["session_id"]


def test_submit_answer_returns_feedback_and_next_question(monkeypatch):
    next_question = {**QUESTION, "_id": "question-2"}
    graph = FakeGraph(
        {},
        {
            **_interrupt("question-2", next_question),
            "is_correct": True,
            "explanation": "Correct.",
            "session_status": "in_progress",
        },
        {
            "session_id": "session-1",
            "student_id": "student-1",
            "question_id": "question-1",
            "session_status": "in_progress",
        },
    )
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions/session-1/answers",
            json={
                "student_id": "student-1",
                "question_id": "question-1",
                "selected_option": 1,
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "in_progress"
    assert body["is_correct"] is True
    assert body["explanation"] == "Correct."
    assert body["next_question"]["question_id"] == "question-2"
    assert "correct_option" not in body["next_question"]


def test_resume_active_quiz_returns_safe_current_question(monkeypatch):
    graph = FakeGraph(
        {},
        {},
        {
            "session_id": "session-1",
            "student_id": "student-1",
            "question_id": "question-1",
            "current_question": QUESTION,
            "question_count": 2,
            "maximum_questions": 5,
            "correct_answer_count": 2,
            "session_status": "in_progress",
        },
    )
    with _client(monkeypatch, graph) as client:
        response = client.get(
            "/api/v1/quiz/sessions/session-1",
            params={"student_id": "student-1"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == "session-1"
    assert body["question_number"] == 3
    assert body["maximum_questions"] == 5
    assert body["correct_answers"] == 2
    assert body["question"]["question_id"] == "question-1"
    assert "correct_option" not in body["question"]
    assert "explanation" not in body["question"]


def test_resume_quiz_rejects_another_students_session(monkeypatch):
    graph = FakeGraph(
        {},
        {},
        {
            "session_id": "session-1",
            "student_id": "student-1",
            "question_id": "question-1",
            "current_question": QUESTION,
            "maximum_questions": 5,
            "session_status": "in_progress",
        },
    )
    with _client(monkeypatch, graph) as client:
        response = client.get(
            "/api/v1/quiz/sessions/session-1",
            params={"student_id": "student-2"},
        )

    assert response.status_code == 403


def test_submit_final_answer_returns_completion(monkeypatch):
    graph = FakeGraph(
        {},
        {
            "is_correct": False,
            "explanation": "Try reviewing the topic.",
            "session_status": "completed",
        },
        {
            "session_id": "session-1",
            "student_id": "student-1",
            "question_id": "question-1",
            "session_status": "in_progress",
        },
    )
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions/session-1/answers",
            json={
                "student_id": "student-1",
                "question_id": "question-1",
                "selected_option": 3,
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["next_question"] is None


def test_submit_answer_rejects_another_students_session(monkeypatch):
    graph = FakeGraph(
        {},
        {},
        {
            "session_id": "session-1",
            "student_id": "student-1",
            "question_id": "question-1",
            "session_status": "in_progress",
        },
    )
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions/session-1/answers",
            json={
                "student_id": "student-2",
                "question_id": "question-1",
                "selected_option": 1,
            },
        )

    assert response.status_code == 403


def test_start_quiz_reports_missing_llm_configuration(monkeypatch):
    class UnconfiguredGraph(FakeGraph):
        async def ainvoke(self, input_value, config):
            raise LLMConfigurationError(
                "LLM credentials are not configured. Set LLM_API_KEY or NVIDIA_API_KEY."
            )

    graph = UnconfiguredGraph({}, {}, {})
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions",
            json={
                "student_id": "student-1",
                "course_id": "course-1",
                "topic": "Loops",
                "maximum_questions": 5,
            },
        )

    assert response.status_code == 503
    assert "LLM credentials are not configured" in response.json()["detail"]


def test_start_quiz_reports_upstream_llm_error(monkeypatch):
    class UnavailableGraph(FakeGraph):
        async def ainvoke(self, input_value, config):
            raise OpenAIError("synthetic upstream failure")

    graph = UnavailableGraph({}, {}, {})
    with _client(monkeypatch, graph) as client:
        response = client.post(
            "/api/v1/quiz/sessions",
            json={
                "student_id": "student-1",
                "course_id": "course-1",
                "topic": "Loops",
                "maximum_questions": 5,
            },
        )

    assert response.status_code == 502
    assert "Check LLM_MODEL, LLM_BASE_URL, and the API key" in response.json()["detail"]
