"""The pod inspector's deployment (pod-inspector epic, piece 2): docs, manifests, scripts and workflow steps.

Offline: manifests, docs and workflows are read as text; scripts run with fake kubectl and aws on PATH.
"""
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _row(text: str, name: str) -> str:
    for line in text.splitlines():
        if re.match(r"^\|\s*`?" + re.escape(name) + r"`?\s*\|", line):
            return line
    raise AssertionError(f"no row for {name}")


# ---------------------------------------------------------------- docs

def test_readme_has_pod_inspector_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Pod inspector" in text
    for part in ("kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80", "LITELLM_MASTER_KEY",
                 "http://127.0.0.1:8080/", "python3 pod-inspector/app.py", "pod-inspector/README.md", "internet-facing"):
        assert part in text, part


def test_settings_doc_documents_pod_inspector():
    doc = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    for name in ("LITELLM_MASTER_KEY", "DEPLOY_PROFILE", "PORT"):
        assert "pod-inspector" in _row(doc, name), name
    for name in ("INSPECTOR_TOKEN", "K8S_API_URL", "K8S_TOKEN_FILE", "K8S_CA_FILE"):
        assert "pod-inspector" in _row(doc, name), name


def test_settings_doc_allows_pod_inspector_user():
    assert '"pod-inspector"' in (ROOT / "tests" / "test_settings_doc.py").read_text(encoding="utf-8")
