# DSU-LMS / LENA — Next Steps

## Goal

Deliver an adaptive practice flow that uses student and topic context, adjusts
question difficulty based on mastery, evaluates answers, updates BKT mastery,
and saves quiz outcomes. Keep the quiz components modular for future LENA
agents.

## Current state

- The FastAPI backend serves the student dashboard and quiz start/answer routes.
- The adaptive quiz graph loads student context, uses BKT mastery to select
  difficulty (easy below 0.4, medium below 0.75, hard otherwise), generates
  questions from course resources, evaluates answers, and updates mastery in
  MongoDB.
- Quiz question responses omit `correct_option`; answer responses include
  correctness and explanation, then a next question or completion status.
- The dashboard has a start button for each course topic and a quiz view with
  answer selection, feedback, progression, and a final score.
- The frontend/API flow has been exercised with a local mock graph. The graph
  was previously run against MongoDB data, but a full quiz using the currently
  configured LLM model still needs verification.
- Quiz graph checkpoints currently use in-memory storage. Browser localStorage
  keeps the session ID only; active quiz state is lost on backend restart and
  cannot yet be restored after a page refresh.
- LLM configuration errors and upstream provider failures are returned as
  actionable API errors. Provider credentials and model availability must be
  validated with the configured endpoint.

## Four actionable next steps

1. **Verify a real quiz end to end.** Using approved test course material,
   start a quiz, submit answers through completion, confirm the provider accepts
   the configured model, verify answer keys stay hidden, and confirm the
   student's `student_topic_mastery` record changes in MongoDB.
2. **Make active sessions resumable.** Replace the in-memory LangGraph
   checkpointer with durable checkpoint storage, add a safe way for the
   frontend to retrieve an active session by ID, and verify recovery after a
   page refresh and backend restart.
3. **Save completed quiz attempts.** Define a persisted record for topic-based
   adaptive quiz outcomes (student, course, topic, score, question count, and
   timestamps). Keep this distinct from `QuizAttempt`, which currently requires
   a scheduled `assessment_id`, then test that completed sessions are saved.
4. **Harden validation and access control.** Validate generated questions
   against the complete question schema, mark sessions as errored when
   generation retries are exhausted, and use authenticated student identity
   rather than trusting a request's `student_id`. Add focused tests for these
   failure and authorization cases.
