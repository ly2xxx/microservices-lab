"""AWS assist tutor fix (docs/aws-assist-tutor-fix.md): every request gets a JSON answer, the history store's
connections time out, and a redeploy restarts the pod when its Secret changes."""
from __future__ import annotations

import json  # noqa: F401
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
    def create_learner(self, name: str):
        raise psycopg.OperationalError("boom-secret")


class RuntimeCreateStore(store_module.MemoryStore):
    def create_learner(self, name: str):
        raise RuntimeError("secret detail")


def test_history_store_psycopg_error_returns_503_class_only(server, capsys):
    base = server(_settings(), store=PsycopgCreateStore())
    status, body = _post_learner(base, "alice")
    assert status == 503
    assert body == {"error": "history store error: OperationalError"}
    assert "boom-secret" not in str(body)
    err = capsys.readouterr().err
    assert "Traceback (most recent call last)" in err and "OperationalError" in err and "boom-secret" in err


def test_history_store_no_database_503_unchanged(server):
    base = server(_settings(), store=None)
    assert _post_learner(base, "alice") == (503, {"error": "history store unavailable"})


def test_unexpected_exception_returns_500_class_only(server, capsys):
    base = server(_settings(), store=RuntimeCreateStore())
    status, body = _post_learner(base, "alice")
    assert status == 500
    assert body == {"error": "internal error: RuntimeError"}
    assert "secret detail" not in str(body)
    err = capsys.readouterr().err
    assert "Traceback (most recent call last)" in err and "secret detail" in err


def test_dispatch_after_response_started_logs_only(capsys):
    Handler = app.make_handler(_settings(), "<html>PAGE</html>")

    class Fake:
        _started = True

        def _handle(self, method):
            raise RuntimeError("secret detail")

        def _send(self, *args, **kwargs):
            raise AssertionError("second response attempted")

    Handler._dispatch(Fake(), "GET")
    err = capsys.readouterr().err
    assert "Traceback (most recent call last)" in err and "secret detail" in err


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
