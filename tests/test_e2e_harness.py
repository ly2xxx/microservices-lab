"""Tests for the Playwright API harness in e2e/.

They drive the real Playwright runner against a loopback stub server, so the
harness is proven without AWS, without a browser binary, and without network.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
E2E_DIR = REPO_ROOT / "e2e"
SEEDED_ID = "5d9e690ad76fe06a3d7ae416"
UNKNOWN_ID = "000000000000000000000000"
PINNED = "1.49.0"


def node_binary():
    return shutil.which("node") or "node"


def npm_command(*args):
    return [shutil.which("npm") or "npm", *args]


@pytest.fixture(scope="module", autouse=True)
def e2e_dependencies():
    """Install e2e/ from its lockfile when @playwright/test is missing.

    The Playwright runner these tests drive lives in e2e/node_modules. Installing
    it here (once, only if absent) lets `python -m pytest tests` pass from a
    fresh checkout, as the SDLC pipeline's verification runs it.
    """
    if not (E2E_DIR / "node_modules" / "@playwright" / "test").exists():
        subprocess.run(
            npm_command("--prefix", "e2e", "ci", "--no-audit", "--no-fund"),
            cwd=REPO_ROOT,
            check=True,
            timeout=300,
        )


def run_playwright(env, extra_args=None):
    command = npm_command("--prefix", "e2e", "test")
    if extra_args:
        command += ["--"] + list(extra_args)
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )


class _StubHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        self.server.requests.append((self.command, self.path))
        query = urllib.parse.parse_qs(parsed.query)
        video_id = query.get("id", [""])[0]
        status, content_type, body = self.server.response_for(video_id)

        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class StubServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, *args, mode="ok", video_id=SEEDED_ID, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.video_id = video_id
        self.requests = []

    def _not_found(self):
        return (404, "text/plain; charset=utf-8", b"Not Found")

    def response_for(self, video_id):
        if self.mode == "ok":
            if video_id == self.video_id:
                return (200, "video/mp4", b"fake-video")
            return self._not_found()
        if self.mode == "range":
            if video_id == self.video_id:
                return (206, "video/mp4", b"fake-video")
            return self._not_found()
        if self.mode == "bad_status":
            if video_id == self.video_id:
                return (500, "video/mp4", b"fake-video")
            return self._not_found()
        if self.mode == "bad_content_type":
            if video_id == self.video_id:
                return (200, "text/plain", b"fake-video")
            return self._not_found()
        if self.mode == "empty_body":
            if video_id == self.video_id:
                return (200, "video/mp4", b"")
            return self._not_found()
        if self.mode == "unknown_200":
            if video_id == UNKNOWN_ID:
                return (200, "video/mp4", b"fake-video")
            return self._not_found()
        raise ValueError("unknown stub mode: " + self.mode)


@pytest.fixture
def stub_server():
    servers = []

    def start(mode="ok", video_id=SEEDED_ID):
        server = StubServer(("127.0.0.1", 0), _StubHandler, mode=mode, video_id=video_id)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        server.thread = thread
        servers.append(server)
        return server

    yield start

    for server in servers:
        server.shutdown()
        server.server_close()
        server.thread.join(timeout=5)


@pytest.fixture
def clean_reports():
    for directory in (E2E_DIR / "test-results", E2E_DIR / "playwright-report"):
        shutil.rmtree(directory, ignore_errors=True)
    yield
    for directory in (E2E_DIR / "test-results", E2E_DIR / "playwright-report"):
        shutil.rmtree(directory, ignore_errors=True)


def base_url(server):
    return "http://127.0.0.1:%d" % server.server_address[1]


def test_package_json_is_private_pinned_and_has_only_playwright_test():
    package = json.loads((E2E_DIR / "package.json").read_text(encoding="utf-8"))

    assert package["name"] == "microservices-lab-e2e"
    assert package["private"] is True
    assert package["scripts"] == {"test": "playwright test"}
    assert package["devDependencies"] == {"@playwright/test": PINNED}
    assert re.fullmatch(r"\d+\.\d+\.\d+", PINNED)


def test_package_lock_matches_pinned_playwright_test():
    lock = json.loads((E2E_DIR / "package-lock.json").read_text(encoding="utf-8"))

    assert lock["packages"]["node_modules/@playwright/test"]["version"] == PINNED
    assert lock["packages"][""]["devDependencies"]["@playwright/test"] == PINNED


def test_playwright_config_has_required_values():
    env = os.environ.copy()
    env["BASE_URL"] = "http://example.test"
    command = [
        node_binary(),
        "-e",
        "console.log(JSON.stringify(require('./e2e/playwright.config.js')))",
    ]
    result = subprocess.run(
        command, cwd=REPO_ROOT, capture_output=True, text=True, timeout=60, env=env
    )

    assert result.returncode == 0, result.stderr
    config = json.loads(result.stdout.strip())

    assert config["testDir"] == "./tests"
    assert config["timeout"] == 60000
    assert config["retries"] == 1
    assert config["outputDir"] == "test-results"
    assert config["reporter"] == [
        ["list"],
        ["html", {"open": "never", "outputFolder": "playwright-report"}],
    ]
    assert config["use"]["baseURL"] == "http://example.test"
    assert "projects" not in config


def test_spec_throws_at_load_time_when_base_url_is_unset(clean_reports):
    env = os.environ.copy()
    env.pop("BASE_URL", None)

    result = run_playwright(env, ["--grep", "streams the seeded video"])

    assert result.returncode != 0
    assert "BASE_URL" in (result.stdout + result.stderr)


@pytest.mark.parametrize("video_id_env", [None, ""])
def test_stub_returns_two_passed_and_records_seeded_and_unknown_requests(
    stub_server, clean_reports, video_id_env
):
    server = stub_server("ok")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)
    if video_id_env is None:
        env.pop("VIDEO_ID", None)
    else:
        env["VIDEO_ID"] = video_id_env

    result = run_playwright(env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 passed" in result.stdout
    assert "failed" not in result.stdout
    assert ("GET", "/video?id=" + SEEDED_ID) in server.requests
    assert ("GET", "/video?id=" + UNKNOWN_ID) in server.requests


def test_video_id_override_is_requested(stub_server, clean_reports):
    override = "aaaaaaaaaaaaaaaaaaaaaaaa"
    server = stub_server("ok", override)
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)
    env["VIDEO_ID"] = override

    result = run_playwright(env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 passed" in result.stdout
    assert ("GET", "/video?id=" + override) in server.requests


def test_seeded_video_accepts_206_response(stub_server, clean_reports):
    server = stub_server("range")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)

    result = run_playwright(env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 passed" in result.stdout


def test_seeded_video_rejects_bad_status(stub_server, clean_reports):
    server = stub_server("bad_status")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)

    result = run_playwright(env, ["--grep", "streams the seeded video"])

    assert result.returncode != 0
    assert "failed" in result.stdout


def test_seeded_video_rejects_non_video_content_type(stub_server, clean_reports):
    server = stub_server("bad_content_type")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)

    result = run_playwright(env, ["--grep", "streams the seeded video"])

    assert result.returncode != 0
    assert "failed" in result.stdout


def test_seeded_video_rejects_empty_body(stub_server, clean_reports):
    server = stub_server("empty_body")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)

    result = run_playwright(env, ["--grep", "streams the seeded video"])

    assert result.returncode != 0
    assert "failed" in result.stdout


def test_unknown_id_fails_when_stub_returns_200(stub_server, clean_reports):
    server = stub_server("unknown_200")
    env = os.environ.copy()
    env["BASE_URL"] = base_url(server)

    result = run_playwright(env, ["--grep", "404 for an unknown id"])

    assert result.returncode != 0
    assert "failed" in result.stdout
