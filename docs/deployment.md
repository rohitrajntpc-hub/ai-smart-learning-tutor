# Deploy AI Smart Learning Tutor

## PostgreSQL

Create a separate managed PostgreSQL database for production, enable pgvector, and configure the FastAPI service with a `postgresql+psycopg://` URI and TLS. With Supabase, use the direct endpoint when reachable or its session pooler. If pgvector already resides in a dedicated schema, include that schema in the database role's search path. Run `python -m alembic upgrade head` before starting the new API. Migration 0005 reads and backfills earlier attempts, so apply it with a connected database. [Supabase PostgreSQL connections](https://supabase.com/docs/guides/database/connecting-to-postgres)

## Backend on Render or Railway

The root Docker build context uses `backend/Dockerfile` to install the API and FFmpeg. The image starts Uvicorn and both ingestion workers through `python -m app.production`. Configure the platform health check at `/health`. Use one deployment migration job before the service starts. `render.yaml` includes a Render pre-deploy command. Railway can use the same Dockerfile and a separate pre-deploy migration command. [Render Blueprint](https://render.com/docs/blueprint-spec)

Set `APP_ENV=production`, `COOKIE_SECURE=true`, a strong `JWT_SECRET`, the HTTPS frontend `APP_URL`, and its exact `CORS_ORIGINS`. Set `DATABASE_URL` and configure SMTP for reset emails. Enable the AI, embedding, vision, and speech providers you will offer. Keep their credentials in the backend environment. See `.env.example`.

Provide a private S3-compatible bucket for production with `STORAGE_BACKEND=s3`. Configure its endpoint, region, bucket, prefix, and credentials. The service account needs read, write, and delete permissions on that prefix. The API and workers stage files locally while processing and use the private bucket for persistence. Use a shared private bucket when running API and workers on separate services.

## Frontend on Vercel

Import the repository with `frontend` as the root. The included `vercel.json` routes direct visits to React. Use related HTTPS hostnames such as `learn.example.com` and `api.example.com` so browser refresh cookies work on the same site. Set the frontend `VITE_API_BASE_URL` to the API's HTTPS address with the `/api` suffix. Use the same frontend hostname in the API origin allowlist and password-reset URL. Live voice opens a secure WebSocket directly on the API hostname at `/ws/voice`. If you add an API proxy, enable WebSocket upgrades for this path. [Vercel Vite guide](https://vercel.com/docs/frameworks/frontend/vite)

## Windows smoke checks

Run from the project directory after configuring your own environments.

```powershell
D:
cd D:\ai-smart-learning-tutor

Push-Location backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location

Push-Location frontend
npm.cmd run build
npm.cmd run test:e2e -- --project=desktop
Pop-Location
```

For mobile and tablet verification, follow the [Windows test instructions](../README.md#verify-locally).

After deploy, open the frontend directly on a nested route, exercise login and refresh, upload and delete a disposable file, verify a password reset, and check the API and worker logs. Open `/docs` on the backend for the OpenAPI interface. Live provider behavior and service credentials should be smoke-tested using the actual deployment.

