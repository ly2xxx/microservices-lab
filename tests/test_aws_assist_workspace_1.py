"""AWS assist workspace, piece 1 (docs/aws-assist-workspace.md): JSON logs and request ids in the AWS assist UI."""
from __future__ import annotations

import importlib.util
import json
import logging
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("jsonlog", ROOT / "pod-inspector" / "jsonlog.py")
jsonlog = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(jsonlog)


@pytest.fixture
def restore_root():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


# Phase 1: the shared module and the image context.

def test_new_request_id_matches_request_id_re():
    value = jsonlog.new_request_id()
    assert jsonlog.REQUEST_ID_RE.fullmatch(value)
    assert len(value) == 32


def test_jsonlog_setup_emits_one_json_line_with_fields(restore_root, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    jsonlog.setup("unit-service")
    logging.getLogger("unit.test").info("hello", extra={"request_id": "abc12345", "method": "GET", "path": "/x",
                                                         "status": 200, "duration_ms": 1.5})
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", payload["ts"])
    assert (payload["level"], payload["service"], payload["logger"], payload["msg"]) == (
        "INFO", "unit-service", "unit.test", "hello")
    assert (payload["request_id"], payload["method"], payload["path"], payload["status"], payload["duration_ms"]) == (
        "abc12345", "GET", "/x", 200, 1.5)
    assert not [h for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)]
    assert list(tmp_path.iterdir()) == []


def test_dockerfile_copies_jsonlog():
    assert "COPY pod-inspector/jsonlog.py /app/jsonlog.py" in (ROOT / "aws-assist-ui" / "Dockerfile").read_text().splitlines()


def test_dockerignore_allows_only_jsonlog_file():
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    assert lines.count("!pod-inspector/jsonlog.py") == 1
    assert "!pod-inspector/" not in lines
