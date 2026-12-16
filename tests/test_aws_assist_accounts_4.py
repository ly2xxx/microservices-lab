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
    for part in ('id="login-name"', 'id="login-password"', 'id="login-submit"', 'id="login-error"', 'id="identity"',
                 'id="identity-name"', 'id="identity-role"', 'id="view-as-stop"', 'id="logout"'):
        assert part in html, part
    assert 'type="password"' in re.search(r'<input[^>]*id="login-password"[^>]*>', html).group(0)


def test_index_html_login_state_css_hides_app_shell():
    html = INDEX.read_text(encoding="utf-8")
    assert "body.login-only > :not(#login) { display: none !important; }" in html
    body = html[html.index("<body>") + len("<body>"):]
    assert body.lstrip().startswith('<form id="login" hidden>')
    assert '</form>\n<header>' in body


# Phase 2: the wiring and the README.

def test_api_sets_requested_with_header():
    html = INDEX.read_text(encoding="utf-8")
    assert "new Headers((options && options.headers) || {})" in html
    assert 'headers.set("X-Requested-With", "aws-assist-ui");' in html


def test_api_401_shows_login_and_hides_views():
    html = INDEX.read_text(encoding="utf-8")
    assert 'loginView(null, response.status) === "login"' in html
    assert "showLogin();" in html
    assert 'document.body.classList.add("login-only");' in html
    start = html.index("function showLogin(")
    block = html[start:html.index("\n    }\n", start) + 6]  # showLogin, to its closing brace in the page's block
    for view in ("learners", "progress", "conversations", "tutor-main"):
        assert f'"{view}"' in block, view
    assert 'if (message !== "")' in block  # a failed login's own error stays
    assert block.rstrip().removesuffix("}").rstrip().endswith("clearViews();")


def test_login_submit_posts_login_and_reloads_state():
    html = INDEX.read_text(encoding="utf-8")
    for part in ('api("/api/login", {', 'method: "POST"', "body: JSON.stringify({",
                 'name: document.getElementById("login-name").value',
                 'password: document.getElementById("login-password").value', "await loadMe();",
                 "window.location.reload();"):
        assert part in html, part


def test_load_me_calls_render_identity():
    html = INDEX.read_text(encoding="utf-8")
    load_me = html[html.index("async function loadMe()"):]
    load_me = load_me[:load_me.index("\n    }\n")]
    assert "renderIdentity();" in load_me
    assert "whoami" not in load_me and "session-bar" not in load_me


def test_logout_posts_and_returns_to_login():
    html = INDEX.read_text(encoding="utf-8")
    assert 'api("/api/logout", { method: "POST" })' in html
    assert "showLogin();" in html


def test_readme_documents_login_logout_basic_auth_and_plain_http_caveat():
    text = README.read_text(encoding="utf-8")
    for part in ("## Login and logout", "POST /api/login", "POST /api/logout", "Basic auth still works for scripts"):
        assert part in text, part
    # The plain-HTTP caveat gave way to HTTPS (docs/aws-assist-frontend.md#piece-1).
    for part in ("HTTPS", "ACM certificate", "CNAME", "port-forward"):
        assert part in text, part


# Review follow-up.

def test_page_script_starts_with_use_strict():
    html = INDEX.read_text(encoding="utf-8")
    script = re.search(r"<script[^>]*>(.*?)</script>", html, re.S).group(1)
    assert script.lstrip().startswith('"use strict";')
    assert script.count('"use strict";') == 1


def test_logout_failure_keeps_the_page_and_says_so():
    html = INDEX.read_text(encoding="utf-8")
    block = html[html.index('const logoutButton = document.getElementById("logout");'):]
    block = block[:block.index("showLogin();")]
    assert '"Log out failed: " + failure.message' in block and "return;" in block
