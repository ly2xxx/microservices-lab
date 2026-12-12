"""AWS assist accounts, piece 1 (docs/aws-assist-accounts.md): the admin resets a learner's token."""
from __future__ import annotations

import hashlib
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aws-assist-ui"))
from store import MemoryStore, PostgresStore  # noqa: E402


# Phase 1: the store.

def test_memory_store_reset_token_issues_new_token_and_old_token_fails():
    store = MemoryStore()
    learner, old = store.create_learner("alice")
    result = store.reset_token("alice")
    assert isinstance(result, tuple)
    assert result[0].name == "alice" and result[0].disabled is False
    assert result[1] != old
    assert store.verify_token("alice", result[1]) == result[0]
    assert store.verify_token("alice", old) is None


def test_memory_store_reset_token_re_enables_disabled_learner():
    store = MemoryStore()
    store.create_learner("alice")
    store.disable_learner("alice")
    assert store.list_learners()[0].disabled is True
    store.reset_token("alice")
    assert store.list_learners()[0].disabled is False


def test_memory_store_reset_token_unknown_and_empty_names_return_none():
    store = MemoryStore()
    assert store.reset_token("nobody") is None
    assert store.reset_token("") is None


def test_memory_store_reset_token_stores_only_sha256():
    store = MemoryStore()
    learner, _ = store.create_learner("alice")
    _, token = store.reset_token("alice")
    assert store._token_hashes[learner.id] == hashlib.sha256(token.encode()).hexdigest()
    assert store._token_hashes[learner.id] != token


def test_postgres_store_reset_token_uses_approved_statement_and_returns_new_token():
    calls = []

    class FakeCursor:
        def execute(self, sql, params):
            calls.append((sql, params))

        def fetchone(self):
            return {"id": 1, "name": "alice", "disabled": False, "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc)}

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    store = object.__new__(PostgresStore)
    store._tx = lambda learner_id, admin: fake_tx()
    learner, token = store.reset_token("alice")
    [(sql, params)] = calls
    sql = re.sub(r"\s+", " ", sql)
    assert "UPDATE learners SET token_sha256 = %s, disabled = false WHERE name = %s" in sql
    assert "RETURNING id, name, disabled, created_at" in sql
    assert params[1] == "alice"
    assert params[0] == hashlib.sha256(token.encode()).hexdigest()
    assert learner.disabled is False
