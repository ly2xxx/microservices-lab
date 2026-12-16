"""AWS assist front-end piece 1: HTTPS or nothing (docs/aws-assist-frontend.md#piece-1)."""
from __future__ import annotations

import base64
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
    """Create an account with the machine credential (Basic admin:tok), then log in as it: the machine credential
    itself never starts a page session (piece 2)."""
    basic = "Basic " + base64.b64encode(b"admin:tok").decode()
    status, _, text = _request(f"{base}/api/admin/learners", "POST", {"name": "alice"}, {"Authorization": basic})
    assert status == 201, text
    token = json.loads(text)["token"]
    status, headers, _ = _request(f"{base}/api/login", "POST", {"name": "alice", "password": token})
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


# ---------------------------------------------------------------- phase 2: HTTPS or port-forward (fake kubectl)

from test_aws_assist_ui_deploy import IMAGE, _calls, _fake_kubectl, _run_script  # noqa: E402

CERT_ARN = "arn:aws:acm:eu-west-1:123456789012:certificate/abc-123"
HOST = "a1b2.elb.amazonaws.com"
PORT_FORWARD = "AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80"
DELETE_PUBLIC = ["delete", "service", "aws-assist-ui-public", "-n", "aws-assist", "--ignore-not-found"]


def _deploy(tmp_path, **env):
    tmp_path.mkdir(parents=True, exist_ok=True)
    bin_dir, record, _ = _fake_kubectl(tmp_path, HOST)
    env = {"AWS_ASSIST_UI_IMAGE": IMAGE, **{k: v for k, v in env.items() if v is not None}}
    proc = _run_script("aws-assist-ui/deploy/up.sh", env, bin_dir, record, HOST)
    return proc, _calls(record)


def _public_applies(calls):
    return [c for c in calls if c["args"] == ["apply", "-f", "-"] and "aws-assist-ui-public" in c["stdin"]]


def _manifest(calls):
    [deployment] = [c["stdin"] for c in calls if "ASSIST_UI_SECURE_COOKIE" in c["stdin"]]
    return deployment


def test_up_with_valid_cert_applies_public_https_and_prints_url(tmp_path):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok", AWS_ASSIST_UI_CERT_ARN=CERT_ARN)
    assert proc.returncode == 0, proc.stderr
    [public] = _public_applies(calls)
    assert CERT_ARN in public["stdin"] and "port: 443" in public["stdin"] and "__CERT_ARN__" not in public["stdin"]
    assert f"AWS assist UI: https://{HOST}/" in proc.stdout
    assert DELETE_PUBLIC not in [c["args"] for c in calls]


def test_up_without_cert_deletes_public_prints_fallback_and_warns(tmp_path):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok")
    assert proc.returncode == 0, proc.stderr
    assert not _public_applies(calls)
    assert DELETE_PUBLIC in [c["args"] for c in calls]
    assert "::warning title=AWS assist UI is not public::" in proc.stdout
    assert "no public URL without HTTPS" in proc.stdout and PORT_FORWARD in proc.stdout
    assert "plain http" not in proc.stdout.lower()


def test_up_rejects_invalid_cert_without_echoing(tmp_path):
    secret = "sentinel-invalid-arn-12345"
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok", AWS_ASSIST_UI_CERT_ARN=secret)
    assert proc.returncode == 2
    assert calls == []  # rejected before any kubectl call
    assert secret not in proc.stdout + proc.stderr


@pytest.mark.parametrize("cert", [CERT_ARN, ""])
def test_up_production_never_applies_public(tmp_path, cert):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="production", AWS_ASSIST_UI_TOKEN="tok", AWS_ASSIST_UI_CERT_ARN=cert)
    assert proc.returncode == 0, proc.stderr
    assert not _public_applies(calls)
    assert DELETE_PUBLIC in [c["args"] for c in calls]
    assert PORT_FORWARD in proc.stdout and "::warning" not in proc.stdout


def test_up_no_token_never_applies_public(tmp_path):
    proc, calls = _deploy(tmp_path, DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="", AWS_ASSIST_UI_CERT_ARN=CERT_ARN)
    assert proc.returncode == 0, proc.stderr
    assert not _public_applies(calls)
    assert DELETE_PUBLIC in [c["args"] for c in calls]
    assert PORT_FORWARD in proc.stdout


def test_public_manifest_has_https_tls_annotations():
    text = (ROOT / "aws-assist-ui" / "deploy" / "public.yaml").read_text(encoding="utf-8")
    for part in ("name: aws-assist-ui-public", "name: https", "port: 443", "targetPort: 8080",
                 "    service.beta.kubernetes.io/aws-load-balancer-ssl-cert: __CERT_ARN__\n",
                 '    service.beta.kubernetes.io/aws-load-balancer-ssl-ports: "443"\n',
                 "    service.beta.kubernetes.io/aws-load-balancer-ssl-negotiation-policy: ELBSecurityPolicy-TLS13-1-2-2021-06\n"):
        assert part in text, part
    assert "port: 80\n" not in text


def test_up_renders_secure_cookie_1_with_cert_and_0_without(tmp_path):
    _, with_cert = _deploy(tmp_path / "a", DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok", AWS_ASSIST_UI_CERT_ARN=CERT_ARN)
    _, without = _deploy(tmp_path / "b", DEPLOY_PROFILE="dev", AWS_ASSIST_UI_TOKEN="tok")
    for calls, value in ((with_cert, "1"), (without, "0")):
        manifest = _manifest(calls)
        assert f'name: ASSIST_UI_SECURE_COOKIE\n              value: "{value}"' in manifest
        assert "__SECURE_COOKIE__" not in manifest
