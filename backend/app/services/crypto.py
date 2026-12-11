import base64
import hashlib
import subprocess
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from cryptography.fernet import Fernet, InvalidToken
from PIL import Image

from app.core.config import settings
from app.core.security import create_token, decode_token


def fingerprint(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme and parts.netloc:
        normalized = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))
    else:
        normalized = value.strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def video_perceptual_hash(path: str) -> str | None:
    """Return a difference hash for the first frame, if ffmpeg is installed."""
    try:
        frame = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", str(Path(path)),
             "-frames:v", "1", "-vf", "scale=9:8", "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, timeout=15, check=True,
        ).stdout
        image = Image.open(BytesIO(frame)).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(image.getdata())
        bits = [int(pixels[row * 9 + col] > pixels[row * 9 + col + 1]) for row in range(8) for col in range(8)]
        return f"{sum(bit << index for index, bit in enumerate(bits)):016x}"
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def media_access_url(user_id: str, file_path: str) -> str:
    filename = Path(file_path).name
    token = create_token(f"{user_id}:{filename}", kind="media", expires_minutes=60)
    return f"{settings.api_public_url.rstrip('/')}/media/{user_id}/{filename}?sig={token}"


def validate_media_access_token(token: str, user_id: str, filename: str) -> bool:
    try:
        payload = decode_token(token, expected_kind="media")
        return payload.get("sub") == f"{user_id}:{filename}" and Path(filename).name == filename
    except Exception:
        return False


def encrypt_secret(value: str) -> str:
    """Encrypt a social access token with authenticated Fernet encryption."""
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode("utf-8")).digest())
    return Fernet(key).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode("utf-8")).digest())
    try:
        return Fernet(key).decrypt(value.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Stored credential could not be authenticated") from exc
