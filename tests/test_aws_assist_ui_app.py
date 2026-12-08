"""AWS assist UI's server and page (aws-assist-ui epic, piece 2). Offline: the server runs on 127.0.0.1."""
import base64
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
_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app  # dataclasses look the module up while the class is made
_SPEC.loader.exec_module(app)


def _get(url, method="GET", auth=None):
    """(status, headers, body) for any status."""
    request = urllib.request.Request(url, method=method)
    if auth is not None:
        request.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


@pytest.fixture
def server():
    started = []

    def start(settings, page="<html>PAGE-BODY</html>", collect=None):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(settings, page, collect))
        httpd.access_log = []
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}", httpd

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _settings(token=""):
    return app.Settings(8080, token, ["eu-west-1"])


GRAPH = {"generated": "2026-01-01T00:00:00Z", "regions": ["eu-west-1"], "graphs": []}


class _Counter:
    def __init__(self, delay=0.0):
        import time
        self.calls = self.active = self.max_active = 0
        self.lock, self.delay, self.sleep = threading.Lock(), delay, time.sleep

    def __call__(self):
        with self.lock:
            self.calls += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            number = self.calls
        self.sleep(self.delay)
        with self.lock:
            self.active -= 1
        return {"generated": f"run-{number}", "regions": ["eu-west-1"], "graphs": []}


# ---------------------------------------------------------------- settings

def test_load_settings_defaults_and_overrides():
    settings = app.load_settings({})
    assert (settings.port, settings.token, settings.regions) == (8080, "", ["eu-west-1"])
    settings = app.load_settings({"PORT": "9090", "ASSIST_UI_TOKEN": "tok", "REGIONS": "eu-west-1,us-east-1"})
    assert (settings.port, settings.token, settings.regions) == (9090, "tok", ["eu-west-1", "us-east-1"])


def test_load_settings_rejects_bad_regions_and_ports():
    for bad in ({"REGIONS": "eu-west-1,not-a-region"}, {"PORT": "70000"}, {"PORT": "abc"}):
        with pytest.raises(ValueError):
            app.load_settings(bad)


# ---------------------------------------------------------------- routes, login, headers, log

def test_root_serves_page_and_security_headers_without_token(server):
    url, _ = server(_settings())
    status, headers, body = _get(url + "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html") and b"PAGE-BODY" in body
    assert headers["Cache-Control"] == "no-store" and headers["X-Content-Type-Options"] == "nosniff"


def test_api_graph_is_open_without_token_when_collect_provided(server):
    url, _ = server(_settings(), collect=lambda: GRAPH)
    status, _, body = _get(url + "/api/graph")
    assert status == 200 and json.loads(body) == GRAPH


def test_healthz_is_open_when_token_set(server):
    url, _ = server(_settings("tok"))
    status, _, body = _get(url + "/healthz")
    assert status == 200 and json.loads(body) == {"status": "ok"}


def test_root_and_api_graph_require_basic_auth_when_token_set(server):
    url, _ = server(_settings("tok"), collect=lambda: GRAPH)
    for path in ("/", "/api/graph"):
        status, headers, body = _get(url + path)
        assert status == 401 and headers["WWW-Authenticate"] and b"tok" not in body
    assert _get(url + "/", auth="alice:wrong")[0] == 401


def test_correct_basic_auth_any_username_is_accepted(server):
    url, _ = server(_settings("tok"), collect=lambda: GRAPH)
    status, _, body = _get(url + "/", auth="alice:tok")
    assert status == 200 and b"PAGE-BODY" in body
    status, _, body = _get(url + "/api/graph", auth="bob:tok")
    assert status == 200 and json.loads(body) == GRAPH


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "TRACE"])
def test_non_get_returns_405(server, method):
    url, _ = server(_settings())
    assert _get(url + "/", method=method)[0] == 405


def test_unknown_path_returns_404_json(server):
    url, _ = server(_settings())
    status, _, body = _get(url + "/missing")
    assert status == 404 and json.loads(body) == {"error": "not found"}


def test_security_headers_on_error_responses(server):
    url, _ = server(_settings())
    for answer in (_get(url + "/missing"), _get(url + "/", method="POST")):
        assert answer[1]["Cache-Control"] == "no-store" and answer[1]["X-Content-Type-Options"] == "nosniff"


def test_access_log_omits_query_and_shows_method_path_status(server):
    url, httpd = server(_settings())
    _get(url + "/?x=tok&y=1")
    assert httpd.access_log[-1] == "GET / 200"
    assert not [line for line in httpd.access_log if "tok" in line or "?" in line]


def test_token_never_appears_in_bodies_or_logs(server):
    url, httpd = server(_settings("s3cr3t"), collect=lambda: GRAPH)
    bodies = [_get(url + "/")[2], _get(url + "/api/graph")[2], _get(url + "/", auth="me:s3cr3t")[2]]
    assert all(b"s3cr3t" not in body for body in bodies)
    assert not [line for line in httpd.access_log if "s3cr3t" in line]


# ---------------------------------------------------------------- the graph and its cache

def test_api_graph_returns_503_when_collect_none(server):
    url, _ = server(_settings())
    status, _, body = _get(url + "/api/graph")
    assert status == 503 and json.loads(body) == {"error": "collection unavailable"}


def test_api_graph_returns_collect_object_and_caches(server):
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    first, second = json.loads(_get(url + "/api/graph")[2]), json.loads(_get(url + "/api/graph")[2])
    assert first == second and first["generated"] == "run-1" and counter.calls == 1


def test_api_graph_refresh_forces_collection(server):
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    _get(url + "/api/graph")
    assert json.loads(_get(url + "/api/graph?refresh=1")[2])["generated"] == "run-2" and counter.calls == 2


def test_cache_expires_after_sixty_seconds(server, monkeypatch):
    now = {"t": 100.0}

    class FakeTime:
        @staticmethod
        def monotonic():
            return now["t"]

    monkeypatch.setattr(app, "time", FakeTime)
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    _get(url + "/api/graph")
    now["t"] = 159.9
    _get(url + "/api/graph")
    assert counter.calls == 1
    now["t"] = 160.1
    _get(url + "/api/graph")
    assert counter.calls == 2 and app.CACHE_SECONDS == 60.0


def test_api_graph_does_not_collect_concurrently(server):
    counter = _Counter(delay=0.15)
    url, _ = server(_settings(), collect=counter)
    barrier, statuses = threading.Barrier(2), []

    def hit():
        barrier.wait()
        statuses.append(_get(url + "/api/graph?refresh=1")[0])

    threads = [threading.Thread(target=hit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert statuses == [200, 200] and counter.max_active == 1


def test_api_graph_collect_failure_is_502(server):
    def broken():
        raise RuntimeError("boom")
    url, _ = server(_settings(), collect=broken)
    status, _, body = _get(url + "/api/graph")
    assert status == 502 and json.loads(body) == {"error": "collection failed"}
