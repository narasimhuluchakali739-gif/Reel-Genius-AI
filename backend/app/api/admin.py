from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import require_admin
from app.db import get_db
from app.models import AuditLog, JobStatus, PublishingJob, User
from app.schemas import AdminUserUpdate

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    counts = {status.value: db.scalar(select(func.count(PublishingJob.id)).where(PublishingJob.status == status)) or 0 for status in JobStatus}
    return {"users": db.scalar(select(func.count(User.id))) or 0, "jobs": counts,
            "environment": settings.environment, "mock_integrations": settings.mock_integrations}


@router.get("/users")
def users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": user.id, "email": user.email, "full_name": user.full_name,
             "role": user.role, "is_active": user.is_active, "created_at": user.created_at}
            for user in db.scalars(select(User).order_by(User.created_at.desc()).limit(200))]


@router.patch("/users/{user_id}")
def update_user(user_id: str, data: AdminUserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    removes_active_admin = user.role == "admin" and user.is_active and (
        changes.get("role") == "creator" or changes.get("is_active") is False
    )
    if removes_active_admin:
        remaining = db.scalar(select(func.count(User.id)).where(
            User.role == "admin", User.is_active.is_(True), User.id != user.id,
        )) or 0
        if remaining == 0:
            raise HTTPException(409, "Keep at least one active administrator")
    for field, value in changes.items():
        setattr(user, field, value)
    db.add(AuditLog(user_id=admin.id, action="admin.user.updated", resource_type="user",
                    resource_id=user.id, details=",".join(sorted(changes))))
    db.commit()
    return {"id": user.id, "email": user.email, "full_name": user.full_name,
            "role": user.role, "is_active": user.is_active}


@router.get("/jobs")
def jobs(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": job.id, "schedule_id": job.schedule_id, "status": job.status.value,
             "attempts": job.attempts, "last_error": job.last_error, "updated_at": job.updated_at}
            for job in db.scalars(select(PublishingJob).order_by(PublishingJob.updated_at.desc()).limit(200))]


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": row.id, "user_id": row.user_id, "action": row.action,
             "resource_type": row.resource_type, "resource_id": row.resource_id, "created_at": row.created_at}
            for row in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200))]


@router.get("/config")
def platform_config(_: User = Depends(require_admin)):
    return {
        "mock_integrations": settings.mock_integrations,
        "providers": {
            "youtube": bool(settings.youtube_api_key),
            "llm": bool(settings.openai_api_key),
            "google_oauth": bool(settings.google_client_id and settings.google_client_secret),
            "instagram": bool(settings.meta_app_id and settings.meta_app_secret),
            "smtp": bool(settings.smtp_host and settings.smtp_username and settings.smtp_password),
        },
    }
