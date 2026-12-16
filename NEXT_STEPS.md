# DSU-LMS / LENA — Next Steps

## Current state

- Students and faculty sign in with Google and complete a profile. Faculty can
  create courses and topics and upload course-wide or topic-specific PDFs.
- Topic quizzes use retrieved course material, show a source for each question,
  and show the supporting passage with answer feedback. A model reviews each
  question against its source.
- Quiz sessions use MongoDB checkpoints and update topic mastery. Course access
  currently relies on matching departments, not explicit enrollment.
- There is no AI tutor yet. Completed quiz scores are not saved as separate
  results or shown on the dashboard.

## Next steps

1. **Connect RAG to an AI tutor.** Add a student-facing tutor for questions
   about a course and topic. Authorize the student on the backend before
   retrieving topic-specific and course-wide material; keep the RAG key
   server-side. Ground answers in the retrieved passages, show sources, and
   clearly report when material is missing or does not support an answer.
2. **Speed up quizzes without weakening grounding.** Measure retrieval, question
   generation, review, and total response time. Explore parallel retrieval and
   reuse of course material within a session, while preserving topic isolation,
   fresh uploads, adaptive difficulty, and source verification. Show answer
   feedback promptly rather than making students wait for the next question.
3. **Make quiz failures recoverable.** Handle malformed model responses without
   permanently ending the session, preserve answer feedback on resume, and
   align retrieval and model deadlines with the frontend request timeout.
   Verify the complete flow with uploaded material and unavailable services.
4. **Save quiz results and show progress.** Store completed session scores,
   question counts, course, topic, student, and timestamps. Show the latest
   result and topic mastery on the dashboard; avoid creating duplicate results
   if completion is retried.
5. **Add explicit course enrollment.** Let faculty enroll students or provide
   a student enrollment flow. Authorize quizzes, tutoring, and course material
   against enrollment instead of department membership alone.
6. **Improve document management.** Make ingestion failures and readiness clear,
   and define how edits to topics, document replacement, and deletion update
   indexed material so citations and retrieval stay accurate.

## Later

- Allow faculty to configure course- and topic-specific instructions for
  quizzes and tutoring.
- Explore hands-on topic sandboxes, additional material formats, and bulk course
  ingestion when those use cases are needed.
