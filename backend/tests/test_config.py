import pytest
from pydantic import ValidationError

from app.core.config import Settings


def production_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "environment": "production",
        "secret_key": "a-cryptographically-random-production-key-over-32-chars",
        "database_url": "postgresql://app-user:ignored@postgres.internal/reelgenius",
        "redis_url": "rediss://redis.internal:6379/0",
        "frontend_url": "https://studio.example.com",
        "api_public_url": "https://api.example.com",
        "allowed_origins": "https://studio.example.com",
        "media_dir": "/app/media",
        "mock_integrations": False,
    }
    values.update(overrides)
    return Settings(**values)


def test_production_configuration_normalizes_render_postgres_url():
    settings = production_settings()
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.environment == "production"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"database_url": "sqlite:///./reelgenius.db"}, "DATABASE_URL"),
        ({"database_url": "postgresql://user:pass@localhost/reelgenius"}, "localhost"),
        ({"database_url": "postgresql://user:pass@postgres/reelgenius"}, "localhost"),
        ({"redis_url": "redis://localhost:6379/0"}, "REDIS_URL"),
        ({"redis_url": "redis://redis:6379/0"}, "localhost"),
        ({"frontend_url": "http://studio.example.com"}, "FRONTEND_URL"),
        ({"allowed_origins": "*"}, "ALLOWED_ORIGINS"),
        ({"mock_integrations": True}, "MOCK_INTEGRATIONS"),
        ({"media_dir": "./media"}, "MEDIA_DIR"),
        ({"secret_key": "short"}, "SECRET_KEY"),
    ],
)
def test_production_configuration_fails_closed(overrides, message):
    with pytest.raises(ValidationError, match=message):
        production_settings(**overrides)
