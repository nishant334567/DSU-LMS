"""Tests for the faculty question review API."""

import pytest

from app.adaptive_quiz.services import question_bank as bank
from tests.conftest import COURSE_ID, add_document, app_client, make_question

COURSE_URL = f"/api/v1/courses/{COURSE_ID}"
QUESTIONS_URL = f"{COURSE_URL}/documents/doc-1/questions"


@pytest.fixture(autouse=True)
async def questions(course):
    """Two pending questions from doc-1 and one from doc-2."""
    await add_document(document_id="doc-1")
    await add_document(document_id="doc-2")
    await bank.add_questions([make_question("easy", "a"), make_question("hard", "b"),
                              make_question("easy", "other", document_id="doc-2")])


async def _review(client, question_id: str, **changes):
    """Send one review change and return the response."""
    return await client.patch(f"{COURSE_URL}/questions/{question_id}", json=changes)


async def test_lists_a_documents_questions_as_pending_with_their_source(faculty_client):
    body = (await faculty_client.get(QUESTIONS_URL)).json()

    assert [(q["_id"], q["review_status"]) for q in body] == [("q-a", "pending"), ("q-b", "pending")]
    assert {(q["source_resource_id"], q["source_chunk_id"]) for q in body} == {("doc-1", "chunk-1")}


async def test_document_list_counts_pending_and_approved(faculty_client):
    await _review(faculty_client, "q-a", review_status="approved")

    documents = (await faculty_client.get(f"{COURSE_URL}/documents")).json()

    assert {d["document_id"]: d["questions"] for d in documents} == {
        "doc-1": {"pending": 1, "approved": 1}, "doc-2": {"pending": 1, "approved": 0},
    }


async def test_edits_only_the_given_fields(faculty_client):
    before = (await faculty_client.get(QUESTIONS_URL)).json()[0]

    response = await _review(faculty_client, "q-a", question_text=" Better? ", options=["1", "2", "3", "4"], correct_option=2)

    assert response.json() == {**before, "question_text": "Better?", "options": ["1", "2", "3", "4"], "correct_option": 2}


async def test_approve_all_leaves_rejected_and_other_documents_alone(faculty_client):
    await _review(faculty_client, "q-b", review_status="rejected")

    body = (await faculty_client.post(f"{QUESTIONS_URL}/approve-all")).json()

    assert {q["_id"]: q["review_status"] for q in body} == {"q-a": "approved", "q-b": "rejected"}
    assert [q.review_status for q in await bank.document_questions("doc-2")] == ["pending"]


@pytest.mark.parametrize("changes", [{}, {"question_text": " "}, {"options": ["a", "b"]}, {"correct_option": 4},
                                     {"review_status": "maybe"}, {"source_chunk_id": "x"}])
async def test_refuses_invalid_changes(faculty_client, changes):
    assert (await _review(faculty_client, "q-a", **changes)).status_code == 422


async def test_unknown_question_is_not_found(faculty_client):
    assert (await _review(faculty_client, "missing", review_status="approved")).status_code == 404


@pytest.mark.parametrize("role, user_id", [("student", "STU-1"), ("faculty", "FAC-OTHER")])
async def test_only_the_course_owner_can_review(role, user_id):
    async with app_client(role, user_id) as http:
        assert (await http.get(QUESTIONS_URL)).status_code == 403
        assert (await http.post(f"{QUESTIONS_URL}/approve-all")).status_code == 403
        assert (await _review(http, "q-a", review_status="approved")).status_code == 403
        assert (await http.delete(f"{COURSE_URL}/documents/doc-1")).status_code == 403
