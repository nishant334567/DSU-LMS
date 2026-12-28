# LENA

LENA (Learning Experience & Nurturing Agent) is a planned AI-powered learning
assistant. Its Learning, Quiz, and Recommendation agents will eventually be
coordinated with LangGraph.

The prototype includes a student dashboard and a FastAPI backend. MongoDB is
wired in `backend/app/mongodb.py`; agents and LLM integration have not been
implemented.

## Structure

- `frontend/`: Next.js student dashboard.
- `backend/app/`: FastAPI entry point and directories for future API, agents,
  orchestration, tools, database, schemas, and core code.
- `backend/requirements.txt`: initial Python dependencies.
- `data/seed/`: fictional JSON seed data; `docs/` is reserved for documentation.
- `.env.example`: configuration template. Copy it to `.env`; `backend/app/mongodb.py` loads `MONGODB_URI` and `DB_NAME` from it.

Empty directories exist locally but are not tracked by Git until files are added.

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

The dashboard API reads the synthetic JSON files from `data/seed/`.

## Run the dashboard

With the backend running, from `frontend/`:

```sh
npm install
npm run dev
```

Open `http://localhost:3000` and enter a student ID from the seed data.
Requests are proxied to `http://127.0.0.1:8000`; set `BACKEND_URL` before
starting Next.js if the backend runs elsewhere. The proxy timeout is three minutes
in case a quiz question has to be generated live. Performance combines published
marks by total marks. The Topic mastery card shows each quiz topic's BKT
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
must cite a valid source passage, but no model yet reviews them against it, so
this is not a guarantee of correctness. A quiz cannot start without material.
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

### Question bank and prefetch

Quiz answers return quickly because questions are prepared ahead of time:

- **Bank at ingestion:** when a document's status check first sees
  `completed`, the backend fills the `question_bank` collection in the
  background with up to 4 easy, 4 medium and 4 hard questions per topic
  (`unreviewed`), based only on that document. Topics it doesn't teach are
  skipped. To fill from all of a course's material, faculty can call
  `POST /api/v1/courses/{course_id}/question-bank/refill`;
  `GET /api/v1/courses/{course_id}/question-bank` shows the counts.
- **Prefetch:** whenever a question is shown, the API predicts the next
  difficulty for a right and a wrong answer (BKT) and generates one question
  for each in the background. Slots live in `quiz_prefetch` by session, so a
  resumed session finds them. The last question gets no prefetch.
- **Serving order:** the session's prefetched question (waiting up to 5
  seconds if it is still generating), then an unseen bank question, then a
  live generation, then the bank at the nearest other difficulty.
- **Nothing is wasted:** every live question is stored in the bank, so an
  unused or late prefetch serves later sessions.
- **Never twice:** `student_seen_questions` records each question served to a
  student under a unique index.
- **Saved results:** a finished quiz is stored once in `quiz_results`, keyed by
  session ID, with score and mastery before and after.

Retrieved material is cached per topic for 10 minutes and refreshed when new
material finishes ingesting.

## Run the tests

The backend tests use a real MongoDB in a throwaway `DSU-LMS-test` database
and a fake LLM, so no API key or RAG service is needed:

```sh
docker run -d --name lena-mongo -p 27017:27017 mongo:7   # if MongoDB isn't running
python -m pip install -r backend/requirements-dev.txt
cd backend
python -m pytest
```

## Seed document schemas

`backend/app/schemas/` contains Pydantic models for the ten seed collections.
They validate seed document shapes and values; they are not yet API request or
response models and do not connect to MongoDB. Existing `_id` strings map to the
Python attribute `id`; serialize with `model_dump(by_alias=True)` to use `_id`.
Assessment results use `result_id` instead and do not invent an `_id` field.

Dates and timestamps are parsed into Python `date` and `datetime` objects. For
JSON-compatible seed documents, use `model_dump(mode="json", by_alias=True,
exclude_unset=True)`. MongoDB integration must explicitly choose a storage
representation for date-only values and handle MongoDB-generated IDs for
assessment results; neither is configured here.
