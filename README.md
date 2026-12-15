# AI Smart Learning Tutor

AI Smart Learning Tutor is a personal study workspace for English and Hindi. Study private PDFs and lecture videos, ask questions with page and timestamp citations, solve image questions, take quizzes, follow a study plan, and review flashcards. The app also includes voice and coding tutors, student analytics, and an admin dashboard. See [architecture](docs/architecture.md) and the [deployment guide](docs/deployment.md).

## Windows setup

Use PowerShell. The repository should be located at `D:\ai-smart-learning-tutor`. Install CPython 3.12 or newer, Node.js 24 LTS, Git, and Docker Desktop with the WSL 2 Linux engine. Start Docker Desktop and wait for its engine to become ready.

```powershell
D:
cd D:\ai-smart-learning-tutor
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\scripts\setup-windows.ps1
.\scripts\run-dev.ps1
```

The setup script generates local secrets, installs dependencies, starts PostgreSQL and Mailpit, and applies Alembic migrations. Local database files live in `data\postgres`. The scripts keep your existing `.env` on subsequent runs. Use `-PrepareOnly` to install dependencies and create the local environment before Docker is available.

- App at [localhost:5173](http://localhost:5173)
- Swagger API docs at [localhost:8000/docs](http://localhost:8000/docs)
- Database health check at [localhost:8000/health](http://localhost:8000/health)
- Local password-reset inbox at [localhost:8025](http://localhost:8025)

For a password reset, register with an example address, request a reset through the sign-in page, and open the message in Mailpit. Use a real SMTP provider outside local development. Configure its sender and connection in `.env`. Press Ctrl+C to stop Vite, FastAPI, and both PDF workers. To stop the development containers while keeping the database files, run `docker compose stop` at the project root.

## Supabase without Docker

1. Run `.\scripts\setup-windows.ps1 -PrepareOnly` to generate `.env`.
2. In a **development** Supabase project, open **Connect** and copy the PostgreSQL direct connection URI. For an IPv4-only network, use the session pooler on port 5432 if the direct endpoint is unreachable. Use the database password, URL-encoded as needed.
3. Set `DATABASE_URL` in the root `.env`. Change the URI scheme to `postgresql+psycopg://` and append `?sslmode=require` if connection parameters are absent. If Supabase already installed pgvector, the extension migration leaves it in place.
4. For email delivery, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and `SMTP_STARTTLS` for a STARTTLS-capable relay.
5. Run the commands below.

```powershell
.\scripts\setup-windows.ps1 -NoDocker
.\scripts\run-dev.ps1 -NoDocker
```

## Study PDF library

1. Sign in and open **My Documents**.
2. Pick or drag in one text-based PDF. The default limit is 15 MB and 300 pages.
3. When the file is ready, select it and use the page controls to browse extracted text. You can search by filename, download the original PDF, or delete it.
4. If the PDF has an error, the details panel displays the reason. Upload an unlocked or OCR-processed copy when needed.

`run-dev.ps1` launches the worker automatically. Jobs survive API or worker restarts. The worker saves page numbers with extracted text and retries temporary failures. For development diagnostics, read `backend\logs\pdf-worker.log`. The `MAX_PDF_*` and `PDF_*` settings in `.env.example` control upload size, extraction limits, chunking, and processing time.

## Enable the AI Tutor

Stop the development servers before editing the root `.env`. To enter an OpenAI API key with a masked PowerShell prompt, run `.\scripts\configure-tutor.ps1` from the project root. For manual OpenAI setup, set the following values. Use a chat model available to your API project and keep your key in `.env` only. [OpenAI developer quickstart](https://developers.openai.com/api/docs/quickstart)

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=your-enabled-chat-model
LLM_API_KEY=your-api-key
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=384
```

When both providers use OpenAI, embeddings reuse `LLM_API_KEY` unless `EMBEDDING_API_KEY` is set. The OpenAI embedding adapter sets the requested vector size for third-generation embedding models. [OpenAI embeddings API reference](https://developers.openai.com/api/reference/resources/embeddings/methods/create)

### Gemini free tier

Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey). Stop the app and run the setup command from the project root. If the script prompts you to copy the key, click Copy in Google AI Studio, return to PowerShell, and press Enter without pasting. Start the app once the script confirms the settings were saved.

```powershell
.\scripts\configure-tutor.ps1 -Provider Gemini -FromClipboard
.\scripts\run-dev.ps1
```

The preset uses Gemini 3.5 Flash-Lite through Google's OpenAI-compatible endpoint. Use a project on Google's free tier to stay within its free limits. The preset changes chat settings. **Ask about this PDF** uses extracted excerpts when embeddings are unavailable. If you submit text or PDFs, Google may use prompts and excerpts sent to its free tier to improve its products. [Google model pricing and data use](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite)

### Groq backup

Create a key in [Groq Console](https://console.groq.com/keys). Run this from the project folder, paste the key into the hidden prompt, and restart the app.

```powershell
.\scripts\configure-tutor.ps1 -Provider Groq -AsBackup
```

The preset uses `openai/gpt-oss-20b` for text chat, quizzes, and flashcards. If the primary API hits its quota, rate limit, timeout, or a server error, the backup receives the prompt and any retrieved study excerpts. Check your account's [Groq limits](https://console.groq.com/docs/rate-limits). To use Groq as your primary provider, run the setup command without `-AsBackup`. To disable the backup, set `LLM_BACKUP_PROVIDER=disabled` and restart.

### Other compatible providers

For an OpenAI-compatible server, use `openai-compatible`, set the relevant `*_BASE_URL` to the server's API root (typically ending in `/v1`), and use the model names and vector size configured there. HTTP is supported for loopback servers. Hosted endpoints use HTTPS and require the relevant API key. The chat endpoint must return the requested JSON object. Set `LLM_JSON_MODE=false` only for compatible servers that accept the JSON instructions but lack the `response_format` parameter.

To run embeddings on your CPU, install `sentence-transformers` in `backend\.venv`, set `EMBEDDING_PROVIDER=local`, `EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, and `EMBEDDING_DIMENSIONS=384`. The local model downloads on first use. The chat model still uses its configured provider.

Rerun setup to apply the tutor migration, then start the app. Previously uploaded PDFs are queued for indexing automatically. Open **AI Tutor** to search your library, choose specific PDFs, or request a general explanation. When you use hosted providers, indexing sends extracted chunks to the embedding provider and tutoring sends the question, recent conversation, and retrieved excerpts to the chat provider.

## Scanned PDFs and study progress

On Windows, run `.\scripts\setup-ocr.ps1` once to install the English and Hindi recognition data. PDFs with scan-only pages are read locally by the document worker when those data files are available. Large scans can be split into smaller PDFs. The detail panel shows which uploads need review and how many pages are searchable. The Docker image includes English and Hindi data.

Open **Continue studying** on the dashboard to return to the last PDF page, video timestamp, or unfinished quiz in this browser. Video playback requests ranges of the private original and keeps owner authorization on each request.

## Local semantic search and spoken answers

On Windows, run `.\scripts\setup-local-ai.ps1` to install the optional runtimes and verified model files. In the project `.env`, set the following values and restart.

```dotenv
EMBEDDING_PROVIDER=local-onnx
EMBEDDING_MODEL=multilingual-e5-small-int8
EMBEDDING_DIMENSIONS=384
RAG_MIN_SIMILARITY=0.77
TTS_PROVIDER=local
TTS_MODEL=piper
```

The indexing worker processes ready PDFs and video transcripts on the CPU. Study questions use the same local model, with extracted-text search available if indexing or embedding is unavailable. Existing chat and transcription providers still handle their configured tasks. Piper generates English or Hindi WAV audio on the server for **Prepare audio** and live Voice Tutor. These two local features use no API credentials. [Embedding model](https://huggingface.co/intfloat/multilingual-e5-small) · [Piper voices](https://huggingface.co/rhasspy/piper-voices)

## Check AI services

Open **Settings → AI services** for the configured chat, backup, search, image, audio transcription, and spoken-answer options. Refreshing the status reads the app configuration without sending a prompt to either provider.

Speech and image providers can reuse a saved chat credential when their provider type and API root match exactly. Use the same Gemini API root and an image-capable model in `VISION_*`. For Groq transcription, set `STT_PROVIDER=openai-compatible`, `STT_MODEL=whisper-large-v3-turbo` and `STT_BASE_URL=https://api.groq.com/openai/v1`. The configured Groq credential can be the primary or backup chat key. Device speech remains available when the browser offers it. When embeddings are unavailable, the tutor searches extracted text from ready sources in your study library.

Library chat can return a cited explanation or a clearly labeled general answer in the first model response. If the source pass cannot answer, the tutor still retries in general knowledge mode. Selected-source questions keep citation requirements. Recent tutor answers can include editable follow-up suggestions saved with the conversation.

## Practice with quizzes

Open **Quiz Practice**, choose a processed PDF, and enter the subject. Leave the topic blank to practice across the PDF or enter a topic to focus the quiz. If indexing is unavailable, the app searches the extracted text. Choose multiple choice, true/false, or short answer, along with the question count, difficulty, and language.

You can move between questions and refresh the current tab while preserving your draft. Submit the attempt to unlock the answer review. Results show your score, explanations, and source pages. You can review past attempts and retake a saved quiz. **Daily review** brings together up to five missed or skipped questions from the latest attempt on each quiz. Reveal the explanation, return to a cited source, or retake the quiz. A correct answer on the retake clears that question from the review.

Choose **Practice this concept** on a cited Tutor answer to open a three-question quiz draft focused on the cited PDF page or video timestamp. You can edit the draft before generating it.

Multiple-choice and true/false answers are scored against the saved keys. Short answers that match the saved answer or an accepted variant are scored directly. Other written answers are assessed against a question-specific rubric by the configured AI provider. If grading is interrupted, retry from the same draft.

## Read your learning analytics

**Overview** shows active study time, current PDFs in your library, completed quizzes, average score, study streak, and the next recommended activity. **Analytics** shows daily scores and study time for 7, 30, or 90 days. It also breaks down subject accuracy and classifies practiced topics.

Quiz scores include skipped questions. Topic accuracy uses answered questions. An assessment needs at least two attempts and four answered questions. When the two most recent attempts provide enough evidence, their accuracy drives the assessment. Scores below 70% suggest review, and scores of at least 85% are marked strong. The interface shows the answer count and whether the assessment uses recent or overall evidence.

Study time is estimated from recent interaction while a study tool is visible and focused. The next activity can link to a weak topic, a saved attempt, ready PDF or lecture material, or flashcards due for review. The server keeps the greatest recorded duration for each 30-second window so overlapping tabs and retries cannot add extra time. Submitting a quiz, asking the tutor a question, or recording active study counts toward the streak. Day boundaries follow your browser's time zone.

Database adapters that share prepared statements across pooled connections can set `DB_PREPARE_STATEMENTS=false`.

The learning migration backfills existing quiz attempts. Run the setup script with a database connection so it can read those records.

## Plan study sessions and review flashcards

Open **Learning Roadmap** to set a subject, target date, daily study time, and study days. The planner uses weak-topic evidence when it exists. Edit or add tasks, or reschedule open tasks while keeping completed work. The dashboard links to upcoming sessions.

Open **Flashcards** to generate a deck from a ready PDF or video. Flip each card, open the source, and rate recall to schedule the next review. Use Favorites to collect cards and History to see past ratings.

## Enable media features

- **Voice Tutor** offers microphone recording and an editable transcript as well as typed questions. Set `STT_PROVIDER`, `STT_MODEL`, and the corresponding credentials for transcription. For server-generated WAV audio, configure an available compatible speech model using `TTS_*`. The browser can read the answer aloud if its speech engine is available. **Live voice conversation** streams your recording to the tutor over a WebSocket and plays the response in segments as they arrive. End the turn or interrupt playback to ask a follow-up. It uses push-to-talk controls and saves the conversation.
- **Video Learning** accepts MP4 and WebM lecture uploads up to 80 MB and 15 minutes by default. Install FFmpeg and FFprobe for uploaded lectures. Attach matching UTF-8 VTT or SRT captions up to 2 MB to use their timestamps with no speech provider. If processing fails, replace the captions from the video details and retry with the stored lecture. Use `FFMPEG_PATH` and `FFPROBE_PATH` for custom locations. A YouTube source accepts an authorized VTT or SRT caption file. An administrator can also import editable captions using a properly scoped `YOUTUBE_CAPTIONS_TOKEN`. If captions are unavailable, choose **Transcribe original audio** and upload your authorized WAV, M4A, MP3, or WebM recording that matches the linked video from 0:00. The transcript retains the link and timestamps. For an unlinked lecture, upload its video file. [YouTube caption permissions](https://developers.google.com/youtube/v3/docs/captions/download)
- **AI Tutor** accepts JPEG, PNG, and WebP images up to 8 MB when `VISION_PROVIDER` and `VISION_MODEL` are configured. The app sends the processed image to the provider for the answer and saves the conversation text.
- **Coding Tutor** offers explanations, debugging suggestions, complexity analysis, hints, and practice questions using the configured chat model. It processes student code as text.

## Admin and account management

Create an account normally, then promote it from PowerShell while connected to the intended database.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.admin promote "admin@example.com"
Pop-Location
```

Sign in again to get the Admin link. It shows usage, users, uploads, reports, and registration settings. Students can report tutor answers and permanently delete their own accounts from Settings after confirming their password. A background worker removes stored source files.

## Verify locally

```powershell
D:
cd D:\ai-smart-learning-tutor
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic current
Pop-Location

Push-Location frontend
npm.cmd run build
npm.cmd run test:components
# Keep run-dev.ps1 open in another PowerShell window.
npm.cmd run test:e2e -- --project=desktop
# Restart the disposable app to reset its registration rate limit, then run the next project.
npm.cmd run test:e2e -- --project=mobile
# Restart again for tablet coverage.
$env:TUTOR_TEST_TABLET = '1'
npm.cmd run test:e2e -- --project=tablet
Pop-Location
```

The API tests use an isolated SQLite database and apply the Alembic migration. For the pgvector test, set `TUTOR_TEST_DATABASE_URL` to a migrated disposable PostgreSQL database. See [verification](docs/verification.md) for coverage. The Playwright suite uses Google Chrome on Windows by default and creates throwaway accounts in the running development database. Set `$env:TUTOR_TEST_BROWSER = "msedge"` to use Microsoft Edge. Run it against your local or disposable development environment. Provider-backed tutor and quiz browser tests use the loopback fixture in `backend/tests/fixtures/ai_provider.py` and are enabled only with `TUTOR_TEST_AI=1`. Those tests verify integration and source selection with deterministic responses. Live answer quality requires a configured provider. If Vite runs on another port, set `$env:TUTOR_TEST_BASE_URL` to its URL before running Playwright.

## Windows troubleshooting

| Issue | Fix |
|---|---|
| Script execution blocked | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force` in the current PowerShell window. |
| `npm.ps1` blocked | Use `npm.cmd` in PowerShell. |
| Docker CLI can’t find the Linux engine | Open Docker Desktop and select Linux containers. Run `docker info`. Check virtualization and WSL 2 with `wsl --status` and update WSL with `wsl --update` if needed. Run those checks from a normal PowerShell session if a restricted shell denies WSL access. |
| PostgreSQL cannot initialize `data\postgres` | Check Docker’s access to D: and the container logs with `docker compose logs db`. Start with a fresh directory only when it contains no needed data. Use Supabase if Docker Desktop cannot use the drive mount. |
| Port already in use | Identify the listener with `Get-NetTCPConnection -State Listen -LocalPort 5173,8000,5432,1025,8025`. Set the corresponding port in `.env`. For a Vite port change, update both `APP_URL` and `CORS_ORIGINS`. If Mailpit's inbox port is occupied, change its host mapping in `compose.yaml`. |
| npm reports EPERM during setup | Stop the development server with Ctrl+C before rerunning setup. Windows locks native dependencies in use by Vite. |
| Long paths during dependency install | Keep the project at the D: root. Enable Win32 long paths on machines that require deeper paths and reopen the PowerShell session. |
| Password reset email never arrives | Check the SMTP settings and the API log under `backend\logs`. With local Compose, open the Mailpit inbox and verify the SMTP port in `.env`. |
| Tutor cannot answer or cite a PDF | Check the provider/model settings and the index worker log. Select a PDF marked Ready in the tutor source picker. Retry indexing if the status shows a failure. |
| PDF remains queued | Ensure the PDF worker is running. Check the API and PDF worker logs and verify Alembic is up to date. |
| Backend returns an unavailable database error | Check the database URL and that migrations ran. With local Compose, run `docker compose ps` and inspect the database container logs. |

`.env`, uploaded files, logs, the local database, and dependency directories are ignored by Git. Production hosting should use HTTPS, secure cookies, a specific origin allowlist, and same-origin routing for `/api` or a same-site API hostname. Configure shared rate limiting before running multiple public API workers.
