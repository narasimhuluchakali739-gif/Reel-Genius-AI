from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import create_token, decode_token
from app.db import get_db
from app.models import SocialAccount, User
from app.schemas import SocialAccountCreate
from app.services.crypto import encrypt_secret

router = APIRouter(prefix="/social", tags=["social accounts"])


@router.get("/accounts")
def list_accounts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    accounts = db.scalars(select(SocialAccount).where(SocialAccount.user_id == user.id).order_by(SocialAccount.created_at.desc()))
    return [{"id": a.id, "platform": a.platform, "display_name": a.display_name,
             "is_eligible": a.is_eligible, "created_at": a.created_at} for a in accounts]


@router.post("/accounts", status_code=201)
def add_account(data: SocialAccountCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    account = SocialAccount(user_id=user.id, platform=data.platform, platform_user_id=data.platform_user_id,
                            display_name=data.display_name, access_token_encrypted=encrypt_secret(data.access_token),
                            is_eligible=False)
    db.add(account)
    db.commit()
    db.refresh(account)
    return {"id": account.id, "platform": account.platform, "display_name": account.display_name,
            "is_eligible": account.is_eligible, "created_at": account.created_at}


@router.post("/accounts/demo", status_code=201)
def add_demo_account(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.mock_integrations:
        raise HTTPException(404, "Not found")
    account = db.scalar(select(SocialAccount).where(
        SocialAccount.user_id == user.id, SocialAccount.platform == "instagram",
        SocialAccount.platform_user_id == "local-demo",
    ))
    if not account:
        account = SocialAccount(user_id=user.id, platform="instagram", platform_user_id="local-demo",
                                display_name="Local Instagram demo", is_eligible=True)
        db.add(account)
        db.commit()
        db.refresh(account)
    return {"id": account.id, "platform": account.platform, "display_name": account.display_name,
            "is_eligible": account.is_eligible, "created_at": account.created_at}


@router.delete("/accounts/{account_id}", status_code=204)
def remove_account(account_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    account = db.scalar(select(SocialAccount).where(SocialAccount.id == account_id, SocialAccount.user_id == user.id))
    if not account:
        raise HTTPException(404, "Social account not found")
    db.delete(account)
    db.commit()


@router.get("/instagram/start")
def instagram_start(user: User = Depends(get_current_user)):
    if not (settings.meta_app_id and settings.meta_app_secret):
        raise HTTPException(503, "Instagram OAuth is not configured")
    state = create_token(user.id, kind="instagram-oauth", expires_minutes=10)
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": settings.instagram_redirect_uri,
        "response_type": "code",
        "scope": "instagram_business_basic,instagram_business_content_publishing",
        "state": state,
    }
    return RedirectResponse(f"https://www.instagram.com/oauth/authorize?{urlencode(params)}")


@router.get("/instagram/authorize-url")
def instagram_authorize_url(user: User = Depends(get_current_user)):
    if not (settings.meta_app_id and settings.meta_app_secret):
        raise HTTPException(503, "Instagram OAuth is not configured")
    state = create_token(user.id, kind="instagram-oauth", expires_minutes=10)
    params = {"client_id": settings.meta_app_id, "redirect_uri": settings.instagram_redirect_uri,
              "response_type": "code", "scope": "instagram_business_basic,instagram_business_content_publishing", "state": state}
    return {"authorization_url": f"https://www.instagram.com/oauth/authorize?{urlencode(params)}"}


@router.get("/instagram/callback")
def instagram_callback(code: str, state: str, db: Session = Depends(get_db)):
    try:
        user_id = decode_token(state, expected_kind="instagram-oauth")["sub"]
    except (jwt.InvalidTokenError, KeyError):
        raise HTTPException(400, "Instagram OAuth state is invalid or expired") from None
    if not (settings.meta_app_id and settings.meta_app_secret):
        raise HTTPException(503, "Instagram OAuth is not configured")
    base = f"https://graph.instagram.com/{settings.meta_graph_api_version}"
    try:
        exchange = httpx.post("https://api.instagram.com/oauth/access_token", data={
            "client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret,
            "grant_type": "authorization_code", "redirect_uri": settings.instagram_redirect_uri, "code": code,
        }, timeout=20)
        exchange.raise_for_status()
        token_data = exchange.json()
        access_token = token_data["access_token"]
        profile = httpx.get(f"{base}/me", params={"fields": "user_id,username", "access_token": access_token}, timeout=15)
        profile.raise_for_status()
        details = profile.json()
    except (httpx.HTTPError, KeyError) as exc:
        raise HTTPException(502, "Instagram could not complete account connection") from exc
    user = db.get(User, user_id)
    if not user or not details.get("user_id"):
        raise HTTPException(400, "Instagram account connection could not be verified")
    existing = db.scalar(select(SocialAccount).where(
        SocialAccount.user_id == user.id,
        SocialAccount.platform == "instagram",
        SocialAccount.platform_user_id == str(details["user_id"]),
    ))
    if existing:
        existing.display_name = details.get("username", "Instagram")
        existing.access_token_encrypted = encrypt_secret(access_token)
        existing.is_eligible = bool(token_data.get("user_id"))
        existing.token_expires_at = datetime.now(UTC) + timedelta(seconds=int(token_data.get("expires_in", 0))) if token_data.get("expires_in") else None
        account = existing
    else:
        account = SocialAccount(
            user_id=user.id, platform="instagram", platform_user_id=str(details["user_id"]),
            display_name=details.get("username", "Instagram"), access_token_encrypted=encrypt_secret(access_token),
            is_eligible=True,
            token_expires_at=datetime.now(UTC) + timedelta(seconds=int(token_data.get("expires_in", 0))) if token_data.get("expires_in") else None,
        )
        db.add(account)
    db.commit()
    return RedirectResponse(f"{settings.frontend_url}/settings?instagram=connected")
