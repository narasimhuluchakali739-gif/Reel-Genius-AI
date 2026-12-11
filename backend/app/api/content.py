import hashlib
import logging
import mimetypes
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.db import get_db
from app.models import Caption, Category, Content, User
from app.schemas import (
    CaptionRequest,
    CaptionResponse,
    CategoryCreate,
    ClassificationRequest,
    ClassificationResponse,
    ContentCreate,
    ContentPublic,
    DiscoverResult,
    IdeaRequest,
    IdeaResponse,
)
from app.services.ai import classify_content, generate_caption, generate_ideas
from app.services.crypto import fingerprint, media_access_url, video_perceptual_hash
from app.services.discovery import discover_youtube

logger = logging.getLogger(__name__)
router = APIRouter(tags=["content"])
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}
VIDEO_MIME_TYPES = {"video/mp4", "video/quicktime", "video/x-m4v", "video/webm", "application/octet-stream"}


def content_response(item: Content) -> dict:
    return {"id": item.id, "title": item.title, "source_url": item.source_url,
            "thumbnail_url": item.thumbnail_url,
            "media_url": media_access_url(item.user_id, item.file_path) if item.file_path else None,
            "media_type": item.media_type, "origin": item.origin, "status": item.status,
            "description": item.description, "duration_seconds": item.duration_seconds,
            "category_id": item.category_id, "created_at": item.created_at}


@router.get("/content", response_model=list[ContentPublic])
def list_content(search: str | None = None, category_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Content).where(Content.user_id == user.id).order_by(Content.created_at.desc())
    if search:
        stmt = stmt.where(Content.title.ilike(f"%{search[:100]}%"))
    if category_id:
        stmt = stmt.where(Content.category_id == category_id)
    return [content_response(item) for item in db.scalars(stmt)]


@router.get("/content/categories")
def list_categories(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [{"id": item.id, "name": item.name, "color": item.color, "created_at": item.created_at}
            for item in db.scalars(select(Category).where(Category.user_id == user.id).order_by(Category.name))]


@router.post("/content/categories", status_code=201)
def create_category(data: CategoryCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    category = Category(user_id=user.id, name=data.name.strip(), color=data.color)
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A category with this name already exists") from None
    db.refresh(category)
    return {"id": category.id, "name": category.name, "color": category.color, "created_at": category.created_at}


@router.post("/content", response_model=ContentPublic, status_code=201)
def create_content(data: ContentCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    source_url = str(data.source_url) if data.source_url else None
    if source_url:
        if not (source_url.startswith("https://www.youtube.com/") or source_url.startswith("https://youtube.com/") or source_url.startswith("https://youtu.be/")):
            raise HTTPException(422, "Only permitted YouTube URLs can be saved from discovery")
        if data.category_id and not db.scalar(select(Category.id).where(Category.id == data.category_id, Category.user_id == user.id)):
            raise HTTPException(404, "Category not found")
        item = Content(user_id=user.id, title=data.title.strip(), source_url=source_url,
                       url_fingerprint=fingerprint(source_url), origin="discovery", status="inspiration",
                       description=data.description, category_id=data.category_id)
    else:
        if data.category_id and not db.scalar(select(Category.id).where(Category.id == data.category_id, Category.user_id == user.id)):
            raise HTTPException(404, "Category not found")
        item = Content(user_id=user.id, title=data.title.strip(), origin="manual", status="draft",
                       description=data.description, category_id=data.category_id)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This URL is already saved in your library") from None
    db.refresh(item)
    return content_response(item)


@router.post("/content/upload", response_model=ContentPublic, status_code=201)
def upload_video(title: str = Query(min_length=1, max_length=240), category_id: str | None = None,
                 file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    extension = Path(file.filename or "").suffix.lower()
    if extension not in VIDEO_EXTENSIONS or file.content_type not in VIDEO_MIME_TYPES:
        raise HTTPException(415, "Upload an MP4, MOV, M4V, or WebM video")
    if category_id and not db.scalar(select(Category.id).where(Category.id == category_id, Category.user_id == user.id)):
        raise HTTPException(404, "Category not found")
    root = Path(settings.media_dir).resolve()
    user_dir = root / user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    destination = user_dir / filename
    size = 0
    digest = hashlib.sha256()
    try:
        with destination.open("wb") as target:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_mb * 1024 * 1024:
                    raise HTTPException(413, f"Video exceeds the {settings.max_upload_mb} MB limit")
                digest.update(chunk)
                target.write(chunk)
        with destination.open("rb") as uploaded:
            signature = uploaded.read(12)
        supported_container = (
            signature.startswith(b"\x1a\x45\xdf\xa3") if extension == ".webm"
            else len(signature) >= 12 and signature[4:8] == b"ftyp"
        )
        if not supported_container:
            raise HTTPException(415, "The uploaded file does not match a supported video format")
        sha256 = digest.hexdigest()
        duplicate = db.scalar(select(Content.id).where(Content.user_id == user.id, Content.file_sha256 == sha256))
        if duplicate:
            destination.unlink(missing_ok=True)
            raise HTTPException(409, "This video is already in your library")
        visual_hash = video_perceptual_hash(str(destination))
        if visual_hash:
            candidates = db.scalars(select(Content.visual_fingerprint).where(
                Content.user_id == user.id, Content.visual_fingerprint.is_not(None)
            )).all()
            current = int(visual_hash, 16)
            if any((current ^ int(candidate, 16)).bit_count() <= 5 for candidate in candidates):
                destination.unlink(missing_ok=True)
                raise HTTPException(409, "This video looks very similar to another item in your library")
        item = Content(user_id=user.id, category_id=category_id, title=title.strip(),
                       file_path=str(destination), file_sha256=sha256,
                       visual_fingerprint=visual_hash,
                       origin="upload", status="draft", media_type="video")
        db.add(item)
        db.commit()
        db.refresh(item)
        return content_response(item)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except Exception:
        destination.unlink(missing_ok=True)
        raise


@router.get("/discovery/youtube", response_model=list[DiscoverResult])
def youtube_discovery(q: str = Query(min_length=2, max_length=120), limit: int = Query(default=12, ge=1, le=25), user: User = Depends(get_current_user)):
    try:
        return discover_youtube(q, limit)
    except Exception as exc:
        logger.exception("YouTube discovery request failed")
        raise HTTPException(502, str(exc) if isinstance(exc, RuntimeError) else "YouTube discovery failed") from exc


@router.post("/ai/captions", response_model=CaptionResponse)
def captions(data: CaptionRequest, user: User = Depends(get_current_user)):
    try:
        return generate_caption(data)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/ai/ideas", response_model=IdeaResponse)
def content_ideas(data: IdeaRequest, user: User = Depends(get_current_user)):
    try:
        return generate_ideas(data)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/ai/classify", response_model=ClassificationResponse)
def classify(data: ClassificationRequest, user: User = Depends(get_current_user)):
    return classify_content(data)


@router.post("/content/{content_id}/captions", response_model=CaptionResponse)
def generate_for_content(content_id: str, data: CaptionRequest | None = None,
                         db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    content = db.scalar(select(Content).where(Content.id == content_id, Content.user_id == user.id))
    if not content:
        raise HTTPException(404, "Content not found")
    request = data or CaptionRequest(title=content.title, description=content.description)
    try:
        generated = generate_caption(request)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    caption = Caption(content_id=content.id, body=generated.caption, language=generated.language, tone=request.tone)
    db.add(caption)
    db.commit()
    return generated


@router.delete("/content/{content_id}", status_code=204)
def delete_content(content_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    content = db.scalar(select(Content).where(Content.id == content_id, Content.user_id == user.id))
    if not content:
        raise HTTPException(404, "Content not found")
    file_path = content.file_path
    db.delete(content)
    db.commit()
    if file_path:
        try:
            Path(file_path).unlink(missing_ok=True)
        except OSError:
            logger.warning("Uploaded video cleanup failed", extra={"content_id": content_id})


@router.get("/media/{user_id}/{filename}", include_in_schema=False)
def serve_media(user_id: str, filename: str, sig: str):
    from fastapi.responses import FileResponse

    from app.services.crypto import validate_media_access_token
    path = (Path(settings.media_dir).resolve() / user_id / filename).resolve()
    root = Path(settings.media_dir).resolve()
    if not validate_media_access_token(sig, user_id, filename) or root not in path.parents or not path.is_file():
        raise HTTPException(404, "Media not found or link expired")
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=filename, content_disposition_type="inline")
