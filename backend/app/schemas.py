from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    email: EmailStr


class PasswordReset(BaseModel):
    token: str = Field(min_length=20, max_length=2000)
    password: str = Field(min_length=10, max_length=128)


class UserPublic(ORMModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime


class UserProfileUpdate(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    current_password: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def profile_change_required(self):
        if self.email is None and self.full_name is None:
            raise ValueError("Provide an email or full_name to update")
        if self.email is not None and self.current_password is None:
            raise ValueError("Confirm your current password before changing email")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


class ContentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    source_url: HttpUrl | None = None
    description: str | None = Field(default=None, max_length=5000)
    category_id: str | None = None


class ContentPublic(ORMModel):
    id: str
    title: str
    source_url: str | None
    thumbnail_url: str | None
    media_url: str | None = None
    media_type: str
    origin: str
    status: str
    description: str | None
    duration_seconds: int | None
    category_id: str | None
    created_at: datetime


class DiscoverResult(BaseModel):
    id: str
    title: str
    description: str = ""
    url: str
    thumbnail_url: str | None = None
    channel: str = ""
    duration_seconds: int | None = None
    published_at: datetime | None = None
    source: str = "youtube"


class CaptionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=5000)
    platform: Literal["instagram", "youtube", "tiktok", "linkedin", "general"] = "instagram"
    tone: str = Field(default="warm and engaging", min_length=2, max_length=60)
    language: str = Field(default="en", min_length=2, max_length=12)
    include_summary: bool = True
    include_hashtags: bool = True
    call_to_action: Literal["none", "soft", "direct"] = "soft"


class CaptionResponse(BaseModel):
    caption: str
    hashtags: list[str]
    title_suggestion: str
    summary: str
    language: str
    mode: Literal["live", "mock"]


class IdeaRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=180)
    platform: Literal["instagram", "youtube", "tiktok", "linkedin", "general"] = "instagram"
    language: str = Field(default="en", min_length=2, max_length=12)

    @field_validator("topic")
    @classmethod
    def topic_must_be_nonblank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Topic must contain at least two non-space characters")
        return value


class IdeaResponse(BaseModel):
    ideas: list[str]
    platform: str
    language: str
    mode: Literal["live", "mock"]


class ClassificationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("title")
    @classmethod
    def title_must_be_nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def blank_description_becomes_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ClassificationResponse(BaseModel):
    category: str
    confidence: float = Field(ge=0, le=1)
    keywords: list[str]
    mode: Literal["live", "mock"]
    is_confident: bool
    alternatives: list[str] = Field(default_factory=list)


class ScheduleCreate(BaseModel):
    content_id: str
    social_account_id: str | None = None
    publish_at: datetime
    caption: str = Field(min_length=1, max_length=2200)
    approval_required: bool = True

    @field_validator("publish_at")
    @classmethod
    def must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("publish_at must include a timezone")
        return value


class ScheduleApproval(BaseModel):
    approved: bool


class ScheduleReviewCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    parent_id: str | None = None

    @field_validator("body")
    @classmethod
    def body_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Review note cannot be blank")
        return value.strip()


class ScheduleCollaboratorCreate(BaseModel):
    email: EmailStr


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default="#7459f6", pattern=r"^#[0-9A-Fa-f]{6}$")


class SocialAccountCreate(BaseModel):
    platform: Literal["instagram"]
    platform_user_id: str = Field(min_length=1, max_length=160)
    display_name: str = Field(min_length=1, max_length=160)
    access_token: str = Field(min_length=10, max_length=5000)
    is_eligible: bool = False


class AnalyticsIngest(BaseModel):
    content_id: str | None = None
    social_account_id: str | None = None
    published_at: datetime | None = None
    views: int = Field(default=0, ge=0)
    likes: int = Field(default=0, ge=0)
    comments: int = Field(default=0, ge=0)
    shares: int = Field(default=0, ge=0)


class AdminUserUpdate(BaseModel):
    role: Literal["creator", "admin"] | None = None
    is_active: bool | None = None


class NotificationPublic(ORMModel):
    id: str
    title: str
    message: str
    kind: str
    is_read: bool
    created_at: datetime
