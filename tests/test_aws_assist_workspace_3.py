"""AWS assist workspace, piece 3 (docs/aws-assist-workspace.md): the chat under the diagram, history in a drawer."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _html() -> str:
    return (ROOT / "aws-assist-ui" / "index.html").read_text(encoding="utf-8")


def _script() -> str:
    return re.search(r"<script>(.*?)</script>", _html(), re.S).group(1)


def _web_source() -> str:
    """The page's TypeScript sources joined in the build's order (the built page is tsc's re-print of them)."""
    src = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"
    return "\n".join((src / f"{name}.ts").read_text(encoding="utf-8")
                     for name in ("errors", "layout", "tutor", "accounts", "drawers", "main"))


def _js(expr: str):
    result = subprocess.run(["node", "-e", _script() + f";console.log(JSON.stringify(({expr})));"],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_chat_visible_truth_table():
    cases = {
        'chatVisible({name:"alice", admin:false}, "")': True,
        'chatVisible({name:"alice", admin:false}, "bob")': True,
        'chatVisible({name:"admin", admin:true}, "alice")': True,
        'chatVisible({name:"admin", admin:true}, "")': False,
        'chatVisible({name:"admin", admin:true}, null)': False,
        'chatVisible(null, "alice")': False,
        'chatVisible(void 0, "alice")': False,
        'chatVisible({name:"", admin:false}, "alice")': False,
    }
    assert _js("[" + ", ".join(cases) + "]") == list(cases.values())


def test_workspace_markup_has_no_tabs_and_places_chat():
    html = _html()
    for gone in ('id="tab-diagram"', 'id="tab-tutor"', 'id="tutor-view"', 'class="tabs"', 'id="tutor-side"'):
        assert gone not in html, gone
    assert "showView" not in _script()
    view, chat, tutor = html.index('id="diagram-view"'), html.index('id="chat"'), html.index('id="tutor-main"')
    assert view < chat < tutor
    chat_slice = html[chat:html.index("</section>\n", tutor)]
    assert 'id="tutor-main"' in chat_slice
    assert re.search(r'<button id="history-toggle"[^>]*aria-expanded="false"[^>]*hidden', html)
    assert re.search(r'<aside id="history-drawer" hidden>', html)
    drawer = html[html.index('id="history-drawer"'):html.index("</aside>", html.index('id="history-drawer"'))]
    for part in ('id="progress"', 'id="conversations"', 'id="history-close"'):
        assert part in drawer, part
    # The learners panel is the admin's own drawer now (docs/aws-assist-workspace.md, piece 4).
    admin = html[html.index('id="admin-drawer"'):html.index("</aside>", html.index('id="admin-drawer"'))]
    assert 'id="learners"' in admin and 'id="learners"' not in drawer


def test_history_drawer_is_fixed_right_overlay():
    rule = re.search(r"#history-drawer \{[^}]*\}", _html()).group(0)
    for part in ("position: fixed", "right: 0", "width: min(340px, 100vw)"):
        assert part in rule, part


def test_history_controls_wiring_in_source():
    script = _script()
    for part in ('historyToggle.addEventListener("click"', 'historyClose.addEventListener("click"',
                 'event.key === "Escape"', "aria-expanded"):
        assert part in script, part


def test_anchor_node_shows_the_docked_chat_without_switching_views():
    out = _js("""(() => {
      const chat = {hidden: true, scrolled: false, scrollIntoView() { this.scrolled = true; }};
      const question = {focused: false, focus() { this.focused = true; }};
      const diagramView = {hidden: false};
      const doc = {getElementById: (id) => ({chat, question, "diagram-view": diagramView})[id] || null};
      showChat(doc);
      return {chat: chat.hidden, scrolled: chat.scrolled, focused: question.focused, diagram: diagramView.hidden};
    })()""")
    assert out == {"chat": False, "scrolled": True, "focused": True, "diagram": False}
    anchor = _web_source()[_web_source().index("async function anchorNode(node: GraphNode)"):]
    anchor = anchor[:anchor.index("\n  }\n")]
    assert 'newConversation("learn", node.label, node.id)' in anchor and "showChat(document)" in anchor
    assert "showView" not in anchor


def test_chat_follows_main_inside_the_diagram_view():
    html = _html()
    view = html[html.index('<div id="diagram-view">'):]
    main_end, chat = view.index("</main>"), view.index('<section id="chat" hidden>')
    assert main_end < chat, "#chat comes after <main>, inside #diagram-view"
    chat_slice = view[chat:view.index("</section>", view.index('id="tutor-main"'))]
    for inner in ('id="tutor-main"', 'id="messages"', 'id="ask"', 'id="question"', 'id="send"', 'id="ask-status"'):
        assert inner in chat_slice, inner
    css = re.search(r"#diagram-view > main \{[^}]*\}", html).group(0)
    assert "display: contents" in css

