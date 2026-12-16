"""AWS assist workspace, piece 4 (docs/aws-assist-workspace.md): the admin's drawer and a learner list that says
when it fails."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "index.html"


def _html() -> str:
    return PAGE.read_text(encoding="utf-8")


def _script() -> str:
    html = _html()
    start = html.index("<script>") + len("<script>")
    return html[start:html.index("</script>", start)]


def _web_source() -> str:
    """The page's TypeScript sources joined in the build's order (the built page is tsc's re-print of them)."""
    src = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"
    return "\n".join((src / f"{name}.ts").read_text(encoding="utf-8")
                     for name in ("errors", "layout", "tutor", "accounts", "drawers", "main"))


def _function_source(name: str) -> str:
    script = _script()
    match = re.search(rf"(?:async\s+)?function\s+{name}\s*\(", script)
    assert match, name
    start = script.index("{", match.end())
    depth = 0
    for i in range(start, len(script)):
        depth += {"{": 1, "}": -1}.get(script[i], 0)
        if depth == 0:
            return script[match.start():i + 1]
    raise AssertionError(f"unbalanced {name}")


def _run_js(source: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    return subprocess.run([node, "-e", source], capture_output=True, text=True, check=True).stdout.strip()


def test_admin_drawer_markup_and_order():
    html = _html()
    admin_start = html.index('<aside id="admin-drawer" hidden>')
    history_start = html.index('<aside id="history-drawer" hidden>')
    assert admin_start < history_start
    admin_block = html[admin_start:history_start]
    assert admin_block.count("<aside") == 1 and admin_block.rstrip().endswith("</aside>")
    history_block = html[history_start:html.index("</aside>", history_start) + len("</aside>")]
    for el_id in ("learners", "add-learner-form", "learner-token", "learner-list", "view-as", "view-as-banner"):
        assert f'id="{el_id}"' in admin_block and f'id="{el_id}"' not in history_block, el_id
    for el_id in ("progress", "conversations"):
        assert f'id="{el_id}"' in history_block, el_id
    first_control = re.search(r"<(?:button|input|select|textarea|a)\b[^>]*>", admin_block)
    assert first_control and 'id="admin-close"' in first_control.group(0)


def test_admin_drawer_fixed_right_overlay_style():
    m = re.search(r"#admin-drawer[^{]*\{(?P<body>[^}]*)\}", _html(), re.S)
    assert m and "position: fixed" in m.group("body")
    assert re.search(r"right:\s*0(?:px)?\b", m.group("body"))
    assert re.search(r"width:\s*min\(340px,\s*100vw\)", m.group("body"))


def test_header_has_admin_toggle_after_history_toggle():
    html = _html()
    assert ('<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>'
            'Learners</button>') in html
    assert re.search(r'<button[^>]*id="history-toggle"[^>]*>.*?</button>\s*<button id="admin-toggle"', html, re.S)


def test_set_drawer_open_updates_hidden_and_aria_expanded():
    fn = _function_source("setDrawerOpen")
    assert "drawer.hidden = !open" in fn and 'setAttribute("aria-expanded"' in fn and '"true" : "false"' in fn


def test_drawer_wiring_in_source():
    script = _web_source()
    assert "closeHistoryDrawer()" in _function_source("openAdminDrawer")
    assert "closeAdminDrawer()" in _function_source("openHistoryDrawer")
    assert 'getElementById("admin-toggle").addEventListener("click"' in script
    assert "if (adminDrawer.hidden) openAdminDrawer(); else closeAdminDrawer();" in script
    assert "if (historyDrawer.hidden) openHistoryDrawer(); else closeHistoryDrawer();" in script
    assert 'getElementById("admin-close").addEventListener("click", closeAdminDrawer)' in script
    m = re.search(r'event\.key === "Escape"\)\s*\{(?P<body>.*?)\}', script, re.S)
    assert m and "closeAdminDrawer()" in m.group("body") and "closeHistoryDrawer()" in m.group("body")


def test_load_me_reveals_admin_toggle_only_for_admin():
    assert re.search(r'getElementById\("admin-toggle"\)\.hidden\s*=\s*!\s*\w+\.admin', _function_source("loadMe"))


def test_apply_view_as_closes_admin_drawer():
    assert "closeAdminDrawer()" in _function_source("applyViewAs")


def test_learner_list_error_pure_function():
    fn = _function_source("learnerListError")
    prelude = 'function errorText(error) { return error && error.message ? error.message : String(error); }\n'
    assert _run_js(prelude + fn + '\nconsole.log(learnerListError(new Error("boom")));') == "Could not load learners: boom"
    assert "+ errorText(error)" in fn


def test_learner_list_failure_renders_one_error_and_retry():
    fn = _function_source("renderLearnerListError")
    for part in ('item.className = "error"', "item.textContent = errorText(error)", 'retry.id = "learners-retry"',
                 'retry.type = "button"', 'retry.textContent = "Retry"', 'retry.addEventListener("click"',
                 "loadLearners();"):
        assert part in fn, part
    loader = _function_source("loadLearners")
    assert "renderLearnerListError(error)" in loader and "replaceChildren" in loader
