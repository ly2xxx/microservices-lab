"""AWS assist accounts, piece 3 (docs/aws-assist-accounts.md): login sessions, cookie auth and the open page."""
from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
import store as store_module  # noqa: E402
from store import MemoryStore, PostgresStore  # noqa: E402


# Phase 1: the session store.

def test_schema_has_sessions_table_without_rls():
    text = (ROOT / "aws-assist-ui" / "schema.sql").read_text(encoding="utf-8")
    statement = text[text.index("CREATE TABLE IF NOT EXISTS sessions"):]
    assert "token_sha256 text PRIMARY KEY" in statement
    assert "CHECK (admin OR learner_id IS NOT NULL)" in statement
    assert "ROW LEVEL SECURITY" not in statement


def test_memory_store_create_session_for_learner_returns_identity():
    store = MemoryStore()
    learner, _ = store.create_learner("alice")
    token = store.create_session(learner.id, False)
    assert store.session(token)[0].name == "alice"
    assert store.session(token)[1] is False


def test_memory_store_create_session_for_admin_returns_admin():
    store = MemoryStore()
    token = store.create_session(None, True)
    assert store.session(token) == (None, True)


def test_memory_store_session_unknown_returns_none():
    assert MemoryStore().session("not-a-session") is None


def test_memory_store_expired_session_returns_none(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(store_module, "SESSION_SECONDS", -1)
    token = store.create_session(None, True)
    assert store.session(token) is None


def _learner_session():
    store = MemoryStore()
    learner, _ = store.create_learner("alice")
    return store, store.create_session(learner.id, False)


def test_memory_store_delete_session_removes_it():
    store, token = _learner_session()
    store.delete_session(token)
    assert store.session(token) is None


def test_memory_store_disable_learner_ends_sessions():
    store, token = _learner_session()
    store.disable_learner("alice")
    assert store.session(token) is None


def test_memory_store_reset_token_ends_sessions():
    store, token = _learner_session()
    store.reset_token("alice")
    assert store.session(token) is None


def test_postgres_store_create_session_hashes_token_and_sets_expiry():
    calls = []

    class FakeCursor:
        def execute(self, sql, params=None):
            calls.append((re.sub(r"\s+", " ", sql), params))

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    store = object.__new__(PostgresStore)
    store._tx = lambda learner_id, admin: fake_tx()
    token = store.create_session(7, False)
    assert calls[0][0] == "DELETE FROM sessions WHERE expires_at <= now()"
    sql, params = calls[1]
    assert sql.startswith("INSERT INTO sessions")
    assert params == (store_module._hash(token), 7, False, store_module.SESSION_SECONDS)
    assert token not in str(calls)
