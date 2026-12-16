"""AWS assist front-end piece 1: the workflow, settings and READMEs for HTTPS (docs/aws-assist-frontend.md#piece-1)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yaml"


def _step(name: str) -> str:
    text = WORKFLOW.read_text(encoding="utf-8")
    start = text.index(f"      - name: {name}\n")
    following = text.find("      - name: ", start + 1)
    return text[start:following if following != -1 else len(text)]


def test_deploy_workflow_passes_cert_arn():
    assert "AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}" in _step("Deploy AWS assist UI")


def test_settings_docs_has_cert_arn_row():
    text = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    assert re.search(r"^\| `AWS_ASSIST_UI_CERT_ARN` \|", text, re.M)


def test_readmes_document_https_acm_cname_and_port_forward():
    for path in (ROOT / "README.md", ROOT / "aws-assist-ui" / "README.md"):
        text = path.read_text(encoding="utf-8").lower()
        for part in ("https", "acm", "cname", "port-forward"):
            assert part in text, (path.name, part)
    assert "plain http" not in (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8").lower()
