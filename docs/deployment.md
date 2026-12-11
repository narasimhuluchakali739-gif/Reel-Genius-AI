# Deployment guide

## Docker Compose

The Compose stack runs PostgreSQL, Redis, the FastAPI API, a Celery worker, Celery beat, and Next.js. Create `.env` from `.env.example`, configure secrets, and run:

```sh
docker compose up --build -d
docker compose logs -f api worker beat web
```

Compose waits for database and Redis health before applying migrations and starting the API. Check `/health` for API and database status. The local health endpoint reports Redis separately so the app can still be previewed when queue services are unavailable.

The Compose frontend listens on container port `3000` and is published at host port `3001` to avoid conflicts with other local web apps. Open `http://localhost:3001`; the API and Swagger UI are at `http://localhost:8000` and `http://localhost:8000/docs`. PostgreSQL, Redis, API, worker, beat, and web expose Compose health checks; worker, beat, and web wait for the API health check, which only passes after the migration command completes.

## AWS or Render

Build `backend/Dockerfile` and `frontend/Dockerfile` as separate web services. Provision managed PostgreSQL and Redis; mount durable, access-controlled storage at `/app/media` for the API and worker. Run `alembic upgrade head` once as a release command. Set the frontend's `NEXT_PUBLIC_API_URL` at build time and set the API's `API_PUBLIC_URL` to its externally reachable HTTPS origin.

Deploy separate long-running worker and beat processes with the backend image:

```sh
celery -A app.worker.celery_app worker --loglevel=INFO
celery -A app.worker.celery_app beat --loglevel=INFO
```

Do not scale beat horizontally without a leader-election mechanism. Workers may scale horizontally because job claims are conditional in the database. Configure health checks, database backups, TLS, and service logs in the host. Store provider secrets in AWS Secrets Manager/SSM or Render environment groups rather than the image.

## Production settings

- `ENVIRONMENT=production`, a cryptographically random `SECRET_KEY` (32+ characters), `DATABASE_URL`, `REDIS_URL`.
- Exact HTTPS `FRONTEND_URL`, `ALLOWED_ORIGINS`, and externally reachable HTTPS `API_PUBLIC_URL`.
- `POSTGRES_PASSWORD`, provider app secrets, SMTP passwords, and AI keys from the host's secret store.
- Persistent media storage shared between the API and worker. Keep the directory private; the API exposes only expiring signed URLs for uploaded files.
- Set a small controlled `ADMIN_EMAILS` list. Register those addresses only after the deployment secret is configured.
- Add OAuth callback URLs exactly as registered in Google and Meta developer consoles.
- Set `MOCK_INTEGRATIONS=false` after real provider credentials and account eligibility are confirmed.

## Release and rollback

1. Build and typecheck frontend and backend images.
2. Back up PostgreSQL and run `alembic upgrade head` as a release step.
3. Roll out API, worker, beat, and web services; check `/health`, Swagger, and the admin job overview.
4. If rollback is needed, redeploy prior images. Apply a reviewed migration downgrade only when the schema change is reversible and data retention has been checked.

The initial migration is the schema baseline. Future schema changes should add forward-only, reviewed Alembic revisions rather than editing the baseline after release.
