# DSU-LMS / LENA — Next Steps

## Goal

Complete **MVP1**: faculty can create a profile, launch a course with topics and
study material, and enroll students; a student can pick up that course, take a
short adaptive topic quiz, see formatted questions and feedback, and come back
later to the saved score and updated mastery.

## Current state

- The dashboard lists enrolled courses and starts or resumes a five-question
  topic quiz. The quiz view collects an answer, shows correctness and an
  explanation, then the next question or a final score.
- The quiz graph loads the student and topic, picks difficulty from BKT
  mastery, generates a multiple-choice question from course material, evaluates
  the answer, and writes the new mastery to `student_topic_mastery`.
- Questions shown to the student omit `correct_option`. Active sessions resume
  from a MongoDB LangGraph checkpoint after the student enters their ID again.
- Questions, options, and explanations preserve line breaks and render fenced
  code blocks in monospace.
- A finished quiz exists only in that checkpoint and the on-screen score. It is
  not saved as its own record, and the dashboard does not show practice results
  or topic mastery.

## Next steps

1. **Save a finished quiz and show it.** When a session completes, store one
   record with student, course, topic, score, question count, and timestamps.
   Do not reuse `QuizAttempt`; that model requires a scheduled assessment.
   Return the saved score from the completion response, and show the latest
   result for that topic after the student leaves the quiz.
2. **Add Student and Faculty profiles (MVP1, no full auth).** Add minimal
   endpoints and a simple Student / Faculty switcher on the frontend to create
   or select a `Student` or `Faculty` profile by ID—skipping login, passwords,
   and JWTs for MVP1.
3. **Let faculty launch courses, topics, and study material.** Add a basic
   faculty view and endpoints to create a `Course` with `topics`, upload a PDF
   into `learning_resources.file_data` (reused directly by quiz generation),
   and enroll students (or let students enroll in available courses) so the new
   course and topics appear on the student dashboard for adaptive quizzes.
