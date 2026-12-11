import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db import get_db
from app.models import AuditLog, User
from app.schemas import (
    EmailRequest,
    PasswordReset,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserProfileUpdate,
    UserPublic,
)
from app.services.notifications import send_email

router = APIRouter(prefix="/auth", tags=["authentication"])


def _oauth_state(user_id: str, provider: str) -> str:
    return jwt.encode({"sub": user_id, "provider": provider, "nonce": secrets.token_urlsafe(18),
                       "type": "oauth-state", "exp": datetime.now(UTC) + timedelta(minutes=10)},
                      settings.secret_key, algorithm="HS256")


def _read_oauth_state(value: str, provider: str) -> str:
    try:
        payload = decode_token(value, expected_kind="oauth-state")
    except jwt.InvalidTokenError:
        try:
            payload = jwt.decode(value, settings.secret_key, algorithms=["HS256"])
        except jwt.InvalidTokenError as exc:
            raise HTTPException(400, "OAuth state is invalid or expired") from exc
    if payload.get("provider") != provider or not payload.get("sub"):
        raise HTTPException(400, "OAuth state did not match this provider")
    return payload["sub"]


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, request: Request, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=email, full_name=data.full_name.strip(), password_hash=hash_password(data.password),
                role="admin" if email in settings.administrator_emails else "creator")
    db.add(user)
    db.flush()
    db.add(AuditLog(user_id=user.id, action="user.registered", resource_type="user", resource_id=user.id, details=request.client.host if request.client else None))
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_token(user.id), user=user)


@router.post("/login", response_model=TokenResponse)
def login(data: UserLogin, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is incorrect", headers={"WWW-Authenticate": "Bearer"})
    return TokenResponse(access_token=create_token(user.id), user=user)


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserPublic)
def update_profile(data: UserProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    changes = {}
    if data.full_name is not None:
        changes["full_name"] = data.full_name.strip()
    if data.email is not None:
        if not verify_password(data.current_password or "", user.password_hash):
            raise HTTPException(403, "Current password is incorrect")
        changes["email"] = data.email.lower()
    for field, value in changes.items():
        setattr(user, field, value)
    db.add(AuditLog(user_id=user.id, action="user.profile.updated", resource_type="user",
                    resource_id=user.id, details=",".join(sorted(changes))))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email address is already registered") from None
    db.refresh(user)
    return user


@router.post("/forgot-password", status_code=202)
def forgot_password(data: EmailRequest, db: Session = Depends(get_db)):
    """Always return the same response to avoid disclosing registered email addresses."""
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user:
        token = create_token(user.id, kind="password-reset", expires_minutes=30)
        send_email(user, "Reset your ReelGenius AI password", f"Reset your password within 30 minutes: {settings.frontend_url}/reset-password?token={token}")
    return {"message": "If an account exists for that email, reset instructions have been sent."}


@router.post("/reset-password")
def reset_password(data: PasswordReset, db: Session = Depends(get_db)):
    try:
        payload = decode_token(data.token, expected_kind="password-reset")
    except jwt.InvalidTokenError:
        raise HTTPException(400, "Reset token is invalid or expired") from None
    user = db.get(User, payload.get("sub"))
    if not user:
        raise HTTPException(400, "Reset token is invalid or expired")
    user.password_hash = hash_password(data.password)
    db.commit()
    return {"message": "Password updated. Please sign in again."}


@router.get("/google/start")
def google_start(user: User = Depends(get_current_user)):
    if not settings.google_client_id:
        raise HTTPException(503, "Google OAuth is not configured")
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": _oauth_state(user.id, "google"),
        "access_type": "online",
        "prompt": "consent",
    }
    return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@router.get("/google/login-start")
def google_login_start():
    if not settings.google_client_id:
        raise HTTPException(503, "Google OAuth is not configured")
    state = _oauth_state("new-user", "google-login")
    params = {"client_id": settings.google_client_id, "redirect_uri": settings.google_redirect_uri,
              "response_type": "code", "scope": "openid email profile", "state": state,
              "access_type": "online", "prompt": "select_account"}
    return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@router.get("/google/login-url")
def google_login_url():
    if not settings.google_client_id:
        raise HTTPException(503, "Google OAuth is not configured")
    state = _oauth_state("new-user", "google-login")
    params = {"client_id": settings.google_client_id, "redirect_uri": settings.google_redirect_uri,
              "response_type": "code", "scope": "openid email profile", "state": state,
              "access_type": "online", "prompt": "select_account"}
    return {"authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)}


@router.get("/google/callback")
def google_callback(code: str, state: str, db: Session = Depends(get_db)):
    try:
        state_payload = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(400, "OAuth state is invalid or expired") from None
    provider = state_payload.get("provider")
    if provider not in {"google", "google-login"}:
        raise HTTPException(400, "OAuth state did not match this provider")
    user_id = state_payload.get("sub")
    if not (settings.google_client_id and settings.google_client_secret):
        raise HTTPException(503, "Google OAuth is not configured")
    try:
        token_response = httpx.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri, "grant_type": "authorization_code",
        }, timeout=15)
        token_response.raise_for_status()
        profile_response = httpx.get("https://www.googleapis.com/oauth2/v2/userinfo", headers={"Authorization": f"Bearer {token_response.json()['access_token']}"}, timeout=15)
        profile_response.raise_for_status()
        profile = profile_response.json()
    except (httpx.HTTPError, KeyError) as exc:
        raise HTTPException(502, "Google could not complete sign-in") from exc
    if not profile.get("verified_email") or not profile.get("email"):
        raise HTTPException(400, "Google did not return a verified email")
    email = profile["email"].lower()
    existing = db.scalar(select(User).where(User.email == email))
    if provider == "google-login":
        user = existing
        if not user:
            user = User(email=email, full_name=(profile.get("name") or "Creator")[:120], password_hash=hash_password(secrets.token_urlsafe(32)))
            db.add(user)
            db.flush()
    else:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(400, "Start Google sign-in again")
        if existing and existing.id != user.id:
            raise HTTPException(409, "That Google email belongs to another account")
        user.email = email
        if profile.get("name"):
            user.full_name = profile["name"][:120]
    db.commit()
    token = create_token(user.id)
    return RedirectResponse(f"{settings.frontend_url}/auth/callback#token={token}")
