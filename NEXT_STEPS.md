# DSU-LMS / LENA — Next Steps

## Goal

Deliver an adaptive practice flow that uses student and topic context, adjusts
question difficulty based on mastery, evaluates answers, updates BKT mastery,
and saves quiz outcomes. Keep the quiz components modular for future LENA
agents.

## Current state

- The FastAPI backend serves the student dashboard and quiz start, answer, and
  resume routes.
- The adaptive quiz graph loads student context, uses BKT mastery to select
  difficulty (easy below 0.4, medium below 0.75, hard otherwise), generates
  questions from course resources, evaluates answers, and updates mastery in
  MongoDB.
- Quiz question responses omit `correct_option`; answer responses include
  correctness and explanation, then a next question or completion status.
- The dashboard has a start button for each course topic and a quiz view with
  answer selection, feedback, progression, and a final score.
- A five-question quiz was completed using the configured LLM provider. A page
  refresh restored the active question and score from the saved graph state.
- LangGraph checkpoints are stored in MongoDB. The frontend stores each active
  session ID by student, course, and topic, and can resume the saved question
  and progress. After refreshing the dashboard, students must enter their
  student ID again before resuming.
- LLM configuration errors and upstream provider failures are returned as
  actionable API errors. Provider credentials and model availability must be
  validated with the configured endpoint.

## Next steps

1. **Verify mastery persistence.** Confirm a completed quiz updates the
   student's `student_topic_mastery` record in MongoDB.
2. **Completed — Make active sessions resumable.** A MongoDB-backed LangGraph
   checkpointer, ownership-checked resume endpoint, and per-topic frontend
   resume action restore the active question and score after a page refresh.
3. **Save completed quiz attempts.** Define a persisted record for topic-based
   adaptive quiz outcomes (student, course, topic, score, question count, and
   timestamps). Keep this distinct from `QuizAttempt`, which currently requires
   a scheduled `assessment_id`, then test that completed sessions are saved.
4. **Harden validation and access control.** Validate generated questions
   against the complete question schema, mark sessions as errored when
   generation retries are exhausted, and use authenticated student identity
   rather than trusting a request's `student_id`. Add focused tests for these
   failure and authorization cases.
