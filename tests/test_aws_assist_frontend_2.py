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


# ---------------------------------------------------------------- phase 2: named-account login and sessions

import base64  # noqa: E402
import json  # noqa: E402
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

import app  # noqa: E402
from test_aws_assist_ui_learners import server  # noqa: E402,F401

MACHINE = "machine-token"


def _request(url, method="GET", body=None, headers=None):
    """(status, headers, parsed JSON body)."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, json.loads(response.read().decode() or "null")
    except urllib.error.HTTPError as error:
        return error.code, error.headers, json.loads(error.read().decode() or "null")


def _basic(name, password):
    return {"Authorization": "Basic " + base64.b64encode(f"{name}:{password}".encode()).decode()}


def _app(server):
    store = MemoryStore()
    return server(app.load_settings({"ASSIST_UI_TOKEN": MACHINE}), store=store), store


def _login(base, name, password):
    """(status, body, cookie header for the session or None)."""
    status, headers, body = _request(f"{base}/api/login", "POST", {"name": name, "password": password})
    cookie = headers.get("Set-Cookie") or ""
    return status, body, cookie.split(";")[0] if cookie.startswith("aws_assist_session=") else None


def test_check_credentials_machine_token_returns_null_learner_admin():
    settings = app.load_settings({"ASSIST_UI_TOKEN": MACHINE})
    auth = app._check_credentials(settings, MemoryStore(), "any", MACHINE)
    assert auth.learner is None
    assert auth.admin is True
    assert auth.valid is True


def test_login_learner_returns_name_admin_false_and_cookie(server):
    base, store = _app(server)
    _, token = store.create_learner("alice")
    status, body, cookie = _login(base, "alice", token)
    assert (status, body) == (200, {"name": "alice", "admin": False})
    assert cookie is not None and cookie.startswith("aws_assist_session=")


def test_login_admin_returns_name_admin_true_and_cookie(server):
    base, store = _app(server)
    _, token = store.create_learner("victor", "admin")
    status, body, cookie = _login(base, "victor", token)
    assert (status, body) == (200, {"name": "victor", "admin": True})
    assert cookie is not None


def test_login_machine_token_returns_401_no_cookie_and_no_session(server):
    base, store = _app(server)
    status, headers, body = _request(f"{base}/api/login", "POST", {"name": "anyone", "password": MACHINE})
    assert (status, body) == (401, {"error": "invalid credentials"})
    assert "aws_assist_session=" not in (headers.get("Set-Cookie") or "")
    assert store._sessions == {}


def test_api_me_machine_basic_returns_null_name_admin_true(server):
    base, _ = _app(server)
    status, _, body = _request(f"{base}/api/me", headers=_basic("admin", MACHINE))
    assert (status, body) == (200, {"name": None, "admin": True})
    assert "role" not in body


def test_api_me_named_admin_returns_name_admin_true_without_role(server):
    base, store = _app(server)
    _, token = store.create_learner("victor", "admin")
    _, _, cookie = _login(base, "victor", token)
    status, _, body = _request(f"{base}/api/me", headers={"Cookie": cookie})
    assert (status, body) == (200, {"name": "victor", "admin": True})
    assert "role" not in body


def test_api_me_learner_returns_name_admin_false_without_role(server):
    base, store = _app(server)
    _, token = store.create_learner("alice")
    _, _, cookie = _login(base, "alice", token)
    status, _, body = _request(f"{base}/api/me", headers={"Cookie": cookie})
    assert (status, body) == (200, {"name": "alice", "admin": False})
    assert "role" not in body


def test_session_ends_on_disable_reset_role_mismatch_and_missing_account():
    store = MemoryStore()
    alice, _ = store.create_learner("alice")
    token = store.create_session(alice.id, False)
    assert store.session(token) == (alice, False)
    store.disable_learner("alice")
    assert store.session(token) is None

    bob, _ = store.create_learner("bob")
    token = store.create_session(bob.id, False)
    store.reset_token("bob")
    assert store.session(token) is None

    victor, _ = store.create_learner("victor", "admin")
    assert store.session(store.create_session(victor.id, False)) is None  # the session's flag disagrees with the role
    assert store.session(store.create_session(999, False)) is None  # no such account
    assert store.session(store.create_session(None, True)) is None  # an old machine-credential session


# ---------------------------------------------------------------- phase 3: the admin API's role and self-protection

UI = {"X-Requested-With": "aws-assist-ui"}


def _admin_create(base, body):
    return _request(f"{base}/api/admin/learners", "POST", body, _basic("admin", MACHINE))


def _rows(base):
    status, _, rows = _request(f"{base}/api/admin/learners", headers=_basic("admin", MACHINE))
    assert status == 200
    return {row["name"]: row for row in rows}


def test_admin_create_learner_defaults_role_and_list_shows_learner(server):
    base, _ = _app(server)
    status, _, body = _admin_create(base, {"name": "alice"})
    assert status == 201 and body["token"]
    assert _rows(base)["alice"]["role"] == "learner"


def test_admin_create_learner_admin_role_and_list_shows_admin(server):
    base, _ = _app(server)
    status, _, body = _admin_create(base, {"name": "victor", "role": "admin"})
    assert status == 201 and body["token"]
    assert _rows(base)["victor"]["role"] == "admin"


@pytest.mark.parametrize("role", ["", "owner", None])
def test_admin_create_learner_invalid_role_returns_400_and_no_account(server, role):
    base, _ = _app(server)
    status, _, body = _admin_create(base, {"name": "alice", "role": role})
    assert (status, body) == (400, {"error": "invalid role"})
    assert "alice" not in _rows(base)


def test_admin_list_rows_each_have_role(server):
    base, _ = _app(server)
    _admin_create(base, {"name": "alice"})
    _admin_create(base, {"name": "victor", "role": "admin"})
    rows = _rows(base)
    assert set(rows) == {"alice", "victor"}
    assert all(row["role"] in ("learner", "admin") for row in rows.values())


def _admin_session(base, store):
    _, token = store.create_learner("victor", "admin")
    _, _, cookie = _login(base, "victor", token)
    return token, {"Cookie": cookie, **UI}


def test_admin_cannot_disable_own_account_returns_409(server):
    base, store = _app(server)
    _, headers = _admin_session(base, store)
    status, _, body = _request(f"{base}/api/admin/learners/victor/disable", "POST", headers=headers)
    assert (status, body) == (409, {"error": "cannot change your own account"})
    assert _rows(base)["victor"]["disabled"] is False


def test_admin_cannot_reset_own_token_returns_409(server):
    base, store = _app(server)
    token, headers = _admin_session(base, store)
    status, _, body = _request(f"{base}/api/admin/learners/victor/token", "POST", headers=headers)
    assert (status, body) == (409, {"error": "cannot change your own account"})
    assert _login(base, "victor", token)[0] == 200


# ---------------------------------------------------------------- phase 4: MCP role, first-admin docs, Secure rule

import importlib.util  # noqa: E402

from test_aws_assist_frontend_1 import CERT_ARN, _deploy, _manifest  # noqa: E402


def _mcp(monkeypatch):
    spec = importlib.util.spec_from_file_location("aws_assist_mcp_server_frontend_2", ROOT / "aws-assist-mcp" / "server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    calls = []
    answer = {"name": "x", "token": "t"}

    def fake_api(method, path, body=None):
        calls.append((method, path, body))
        return answer

    monkeypatch.setattr(module, "_api", fake_api)
    return module, calls, answer


def test_mcp_create_learner_defaults_to_learner_role(monkeypatch):
    module, calls, answer = _mcp(monkeypatch)
    assert module.create_learner("alice") is answer
    assert calls == [("POST", "/api/admin/learners", {"name": "alice", "role": "learner"})]


def test_mcp_create_learner_accepts_admin_role(monkeypatch):
    module, calls, _ = _mcp(monkeypatch)
    module.create_learner("victor", "admin")
    assert calls == [("POST", "/api/admin/learners", {"name": "victor", "role": "admin"})]


def test_readme_documents_first_admin_with_machine_credential():
    text = (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8")
    for part in ("AWS_ASSIST_UI_TOKEN", "port-forward", "curl", "/api/admin/learners", '"role": "admin"', "create_learner"):
        assert part in text, part


def _secure_value(calls):
    manifest = _manifest(calls)
    assert "__SECURE_COOKIE__" not in manifest
    for value in ("0", "1"):
        if f'name: ASSIST_UI_SECURE_COOKIE\n              value: "{value}"' in manifest:
            return value
    raise AssertionError(manifest)


def test_up_secure_cookie_is_1_only_when_public_service_applies(tmp_path):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok", AWS_ASSIST_UI_CERT_ARN=CERT_ARN)
    assert proc.returncode == 0, proc.stderr
    assert _secure_value(calls) == "1"


@pytest.mark.parametrize("profile, token, cert", [("production", "tok", CERT_ARN), ("dev", None, CERT_ARN),
                                                  ("dev", "tok", None)])
def test_up_secure_cookie_is_0_without_full_public_service_condition(tmp_path, profile, token, cert):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE=profile, AWS_ASSIST_UI_TOKEN=token, AWS_ASSIST_UI_CERT_ARN=cert)
    assert proc.returncode == 0, proc.stderr
    assert _secure_value(calls) == "0"
