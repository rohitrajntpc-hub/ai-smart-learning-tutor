# Verification

The test suite uses disposable accounts, synthetic text, and the loopback provider in `backend/tests/fixtures/ai_provider.py`. The provider is enabled only for local verification. See [Windows setup](../README.md#verify-locally) for test commands.

| Requirement | Test coverage |
| --- | --- |
| Account and authorization | Registration, login, reset, refresh rotation, role enforcement, account deletion, and private file boundaries |
| RAG | Exact cosine ranking in pgvector, extracted-text matching without embeddings, overview coverage through the final page, irrelevant-query abstention, recognized page and timestamp citations, rejection of fabricated citation IDs, and owner-only retrieval |
| Quiz generation and grading | Schema and source validation, hidden answer keys, attempt persistence, repeated submission, and deterministic or rubric-based grading |
| Personalized study | Topic confidence thresholds, weak-topic recommendations, activities, saved study plans, and spaced-repetition review |
| Voice and media | Browser microphone capture, live connection and interruption, rejected origins and oversized frames, FFmpeg extraction, timestamped captions, authorized YouTube audio fallback, and validated image inputs |
| UI | Isolated theme and media upload component tests, plus desktop, mobile, and tablet interaction checks for forms, navigation, and the study tools |

For the AI browser checks, run `backend/tests/fixtures/ai_provider.py` in a separate PowerShell window and configure the disposable app in its launch window. The fixture listens on loopback and supplies deterministic chat, embedding, image, and speech responses.

```powershell
D:
cd D:\ai-smart-learning-tutor
Push-Location backend
.\.venv\Scripts\python.exe .\tests\fixtures\ai_provider.py
Pop-Location
```

In the app launch window, set the fixture values for that shell only before running the development server.

```powershell
D:
cd D:\ai-smart-learning-tutor
foreach ($service in 'LLM', 'EMBEDDING', 'STT', 'TTS', 'VISION') {
  Set-Item -Path "Env:${service}_PROVIDER" -Value 'openai-compatible'
  Set-Item -Path "Env:${service}_MODEL" -Value "fixture-$service"
  Set-Item -Path "Env:${service}_BASE_URL" -Value 'http://127.0.0.1:58132/v1'
  Set-Item -Path "Env:${service}_API_KEY" -Value 'fixture-only'
}
$env:LLM_BACKUP_PROVIDER = 'disabled'
$env:EMBEDDING_DIMENSIONS = '3'
$env:RAG_MIN_SIMILARITY = '0.75'
.\scripts\run-dev.ps1 -NoDocker
```

Set `DATABASE_URL` to a disposable database with migrations applied before starting the app. In the Playwright window set `$env:TUTOR_TEST_AI = '1'`. Set `TUTOR_TEST_BASE_URL` there if your test app runs on a nondefault port.

To run the database retrieval test, set `TUTOR_TEST_DATABASE_URL` to a migrated, disposable PostgreSQL database with pgvector. The labeled retrieval fixture measures precision and recall at two results for an osmosis query and checks a second query and an irrelevant query.

The opt-in smoke test sends six synthetic English and Hindi questions. It checks answers within and across languages, exact PDF and video citations, selected-source abstention, and a general answer without citations. These checks cover a small labeled sample. It creates a temporary account and deletes its database records. Use a migrated, disposable database. A hosted provider may bill these requests.

```powershell
D:
cd D:\ai-smart-learning-tutor\backend
$env:TUTOR_TEST_LIVE_AI = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_configured_provider_eval.py
```

For broader production evaluation, use an approved labeled set of PDF and lecture questions in both languages, with expected pages or time ranges and explicit unanswerable cases. Measure citation correctness and relevance and review answer faithfulness. No live-model quality score is reported by the deterministic suite. The weakness detector uses rule-based evidence thresholds. Training a scikit-learn model requires representative labeled learning records and a held-out evaluation set.

