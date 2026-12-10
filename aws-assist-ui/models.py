"""The AWS assist tutor's data shapes (docs/aws-assist-tutor.md), as Pydantic v2 models.

`Learner`, `Conversation` and `Message` are the rows of schema.sql that the app hands out; a learner's token is never
part of any model (only its SHA-256 is stored, inside store.py).
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class Learner(BaseModel):
    id: int
    name: str
    disabled: bool
    created_at: datetime


class Conversation(BaseModel):
    id: UUID
    learner_id: int
    mode: str
    title: str
    node_id: str | None
    created_at: datetime


class Message(BaseModel):
    id: int
    conversation_id: UUID
    learner_id: int
    question: str
    answer: dict
    schema_version: int
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    quiz_choice: str | None
    created_at: datetime
