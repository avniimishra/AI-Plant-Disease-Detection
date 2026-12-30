from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from backend.app.db.models import PredictionRecord


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=255)
    password: str = Field(min_length=1)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PredictionHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    image_filename: str
    predicted_class: str
    confidence: float
    top_k: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime

    @field_validator("top_k", mode="before")
    @classmethod
    def _parse_top_k(cls, value: Any) -> Any:
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except (ValueError, TypeError) as exc:
                raise ValueError("top_k_json must contain valid JSON") from exc
            if not isinstance(parsed, list):
                raise ValueError("top_k_json must contain a JSON list")
            return parsed
        return value

    @classmethod
    def from_record(cls, record: PredictionRecord) -> PredictionHistoryResponse:
        try:
            top_k = json.loads(record.top_k_json)
            if not isinstance(top_k, list):
                top_k = []
        except (ValueError, TypeError):
            top_k = []
        return cls(
            id=record.id,
            user_id=record.user_id,
            image_filename=record.image_filename,
            predicted_class=record.predicted_class,
            confidence=record.confidence,
            top_k=top_k,
            created_at=record.created_at,
        )


class AdvisoryRequest(BaseModel):
    disease_class: str = Field(min_length=1, description="Predicted disease class name (e.g., Tomato___Early_blight)")
    question: str | None = Field(default=None, description="Optional follow-up question from the user")
    top_k: int = Field(default=2, ge=1, description="Number of knowledge-base entries to retrieve")


class AdvisoryResponse(BaseModel):
    disease_class: str
    answer: str
    sources: list[dict[str, Any]] = Field(default_factory=list)
    retrieval_scores: list[dict[str, Any]] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"] = "user"
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    disease_class: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    disease_class: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
