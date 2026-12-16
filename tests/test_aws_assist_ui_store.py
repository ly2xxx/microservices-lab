"""AWS assist tutor, piece 2: the history store (aws-assist-ui/schema.sql, models.py, store.py). Offline: MemoryStore
is exercised directly, PostgresStore against a fake psycopg connection, the schema as text.
"""
from __future__ import annotations

import hashlib
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

import models  # noqa: E402
import store  # noqa: E402

SCHEMA = (ROOT / "aws-assist-ui" / "schema.sql").read_text(encoding="utf-8")
POLICY = "learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on'"


def test_schema_sql_has_tables_constraints_and_learner_rows_policies():
    for table in ("learners", "conversations", "messages", "progress"):
        assert f"CREATE TABLE IF NOT EXISTS {table} (" in SCHEMA, table
    for column in ("token_sha256 text NOT NULL", "disabled boolean NOT NULL DEFAULT false",
                   "id uuid PRIMARY KEY DEFAULT gen_random_uuid()", "node_id text", "answer jsonb NOT NULL",
                   "schema_version integer NOT NULL", "prompt_tokens integer", "completion_tokens integer",
                   "latency_ms integer", "quiz_choice text", "quiz_correct integer", "quiz_total integer",
                   "last_seen timestamptz"):
        assert column in SCHEMA, column
    assert "name text NOT NULL UNIQUE CHECK (name ~ '^[a-z][a-z0-9-]{1,31}$')" in SCHEMA
    assert "CHECK (mode IN ('learn','quiz','compare','explain'))" in SCHEMA
    assert "PRIMARY KEY (learner_id, domain, service)" in SCHEMA
    for table in ("conversations", "messages", "progress"):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in SCHEMA, table
        assert f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;" in SCHEMA, table
        assert f"DROP POLICY IF EXISTS learner_rows ON {table};" in SCHEMA, table
        block = SCHEMA[SCHEMA.index(f"CREATE POLICY learner_rows ON {table}"):]
        block = block[:block.index(";")]
        assert block.count(POLICY) == 2, table  # USING and WITH CHECK
    assert "ROW LEVEL SECURITY" not in SCHEMA.split("CREATE TABLE IF NOT EXISTS conversations")[0].split("CREATE TABLE IF NOT EXISTS learners")[1]


def test_models_expose_expected_fields():
    assert set(models.Learner.model_fields) == {"id", "name", "disabled", "created_at", "role"}
    assert models.Learner(id=1, name="alice", disabled=False, created_at=datetime.now(timezone.utc)).role == "learner"
    assert set(models.Conversation.model_fields) == {"id", "learner_id", "mode", "title", "node_id", "created_at"}
    assert set(models.Message.model_fields) == {
        "id", "conversation_id", "learner_id", "question", "answer", "schema_version", "model", "prompt_tokens",
        "completion_tokens", "latency_ms", "quiz_choice", "created_at"}


def test_memory_store_hashes_token_and_verifies():
    s = store.MemoryStore()
    learner, token = s.create_learner("alice")
    assert isinstance(token, str) and len(token) >= 32
    stored = s._token_hashes[learner.id]
    assert re.fullmatch(r"[0-9a-f]{64}", stored) and stored == hashlib.sha256(token.encode()).hexdigest()
    assert token not in repr(learner) and token not in repr(s._learners)
    assert s.verify_token("alice", token) == learner
    assert s.verify_token("alice", "wrong") is None and s.verify_token("nobody", token) is None
    assert "hmac.compare_digest" in (ROOT / "aws-assist-ui" / "store.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["Alice", "a", "1abc", "a" * 33, "al ice", ""])
def test_memory_store_rejects_invalid_names(name):
    with pytest.raises(ValueError):
        store.MemoryStore().create_learner(name)


def test_memory_store_duplicate_and_disable():
    s = store.MemoryStore()
    learner, token = s.create_learner("alice")
    with pytest.raises(store.DuplicateLearner):
        s.create_learner("alice")
    disabled = s.disable_learner("alice")
    assert disabled.disabled is True and disabled.id == learner.id
    assert s.verify_token("alice", token) is None


def test_memory_store_get_conversation_is_learner_scoped():
    s = store.MemoryStore()
    alice, token = s.create_learner("alice")
    bob, _ = s.create_learner("bob")
    conversation = s.create_conversation(bob.id, "learn", "VPCs")
    assert s.get_conversation(alice.id, conversation.id) is None
    assert s.get_conversation(bob.id, conversation.id) == conversation
    assert s.list_conversations(alice.id) == [] and s.list_conversations(bob.id) == [conversation]
    with pytest.raises(store.LearnerNotFound):
        s.add_message(alice.id, conversation.id, "q", {}, 1, "summary", 0, 0, 0)
    assert s.disable_learner("alice").disabled is True
    assert s.learner_by_name("alice").disabled is True
    assert s.verify_token("alice", token) is None
    assert s.disable_learner("nobody") is None
    with pytest.raises(ValueError):
        s.create_conversation(bob.id, "chat", "x")


def test_memory_store_add_message_requires_owned_conversation():
    s = store.MemoryStore()
    learner, _ = s.create_learner("alice")
    conversation = s.create_conversation(learner.id, "quiz", "IAM")
    message = s.add_message(learner.id, conversation.id, "What is a role?", {"summary": "x"}, 1, "summary", 5, 6, 7)
    assert isinstance(message, models.Message) and message.answer == {"summary": "x"}
    assert s.questions_today(learner.id) == 1
    other, _ = s.create_learner("bob")
    with pytest.raises(store.LearnerNotFound):
        s.add_message(other.id, conversation.id, "q", {}, 1, "summary", 0, 0, 0)
    assert s.questions_today(other.id) == 0
    s.record_quiz(learner.id, "secure", "iam", 1, 1)
    s.record_quiz(learner.id, "secure", "iam", 1, 2)
    progress = s._progress[(learner.id, "secure", "iam")]
    assert (progress["quiz_correct"], progress["quiz_total"]) == (1, 2)


class _FakeCursor:
    def __init__(self, calls, rows):
        self.calls, self.rows = calls, rows

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConnection:
    def __init__(self, calls, rows):
        self.calls, self.rows = calls, rows

    def cursor(self):
        return _FakeCursor(self.calls, self.rows)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_postgres_store_applies_schema_on_construction(monkeypatch):
    calls, rows, connects = [], [], []

    def connect(url, **kwargs):
        connects.append((url, kwargs))
        return _FakeConnection(calls, rows)

    monkeypatch.setattr(store.psycopg, "connect", connect)
    s = store.PostgresStore("postgresql://example")
    assert any("CREATE TABLE IF NOT EXISTS learners" in sql for sql, _ in calls)
    assert connects[0][1].get("autocommit") is True
    calls.clear()
    assert s.get_conversation(7, uuid.uuid4()) is None
    assert ("SELECT set_config('app.learner_id', %s, true)", ("7",)) in calls
    assert ("SELECT set_config('app.admin', %s, true)", ("off",)) in calls
    calls.clear()
    s.list_learners()
    assert ("SELECT set_config('app.learner_id', %s, true)", ("",)) in calls
    assert ("SELECT set_config('app.admin', %s, true)", ("on",)) in calls


def test_postgres_store_add_message_only_into_own_conversation(monkeypatch):
    calls = []
    monkeypatch.setattr(store.psycopg, "connect", lambda url, **kw: _FakeConnection(calls, []))
    s = store.PostgresStore("postgresql://example")
    with pytest.raises(store.LearnerNotFound):  # no row back: the conversation is not this learner's
        s.add_message(3, uuid.uuid4(), "q", {}, 1, "summary", 0, 0, 0)
    insert = next(sql for sql, _ in calls if sql.startswith("INSERT INTO messages"))
    assert "FROM conversations c WHERE c.id = %s AND c.learner_id = %s" in insert


def test_postgres_store_tx_sets_learner_and_admin_config(monkeypatch):
    calls = []
    monkeypatch.setattr(store.psycopg, "connect", lambda url, **kw: _FakeConnection(calls, []))
    s = store.PostgresStore("postgresql://example")
    calls.clear()
    with s._tx(7, False):
        pass
    with s._tx(None, True):
        pass
    assert calls == [("SELECT set_config('app.learner_id', %s, true)", ("7",)),
                     ("SELECT set_config('app.admin', %s, true)", ("off",)),
                     ("SELECT set_config('app.learner_id', %s, true)", ("",)),
                     ("SELECT set_config('app.admin', %s, true)", ("on",))]


# ---------------------------------------------------------------- piece 4: quiz answers, progress, domain counts

def _quiz_message(s, learner, domain="secure", service="s3"):
    conversation = s.create_conversation(learner.id, "quiz", "Q")
    answer = {"check": {"question": "Q?", "options": ["a", "b", "c", "d"], "answer_index": 1, "explanation": "E"},
              "exam_domain": domain, "services": [service]}
    return s.add_message(learner.id, conversation.id, "q", answer, 1, "summary", 0, 0, 0)


def test_memory_answer_quiz_sets_once_and_scopes_learner():
    s = store.MemoryStore()
    l1, _ = s.create_learner("alice")
    l2, _ = s.create_learner("bob")
    message = _quiz_message(s, l1)
    assert s.answer_quiz(l1.id, message.id, 2).quiz_choice == "2"
    assert s.get_message(l1.id, message.id).quiz_choice == "2"
    with pytest.raises(store.AlreadyAnswered):
        s.answer_quiz(l1.id, message.id, 1)
    assert s.answer_quiz(l2.id, message.id, 0) is None
    assert s.answer_quiz(l1.id, 9999, 0) is None
    assert s.get_message(l1.id, message.id).quiz_choice == "2"


def test_memory_progress_and_domain_counts_are_per_learner():
    s = store.MemoryStore()
    l1, _ = s.create_learner("alice")
    l2, _ = s.create_learner("bob")
    s.record_quiz(l1.id, "secure", "iam", 1, 2)
    s.record_quiz(l2.id, "cost", "ec2", 3, 3)
    _quiz_message(s, l1, "secure")
    _quiz_message(s, l1, "secure")
    _quiz_message(s, l1, "cost")
    _quiz_message(s, l2, "resilient")
    assert s.progress(l1.id) == [{"domain": "secure", "service": "iam", "quiz_correct": 1, "quiz_total": 2}]
    assert s.domain_counts(l1.id) == {"secure": 2, "cost": 1}
    assert s.domain_counts(l2.id) == {"resilient": 1}


def test_memory_progress_and_domain_counts_are_empty_for_new_learner():
    s = store.MemoryStore()
    new_learner, _ = s.create_learner("carol")
    assert s.progress(new_learner.id) == [] and s.domain_counts(new_learner.id) == {}


def test_get_message_is_learner_scoped():
    s = store.MemoryStore()
    l1, _ = s.create_learner("alice")
    l2, _ = s.create_learner("bob")
    message = _quiz_message(s, l1)
    assert s.get_message(l1.id, message.id) == message
    assert s.get_message(l2.id, message.id) is None


def _postgres_source() -> str:
    text = (ROOT / "aws-assist-ui" / "store.py").read_text(encoding="utf-8")
    return text[text.index("class PostgresStore"):]


def test_postgres_answer_quiz_sql_is_scoped_and_distinguishes_already_answered():
    source = _postgres_source()
    region = source[source.index("def answer_quiz"):source.index("def progress")]
    for part in ("UPDATE messages SET quiz_choice = %s", "learner_id = %s", "quiz_choice IS NULL", "RETURNING",
                 "AlreadyAnswered", "_tx(learner_id, False)"):
        assert part in region, part


def test_postgres_progress_and_domain_counts_sql_text():
    source = _postgres_source()
    for part in ("SUM(quiz_correct)", "SUM(quiz_total)", "GROUP BY domain, service", "answer->>'exam_domain'", "COUNT(*)"):
        assert part in source, part
