from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt_sha256", "bcrypt"], deprecated=["bcrypt"])
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_token(subject: str, *, kind: str = "access", expires_minutes: int | None = None) -> str:
    lifetime = expires_minutes if expires_minutes is not None else settings.token_expire_minutes
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": subject, "type": kind, "iat": now, "exp": now + timedelta(minutes=lifetime)},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def decode_token(token: str, *, expected_kind: str = "access") -> dict:
    payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    if payload.get("type") != expected_kind:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload
