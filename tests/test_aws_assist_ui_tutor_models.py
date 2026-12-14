"""AWS assist tutor, piece 3: the one answer shape (models.TutorAnswer and its parts) accepts only the approved values."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

from models import CheckQuestion, Citation, ClusterEvidence, TutorAnswer  # noqa: E402


def _valid(**overrides) -> dict:
    answer = {
        "schema_version": "1", "services": ["Amazon VPC"], "summary": "A VPC is your own network in a Region.",
        "key_concepts": ["subnet", "route table"], "in_this_cluster": [], "architect_lens": {"security": "Keep nodes closed."},
        "exam_domain": "secure", "common_traps": [], "citations": [{"chunk_id": "a#b", "source": "a"}], "confidence": "high",
    }
    answer.update(overrides)
    return answer


def test_tutor_answer_accepts_minimum_valid_payload():
    answer = TutorAnswer.model_validate(_valid())
    assert answer.check is None and answer.citations[0].chunk_id == "a#b"
    with_check = TutorAnswer.model_validate(_valid(check={"question": "Q?", "options": ["a", "b", "c", "d"],
                                                          "answer_index": 2, "explanation": "Because."}))
    assert with_check.check.answer_index == 2
    assert TutorAnswer.model_validate(answer.model_dump(mode="json")) == answer  # round trip, as stored


@pytest.mark.parametrize("overrides", [
    {"schema_version": "2"}, {"services": []}, {"summary": "x" * 601}, {"key_concepts": ["one"]},
    {"key_concepts": ["k"] * 7}, {"citations": []}, {"exam_domain": "network"}, {"confidence": "certain"},
    {"architect_lens": {"speed": "fast"}},
])
def test_tutor_answer_rejects_invalid_limits_and_enums(overrides):
    with pytest.raises(ValidationError):
        TutorAnswer.model_validate(_valid(**overrides))


def test_check_question_requires_four_options_and_index_range():
    base = {"question": "Q?", "options": ["a", "b", "c", "d"], "explanation": "E."}
    for index in (0, 3):
        assert CheckQuestion.model_validate({**base, "answer_index": index}).answer_index == index
    for bad in ({**base, "options": ["a", "b", "c"], "answer_index": 0},
                {**base, "options": ["a", "b", "c", "d", "e"], "answer_index": 0},
                {**base, "answer_index": -1}, {**base, "answer_index": 4},
                {"question": "Q?", "options": ["a", "b", "c", "d"], "answer_index": 0}):
        with pytest.raises(ValidationError):
            CheckQuestion.model_validate(bad)


def test_citation_and_cluster_evidence_require_fields():
    for model, bad in ((Citation, {"source": "a"}), (Citation, {"chunk_id": "a#b"}),
                       (ClusterEvidence, {"why": "x"}), (ClusterEvidence, {"node_id": "i:1"})):
        with pytest.raises(ValidationError):
            model.model_validate(bad)


def test_json_schema_is_what_the_model_is_asked_for():
    schema = TutorAnswer.model_json_schema()
    # architect_lens, exam_domain and common_traps became optional for chat answers (docs/aws-assist-companion.md,
    # piece 2); the model is still asked for them in quiz mode.
    assert set(schema["required"]) == {"schema_version", "services", "summary", "key_concepts", "in_this_cluster",
                                       "citations", "confidence"}
