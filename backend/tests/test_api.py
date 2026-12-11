from datetime import UTC, datetime, timedelta

from app.core.config import settings
from app.models import Content, PublishingJob, PublishingSchedule, User
from app.services.publisher import publish


def test_register_login_and_me(client):
    payload = {"email": "author@example.com", "full_name": "Taylor Author", "password": "safe-password-123"}
    created = client.post("/api/v1/auth/register", json=payload)
    assert created.status_code == 201
    assert created.json()["user"]["email"] == payload["email"]
    assert "password_hash" not in created.json()["user"]
    login = client.post("/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]})
    assert login.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == payload["full_name"]
    assert client.post("/api/v1/auth/login", json={"email": payload["email"], "password": "wrong"}).status_code == 401


def test_profile_update_requires_password_for_email_change(client, auth_headers):
    name_change = client.patch("/api/v1/auth/me", headers=auth_headers, json={"full_name": "New Name"})
    assert name_change.status_code == 200 and name_change.json()["full_name"] == "New Name"
    denied = client.patch("/api/v1/auth/me", headers=auth_headers,
                          json={"email": "new@example.com", "current_password": "incorrect"})
    assert denied.status_code == 403
    changed = client.patch("/api/v1/auth/me", headers=auth_headers,
                           json={"email": "new@example.com", "current_password": "a-safe-passphrase-123"})
    assert changed.status_code == 200 and changed.json()["email"] == "new@example.com"


def test_duplicate_registration_and_invalid_payload(client):
    payload = {"email": "duplicate@example.com", "full_name": "A Creator", "password": "safe-password-123"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409
    assert client.post("/api/v1/auth/register", json={"email": "invalid", "full_name": "x", "password": "123"}).status_code == 422


def test_resources_require_authentication(client):
    assert client.get("/api/v1/content").status_code == 401
    assert client.get("/api/v1/dashboard/summary", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_content_discovery_duplicate_detection_and_owner_scope(client, auth_headers):
    reference = {"title": "A public reference", "source_url": "https://www.youtube.com/watch?v=abc123"}
    first = client.post("/api/v1/content", headers=auth_headers, json=reference)
    assert first.status_code == 201
    assert first.json()["origin"] == "discovery"
    duplicate = client.post("/api/v1/content", headers=auth_headers, json={**reference, "title": "Same video"})
    assert duplicate.status_code == 409
    denied = client.post("/api/v1/content", headers=auth_headers, json={"title": "Other source", "source_url": "https://example.com/video"})
    assert denied.status_code == 422
    other = client.post("/api/v1/auth/register", json={"email": "other@example.com", "full_name": "Other User", "password": "safe-password-123"}).json()
    other_content = client.get("/api/v1/content", headers={"Authorization": f"Bearer {other['access_token']}"})
    assert other_content.status_code == 200 and other_content.json() == []


def test_youtube_discovery_adapter_and_validation(client, auth_headers, monkeypatch):
    from app.api import content as content_api
    from app.schemas import DiscoverResult

    monkeypatch.setattr(content_api, "discover_youtube", lambda query, limit: [DiscoverResult(
        id="video-one", title=f"Ideas for {query}", url="https://www.youtube.com/watch?v=video-one",
    )])
    result = client.get("/api/v1/discovery/youtube?q=travel", headers=auth_headers)
    assert result.status_code == 200
    assert result.json()[0]["title"] == "Ideas for travel"
    assert client.get("/api/v1/discovery/youtube?q=x", headers=auth_headers).status_code == 422


def test_caption_generation_mock_mode(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    response = client.post("/api/v1/ai/captions", headers=auth_headers, json={
        "title": "A sunrise walk", "platform": "instagram", "tone": "hopeful", "language": "en",
    })
    assert response.status_code == 200
    assert response.json()["mode"] == "mock"
    assert response.json()["hashtags"]
    assert "A sunrise walk" in response.json()["title_suggestion"]
    without_extras = client.post("/api/v1/ai/captions", headers=auth_headers, json={
        "title": "A sunrise walk", "include_hashtags": False, "call_to_action": "none",
    })
    assert without_extras.status_code == 200
    assert without_extras.json()["hashtags"] == []
    assert "Save this" not in without_extras.json()["caption"]


def test_content_ideas_and_classification_mock_mode(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    ideas = client.post("/api/v1/ai/ideas", headers=auth_headers, json={
        "topic": "coastal hikes", "description": "Completely unrelated deep-sea cave diving details",
    })
    assert ideas.status_code == 200 and len(ideas.json()["ideas"]) == 3
    assert all("coastal hikes" in idea for idea in ideas.json()["ideas"])
    assert all("deep-sea cave diving" not in idea for idea in ideas.json()["ideas"])

    examples = [
        ("Weekend hiking guide", "", "Travel / Adventure"),
        ("Healthy breakfast recipes", "", "Food"),
        ("Morning workout routine", "", "Fitness"),
        ("Python programming tutorial", "", "Education / Technology"),
    ]
    for title, description, expected_category in examples:
        classified = client.post("/api/v1/ai/classify", headers=auth_headers, json={
            "title": title, "description": description,
        })
        assert classified.status_code == 200
        assert classified.json()["category"] == expected_category
        assert classified.json()["is_confident"] is True
        assert classified.json()["confidence"] >= 0.68

    description_match = client.post("/api/v1/ai/classify", headers=auth_headers, json={
        "title": "A new clip", "description": "Hiking trail guide through the mountains",
    })
    assert description_match.status_code == 200
    assert description_match.json()["category"] == "Travel / Adventure"

    unclear = client.post("/api/v1/ai/classify", headers=auth_headers, json={
        "title": "A new clip", "description": "",
    })
    assert unclear.status_code == 200
    assert unclear.json()["is_confident"] is False
    assert unclear.json()["alternatives"]

    conflicting = client.post("/api/v1/ai/classify", headers=auth_headers, json={
        "title": "Simple breakfast recipes", "description": "A running workout routine",
    })
    assert conflicting.status_code == 200
    assert conflicting.json()["is_confident"] is False
    assert "Fitness" in conflicting.json()["alternatives"]

    assert client.post("/api/v1/ai/ideas", headers=auth_headers, json={"topic": "   "}).status_code == 422
    assert client.post("/api/v1/ai/ideas", headers=auth_headers, json={"topic": "x"}).status_code == 422
    assert client.post("/api/v1/ai/classify", headers=auth_headers, json={"title": "   "}).status_code == 422
    assert client.post("/api/v1/ai/classify", headers=auth_headers, json={"title": "x" * 241}).status_code == 422


def test_production_ai_endpoints_do_not_silently_return_mock_content(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "openai_api_key", None)
    caption = client.post("/api/v1/ai/captions", headers=auth_headers, json={"title": "A test reel"})
    ideas = client.post("/api/v1/ai/ideas", headers=auth_headers, json={"topic": "A test reel"})
    assert caption.status_code == 502
    assert ideas.status_code == 502
    assert "OPENAI_API_KEY" in caption.json()["detail"]
    assert "OPENAI_API_KEY" in ideas.json()["detail"]


def test_analytics_best_times_requires_history_and_groups_publish_slots(client, auth_headers):
    posts = [
        ("2026-12-07T18:00:00+00:00", 0.12),
        ("2026-12-14T18:00:00+00:00", 0.20),
        ("2026-12-21T18:00:00+00:00", 0.16),
    ]
    content_ids = []
    for index in range(3):
        content = client.post("/api/v1/content", headers=auth_headers, json={"title": f"Post {index}"})
        assert content.status_code == 201
        content_ids.append(content.json()["id"])
    early = client.get("/api/v1/analytics/best-times", headers=auth_headers)
    assert early.status_code == 200 and early.json()["status"] == "insufficient_data"
    for content_id, (published_at, rate) in zip(content_ids, posts, strict=True):
        response = client.post("/api/v1/analytics/ingest", headers=auth_headers, json={
            "content_id": content_id, "published_at": published_at, "views": 100,
            "likes": int(rate * 100), "comments": 0,
        })
        assert response.status_code == 201
    recommendation = client.get("/api/v1/analytics/best-times", headers=auth_headers)
    assert recommendation.status_code == 200
    assert recommendation.json()["status"] == "ready"
    assert recommendation.json()["sample_posts"] == 3
    assert recommendation.json()["recommendations"][0]["hour_utc"] == 18
    assert recommendation.json()["recommendations"][0]["weekday"] == "Monday"
    monthly = client.get("/api/v1/analytics/weekly?days=30", headers=auth_headers)
    assert monthly.status_code == 200 and len(monthly.json()) == 30
    assert sum(day["views"] for day in monthly.json()) == 300


def test_upload_fingerprints_and_rejects_exact_duplicate(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    video = b"\x00\x00\x00\x18ftypisomuser-owned test video bytes"
    first = client.post("/api/v1/content/upload?title=First", headers=auth_headers,
                        files={"file": ("first.mp4", video, "video/mp4")})
    assert first.status_code == 201
    assert first.json()["media_url"]
    duplicate = client.post("/api/v1/content/upload?title=Second", headers=auth_headers,
                            files={"file": ("second.mp4", video, "video/mp4")})
    assert duplicate.status_code == 409
    wrong_type = client.post("/api/v1/content/upload?title=Bad", headers=auth_headers,
                             files={"file": ("bad.exe", b"bad", "application/octet-stream")})
    assert wrong_type.status_code == 415


def test_schedule_requires_uploaded_owned_media_and_waits_for_approval(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    uploaded = client.post("/api/v1/content/upload?title=My%20video", headers=auth_headers,
                           files={"file": ("my-video.mp4", b"\x00\x00\x00\x18ftypisomowned clip bytes", "video/mp4")})
    assert uploaded.status_code == 201
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    scheduled = client.post("/api/v1/publishing/schedules", headers=auth_headers, json={
        "content_id": uploaded.json()["id"], "publish_at": future, "caption": "A caption", "approval_required": True,
    })
    assert scheduled.status_code == 201
    assert scheduled.json()["status"] == "scheduled"
    assert scheduled.json()["approved"] is False
    approved = client.post(f"/api/v1/publishing/schedules/{scheduled.json()['id']}/approval",
                           headers=auth_headers, json={"approved": True})
    assert approved.status_code == 200 and approved.json()["approved"] is True
    inspiration = client.post("/api/v1/content", headers=auth_headers,
                              json={"title": "Reference", "source_url": "https://youtu.be/sample123"})
    rejected = client.post("/api/v1/publishing/schedules", headers=auth_headers, json={
        "content_id": inspiration.json()["id"], "publish_at": future, "caption": "No repost",
    })
    assert rejected.status_code == 422


def test_schedule_review_comments_are_threaded_and_private_to_schedule_owner(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    uploaded = client.post("/api/v1/content/upload?title=Review%20video", headers=auth_headers,
                           files={"file": ("review.mp4", b"\x00\x00\x00\x18ftypisomreview bytes", "video/mp4")})
    schedule = client.post("/api/v1/publishing/schedules", headers=auth_headers, json={
        "content_id": uploaded.json()["id"],
        "publish_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "caption": "A caption",
    })
    assert uploaded.status_code == 201 and schedule.status_code == 201
    schedule_id = schedule.json()["id"]
    base = f"/api/v1/publishing/schedules/{schedule_id}/comments"
    root_note = client.post(base, headers=auth_headers, json={"body": "Please tighten the opening."})
    assert root_note.status_code == 201
    assert root_note.json()["author_name"] == "Alex Creator"
    reply = client.post(base, headers=auth_headers, json={
        "body": "Updated the first line.", "parent_id": root_note.json()["id"],
    })
    assert reply.status_code == 201 and reply.json()["parent_id"] == root_note.json()["id"]
    assert len(client.get(base, headers=auth_headers).json()) == 2
    assert client.post(base, headers=auth_headers, json={"body": "   "}).status_code == 422
    other = client.post("/api/v1/auth/register", json={
        "email": "review-other@example.com", "full_name": "Other Creator", "password": "a-safe-passphrase-456",
    }).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(base, headers=other_headers).status_code == 404


def test_schedule_collaborators_can_review_but_only_owner_can_approve_or_remove(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    collaborator = client.post("/api/v1/auth/register", json={
        "email": "reviewer@example.com", "full_name": "Reel Reviewer", "password": "a-safe-passphrase-456",
    }).json()
    collaborator_headers = {"Authorization": f"Bearer {collaborator['access_token']}"}
    uploaded = client.post("/api/v1/content/upload?title=Shared%20review", headers=auth_headers,
                           files={"file": ("shared.mp4", b"\x00\x00\x00\x18ftypshared review bytes", "video/mp4")})
    scheduled = client.post("/api/v1/publishing/schedules", headers=auth_headers, json={
        "content_id": uploaded.json()["id"],
        "publish_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "caption": "Review this caption",
    })
    schedule_id = scheduled.json()["id"]
    base = f"/api/v1/publishing/schedules/{schedule_id}"
    missing = client.post(f"{base}/collaborators", headers=auth_headers, json={"email": "missing@example.com"})
    assert missing.status_code == 404
    added = client.post(f"{base}/collaborators", headers=auth_headers, json={"email": "reviewer@example.com"})
    assert added.status_code == 201 and added.json()["user_id"] == collaborator["user"]["id"]
    assert client.post(f"{base}/collaborators", headers=auth_headers, json={"email": "reviewer@example.com"}).status_code == 409
    shared = client.get("/api/v1/publishing/schedules", headers=collaborator_headers)
    assert shared.status_code == 200 and len(shared.json()) == 1
    assert shared.json()[0]["is_owner"] is False and shared.json()[0]["media_url"]
    note = client.post(f"{base}/comments", headers=collaborator_headers, json={"body": "Please shorten the first line."})
    assert note.status_code == 201 and note.json()["author_name"] == "Reel Reviewer"
    assert client.get(f"{base}/comments", headers=auth_headers).json()[0]["body"] == "Please shorten the first line."
    assert client.post(f"{base}/approval", headers=collaborator_headers, json={"approved": True}).status_code == 403
    change = client.post(f"{base}/approval", headers=collaborator_headers, json={"approved": False})
    assert change.status_code == 200 and change.json()["approved"] is False
    assert client.delete(base, headers=collaborator_headers).status_code == 403
    assert client.delete(f"{base}/collaborators/{collaborator['user']['id']}", headers=auth_headers).status_code == 204
    assert client.get("/api/v1/publishing/schedules", headers=collaborator_headers).json() == []


def test_approved_due_job_publishes_through_local_mock_and_notifies(client, auth_headers, tmp_path, monkeypatch):
    from app import worker
    from app.main import app

    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    monkeypatch.setattr(worker, "SessionLocal", app.state.test_session_factory)
    upload = client.post("/api/v1/content/upload?title=Mock%20reel", headers=auth_headers,
                         files={"file": ("mock-reel.mp4", b"\x00\x00\x00\x18ftypisomclip-bytes", "video/mp4")})
    account = client.post("/api/v1/social/accounts/demo", headers=auth_headers)
    assert upload.status_code == 201 and account.status_code == 201
    schedule = client.post("/api/v1/publishing/schedules", headers=auth_headers, json={
        "content_id": upload.json()["id"], "social_account_id": account.json()["id"],
        "publish_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "caption": "A preview only", "approval_required": True,
    })
    assert schedule.status_code == 201
    client.post(f"/api/v1/publishing/schedules/{schedule.json()['id']}/approval",
                headers=auth_headers, json={"approved": True})
    with app.state.test_session_factory() as db:
        row = db.get(PublishingSchedule, schedule.json()["id"])
        row.publish_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    result = worker.publish_job.run(schedule.json()["job_id"])
    assert result == f"mock-{schedule.json()['job_id']}"
    listing = client.get("/api/v1/publishing/schedules", headers=auth_headers)
    assert listing.json()[0]["status"] == "published"
    notifications = client.get("/api/v1/notifications", headers=auth_headers)
    assert notifications.json()[0]["kind"] == "success"


def test_mock_publishing_adapter_never_contacts_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock_integrations", True)
    file_path = tmp_path / "owned.mp4"
    file_path.write_bytes(b"\x00\x00\x00\x18ftypisomowned clip")
    owner = User(id="owner", email="owner@example.com", full_name="Owner", password_hash="unused")
    media = Content(id="content", user_id=owner.id, title="Owned clip", origin="upload", file_path=str(file_path))
    schedule = PublishingSchedule(id="schedule", user_id=owner.id, content_id=media.id,
                                  publish_at=datetime.now(UTC) + timedelta(minutes=1), caption="caption")
    job = PublishingJob(id="job", schedule_id=schedule.id)
    external_id = publish(schedule, media, None, job)
    assert external_id == "mock-job"


def test_analytics_and_dashboard_summary(client, auth_headers):
    content = client.post("/api/v1/content", headers=auth_headers, json={"title": "Campaign clip"})
    assert content.status_code == 201
    response = client.post("/api/v1/analytics/ingest", headers=auth_headers, json={
        "content_id": content.json()["id"], "views": 100, "likes": 12, "comments": 3, "shares": 2,
    })
    assert response.status_code == 201
    summary = client.get("/api/v1/dashboard/summary", headers=auth_headers).json()
    assert summary["views"] == 100
    assert summary["likes"] == 12
    assert summary["shares"] == 2
    account = client.post("/api/v1/social/accounts/demo", headers=auth_headers)
    assert account.status_code == 201
    linked = client.post("/api/v1/analytics/ingest", headers=auth_headers, json={
        "content_id": content.json()["id"], "social_account_id": account.json()["id"],
        "views": 110, "likes": 14,
    })
    assert linked.status_code == 201
    posts = client.get("/api/v1/analytics/posts", headers=auth_headers)
    assert posts.status_code == 200
    assert any(post["platform"] == "instagram" and post["content_id"] == content.json()["id"] for post in posts.json())
    assert client.post("/api/v1/analytics/ingest", headers=auth_headers, json={"views": 1}).status_code == 422
    weekly = client.get("/api/v1/analytics/weekly", headers=auth_headers).json()
    assert len(weekly) == 7


def test_password_reset_does_not_reveal_account_existence(client):
    response = client.post("/api/v1/auth/forgot-password", json={"email": "missing@example.com"})
    assert response.status_code == 202
    assert "If an account exists" in response.json()["message"]


def test_local_demo_account_is_repeatable_and_never_enabled_in_live_mode(client, auth_headers, monkeypatch):
    first = client.post("/api/v1/social/accounts/demo", headers=auth_headers)
    second = client.post("/api/v1/social/accounts/demo", headers=auth_headers)
    assert first.status_code == 201
    assert first.json()["is_eligible"] is True
    assert second.json()["id"] == first.json()["id"]
    monkeypatch.setattr(settings, "mock_integrations", False)
    assert client.post("/api/v1/social/accounts/demo", headers=auth_headers).status_code == 404


def test_admin_dashboard_and_user_management(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "admin@example.com")
    admin = client.post("/api/v1/auth/register", json={
        "email": "admin@example.com", "full_name": "Workspace Admin", "password": "a-safe-passphrase-123",
    }).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    creator = client.post("/api/v1/auth/register", json={
        "email": "creator-two@example.com", "full_name": "Creator Two", "password": "a-safe-passphrase-123",
    }).json()
    creator_headers = {"Authorization": f"Bearer {creator['access_token']}"}
    assert client.get("/api/v1/admin/overview", headers=creator_headers).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=admin_headers).status_code == 200
    demotion = client.patch(f"/api/v1/admin/users/{admin['user']['id']}", headers=admin_headers,
                            json={"role": "creator"})
    assert demotion.status_code == 409
    update = client.patch(f"/api/v1/admin/users/{creator['user']['id']}", headers=admin_headers,
                          json={"role": "admin"})
    assert update.status_code == 200 and update.json()["role"] == "admin"


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert "database" in response.json()


def test_production_health_is_unavailable_when_redis_is_down(client, monkeypatch):
    from redis.exceptions import ConnectionError as RedisConnectionError

    from app import main

    class UnavailableRedis:
        @staticmethod
        def ping():
            raise RedisConnectionError("unavailable")

    class RedisClient:
        @staticmethod
        def from_url(*_args, **_kwargs):
            return UnavailableRedis()

    monkeypatch.setattr(main.settings, "environment", "production")
    monkeypatch.setattr(main, "Redis", RedisClient)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["redis"] == "unavailable"
