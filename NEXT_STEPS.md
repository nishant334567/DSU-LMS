# DSU-LMS / LENA — Next Steps

## Current state

- Students and faculty sign in with Google and complete a profile. Faculty can
  create courses and topics and upload course-wide or topic-specific PDFs.
- Topic quizzes use retrieved course material, show a source for each question,
  and show the supporting passage with answer feedback.
- Questions come from a per-topic question bank filled at ingestion and from a
  background prefetch of the next question for both possible answers, so
  answers return without waiting for the LLM. Each student sees a question at
  most once.
- Quiz sessions use MongoDB checkpoints and update topic mastery. Course access
  currently relies on matching departments, not explicit enrollment.
- Each completed quiz is saved once in `quiz_results`. The student dashboard
  shows topic mastery with the latest score, and the completion screen shows
  how mastery moved.
- Faculty see a class mastery heatmap (students vs topics) per course.
- Students can ask a grounded AI tutor about a topic; answers cite source
  pages and say so when the material does not cover the question.

## Next steps

1. **Let faculty review the question bank.** Questions are stored as
   `unreviewed`. Add a Course Studio view where faculty approve or reject them
   (approved questions are already served first, rejected ones never), and add
   a model check of each question against its source before it is served.
2. **Make quiz failures recoverable.** Handle malformed model responses without
   permanently ending the session, preserve answer feedback on resume, and
   align retrieval and model deadlines with the frontend request timeout.
   Verify the complete flow with uploaded material and unavailable services.
3. **Add explicit course enrollment.** Let faculty enroll students or provide
   a student enrollment flow. Authorize quizzes, tutoring, and course material
   against enrollment instead of department membership alone.
4. **Improve document management.** Make ingestion failures and readiness clear,
   and define how edits to topics, document replacement, and deletion update
   indexed material so citations and retrieval stay accurate.

## Known limits

- Topic mastery is stored per student and topic name, not per course, so two
  courses with the same topic name share one mastery value.

## Later

- Allow faculty to configure course- and topic-specific instructions for
  quizzes and tutoring.
- Explore hands-on topic sandboxes, additional material formats, and bulk course
  ingestion when those use cases are needed.
