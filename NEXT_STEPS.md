# DSU-LMS / LENA — Next Steps

## 1. Long-term goals

Grow LENA into a personalised learning assistant that understands student progress, identifies learning gaps, adapts practice, and recommends timely support. Keep future capabilities modular so they can later be coordinated by a main LENA agent.

## 2. Short-term goals

Deliver an adaptive quiz that uses student and topic context, adjusts question difficulty based on performance, evaluates answers, updates topic mastery, and saves session results. The student should be able to complete a quiz and see the system adapt—not just receive a fixed list of questions.

## 3. Current progress

- The dashboard and FastAPI backend read from MongoDB.
- BKT mastery is stored per student and topic. Difficulty is chosen from mastery (easy below 0.4, medium below 0.75, hard otherwise).
- Answers are checked deterministically (`answer == correct_option`), and answers are int option indexes.
- Question generation is LLM-backed and grounded in course resources, using real Mongo data.
- The quiz graph runs end to end against real data (verified with a live run for `STU2026CSE001`, `CSE204`, `Loops`).
- Not yet exposed over HTTP. There is no quiz route or quiz UI.

## 4. Next actionable items (demo: quiz end to end)

1. **Quiz API:** add `POST /api/v1/quiz/sessions` (start, returns the first question without `correct_option`) and `POST /api/v1/quiz/sessions/{session_id}/answers` (submit, returns correctness, explanation, and next question or completion). Register the router in `backend/app/main.py`.
2. **Topic buttons:** add quiz helpers to `frontend/lib/api.js`. On the dashboard, add a "Start quiz" button per course topic (topics are already in the dashboard response).
3. **Quiz view:** show the question with four options, submit, feedback with explanation, then next question or summary, using existing `card`/`notice` styles.
4. **Demo run:** start both servers, start a quiz from a topic, complete it for a real student, and confirm `student_topic_mastery` changes in Mongo.
5. Mark item 1 (BKT) as done once step 4 passes.

## 5. Brainstorm


1. When a student logs in he will be generated a session id and the quiz id will be latched onto student id or logged in session id?
2. How to fetch relevant resources for quiz generation?(should we go for a separate node or a separate RAG agent?)

## 5. Gotchas to watch for

- The demo uses an in-memory checkpointer, so quiz sessions are lost on backend restart. Use persistent checkpointing if sessions must resume later.
- Validation retry exhaustion ends with an error message but does not set the session status to `error`. Fix this before relying on API status responses.
- `update_mastery` trusts the mastery value in state rather than re-reading Mongo.
- Hardcoding number of resources would fail if there are large number of resources
