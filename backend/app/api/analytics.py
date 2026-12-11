from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.models import (
    Analytics,
    Content,
    JobStatus,
    PublishingJob,
    PublishingSchedule,
    SocialAccount,
    User,
)
from app.schemas import AnalyticsIngest

router = APIRouter(tags=["analytics"])


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    content_count = db.scalar(select(func.count(Content.id)).where(Content.user_id == user.id)) or 0
    scheduled = db.scalar(select(func.count(PublishingJob.id)).join(PublishingSchedule).where(
        PublishingSchedule.user_id == user.id, PublishingJob.status.in_([JobStatus.scheduled, JobStatus.processing]))) or 0
    published = db.scalar(select(func.count(PublishingJob.id)).join(PublishingSchedule).where(
        PublishingSchedule.user_id == user.id, PublishingJob.status == JobStatus.published)) or 0
    failed = db.scalar(select(func.count(PublishingJob.id)).join(PublishingSchedule).where(
        PublishingSchedule.user_id == user.id, PublishingJob.status == JobStatus.failed)) or 0
    totals = db.execute(select(
        func.coalesce(func.sum(Analytics.views), 0), func.coalesce(func.sum(Analytics.likes), 0),
        func.coalesce(func.sum(Analytics.comments), 0), func.coalesce(func.sum(Analytics.shares), 0),
    ).where(Analytics.user_id == user.id)).one()
    return {"content_managed": content_count, "scheduled": scheduled, "published": published,
            "failed": failed, "views": totals[0], "likes": totals[1],
            "comments": totals[2], "shares": totals[3]}


@router.get("/analytics/weekly")
def weekly_analytics(days: int = 7, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    days = max(7, min(days, 90))
    since = datetime.now(UTC) - timedelta(days=days - 1)
    rows = db.execute(select(func.date(Analytics.captured_at), func.sum(Analytics.views),
                             func.sum(Analytics.likes), func.sum(Analytics.comments))
                      .where(Analytics.user_id == user.id, Analytics.captured_at >= since)
                      .group_by(func.date(Analytics.captured_at)).order_by(func.date(Analytics.captured_at))).all()
    values = {str(row[0]): {"views": int(row[1] or 0), "likes": int(row[2] or 0), "comments": int(row[3] or 0)} for row in rows}
    return [{"date": (since + timedelta(days=i)).date().isoformat(),
             **values.get((since + timedelta(days=i)).date().isoformat(), {"views": 0, "likes": 0, "comments": 0})}
            for i in range(days)]


@router.get("/analytics/posts")
def post_analytics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Analytics, Content.title, SocialAccount.platform)
                      .join(Content, Analytics.content_id == Content.id, isouter=True)
                      .join(SocialAccount, Analytics.social_account_id == SocialAccount.id, isouter=True)
                      .where(Analytics.user_id == user.id).order_by(Analytics.captured_at.desc()).limit(50)).all()
    return [{"id": metric.id, "content_id": metric.content_id, "social_account_id": metric.social_account_id,
             "platform": platform, "captured_at": metric.captured_at, "title": title or "Social post", "views": metric.views,
             "likes": metric.likes, "comments": metric.comments, "shares": metric.shares,
             "engagement_rate": metric.engagement_rate} for metric, title, platform in rows]


@router.get("/analytics/best-times")
def best_times(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    latest = select(
        Analytics.content_id.label("content_id"),
        Analytics.published_at.label("published_at"),
        Analytics.engagement_rate.label("engagement_rate"),
        func.row_number().over(
            partition_by=Analytics.content_id,
            order_by=(Analytics.captured_at.desc(), Analytics.id.desc()),
        ).label("row_number"),
    ).where(
        Analytics.user_id == user.id,
        Analytics.content_id.is_not(None),
        Analytics.published_at.is_not(None),
    ).subquery()
    rows = db.execute(select(latest.c.published_at, latest.c.engagement_rate).where(
        latest.c.row_number == 1,
    )).all()
    slots: dict[tuple[int, int], list[float]] = defaultdict(list)
    for published_at, engagement_rate in rows:
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=UTC)
        utc_time = published_at.astimezone(UTC)
        slots[(utc_time.weekday(), utc_time.hour)].append(float(engagement_rate or 0))

    sample_count = len(rows)
    if sample_count < 3:
        return {"status": "insufficient_data", "sample_posts": sample_count, "recommendations": []}
    ranked = sorted(slots.items(), key=lambda entry: sum(entry[1]) / len(entry[1]), reverse=True)
    recommendations = [
        {"weekday": datetime(2024, 1, 1 + weekday).strftime("%A"), "hour_utc": hour,
         "average_engagement_rate": round(sum(rates) / len(rates), 4), "sample_posts": len(rates)}
        for (weekday, hour), rates in ranked[:3]
    ]
    return {"status": "ready", "sample_posts": sample_count, "recommendations": recommendations}


@router.post("/analytics/ingest", status_code=201)
def ingest_analytics(data: AnalyticsIngest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not data.content_id and not data.social_account_id:
        raise HTTPException(422, "Provide a content_id or social_account_id")
    if data.content_id and not db.scalar(select(Content.id).where(Content.id == data.content_id, Content.user_id == user.id)):
        raise HTTPException(404, "Content not found")
    if data.social_account_id and not db.scalar(select(SocialAccount.id).where(SocialAccount.id == data.social_account_id, SocialAccount.user_id == user.id)):
        raise HTTPException(404, "Social account not found")
    total = data.views
    engagement = ((data.likes + data.comments + data.shares) / total) if total else 0
    published_at = data.published_at
    if published_at:
        published_at = published_at.replace(tzinfo=UTC) if published_at.tzinfo is None else published_at.astimezone(UTC)
    metric = Analytics(user_id=user.id, content_id=data.content_id, social_account_id=data.social_account_id,
                       published_at=published_at,
                       views=data.views, likes=data.likes, comments=data.comments, shares=data.shares,
                       engagement_rate=engagement)
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return {"id": metric.id, "captured_at": metric.captured_at, "views": metric.views,
            "likes": metric.likes, "comments": metric.comments, "shares": metric.shares,
            "engagement_rate": metric.engagement_rate}
