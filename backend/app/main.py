import json
import logging
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text

from app.api import admin, analytics, auth, content, notifications, scheduling, social
from app.core.config import settings
from app.db import Base, engine


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"timestamp": self.formatTime(record), "level": record.levelname,
                "logger": record.name, "message": record.getMessage()}
        for name in ("request_id", "method", "path", "status_code", "duration_ms", "user_id", "job_id"):
            value = getattr(record, name, None)
            if value is not None:
                data[name] = value
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
logger = logging.getLogger("reelgenius.api")


@asynccontextmanager
async def lifespan(application: FastAPI):
    Path(settings.media_dir).mkdir(parents=True, exist_ok=True)
    if settings.environment in {"development", "test"}:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ReelGenius AI API", version="1.0.0",
    description="Content discovery, AI assistance, scheduling and authorized publishing API.",
    docs_url="/docs", redoc_url="/redoc", openapi_url="/openapi.json", lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                   allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "X-Request-ID"])
_requests: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def request_controls(request: Request, call_next):
    started = time.monotonic()
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))[:80]
    address = request.client.host if request.client else "unknown"
    bucket = _requests[address]
    now = time.monotonic()
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if request.url.path.startswith("/api/") and len(bucket) >= settings.rate_limit_per_minute:
        response = JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": "60", "X-Request-ID": request_id})
        return response
    if request.url.path.startswith("/api/"):
        bucket.append(now)
    if int(request.headers.get("content-length", "0") or 0) > settings.max_request_bytes and request.url.path != "/api/v1/content/upload":
        return JSONResponse({"detail": "Request body is too large"}, status_code=413)
    response = await call_next(request)
    elapsed = round((time.monotonic() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    logger.info("request complete", extra={"request_id": request_id, "method": request.method,
                 "path": request.url.path, "status_code": response.status_code, "duration_ms": elapsed})
    return response


@app.get("/health", tags=["health"])
def health():
    database_ok = True
    redis_ok = False
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        database_ok = False
    try:
        redis_ok = bool(Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5).ping())
    except RedisError:
        redis_ok = False
    healthy = database_ok and (redis_ok or settings.environment != "production")
    return JSONResponse(
        {
            "status": "ok" if healthy else "degraded",
            "database": "ok" if database_ok else "unavailable",
            "redis": "ok" if redis_ok else "unavailable",
            "mock_integrations": settings.mock_integrations,
        },
        status_code=200 if healthy else 503,
    )


v1 = "/api/v1"
for route in (auth.router, content.router, social.router, scheduling.router,
              analytics.router, notifications.router, admin.router):
    app.include_router(route, prefix=v1)
