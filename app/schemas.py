"""Pydantic request/response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth ----------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    full_name: str = ""
    password: str = Field(min_length=8, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------- Profiles ----------
class ProfileBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = ""


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = None


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    created_at: datetime
    member_count: int = 0
    document_count: int = 0


# ---------- Users ----------
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    profiles: list[ProfileBrief] = []


class UserCreate(RegisterIn):
    role: Literal["admin", "user"] = "user"
    profile_ids: list[int] = []


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = None
    role: Literal["admin", "user"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    profile_ids: list[int] | None = None


# ---------- Documents ----------
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    authors: str
    year: int | None
    filename: str
    num_pages: int
    num_chunks: int
    profile_id: int
    created_at: datetime


# ---------- Chat ----------
class Source(BaseModel):
    document_id: int
    title: str
    page: int
    snippet: str
    score: float


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    profile_id: int | None = None  # None = all profiles the user can access
    document_ids: list[int] | None = None  # optionally restrict to specific papers
    conversation_id: int | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class AskOut(BaseModel):
    answer: str
    sources: list[Source]
    conversation_id: int


class MessageOut(BaseModel):
    role: str
    content: str
    sources: list[Source]
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    profile_id: int | None
    created_at: datetime
