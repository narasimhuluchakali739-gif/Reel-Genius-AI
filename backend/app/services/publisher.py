import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.core.config import settings
from app.models import Content, PublishingJob, PublishingSchedule, SocialAccount
from app.services.crypto import decrypt_secret, media_access_url


class TemporaryPublishError(RuntimeError):
    pass


class AmbiguousPublishError(ValueError):
    """The provider may have published, but the request outcome was not confirmed."""


def publish(schedule: PublishingSchedule, content: Content, account: SocialAccount | None, job: PublishingJob) -> str:
    if content.origin == "discovery" or not content.file_path:
        raise ValueError("Only uploaded, user-owned media can be published")
    if not Path(content.file_path).is_file():
        raise ValueError("Uploaded video file is missing")
    if not account:
        # Local demo behavior is explicit and never sends a post to a social network.
        if settings.mock_integrations:
            return f"mock-{job.id}"
        raise ValueError("Connect an eligible Instagram account before publishing")
    if account.platform != "instagram" or not account.is_eligible:
        raise ValueError("Connected account cannot publish through the API")
    if settings.mock_integrations and not account.access_token_encrypted:
        return f"mock-{job.id}"
    if not account.access_token_encrypted:
        raise ValueError("Connected Instagram account has no access token")
    if account.token_expires_at:
        expires_at = account.token_expires_at
        expires_at = expires_at.replace(tzinfo=UTC) if expires_at.tzinfo is None else expires_at.astimezone(UTC)
        if expires_at <= datetime.now(UTC):
            raise ValueError("Instagram access token expired; reconnect the account")
    if not settings.api_public_url.startswith("https://"):
        raise ValueError("Instagram publishing requires a publicly reachable HTTPS media URL")
    token = decrypt_secret(account.access_token_encrypted)
    api = f"https://graph.instagram.com/{settings.meta_graph_api_version}"
    media_url = media_access_url(content.user_id, content.file_path)
    try:
        container_id = job.external_post_id
        if not container_id:
            create = httpx.post(f"{api}/{account.platform_user_id}/media", data={
                "media_type": "REELS", "video_url": media_url, "caption": schedule.caption,
                "share_to_feed": "true", "access_token": token,
            }, timeout=30)
            if create.status_code >= 500 or create.status_code == 429:
                raise TemporaryPublishError(f"Instagram temporary error ({create.status_code})")
            create.raise_for_status()
            container_id = str(create.json()["id"])
            # The worker persists this ID on temporary failures so retries reuse the container.
            job.external_post_id = container_id
        for _ in range(20):
            status_response = httpx.get(f"{api}/{container_id}", params={"fields": "status_code", "access_token": token}, timeout=15)
            if status_response.status_code >= 500 or status_response.status_code == 429:
                raise TemporaryPublishError(f"Instagram temporary error ({status_response.status_code})")
            status_response.raise_for_status()
            state = status_response.json().get("status_code")
            if state == "FINISHED":
                break
            if state == "ERROR":
                raise ValueError("Instagram could not process this video")
            time.sleep(3)
        else:
            raise TemporaryPublishError("Instagram media processing timed out")
        try:
            publish_response = httpx.post(f"{api}/{account.platform_user_id}/media_publish", data={
                "creation_id": container_id, "access_token": token,
            }, timeout=30)
        except httpx.TimeoutException as exc:
            raise AmbiguousPublishError("Instagram may have accepted this post; verify the account before retrying") from exc
        if publish_response.status_code >= 500:
            raise AmbiguousPublishError("Instagram may have accepted this post; verify the account before retrying")
        if publish_response.status_code == 429:
            raise TemporaryPublishError(f"Instagram temporary error ({publish_response.status_code})")
        publish_response.raise_for_status()
        return str(publish_response.json()["id"])
    except httpx.TimeoutException as exc:
        raise TemporaryPublishError("Instagram request timed out before publish confirmation") from exc
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:500]
        raise ValueError(f"Instagram rejected the publishing request: {detail}") from exc
