from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.models import (
    Content,
    JobStatus,
    PublishingJob,
    PublishingSchedule,
    ScheduleCollaborator,
    ScheduleReviewComment,
    SocialAccount,
    User,
)
from app.schemas import (
    ScheduleApproval,
    ScheduleCollaboratorCreate,
    ScheduleCreate,
    ScheduleReviewCommentCreate,
)
from app.services.crypto import media_access_url

router = APIRouter(prefix="/publishing", tags=["publishing"])


def serialize_schedule(schedule: PublishingSchedule, viewer_id: str | None = None) -> dict:
    job = schedule.jobs[0] if schedule.jobs else None
    return {
        "id": schedule.id, "content_id": schedule.content_id, "content_title": schedule.content.title,
        "content_origin": schedule.content.origin,
        "media_url": media_access_url(schedule.content.user_id, schedule.content.file_path) if schedule.content.file_path else None,
        "social_account_id": schedule.social_account_id, "publish_at": schedule.publish_at,
        "caption": schedule.caption, "approval_required": schedule.approval_required,
        "approved": schedule.approved_at is not None or not schedule.approval_required,
        "status": job.status.value if job else "scheduled", "job_id": job.id if job else None,
        "attempts": job.attempts if job else 0, "last_error": job.last_error if job else None,
        "is_owner": viewer_id is None or schedule.user_id == viewer_id,
    }


def accessible_schedule(db: Session, schedule_id: str, user: User) -> PublishingSchedule | None:
    shared_access = exists(select(ScheduleCollaborator.id).where(
        ScheduleCollaborator.schedule_id == PublishingSchedule.id,
        ScheduleCollaborator.user_id == user.id,
    ))
    return db.scalar(select(PublishingSchedule).where(
        PublishingSchedule.id == schedule_id,
        or_(PublishingSchedule.user_id == user.id, shared_access),
    ))


@router.get("/schedules")
def list_schedules(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    shared_schedule_ids = select(ScheduleCollaborator.schedule_id).where(ScheduleCollaborator.user_id == user.id)
    schedules = db.scalars(
        select(PublishingSchedule).where(or_(
            PublishingSchedule.user_id == user.id,
            PublishingSchedule.id.in_(shared_schedule_ids),
        ))
        .order_by(PublishingSchedule.publish_at)
    )
    return [serialize_schedule(item, user.id) for item in schedules]


@router.post("/schedules", status_code=201)
def create_schedule(data: ScheduleCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    content = db.scalar(select(Content).where(Content.id == data.content_id, Content.user_id == user.id))
    if not content:
        raise HTTPException(404, "Content not found")
    if content.origin == "discovery" or not content.file_path:
        raise HTTPException(422, "Publishing requires an uploaded video you own or have permission to use")
    account = None
    if data.social_account_id:
        account = db.scalar(select(SocialAccount).where(SocialAccount.id == data.social_account_id, SocialAccount.user_id == user.id))
        if not account:
            raise HTTPException(404, "Connected account not found")
        if not account.is_eligible:
            raise HTTPException(422, "This social account is not eligible for API publishing")
    publish_at = data.publish_at.astimezone(UTC)
    if publish_at <= datetime.now(UTC):
        raise HTTPException(422, "publish_at must be in the future")
    schedule = PublishingSchedule(user_id=user.id, content_id=content.id,
                                  social_account_id=account.id if account else None,
                                  publish_at=publish_at, caption=data.caption,
                                  approval_required=data.approval_required)
    db.add(schedule)
    db.flush()
    db.add(PublishingJob(schedule_id=schedule.id, status=JobStatus.scheduled))
    db.commit()
    db.refresh(schedule)
    return serialize_schedule(schedule, user.id)


@router.post("/schedules/{schedule_id}/approval")
def set_approval(schedule_id: str, data: ScheduleApproval, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    schedule = accessible_schedule(db, schedule_id, user)
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    if data.approved and schedule.user_id != user.id:
        raise HTTPException(403, "Only the schedule owner can approve a post")
    if not schedule.approval_required:
        raise HTTPException(409, "This schedule does not require approval")
    schedule.approved_at = datetime.now(UTC) if data.approved else None
    if not data.approved:
        for job in schedule.jobs:
            if job.status == JobStatus.scheduled:
                job.status = JobStatus.cancelled
    elif schedule.jobs and schedule.jobs[0].status == JobStatus.cancelled:
        schedule.jobs[0].status = JobStatus.scheduled
    db.commit()
    db.refresh(schedule)
    return serialize_schedule(schedule, user.id)


@router.delete("/schedules/{schedule_id}", status_code=204)
def cancel_schedule(schedule_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    schedule = accessible_schedule(db, schedule_id, user)
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    if schedule.user_id != user.id:
        raise HTTPException(403, "Only the schedule owner can remove a post")
    for job in schedule.jobs:
        if job.status in (JobStatus.scheduled, JobStatus.failed):
            job.status = JobStatus.cancelled
    db.commit()


def serialize_comment(comment: ScheduleReviewComment, author_name: str) -> dict:
    return {"id": comment.id, "schedule_id": comment.schedule_id, "parent_id": comment.parent_id,
            "user_id": comment.user_id, "author_name": author_name,
            "body": comment.body, "created_at": comment.created_at}


@router.get("/schedules/{schedule_id}/collaborators")
def list_schedule_collaborators(
    schedule_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not accessible_schedule(db, schedule_id, user):
        raise HTTPException(404, "Schedule not found")
    rows = db.execute(
        select(ScheduleCollaborator, User.id, User.email, User.full_name)
        .join(User, User.id == ScheduleCollaborator.user_id)
        .where(ScheduleCollaborator.schedule_id == schedule_id)
        .order_by(ScheduleCollaborator.created_at, User.email)
    ).all()
    return [{"id": item.id, "user_id": user_id, "email": email,
             "full_name": full_name, "created_at": item.created_at}
            for item, user_id, email, full_name in rows]


@router.post("/schedules/{schedule_id}/collaborators", status_code=201)
def add_schedule_collaborator(
    schedule_id: str,
    data: ScheduleCollaboratorCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    schedule = db.scalar(select(PublishingSchedule).where(
        PublishingSchedule.id == schedule_id, PublishingSchedule.user_id == user.id,
    ))
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    collaborator = db.scalar(select(User).where(func.lower(User.email) == str(data.email).lower()))
    if not collaborator:
        raise HTTPException(404, "Create a ReelGenius account for this email before adding a collaborator")
    if collaborator.id == user.id:
        raise HTTPException(422, "The schedule owner is already a reviewer")
    if db.scalar(select(ScheduleCollaborator.id).where(
        ScheduleCollaborator.schedule_id == schedule_id,
        ScheduleCollaborator.user_id == collaborator.id,
    )):
        raise HTTPException(409, "This user is already a collaborator")
    membership = ScheduleCollaborator(schedule_id=schedule_id, user_id=collaborator.id)
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return {"id": membership.id, "user_id": collaborator.id, "email": collaborator.email,
            "full_name": collaborator.full_name, "created_at": membership.created_at}


@router.delete("/schedules/{schedule_id}/collaborators/{collaborator_id}", status_code=204)
def remove_schedule_collaborator(
    schedule_id: str,
    collaborator_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    schedule = db.scalar(select(PublishingSchedule).where(
        PublishingSchedule.id == schedule_id, PublishingSchedule.user_id == user.id,
    ))
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    membership = db.scalar(select(ScheduleCollaborator).where(
        ScheduleCollaborator.schedule_id == schedule_id,
        ScheduleCollaborator.user_id == collaborator_id,
    ))
    if not membership:
        raise HTTPException(404, "Collaborator not found")
    db.delete(membership)
    db.commit()


@router.get("/schedules/{schedule_id}/comments")
def list_schedule_comments(schedule_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    schedule = accessible_schedule(db, schedule_id, user)
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    rows = db.execute(
        select(ScheduleReviewComment, User.full_name)
        .join(User, User.id == ScheduleReviewComment.user_id)
        .where(ScheduleReviewComment.schedule_id == schedule_id)
        .order_by(ScheduleReviewComment.created_at, ScheduleReviewComment.id)
    ).all()
    return [serialize_comment(comment, name) for comment, name in rows]


@router.post("/schedules/{schedule_id}/comments", status_code=201)
def create_schedule_comment(
    schedule_id: str,
    data: ScheduleReviewCommentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    schedule = accessible_schedule(db, schedule_id, user)
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    if data.parent_id and not db.scalar(select(ScheduleReviewComment.id).where(
        ScheduleReviewComment.id == data.parent_id,
        ScheduleReviewComment.schedule_id == schedule_id,
    )):
        raise HTTPException(404, "Parent review note not found")
    comment = ScheduleReviewComment(
        schedule_id=schedule_id, parent_id=data.parent_id, user_id=user.id, body=data.body,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return serialize_comment(comment, user.full_name)
