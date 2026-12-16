"""AWS assist accounts, piece 2 (docs/aws-assist-accounts.md): the admin's read-only view-as."""
from __future__ import annotations

import json  # noqa: F401
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws-assist-ui"))
import test_aws_assist_ui_app  # noqa: E402,F401
import test_aws_assist_ui_learners as learners  # noqa: E402
from store import MemoryStore  # noqa: E402


@pytest.fixture
def ui_server():
    started = []

    def start(store="memory"):
        store = MemoryStore() if store == "memory" else store
        httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                    learners.app.make_handler(learners._settings(), "<html></html>", None, store=store))
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}", store

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _get(url, auth=learners.ADMIN):
    return learners._json(learners._call(url, auth=auth))


def _seed(store):
    alice, alice_token = store.create_learner("alice")
    bob, _ = store.create_learner("bob")
    return alice, alice_token, bob, store.create_conversation(alice.id, "learn", "Alice chat"), \
        store.create_conversation(bob.id, "learn", "Bob chat")


# Phase 1: the API.

def test_admin_conversation_list_uses_selected_learner(ui_server):
    base, store = ui_server()
    alice, _, _, alice_conv, _ = _seed(store)
    status, body = _get(f"{base}/api/conversations?learner=alice")
    assert status == 200
    assert [(row["id"], row["title"]) for row in body] == [(str(alice_conv.id), "Alice chat")]


def test_admin_conversation_detail_uses_selected_learner(ui_server):
    base, store = ui_server()
    alice, _, _, conv, _ = _seed(store)
    store.add_message(alice.id, conv.id, "alice question", {"summary": "answer"}, 1, "test-model", 1, 2, 3)
    status, body = _get(f"{base}/api/conversations/{conv.id}?learner=alice")
    assert status == 200
    assert body["conversation"]["id"] == str(conv.id)
    assert body["messages"][0]["question"] == "alice question"


@pytest.mark.parametrize("detail", [False, True])
@pytest.mark.parametrize("query", ["", "?learner="])
def test_admin_conversation_gets_require_non_empty_learner(ui_server, detail, query):
    base, store = ui_server()
    _, _, _, conv, _ = _seed(store)
    path = f"/api/conversations/{conv.id}" if detail else "/api/conversations"
    assert _get(base + path + query) == (400, {"error": "learner is required"})


@pytest.mark.parametrize("detail", [False, True])
def test_admin_conversation_gets_unknown_learner_404(ui_server, detail):
    base, store = ui_server()
    _, _, _, conv, _ = _seed(store)
    path = f"/api/conversations/{conv.id}" if detail else "/api/conversations"
    assert _get(base + path + "?learner=nobody") == (404, {"error": "learner not found"})


def test_learner_query_is_ignored_for_list_and_detail(ui_server):
    base, store = ui_server()
    _, alice_token, _, alice_conv, bob_conv = _seed(store)
    alice = ("alice", alice_token)
    status, body = _get(f"{base}/api/conversations?learner=bob", alice)
    assert status == 200 and [row["title"] for row in body] == ["Alice chat"]
    status, body = _get(f"{base}/api/conversations/{alice_conv.id}?learner=bob", alice)
    assert status == 200 and body["conversation"]["title"] == "Alice chat"
    assert _get(f"{base}/api/conversations/{bob_conv.id}?learner=bob", alice) == (
        404, {"error": "conversation not found"})


def test_admin_post_learner_routes_still_403(ui_server):
    base, store = ui_server()
    alice, _, _, conv, _ = _seed(store)
    before = (store.list_conversations(alice.id), store.questions_today(alice.id))
    for path, body in (("/api/conversations", {"mode": "learn"}),
                       (f"/api/conversations/{conv.id}/messages", {"question": "q"})):
        assert learners._json(learners._call(base + path, "POST", learners.ADMIN, body)) == (
            403, {"error": "admin cannot use learner routes"}), path
    assert (store.list_conversations(alice.id), store.questions_today(alice.id)) == before


def test_conversation_gets_without_store_503(ui_server):
    base, _ = ui_server(store=None)
    for auth in (learners.ADMIN, ("alice", "x")):
        for path in ("/api/conversations", "/api/conversations/00000000-0000-0000-0000-000000000000"):
            assert _get(base + path, auth) == (503, {"error": "history store unavailable"}), (path, auth)


def test_admin_progress_uses_reader_and_keeps_domains_shape(ui_server):
    base, store = ui_server()
    _seed(store)
    status, body = _get(f"{base}/api/progress?learner=alice")
    assert status == 200 and isinstance(body["domains"], list)


# Phase 2: the page's pure functions and controls.

def _js(expr):
    return test_aws_assist_ui_app._node(f"console.log(JSON.stringify({expr}));")


def _web_source() -> str:
    """The page's TypeScript sources joined in the build's order (the built page is tsc's re-print of them)."""
    src = Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"
    return "\n".join((src / f"{name}.ts").read_text(encoding="utf-8")
                     for name in ("errors", "layout", "tutor", "accounts", "drawers", "main"))


def test_view_as_query_admin_encodes_and_learner_or_empty_returns_empty():
    assert _js('[viewAsQuery({name: "any", admin: true}, "a b&c"), viewAsQuery({name: "any", admin: true}, ""), '
               'viewAsQuery({name: "alice", admin: false}, "bob")]') == ["?learner=a%20b%26c", "", ""]


def test_view_as_options_empty_and_all_learners_including_disabled():
    placeholder = {"value": "", "label": "— pick a learner —"}
    assert _js("viewAsOptions([])") == [placeholder]
    assert _js('viewAsOptions([{name: "alice", disabled: false}, {name: "bob", disabled: true}])') == [
        placeholder, {"value": "alice", "label": "alice"}, {"value": "bob", "label": "bob"}]


def test_view_as_visibility_selected_and_empty():
    shown, hidden = ["progress", "conversations", "tutorMain", "banner"], ["newConversation", "modeLabel", "ask",
                                                                           "checkButtons"]
    selected, empty = _js('[viewAsVisibility("alice"), viewAsVisibility("")]')
    assert all(selected[k] is True for k in shown) and all(selected[k] is False for k in hidden)
    assert all(empty[k] is False for k in shown) and all(empty[k] is True for k in hidden)


def test_view_as_banner_text_selected_and_empty():
    assert _js('[viewAsBannerText("alice"), viewAsBannerText("")]') == ["Viewing as alice (read-only)", ""]


def test_view_as_controls_present_in_admin_block():
    text = (ROOT / "aws-assist-ui" / "index.html").read_text(encoding="utf-8")
    for part in ('id="view-as"', "— pick a learner —", 'id="view-as-banner"'):
        assert part in text, part
    assert text.index('id="view-as"') > text.index('id="learners"')


# Phase 3: the page's wiring.

FAKE_DOC = """
function el(id) { return { id, hidden: false, textContent: "", value: "", children: [],
  replaceChildren() { this.children = []; }, appendChild(c) { this.children.push(c); } }; }
function makeDoc(withSelect) {
  const ids = ["progress", "conversations", "tutor-main", "view-as-banner", "new-conversation", "ask"];
  const els = {};
  for (const id of ids) els[id] = el(id);
  if (withSelect) els["view-as"] = el("view-as");
  const modeLabel = el("mode-label");
  const buttons = [el("b1"), el("b2")];
  return { els, modeLabel, buttons,
    getElementById(id) { return els[id] || null; },
    querySelector(sel) { return sel === 'label[for="mode"]' ? modeLabel : null; },
    querySelectorAll(sel) { return sel === "[data-check-answer]" ? buttons : []; },
    createElement(tag) { return el(tag); } };
}
function snapshot(doc) {
  return { progress: !doc.els.progress.hidden, conversations: !doc.els.conversations.hidden,
    tutorMain: !doc.els["tutor-main"].hidden, banner: !doc.els["view-as-banner"].hidden,
    bannerText: doc.els["view-as-banner"].textContent, newConversation: !doc.els["new-conversation"].hidden,
    modeLabel: !doc.modeLabel.hidden, ask: !doc.els.ask.hidden, checkButtons: doc.buttons.map((b) => !b.hidden) };
}
"""


def test_view_as_page_apply_view_as_toggles_visibility():
    on, off = test_aws_assist_ui_app._node(FAKE_DOC + """
      const doc = makeDoc(true);
      applyViewAs(doc, "alice"); const on = snapshot(doc);
      applyViewAs(doc, ""); const off = snapshot(doc);
      console.log(JSON.stringify([on, off]));""")
    assert on == {"progress": True, "conversations": True, "tutorMain": True, "banner": True,
                  "bannerText": "Viewing as alice (read-only)", "newConversation": False, "modeLabel": False,
                  "ask": False, "checkButtons": [False, False]}
    assert off == {"progress": False, "conversations": False, "tutorMain": False, "banner": False, "bannerText": "",
                   "newConversation": True, "modeLabel": True, "ask": True, "checkButtons": [True, True]}


def test_view_as_page_populate_options_and_keeps_selection():
    out = test_aws_assist_ui_app._node(FAKE_DOC + """
      const doc = makeDoc(true), learners = [{name: "alice", disabled: false}, {name: "bob", disabled: true}];
      populateViewAs(doc, learners);
      const first = { labels: doc.els["view-as"].children.map((c) => c.textContent), value: doc.els["view-as"].value,
                      progress: !doc.els.progress.hidden };
      doc.els["view-as"].value = "bob";
      populateViewAs(doc, learners);
      console.log(JSON.stringify({ first, value: doc.els["view-as"].value, progress: !doc.els.progress.hidden }));""")
    assert out["first"] == {"labels": ["— pick a learner —", "alice", "bob"], "value": "", "progress": False}
    assert out["value"] == "bob" and out["progress"] is True


def test_view_as_page_learner_query_uses_current_me_and_select():
    out = test_aws_assist_ui_app._node(FAKE_DOC + """
      const doc = makeDoc(true); doc.els["view-as"].value = "a b";
      const emptyDoc = makeDoc(false);
      console.log(JSON.stringify([learnerQuery({name: "any", admin: true}, doc),
        learnerQuery({name: "alice", admin: false}, doc), learnerQuery({name: "any", admin: true}, emptyDoc)]));""")
    assert out == ["?learner=a%20b", "", ""]


def test_view_as_page_wires_api_paths_and_change_listener():
    text = _web_source()
    for part in ('"/api/progress" + learnerQuery(currentMe, document)',
                 '"/api/conversations" + learnerQuery(currentMe, document)',
                 '"/api/conversations/" + conversationId + learnerQuery(currentMe, document)',
                 'addEventListener("change"', "populateViewAs(document", 'querySelectorAll("[data-check-answer]")',
                 'label[for="mode"]', 'setAttribute("data-check-answer"',
                 'if (!admin) {  // only the admin views as someone else'):
        assert part in text, part
