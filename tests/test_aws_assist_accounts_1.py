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


# Phase 2: the admin route.

from urllib.error import HTTPError  # noqa: E402
from urllib.request import Request, urlopen  # noqa: E402

from test_aws_assist_ui_learners import ADMIN, _call, _create, _json, _settings  # noqa: E402
from test_aws_assist_ui_learners import server as ui_server  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


def test_reset_token_route_returns_200_and_re_enables_learner(ui_server):
    base = ui_server(_settings(token="admin-secret"), store=MemoryStore())
    old_token = _create(base, "alice")
    assert _json(_call(f"{base}/api/admin/learners/alice/disable", "POST", ADMIN))[0] == 200
    status, body = _json(_call(f"{base}/api/admin/learners/alice/token", "POST", ADMIN))
    assert status == 200
    assert set(body) == {"name", "token", "disabled"}
    assert body["name"] == "alice" and isinstance(body["token"], str) and body["token"] != old_token
    assert body["disabled"] is False
    assert _json(_call(f"{base}/api/me", auth=("alice", body["token"]))) == (200, {"name": "alice", "admin": False})


def test_reset_token_route_unknown_learner_returns_404(ui_server):
    base = ui_server(_settings(token="admin-secret"), store=MemoryStore())
    assert _json(_call(f"{base}/api/admin/learners/nobody/token", "POST", ADMIN)) == (404, {"error": "learner not found"})


def test_reset_token_route_learner_returns_403(ui_server):
    base = ui_server(_settings(token="admin-secret"), store=MemoryStore())
    token = _create(base, "alice")
    assert _json(_call(f"{base}/api/admin/learners/alice/token", "POST", ("alice", token))) == (403, {"error": "forbidden"})


def test_reset_token_route_without_login_returns_401_with_basic_realm(ui_server):
    base = ui_server(_settings(token="admin-secret"), store=MemoryStore())
    try:
        urlopen(Request(base + "/api/admin/learners/alice/token", method="POST"), timeout=5)
        raise AssertionError("expected 401")
    except HTTPError as e:
        assert e.code == 401
        assert e.headers["WWW-Authenticate"] == 'Basic realm="aws-assist-ui"'


def test_reset_token_route_without_store_returns_503(ui_server):
    base = ui_server(_settings(token="admin-secret"), store=None)
    assert _json(_call(f"{base}/api/admin/learners/alice/token", "POST", ADMIN)) == (
        503, {"error": "history store unavailable"})


def test_reset_token_route_is_documented_in_readme():
    text = (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if "POST /api/admin/learners/<name>/token" in line)
    for part in ("404", "403", "401", "503"):
        assert part in row, part


# Phase 3: the page's New token button.

import json  # noqa: E402,F401

from test_aws_assist_ui_app import _node  # noqa: E402

INDEX = ROOT / "aws-assist-ui" / "index.html"


def test_token_message_exact_text():
    assert _node('console.log(JSON.stringify(tokenMessage("alice", "tok")))') == (
        "New token for alice (shown once, give it to them now): tok")


def test_new_token_button_label_is_same_for_enabled_and_disabled():
    out = _node('console.log(JSON.stringify([newTokenButtonLabel({name: "alice", disabled: false}), '
                'newTokenButtonLabel({name: "alice", disabled: true})]))')
    assert out == ["New token", "New token"]


def test_new_token_request_cancel_makes_no_api_call():
    out = _node("""(async () => {
      const asked = [], calls = [];
      const result = await requestNewToken("alice", (m) => { asked.push(m); return false; },
                                           (p, o) => { calls.push([p, o]); return {}; });
      console.log(JSON.stringify({asked, calls, result}));
    })();""")
    assert out == {"asked": ["Give alice a new token? The old one stops working."], "calls": [], "result": None}


def test_new_token_request_accept_posts_to_admin_token_route():
    out = _node("""(async () => {
      const calls = [];
      const result = await requestNewToken("alice", () => true, async (p, o) => {
        calls.push([p, o]); return {name: "alice", token: "newtok", disabled: false}; });
      console.log(JSON.stringify({calls, result}));
    })();""")
    assert out["calls"] == [["/api/admin/learners/alice/token", {"method": "POST"}]]
    assert out["result"] == {"name": "alice", "token": "newtok", "disabled": False}


def test_new_token_success_applies_message_and_disabled_false():
    out = _node('console.log(JSON.stringify([applyTokenReset({name: "alice", disabled: true}, "newtok"), '
                'tokenMessage("alice", "newtok")]))')
    applied, message = out
    assert applied["message"] == message
    assert applied["learner"] == {"name": "alice", "disabled": False}


def test_index_html_wires_new_token_button_without_innerhtml():
    text = INDEX.read_text(encoding="utf-8")
    body = text[text.index("function learnerRow(learner)"):text.index("async function loadLearners")]
    assert "newTokenButtonLabel(learner)" in body
    assert "applyTokenReset" in body
    assert 'document.querySelector("#learner-token").textContent' in body
    assert "innerHTML" not in text


# Phase 4: the MCP tool.

from test_aws_assist_mcp import _call as mcp_call  # noqa: E402  (the learners tests' _call is the HTTP helper)


def test_reset_learner_token_tool_against_real_handler(ui_server, monkeypatch):
    store = MemoryStore()
    learner, old = store.create_learner("alice")
    store.disable_learner("alice")
    base = ui_server(_settings(token="admin-secret"), store=store)
    monkeypatch.setenv("AWS_ASSIST_URL", base)
    monkeypatch.setenv("AWS_ASSIST_TOKEN", "admin-secret")
    body = mcp_call("reset_learner_token", {"name": "alice"})
    assert body["name"] == "alice"
    assert body["disabled"] is False
    assert body["token"] != old
    assert store.verify_token("alice", old) is None
    assert store.verify_token("alice", body["token"]).name == "alice"
