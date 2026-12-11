from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ReelGenius AI"
    environment: str = "development"
    database_url: str = "sqlite:///./reelgenius.db"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = "change-me-before-deploying-this-application"
    token_expire_minutes: int = 60 * 24
    frontend_url: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"
    media_dir: str = "./media"
    max_upload_mb: int = 500
    allowed_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 120
    admin_emails: str = ""
    mock_integrations: bool = True
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    youtube_api_key: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    meta_graph_api_version: str = "v27.0"
    instagram_redirect_uri: str = "http://localhost:8000/api/v1/social/instagram/callback"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "ReelGenius AI <notifications@example.com>"
    max_request_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_configuration(self):
        self.environment = self.environment.strip().lower()
        if self.environment not in {"production", "prod"}:
            return self

        self.environment = "production"
        if self.secret_key == "change-me-before-deploying-this-application" or len(self.secret_key) < 32:
            raise ValueError("Set a random SECRET_KEY with at least 32 characters in production")

        database = urlsplit(self.database_url)
        if database.scheme in {"postgres", "postgresql"}:
            scheme = "postgresql+psycopg"
            self.database_url = f"{scheme}://{self.database_url.split('://', 1)[1]}"
            database = urlsplit(self.database_url)
        if (
            database.scheme != "postgresql+psycopg"
            or not database.hostname
            or not database.username
            or database.path in {"", "/"}
        ):
            raise ValueError("Production DATABASE_URL must point to PostgreSQL")
        if database.hostname.casefold() in {"localhost", "127.0.0.1", "::1", "postgres", "db"}:
            raise ValueError("Production DATABASE_URL cannot point to localhost")

        redis = urlsplit(self.redis_url)
        if redis.scheme not in {"redis", "rediss"} or not redis.hostname:
            raise ValueError("Production REDIS_URL must point to Redis or Render Key Value")
        if redis.hostname.casefold() in {"localhost", "127.0.0.1", "::1", "redis"}:
            raise ValueError("Production REDIS_URL cannot point to localhost")

        for name, value in (("FRONTEND_URL", self.frontend_url), ("API_PUBLIC_URL", self.api_public_url)):
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https" or not parsed.hostname
                or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
                or parsed.username or parsed.password
                or parsed.hostname.casefold() in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError(f"Production {name} must be an HTTPS origin")

        origins = self.cors_origins
        if not origins:
            raise ValueError("Production ALLOWED_ORIGINS must include the frontend HTTPS origin")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https" or not parsed.hostname
                or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
                or parsed.username or parsed.password or "*" in parsed.netloc
                or parsed.hostname.casefold() in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("Production ALLOWED_ORIGINS must contain exact HTTPS origins")
        frontend_origin = f"{urlsplit(self.frontend_url).scheme}://{urlsplit(self.frontend_url).netloc}"
        normalized_origins = {f"{urlsplit(origin).scheme}://{urlsplit(origin).netloc}" for origin in origins}
        if frontend_origin not in normalized_origins:
            raise ValueError("Production ALLOWED_ORIGINS must include FRONTEND_URL")

        if not Path(self.media_dir).is_absolute():
            raise ValueError("Production MEDIA_DIR must be an absolute mounted storage path")
        if self.mock_integrations:
            raise ValueError("Set MOCK_INTEGRATIONS=false in production to prevent demo publishing")

        if bool(self.google_client_id) != bool(self.google_client_secret):
            raise ValueError("Configure both Google OAuth credentials or neither")
        if bool(self.meta_app_id) != bool(self.meta_app_secret):
            raise ValueError("Configure both Meta OAuth credentials or neither")
        if any((self.smtp_host, self.smtp_username, self.smtp_password)) and not all(
            (self.smtp_host, self.smtp_username, self.smtp_password)
        ):
            raise ValueError("Configure all SMTP connection settings or none")

        return self

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.allowed_origins.split(",") if item.strip()]

    @property
    def administrator_emails(self) -> set[str]:
        return {item.strip().lower() for item in self.admin_emails.split(",") if item.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
