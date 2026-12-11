# Architecture and data model

## Service boundaries

- **Frontend:** Next.js App Router, React, TypeScript, and Tailwind CSS. A small API helper attaches the current bearer token. The UI owns presentation state; business rules remain in FastAPI.
- **API:** FastAPI routers group authentication, content/discovery/AI, social accounts, schedules, analytics, notifications, and admin operations. Pydantic validates every write. User IDs are derived from JWTs; resource queries are scoped to that owner.
- **Persistence:** SQLAlchemy 2 models and Alembic manage PostgreSQL schema. SQLite is supported for local development and tests.
- **Async work:** Redis serves as an optional discovery cache and Celery broker/result backend. Beat enqueues due approved schedules; workers atomically claim jobs, publish, retry temporary network errors, persist status, and write notifications.
- **Providers:** YouTube Data API and Instagram Business Login are official API paths. LLM, OAuth, SMTP, and provider keys are read only from environment. The mock mode never makes external publishing calls.

## Data model

```mermaid
erDiagram
  USERS ||--o{ CONTENT : owns
  USERS ||--o{ SOCIAL_ACCOUNTS : connects
  USERS ||--o{ CONTENT_CATEGORIES : creates
  CONTENT_CATEGORIES |o--o{ CONTENT : groups
  CONTENT ||--o{ CAPTIONS : receives
  CAPTIONS ||--o{ HASHTAGS : suggests
  CONTENT ||--o{ PUBLISHING_SCHEDULES : schedules
  SOCIAL_ACCOUNTS |o--o{ PUBLISHING_SCHEDULES : targets
  USERS ||--o{ PUBLISHING_SCHEDULES : owns
  PUBLISHING_SCHEDULES ||--o{ PUBLISHING_JOBS : queues
  USERS ||--o{ ANALYTICS : measures
  USERS ||--o{ NOTIFICATIONS : receives
  USERS |o--o{ AUDIT_LOGS : triggers
```

Content URLs are fingerprinted per user. Uploaded content also has an exact SHA-256. If `ffmpeg` is installed, uploads receive a difference hash of their first video frame, and near-duplicates within five differing bits are flagged. This compares only media the user uploaded. There is no platform scraping, private content access, or automatic reposting of discovered videos.

Social access tokens are Fernet-encrypted with a key derived from `SECRET_KEY`; API response models never return them. Signed media URLs expire after one hour and are only issued for the matching user's uploaded file. Configure HTTPS and a provider-reachable `API_PUBLIC_URL` before using Instagram publishing.

## API surface

All application routes are under `/api/v1`; interactive Swagger UI is at `/docs`, ReDoc is at `/redoc`, and the OpenAPI schema is `/openapi.json`.

| Router | Main operations |
| --- | --- |
| `/auth` | register/login/me, password reset, Google OAuth |
| `/content` | list/create/delete, categories, video upload, per-item caption history |
| `/discovery/youtube` | search permitted public YouTube metadata |
| `/ai/captions` | caption, hashtags, summary, title suggestions |
| `/social` | list/remove accounts and Instagram OAuth callback |
| `/publishing/schedules` | schedule, approve/revoke approval, cancel |
| `/dashboard` and `/analytics` | aggregate counts, daily series, metric ingestion, data-based timing suggestions |
| `/notifications` | list/mark read |
| `/admin` | users, job state, audit log, health counts (admin only) |

## Operational rules

- Approval is required by default. A job without approval cannot be picked up by the worker.
- Publishing requires a stored uploaded file and an eligible connected account. Discovery links are intentionally rejected.
- Job claiming uses a conditional database update to protect against duplicate queue deliveries. A media container ID is persisted before publishing so temporary processing retries reuse it. If the final publish request times out or returns an ambiguous server error, the job fails for review rather than risking a duplicate post; provider validation errors are visible failures.
- Analytics shown in the dashboard are persisted platform metrics. The `/analytics/ingest` endpoint validates ownership and supports an authorized connector or operator delivering permitted metrics, including each post's original publish time. `/analytics/best-times` ranks UTC weekday/hour slots using the latest engagement snapshot per post and requires at least three posts with timing data. No default metrics are fabricated.
- `ENVIRONMENT=development` creates tables at app startup for convenience. Production uses `alembic upgrade head` before serving.
- The admin role is granted only when the account email is listed in the deployment-owned `ADMIN_EMAILS` setting at registration time.
