# DSU-LMS / LENA — Next Steps

## Current state

- Students and faculty sign in with Google and complete a profile. Faculty can
  create courses and topics and upload course-wide or topic-specific PDFs.
- Topic quizzes use retrieved course material, show a source for each question,
  and show the supporting passage with answer feedback.
- Questions are generated per document at ingestion and start as pending.
  Faculty edit, approve or reject them per document, and quizzes serve only
  approved ones, pulled per topic. Each student sees a question at most once.
- Deleting or replacing a document removes its questions.
- Quiz sessions use MongoDB checkpoints and update topic mastery. Course access
  currently relies on matching departments, not explicit enrollment.
- Each completed quiz is saved once in `quiz_results`. The student dashboard
  shows topic mastery with the latest score, and the completion screen shows
  how mastery moved.
- Faculty see a class mastery heatmap (students vs topics) per course.
- Students can ask a grounded AI tutor any question; answers cite source
  pages and say so when the material does not cover the question.

## Next steps

1. **Delete material from the RAG service.** Add a delete endpoint there and
   call it when a document is deleted or replaced. Until then the LMS ignores
   leftover chunks, but they still take up places in search results.
2. **Make quiz failures recoverable.** Handle malformed model responses without
   permanently ending the session, preserve answer feedback on resume, and
   align retrieval and model deadlines with the frontend request timeout.
   Verify the complete flow with uploaded material and unavailable services.
3. **Add explicit course enrollment.** Let faculty enroll students or provide
   a student enrollment flow. Authorize quizzes, tutoring, and course material
   against enrollment instead of department membership alone.
4. **Improve document management.** Make ingestion failures and readiness clear,
   and define how edits to topics update indexed material so citations and retrieval stay accurate.

## Known limits

- Topic mastery is stored per student and topic name, not per course, so two
  courses with the same topic name share one mastery value.

## Later

- Allow faculty to configure course- and topic-specific instructions for
  quizzes and tutoring.
- Explore hands-on topic sandboxes, additional material formats, and bulk course
  ingestion when those use cases are needed.
