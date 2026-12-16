"""The AWS assist tutor's data shapes (docs/aws-assist-tutor.md), as Pydantic v2 models.

`Learner`, `Conversation` and `Message` are the rows of schema.sql that the app hands out; a learner's token is never
part of any model (only its SHA-256 is stored, inside store.py). `TutorAnswer` is the one shape every tutor answer has:
the model is asked for exactly this JSON schema, and an answer is stored or shown only once it validates.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Learner(BaseModel):
    id: int
    name: str
    disabled: bool
    created_at: datetime
    role: str = "learner"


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


# ------------------------------------------------ the tutor's answer (schema_version "1")

ArchitectLensKey = Literal["operational-excellence", "security", "reliability", "performance-efficiency",
                           "cost-optimization", "sustainability"]  # the Well-Architected pillars
ExamDomain = Literal["secure", "resilient", "performant", "cost"]  # SAA-C03: 30, 26, 24, 20 percent


class Citation(BaseModel):
    chunk_id: str
    source: str
    tool: str | None = None


class ClusterEvidence(BaseModel):
    node_id: str
    why: str


class CheckQuestion(BaseModel):
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    explanation: str


class TutorAnswer(BaseModel):
    schema_version: Literal["1"]
    services: list[str] = Field(min_length=1)
    summary: str = Field(max_length=600)
    key_concepts: list[str] = Field(min_length=2, max_length=6)
    in_this_cluster: list[ClusterEvidence]
    architect_lens: dict[ArchitectLensKey, str] = Field(default_factory=dict)
    exam_domain: ExamDomain | None = None
    common_traps: list[str] = Field(default_factory=list)
    check: CheckQuestion | None = None
    citations: list[Citation] = Field(min_length=1)
    confidence: Literal["high", "medium", "low"]


class LoginRequest(BaseModel):
    """POST /api/login's body: the same name and password a Basic-auth login uses."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
