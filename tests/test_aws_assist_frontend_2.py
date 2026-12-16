"""AWS assist front-end piece 2: Admins are accounts (docs/aws-assist-frontend.md#piece-2)."""
from __future__ import annotations

import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
sys.path.insert(0, str(ROOT / "tests"))
from store import MemoryStore, PostgresStore  # noqa: E402


# ---------------------------------------------------------------- phase 1: role storage

def test_schema_adds_role_default_and_deletes_master_key_sessions():
    schema = (ROOT / "aws-assist-ui" / "schema.sql").read_text()
    assert ("ALTER TABLE learners ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'learner' "
            "CHECK (role IN ('learner','admin'));") in schema
    assert "DELETE FROM sessions WHERE learner_id IS NULL" in schema


def test_memory_create_learner_defaults_to_learner_and_returns_token():
    store = MemoryStore()
    learner, token = store.create_learner("alice")
    assert learner.role == "learner"
    assert learner.name == "alice"
    assert isinstance(token, str) and token


def test_memory_create_learner_accepts_admin_role():
    store = MemoryStore()
    learner, token = store.create_learner("victor", "admin")
    assert learner.role == "admin"
    assert isinstance(token, str) and token


@pytest.mark.parametrize("role", ["", "owner", "ADMIN"])
def test_memory_create_learner_rejects_invalid_roles(role):
    store = MemoryStore()
    with pytest.raises(ValueError):
        store.create_learner("alice", role)
    assert store.list_learners() == []


def test_postgres_store_returns_role_from_learner_methods():
    # The real cursor uses psycopg's dict_row factory, so the fake returns dict rows.
    row = {"id": 1, "name": "alice", "disabled": False, "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc),
           "role": "admin"}
    calls = []

    class FakeCursor:
        def execute(self, sql, params=None):
            calls.append(sql)

        def fetchall(self):
            return [dict(row)]

        def fetchone(self):
            return dict(row)

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    store = PostgresStore.__new__(PostgresStore)
    store._tx = lambda learner_id, admin: fake_tx()
    assert store.list_learners()[0].role == "admin"
    assert store.learner_by_name("alice").role == "admin"
    assert all("role" in sql for sql in calls)
