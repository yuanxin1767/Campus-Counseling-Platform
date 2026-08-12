from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    sessionId: Optional[str] = None

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be blank")
        return value


class ChatStreamEvent(BaseModel):
    sessionId: Optional[str] = None
    content: Optional[str] = None
    message: Optional[str] = None
    type: str

class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    displayName: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=6, max_length=128)

    @field_validator("username")
    @classmethod
    def username_format(cls, value: str) -> str:
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("username may only contain letters, numbers, underscore and hyphen")
        return value

    @field_validator("displayName", "password")
    @classmethod
    def required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value


class ChangePasswordRequest(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=6, max_length=128)

    @field_validator("currentPassword", "newPassword")
    @classmethod
    def password_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("password must not be blank")
        return value

class MoodCheckinRequest(BaseModel):
    moodScore: int = Field(ge=1, le=10)
    tags: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str]) -> list[str]:
        cleaned = []
        for item in value:
            tag = str(item).strip()[:24]
            if tag and tag not in cleaned:
                cleaned.append(tag)
        return cleaned[:8]

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        return value.strip()


class SupportPlanRequest(BaseModel):
    focusArea: str = Field(min_length=1, max_length=128)
    context: str = Field(default="", max_length=1000)

    @field_validator("focusArea")
    @classmethod
    def focus_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("focusArea must not be blank")
        return value

    @field_validator("context")
    @classmethod
    def clean_context(cls, value: str) -> str:
        return value.strip()

class AppointmentCreateRequest(BaseModel):
    preferredTime: str = Field(min_length=1, max_length=128)
    contactMethod: str = Field(min_length=1, max_length=64)
    contactValue: str = Field(min_length=1, max_length=128)
    topic: str = Field(min_length=1, max_length=1000)

    @field_validator("preferredTime", "contactMethod", "contactValue", "topic")
    @classmethod
    def appointment_text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value


class AppointmentStatusUpdateRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)
    adminNote: str = Field(default="", max_length=1000)

    @field_validator("status")
    @classmethod
    def status_allowed(cls, value: str) -> str:
        value = value.strip().upper()
        if value not in {"PENDING", "CONFIRMED", "COMPLETED", "CANCELLED"}:
            raise ValueError("invalid appointment status")
        return value

    @field_validator("adminNote")
    @classmethod
    def note_default(cls, value: str) -> str:
        return value.strip()

class KnowledgeIngestRequest(BaseModel):
    source: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)

    @field_validator("source", "content")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value


class KnowledgeIngestResponse(BaseModel):
    source: str
    chunks: int


class KnowledgeSearchResultResponse(BaseModel):
    chunkId: Optional[int] = None
    source: str
    content: str
    score: float


class ReportResponse(BaseModel):
    id: int
    sessionId: str
    username: str
    displayName: str
    content: str
    intent: str
    emotion: str
    emotionScore: float
    riskLevel: str
    confidence: float
    summary: str
    createdAt: datetime


class ConversationMessageResponse(BaseModel):
    role: str
    content: str
    createdAt: datetime


class ConversationResponse(BaseModel):
    sessionId: str
    title: str
    messages: list[ConversationMessageResponse]


class ToolRecordResponse(BaseModel):
    id: int
    reportId: int
    status: str
    message: str
    createdAt: datetime
    channel: Optional[str] = None
    recipient: Optional[str] = None
    filePath: Optional[str] = None


class ToolJobResponse(BaseModel):
    id: int
    reportId: int
    kind: str
    status: str
    attempts: int
    maxAttempts: int
    dependsOnJobId: Optional[int] = None
    runAfter: datetime
    lastError: str
    createdAt: datetime
    updatedAt: datetime


class DeadLetterResponse(BaseModel):
    id: int
    jobId: Optional[int] = None
    reportId: int
    kind: str
    reason: str
    payload: str
    createdAt: datetime


class AiMessage(BaseModel):
    role: str
    content: str


def authority(role: str) -> dict[str, Any]:
    return {"authority": role}
