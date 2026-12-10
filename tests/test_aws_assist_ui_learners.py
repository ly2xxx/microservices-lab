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

ADMIN = ("any", "admin-token")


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


def _settings(token="admin-token"):
    return app.Settings(port=0, token=token, regions=["eu-west-1"])


def _create(base, name="alice"):
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": name}))
    assert status == 201, body
    return body["token"]


def test_me_anonymous_and_admin_and_learner(server):
    base = server(_settings(), store=MemoryStore())
    assert _json(_call(f"{base}/api/me")) == (200, {"name": None, "admin": False})
    assert _json(_call(f"{base}/api/me", auth=ADMIN)) == (200, {"name": None, "admin": True})
    token = _create(base)
    assert _json(_call(f"{base}/api/me", auth=("alice", token))) == (200, {"name": "alice", "admin": False})
    assert _call(f"{base}/api/me", auth=("alice", "wrong"))[0] == 401


def test_admin_create_list_disable_flow(server):
    base = server(_settings(), store=MemoryStore())
    status, body = _json(_call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "alice"}))
    assert status == 201 and body["name"] == "alice" and isinstance(body["token"], str) and set(body) == {"name", "token"}
    token = body["token"]
    assert _json(_call(f"{base}/api/admin/learners", auth=ADMIN)) == (200, [{"name": "alice", "disabled": False}])
    assert _json(_call(f"{base}/api/admin/learners/alice/disable", "POST", ADMIN)) == (200, {})
    assert _json(_call(f"{base}/api/admin/learners", auth=ADMIN)) == (200, [{"name": "alice", "disabled": True}])
    assert _call(f"{base}/api/me", auth=("alice", token))[0] == 401
    assert _call(f"{base}/api/admin/learners/nobody/disable", "POST", ADMIN)[0] == 404
    assert _call(f"{base}/api/admin/learners/Bad%20Name/disable", "POST", ADMIN)[0] == 400


def test_admin_route_rejects_learner_with_403_and_no_auth_with_401(server):
    base = server(_settings(), store=MemoryStore())
    token = _create(base)
    assert _call(f"{base}/api/admin/learners", auth=("alice", token))[0] == 403
    assert _call(f"{base}/api/admin/learners", "POST", ("alice", token), {"name": "bob"})[0] == 403
    assert _call(f"{base}/api/admin/learners")[0] == 401
    assert _call(f"{base}/api/admin/learners", auth=("alice", "wrong"))[0] == 401
    assert _call(f"{base}/api/admin/learners/alice/disable", "POST", ("alice", token))[0] == 403


def test_no_admin_without_a_token_setting(server):
    base = server(_settings(token=""), store=MemoryStore())
    assert _call(f"{base}/api/me", auth=("any", ""))[0] == 401  # an empty password is never the admin
    assert _call(f"{base}/api/admin/learners", "POST", ("any", ""), {"name": "alice"})[0] == 401


def test_create_duplicate_and_invalid_name(server):
    base = server(_settings(), store=MemoryStore())
    _create(base)
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": "alice"})[0] == 409
    for bad in ("Alice", "a", 7, None):
        assert _call(f"{base}/api/admin/learners", "POST", ADMIN, {"name": bad})[0] == 400, bad


def test_create_body_limits_and_invalid_json(server):
    base = server(_settings(), store=MemoryStore())
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"x" * 65537)[0] == 413
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"{")[0] == 400
    assert _call(f"{base}/api/admin/learners", "POST", ADMIN, raw=b"[1, 2]")[0] == 400


def test_token_is_stored_as_sha256_hex(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    token = _create(base)
    learner = store.learner_by_name("alice")
    stored = store._token_hashes[learner.id]
    assert len(stored) == 64 and stored == hashlib.sha256(token.encode()).hexdigest()
    assert store.verify_token("alice", token) == learner and store.verify_token("alice", "wrong") is None


def test_empty_database_url_history_routes_503_and_diagram_works(server):
    settings = app.load_settings({"ASSIST_UI_TOKEN": "", "DATABASE_URL": ""})
    assert settings.database_url == ""
    base = server(settings, store=None, collect=lambda: {"generated": "x", "regions": [], "graphs": []})
    unavailable = (503, {"error": "history store unavailable"})
    assert _json(_call(f"{base}/api/me")) == unavailable
    assert _json(_call(f"{base}/api/admin/learners")) == unavailable
    assert _json(_call(f"{base}/api/admin/learners", "POST", body={"name": "alice"})) == unavailable
    assert _call(f"{base}/") == (200, "<html>PAGE</html>")
    assert _json(_call(f"{base}/api/graph")) == (200, {"generated": "x", "regions": [], "graphs": []})


def test_load_settings_reads_database_url():
    assert app.load_settings({"DATABASE_URL": "postgresql://u:p@h:5432/d"}).database_url == "postgresql://u:p@h:5432/d"
    assert app.load_settings({}).database_url == ""


def test_other_post_paths_stay_405(server):
    base = server(_settings(), store=MemoryStore())
    for path in ("/", "/api/graph", "/api/me", "/api/admin/learners/alice"):
        assert _call(f"{base}{path}", "POST", ADMIN, {})[0] == 405, path


def test_token_never_logged(server):
    store = MemoryStore()
    base = server(_settings(), store=store)
    token = _create(base)
    _call(f"{base}/api/me", auth=("alice", token))
    # the access log carries method, path and status only
    import gc
    logs = [s.access_log for s in gc.get_objects() if isinstance(s, ThreadingHTTPServer) and hasattr(s, "access_log")]
    assert any(logs) and not [line for log in logs for line in log if token in line or "admin-token" in line]
