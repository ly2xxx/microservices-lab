"""AWS assist companion, piece 5: the page's "tools consulted" section and the diagram's `#tools` row. The page's own
functions run under node from a temporary file (the script is too long for `node -e` on Windows)."""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDEX = ROOT / "aws-assist-ui" / "index.html"

PAGE = re.search(r"<script>(.*?)</script>", INDEX.read_text(encoding="utf-8"), re.S).group(1)

# `selectNode` lives inside the page's `if (typeof document !== "undefined") {` block, which a plain node run skips.
# The browser-only test lifts that block's body out so the stub below can drive it; the page itself is unchanged.
GUARD = 'if (typeof document !== "undefined") {'
PURE, INIT = PAGE.split(GUARD, 1)
INIT = INIT.rsplit("}", 1)[0]

SWALLOW = 'process.on("unhandledRejection", () => {});\n'

DOM = """
function fakeElement(tag) {
  const classes = new Set();
  return {
    tagName: tag, children: [], className: "", textContent: "", dataset: {}, type: "",
    classList: {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      contains: (name) => classes.has(name),
      toggle: (name, on) => { if (on === undefined ? !classes.has(name) : on) { classes.add(name); } else { classes.delete(name); } },
    },
    append(...nodes) { this.children.push(...nodes); },
    appendChild(node) { this.children.push(node); return node; },
    replaceChildren(...nodes) { this.children = nodes.slice(); },
    setAttribute(key, value) { this[key] = value; },
    querySelectorAll: () => [],
    addEventListener() {},
  };
}
const detail = fakeElement("div");
globalThis.document = {
  getElementById: (id) => (id === "detail-body" ? detail : fakeElement("div")),
  createElement: (tag) => fakeElement(tag),
  createTextNode: (text) => ({ textContent: text }),
  querySelectorAll: () => [],
  addEventListener() {},
};
function findById(element, id) {
  if (!element || typeof element !== "object") return null;
  if (element.id === id) return element;
  for (const child of element.children || []) {
    const found = findById(child, id);
    if (found) return found;
  }
  return null;
}
"""

SELECT_NODE = """
current = { nodes: NODES, edges: [], region: "eu-west-1" };
selectNode(NODE_ID);
const tools = findById(detail, "tools");
console.log(JSON.stringify(tools ? {found: true, hidden: tools.classList.contains("hidden"),
  chips: tools.children.length} : {found: false}));
"""


def _page(tmp_path, extra: str):
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("node is required to test the page's JavaScript")
        pytest.skip("node is not installed")
    script = tmp_path / "page.js"
    script.write_text(PAGE + "\n" + DOM + "\n" + extra, encoding="utf-8")
    result = subprocess.run(["node", str(script)], cwd=ROOT, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _browser(tmp_path, extra: str):
    """The page with its browser block lifted out and a `document` stub in place, then `extra`."""
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("node is required to test the page's JavaScript")
        pytest.skip("node is not installed")
    script = tmp_path / "browser.js"
    script.write_text(SWALLOW + PURE + DOM + INIT + "\n" + extra, encoding="utf-8")
    result = subprocess.run(["node", str(script)], cwd=ROOT, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


# Phase 4: the page's tool sections and the diagram's tools row.

def test_answer_section_order_and_tools_key(tmp_path):
    sections = _page(tmp_path, "console.log(JSON.stringify(answerSections({})));")
    assert sections[7] == "tools consulted"
    assert sections[-1] == "sources"
    assert _page(tmp_path, 'console.log(JSON.stringify(ANSWER_SECTION_KEYS["tools consulted"]));') == "citations"


def test_tool_citations_are_the_citations_with_a_tool(tmp_path):
    answer = {"citations": [{"chunk_id": "c1", "source": "notes.md"},
                            {"chunk_id": "", "source": "pod_logs", "tool": "pod_logs"}]}
    out = _page(tmp_path, "console.log(JSON.stringify(toolCitations(" + json.dumps(answer) + ")));")
    assert out == [{"chunk_id": "", "source": "pod_logs", "tool": "pod_logs"}]


def test_select_node_creates_tools_row(tmp_path):
    node = {"id": "i-1", "kind": "instance", "label": "web", "detail": {}, "flags": []}
    empty = _browser(tmp_path, SELECT_NODE.replace("NODES", json.dumps([node])).replace("NODE_ID", '"i-1"'))
    assert empty == {"found": True, "hidden": True, "chips": 0}
    with_calls = dict(node, tool_calls=["pod_logs"])
    filled = _browser(tmp_path, SELECT_NODE.replace("NODES", json.dumps([with_calls])).replace("NODE_ID", '"i-1"'))
    assert filled == {"found": True, "hidden": False, "chips": 1}
