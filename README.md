# LENA

LENA (Learning Experience & Nurturing Agent) is an AI-powered learning
assistant: adaptive topic quizzes, a grounded AI tutor, and tools for faculty to
upload course material and review the questions generated from it.

## Structure

- `frontend/`: Next.js app. `app/page.js` holds sign-in and navigation,
  `components/` the views, and `lib/` the API client and helpers.
- `backend/app/`: FastAPI backend.
  - `api/`: HTTP endpoints; `api/schemas/` holds quiz and tutor request models.
  - `adaptive_quiz/`: the LangGraph quiz, with its nodes and services.
  - `tutor/`, `llm/`, `rag.py`: the AI tutor, the chat model and the RAG client.
  - `schemas/`: question models. `mongodb.py`: the database connection.
- `.env.example`: configuration template. Copy it to `.env`.

## Run the backend

From the project root, using Python 3.12:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cd backend
uvicorn app.main:app --reload
```

Visit `http://127.0.0.1:8000/` or `http://127.0.0.1:8000/health`.

## Run the dashboard

With the backend running, from `frontend/`:

```sh
npm install
npm run dev
```

Set `NEXT_PUBLIC_GOOGLE_CLIENT_ID` in `frontend/.env.local`, then open
`http://localhost:3000` and sign in with Google.
Requests are proxied to `http://127.0.0.1:8000`; set `BACKEND_URL` before
starting Next.js if the backend runs elsewhere. The proxy timeout is three
minutes. Performance combines published marks by total marks. The Topic mastery card shows each quiz topic's BKT
mastery and latest score from `GET /api/v1/students/{id}/quiz-progress`.
This prototype is intended for fictional data only.

Every page uses the layout in `frontend/components/AppShell.js`: a navigation
panel on the left, the page in the center and the AI tutor on the right. Both
side panels are open by default and collapse with the arrow in their header.

### Faculty course documents

After creating a course, faculty can upload PDFs immediately or use the
Documents button on an existing course. Each batch can cover the entire course
or one selected topic.
PDFs must contain selectable text and be at most 15 MiB each. Processing is
asynchronous; the page shows the ingestion status and any errors.

Start the RAG service at `http://127.0.0.1:8001` and its RabbitMQ/Celery
workers. The LMS backend uses `LMS_INGEST_API_KEY` from its environment, or
reads it from the sibling `../RAG/.env` file by default. Override the latter
with `RAG_ENV_FILE` and the service URL with `RAG_BASE_URL` when needed. The
key stays on the backend. The RAG index uses the LMS course's `_id` and either
the exact selected topic text or the reserved `__course_wide__` topic for
course-wide documents. Topic quizzes retrieve both kinds of material, require
an authenticated student in the course's department, and show a source for
each question and a supporting quote after the answer. Generated questions
must cite a valid source passage, and faculty approve them before students
see them.
Changing a course topic later does not retag previously uploaded documents.

### AI tutor

Students can ask any question in the AI tutor panel on the right of every page
(`POST /api/v1/tutor/ask`); there is no course or topic to choose. The backend
checks the student's session, then searches all material uploaded to the
courses they can access and keeps the most relevant passages. The model must
answer only from those passages and cite them; answers show their source pages.
When nothing is found, or the model cites nothing valid, the tutor says the
material doesn't cover the question instead of answering. The last few turns
are sent along for follow-up questions. Conversations are not stored.

### Class mastery heatmap

The Class mastery button on a faculty course opens a heatmap of every student
in the course's department against every topic, coloured by BKT mastery
(getting started, developing, proficient, not started) and grouped by each
student's average level. A callout names the topic where the largest share of
students is still getting started. Data comes from
`GET /api/v1/courses/{course_id}/mastery-heatmap`, open only to the course owner.

### Question bank and faculty review

Students only get questions that faculty approved:

- **Generation:** when a document's status check first sees `completed`, the
  backend fills the `question_bank` collection in the background with up to
  4 easy, 4 medium and 4 hard questions per topic, based only on that document.
  Topics it doesn't teach are skipped. Each question keeps its document ID
  (`source_resource_id`) and chunk ID (`source_chunk_id`) and starts as
  `pending`. To fill from all of a course's material, faculty can call
  `POST /api/v1/courses/{course_id}/question-bank/refill`.
- **Review:** a course's Documents page shows each document's pending and
  approved counts. Review questions opens its questions, where faculty can
  edit, approve or reject each one, or approve all pending ones.
- **Delete or replace:** both remove the document's questions. Replacing keeps
  the old document's coverage. The RAG service has no delete endpoint, so it
  still stores the old PDF and chunks; the LMS ignores chunks of documents it
  no longer lists.
- **Quizzes:** questions are pulled per topic across all documents, at the
  difficulty matching the student's mastery or else the nearest one. A quiz is
  shortened when fewer approved questions are left, and can't start with none.
- **Never twice:** `student_seen_questions` records each question served to a
  student under a unique index.
- **Saved results:** a finished quiz is stored once in `quiz_results`, keyed by
  session ID, with score and mastery before and after.

Retrieved material is cached per topic for 10 minutes and refreshed when
material is ingested, replaced or deleted.
