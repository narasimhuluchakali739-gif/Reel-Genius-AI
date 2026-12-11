# Deployment guide

## Docker Compose

The Compose stack runs PostgreSQL, Redis, the FastAPI API, a Celery worker, Celery beat, and Next.js. Create `.env` from `.env.example`, configure secrets, and run:

```sh
docker compose up --build -d
docker compose logs -f api worker beat web
```

Compose waits for database and Redis health before applying migrations and starting the API. Check `/health` for API and database status. The local health endpoint reports Redis separately so the app can still be previewed when queue services are unavailable.

The Compose frontend listens on container port `3000` and is published at host port `3001` to avoid conflicts with other local web apps. Open `http://localhost:3001`; the API and Swagger UI are at `http://localhost:8000` and `http://localhost:8000/docs`. PostgreSQL, Redis, API, worker, beat, and web expose Compose health checks; worker, beat, and web wait for the API health check, which only passes after the migration command completes.

## Render or another managed host

Deploy the API and frontend as separate Docker web services, plus separate long-running Celery worker and Beat processes using the backend image. Provision managed PostgreSQL and Render Key Value (Redis-compatible) in the same region. Set the frontend's `NEXT_PUBLIC_API_URL` at build time and set the API's `API_PUBLIC_URL` to its externally reachable HTTPS origin.

The backend Docker image defaults to production mode and binds to Render's `PORT` (falling back to `8000` for local direct Docker use). Compose explicitly sets development mode locally. In Render, set the service's Dockerfile path to `backend/Dockerfile`; set `alembic upgrade head` as the paid service's pre-deploy command so schema upgrades finish before traffic switches. Render's pre-deploy command is unavailable on free web services; on those, use a controlled release command or a start command that runs the migration before Uvicorn. Do not run a migration by stamping or resetting the database.

Use Render's internal PostgreSQL and Key Value URLs. The app normalizes Render's standard `postgresql://` database URL to the installed psycopg 3 driver. Put the same `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, and production settings in the API, worker, and Beat services. `NEXT_PUBLIC_API_URL` must be available during the frontend Docker build.

The current upload implementation writes files to `MEDIA_DIR` on the local filesystem. Render's persistent disk is accessible to only one service, so a disk mounted on the API cannot be read by a separate Celery worker. The current architecture therefore needs a shared object-storage implementation before queued publishing can work reliably on Render. A disk on the API alone preserves upload files across that API service's restarts, but does not solve worker access; without a disk, uploaded media is ephemeral. Do not claim cross-service media persistence until object storage is implemented and verified.

Deploy the worker and Beat with the backend image and these commands:

```sh
celery -A app.worker.celery_app worker --loglevel=INFO
celery -A app.worker.celery_app beat --loglevel=INFO
```

Do not scale beat horizontally without a leader-election mechanism. Workers may scale horizontally because job claims are conditional in the database. Configure health checks, database backups, TLS, and service logs in the host. Store provider secrets in AWS Secrets Manager/SSM or Render environment groups rather than the image.

## Production settings

- `ENVIRONMENT=production`, a cryptographically random `SECRET_KEY` (32+ characters), `DATABASE_URL`, `REDIS_URL`.
- Exact HTTPS `FRONTEND_URL`, `ALLOWED_ORIGINS`, and externally reachable HTTPS `API_PUBLIC_URL`.
- Provider app secrets, SMTP passwords, and AI keys from the host's secret store. Render-managed PostgreSQL credentials belong in `DATABASE_URL`; `POSTGRES_PASSWORD` is only used by the local Compose database.
- `MEDIA_DIR` must be an absolute path. A single-service persistent disk does not provide storage shared with the worker; use shared object storage before enabling production publishing.
- Set a small controlled `ADMIN_EMAILS` list. Register those addresses only after the deployment secret is configured.
- Add OAuth callback URLs exactly as registered in Google and Meta developer consoles.
- Set `MOCK_INTEGRATIONS=false` after real provider credentials and account eligibility are confirmed.
- Set `OPENAI_API_KEY` for live caption and idea generation. Production no longer falls back to sample AI results when that key is missing.

## Release and rollback

1. Build and typecheck frontend and backend images.
2. Back up PostgreSQL and run `alembic upgrade head` as a release step.
3. Roll out API, worker, beat, and web services; check `/health`, Swagger, and the admin job overview.
4. If rollback is needed, redeploy prior images. Apply a reviewed migration downgrade only when the schema change is reversible and data retention has been checked.

The initial migration is the schema baseline. Future schema changes should add forward-only, reviewed Alembic revisions rather than editing the baseline after release.
