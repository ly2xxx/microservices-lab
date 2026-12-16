"""AWS assist tutor fix (docs/aws-assist-tutor-fix.md): every request gets a JSON answer, the history store's
connections time out, and a redeploy restarts the pod when its Secret changes."""
from __future__ import annotations

import json  # noqa: F401
import logging
import sys
from pathlib import Path

import psycopg
import pytest  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aws-assist-ui"))
import app  # noqa: E402
import store as store_module  # noqa: E402
from tests.test_aws_assist_ui_learners import ADMIN, _call, _json, _settings, server  # noqa: E402,F401


# Phase 1: JSON error dispatch.

def _post_learner(base, name="alice"):
    """(status, JSON body) of the admin's add-learner request (the learners tests' _create asserts a 201)."""
    return _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": name}))

class PsycopgCreateStore(store_module.MemoryStore):
    def create_learner(self, name: str, role: str = "learner"):
        raise psycopg.OperationalError("boom-secret")


class RuntimeCreateStore(store_module.MemoryStore):
    def create_learner(self, name: str, role: str = "learner"):
        raise RuntimeError("secret detail")


def _error_records(caplog):
    """The ERROR log records (the JSON access line of a failed request carries `error` and `traceback`)."""
    return [r for r in caplog.records if r.levelno >= logging.ERROR and getattr(r, "traceback", None)]


def test_history_store_psycopg_error_returns_503_class_only(server, caplog):
    caplog.set_level(logging.ERROR)
    base = server(_settings(), store=PsycopgCreateStore())
    status, body = _post_learner(base, "alice")
    assert status == 503
    assert body == {"error": "history store error: OperationalError"}
    assert "boom-secret" not in str(body)
    [record] = [r for r in _error_records(caplog) if r.getMessage() == "request"]
    assert record.status == 503 and record.error == "OperationalError"
    assert "Traceback (most recent call last)" in record.traceback and "boom-secret" in record.traceback


def test_history_store_no_database_503_unchanged(server):
    base = server(_settings(), store=None)
    assert _post_learner(base, "alice") == (503, {"error": "history store unavailable"})


def test_unexpected_exception_returns_500_class_only(server, caplog):
    caplog.set_level(logging.ERROR)
    base = server(_settings(), store=RuntimeCreateStore())
    status, body = _post_learner(base, "alice")
    assert status == 500
    assert body == {"error": "internal error: RuntimeError"}
    assert "secret detail" not in str(body)
    [record] = [r for r in _error_records(caplog) if r.getMessage() == "request"]
    assert record.status == 500 and record.error == "RuntimeError"
    assert "Traceback (most recent call last)" in record.traceback and "secret detail" in record.traceback


def test_dispatch_after_response_started_logs_only(caplog):
    caplog.set_level(logging.ERROR)
    Handler = app.make_handler(_settings(), "<html>PAGE</html>")

    class Fake:
        _started = False
        headers = {}

        def _handle(self, method):
            self._started = True  # the route had begun its response when it failed
            raise RuntimeError("secret detail")

        def _send(self, *args, **kwargs):
            raise AssertionError("second response attempted")

    Handler._dispatch(Fake(), "GET")
    [record] = _error_records(caplog)
    assert record.error == "RuntimeError"
    assert "Traceback (most recent call last)" in record.traceback and "secret detail" in record.traceback


def test_send_marks_the_response_started_before_sending():
    Handler = app.make_handler(_settings(), "<html>PAGE</html>")
    seen = []

    class Fake:
        _started = False
        command = "GET"
        path = "/x"

        def send_response(self, status):
            seen.append(self._started)
            raise OSError("client went away")

    with pytest.raises(OSError):
        Handler._send(Fake(), 200, {"ok": True})
    assert seen == [True]


def test_dispatch_resets_started_for_each_request(capsys):
    Handler = app.make_handler(_settings(), "<html>PAGE</html>")
    sent = []

    class Fake:
        _started = True  # left over from an earlier request
        headers = {}

        def _handle(self, method):
            raise RuntimeError("later failure")

        def _send(self, status, payload, **kwargs):
            sent.append((status, payload))

    Handler._dispatch(Fake(), "GET")
    assert sent == [(500, {"error": "internal error: RuntimeError"})]


def test_healthz_still_returns_ok(server):
    base = server(_settings(), store=None)
    assert _json(_call(base + "/healthz")) == (200, {"status": "ok"})


# Phase 2: the history store's connections time out.

class FakeCursor:
    def execute(self, *args, **kwargs): return None
    def fetchone(self): return None
    def fetchall(self): return []
    def __enter__(self): return self
    def __exit__(self, *exc): return False


class FakeConnection:
    def cursor(self, *args, **kwargs): return FakeCursor()
    def execute(self, *args, **kwargs): return FakeCursor()
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *exc): return False


def test_postgres_store_connect_timeout_constant_is_ten():
    assert store_module.CONNECT_TIMEOUT == 10


def test_postgres_store_connect_calls_use_ten_second_timeout(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def fake_connect(url, **kwargs):
        calls.append((url, kwargs))
        return FakeConnection()

    monkeypatch.setattr(store_module.psycopg, "connect", fake_connect)
    store = store_module.PostgresStore("postgresql://example/db")
    with store._tx(None, True):
        pass
    assert len(calls) == 2
    assert all(kwargs["connect_timeout"] == 10 for _, kwargs in calls)


# Phase 3: a redeploy restarts the pod when its Secret changes.

import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from tests.test_aws_assist_ui_deploy import _stdin_docs, _up  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _secret_sha_from_docs(text: str) -> str:
    for doc in text.split("\n---\n"):
        if "kind: Deployment" in doc and "name: aws-assist-ui" in doc:
            for line in doc.splitlines():
                if line.strip().startswith("aws-assist-ui/secret-sha256:"):
                    return line.split(":", 1)[1].strip().strip('"')
    raise AssertionError("no aws-assist-ui/secret-sha256 annotation in the applied Deployment")


def _run_up_with_stub_db(tmp_path: Path, token: str, database_url: str) -> str:
    deploy = tmp_path / "aws-assist-ui" / "deploy"
    deploy.mkdir(parents=True)
    for name in ("up.sh", "aws-assist-ui.yaml"):
        shutil.copy(ROOT / "aws-assist-ui" / "deploy" / name, deploy / name)
    (deploy / "db.sh").write_text('#!/usr/bin/env bash\nprintf \'%s\\n\' "$STUB_DATABASE_URL"\n')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    record = tmp_path / "record"
    kubectl = bin_dir / "kubectl"
    kubectl.write_text(f"""#!/usr/bin/env bash
case "$1" in
  apply) cat >> "{record}"; printf '\\n---\\n' >> "{record}" ;;
  get|delete|rollout|create) ;;
esac
exit 0
""")
    kubectl.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("S3_")}
    env.update({"PATH": f"{bin_dir}:{os.environ['PATH']}", "AWS_ASSIST_UI_IMAGE": "image:tag",
                "AWS_ASSIST_UI_TOKEN": token, "DEPLOY_PROFILE": "production", "STUB_DATABASE_URL": database_url})
    proc = subprocess.run(["bash", "aws-assist-ui/deploy/up.sh"], cwd=tmp_path, env=env, capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return record.read_text()


def _applied_sha(tmp_path: Path, token: str) -> str:
    proc, record = _up(tmp_path, {"AWS_ASSIST_UI_IMAGE": "image:tag", "AWS_ASSIST_UI_TOKEN": token,
                                  "DEPLOY_PROFILE": "production"})
    assert proc.returncode == 0, proc.stderr
    return _secret_sha_from_docs("\n---\n".join(_stdin_docs(record)))


def test_up_stamps_secret_sha256_annotation(tmp_path):
    proc, record = _up(tmp_path, {"AWS_ASSIST_UI_IMAGE": "image:tag", "AWS_ASSIST_UI_TOKEN": "token-one",
                                  "DEPLOY_PROFILE": "production"})
    assert proc.returncode == 0, proc.stderr
    value = _secret_sha_from_docs("\n---\n".join(_stdin_docs(record)))
    assert re.fullmatch(r"[0-9a-f]{64}", value)
    assert "__SECRET_SHA256__" not in value and "token-one" not in value
    assert value not in proc.stdout and value not in proc.stderr


def test_up_stamps_secret_sha256_with_empty_inputs(tmp_path):
    value = _applied_sha(tmp_path, "")
    assert re.fullmatch(r"[0-9a-f]{64}", value)
    assert "__SECRET_SHA256__" not in value


def test_up_secret_sha256_is_stable_and_token_sensitive(tmp_path):
    hashes = []
    for n, token in enumerate(("one", "two", "one")):
        run = tmp_path / str(n)
        run.mkdir()
        hashes.append(_applied_sha(run, token))
    assert hashes[0] == hashes[2]
    assert hashes[0] != hashes[1]


def test_up_secret_sha256_is_database_url_sensitive(tmp_path):
    one = _secret_sha_from_docs(_run_up_with_stub_db(tmp_path / "a", "same-token", "postgresql://one"))
    two = _secret_sha_from_docs(_run_up_with_stub_db(tmp_path / "b", "same-token", "postgresql://two"))
    assert one != two


# Phase 4: troubleshooting documentation.

def test_readme_has_troubleshooting_section():
    text = (Path(__file__).resolve().parents[1] / "aws-assist-ui/README.md").read_text(encoding="utf-8")
    assert "## Troubleshooting" in text
    section = " ".join(text.split("## Troubleshooting", 1)[1].split("\n## ", 1)[0].split())  # any line wrapping
    for part in ("history store error: <Class>", "internal error: <Class>",
                 "kubectl logs -n aws-assist deploy/aws-assist-ui", "a redeploy restarts the pod when the Secret changes"):
        assert part in section, part
