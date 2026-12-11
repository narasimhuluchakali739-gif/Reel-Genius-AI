# ReelGenius AI

ReelGenius AI is a creator workspace for discovering public content references, writing AI-assisted captions, organizing owned video, preparing publishing schedules, and reviewing authorized performance data. Discovery results remain references. Only uploaded media may be scheduled, and every schedule requires approval before a worker can publish it.

## Architecture

```mermaid
flowchart LR
  Creator[Creator browser] --> Web[Next.js dashboard]
  Web --> API[FastAPI REST API]
  API --> DB[(PostgreSQL)]
  API --> Redis[(Redis cache and queue)]
  Redis --> Worker[Celery worker and beat]
  Worker --> Meta[Instagram Graph API]
  API --> YouTube[YouTube Data API]
  API --> LLM[LLM provider]
  API --> SMTP[SMTP notifications]
```

The backend uses modular FastAPI routers, Pydantic request validation, SQLAlchemy models, Alembic migrations, JWT sessions, bcrypt password hashing, encrypted social tokens, request rate limits, structured logs, and ownership checks on every user resource. The Next.js App Router frontend calls the REST API directly. Celery dispatches approved, due publishing jobs through Redis. Integrations use official APIs and switch to local mock responses when credentials are not configured.

See [architecture and data model](docs/architecture.md) and [deployment guide](docs/deployment.md).

## Features

- Email registration/login, short-lived access tokens, password reset by email, Google OAuth sign-in, and role-protected admin endpoints.
- Authorized YouTube Data API search, cached in Redis when available. A local inspiration feed is used if no YouTube API key is configured.
- Original AI captions, hashtags, title ideas, and summaries through the configured OpenAI-compatible API, with a deterministic mock generator in local development.
- Private account-owned library for MP4, MOV, M4V, and WebM uploads; size checks; exact SHA-256 duplicate detection; and optional first-frame perceptual matching when `ffmpeg` is installed.
- Instagram Business Login, encrypted access token storage, manual approval, scheduled publishing jobs, retry handling for temporary API failures, and success/failure notifications.
- Dashboard counts, weekly/monthly analytics, and publish-time recommendations from supplied authorized post metrics. The app does not invent audience figures.
- Responsive overview, discovery, library, AI Studio, calendar, analytics, settings, and admin screens.
- Docker Compose services for the web app, API, PostgreSQL, Redis, Celery worker, and Celery beat.

## Quick start (Docker)

1. Copy `.env.example` to `.env` and set a unique `SECRET_KEY` (at least 32 characters). Change `POSTGRES_PASSWORD` before sharing the deployment.
2. Run `docker compose up --build`.
3. Open [http://localhost:3001](http://localhost:3001). Register an account. API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

The local Compose configuration sets `MOCK_INTEGRATIONS=true`. Missing API credentials will not prevent account registration, sample YouTube discovery, or mock caption generation. Add the local Instagram demo channel in Settings to exercise scheduled mock publishing; it records a mock job and never contacts Instagram.

## Local development

Prerequisites: Python 3.11+, Node.js 22+, PostgreSQL/Redis (or use Docker for those services), and `ffmpeg` if you want perceptual duplicate checks.

```powershell
Copy-Item .env.example .env
python -m venv .venv
\.venv\Scripts\Activate.ps1
python -m pip install -e .\backend[dev]
Set-Location backend
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev -- --port 3001
```

For a database-free local preview, leave `DATABASE_URL=sqlite:///./reelgenius.db` in the backend environment. When using PostgreSQL, configure `DATABASE_URL` and run the migration before starting the API. The API calls Redis opportunistically for cache/queue health; start a Redis service for the full scheduler.

## Environment variables

All values are read from environment variables or the root `.env` file. The complete commented template is [.env.example](.env.example).

| Group | Variables |
| --- | --- |
| Core | `ENVIRONMENT`, `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `FRONTEND_URL`, `API_PUBLIC_URL`, `ALLOWED_ORIGINS`, `ADMIN_EMAILS` |
| Uploads | `MEDIA_DIR`, `MAX_UPLOAD_MB` |
| AI and discovery | `MOCK_INTEGRATIONS`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `YOUTUBE_API_KEY` |
| OAuth/publishing | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `META_APP_ID`, `META_APP_SECRET`, `META_GRAPH_API_VERSION`, `INSTAGRAM_REDIRECT_URI` |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` |

Never commit `.env`, provider keys, uploaded media, or production database credentials. Keep `SECRET_KEY` stable between deploys: it signs sessions, OAuth state, short-lived media links, and encrypts stored social tokens. A production configuration refuses the development fallback secret.

## OAuth and provider setup

- **Google:** Create a Google OAuth Web client and register `http://localhost:8000/api/v1/auth/google/callback` as a redirect URI. Set the two Google client variables. Production must use its HTTPS callback URL.
- **YouTube:** Create an API key with the YouTube Data API v3 enabled. Search uses the official `search.list` endpoint. Results are references only.
- **Instagram:** Create a Meta app with Instagram API with Instagram Login, configure the callback URI, and request `instagram_business_basic` and `instagram_business_content_publishing`. Account eligibility and Meta app review determine whether publishing is allowed. Configure `API_PUBLIC_URL` as a reachable HTTPS base URL so Instagram can fetch a short-lived signed upload link. Localhost cannot be fetched by Instagram.
- **AI:** Set `OPENAI_API_KEY` and `OPENAI_MODEL`. When absent, generated text comes from the built-in local sample generator.
- **Email:** Configure SMTP to deliver password reset and notification messages. Without SMTP, the API logs delivery status without exposing reset tokens.

## Testing

From the repository root:

```powershell
python -m pip install -e .\backend[dev]
python -m pytest .\backend\tests -q
Set-Location frontend
npm install
npm run typecheck
npm run build
```

Tests use an isolated SQLite database and mock HTTP providers; they do not publish content or require live credentials.

For personalized timing suggestions, analytics ingestion accepts the post's original `published_at` timestamp. The ranking uses the latest engagement snapshot per post, returns UTC slots after at least three posts have timing data, and shows no suggestion when that history is unavailable.

## Screenshots

Screenshots can be added here after the app is running with sample content. The dashboard is responsive and adapts to narrow mobile screens.

## Production checklist

- Set `ENVIRONMENT=production`, strong `SECRET_KEY` and PostgreSQL/Redis URLs; configure secrets in the host's secret store.
- Set exact HTTPS frontend/API origins, persistent private media storage, and a public HTTPS API URL for Instagram media fetches.
- Apply Alembic migrations as a release step; do not rely on development `create_all` in production.
- Configure and review OAuth redirects, API permissions, Meta app review, and provider rate limits.
- Use HTTPS at the load balancer, backups, log retention, and monitoring for database, Redis, worker, and SMTP services.
- Set `ADMIN_EMAILS` to a controlled allowlist before account registration; configured matching users receive the admin role.
# Reel-Genius-AI
