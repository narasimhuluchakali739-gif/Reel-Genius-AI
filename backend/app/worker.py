import logging
from datetime import UTC, datetime

from celery import Celery
from celery.schedules import crontab
from sqlalchemy import select, update

from app.core.config import settings
from app.db import SessionLocal
from app.models import (
    Content,
    JobStatus,
    Notification,
    PublishingJob,
    PublishingSchedule,
    SocialAccount,
    User,
)
from app.services.notifications import send_email
from app.services.publisher import TemporaryPublishError, publish

logger = logging.getLogger(__name__)
celery_app = Celery("reelgenius", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json", result_serializer="json", accept_content=["json"],
    timezone="UTC", enable_utc=True, task_acks_late=True,
    task_reject_on_worker_lost=True, broker_connection_retry_on_startup=True,
    beat_schedule={"dispatch-due-posts": {"task": "app.worker.dispatch_due_jobs", "schedule": crontab(minute="*")}},
)


@celery_app.task(name="app.worker.dispatch_due_jobs")
def dispatch_due_jobs():
    now = datetime.now(UTC)
    with SessionLocal() as db:
        due = db.execute(
            select(PublishingJob.id).join(PublishingSchedule)
            .where(PublishingJob.status == JobStatus.scheduled, PublishingSchedule.publish_at <= now,
                   PublishingSchedule.social_account_id.is_not(None),
                   ((PublishingSchedule.approval_required.is_(False)) | PublishingSchedule.approved_at.is_not(None)))
        ).scalars().all()
    for job_id in due:
        publish_job.delay(job_id)
    return len(due)


@celery_app.task(bind=True, name="app.worker.publish_job", max_retries=3, default_retry_delay=60)
def publish_job(self, job_id: str):
    with SessionLocal() as db:
        job = db.scalar(select(PublishingJob).where(PublishingJob.id == job_id))
        if not job or job.status != JobStatus.scheduled:
            return "skipped"
        schedule = db.get(PublishingSchedule, job.schedule_id)
        scheduled_at = schedule.publish_at.replace(tzinfo=UTC) if schedule and schedule.publish_at.tzinfo is None else (schedule.publish_at if schedule else None)
        if not schedule or scheduled_at > datetime.now(UTC):
            return "not due"
        if schedule.approval_required and not schedule.approved_at:
            return "awaiting approval"
        # Conditional update is a single-worker claim, preventing duplicate queue deliveries.
        claimed = db.execute(update(PublishingJob).where(
            PublishingJob.id == job_id, PublishingJob.status == JobStatus.scheduled
        ).values(status=JobStatus.processing, attempts=PublishingJob.attempts + 1))
        if not claimed.rowcount:
            db.rollback()
            return "already claimed"
        db.commit()
        job = db.get(PublishingJob, job_id)
        schedule = db.get(PublishingSchedule, job.schedule_id)
        content = db.get(Content, schedule.content_id)
        account = db.get(SocialAccount, schedule.social_account_id) if schedule.social_account_id else None
        owner_id = schedule.user_id
        owner = db.get(User, owner_id)
        try:
            external_id = publish(schedule, content, account, job)
            job.external_post_id = external_id
            job.status = JobStatus.published
            job.last_error = None
            content.status = "published"
            db.add(Notification(user_id=owner_id, title="Your post is live", message=f"{content.title} was published successfully.", kind="success"))
            db.commit()
            if owner:
                send_email(owner, "Your ReelGenius post was published", f"{content.title} was published successfully.")
            return external_id
        except TemporaryPublishError as exc:
            job.last_error = str(exc)[:1000]
            if self.request.retries < self.max_retries:
                job.status = JobStatus.scheduled
                db.commit()
                raise self.retry(exc=exc, countdown=min(60 * (2 ** self.request.retries), 900))
            job.status = JobStatus.failed
            db.add(Notification(user_id=owner_id, title="Publishing needs attention", message=job.last_error, kind="error"))
            db.commit()
            if owner:
                send_email(owner, "Your ReelGenius post needs attention", job.last_error)
            logger.exception("Publishing job exhausted retries", extra={"job_id": job_id})
            raise
        except Exception as exc:
            job.status = JobStatus.failed
            job.last_error = str(exc)[:1000]
            db.add(Notification(user_id=owner_id, title="Publishing failed", message=job.last_error, kind="error"))
            db.commit()
            if owner:
                send_email(owner, "Your ReelGenius post failed", job.last_error)
            logger.exception("Publishing job failed", extra={"job_id": job_id})
            raise
