"""AWS assist front-end piece 1: HTTPS or nothing (docs/aws-assist-frontend.md#piece-1)."""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
sys.path.insert(0, str(ROOT / "tests"))
import app  # noqa: E402
from store import MemoryStore  # noqa: E402
from test_aws_assist_ui_learners import server  # noqa: E402,F401

SECURE_CASES = [("1", True), ("0", False), (None, False), ("true", False)]


def _request(url, method="GET", body=None, headers=None):
    """(status, headers, text); body is JSON-encoded."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read().decode()


def _settings(secure):
    env = {"ASSIST_UI_TOKEN": "tok"}
    if secure is not None:
        env["ASSIST_UI_SECURE_COOKIE"] = secure
    return app.load_settings(env)


def _login(base):
    status, headers, _ = _request(f"{base}/api/login", "POST", {"name": "admin", "password": "tok"})
    return status, headers.get("Set-Cookie") or ""


def _flags(cookie):
    return [part.strip() for part in cookie.split(";")[1:]]


# ---------------------------------------------------------------- phase 1: the Secure flag

def test_cookie_load_settings_reads_only_1():
    assert app.load_settings({"ASSIST_UI_SECURE_COOKIE": "1"}).secure_cookie is True
    for env in ({}, {"ASSIST_UI_SECURE_COOKIE": "0"}, {"ASSIST_UI_SECURE_COOKIE": "true"}):
        assert app.load_settings(env).secure_cookie is False, env


@pytest.mark.parametrize("value, secure", SECURE_CASES)
def test_cookie_login_secure_only_when_setting_is_1(server, value, secure):
    base = server(_settings(value), store=MemoryStore())
    status, cookie = _login(base)
    assert status == 200
    assert cookie.startswith("aws_assist_session=")
    flags = _flags(cookie)
    for flag in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=43200"):
        assert flag in flags, (flag, cookie)
    assert ("Secure" in flags) is secure, cookie


@pytest.mark.parametrize("value, secure", SECURE_CASES)
def test_cookie_logout_secure_only_when_setting_is_1(server, value, secure):
    base = server(_settings(value), store=MemoryStore())
    _, cookie = _login(base)
    session = cookie.split(";")[0]
    status, headers, _ = _request(f"{base}/api/logout", "POST", {}, {"Cookie": session, "X-Requested-With": "aws-assist-ui"})
    assert status == 200
    cleared = headers.get("Set-Cookie") or ""
    assert cleared.startswith("aws_assist_session=;")
    flags = _flags(cleared)
    for flag in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=0"):
        assert flag in flags, (flag, cleared)
    assert ("Secure" in flags) is secure, cleared
    # Without a session it still answers and clears the cookie the same way.
    status, headers, _ = _request(f"{base}/api/logout", "POST", {})
    assert status == 200 and ("Secure" in _flags(headers.get("Set-Cookie") or "")) is secure
