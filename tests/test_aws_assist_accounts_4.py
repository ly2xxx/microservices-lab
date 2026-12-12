"""AWS assist accounts, piece 4 (docs/aws-assist-accounts.md): the page's login form and logout button."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "aws-assist-ui" / "index.html"
README = ROOT / "aws-assist-ui" / "README.md"


def _node(expression: str) -> object:
    html = INDEX.read_text(encoding="utf-8")
    source = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", html, re.S))
    source += "\nconsole.log(JSON.stringify(" + expression + "));\n"
    result = subprocess.run(["node", "-e", source], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


# Phase 1: the form and the pure functions.

def test_login_view_returns_login_only_for_401():
    assert _node("loginView(null, 401)") == "login"
    assert _node('loginView({name: "alice", admin: false}, 401)') == "login"
    assert _node("loginView(null, 200)") == "app"
    assert _node("loginView(null, undefined)") == "app"


def test_who_label_admin_learner_missing():
    assert _node('whoLabel({name: "any", admin: true})') == "admin"
    assert _node('whoLabel({name: "alice", admin: false})') == "alice"
    assert _node("whoLabel(null)") == ""
    assert _node("whoLabel({})") == ""
    assert _node('whoLabel({name: "", admin: false})') == ""


def test_index_html_has_login_form_and_session_controls():
    html = INDEX.read_text(encoding="utf-8")
    assert '<form id="login" hidden>' in html
    for part in ('id="login-name"', 'id="login-password"', 'id="login-submit"', 'id="login-error"', 'id="whoami"',
                 'id="logout"'):
        assert part in html, part
    assert 'type="password"' in re.search(r'<input[^>]*id="login-password"[^>]*>', html).group(0)


def test_index_html_login_state_css_hides_app_shell():
    html = INDEX.read_text(encoding="utf-8")
    assert "body.login-only > :not(#login):not(#session-bar) { display: none !important; }" in html
    body = html[html.index("<body>") + len("<body>"):]
    assert body.lstrip().startswith('<form id="login" hidden>')
    assert '</form>\n<header id="session-bar" hidden>' in body
