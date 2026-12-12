"""AWS assist tutor, piece 3: a conversation's messages, oldest first, only for the learner who owns it."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))

from store import MemoryStore, PostgresStore  # noqa: E402


def test_memory_store_list_messages_oldest_first():
    store = MemoryStore()
    learner, _ = store.create_learner("alice")
    conversation = store.create_conversation(learner.id, "learn", "VPC")
    first = store.add_message(learner.id, conversation.id, "q1", {"summary": "a1"}, 1, "summary", 0, 0, 0)
    second = store.add_message(learner.id, conversation.id, "q2", {"summary": "a2"}, 1, "summary", 0, 0, 0)
    other = store.create_conversation(learner.id, "quiz", "Other")
    store.add_message(learner.id, other.id, "q3", {}, 1, "summary", 0, 0, 0)
    assert [m.id for m in store.list_messages(learner.id, conversation.id)] == [first.id, second.id]


def test_memory_store_list_messages_returns_empty_for_other_learner():
    store = MemoryStore()
    alice, _ = store.create_learner("alice")
    bob, _ = store.create_learner("bob")
    conversation = store.create_conversation(bob.id, "learn", "S3")
    store.add_message(bob.id, conversation.id, "q", {}, 1, "summary", 0, 0, 0)
    assert store.list_messages(alice.id, conversation.id) == []
    assert len(store.list_messages(bob.id, conversation.id)) == 1


def test_postgres_list_messages_sql_is_oldest_first():
    source = inspect.getsource(PostgresStore.list_messages)
    for part in ("JOIN conversations", "c.learner_id = %s", "ORDER BY m.created_at ASC, m.id ASC", "_tx(learner_id, False)"):
        assert part in source, part
