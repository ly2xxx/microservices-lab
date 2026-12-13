"""AWS assist companion, piece 2: the chat comes first. Phase 1 relaxes the answer shape and states the conditional
exam-field rule; the page tests arrive in phases 2 and 3. Offline.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

import models  # noqa: E402
import tutor  # noqa: E402

BASE_ANSWER = {
    "schema_version": "1",
    "services": ["s3"],
    "summary": "S3 stores objects.",
    "key_concepts": ["bucket", "object"],
    "in_this_cluster": [{"node_id": "i-123", "why": "hosts the app"}],
    "citations": [{"chunk_id": "c1", "source": "aws-assist-ui/notes/storage-ebs-s3.md"}],
    "confidence": "high",
}

EXAM_RULE = ("in quiz mode include `check` and `exam_domain`; in learn, explain and compare mode leave both out and use "
             "`architect_lens` only for a pillar the question really raises")


def test_tutor_answer_accepts_learn_answer_without_exam_fields():
    answer = models.TutorAnswer(**BASE_ANSWER)
    assert answer.exam_domain is None
    assert answer.architect_lens == {}
    assert answer.common_traps == []
    assert answer.schema_version == "1"


@pytest.mark.parametrize("field", ["services", "summary", "key_concepts", "in_this_cluster", "citations",
                                   "confidence"])
def test_tutor_answer_requires_each_required_field(field):
    payload = dict(BASE_ANSWER)
    del payload[field]
    with pytest.raises(ValidationError):
        models.TutorAnswer(**payload)


def test_tutor_answer_accepts_stored_answer_with_exam_fields():
    stored = {**BASE_ANSWER, "exam_domain": "secure", "architect_lens": {}, "common_traps": ["public bucket"]}
    answer = models.TutorAnswer(**stored)
    assert answer.exam_domain == "secure"
    assert answer.architect_lens == {}
    assert answer.common_traps == ["public bucket"]
    assert answer.schema_version == "1"


def test_system_prompt_has_conditional_exam_fields_rule():
    normalized = " ".join(tutor.SYSTEM_PROMPT.split())
    assert EXAM_RULE in normalized
    assert tutor.SYSTEM_PROMPT_VERSION == "aws-assist-tutor-v2"
