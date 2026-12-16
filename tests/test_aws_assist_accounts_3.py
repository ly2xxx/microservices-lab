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
    assert store.session(token) == (learner, False)


def test_memory_store_create_session_for_admin_returns_admin():
    store = MemoryStore()
    account, _ = store.create_learner("admin", "admin")
    token = store.create_session(account.id, True)
    assert store.session(token) == (account, True)


def test_memory_store_session_unknown_returns_none():
    assert MemoryStore().session("not-a-session") is None


def test_memory_store_expired_session_returns_none(monkeypatch):
    store = MemoryStore()
    learner, _ = store.create_learner("alice")
    start = store_module.time.time()
    token = store.create_session(learner.id, False)
    monkeypatch.setattr(store_module.time, "time", lambda: start + store_module.SESSION_SECONDS + 1)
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


def test_postgres_store_reset_token_deletes_sessions_in_same_execute():
    from datetime import datetime, timezone
    from models import Learner
    calls = []
    row = {"id": 1, "name": "alice", "disabled": False, "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc)}

    class FakeCursor:
        def execute(self, sql, params=None):
            calls.append((sql, params))

        def fetchone(self):
            return row

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    store = object.__new__(PostgresStore)
    store._tx = lambda learner_id, admin: fake_tx()
    learner, new_token = store.reset_token("alice")
    assert len(calls) == 1
    assert "UPDATE learners" in calls[0][0] and "DELETE FROM sessions" in calls[0][0]
    assert (learner, new_token) == (Learner(**row), new_token) and new_token


# Phase 2: login and logout.

import json  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

import pytest  # noqa: E402

from test_aws_assist_ui_learners import _create, _settings, server  # noqa: E402,F401

COOKIE_RE = re.compile(r"^aws_assist_session=([^;]+); HttpOnly; SameSite=Strict; Path=/; Max-Age=43200$")
UI = {"X-Requested-With": "aws-assist-ui"}


def _request(url, method="GET", body=None, raw=None, headers=None):
    """(status, headers, text); body is JSON-encoded, raw is sent as is."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read().decode()


def _login(base, name, password):
    status, headers, text = _request(f"{base}/api/login", "POST", {"name": name, "password": password})
    match = COOKIE_RE.match(headers.get("Set-Cookie") or "")
    return status, json.loads(text), match.group(1) if match else None


def test_login_learner_returns_name_admin_false_and_cookie(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    token = _create(base, "alice")
    status, body, session = _login(base, "alice", token)
    assert (status, body) == (200, {"name": "alice", "admin": False})
    assert session is not None
    learner, admin = store.session(session)
    assert learner.name == "alice" and admin is False


def test_login_admin_returns_submitted_name_admin_true_and_cookie(server):
    store = MemoryStore()
    account, token = store.create_learner("admin", "admin")
    base = server(_settings(token="admin-secret"), store=store)
    status, body, session = _login(base, "admin", token)
    assert (status, body) == (200, {"name": "admin", "admin": True})
    assert store.session(session) == (account, True)


@pytest.mark.parametrize("raw", [b"", b"{not json", b"{}", json.dumps({"name": "alice"}).encode(),
                                 json.dumps({"name": "a", "password": "b", "extra": 1}).encode(),
                                 json.dumps({"name": "", "password": "b"}).encode(),
                                 json.dumps({"name": "a", "password": ""}).encode()])
def test_login_bad_request_returns_400_without_cookie(server, raw):
    base = server(_settings(), store=MemoryStore())
    status, headers, text = _request(f"{base}/api/login", "POST", raw=raw)
    assert status == 400 and "error" in json.loads(text)
    assert "aws_assist_session" not in (headers.get("Set-Cookie") or "")


def test_login_invalid_credentials_returns_401_without_cookie(server):
    base = server(_settings(), store=MemoryStore())
    _create(base, "alice")
    for login in ({"name": "nobody", "password": "x"}, {"name": "alice", "password": "wrong"}):
        status, headers, text = _request(f"{base}/api/login", "POST", login)
        assert (status, json.loads(text)) == (401, {"error": "invalid credentials"})
        assert "aws_assist_session=" not in (headers.get("Set-Cookie") or "")


def test_login_without_store_returns_503(server):
    base = server(_settings(), store=None)
    status, _, text = _request(f"{base}/api/login", "POST", {"name": "a", "password": "b"})
    assert (status, json.loads(text)) == (503, {"error": "history store unavailable"})


def test_logout_deletes_session_returns_ok_and_clears_cookie(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    _, _, session = _login(base, "alice", _create(base, "alice"))
    status, headers, text = _request(f"{base}/api/logout", "POST",
                                     headers={"Cookie": f"aws_assist_session={session}", **UI})
    assert (status, json.loads(text)) == (200, {"ok": True})
    assert "aws_assist_session=;" in headers["Set-Cookie"] and "Max-Age=0" in headers["Set-Cookie"]
    assert store.session(session) is None
    assert _request(f"{base}/api/me", headers={"Cookie": f"aws_assist_session={session}"})[0] == 401


def test_logout_without_session_returns_ok_and_clears_cookie(server):
    base = server(_settings(), store=MemoryStore())
    status, headers, text = _request(f"{base}/api/logout", "POST", headers=UI)
    assert (status, json.loads(text)) == (200, {"ok": True})
    assert "aws_assist_session=;" in headers["Set-Cookie"] and "Max-Age=0" in headers["Set-Cookie"]


def test_readme_routes_lists_login_and_logout():
    text = (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8")
    routes = text[text.index("## Routes"):].split("\n## ", 1)[0]
    assert "| `POST /api/login` |" in routes and "| `POST /api/logout` |" in routes


def test_api_me_uses_session_cookie_before_basic(server):
    base = server(_settings(token="admin-secret"), store=MemoryStore())
    _, _, session = _login(base, "alice", _create(base, "alice"))
    admin_basic = "Basic " + __import__("base64").b64encode(b"any:admin-secret").decode()
    status, _, text = _request(f"{base}/api/me", headers={"Cookie": f"aws_assist_session={session}",
                                                          "Authorization": admin_basic})
    assert (status, json.loads(text)) == (200, {"name": "alice", "admin": False})


def test_api_me_admin_session_returns_null_name(server):
    store = MemoryStore()
    _, token = store.create_learner("admin", "admin")
    base = server(_settings(token="admin-secret"), store=store)
    _, _, session = _login(base, "admin", token)
    status, _, text = _request(f"{base}/api/me", headers={"Cookie": f"aws_assist_session={session}"})
    assert (status, json.loads(text)) == (200, {"name": "admin", "admin": True})
    assert "role" not in json.loads(text)


def test_api_me_basic_still_works(server):
    from test_aws_assist_ui_learners import ADMIN, _call, _json
    base = server(_settings(token="admin-secret"), store=MemoryStore())
    token = _create(base, "alice")
    assert _json(_call(f"{base}/api/me", auth=("alice", token))) == (200, {"name": "alice", "admin": False})
    assert _json(_call(f"{base}/api/me", auth=ADMIN)) == (200, {"name": None, "admin": True})



# Phase 3: the header rule, the challenge rule and the open page.

def test_cookie_authenticated_non_get_without_header_returns_403(server):
    base = server(_settings(), store=MemoryStore())
    _, _, session = _login(base, "alice", _create(base, "alice"))
    cookie = {"Cookie": f"aws_assist_session={session}"}
    status, _, text = _request(f"{base}/api/logout", "POST", headers=cookie)
    assert (status, json.loads(text)) == (403, {"error": "missing X-Requested-With"})
    assert _request(f"{base}/api/me", headers=cookie)[0] == 200


def test_basic_authenticated_non_get_without_header_is_not_missing_header(server):
    from test_aws_assist_ui_learners import ADMIN, _call, _json
    base = server(_settings(), store=MemoryStore())
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "bob"}))
    assert status == 201 and body["name"] == "bob" and body["token"]
    assert body != {"error": "missing X-Requested-With"}


def test_protected_route_401_has_challenge_without_ui_header(server):
    base = server(_settings(), store=MemoryStore(), collect=lambda: {"graphs": []})
    status, headers, _ = _request(f"{base}/api/graph")
    assert status == 401 and headers["WWW-Authenticate"] == 'Basic realm="aws-assist-ui"'


def test_protected_route_401_has_no_challenge_with_ui_header(server):
    base = server(_settings(), store=MemoryStore(), collect=lambda: {"graphs": []})
    status, headers, _ = _request(f"{base}/api/graph", headers=UI)
    assert status == 401 and "WWW-Authenticate" not in headers


def test_root_serves_page_without_credentials_or_bad_basic(server):
    base = server(_settings(token="admin-secret"), store=MemoryStore(), page="<html>PAGE</html>")
    wrong = "Basic " + __import__("base64").b64encode(b"alice:wrong").decode()
    for headers in ({}, {"Authorization": wrong}):
        status, _, text = _request(f"{base}/", headers=headers)
        assert status == 200 and "PAGE" in text


def test_api_graph_still_requires_login_with_token(server):
    base = server(_settings(token="admin-secret"), store=MemoryStore(), collect=lambda: {"graphs": []})
    status, headers, _ = _request(f"{base}/api/graph")
    assert status == 401 and headers["WWW-Authenticate"] == 'Basic realm="aws-assist-ui"'
