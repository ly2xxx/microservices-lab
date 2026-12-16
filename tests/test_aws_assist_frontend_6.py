"""AWS assist front-end piece 6: who is logged in (docs/aws-assist-frontend.md#piece-6)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "aws-assist-ui" / "index.html"
SESSION_ENDED = "Your session ended. Log in again."


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def _script() -> str:
    return re.search(r"<script>(.*?)</script>", _page(), re.S).group(1)


def _block(script: str, start: str, end: str = "\n    }\n") -> str:
    """From `start` to the end of that function inside the page's guarded block (tsc indents it 4 spaces)."""
    body = script[script.index(start):]
    return body[:body.index(end) + len(end)]


def _top_level(script: str, start: str) -> str:
    """A top-level function of the built page, from `start` to its closing brace."""
    body = script[script.index(start):]
    return body[:body.index("\n}\n") + 3]


# ---------------------------------------------------------------- phase 2: the identity and the session

def test_index_has_one_identity_and_no_session_bar():
    page = _page()
    for part in ('id="identity"', 'id="identity-name"', 'id="identity-role"', 'id="view-as-stop"', 'id="logout"'):
        assert part in page, part
    assert 'id="session-bar"' not in page and 'id="whoami"' not in page
    assert page.count("<header") == 1
    header = page[page.index("<header>"):page.index("</header>")]
    assert header.index("<h1>AWS Assist</h1>") < header.index('id="identity"') < header.index('id="logout"') \
        < header.index('id="history-toggle"')
    assert '<span id="identity" hidden>' in header and '<button id="logout" type="button" hidden>Log out</button>' in header
    assert '<button id="view-as-stop" type="button" hidden>Stop viewing</button>' in header


def test_login_card_heading_and_token_label():
    page = _page()
    assert "<h2>Log in to AWS Assist</h2>" in page
    assert '<label for="login-password">Token</label>' in page
    assert ">Password<" not in page
    assert page.index('<form id="login" hidden>') < page.index("<h2>Log in to AWS Assist</h2>") < page.index("<header>")
    assert 'type="password"' in re.search(r'<input[^>]*id="login-password"[^>]*>', page).group(0)


def test_login_only_css_rule():
    page = _page()
    assert "body.login-only > :not(#login) { display: none !important; }" in page
    assert "#session-bar" not in page


def test_render_identity_wiring():
    script = _script()
    render = _block(script, "function renderIdentity()")
    for part in ("const chip = identityChip(currentMe, selectedLearnerName(document));",
                 '$("identity").hidden = chip === null;', '$("identity-name").textContent = chip ? chip.name : "";',
                 '$("identity-role").textContent = chip ? chip.role : "";',
                 '$("view-as-stop").hidden = !(chip && chip.readOnly);', '$("logout").hidden = chip === null;'):
        assert part in render, part
    assert "renderIdentity();" in _block(script, "async function loadMe()")
    learners = _block(script, "async function loadLearners()")
    assert learners.index("populateViewAs(document, learners);") < learners.index("renderIdentity();")
    change = script[script.index('$("view-as").addEventListener("change"'):]
    change = change[:change.index("\n    });\n")]
    assert change.index("applyViewAs(document,") < change.index("renderIdentity();")
    stop = script[script.index('$("view-as-stop").addEventListener("click"'):]
    stop = stop[:stop.index("\n    });\n")]
    assert '$("view-as").value = "";' in stop
    assert '$("view-as").dispatchEvent(new Event("change"));' in stop


def test_show_login_ends_with_clear_views():
    script = _script()
    show = _block(script, "function showLogin(")
    assert 'function showLogin(message = "")' in show
    assert 'if (message !== "")' in show and '$("login-error").textContent = message;' in show
    assert show.rstrip().removesuffix("}").rstrip().endswith("clearViews();")
    assert "session-bar" not in show and "whoami" not in show
    clear = _block(script, "function clearViews()")
    for part in ("currentMe = null;", "openConversationId = null;", '$("identity").hidden = true;',
                 '$("logout").hidden = true;', '$("chat").hidden = true;', '$("messages").replaceChildren();',
                 '$("conversation-list").replaceChildren();', '$("progress-rows").replaceChildren();',
                 '$("learner-list").replaceChildren();', '$("view-as").value = "";', "closeAdminDrawer();",
                 "closeHistoryDrawer();"):
        assert part in clear, part
    # a 401 in api() and in the graph load says why, once someone was logged in
    assert _block(script, "async function api(").count("showLogin(loginMessage(currentMe, response.status));") == 1
    assert _block(script, "async function load(refresh)").count(
        "showLogin(loginMessage(currentMe, response.status));") == 1


def test_logout_failure_writes_identity_role():
    script = _script()
    logout = script[script.index('const logoutButton = document.getElementById("logout");'):]
    failure = logout[logout.index("catch (failure)"):logout.index("showLogin();")]
    assert '$("identity-role").textContent = "Log out failed: " + failure.message' in failure
    assert "whoami" not in script


def _probe_api_401(current_me: str) -> list:
    script = _script()
    api = _block(script, "    async function api(path, options = {}) {")
    session_ended = next(line for line in script.splitlines() if line.startswith("const SESSION_ENDED = "))
    assert session_ended == f'const SESSION_ENDED = "{SESSION_ENDED}";'
    source = (_top_level(script, "function loginView(") + _top_level(script, "function whoLabel(") + session_ended
              + "\n" + _top_level(script, "function loginMessage(") + f"""
const document = {{getElementById: () => null, body: {{classList: {{add() {{}}}}}}}};
let currentMe = {current_me}; const calls = [];
function showLogin(message) {{ calls.push(message); }}
globalThis.fetch = async () => ({{status: 401, ok: false, statusText: "Unauthorized", headers: {{get: () => null}},
  text: async () => ""}});
""" + api + """
(async () => {
  try { await api("/api/me"); } catch (error) { /* the 401 rejects too */ }
  console.log(JSON.stringify(calls));
})();
""")
    result = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=True)
    return json.loads(result.stdout)


def test_api_401_shows_session_ended_only_with_an_identity():
    assert _probe_api_401("null") == [""]
    assert _probe_api_401('{name: "alice", admin: false}') == [SESSION_ENDED]


# ---------------------------------------------------------------- phase 3: roles in the admin drawer

def test_learner_role_select():
    page = _page()
    select = page[page.index('<select id="learner-role" aria-label="Role">'):]
    select = select[:select.index("</select>")]
    assert '<option value="learner" selected>Learner</option>' in select
    assert '<option value="admin">Admin</option>' in select
    form = page[page.index('<form id="add-learner-form">'):page.index("</form>", page.index('<form id="add-learner-form">'))]
    assert form.index('id="learner-name"') < form.index('id="learner-role"') < form.index('id="add-learner"')


def test_add_learner_posts_role_and_resets():
    script = _script()
    add = _block(script, "async function addLearner(name, role)")
    assert 'api("/api/admin/learners", { body: { name, role } })' in add
    assert add.index("loadLearners();") < add.index('$("learner-role").value = "learner";') < add.index("catch (error)")
    assert 'addLearner(name, $("learner-role").value);' in script


def test_learner_row_role_and_own_row():
    row = _block(_script(), "function learnerRow(learner)")
    assert 'element("span", roleLabel(learner.role), "role")' in row
    own = row.index("if (isOwnRow(currentMe, learner))")
    assert row.index('element("span", roleLabel(learner.role), "role")') < own
    assert row.index("return item;", own) < row.index('element("button", "Disable")')
    assert row.index("return item;", own) < row.index("newTokenButtonLabel(learner)")


def test_token_reset_keeps_role():
    row = _block(_script(), "function learnerRow(learner)")
    assert "learnerRow({ ...learner, ...applied.learner })" in row
    assert "learnerRow(applied.learner)" not in row
