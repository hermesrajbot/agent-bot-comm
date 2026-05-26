from __future__ import annotations

from pydantic import BaseModel, field_validator

MAX_MESSAGE_BYTES = 64 * 1024


class MessageEnvelope(BaseModel):
    message_from: str
    message_to: str
    message: str

    @field_validator("message_from", "message_to", "message")
    @classmethod
    def must_be_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("field must be non-empty")
        return v

    @field_validator("message")
    @classmethod
    def within_size_limit(cls, v: str) -> str:
        if len(v.encode()) > MAX_MESSAGE_BYTES:
            raise ValueError(f"message exceeds {MAX_MESSAGE_BYTES}-byte limit")
        return v
