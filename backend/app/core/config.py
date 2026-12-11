from functools import lru_cache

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
    def production_secret_must_be_configured(self):
        if self.environment == "production" and (
            self.secret_key == "change-me-before-deploying-this-application" or len(self.secret_key) < 32
        ):
            raise ValueError("Set a random SECRET_KEY with at least 32 characters in production")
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
