"""AWS assist tutor, piece 2: who is calling (/api/me) and the admin's learner routes, with a MemoryStore. Offline:
the server runs on 127.0.0.1.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app_learners", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app
_SPEC.loader.exec_module(app)

from store import MemoryStore  # noqa: E402  (app.py put aws-assist-ui on sys.path)

ADMIN = ("any-user", "admin-secret")


def _call(url, method="GET", auth=None, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if auth is not None:
        request.add_header("Authorization", "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def _json(result):
    status, text = result
    return status, json.loads(text)


@pytest.fixture
def server():
    started = []

    def start(settings, store=None, collect=None, page="<html>PAGE</html>"):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(settings, page, collect, store=store))
        httpd.access_log = []
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _settings(token="admin-secret"):
    return app.Settings(port=0, token=token, regions=["eu-west-1"])


def _create(base, name="alice"):
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": name}))
    assert status == 201, body
    return body["token"]


def test_me_anonymous_returns_null_and_false(server):
    base = server(_settings(token=""), store=MemoryStore())
    assert _json(_call(f"{base}/api/me")) == (200, {"name": None, "admin": False})


def test_me_learner_auth_returns_name(server):
    base = server(_settings(), store=MemoryStore())
    token = _create(base)
    assert _json(_call(f"{base}/api/me", auth=("alice", token))) == (200, {"name": "alice", "admin": False})


def test_me_admin_auth_returns_admin_true(server):
    base = server(app.load_settings({"ASSIST_UI_TOKEN": "admin-secret"}), store=MemoryStore())
    assert _json(_call(f"{base}/api/me", auth=ADMIN)) == (200, {"name": None, "admin": True})


def test_me_wrong_password_401(server):
    base = server(_settings(), store=MemoryStore())
    _create(base)
    assert _call(f"{base}/api/me", auth=("alice", "wrong"))[0] == 401


def test_malformed_basic_auth_401(server):
    base = server(_settings(), store=MemoryStore())
    for header in ("Basic not-base64!!", "Basic " + base64.b64encode(b"no-colon").decode(), "Bearer abc"):
        request = urllib.request.Request(f"{base}/api/me", headers={"Authorization": header})
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=5)
        assert error.value.code == 401, header


def test_disabled_learner_401(server):
    base = server(_settings(), store=MemoryStore())
    token = _create(base)
    assert _call(f"{base}/api/admin/learners/alice/disable", "POST", ADMIN)[0] == 200
    assert _call(f"{base}/api/me", auth=("alice", token))[0] == 401


def test_admin_can_create_list_disable_learner(server):
    base = server(_settings(), store=MemoryStore())
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "alice"}))
    assert status == 201 and body["name"] == "alice" and isinstance(body["token"], str) and set(body) == {"name", "token"}
    token = body["token"]
    assert _json(_call(f"{base}/api/admin/learners", auth=ADMIN)) == (200, [{"name": "alice", "disabled": False, "role": "learner"}])
    assert _json(_call(f"{base}/api/admin/learners/alice/disable", "POST", ADMIN)) == (200, {"name": "alice", "disabled": True})
    assert _json(_call(f"{base}/api/admin/learners", auth=ADMIN)) == (200, [{"name": "alice", "disabled": True, "role": "learner"}])
    assert _call(f"{base}/api/me", auth=("alice", token))[0] == 401
    assert _call(f"{base}/api/admin/learners/nobody/disable", "POST", ADMIN)[0] == 404


def test_duplicate_learner_returns_409(server):
    base = server(_settings(), store=MemoryStore())
    _create(base)
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "alice"})[0] == 409


def test_bad_name_returns_400(server):
    base = server(_settings(), store=MemoryStore())
    for bad in ("A", "a", "alice_", "a" * 33, 7, None):
        assert _call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": bad})[0] == 400, bad
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, {})[0] == 400


def test_learner_on_admin_route_returns_403(server):
    base = server(_settings(), store=MemoryStore())
    token = _create(base)
    assert _call(f"{base}/api/admin/learners", auth=("alice", token))[0] == 403
    assert _call(f"{base}/api/admin/learners", "POST", ("alice", token), {"name": "bob"})[0] == 403
    assert _call(f"{base}/api/admin/learners/alice/disable", "POST", ("alice", token))[0] == 403


def test_missing_admin_auth_returns_401(server):
    base = server(_settings(), store=MemoryStore())
    assert _call(f"{base}/api/admin/learners")[0] == 401
    assert _call(f"{base}/api/admin/learners", auth=("alice", "wrong"))[0] == 401
    base_no_token = server(_settings(token=""), store=MemoryStore())
    assert _call(f"{base_no_token}/api/admin/learners", "POST", ("any", ""), {"name": "alice"})[0] == 401


def test_large_json_body_returns_413(server):
    base = server(_settings(), store=MemoryStore())
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"x" * 65537)[0] == 413


def test_invalid_json_returns_400(server):
    base = server(_settings(), store=MemoryStore())
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"{")[0] == 400
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"[1, 2]")[0] == 400


def test_history_routes_503_without_database(server):
    base = server(app.load_settings({"ASSIST_UI_TOKEN": "admin-secret", "DATABASE_URL": ""}), store=None)
    unavailable = (503, {"error": "history store unavailable"})
    assert _json(_call(f"{base}/api/me")) == unavailable
    assert _json(_call(f"{base}/api/admin/learners", auth=ADMIN)) == unavailable
    assert _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "alice"})) == unavailable


def test_diagram_routes_work_without_database(server):
    settings = app.load_settings({"ASSIST_UI_TOKEN": "", "DATABASE_URL": ""})
    assert settings.database_url == ""
    base = server(settings, store=None, collect=lambda: {"generated": "x", "regions": [], "graphs": []})
    assert _call(f"{base}/") == (200, "<html>PAGE</html>")
    assert _json(_call(f"{base}/api/graph")) == (200, {"generated": "x", "regions": [], "graphs": []})


def test_admin_precedence_over_learner_name(server):
    base = server(_settings(), store=MemoryStore())
    _create(base)
    assert _json(_call(f"{base}/api/me", auth=("alice", "admin-secret"))) == (200, {"name": None, "admin": True})


def test_token_is_stored_as_sha256_hex(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    token = _create(base)
    learner = store.learner_by_name("alice")
    stored = store._token_hashes[learner.id]
    assert len(stored) == 64 and stored == hashlib.sha256(token.encode()).hexdigest()


def test_load_settings_reads_database_url():
    assert app.load_settings({"DATABASE_URL": "postgresql://u:p@h:5432/d"}).database_url == "postgresql://u:p@h:5432/d"
    assert app.load_settings({}).database_url == ""


def test_authenticate_returns_auth():
    store = MemoryStore()
    _, token = store.create_learner("alice")
    settings = _settings()
    basic = lambda user, password: "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()  # noqa: E731
    assert app.authenticate(settings, store, basic("x", "admin-secret")) == app.Auth(None, True, True)
    assert app.authenticate(settings, store, basic("alice", token)).learner.name == "alice"
    assert app.authenticate(settings, store, basic("alice", "nope")) == app.Auth(None, False, False)
    assert app.authenticate(settings, store, None) == app.Auth(None, False, False)
    assert app.authenticate(_settings(token=""), store, basic("x", "")) == app.Auth(None, False, False)


def test_other_post_paths_stay_405(server):
    base = server(_settings(), store=MemoryStore())
    for path in ("/", "/api/graph", "/api/me", "/api/admin/learners/alice", "/api/admin/learners/Bad%20Name/disable"):
        assert _call(f"{base}{path}", "POST", ADMIN, {})[0] == 405, path


def test_token_never_logged(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    token = _create(base)
    _call(f"{base}/api/me", auth=("alice", token))
    import gc
    logs = [s.access_log for s in gc.get_objects() if isinstance(s, ThreadingHTTPServer) and hasattr(s, "access_log")]
    assert any(logs) and not [line for log in logs for line in log if token in line or "admin-secret" in line]


# ---------------------------------------------------------------- piece 4: learners open the page

GRAPH = {"generated": "x", "regions": ["eu-west-1"], "graphs": []}


def test_root_and_api_graph_accept_enabled_learner_when_token_set(server):
    store = MemoryStore()
    base = server(_settings(), store=store, collect=lambda: GRAPH)
    _, token = store.create_learner("alice")
    assert _call(f"{base}/", auth=("alice", token)) == (200, "<html>PAGE</html>")
    assert _json(_call(f"{base}/api/graph", auth=("alice", token))) == (200, GRAPH)
    assert _call(f"{base}/", auth=ADMIN) == (200, "<html>PAGE</html>")


def test_root_and_api_graph_reject_disabled_learner(server):
    store = MemoryStore()
    base = server(_settings(), store=store, collect=lambda: GRAPH)
    _, token = store.create_learner("alice")
    store.disable_learner("alice")
    # The page is open (docs/aws-assist-accounts.md, piece 3); the graph still needs an enabled login.
    for auth in (("alice", token), ("alice", "wrong"), None):
        status, body = _call(f"{base}/", auth=auth)
        assert status == 200 and "PAGE" in body, auth
        assert _call(f"{base}/api/graph", auth=auth)[0] == 401, auth


def test_api_me_returns_admin_or_learner_role(server):
    # The shape from piece 2 is kept: {"name": <learner or null>, "admin": bool}.
    store = MemoryStore()
    base = server(_settings(), store=store)
    _, token = store.create_learner("alice")
    assert _json(_call(f"{base}/api/me", auth=ADMIN)) == (200, {"name": None, "admin": True})
    assert _json(_call(f"{base}/api/me", auth=("alice", token))) == (200, {"name": "alice", "admin": False})


def test_admin_can_add_learner_and_token_is_returned(server):
    # The route from piece 2 is kept: 201 {"name", "token"}.
    base = server(_settings(), store=MemoryStore())
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "new-learner"}))
    assert status == 201 and body["name"] == "new-learner" and isinstance(body["token"], str) and body["token"]
    assert {"name": "new-learner", "disabled": False, "role": "learner"} in _json(_call(f"{base}/api/admin/learners", auth=ADMIN))[1]
