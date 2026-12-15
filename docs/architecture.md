# Architecture

React and Vite render the student workspace. FastAPI validates requests with Pydantic and calls services. SQLAlchemy maps the domain to PostgreSQL. Alembic applies versioned migrations.

```mermaid
flowchart LR
  UI["React application"] --> API["FastAPI application"]
  API --> DB[("PostgreSQL and pgvector")]
  API --> Files[("Private file storage")]
  API --> Models["Configurable AI providers"]
  Worker["Ingestion worker"] --> DB
  Worker --> Files
  Worker --> Models
```

## Data relationships

```mermaid
erDiagram
  USER ||--|| PROFILE : owns
  USER ||--o{ AUTH_SESSION : opens
  USER ||--o{ PASSWORD_RESET : requests
  USER ||--o{ DOCUMENT : uploads
  DOCUMENT ||--o{ CHUNK : contains
  USER ||--o{ CHAT_SESSION : opens
  CHAT_SESSION ||--o{ CHAT_MESSAGE : stores
  CHAT_MESSAGE ||--o{ USER_FEEDBACK : receives
  CHAT_MESSAGE ||--o| CONTENT_REPORT : receives
  USER ||--o{ SUBJECT : studies
  SUBJECT ||--o{ TOPIC : contains
  TOPIC ||--o| LEARNING_PROGRESS : tracks
  TOPIC o|--o{ QUIZ : assesses
  DOCUMENT o|--o{ QUIZ : grounds
  QUIZ ||--o{ QUIZ_QUESTION : contains
  QUIZ ||--o{ QUIZ_ATTEMPT : records
  QUIZ_ATTEMPT ||--o{ QUIZ_ANSWER : contains
  QUIZ_QUESTION ||--o{ QUIZ_ANSWER : receives
  USER ||--o{ STUDY_PLAN : creates
  STUDY_PLAN ||--o{ STUDY_TASK : schedules
  USER ||--o{ FLASHCARD_DECK : owns
  DOCUMENT o|--o{ FLASHCARD_DECK : grounds
  FLASHCARD_DECK ||--o{ FLASHCARD : contains
  FLASHCARD ||--o{ FLASHCARD_REVIEW : schedules
  USER ||--o{ AI_USAGE_LOG : generates
  USER ||--o{ STUDY_ACTIVITY : records
```

## Identity

A user owns one profile, many authentication sessions, and many password-reset records. The initial migration creates those four tables and enables the PostgreSQL vector extension. Registration and session creation commit together. Passwords use Argon2id. Access JWTs expire after a short interval and protected routes check that the session is active and that the current database role permits the action.

A refresh token is stored in a host-only HTTP-only cookie. The database stores its hash. The refresh transaction atomically replaces that hash. Password reset tokens are short-lived and single-use. The reset transaction updates the password and revokes existing sessions. Local development delivers email through Mailpit.

## PDF ingestion

An authenticated upload streams into an opaque, UUID-named file under `STORAGE_DIR`. The API stores document ownership and queues a job in one database transaction. A separate worker claims a job with a PostgreSQL row lock and a time-limited lease. The parser runs in a subprocess with a time limit and saves bounded, page-local chunks. A worker whose lease was replaced cannot publish results. Deletion hides the document immediately, then the worker removes its file and database rows. The development runtime starts the API and worker together. A deployed worker and API need access to the same private storage.

The library endpoint paginates within the signed-in student's documents. Metadata, extracted text, and file downloads each require ownership. The PDF library returns text excerpts, upload and extraction state, and a private download for the original.

## Retrieval and tutor chat

An indexing worker backfills extracted documents and writes embeddings in one transaction per document. A fingerprint binds an embedding to its provider, model, and dimension. Changing those settings queues a fresh index. The query scopes PostgreSQL cosine-distance ranking to the signed-in owner, the selected documents, and the active fingerprint. Results below the similarity threshold are omitted. [pgvector SQLAlchemy operators](https://github.com/pgvector/pgvector-python#sqlalchemy)

LangChain assembles a structured tutor prompt with recent conversation and retrieved text. The model's JSON output can identify excerpts by opaque IDs. The API validates the IDs against its retrieval results and creates citations from stored document and page metadata. It labels general answers separately and returns an insufficient-evidence response when an explicitly selected PDF cannot support an answer. Conversation and feedback queries enforce ownership. Provider telemetry stores model, timing, token counts when returned by the chat provider, and error codes.

## Quizzes and attempts

Whole-PDF quizzes sample extracted chunks across the selected document. Topic quizzes use the same ownership-scoped vector retrieval as the tutor. Generation validates the requested question count, question format, distinct questions, and source references before saving. The generation, listing, and quiz-taking APIs serialize public question data. A saved, owner-authorized attempt unlocks the review fields.

The submission transaction stores the score and one answer row per question, including skipped questions. A unique submission ID per quiz makes retries return the saved result, with a digest check for changes to the answers. Multiple-choice and true/false questions use deterministic grading. Written responses use a normalized match or the configured provider's rubric assessment. The quiz metadata and answer records feed topic-level analytics.

## Learning analytics

Subjects and topics have account-scoped normalized labels. A quiz attempt updates its topic aggregate in the same transaction as its answers. An idempotent retry retrieves the saved attempt without incrementing the aggregate. The learning migration backfills aggregates from existing quiz and answer rows.

Dashboard metrics and Recharts trends use quiz attempts, uploaded PDFs, tutor conversations, and measured activity windows. A window is scoped to its account and timestamp. The upsert keeps the greater observation when reports overlap. Streaks use the student's local dates. Topic assessment uses minimum evidence thresholds and favors the latest two attempts when enough questions were answered.

## Learning modules

Study plans use supported topics, priority based on demonstrated weakness, available days, daily minutes, and a deadline. Open sessions can be regenerated while completed sessions remain in the plan. Flashcard generation validates source references before saving. Each idempotent review creates a history event and updates the due date using an SM-2 schedule.

## Media and coding

The source model distinguishes PDFs, uploaded lectures, and YouTube links. FFmpeg extracts timed audio intervals for transcription. Imported captions retain their cue times. A YouTube source can also use an uploaded original audio file with the same timeline as the video. The worker applies the lecture transcription pipeline and keeps the link for timestamp playback. Video transcripts use the ingestion and retrieval workers with the same source ownership checks as PDFs. Tutor answers and generated practice cite stored timestamps for videos and page numbers for PDFs.

The voice service calls configured transcription and speech providers. Recordings remain in memory for the request. The live voice WebSocket checks the browser origin and an access token, bounds the recording size and duration, and sends status, transcript, saved answer, and audio segments. The student can close the turn to interrupt playback and record a follow-up in the same thread. Transcription uses the submitted turn and grounding runs before the answer is released. Image validation checks decoded format, dimensions, and file size before resizing and stripping metadata. Images are used for the vision request. The stored chat retains the question and answer. Coding Tutor wraps the general chat workflow with mode-specific instructions and processes code as text.

## API and live voice protocol

FastAPI publishes Swagger UI at `/docs` and the OpenAPI schema at `/openapi.json`. The REST API uses session-checked bearer tokens. Video and PDF downloads check ownership before the API opens the private source.

A browser opens `/ws/voice`, sends an access token, language, and optional conversation ID in its first JSON frame, then waits for readiness. Recordings arrive as binary frames and finish with a `finish` frame. The server sends the transcript, saved message, optional binary WAV clips, and a completion event. The authenticated token stays out of the URL. Closing the connection interrupts the current turn.

## Operations

Admin routes check the current database role. Account disabling revokes sessions, and account deletion queues private object cleanup alongside the database transaction. Production uses separate API and worker processes with a shared PostgreSQL database and private object storage. Local mode uses the filesystem. See the [deployment guide](deployment.md) for hosting and smoke checks.

Secrets and database credentials stay on the server. The production target uses a managed PostgreSQL service, private object storage, a persistent worker, and HTTPS.
