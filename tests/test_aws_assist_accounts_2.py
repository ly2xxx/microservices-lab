"""AWS assist accounts, piece 2 (docs/aws-assist-accounts.md): the admin's read-only view-as."""
from __future__ import annotations

import json  # noqa: F401
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
import test_aws_assist_ui_app  # noqa: E402,F401
import test_aws_assist_ui_learners as learners  # noqa: E402
from store import MemoryStore  # noqa: E402


@pytest.fixture
def ui_server():
    started = []

    def start(store="memory"):
        store = MemoryStore() if store == "memory" else store
        httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                    learners.app.make_handler(learners._settings(), "<html></html>", None, store=store))
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}", store

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _get(url, auth=learners.ADMIN):
    return learners._json(learners._call(url, auth=auth))


def _seed(store):
    alice, alice_token = store.create_learner("alice")
    bob, _ = store.create_learner("bob")
    return alice, alice_token, bob, store.create_conversation(alice.id, "learn", "Alice chat"), \
        store.create_conversation(bob.id, "learn", "Bob chat")


# Phase 1: the API.

def test_admin_conversation_list_uses_selected_learner(ui_server):
    base, store = ui_server()
    alice, _, _, alice_conv, _ = _seed(store)
    status, body = _get(f"{base}/api/conversations?learner=alice")
    assert status == 200
    assert [(row["id"], row["title"]) for row in body] == [(str(alice_conv.id), "Alice chat")]


def test_admin_conversation_detail_uses_selected_learner(ui_server):
    base, store = ui_server()
    alice, _, _, conv, _ = _seed(store)
    store.add_message(alice.id, conv.id, "alice question", {"summary": "answer"}, 1, "test-model", 1, 2, 3)
    status, body = _get(f"{base}/api/conversations/{conv.id}?learner=alice")
    assert status == 200
    assert body["conversation"]["id"] == str(conv.id)
    assert body["messages"][0]["question"] == "alice question"


@pytest.mark.parametrize("detail", [False, True])
@pytest.mark.parametrize("query", ["", "?learner="])
def test_admin_conversation_gets_require_non_empty_learner(ui_server, detail, query):
    base, store = ui_server()
    _, _, _, conv, _ = _seed(store)
    path = f"/api/conversations/{conv.id}" if detail else "/api/conversations"
    assert _get(base + path + query) == (400, {"error": "learner is required"})


@pytest.mark.parametrize("detail", [False, True])
def test_admin_conversation_gets_unknown_learner_404(ui_server, detail):
    base, store = ui_server()
    _, _, _, conv, _ = _seed(store)
    path = f"/api/conversations/{conv.id}" if detail else "/api/conversations"
    assert _get(base + path + "?learner=nobody") == (404, {"error": "learner not found"})


def test_learner_query_is_ignored_for_list_and_detail(ui_server):
    base, store = ui_server()
    _, alice_token, _, alice_conv, bob_conv = _seed(store)
    alice = ("alice", alice_token)
    status, body = _get(f"{base}/api/conversations?learner=bob", alice)
    assert status == 200 and [row["title"] for row in body] == ["Alice chat"]
    status, body = _get(f"{base}/api/conversations/{alice_conv.id}?learner=bob", alice)
    assert status == 200 and body["conversation"]["title"] == "Alice chat"
    assert _get(f"{base}/api/conversations/{bob_conv.id}?learner=bob", alice) == (
        404, {"error": "conversation not found"})


def test_admin_post_learner_routes_still_403(ui_server):
    base, store = ui_server()
    alice, _, _, conv, _ = _seed(store)
    before = (store.list_conversations(alice.id), store.questions_today(alice.id))
    for path, body in (("/api/conversations", {"mode": "learn"}),
                       (f"/api/conversations/{conv.id}/messages", {"question": "q"})):
        assert learners._json(learners._call(base + path, "POST", learners.ADMIN, body)) == (
            403, {"error": "admin cannot use learner routes"}), path
    assert (store.list_conversations(alice.id), store.questions_today(alice.id)) == before


def test_conversation_gets_without_store_503(ui_server):
    base, _ = ui_server(store=None)
    for auth in (learners.ADMIN, ("alice", "x")):
        for path in ("/api/conversations", "/api/conversations/00000000-0000-0000-0000-000000000000"):
            assert _get(base + path, auth) == (503, {"error": "history store unavailable"}), (path, auth)


def test_admin_progress_uses_reader_and_keeps_domains_shape(ui_server):
    base, store = ui_server()
    _seed(store)
    status, body = _get(f"{base}/api/progress?learner=alice")
    assert status == 200 and isinstance(body["domains"], list)
