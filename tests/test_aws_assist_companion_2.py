"""AWS assist companion, piece 2: the chat comes first. Phase 1 relaxes the answer shape and states the conditional
exam-field rule; the page tests arrive in phases 2 and 3. Offline.
"""
from __future__ import annotations

import json
import os
import re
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


# ---------------------------------------------------------------- the page (phases 2 and 3)

INDEX = ROOT / "aws-assist-ui" / "index.html"


def _web_source() -> str:
    """The page's TypeScript sources joined in the build's order (the built page is tsc's re-print of them)."""
    src = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"
    return "\n".join((src / f"{name}.ts").read_text(encoding="utf-8")
                     for name in ("errors", "layout", "tutor", "accounts", "drawers", "main"))


def _node(extra: str):
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("node is required to test the page's JavaScript")
        pytest.skip("node is not installed")
    script = re.search(r"<script>(.*?)</script>", INDEX.read_text(encoding="utf-8"), re.S).group(1)
    result = subprocess.run(["node", "-e", script + "\n" + extra], cwd=ROOT, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_index_html_has_unchecked_practice_checkbox():
    tag = re.search(r'<input[^>]*id="practice"[^>]*>', INDEX.read_text(encoding="utf-8"))
    assert tag, "the page needs a #practice input"
    assert 'type="checkbox"' in tag.group(0)
    assert "checked" not in tag.group(0)


def test_practice_visibility_false_hides_progress_and_mode():
    assert _node('process.stdout.write(JSON.stringify(practiceVisibility(false)))') == {
        "progress": False, "mode": False}


def test_practice_visibility_true_shows_progress_and_mode():
    assert _node('process.stdout.write(JSON.stringify(practiceVisibility(true)))') == {
        "progress": True, "mode": True}


def test_conversation_mode_defaults_to_learn_when_practice_unchecked():
    assert _node('process.stdout.write(JSON.stringify(conversationMode(false, "quiz")))') == "learn"


def test_conversation_mode_uses_selected_mode_when_practice_checked():
    assert _node('process.stdout.write(JSON.stringify(conversationMode(true, "quiz")))') == "quiz"


def test_answer_sections_returns_only_present_titles_in_existing_order():
    answer = {"summary": "", "key_concepts": [], "in_this_cluster": [], "architect_lens": {}, "exam_domain": None,
              "common_traps": [], "check": None, "citations": []}
    filled = {"summary": "A summary.", "key_concepts": ["a", "b"],
              "in_this_cluster": [{"node_id": "i-1", "why": "it hosts it"}],
              "citations": [{"chunk_id": "c1", "source": "notes/x.md"}]}
    script = ("const base = %s;\n"
              "const filled = %s;\n"
              "process.stdout.write(JSON.stringify({\n"
              "  summary: answerSections({...base, summary: filled.summary}),\n"
              "  concepts: answerSections({...base, key_concepts: filled.key_concepts}),\n"
              "  cluster: answerSections({...base, in_this_cluster: filled.in_this_cluster}),\n"
              "  sources: answerSections({...base, citations: filled.citations}),\n"
              "  combined: answerSections({...base, ...filled}),\n"
              "}));" % (json.dumps(answer), json.dumps(filled)))
    got = _node(script)
    assert [len(got["summary"]), len(got["concepts"]), len(got["cluster"]), len(got["sources"])] == [1, 1, 1, 1]
    summary, concepts, cluster, sources = (got["summary"][0], got["concepts"][0], got["cluster"][0],
                                           got["sources"][0])
    assert got["combined"] == [summary, concepts, cluster, sources]
    for absent in ("architect lens", "exam-domain badge", "common traps", "check question"):
        assert absent not in got["combined"]


def test_answer_sections_returns_empty_for_empty_answer():
    empty = {"summary": "", "key_concepts": [], "in_this_cluster": [], "architect_lens": {}, "exam_domain": None,
             "common_traps": [], "check": None, "citations": []}
    assert _node("process.stdout.write(JSON.stringify(answerSections(%s)))" % json.dumps(empty)) == []


# ---------------------------------------------------------------- anchoring a box (phase 3)


def test_node_anchor_text_names_node_label():
    assert _node('process.stdout.write(JSON.stringify(nodeAnchorText({id:"i-123",label:"Web server"})))') == \
        "Selected Web server"


def test_index_html_has_anchor_node_and_no_explain_node():
    html = INDEX.read_text(encoding="utf-8")
    assert "function anchorNode(" in html
    assert "explainNode" not in html
    assert html.count("explainQuestion(") == 1  # the retained pure helper's definition, and no call to it


def test_anchor_node_focuses_question_and_sets_status():
    html = _web_source()
    assert 'document.getElementById("question").focus()' in html
    assert 'document.getElementById("ask-status").textContent = nodeAnchorText(node)' in html
    anchor = html[html.index("async function anchorNode(node: GraphNode)"):]
    anchor = anchor[:anchor.index("\n  }\n")]
    assert '"learn"' in anchor
    assert "node.label" in anchor
    assert "node.id" in anchor


def test_detail_panel_does_not_auto_ask():
    html = INDEX.read_text(encoding="utf-8")
    assert "explainNode" not in html
    assert html.count("explainQuestion(") == 1
